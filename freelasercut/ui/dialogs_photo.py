# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""«Prepara foto»: tutto quello che serve a una foto prima dell'incisione, in una finestra.

A sinistra le regolazioni, a destra l'originale (trascina per ritagliare) e come verrà incisa:
i punti veri alla risoluzione del livello, con il metodo scelto. Seconda scheda: la foto diventa
linee e riempimenti vettoriali, divisi in fasce di tono su livelli diversi."""
import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSlider, QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from ..core import photo
from ..core.document import DITHER_LABELS, DITHERS, LAYER_COLORS
from ..theme import C
from . import style
from .widgets import halftone_note, halftone_size_tip, section
from freelasercut.i18n import tr  # noqa: E402

PREVIEW_SIDE = 1100  # lato lungo dell'immagine usata per le anteprime (la foto vera si elabora solo ad Applica)
MATERIAL_TINT = {False: ((236, 214, 178), (60, 38, 24)), True: ((58, 60, 64), (210, 210, 205))}  # (fondo, punto)


def _qimage_gray(arr):
    a = np.ascontiguousarray(arr.astype(np.uint8))
    return QImage(a.data, a.shape[1], a.shape[0], a.shape[1], QImage.Format_Grayscale8).copy()


def _qimage_rgb(arr):
    a = np.ascontiguousarray(arr.astype(np.uint8))
    return QImage(a.data, a.shape[1], a.shape[0], 3 * a.shape[1], QImage.Format_RGB888).copy()


class _View(QWidget):
    """Immagine adattata al riquadro; facoltativi: rettangolo di ritaglio trascinabile, tracciati sopra,
    zoom (rotella, pulsanti) con spostamento trascinando e un «dettaglio» a punti veri sopra la zona visibile."""

    crop_changed = Signal(tuple)
    view_changed = Signal()  # zoom o spostamento cambiati
    hints_changed = Signal()  # aiuti per il soggetto (riquadro, «tieni», «togli») cambiati
    ZMAX = 32.0

    def __init__(self, title, croppable=False, zoomable=False):
        super().__init__()
        self.setMinimumSize(280, 240)
        self.title = title
        self.qimg = None
        self.crop = None  # (x0, y0, x1, y1) frazioni
        self.croppable = croppable
        self.zoomable = zoomable
        self.zoom = 1.0
        self.center = (0.5, 0.5)  # punto dell'immagine (frazioni) al centro del riquadro
        self.detail = None  # (QImage, (x0, y0, x1, y1)): la zona visibile a punti veri, sopra l'immagine
        self._drag = None
        self._pan = None
        self.form = "none"  # 0.20.6: forma di Prepara foto (photo.MASKS), disegnata dentro il riquadro del ritaglio
        self._edit = None  # 0.20.6: (parti del riquadro prese: "move" o lati "l t r b", frazione di partenza, ritaglio)
        self.paths = []  # [(QPainterPath in mm, QColor, riempito)]
        self.mm = None  # (w, h) dei tracciati
        self.faint = False
        self.note = ""
        self.hint_mode = None  # None | "rect" | "keep" | "remove": il trascinamento disegna gli aiuti, non il ritaglio
        self._hints = None  # dict di core/subject (frazioni dell'immagine): proprietà «hints»
        self.brush = 0.02  # raggio del pennello in frazioni della diagonale
        self.edges = False  # 0.17.6: i nuovi tratti seguono i bordi (comportamento «intelligente»)?
        self.auto_rect = False  # 0.17.6: nel riquadro il soggetto si cerca da solo?
        self.detect = True  # 0.20.3: il soggetto si cerca da solo? (spento = parte vuoto, resta solo quello dipinto)
        self.message = ""  # 0.20.3: avviso grande al centro dell'anteprima (per esempio il soggetto ancora vuoto)
        self.veil = None  # QImage RGBA: velo rosso sulle parti tolte dallo Schizzo del soggetto
        self._hdrag = None
        # 0.17.12: le pennellate finite si disegnano una volta in un'immagine e si riusano; a ogni movimento del
        # mouse si ridisegna solo quella in corso (prima tutte, pezzo per pezzo: con 40 pennellate 160 ms a movimento)
        self._hint_img = None  # (chiave, QImage)
        self._hint_rev = 0
        self._live = None  # (tipo, indice) della pennellata in corso
        self._hover = None  # posizione del mouse: cerchio del pennello
        self.setMouseTracking(True)
        if croppable:
            self.setCursor(Qt.CrossCursor)
        elif zoomable:
            self.setCursor(Qt.OpenHandCursor)

    @property
    def hints(self):
        return self._hints

    @hints.setter
    def hints(self, h):
        self._hints = h
        self._hint_rev = getattr(self, "_hint_rev", 0) + 1

    def _area(self):
        m, top = 10, 22
        return QRectF(m, top, max(1, self.width() - 2 * m), max(1, self.height() - top - m))

    def _target(self):
        a = self._area()
        if self.qimg is None or self.qimg.width() == 0:
            return a
        iw, ih = self.qimg.width(), self.qimg.height()
        k = min(a.width() / iw, a.height() / ih) * self.zoom
        w, h = iw * k, ih * k
        cx, cy = self.center
        if w > a.width():  # più grande del riquadro: niente bordi vuoti
            left = min(a.left(), max(a.right() - w, a.center().x() - cx * w))
        else:
            left = a.center().x() - w / 2
        if h > a.height():
            top = min(a.top(), max(a.bottom() - h, a.center().y() - cy * h))
        else:
            top = a.center().y() - h / 2
        return QRectF(left, top, w, h)

    def _sync_center(self):
        """Dopo i limiti ai bordi: il centro memorizzato è quello vero (così lo zoom non «salta»)."""
        a, t = self._area(), self._target()
        self.center = ((a.center().x() - t.left()) / max(t.width(), 1e-9), (a.center().y() - t.top()) / max(t.height(), 1e-9))

    def visible_region(self):
        """Parte dell'immagine visibile nel riquadro, in frazioni (x0, y0, x1, y1)."""
        a, t = self._area(), self._target()
        if t.width() <= 0 or t.height() <= 0:
            return (0.0, 0.0, 1.0, 1.0)
        x0 = min(max((a.left() - t.left()) / t.width(), 0.0), 1.0)
        y0 = min(max((a.top() - t.top()) / t.height(), 0.0), 1.0)
        x1 = min(max((a.right() - t.left()) / t.width(), 0.0), 1.0)
        y1 = min(max((a.bottom() - t.top()) / t.height(), 0.0), 1.0)
        return (x0, y0, x1, y1)

    def set_zoom(self, z, anchor=None):
        """Zoom tra 1 (tutta la foto) e ZMAX; il punto sotto `anchor` (o il centro) resta fermo."""
        if not self.zoomable or self.qimg is None:
            return
        z = min(max(float(z), 1.0), self.ZMAX)
        a, t = self._area(), self._target()
        anchor = anchor if anchor is not None else a.center()
        fx = min(max((anchor.x() - t.left()) / max(t.width(), 1e-9), 0.0), 1.0)
        fy = min(max((anchor.y() - t.top()) / max(t.height(), 1e-9), 0.0), 1.0)
        w, h = t.width() / self.zoom * z, t.height() / self.zoom * z
        self.zoom = z
        if z <= 1.0:
            self.center = (0.5, 0.5)
        else:
            self.center = (fx - (anchor.x() - a.center().x()) / w, fy - (anchor.y() - a.center().y()) / h)
            self._sync_center()
        self.update()
        self.view_changed.emit()

    def wheelEvent(self, e):
        if not self.zoomable or self.qimg is None:
            return super().wheelEvent(e)
        steps = e.angleDelta().y() / 120.0
        if steps:
            self.set_zoom(self.zoom * (1.25 ** steps), e.position())
        e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(C["bg"]))
        p.setPen(QColor(C["muted"]))
        p.setFont(style.ui_font(8.5))
        p.drawText(QRectF(10, 2, self.width() - 20, 18), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        if self.note:
            p.drawText(QRectF(10, 2, self.width() - 20, 18), Qt.AlignRight | Qt.AlignVCenter, self.note)
        t = self._target()
        area = self._area()
        p.save()
        p.setClipRect(area)
        if self.qimg is not None:
            if self.faint:
                p.fillRect(t, QColor("white"))
                p.setOpacity(0.3)
            # ingrandendo, i punti restano netti (niente sfumatura tra un punto e l'altro)
            p.setRenderHint(QPainter.SmoothPixmapTransform, t.width() / max(self.qimg.width(), 1) < 1.5)
            p.drawImage(t, self.qimg)
            p.setOpacity(1.0)
            if self.veil is not None:  # parti che lo Schizzo del soggetto toglie
                p.drawImage(t, self.veil)
            if self.detail is not None:
                dimg, (x0, y0, x1, y1) = self.detail
                r = QRectF(t.left() + x0 * t.width(), t.top() + y0 * t.height(), (x1 - x0) * t.width(), (y1 - y0) * t.height())
                p.setRenderHint(QPainter.SmoothPixmapTransform, r.width() / max(dimg.width(), 1) < 1.5)
                p.drawImage(r, dimg)
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self.paths and self.mm:
            w, h = self.mm
            k = min(t.width() / w, t.height() / h)
            tf = QTransform.fromScale(k, -k) * QTransform.fromTranslate(t.left(), t.top() + h * k)
            p.save()
            p.setTransform(tf)
            for path, col, filled in self.paths:
                pen = QPen(col, 1.2)
                pen.setCosmetic(True)
                p.setPen(pen)
                if filled:
                    c2 = QColor(col)
                    c2.setAlpha(150)
                    p.setBrush(c2)
                else:
                    p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            p.restore()
        p.restore()
        if self.zoomable and self.zoom > 1.001:
            txt = f"× {self.zoom:.1f}"
            p.setFont(style.ui_font(8.5))
            fm = p.fontMetrics()
            r = QRectF(area.right() - fm.horizontalAdvance(txt) - 14, area.bottom() - 22, fm.horizontalAdvance(txt) + 10, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(r, 4, 4)
            p.setPen(QColor("white"))
            p.drawText(r, Qt.AlignCenter, txt)
        if self.croppable and self.crop is not None:
            x0, y0, x1, y1 = self.crop
            r = QRectF(t.left() + x0 * t.width(), t.top() + y0 * t.height(), (x1 - x0) * t.width(), (y1 - y0) * t.height())
            shade = QColor(0, 0, 0, 120)
            for rr in (QRectF(t.left(), t.top(), t.width(), r.top() - t.top()),
                       QRectF(t.left(), r.bottom(), t.width(), t.bottom() - r.bottom()),
                       QRectF(t.left(), r.top(), r.left() - t.left(), r.height()),
                       QRectF(r.right(), r.top(), t.right() - r.right(), r.height())):
                if rr.width() > 0 and rr.height() > 0:
                    p.fillRect(rr, shade)
            pen = QPen(QColor(C["accent"]), 1.5, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            self._paint_form(p, r)
            if not self.hint_mode:
                self._paint_handles(p, r)
        self._paint_hints(p, t)
        if self.message:  # 0.20.3: avviso al centro (al posto di un'anteprima vuota che non dice niente)
            p.setFont(style.ui_font(10))
            fm = p.fontMetrics()
            box = QRectF(area.left() + 20, 0, max(40.0, area.width() - 40), 0)
            r = fm.boundingRect(box.toRect(), int(Qt.AlignCenter | Qt.TextWordWrap), self.message)
            r = QRectF(r).adjusted(-12, -8, 12, 8)
            r.moveCenter(area.center())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 170))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor("white"))
            p.drawText(r, int(Qt.AlignCenter | Qt.TextWordWrap), self.message)
        p.end()

    HINT_COLORS = (("keep", QColor(48, 200, 110, 120)), ("remove", QColor(235, 70, 70, 120)))

    @staticmethod
    def _stroke(p, item, col, t, diag):
        """Una pennellata come un solo tracciato: colore uniforme anche dove passa due volte, e molto più veloce."""
        try:
            r, xs = float(item[0]), item[1]
        except (TypeError, ValueError, IndexError):
            return
        if len(xs) < 2:
            return
        pen = QPen(col, max(2.0, r * diag * 2), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        pts = [QPointF(t.left() + xs[i] * t.width(), t.top() + xs[i + 1] * t.height()) for i in range(0, len(xs) - 1, 2)]
        if len(pts) == 1:
            p.drawPoint(pts[0])
            return
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        p.drawPath(path)

    def _hint_layer(self, t):
        """Immagine (grande come il riquadro) con le pennellate finite; si rifà solo se cambiano o se cambia la vista."""
        h = self.hints
        live = self._live
        n = tuple(len(h.get(k) or []) for k, _c in self.HINT_COLORS)
        dpr = self.devicePixelRatioF()
        key = (self._hint_rev, n, live, round(t.left(), 2), round(t.top(), 2), round(t.width(), 2),
               round(t.height(), 2), self.width(), self.height(), dpr)
        if self._hint_img is not None and self._hint_img[0] == key:
            return self._hint_img[1]
        img = QImage(max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.Antialiasing)
        q.setClipRect(self._area())
        diag = (t.width() ** 2 + t.height() ** 2) ** 0.5
        for kind, col in self.HINT_COLORS:
            for i, item in enumerate(h.get(kind) or []):
                if live == (kind, i):
                    continue
                self._stroke(q, item, col, t, diag)
        q.end()
        self._hint_img = (key, img)
        return img

    def _paint_hints(self, p, t):
        h = self.hints
        if h:
            p.save()
            p.drawImage(0, 0, self._hint_layer(t))
            p.setClipRect(self._area())
            diag = (t.width() ** 2 + t.height() ** 2) ** 0.5
            if self._live is not None:
                kind, i = self._live
                items = h.get(kind) or []
                if i < len(items):
                    self._stroke(p, items[i], dict(self.HINT_COLORS)[kind], t, diag)
            r = h.get("rect")
            if r:
                rr = QRectF(t.left() + r[0] * t.width(), t.top() + r[1] * t.height(), (r[2] - r[0]) * t.width(),
                            (r[3] - r[1]) * t.height())
                p.setPen(QPen(QColor(255, 200, 40), 2.0, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(rr)
            p.restore()
        if self.hint_mode in ("keep", "remove") and self._hover is not None and self._pan is None:
            # cerchio del pennello: si vede prima dove passerà e quanto è grande
            diag = (t.width() ** 2 + t.height() ** 2) ** 0.5
            rad = max(1.0, self.brush * diag)
            p.save()
            p.setBrush(Qt.NoBrush)
            col = QColor(48, 200, 110) if self.hint_mode == "keep" else QColor(235, 70, 70)
            p.setPen(QPen(QColor(0, 0, 0, 160), 3.0))
            p.drawEllipse(self._hover, rad, rad)
            p.setPen(QPen(col, 1.5))
            p.drawEllipse(self._hover, rad, rad)
            p.restore()

    def form_outline(self, r):
        """0.20.6: la forma scelta (Prepara foto → Forma) dentro il riquadro r del ritaglio, come la taglierà
        photo.shape_mask: così sull'originale si vede che cosa resta (prima solo il rettangolo). None = Rettangolo."""
        m = self.form
        if m in photo.FORM_MASKS:
            return QTransform.fromTranslate(r.left(), r.top()).map(photo.form_path(m, r.width(), r.height()))
        path = QPainterPath()
        if m == "oval":
            path.addEllipse(r)
        elif m == "rounded":
            rad = min(r.width(), r.height()) * 0.12
            path.addRoundedRect(r, rad, rad)
        else:
            return None
        return path

    def _paint_form(self, p, r):
        path = self.form_outline(r) if r.width() > 2 and r.height() > 2 else None
        if path is None:
            return
        outside = QPainterPath()
        outside.addRect(r)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 110))  # quello che la forma lascia fuori diventa bianco
        p.drawPath(outside.subtracted(path))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 200), 3.0))
        p.drawPath(path)
        p.setPen(QPen(QColor(C["accent"]), 1.6))
        p.drawPath(path)
        p.restore()

    HANDLE = 7.0  # px: distanza dai lati per prenderli

    def _crop_rect(self):
        t = self._target()
        x0, y0, x1, y1 = self.crop or (0.0, 0.0, 1.0, 1.0)
        return QRectF(t.left() + x0 * t.width(), t.top() + y0 * t.height(), (x1 - x0) * t.width(), (y1 - y0) * t.height())

    def _handle_points(self, r):
        cx, cy = r.center().x(), r.center().y()
        return {"lt": QPointF(r.left(), r.top()), "rt": QPointF(r.right(), r.top()), "lb": QPointF(r.left(), r.bottom()),
                "rb": QPointF(r.right(), r.bottom()), "t": QPointF(cx, r.top()), "b": QPointF(cx, r.bottom()),
                "l": QPointF(r.left(), cy), "r": QPointF(r.right(), cy)}

    def _paint_handles(self, p, r):
        p.save()
        p.setPen(QPen(QColor(C["accent"]), 1.2))
        p.setBrush(QColor(255, 255, 255))
        h = 3.5
        for q in self._handle_points(r).values():
            p.drawRect(QRectF(q.x() - h, q.y() - h, 2 * h, 2 * h))
        p.restore()

    def crop_part(self, pos):
        """0.20.6: che parte del riquadro del ritaglio c'è sotto il mouse: un angolo o un lato ("lt", "r"…) per
        allargarlo, "move" dentro per spostarlo, None fuori (si disegna un ritaglio nuovo)."""
        if not self.croppable or self.crop is None or self.hint_mode:
            return None
        r = self._crop_rect()
        k = self.HANDLE
        x, y = pos.x(), pos.y()
        if not r.adjusted(-k, -k, k, k).contains(QPointF(x, y)):
            return None
        near_l, near_r = abs(x - r.left()) <= k, abs(x - r.right()) <= k
        near_t, near_b = abs(y - r.top()) <= k, abs(y - r.bottom()) <= k
        if r.width() < 3 * k:  # riquadro stretto: vince il lato più vicino
            near_l, near_r = (near_l and x <= r.center().x()), (near_r and x > r.center().x())
        if r.height() < 3 * k:
            near_t, near_b = (near_t and y <= r.center().y()), (near_b and y > r.center().y())
        part = ("l" if near_l else "r" if near_r else "") + ("t" if near_t else "b" if near_b else "")
        if part:
            return part
        full = tuple(self.crop) == (0.0, 0.0, 1.0, 1.0)
        return None if full else "move"  # foto intera: trascinando dentro si disegna un ritaglio nuovo, come prima

    _CURSORS = {"move": Qt.SizeAllCursor, "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor, "t": Qt.SizeVerCursor,
                "b": Qt.SizeVerCursor, "lt": Qt.SizeFDiagCursor, "rb": Qt.SizeFDiagCursor, "rt": Qt.SizeBDiagCursor,
                "lb": Qt.SizeBDiagCursor}

    MIN_CROP = 0.03  # come il clic senza trascinare: sotto il 3% il ritaglio non ha senso

    def edit_crop(self, part, start, crop0, f, keep_aspect=False):
        """0.20.6: il ritaglio dopo aver trascinato `part` dal punto `start` a `f` (frazioni). Resta dentro la foto e
        mai più piccolo di MIN_CROP; Maiusc sugli angoli tiene le proporzioni. -> (x0, y0, x1, y1)."""
        x0, y0, x1, y1 = crop0
        dx, dy = f[0] - start[0], f[1] - start[1]
        m = self.MIN_CROP
        if part == "move":
            w, h = x1 - x0, y1 - y0
            nx = min(max(x0 + dx, 0.0), 1.0 - w)
            ny = min(max(y0 + dy, 0.0), 1.0 - h)
            return (nx, ny, nx + w, ny + h)
        if "l" in part:
            x0 = min(max(x0 + dx, 0.0), x1 - m)
        if "r" in part:
            x1 = max(min(x1 + dx, 1.0), x0 + m)
        if "t" in part:
            y0 = min(max(y0 + dy, 0.0), y1 - m)
        if "b" in part:
            y1 = max(min(y1 + dy, 1.0), y0 + m)
        if keep_aspect and len(part) == 2 and self.qimg is not None:
            iw, ih = self.qimg.width(), self.qimg.height()
            a0 = (crop0[2] - crop0[0]) * iw / max((crop0[3] - crop0[1]) * ih, 1e-9)  # proporzioni di partenza (pixel)
            w, h = x1 - x0, y1 - y0
            if w * iw / max(h * ih, 1e-9) > a0:  # troppo largo: si allarga l'altezza, se c'è posto, o si stringe
                h = w * iw / a0 / ih
            else:
                w = h * ih * a0 / iw
            # angolo opposto fermo, dentro la foto
            ax = crop0[2] if "l" in part else crop0[0]
            ay = crop0[3] if "t" in part else crop0[1]
            room_x = ax if "l" in part else 1.0 - ax
            room_y = ay if "t" in part else 1.0 - ay
            k = min(1.0, room_x / max(w, 1e-9), room_y / max(h, 1e-9))
            w, h = max(w * k, m), max(h * k, m)
            x0, x1 = (ax - w, ax) if "l" in part else (ax, ax + w)
            y0, y1 = (ay - h, ay) if "t" in part else (ay, ay + h)
        return (x0, y0, x1, y1)

    def _frac(self, pos):
        t = self._target()
        return (min(max((pos.x() - t.left()) / max(t.width(), 1), 0.0), 1.0),
                min(max((pos.y() - t.top()) / max(t.height(), 1), 0.0), 1.0))

    def mousePressEvent(self, e):
        pan_btn = e.button() in (Qt.MiddleButton, Qt.RightButton) or (e.button() == Qt.LeftButton and not self.croppable)
        if self.zoomable and pan_btn and self.zoom > 1.001:
            self._pan = (e.position(), self.center)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if self.hint_mode and e.button() == Qt.LeftButton:
            f = self._frac(e.position())
            h = self.hints if isinstance(self.hints, dict) else {}
            h.setdefault("rect", None)
            h.setdefault("keep", [])
            h.setdefault("remove", [])
            h.setdefault("auto", self.auto_rect)
            if not self.detect:
                h["detect"] = False
            self.hints = h
            if self.hint_mode == "rect":
                self._hdrag = f
                h["rect"] = [f[0], f[1], f[0], f[1]]
            else:
                n = len(h["keep"]) + len(h["remove"])  # ordine dei tratti: l'ultimo vince dove si sovrappongono
                h[self.hint_mode].append([round(self.brush, 5), [round(f[0], 5), round(f[1], 5)], n,
                                          1 if self.edges else 0])
                self._live = (self.hint_mode, len(h[self.hint_mode]) - 1)
                self._hdrag = f
            self.update()
            return
        if self.croppable and e.button() == Qt.LeftButton:
            part = self.crop_part(e.position())
            if part:  # 0.20.6: si sposta o si allarga il ritaglio che c'è
                self._edit = (part, self._frac(e.position()), tuple(self.crop))
                return
            self._drag = self._frac(e.position())

    def mouseMoveEvent(self, e):
        if self.hint_mode in ("keep", "remove"):
            self._hover = e.position()
            if self._hdrag is None and self._pan is None:
                self.update()
        if self._pan is not None:
            (p0, (cx, cy)), t = self._pan, self._target()
            d = e.position() - p0
            self.center = (cx - d.x() / max(t.width(), 1e-9), cy - d.y() / max(t.height(), 1e-9))
            self._sync_center()
            self.update()
            return
        if self._hdrag is not None:
            f = self._frac(e.position())
            if self.hint_mode == "rect":
                a = self._hdrag
                self.hints["rect"] = [min(a[0], f[0]), min(a[1], f[1]), max(a[0], f[0]), max(a[1], f[1])]
            elif self.hint_mode in ("keep", "remove") and self.hints.get(self.hint_mode):
                xs = self.hints[self.hint_mode][-1][1]
                if abs(f[0] - xs[-2]) + abs(f[1] - xs[-1]) > 0.004:
                    xs += [round(f[0], 5), round(f[1], 5)]
            self.update()
            return
        if self._edit is not None:
            part, start, crop0 = self._edit
            self.crop = self.edit_crop(part, start, crop0, self._frac(e.position()),
                                       bool(e.modifiers() & Qt.ShiftModifier))
            self.update()
            return
        if self._drag is not None:
            a, b = self._drag, self._frac(e.position())
            self.crop = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            self.update()
            return
        if self.croppable and self._pan is None and not self.hint_mode:  # 0.20.6: il cursore dice cosa si prende
            part = self.crop_part(e.position())
            self.setCursor(self._CURSORS.get(part, Qt.CrossCursor))

    def mouseReleaseEvent(self, e):
        if self._pan is not None:
            self._pan = None
            self.setCursor(Qt.CrossCursor if self.croppable else Qt.OpenHandCursor)
            self.view_changed.emit()
            return
        if self._hdrag is not None:
            self._hdrag = None
            self._live = None
            self._hint_rev += 1
            r = self.hints.get("rect") if self.hints else None
            if self.hint_mode == "rect" and r and (r[2] - r[0] < 0.03 or r[3] - r[1] < 0.03):
                self.hints["rect"] = None  # clic senza trascinare: niente riquadro
            self.hints_changed.emit()
            self.update()
            return
        if self._edit is not None:
            self._edit = None
            self.crop_changed.emit(tuple(self.crop))
            self.update()
            return
        if self._drag is not None:
            self._drag = None
            x0, y0, x1, y1 = self.crop or (0, 0, 1, 1)
            if x1 - x0 < 0.03 or y1 - y0 < 0.03:  # clic senza trascinare: niente ritaglio
                self.crop = (0.0, 0.0, 1.0, 1.0)
            self.crop_changed.emit(tuple(self.crop))
            self.update()

    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.zoomable and self.croppable and e.button() in (Qt.RightButton, Qt.MiddleButton):
            self.set_zoom(1.0 if self.zoom > 1.001 else 4.0, e.position())  # foto originale: zoom col tasto destro
            return
        if self.hint_mode:  # con gli aiuti del soggetto il doppio clic non toglie il ritaglio
            return
        if self.zoomable and not self.croppable:  # doppio clic: ingrandisce lì, oppure torna a tutta la foto
            self.set_zoom(1.0 if self.zoom > 1.001 else 4.0, e.position())
            return
        if self.croppable:
            self.crop = (0.0, 0.0, 1.0, 1.0)
            self.crop_changed.emit(self.crop)
            self.update()


def _slider(lo, hi, val):
    s = QSlider(Qt.Horizontal)
    s.setRange(lo, hi)
    s.setValue(int(round(val)))
    return s


class PhotoDialog(QDialog):
    """shape: ImageShape; original: PIL dell'immagine originale; cs: livello della foto.

    Dopo exec(): mode() -> "image" | "vector" | "test"; settings() per la foto; vector_params()."""

    def __init__(self, shape, original, cs, size_mm, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Prepara foto"))
        self.shape, self.cs = shape, cs
        self.original = original
        self._mode = "image"
        st = photo.PhotoSettings.from_dict(shape.photo)
        # anteprime su una copia ridotta: la foto vera si elabora solo ad Applica
        prev = original.copy()
        prev.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE), Image.LANCZOS)
        self.prev_src = prev
        self.size_mm = size_mm  # (larghezza, altezza) attuali sul piano
        # 0.23.6 (Evoluzione2, 28/11): la foto resta grande com'è. Prima «Applica» rifaceva l'altezza dai pixel e la
        # larghezza dal numero arrotondato al decimo: una foto stirata a mano (o arrivata stirata da un SVG) cambiava
        # misure solo per aver toccato il contrasto, e usciva dal suo contorno di taglio.
        self._geom0 = (tuple(float(v) for v in st.crop), int(st.rotate) % 360)  # ritaglio e rotazione di partenza
        self._stretch = self._stretch_now(original, st, size_mm)  # (altezza/larghezza sul piano) : (nei pixel)

        from PySide6.QtGui import QGuiApplication

        scr = (parent.screen() if parent is not None else None) or QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.resize(min(1400, int(g.width() * 0.9)), min(860, int(g.height() * 0.9)))
        root = QHBoxLayout(self)
        left_box = QWidget()
        lv = QVBoxLayout(left_box)
        lv.setContentsMargins(0, 0, 6, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left_box)
        scroll.setFixedWidth(440)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side = QVBoxLayout()
        side.addWidget(scroll, 1)
        root.addLayout(side, 0)

        f0 = QFormLayout()
        self.preset = QComboBox()
        self.preset.addItem(tr("— scegli il materiale —"), None)
        for key, (label, _v) in photo.PRESETS.items():
            self.preset.addItem(label, key)
        self.preset.setToolTip(tr("Imposta metodo, gamma, contrasto, negativo e risoluzione adatti al materiale.\n"
                                  "Velocità e potenza restano quelle del livello (libreria materiali)."))
        f0.addRow(tr("Materiale"), self.preset)
        for cb in (self.preset,):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(12)
        lv.addLayout(f0)

        self.tabs = QTabWidget()
        lv.addWidget(self.tabs)
        # ---------------------------------------------------------------- scheda Foto
        t1 = QWidget()
        f = QFormLayout(t1)
        f.addRow(section(tr("Orientamento e ritaglio")))
        b_l = QPushButton("↺ 90°")
        b_r = QPushButton("↻ 90°")
        self.flip = QCheckBox(tr("Specchia"))
        self.flip.setChecked(st.flip)
        rr = QHBoxLayout()
        rr.addWidget(b_l)
        rr.addWidget(b_r)
        rr.addWidget(self.flip)
        f.addRow(tr("Ruota"), rr)
        self.rotate = st.rotate
        b_l.clicked.connect(lambda: self._rot(-90))
        b_r.clicked.connect(lambda: self._rot(90))
        crow = QHBoxLayout()
        self.crop_lab = QLabel("")
        self.crop_lab.setObjectName("muted")
        b_nocrop = QPushButton(tr("Togli ritaglio"))
        b_nocrop.clicked.connect(lambda: self._set_crop((0.0, 0.0, 1.0, 1.0)))
        crow.addWidget(self.crop_lab, 1)
        crow.addWidget(b_nocrop)
        f.addRow(tr("Ritaglio"), crow)

        f.addRow(section(tr("Dimensione e risoluzione")))
        self.width_mm = QDoubleSpinBox()
        self.width_mm.setRange(2.0, 2000.0)
        self.width_mm.setDecimals(1)
        self.width_mm.setSuffix(" mm")
        self.width_mm.setValue(round(size_mm[0], 1))
        self.size_lab = QLabel("")
        self.size_lab.setObjectName("muted")
        wr = QHBoxLayout()
        wr.addWidget(self.width_mm)
        wr.addWidget(self.size_lab, 1)
        f.addRow(tr("Larghezza"), wr)
        self.dpi = QSpinBox()
        self.dpi.setRange(50, 1000)
        self.dpi.setSingleStep(10)
        self.dpi.setSuffix(" dpi")
        self.dpi.setValue(int(round(cs.dpi)))
        self.dpi.setToolTip(tr("Punti per pollice del livello: 254 dpi = 10 punti per mm (righe a 0,1 mm)"))
        self.dots_lab = QLabel("")
        self.dots_lab.setObjectName("muted")
        self.dots_lab.setWordWrap(True)
        f.addRow(tr("Risoluzione"), self.dpi)
        f.addRow("", self.dots_lab)

        f.addRow(section(tr("Regolazioni")))
        self.bri = _slider(-100, 100, shape.brightness)
        self.con = _slider(-100, 100, shape.contrast)
        self.gam = _slider(20, 300, shape.gamma * 100)
        self.gam.setToolTip(tr("Più di 1 schiarisce i mezzitoni (il legno tende a scurire), meno di 1 li scurisce"))
        self.auto = QCheckBox(tr("Livelli automatici"))
        self.auto.setToolTip(tr("Allarga i toni: il punto più chiaro diventa bianco e il più scuro nero"))
        self.auto.setChecked(st.auto_levels)
        self.local = _slider(0, 100, st.local_contrast)
        self.local.setToolTip(tr("Contrasto locale: tira fuori i dettagli nelle zone scure e chiare (CLAHE)"))
        self.sharp = _slider(0, 100, st.sharpen)
        self.noise = _slider(0, 100, st.denoise)
        self.noise.setToolTip(tr("Liscia la grana della foto conservando i bordi"))
        self.labels = {}
        for lab, w, fmt in ((tr("Luminosità"), self.bri, "{:+d}"), (tr("Contrasto"), self.con, "{:+d}"),
                            (tr("Gamma"), self.gam, "g"), (tr("Contrasto locale"), self.local, "{:d}"),
                            (tr("Nitidezza"), self.sharp, "{:d}"), (tr("Riduci rumore"), self.noise, "{:d}")):
            vl = QLabel("")
            vl.setFixedWidth(40)
            vl.setFont(style.mono_font(9))
            self.labels[w] = (vl, fmt)
            h = QHBoxLayout()
            h.addWidget(w, 1)
            h.addWidget(vl)
            f.addRow(lab, h)
            w.valueChanged.connect(lambda _v, ww=w: self._val_label(ww))
            self._val_label(w)
        f.addRow("", self.auto)

        # ---- effetto artistico (matita, china, linee…): la foto originale resta, l'effetto si cambia o si toglie
        from ..core import photo_fx

        f.addRow(section(tr("Effetto")))
        self.effect = QComboBox()
        for k, (lab, _ang, _det) in photo_fx.EFFECTS.items():
            self.effect.addItem(lab, k)
        self.effect.setCurrentIndex(max(0, self.effect.findData(st.effect)))
        self.effect.setToolTip(tr("Trasforma la foto in un disegno da incidere: matita, ritratto a matita, schizzo del soggetto (sfondo tolto), carboncino, china, fumetto, "
                                  "righe come le banconote, puntinismo, pochi toni, rilievo. La foto originale resta "
                                  "nel progetto: l'effetto si cambia o si toglie quando vuoi."))
        self.effect.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.effect.setMinimumContentsLength(12)
        f.addRow(tr("Effetto"), self.effect)
        self.fx_strength = _slider(0, 100, st.effect_strength)
        self.fx_strength.setToolTip(tr("Quanto è marcato l'effetto: tratti più scuri, più linee, più punti"))
        self.fx_detail = _slider(0, 100, st.effect_detail)
        self.fx_rows = []
        for lab, w, fmt in ((tr("Intensità"), self.fx_strength, "{:d}"), (tr("Dettaglio"), self.fx_detail, "{:d}")):
            vl = QLabel("")
            vl.setFixedWidth(40)
            vl.setFont(style.mono_font(9))
            self.labels[w] = (vl, fmt)
            h = QHBoxLayout()
            h.addWidget(w, 1)
            h.addWidget(vl)
            name = QLabel(lab)
            f.addRow(name, h)
            self.fx_rows.append((name, w, vl))
            w.valueChanged.connect(lambda _v, ww=w: self._val_label(ww))
            self._val_label(w)
        self.fx_detail_name = self.fx_rows[1][0]
        self.fx_angle = QComboBox()
        for a in photo_fx.ANGLES:
            self.fx_angle.addItem({0: tr("Orizzontali"), 45: tr("Diagonali ↗"), 90: tr("Verticali"),
                                   135: tr("Diagonali ↘")}[a], a)
        self.fx_angle.setCurrentIndex(max(0, self.fx_angle.findData(st.effect_angle)))
        self.fx_angle_name = QLabel(tr("Righe"))
        f.addRow(self.fx_angle_name, self.fx_angle)
        self._build_subject(f, st)
        self.effect.currentIndexChanged.connect(self._effect_changed)
        self._effect_changed()

        f.addRow(section(tr("Sfondo e forma")))
        self.bg = QCheckBox(tr("Togli lo sfondo uniforme"))
        self.bg.setChecked(st.bg_remove)
        self.bg.setToolTip(tr("Lo sfondo è il colore lungo i bordi della foto: le zone simili collegate ai bordi "
                              "diventano bianche e non si incidono"))
        f.addRow("", self.bg)
        self.bg_tol = _slider(0, 100, st.bg_tolerance)
        f.addRow(tr("Tolleranza"), self.bg_tol)
        self.mask = QComboBox()
        for k, lab in (("none", tr("Rettangolo")), ("oval", tr("Ovale")), ("rounded", tr("Angoli arrotondati")),
                       ("circle", tr("Cerchio")), ("heart", tr("Cuore")), ("star", tr("Stella")), ("cloud", tr("Nuvola")),
                       ("hexagon", tr("Esagono"))):  # 0.20.3
            self.mask.addItem(lab, k)
        self.mask.setCurrentIndex(max(0, self.mask.findData(st.mask)))
        f.addRow(tr("Forma"), self.mask)
        self.fade = _slider(0, 100, st.edge_fade)
        self.fade.setToolTip(tr("Bordi che sfumano nel bianco"))
        f.addRow(tr("Bordi sfumati"), self.fade)

        f.addRow(section(tr("Incisione")))
        self.dither = QComboBox()
        for d in DITHERS:
            self.dither.addItem(DITHER_LABELS[d], d)
        self.dither.setCurrentIndex(max(0, self.dither.findData(cs.dither)))
        for cb in (self.dither, self.mask):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(12)
        f.addRow(tr("Metodo"), self.dither)
        # 0.19.0: con le mezzetinte cella, angolo e dimensione del punto si regolano qui, guardando l'anteprima (prima
        # stavano solo nelle impostazioni del livello, e da qui non si vedevano)
        from ..core import halftone as _ht

        self.hcell = QDoubleSpinBox()
        self.hcell.setRange(0.2, 10.0)
        self.hcell.setDecimals(2)
        self.hcell.setSingleStep(0.1)
        self.hcell.setSuffix(" mm")
        self.hcell.setValue(float(cs.halftone_cell))
        self.hcell.setToolTip(tr("Solo con il metodo «Mezzetinte (retino)»: la foto diventa punti tondi, come nelle foto "
                                 "dei giornali. La cella è la distanza fra un punto e l'altro: più grande = punti grossi e "
                                 "ben visibili, più piccola = immagine più fine. Sul legno di solito 0,5–1 mm."))
        self.hangle = QSpinBox()
        self.hangle.setRange(0, 90)
        self.hangle.setSingleStep(5)
        self.hangle.setSuffix(" °")
        self.hangle.setValue(int(round(cs.halftone_angle)))
        self.hangle.setToolTip(tr("Solo con il metodo «Mezzetinte (retino)»: inclinazione della griglia dei punti. "
                                  "45° è il classico e si nota meno a occhio. Non cambia il movimento della testa."))
        self.hsize = QSpinBox()
        self.hsize.setRange(int(_ht.SIZE_MIN), int(_ht.SIZE_MAX))
        self.hsize.setSingleStep(5)
        self.hsize.setSuffix(" %")
        self.hsize.setValue(int(round(_ht.clamp_size(cs.halftone_size))))
        self.hsize.setToolTip(halftone_size_tip())
        self.hnote = QLabel()
        self.hnote.setObjectName("muted")
        self.hnote.setWordWrap(True)
        self.hnote.setTextFormat(Qt.RichText)
        self._ht_rows = (self.hcell, self.hangle, self.hsize, self.hnote)
        f.addRow(tr("Retino: cella"), self.hcell)
        f.addRow(tr("Retino: angolo"), self.hangle)
        f.addRow(tr("Retino: dimensione del punto"), self.hsize)
        f.addRow("", self.hnote)
        self._form = f
        self.neg = QCheckBox(tr("Negativo"))
        self.neg.setToolTip(tr("Per i materiali che il laser schiarisce: ardesia, alluminio anodizzato"))
        self.neg.setChecked(cs.negative)
        f.addRow("", self.neg)
        self.real = QCheckBox(tr("Zona centrale 1:1 (punti veri)"))
        self.real.setToolTip(tr("Mostra la zona centrale alla risoluzione vera del laser, punto per punto"))
        f.addRow("", self.real)
        # materiale imparato dalle foto dei test: l'anteprima mostra il risultato previsto sul tuo legno
        from ..core import burn_curve

        self.learned = QComboBox()
        self.learned.addItem(tr("Generico"), "")
        for c in burn_curve.load_all():
            if c.ok:
                from .dialogs_curves import swatch_icon

                self.learned.addItem(swatch_icon(c), c.name, c.uid)
        uid = getattr(cs, "burn_curve", "") or ""
        if uid and self.learned.findData(uid) < 0:  # imparato su un altro computer: si vede e non si perde
            self.learned.addItem(tr("(non c'è su questo computer)"), uid)
        self.learned.setCurrentIndex(max(0, self.learned.findData(uid)))
        self.learned.setToolTip(tr("Un materiale imparato dalle foto dei tuoi test: «Come verrà incisa» mostra il "
                                   "risultato previsto su quel legno, con i suoi colori, e con il metodo Scala di grigi "
                                   "i toni vengono corretti per lui"))
        self.learned.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.learned.setMinimumContentsLength(12)
        f.addRow(tr("Sul materiale"), self.learned)
        self.learned_pw = QCheckBox()
        self.learned_pw.setToolTip(tr("Imposta sul livello la potenza consigliata per questo materiale alla velocità "
                                      "del livello"))
        f.addRow("", self.learned_pw)
        self.learned_note = QLabel()
        self.learned_note.setObjectName("muted")
        self.learned_note.setWordWrap(True)
        f.addRow("", self.learned_note)
        self.b_test = QPushButton(style.icon("library"), tr("Prova foto: 4 metodi a confronto…"))
        self.b_test.setToolTip(tr("Aggiunge sul piano 4 quadrati della zona centrale, uno per metodo, su livelli "
                                  "separati: incidili e scegli il migliore"))
        self.b_test.clicked.connect(self._make_test)
        f.addRow(self.b_test)
        self.tabs.addTab(t1, tr("Foto"))

        # ---------------------------------------------------------------- scheda Linee e riempimento
        t2 = QWidget()
        g = QFormLayout(t2)
        intro = QLabel(tr("La foto diventa vettoriale: fasce di tono come riempimenti (la più scura con più potenza) "
                          "e, se vuoi, il contorno e le linee dei dettagli. Ogni fascia va su un livello suo."))
        intro.setWordWrap(True)
        intro.setObjectName("muted")
        g.addRow(intro)
        self.tones = QSpinBox()
        self.tones.setRange(1, 4)
        self.tones.setValue(2)
        g.addRow(tr("Toni di riempimento"), self.tones)
        self.v_detail = _slider(0, 100, 55)
        g.addRow(tr("Dettaglio"), self.v_detail)
        self.v_smooth = _slider(0, 100, 50)
        g.addRow(tr("Morbidezza"), self.v_smooth)
        self.v_speck = _slider(0, 300, 50)
        self.v_speck.setToolTip(tr("Macchie più piccole di così vengono ignorate"))
        g.addRow(tr("Ignora macchie"), self.v_speck)
        self.v_outline = QCheckBox(tr("Contorno delle zone scure (linea)"))
        self.v_outline.setChecked(True)
        g.addRow("", self.v_outline)
        self.v_edges = QCheckBox(tr("Linee dei dettagli (bordi netti della foto)"))
        g.addRow("", self.v_edges)
        self.v_keep = QCheckBox(tr("Tieni anche la foto"))
        g.addRow("", self.v_keep)
        self.v_info = QLabel("")
        self.v_info.setObjectName("muted")
        self.v_info.setWordWrap(True)
        g.addRow(self.v_info)
        self.tabs.addTab(t2, tr("Linee e riempimento"))
        lv.addStretch(1)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_btn = bb.button(QDialogButtonBox.Ok)
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        side.addWidget(bb)

        right = QVBoxLayout()
        views = QHBoxLayout()
        self.v_orig = _View(tr("Originale · trascina per ritagliare, poi sposta il riquadro o tira i bordi · rotella "
                               "per lo zoom, tasto destro per spostarti"), croppable=True, zoomable=True)
        self.v_res = _View(tr("Come verrà incisa · rotella per lo zoom"), zoomable=True)
        views.addWidget(self.v_orig, 1)
        views.addWidget(self.v_res, 1)
        right.addLayout(views, 1)
        zr = QHBoxLayout()
        zo = QLabel(tr("Zoom originale"))
        zo.setObjectName("muted")
        zr.addWidget(zo)
        self.zo_out, self.zo_in, self.zo_fit = QToolButton(), QToolButton(), QToolButton()
        self.zo_out.setText("−")
        self.zo_in.setText("+")
        self.zo_fit.setText(tr("Tutta la foto"))
        self.zo_out.setToolTip(tr("Riduci"))
        self.zo_in.setToolTip(tr("Ingrandisci la foto originale per passare il pennello con precisione "
                                 "(anche con la rotella; tasto destro o centrale per spostarti)"))
        self.zo_fit.setToolTip(tr("Torna a vedere tutta la foto originale"))
        self.zo_out.clicked.connect(lambda: self.v_orig.set_zoom(self.v_orig.zoom / 1.5))
        self.zo_in.clicked.connect(lambda: self.v_orig.set_zoom(self.v_orig.zoom * 1.5))
        self.zo_fit.clicked.connect(lambda: self.v_orig.set_zoom(1.0))
        for b in (self.zo_out, self.zo_in, self.zo_fit):
            zr.addWidget(b)
        zr.addStretch(1)
        zl = QLabel(tr("Zoom"))
        zl.setObjectName("muted")
        zr.addWidget(zl)
        self.z_out, self.z_in, self.z_fit = QToolButton(), QToolButton(), QToolButton()
        self.z_out.setText("−")
        self.z_in.setText("+")
        self.z_fit.setText(tr("Tutta la foto"))
        self.z_out.setToolTip(tr("Riduci"))
        self.z_in.setToolTip(tr("Ingrandisci: da vicino si vedono i punti veri del metodo scelto"))
        self.z_fit.setToolTip(tr("Torna a vedere tutta la foto (anche doppio clic sull'anteprima)"))
        self.z_out.clicked.connect(lambda: self.v_res.set_zoom(self.v_res.zoom / 1.5))
        self.z_in.clicked.connect(lambda: self.v_res.set_zoom(self.v_res.zoom * 1.5))
        self.z_fit.clicked.connect(lambda: self.v_res.set_zoom(1.0))
        for b in (self.z_out, self.z_in, self.z_fit):
            zr.addWidget(b)
        right.addLayout(zr)
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setWordWrap(True)
        right.addWidget(self.info)
        root.addLayout(right, 1)

        self.crop = tuple(st.crop)
        self.v_orig.crop = self.crop
        self.v_orig.crop_changed.connect(self._set_crop)
        self.v_orig.form = self.mask.currentData()  # 0.20.6: la forma si vede anche sull'originale
        self.mask.currentIndexChanged.connect(lambda _i: (setattr(self.v_orig, "form", self.mask.currentData()),
                                                          self.v_orig.update()))
        self.v_orig.hints = self.hints
        self.v_orig.auto_rect = self.subj_auto.isChecked()
        self.v_orig.detect = self.subj_detect.isChecked()
        self.v_orig.hints_changed.connect(self._hints_changed)
        self.subj_brush.valueChanged.connect(lambda val: (setattr(self.v_orig, "brush", 0.003 * val), self.v_orig.update()))
        self.flip.toggled.connect(self._flip_hints)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._refresh)
        # zoom: dopo una breve pausa ricalcolo la zona visibile con i punti veri
        self._res_ctx = None
        self._full_cache = (None, None)
        self._dtimer = QTimer(self)
        self._dtimer.setSingleShot(True)
        self._dtimer.setInterval(220)
        self._dtimer.timeout.connect(self._refresh_detail)
        self.v_res.view_changed.connect(self._dtimer.start)
        for w in (self.bri, self.con, self.gam, self.local, self.sharp, self.noise, self.bg_tol, self.fade,
                  self.v_detail, self.v_smooth, self.v_speck):
            w.valueChanged.connect(self._later)
        for w in (self.auto, self.bg, self.flip, self.neg, self.real, self.v_outline, self.v_edges):
            w.toggled.connect(self._later)
        for w in (self.mask, self.dither, self.effect, self.fx_angle, self.learned):
            w.currentIndexChanged.connect(self._later)
        self.learned.currentIndexChanged.connect(self._learned_changed)
        self.learned_pw.toggled.connect(self._later)
        self.dpi.valueChanged.connect(self._learned_changed)
        self.dither.currentIndexChanged.connect(self._learned_changed)
        self._learned_changed()
        for w in (self.hcell, self.hangle, self.hsize):
            w.valueChanged.connect(self._later)
        for w in (self.hcell, self.hsize, self.dpi):
            w.valueChanged.connect(self._halftone_changed)
        self.dither.currentIndexChanged.connect(self._halftone_changed)
        self._halftone_changed()
        for w in (self.fx_strength, self.fx_detail):
            w.valueChanged.connect(self._later)
        self.tones.valueChanged.connect(self._later)
        self.width_mm.valueChanged.connect(self._later)
        self.dpi.valueChanged.connect(self._later)
        self.preset.currentIndexChanged.connect(self._apply_preset)
        self.tabs.currentChanged.connect(self._tab)
        self._orig_rotated = None
        self._tab()
        self._show_original()
        self._refresh()

    # ------------------------------------------------------------------ helpers
    def _val_label(self, w):
        lab, fmt = self.labels[w]
        v = w.value()
        lab.setText(f"{v / 100:.2f}" if fmt == "g" else fmt.format(v))

    def _later(self, *_):
        self._timer.start()

    def _flip_hints(self, *_):
        from ..core import subject

        self.hints = subject.rotate_hints(self.hints, 0)
        self.v_orig.hints = self.hints
        self.v_orig.update()

    def _rot(self, d):
        from ..core import subject

        self.hints = subject.rotate_hints(self.hints, d)  # gli aiuti del soggetto girano con la foto
        self.v_orig.hints = self.hints
        self.rotate = (self.rotate + d) % 360
        # ritaglio: lo ruoto insieme alla foto
        x0, y0, x1, y1 = self.crop
        if d > 0:
            self.crop = (1 - y1, x0, 1 - y0, x1)
        else:
            self.crop = (y0, 1 - x1, y1, 1 - x0)
        self.v_orig.crop = self.crop
        self._show_original()
        self._later()

    def _set_crop(self, c):
        self.crop = tuple(float(v) for v in c)
        self.v_orig.crop = self.crop
        self.v_orig.update()
        self._later()

    def _apply_preset(self):
        key = self.preset.currentData()
        if not key:
            return
        v = photo.PRESETS[key][1]
        self.dither.setCurrentIndex(max(0, self.dither.findData(v["dither"])))
        self.dpi.setValue(int(v["dpi"]))
        self.neg.setChecked(bool(v["negative"]))
        self.gam.setValue(int(round(v["gamma"] * 100)))
        self.con.setValue(int(round(v["contrast"])))

    # ------------------------------------------------------------------ soggetto (Schizzo del soggetto)
    def _build_subject(self, f, st):
        from ..core import subject

        import json as _json

        self.hints = _json.loads(_json.dumps(st.subject_hints)) if subject.has_hints(st.subject_hints) else None
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        # 0.20.3 (Evoluzione2): la ricerca automatica si può spegnere; il soggetto parte vuoto e resta solo quello che
        # dipingi con Tieni (anche solo una parte di quello che la ricerca avrebbe trovato)
        self.subj_detect = QCheckBox(tr("Trova il soggetto da solo"))
        self.subj_detect.setToolTip(tr("Acceso: FreeLaserCut cerca da solo il soggetto e tu correggi con Tieni e Togli.\n"
                                       "Spento: si parte da vuoto e resta solo quello che dipingi con Tieni (Togli "
                                       "cancella). Comodo per tenere solo una parte, o quando la ricerca sbaglia."))
        self.subj_detect.setChecked(subject.detect_on(self.hints))
        self.subj_detect.toggled.connect(self._subject_detect)
        v.addWidget(self.subj_detect)
        r2 = QHBoxLayout()
        self.subj_tools = {}
        for key, lab, tip in (("rect", tr("Riquadro"), tr("Trascina sulla foto a sinistra un riquadro intorno al "
                                                         "soggetto: quello che resta fuori è sfondo")),
                              ("keep", tr("Tieni"), tr("Passa il pennello su quello che fa parte del soggetto")),
                              ("remove", tr("Togli"), tr("Passa il pennello su quello che deve sparire (ombre, "
                                                         "oggetti dietro)"))):
            b = QToolButton()
            b.setText(lab)
            b.setCheckable(True)
            b.setToolTip(tip)
            b.toggled.connect(lambda on, k=key: self._subject_tool(k, on))
            self.subj_tools[key] = b
            r2.addWidget(b)
        self.subj_clear = QToolButton()
        self.subj_clear.setText(tr("Togli gli aiuti"))
        self.subj_clear.clicked.connect(self.clear_hints)
        r2.addWidget(self.subj_clear)
        r2.addStretch(1)
        v.addLayout(r2)
        r3 = QHBoxLayout()
        self.subj_brush = _slider(1, 20, 6)  # 0.17.12: passi più fini (con lo zoom servono pennelli piccoli)
        self.subj_brush.setToolTip(tr("Grandezza del pennello"))
        r3.addWidget(QLabel(tr("Pennello")))
        r3.addWidget(self.subj_brush, 1)
        v.addLayout(r3)
        # 0.17.6: pennelli precisi di partenza; «Segui i bordi» per il comportamento intelligente
        r4 = QHBoxLayout()
        self.subj_edges = QCheckBox(tr("Segui i bordi"))
        self.subj_edges.setToolTip(tr("Spento: Tieni e Togli agiscono esattamente dove passi il pennello, come una gomma.\n"
                                      "Acceso: si allargano ai pezzi attaccati con colori simili (con una pennellata "
                                      "sparisce un oggetto intero). Vale per le pennellate che dai da ora."))
        self.subj_edges.toggled.connect(self._subject_edges)
        r4.addWidget(self.subj_edges)
        self.subj_auto = QCheckBox(tr("Cerca il soggetto nel riquadro"))
        self.subj_auto.setToolTip(tr("Spento: dentro il Riquadro resta tutto, fuori sparisce.\n"
                                     "Acceso: dentro il Riquadro FreeLaserCut cerca da solo il soggetto e toglie lo "
                                     "sfondo intorno."))
        self.subj_auto.setChecked(bool(self.hints) and bool(self.hints.get("rect"))
                                  and bool(self.hints.get("auto", True)))
        self.subj_auto.toggled.connect(self._subject_auto)
        self.subj_auto.setEnabled(self.subj_detect.isChecked())  # 0.20.3: con la ricerca spenta il riquadro limita e basta
        r4.addWidget(self.subj_auto)
        r4.addStretch(1)
        v.addLayout(r4)
        self.subj_note = QLabel()
        self.subj_note.setWordWrap(True)
        self.subj_note.setObjectName("muted")
        v.addWidget(self.subj_note)
        self.subj_name = QLabel(tr("Soggetto"))
        f.addRow(self.subj_name, box)
        self.subj_box = box
        self._subject_state()

    def _subject_state(self):
        self._subject_note()
        # 0.20.3: la nota cambia lunghezza; dentro il modulo l'altezza non si riadattava e il testo usciva tagliato
        n = self.subj_note
        if n.width() > 60:
            n.setMinimumHeight(0)
            n.setMinimumHeight(n.heightForWidth(n.width()))

    def _subject_note(self):
        from ..core import subject

        hints = subject.has_hints(self.hints)
        self.subj_clear.setEnabled(subject.painted(self.hints))
        if not subject.detect_on(self.hints):  # 0.20.3: ricerca spenta
            self.subj_note.setText(tr("Ricerca automatica spenta: il soggetto parte vuoto. Dipingi con Tieni quello che "
                                      "deve restare (anche solo una parte); Togli cancella; il Riquadro limita la zona.")
                                   if not subject.painted(self.hints) or subject.last.get("empty") else
                                   tr("Ricerca automatica spenta: resta solo quello che hai dipinto con Tieni (verde a "
                                      "sinistra); Togli cancella. L'ultima pennellata vince."))
            return
        if not hints and subject.last.get("auto_failed") and (self.effect.currentData() == "sketch"):
            self.subj_note.setText(tr("Lo sfondo non si è trovato da solo (la foto è tutta disegnata): trascina un "
                                      "Riquadro intorno al soggetto, poi se serve usa Togli e Tieni."))
            return
        self.subj_note.setText(tr("Aiuti per il soggetto: trascina sulla foto originale un Riquadro intorno al soggetto, "
                                  "poi passa il pennello Togli su quello che deve sparire (ombre, oggetti dietro) e "
                                  "Tieni su quello che deve restare. Sulla foto a sinistra le parti tolte sono velate "
                                  "di rosso.") if not hints else
                               tr("Aiuti attivi. Le parti velate di rosso a sinistra spariscono: correggi con Tieni e "
                                  "Togli (l'ultima pennellata vince)."))

    def _subject_tool(self, key, on):
        if on:
            for k, b in self.subj_tools.items():
                if k != key and b.isChecked():
                    b.blockSignals(True)
                    b.setChecked(False)
                    b.blockSignals(False)
        v = getattr(self, "v_orig", None)
        if v is None:
            return
        v.hint_mode = key if on else None
        v.brush = 0.003 * self.subj_brush.value()
        v.setCursor(Qt.CrossCursor)

    def _subject_edges(self, on):
        v = getattr(self, "v_orig", None)
        if v is not None:
            v.edges = bool(on)

    def _subject_detect(self, on):
        """0.20.3: casella «Trova il soggetto da solo». Spenta: negli aiuti "detect": False (si salva con la foto)."""
        from ..core import subject

        if on:
            if isinstance(self.hints, dict):
                self.hints.pop("detect", None)
                if not subject.has_hints(self.hints):
                    self.hints = None
        else:
            h = self.hints if isinstance(self.hints, dict) else {"rect": None, "keep": [], "remove": []}
            h["detect"] = False
            self.hints = h
        v = getattr(self, "v_orig", None)
        if v is not None:
            v.detect = bool(on)
            v.hints = self.hints
            v.update()
        self.subj_auto.setEnabled(bool(on))
        self._subject_state()
        self._later()

    def _subject_auto(self, on):
        v = getattr(self, "v_orig", None)
        if v is not None:
            v.auto_rect = bool(on)
        if isinstance(self.hints, dict):
            self.hints["auto"] = bool(on)
            if v is not None:
                v.hints = self.hints
            self._later()

    def _veil(self, rgb):
        """Velo rosso sulle parti che lo Schizzo del soggetto toglie, sulla foto originale a sinistra."""
        from ..core import subject

        v = self.v_orig
        eff = getattr(self, "effect", None)
        if eff is None or (eff.currentData() or "none") != "sketch" or rgb is None:
            v.veil = None
            return
        try:
            m = subject.subject_mask(rgb, self.hints)
        except Exception:  # noqa: BLE001  il velo è un aiuto: se non riesce, niente velo
            m = None
        if m is None:
            v.veil = None
            return
        h, w = m.shape
        rgba = np.zeros((h, w, 4), np.uint8)
        rgba[..., 0], rgba[..., 1], rgba[..., 2] = 235, 60, 60
        rgba[..., 3] = (np.clip(1.0 - m, 0, 1) * 130).astype(np.uint8)
        v.veil = QImage(rgba.data, w, h, 4 * w, QImage.Format_RGBA8888).copy()

    def _hints_changed(self):
        from ..core import subject

        h = self.v_orig.hints
        self.hints = h if subject.has_hints(h) else None
        self._subject_state()
        self._later()

    def clear_hints(self):
        # 0.20.3: si torna alla partenza della casella scelta (ricerca spenta = soggetto vuoto)
        on = self.subj_detect.isChecked()
        self.hints = None if on else {"rect": None, "keep": [], "remove": [], "detect": False}
        if getattr(self, "v_orig", None) is not None:
            self.v_orig.hints = self.hints
            self.v_orig.update()
        self._subject_state()
        self._later()

    def _effect_changed(self, *_):
        """Cursori dell'effetto: visibili solo con un effetto; la direzione solo per le righe."""
        from ..core import photo_fx

        key = self.effect.currentData() or "none"
        _lab, has_angle, det = photo_fx.EFFECTS.get(key, photo_fx.EFFECTS["none"])
        on = key != "none"
        for name, w, vl in self.fx_rows:
            for x in (name, w, vl):
                x.setVisible(on)
        self.fx_detail_name.setText(det or tr("Dettaglio"))
        self.fx_angle.setVisible(on and has_angle)
        self.fx_angle_name.setVisible(on and has_angle)
        sk = key == "sketch"
        self.subj_box.setVisible(sk)
        self.subj_name.setVisible(sk)
        if not sk:
            for b in self.subj_tools.values():
                b.setChecked(False)

    def _tab(self, *_):
        vec = self.tabs.currentIndex() == 1
        self.ok_btn.setText(tr("Crea linee e riempimenti") if vec else tr("Applica alla foto"))
        self.v_res.title = tr("Linee e riempimenti · rotella per lo zoom") if vec else tr("Come verrà incisa · rotella per lo zoom")
        self._later()

    def settings(self):
        return photo.PhotoSettings(crop=self.crop, rotate=self.rotate, flip=self.flip.isChecked(),
                                   bg_remove=self.bg.isChecked(), bg_tolerance=float(self.bg_tol.value()),
                                   denoise=float(self.noise.value()), auto_levels=self.auto.isChecked(),
                                   local_contrast=float(self.local.value()), sharpen=float(self.sharp.value()),
                                   mask=self.mask.currentData(), edge_fade=float(self.fade.value()),
                                   effect=self.effect.currentData() or "none",
                                   effect_strength=float(self.fx_strength.value()),
                                   effect_detail=float(self.fx_detail.value()),
                                   effect_angle=int(self.fx_angle.currentData() or 0),
                                   # la larghezza serve solo agli effetti (misure di righe e punti in mm)
                                   width_mm=float(self.width_mm.value()) if self.effect.currentData() not in
                                   (None, "none") else 0.0,
                                   subject_hints=self.hints)

    def adjust(self):
        return dict(brightness=float(self.bri.value()), contrast=float(self.con.value()), gamma=self.gam.value() / 100.0)

    def _halftone_changed(self, *_):
        """Cella, angolo e dimensione del punto si vedono solo con le mezzetinte, con sotto le misure dei punti."""
        on = self.dither.currentData() == "halftone"
        for w in self._ht_rows:
            self._form.setRowVisible(w, on)
        self.hnote.setText(halftone_note(self.hcell.value(), self.hsize.value(), self.dpi.value()) if on else "")

    def layer_values(self):
        lv = dict(dither=self.dither.currentData(), dpi=float(self.dpi.value()), negative=self.neg.isChecked(),
                  burn_curve=self.learned.currentData() or "")
        if lv["dither"] == "halftone":  # con gli altri metodi il retino del livello resta com'è
            lv.update(halftone_cell=float(self.hcell.value()), halftone_angle=float(self.hangle.value()),
                      halftone_size=float(self.hsize.value()))
        pw = self.learned_powers()
        if pw is not None and self.learned_pw.isChecked():
            lv["power_min"], lv["power_max"] = pw
        return lv

    def halftone_values(self, lv):
        """Il retino per l'anteprima: quello scelto qui se il metodo è «Mezzetinte», altrimenti quello del livello."""
        cs = self.cs
        return dict(halftone_cell=lv.get("halftone_cell", cs.halftone_cell),
                    halftone_angle=lv.get("halftone_angle", cs.halftone_angle),
                    halftone_size=lv.get("halftone_size", cs.halftone_size))

    def learned_curve(self):
        from ..core import burn_curve

        uid = self.learned.currentData() if hasattr(self, "learned") else ""
        c = burn_curve.get(uid) if uid else None
        return c if c is not None and c.ok else None

    def learned_powers(self):
        """Potenze consigliate per il materiale imparato (minima, massima) alla velocità del livello, o None."""
        c = self.learned_curve()
        if c is None:
            return None
        sug = c.suggest(self.cs.speed, 25.4 / max(float(self.dpi.value()), 10.0), self.cs.passes)
        if sug is None:
            return None
        if self.dither.currentData() != "grayscale":
            return (self.cs.power_min, sug["dark"])
        return (sug["start"], sug["dark"])

    def _learned_changed(self, *_):
        from .. import units

        c = self.learned_curve()
        pw = self.learned_powers()
        self.learned_pw.setVisible(pw is not None)
        self.learned_note.setVisible(c is not None)
        if pw is None:
            self.learned_pw.setChecked(False)
            return
        self.learned_pw.setText(tr("Usa la potenza consigliata: {0:g}–{1:g} %", pw[0], pw[1]))
        sug = c.suggest(self.cs.speed, 25.4 / max(float(self.dpi.value()), 10.0), self.cs.passes)
        note = tr("Livello: {0:g}–{1:g} % a {2}.", self.cs.power_min, self.cs.power_max, units.fmt(self.cs.speed))
        if sug and sug.get("slow"):
            note += " " + tr("Per il nero più scuro serve una velocità di circa {0}.", units.fmt(sug["slow"]))
        self.learned_note.setText(note)

    def _powers(self):
        """(minima, massima) usate dall'anteprima: quelle consigliate se spuntate, altrimenti quelle del livello."""
        pw = self.learned_powers()
        if pw is not None and self.learned_pw.isChecked():
            return pw
        return (self.cs.power_min, self.cs.power_max)

    def vector_params(self):
        return dict(tones=self.tones.value(), detail=self.v_detail.value() / 100.0, smooth=self.v_smooth.value() / 100.0,
                    outlines=self.v_outline.isChecked(), edges=self.v_edges.isChecked(),
                    min_size_mm=self.v_speck.value() / 100.0, keep=self.v_keep.isChecked())

    @staticmethod
    def _stretch_now(original, st, size_mm):
        """Di quanto la foto sul piano è più alta (o più bassa) di come la vorrebbero i suoi pixel: 1 = proporzionata."""
        w_px, h_px = original.size
        if int(st.rotate) % 180 == 90:
            w_px, h_px = h_px, w_px
        a, c, b, d = photo.crop_px((h_px, w_px), st.crop)
        if min(b - a, d - c, size_mm[0], size_mm[1]) <= 0:
            return 1.0
        k = (size_mm[1] / size_mm[0]) / ((d - c) / (b - a))
        return k if 0.02 < k < 50 else 1.0

    def target_size(self, processed):
        """(larghezza, altezza) in mm della foto preparata.
        0.23.6: se ritaglio, rotazione e larghezza sono quelli di partenza, le misure restano esattamente quelle che la
        foto ha sul piano. Se cambia la larghezza, il ritaglio o la rotazione, l'altezza segue le proporzioni dei pixel
        (come prima) tenendo lo stesso stiramento che la foto aveva; girata di 90°, lo stiramento gira con lei."""
        w = self.width_mm.value()
        typed = abs(w - round(self.size_mm[0], 1)) > 1e-6  # la persona ha scritto un'altra larghezza
        if not typed:
            w = self.size_mm[0]
        geom = (tuple(float(v) for v in self.crop), int(self.rotate) % 360)
        if not typed and geom == self._geom0:
            return self.size_mm[0], self.size_mm[1]
        turned = (geom[1] - self._geom0[1]) % 180 == 90
        k = 1.0 / self._stretch if turned else self._stretch
        return w, w * processed.height / max(processed.width, 1) * k

    def mode(self):
        return self._mode

    # ------------------------------------------------------------------ anteprime
    def _show_original(self):
        g, _a = photo.to_gray(self.prev_src)
        if self.prev_src.mode not in ("L", "1"):
            rgb = photo.orient(np.asarray(self.prev_src.convert("RGB")), self.rotate, self.flip.isChecked())
            img = _qimage_rgb(rgb)
        else:
            rgb = photo.orient(g, self.rotate, self.flip.isChecked())
            img = _qimage_gray(rgb)
        self.v_orig.qimg = img
        self._veil(np.asarray(rgb))
        self.v_orig.update()

    def _refresh(self):
        self._show_original()
        st = self.settings()
        try:
            proc = photo.process(self.prev_src, st)
        except Exception as ex:  # noqa: BLE001
            self.info.setText(tr("Errore: {0}", ex))
            return
        empty = False
        if st.effect == "sketch":
            from ..core import subject

            self._subject_state()  # dice se lo sfondo non si è trovato da solo
            empty = bool(subject.last.get("empty"))  # 0.20.3: ricerca spenta e niente dipinto con Tieni
        self.v_res.message = tr("Dipingi con Tieni il soggetto sulla foto a sinistra: per ora non c'è niente da "
                                "incidere") if empty else ""
        a = self.adjust()
        w_mm, h_mm = self.target_size(proc)
        dpi = float(self.dpi.value())
        dots = photo.dots_count(w_mm, h_mm, dpi)
        self.size_lab.setText(tr("× {0:.1f} mm", h_mm))
        self.dots_lab.setText(tr("{0:.1f} milioni di punti · {1:.0f} righe", dots / 1e6, h_mm / (25.4 / dpi)))
        x0, y0, x1, y1 = st.crop
        self.crop_lab.setText(tr("nessuno") if st.crop == (0.0, 0.0, 1.0, 1.0) else
                              tr("{0:.0f}% × {1:.0f}%", (x1 - x0) * 100, (y1 - y0) * 100))
        self.v_res.detail = None
        self._res_ctx = None
        if self.tabs.currentIndex() == 1:
            self._refresh_vectors(proc, w_mm, h_mm, a)
            return
        self.v_res.paths = []
        self.v_res.faint = False
        lv = self.layer_values()
        k = 1.0
        try:
            if self.real.isChecked():
                full = self._full_proc(st)  # punti veri: serve la foto vera
                dots_img, k = photo.engrave_preview(full, w_mm, h_mm, dpi, lv["dither"], negative=lv["negative"],
                                                    region=(0.4, 0.4, 0.6, 0.6), **self.halftone_values(lv), **a)
                self.v_res.note = tr("zona centrale 1:1")
            else:
                dots_img, k = photo.engrave_preview(proc, w_mm, h_mm, dpi, lv["dither"], negative=lv["negative"],
                                                    **self.halftone_values(lv), **a)
                self.v_res.note = tr("ridotta") if k < 0.999 else ""
        except Exception as ex:  # noqa: BLE001
            self.info.setText(tr("Errore: {0}", ex))
            return
        self.v_res.qimg = self._tint(dots_img, lv["negative"])
        self._res_ctx = dict(st=st, w_mm=w_mm, h_mm=h_mm, dpi=dpi, lv=lv, a=a, k=k, real=self.real.isChecked(),
                             note=self.v_res.note)
        self.v_res.update()
        if self.v_res.zoom > 1.001:
            self._dtimer.start()
        self.info.setText(tr("{0} · {1:.1f} × {2:.1f} mm · {3:.0f} dpi", DITHER_LABELS[lv["dither"]], w_mm, h_mm, dpi))

    def _tint(self, dots_img, negative):
        c = self.learned_curve()
        if c is not None:  # risultato previsto sul materiale imparato: risposta e colori misurati
            from ..core import burn_curve

            iv = 25.4 / max(float(self.dpi.value()), 10.0)
            pmin, pmax = self._powers()
            q = np.clip(dots_img.astype(np.float64), 0.0, 1.0)
            if self.dither.currentData() == "grayscale":
                pw = np.where(q > 0, c.tone_map(q, self.cs.speed, iv, pmin, pmax, self.cs.passes), 0.0)
            else:
                pw = np.where(q > 0.5, pmax, 0.0)
            e = burn_curve.energy(1.0, self.cs.speed, iv, self.cs.passes) * pw
            return _qimage_rgb(c.color(c.dark(e)))
        bg, ink = MATERIAL_TINT[negative]
        bg, ink = np.float32(bg), np.float32(ink)
        return _qimage_rgb(bg + (ink - bg) * dots_img[..., None])

    def _full_proc(self, st):
        """La foto vera elaborata (serve per i punti veri); tenuta finché le regolazioni non cambiano."""
        key = repr(sorted(st.to_dict().items()))
        if self._full_cache[0] != key:
            self._full_cache = (key, photo.process(self.original, st))
        return self._full_cache[1]

    DETAIL_MAX_DOTS = 2_500_000

    def _refresh_detail(self):
        """Zoom sull'anteprima ridotta: la zona visibile si ricalcola alla risoluzione vera del livello."""
        v, ctx = self.v_res, self._res_ctx
        if ctx is None or v.zoom <= 1.001 or ctx["real"] or ctx["k"] >= 0.999 or self.tabs.currentIndex() != 0:
            v.detail = None
            if ctx is not None:
                v.note = ctx["note"]
            v.update()
            return
        x0, y0, x1, y1 = v.visible_region()
        mx, my = (x1 - x0) * 0.1, (y1 - y0) * 0.1  # un po' di margine: spostandosi di poco è già pronto
        reg = (max(0.0, x0 - mx), max(0.0, y0 - my), min(1.0, x1 + mx), min(1.0, y1 + my))
        n = photo.dots_count(ctx["w_mm"], ctx["h_mm"], ctx["dpi"]) * (reg[2] - reg[0]) * (reg[3] - reg[1])
        if n > self.DETAIL_MAX_DOTS:  # ancora troppo lontano: resta l'anteprima ridotta
            v.detail = None
            v.note = tr("ridotta · ingrandisci ancora per i punti veri")
            v.update()
            return
        lv, a = ctx["lv"], ctx["a"]
        try:
            dots, _k = photo.engrave_preview(self._full_proc(ctx["st"]), ctx["w_mm"], ctx["h_mm"], ctx["dpi"], lv["dither"],
                                             negative=lv["negative"], region=reg, **self.halftone_values(lv), **a)
        except Exception:  # noqa: BLE001 — resta l'anteprima ridotta
            return
        v.detail = (self._tint(dots, lv["negative"]), reg)
        v.note = tr("punti veri")
        v.update()

    def _refresh_vectors(self, proc, w_mm, h_mm, a):
        p = self.vector_params()
        try:
            r = photo.to_vectors(proc, w_mm, h_mm, tones=p["tones"], detail=p["detail"], smooth=p["smooth"],
                                 outlines=p["outlines"], edges=p["edges"], min_size_mm=p["min_size_mm"], **a)
        except Exception as ex:  # noqa: BLE001
            self.v_info.setText(tr("Errore: {0}", ex))
            return
        paths = []
        n = len(r["fills"])
        for i, (path, dark) in enumerate(r["fills"]):
            col = QColor.fromHsvF(0.07, 0.75, max(0.25, 0.95 - 0.6 * (i + 1) / max(n, 1)))
            paths.append((path, col, True))
        if r["outline"] is not None:
            paths.append((r["outline"], QColor(LAYER_COLORS[1]), False))
        if r["edges"] is not None:
            paths.append((r["edges"], QColor(LAYER_COLORS[3]), False))
        from ..core import imaging

        g = imaging.gray_on_white(proc)  # 0.23.16: con la trasparenza, composta sul bianco
        self.v_res.qimg = _qimage_gray(g)
        self.v_res.faint = True
        self.v_res.paths = paths
        self.v_res.mm = (w_mm, h_mm)
        self.v_res.note = ""
        self.v_res.update()
        self._vectors = r
        self.info.setText(tr("{0:.1f} × {1:.1f} mm · i colori mostrano le fasce: più scuro = più potenza", w_mm, h_mm))
        self.v_info.setText(tr("{0} fasce di riempimento", n) + (tr(" · contorno") if r["outline"] is not None else "")
                            + (tr(" · linee dei dettagli") if r["edges"] is not None else ""))

    # ------------------------------------------------------------------ uscita
    def _make_test(self):
        self._mode = "test"
        self.accept()

    def _accept(self):
        self._mode = "vector" if self.tabs.currentIndex() == 1 else "image"
        self.accept()
