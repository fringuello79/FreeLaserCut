# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Vettorizza immagine: anteprima dal vivo dei tracciati sopra la foto."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QTransform
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout,
    QWidget,
)

from ..core import imaging, trace
from ..core.document import LAYER_COLORS
from ..theme import C
from . import style
from .widgets import section
from freelasercut.i18n import tr  # noqa: E402


class _View(QWidget):
    """Anteprima. 0.23.16 (rapporto AB59): rotella = ingrandisce dove sta il mouse, trascinare = sposta, doppio clic =
    tutta l'immagine; con «Solo una zona» si trascina un rettangolo e si vettorizza solo quello."""

    zone_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(520, 420)
        self.setMouseTracking(True)
        self.qimg = None
        self.w = self.h = 1.0
        self.path = None
        self.show_img = True
        self.color = QColor("#FF3B30")
        self.zoom = 1.0  # 1 = tutta l'immagine nella finestra
        self.center = None  # (x, y) mm locali al centro della vista; None = centro dell'immagine
        self.zone = None  # (x0, y0, x1, y1) mm locali, Y su
        self.picking = False  # trascinando con il tasto sinistro si sceglie la zona invece di spostare
        self._drag = None

    # ---------------------------------------------------------------- vista
    def _fit_k(self):
        m = 14
        return max(1e-6, min((self.width() - 2 * m) / self.w, (self.height() - 2 * m) / self.h))

    def scale(self):
        return self._fit_k() * self.zoom

    def _center(self):
        return self.center if self.center is not None else (self.w / 2, self.h / 2)

    def to_screen(self, x, y):
        k = self.scale()
        cx, cy = self._center()
        return QPointF(self.width() / 2 + (x - cx) * k, self.height() / 2 - (y - cy) * k)

    def to_mm(self, pt):
        k = self.scale()
        cx, cy = self._center()
        return cx + (pt.x() - self.width() / 2) / k, cy - (pt.y() - self.height() / 2) / k

    def set_zoom(self, z, anchor=None):
        """Ingrandimento da 1 a 40, tenendo fermo sotto il mouse il punto `anchor` (in pixel della vista)."""
        z = max(1.0, min(40.0, float(z)))
        if anchor is not None:
            ax, ay = self.to_mm(anchor)
        self.zoom = z
        if anchor is not None:
            k = self.scale()
            self.center = (ax - (anchor.x() - self.width() / 2) / k, ay + (anchor.y() - self.height() / 2) / k)
        self._clamp()
        self.update()

    def reset_view(self):
        self.zoom, self.center = 1.0, None
        self.update()

    def _clamp(self):
        if self.zoom <= 1.0:
            self.center = None
            return
        cx, cy = self._center()
        self.center = (min(max(cx, 0.0), self.w), min(max(cy, 0.0), self.h))

    def _clip(self, x, y):
        return min(max(x, 0.0), self.w), min(max(y, 0.0), self.h)

    # ---------------------------------------------------------------- mouse
    def wheelEvent(self, e):
        steps = e.angleDelta().y() / 120.0
        if steps:
            self.set_zoom(self.zoom * (1.25 ** steps), e.position())
        e.accept()

    def mouseDoubleClickEvent(self, e):
        self.reset_view()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.picking:
            self._drag = ("zone", self._clip(*self.to_mm(e.position())))
            self.zone = None
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton, Qt.RightButton):
            self._drag = ("pan", e.position(), self._center())
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        d = self._drag
        if d is None:
            return
        if d[0] == "zone":
            x0, y0 = d[1]
            x1, y1 = self._clip(*self.to_mm(e.position()))
            self.zone = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        else:
            k = self.scale()
            dx, dy = e.position().x() - d[1].x(), e.position().y() - d[1].y()
            self.center = (d[2][0] - dx / k, d[2][1] + dy / k)
            self._clamp()
        self.update()

    def mouseReleaseEvent(self, e):
        d, self._drag = self._drag, None
        self.unsetCursor()
        if d is not None and d[0] == "zone":
            z = self.zone
            if z is not None and (z[2] - z[0] < 1.0 or z[3] - z[1] < 1.0):  # un clic, non un rettangolo
                self.zone = None
            self.update()
            self.zone_changed.emit()

    # ---------------------------------------------------------------- disegno
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(C["bg"]))
        k = self.scale()
        tl = self.to_screen(0.0, self.h)
        target = QRectF(tl.x(), tl.y(), self.w * k, self.h * k)
        p.fillRect(target, QColor("white"))
        if self.qimg is not None and self.show_img:
            p.setOpacity(0.35)
            p.drawImage(target, self.qimg)
            p.setOpacity(1.0)
        if self.path is not None:
            tf = QTransform.fromScale(k, -k) * QTransform.fromTranslate(tl.x(), tl.y() + self.h * k)
            pen = QPen(self.color, 1.4)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setTransform(tf)
            p.drawPath(self.path)
            p.resetTransform()
        if self.zone is not None:
            a, b = self.to_screen(self.zone[0], self.zone[3]), self.to_screen(self.zone[2], self.zone[1])
            r = QRectF(a, b).normalized()
            pen = QPen(QColor(C["accent"]), 1.5, Qt.DashLine)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
        p.end()


class TraceDialog(QDialog):
    """`shape` è l'ImageShape, `pil` la sua immagine. values() -> (path locale, layer, tieni immagine)."""

    def __init__(self, shape, pil, current_layer=1, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Vettorizza immagine"))
        self.shape = shape
        dark = imaging.to_dark(pil)
        self.dark = imaging.adjust_alpha(dark, imaging.alpha_of(pil), shape.brightness, shape.contrast, shape.gamma)
        self.auto_t = trace.otsu(self.dark)
        self.result = None
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        h.addLayout(left, 0)
        left.addWidget(section(tr("Vettorizzazione")))
        f = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItem(tr("Contorno delle zone scure"), "outline")
        self.mode.addItem(tr("Linea centrale dei tratti"), "centerline")
        self.mode.setToolTip(tr("Linea centrale: scritte a mano, firme e disegni a tratto diventano una linea sola, "
                             "incisa in una passata"))
        f.addRow(tr("Modo"), self.mode)
        self.auto = QCheckBox(tr("Automatica"))
        self.auto.setChecked(True)
        self.thr = self._slider(1, 99, int(self.auto_t * 100))
        self.thr_lab = QLabel("")
        trow = QHBoxLayout()
        trow.addWidget(self.thr, 1)
        trow.addWidget(self.thr_lab)
        trow.addWidget(self.auto)
        f.addRow(tr("Soglia"), trow)
        self.invert = QCheckBox(tr("Inverti (traccia le zone chiare)"))
        f.addRow("", self.invert)
        self.detail = self._slider(0, 100, 60)
        f.addRow(tr("Dettaglio"), self.detail)
        self.smooth = self._slider(0, 100, 50)
        f.addRow(tr("Morbidezza"), self.smooth)
        self.corner = self._slider(20, 120, 55)
        self.corner.setToolTip(tr("Sotto questo angolo di svolta un vertice resta uno spigolo vivo"))
        f.addRow(tr("Spigoli"), self.corner)
        self.speck = self._slider(0, 300, 30)
        self.speck_lab = QLabel("")
        sr = QHBoxLayout()
        sr.addWidget(self.speck, 1)
        sr.addWidget(self.speck_lab)
        f.addRow(tr("Ignora macchie"), sr)
        self.layer = QComboBox()
        for i, col in enumerate(LAYER_COLORS):
            self.layer.addItem(style.icon("rect", col, 14), f"C{i:02d}", i)
        self.layer.setCurrentIndex(max(0, min(current_layer, len(LAYER_COLORS) - 1)))
        f.addRow(tr("Livello"), self.layer)
        self.keep = QCheckBox(tr("Tieni l'immagine"))
        self.keep.setChecked(True)
        f.addRow("", self.keep)
        self.show_img = QCheckBox(tr("Mostra la foto sotto"))
        self.show_img.setChecked(True)
        f.addRow("", self.show_img)
        left.addLayout(f)
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        left.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Crea i tracciati"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        left.addWidget(bb)
        self.view = _View()
        self.view.w, self.view.h = shape.w, shape.h
        g = np.clip((1.0 - self.dark) * 255, 0, 255).astype(np.uint8)
        self._g = np.ascontiguousarray(g)
        self.view.qimg = QImage(self._g.data, g.shape[1], g.shape[0], g.shape[1], QImage.Format_Grayscale8)
        right = QVBoxLayout()
        right.addWidget(self.view, 1)
        zr = QHBoxLayout()
        self.b_zone = QPushButton(tr("Solo una zona"))
        self.b_zone.setCheckable(True)
        self.b_zone.setToolTip(tr("Trascina un rettangolo sull'anteprima: si vettorizza solo quella parte, con più "
                                  "dettaglio"))
        self.b_all = QPushButton(tr("Tutta l'immagine"))
        self.b_fit = QPushButton(tr("Vedi tutto"))
        self.b_fit.setToolTip(tr("Torna a vedere tutta l'immagine (anche con un doppio clic)"))
        zr.addWidget(self.b_zone)
        zr.addWidget(self.b_all)
        zr.addStretch(1)
        zr.addWidget(self.b_fit)
        right.addLayout(zr)
        self.view_help = QLabel(tr("Rotella: ingrandisci · trascina: sposta · doppio clic: vedi tutto"))
        self.view_help.setObjectName("muted")
        self.view_help.setWordWrap(True)
        right.addWidget(self.view_help)
        h.addLayout(right, 1)
        self.b_zone.toggled.connect(self._zone_mode)
        self.b_all.clicked.connect(self.clear_zone)
        self.b_fit.clicked.connect(self.view.reset_view)
        self.view.zone_changed.connect(self._zone_done)
        self.b_all.setEnabled(False)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(220)
        self.timer.timeout.connect(self._run)
        for w in (self.thr, self.detail, self.smooth, self.corner, self.speck):
            w.valueChanged.connect(self._later)
        self.thr.sliderPressed.connect(lambda: self.auto.setChecked(False))
        for w in (self.auto, self.invert):
            w.toggled.connect(self._later)
        self.mode.currentIndexChanged.connect(self._mode)
        self.layer.currentIndexChanged.connect(self._color)
        self.show_img.toggled.connect(lambda on: (setattr(self.view, "show_img", on), self.view.update()))
        self.resize(1080, 620)
        self._color()
        self._run()

    @staticmethod
    def _slider(lo, hi, val):
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(val)
        return s

    def _mode(self):
        if self.mode.currentData() == "centerline":
            self.corner.setValue(70)
        self._later()

    def _color(self):
        self.view.color = QColor(LAYER_COLORS[self.layer.currentData()])
        self.view.update()

    def _later(self, *_):
        self.timer.start()

    def _zone_mode(self, on):
        self.view.picking = on
        self.view.setCursor(Qt.CrossCursor) if on else self.view.unsetCursor()
        self.view_help.setText(tr("Trascina un rettangolo sulla parte da vettorizzare") if on else
                               tr("Rotella: ingrandisci · trascina: sposta · doppio clic: vedi tutto"))

    def _zone_done(self):
        self.b_zone.setChecked(False)
        self.b_all.setEnabled(self.view.zone is not None)
        self._later()

    def set_zone(self, zone):
        """Zona da vettorizzare (x0, y0, x1, y1) in mm dell'immagine, Y su; None = tutta (serve anche alle prove)."""
        self.view.zone = None if zone is None else tuple(float(v) for v in zone)
        self._zone_done()

    def clear_zone(self):
        self.set_zone(None)

    def params(self):
        t = None if self.auto.isChecked() else self.thr.value() / 100.0
        return dict(mode=self.mode.currentData(), threshold=t, invert=self.invert.isChecked(),
                    detail=self.detail.value() / 100.0, smooth=self.smooth.value() / 100.0,
                    min_size_mm=self.speck.value() / 100.0, corner_deg=float(self.corner.value()),
                    area=self.view.zone)

    def _run(self):
        p = self.params()
        self.speck_lab.setText(tr("{0:.2f} mm", p['min_size_mm']))
        try:
            path, info = trace.trace(self.dark, self.shape.w, self.shape.h, **p)
        except Exception as ex:  # noqa: BLE001
            self.info.setText(tr("Errore: {0}", ex))
            return
        if self.auto.isChecked():
            self.thr.blockSignals(True)
            self.thr.setValue(int(round(info["threshold"] * 100)))
            self.thr.blockSignals(False)
        self.thr_lab.setText(f"{info['threshold'] * 100:.0f}%")
        self.result = path
        self.view.path = path
        self.view.update()
        self.info.setText(tr("{0} tracciati · {1} nodi", info['curves'], info['nodes'])
                          + (" · " + tr("solo la zona scelta") if self.view.zone is not None else ""))

    def values(self):
        if self.timer.isActive():
            self.timer.stop()
            self._run()
        return self.result, self.layer.currentData(), self.keep.isChecked()
