# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Pannelli di progettazione: barra numerica, tavolozza livelli, livelli/impostazioni di taglio, proprietà forma."""
import math

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QTransform
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSlider, QSpinBox, QStyledItemDelegate, QTabWidget,
    QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core import ops, text as textmod
from ..core import shapes_lib
from .. import heartbeat
from ..core.document import (
    DITHER_LABELS, DITHERS, IMAGE_STARTS, LAYER_COLORS, MODE_LABELS, MODES, EllipseShape, GroupShape, ImageShape, PathShape,
    CodeShape, PolygonShape, RectShape, SpecialShape, TextPathShape, TextShape,
)
from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402
from .. import units


def shape_icon(key, size=34, color=None):
    """Icona di una forma della galleria, disegnata dalla forma vera."""
    from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap

    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    asp = shapes_lib.natural_aspect(key)
    w, h = (1.0, 1.0 / asp) if asp >= 1 else (asp, 1.0)
    path = shapes_lib.make(key, w, h, shapes_lib.default_param(key))
    m = size * 0.1
    k = (size * 2 - 2 * m)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(size - w * k / 2, size + h * k / 2)
    p.scale(k, -k)
    col = QColor(color or C["text"])
    pen = QPen(col, 0)
    pen.setCosmetic(True)
    pen.setWidthF(2.4)
    p.setPen(pen)
    fill = QColor(col)
    fill.setAlpha(45 if key not in shapes_lib.OPEN_SHAPES else 0)
    p.setBrush(fill)
    p.drawPath(path)
    p.end()
    return QIcon(pm)
from ..theme import C, css
from . import style
from .canvas import TOOL_LAYER_COLOR
from .editor import TOOL_LAYER
from .widgets import AnchorPicker, NumField, Swatch, halftone_note, halftone_size_tip, hline, row, section


# ======================================================================= barra numerica
def arrow_step():
    """0.19.6: passo di un clic sulle freccette dei campi X, Y, L, A, R e rotazione (Preferenze), di partenza 0,1."""
    from ..settings_store import app_settings

    try:
        return float(app_settings().value("num_arrow_step", 0.1))
    except (TypeError, ValueError):
        return 0.1


def saved_anchor():
    """0.20.6: punto di riferimento della barra numerica scelto l'ultima volta (rapporto FLC-20261118-1022-7487:
    «torna al valore iniziale a ogni avvio»). Di partenza il centro (4); un valore rovinato torna al centro."""
    from ..settings_store import app_settings

    try:
        v = int(app_settings().value("num_anchor", 4))
    except (TypeError, ValueError):
        return 4
    return v if 0 <= v <= 8 else 4


def save_anchor(v):
    from ..settings_store import app_settings

    app_settings().setValue("num_anchor", int(v))


class _PctField(NumField):
    """0.23.3: casella della scala in percentuale. Solo testo scritto + Invio: frecce della tastiera e rotella non
    cambiano niente (sulle altre caselle cambiano la misura di un passo, qui scalerebbero la forma a ogni scatto).
    0.25.0: due freccette da cliccare, 1 % a scatto (Maiusc 10 %)."""

    stepped = Signal(int)

    def nudge(self, direction, big=False):
        self.stepped.emit(int(direction) * (10 if big else 1))

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            e.accept()
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e):
        e.ignore()


class NumericBar(QToolBar):
    """Posizione, misure e rotazione della selezione, più i comandi rapidi sulla selezione.

    Campi bassi (18 px) con l'unità scritta dentro (mm), lucchetto piccolo, a destra il livello
    della selezione e "centra sul piano"."""

    FIELD_H = 18

    def __init__(self, editor, canvas):
        super().__init__(tr("Posizione e dimensioni"))
        self.setObjectName("numeric")
        self.setMovable(False)
        self.setIconSize(QSize(14, 14))
        self.ed = editor
        self.cv = canvas
        self.anchor = AnchorPicker(saved_anchor(), cell=5, gap=2)
        self.anchor.setToolTip(tr("Punto di riferimento per posizione, scala e rotazione"))
        self.anchor.setProperty("help_key", "num:anchor")
        self.anchor.changed.connect(save_anchor)  # 0.20.6: resta l'ultimo scelto anche dopo il riavvio
        self.anchor.changed.connect(lambda _: self.refresh())
        self.addWidget(self.anchor)
        # 0.20.3: ogni campo è largo quanto serve al numero più lungo che ci si aspetta (NumField.fit_text; «8» = una
        # cifra). Dalla 0.19.6 le freccette toglievano 10 px e la prima cifra di «310.33 mm» usciva tagliata.
        # Classica (il posto c'è: lo cede la scritta del tipo di forma, in fondo): quattro cifre intere, o tre con il
        # segno. Banco (barra stretta, vedi set_compact): tre cifre intere.
        self._fits = []
        self.fx = self._field("X", suffix=" mm", help_key="num:x", fit=("8888.88 mm", "-888.88 mm"), tight=("888.88 mm",))
        self.fy = self._field("Y", suffix=" mm", help_key="num:y", fit=("8888.88 mm", "-888.88 mm"), tight=("888.88 mm",))
        self.addSeparator()
        self.fw = self._field("L", suffix=" mm", minimum=0.001, help_key="num:w", fit=("8888.88 mm",), tight=("888.88 mm",))
        self.lock = QToolButton()
        self.lock.setObjectName("minilock")
        self.lock.setCheckable(True)
        self.lock.setChecked(True)
        self.lock.setFixedSize(20, 20)  # 0.23.10 (Ale): un po' più grande (prima 18 e 12)
        self.lock.setIconSize(QSize(14, 14))
        self.lock.setProperty("help_key", "num:lock")
        self.lock.toggled.connect(self._lock_icon)
        self._lock_icon(True)
        self.addWidget(self.lock)
        self.fh = self._field("A", suffix=" mm", minimum=0.001, help_key="num:h", fit=("8888.88 mm",), tight=("888.88 mm",))
        # 0.23.3: scala in percentuale (domanda di un utente: «scalare tutto il progetto di una percentuale»). Subito dopo
        # L 🔒 A, dove si cercano le misure. Stretta, senza etichetta e senza freccette, mostra sempre «100 %».
        self.fpct = self._pct_field()
        self.fw.percent_ok = self.fh.percent_ok = True  # anche in L e A: «150%» = una volta e mezza la misura attuale
        # 0.18.2: raggio degli angoli accanto alle misure (rettangoli, poligoni e stelle), più i quattro angoli
        # 0.20.5: per i rettangoli anche negativo = angoli raccordati verso l'interno (il limite lo dà set_radius)
        self.frad = self._field("R", suffix=" mm", width=66, minimum=-1000.0, step=0.5, help_key="num:radius",
                                fit=("888.88 mm",), tight=("88.88 mm",))
        self.btn_corners = QToolButton()
        self.btn_corners.setObjectName("minilock")
        self.btn_corners.setFixedSize(18, 18)
        self.btn_corners.setIconSize(QSize(12, 12))
        self.btn_corners.setIcon(style.icon("corners", C["muted"], 14, active=C["accent_hi"]))
        self.btn_corners.setToolTip(tr("Un raggio per ogni angolo del rettangolo"))
        self.btn_corners.setProperty("help_key", "num:corners")
        self.btn_corners.clicked.connect(self.open_corners)
        self.addWidget(self.btn_corners)
        self.corners = CornerPopup(self)
        self.addSeparator()
        self.fr = self._field("↻", decimals=2, suffix="°", step=1.0, width=58, help_key="num:rot", fit=("-888.88°",),
                              tight=("-888.88°",))
        self.addSeparator()
        # ---- comandi rapidi sulla selezione (spazio libero a destra)
        lab = QLabel(tr("Livello"))
        lab.setObjectName("numlabel")
        self.addWidget(lab)
        self.layer_combo = QComboBox()
        self.layer_combo.setObjectName("numcombo")
        self.layer_combo.setFixedHeight(self.FIELD_H + 2)
        self.layer_combo.setMinimumWidth(118)
        self.layer_combo.setToolTip(tr("Livello della selezione: scegline un altro per spostarla (o per i nuovi disegni)"))
        self.layer_combo.setProperty("help_key", "num:layer")
        self.layer_combo.activated.connect(self._layer_picked)
        self.addWidget(self.layer_combo)
        self.btn_center = QToolButton()
        self.btn_center.setIcon(style.icon("move"))
        self.btn_center.setToolTip(tr("Centra la selezione sul piano di lavoro"))
        self.btn_center.setProperty("help_key", "num:center")
        self.btn_center.clicked.connect(self._center_on_bed)
        self.addWidget(self.btn_center)
        self.addSeparator()
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.info.setStyleSheet(f"color:{C['muted']}; padding-left:6px;")
        self.addWidget(self.info)
        self.fx.committed.connect(lambda v: self._move("x", v))
        self.fy.committed.connect(lambda v: self._move("y", v))
        self.fw.committed.connect(lambda v: self._size("w", v))
        self.fh.committed.connect(lambda v: self._size("h", v))
        self.fr.committed.connect(self._rotate)
        self.frad.committed.connect(self.set_radius)
        editor.selection_changed.connect(self.refresh)
        editor.changed.connect(self.refresh)
        editor.live.connect(self.refresh)
        canvas.nodes_changed.connect(self.refresh)
        self._layer_names = None
        self.refresh()

    def _lock_icon(self, on):
        # 0.23.10 (Ale): chiuso come prima; aperto tutto verde (fondo verde, lucchetto bianco), che si veda subito
        self.lock.setIcon(style.icon("lock" if on else "unlock", C["accent_hi"] if on else "#FFFFFF", 16,
                                     active=C["accent_hi"]))
        self.lock.setProperty("aperto", not on)
        # sul pulsante stesso: vale in Classica e nel Banco, con il tema scuro e chiaro
        self.lock.setStyleSheet("" if on else
                                f"QToolButton {{ background: {C['success']}; border: 1px solid {C['success']}; "
                                f"border-radius: 3px; padding: 0px; }} QToolButton:hover {{ border-color: #FFFFFF; }}")
        self.lock.setToolTip(tr("Proporzioni bloccate: larghezza e altezza cambiano insieme (clic per sbloccare)") if on
                             else tr("Proporzioni libere: larghezza e altezza indipendenti (clic per bloccare)"))

    def set_compact(self, on=True):
        """0.20.3: campi alla misura stretta (Banco, dove la barra sta sopra il piano e ha poco posto) o a quella
        larga (Classica)."""
        for f, wide, tight in self._fits:
            f.fit_text(*(tight if on else wide))
        for lab in self.findChildren(QLabel):
            if lab.objectName() == "numlabel":  # senza il rientro che Qt aggiunge al testo delle etichette
                lab.setIndent(0 if on else -1)

    def _field(self, label, decimals=2, suffix="", step=1.0, width=76, minimum=None, help_key=None, fit=(), tight=()):
        lab = QLabel(label)
        lab.setObjectName("numlabel")
        self.addWidget(lab)
        f = NumField(0.0, decimals, step, suffix, width, minimum)
        f.setObjectName("numbar")
        f.setFixedHeight(self.FIELD_H)
        f.enable_arrows(arrow_step)  # 0.19.6: freccette discrete dentro il campo (passo dalle Preferenze)
        if fit:
            f.fit_text(*fit)  # 0.20.3: dopo le freccette, che tolgono posto al testo
            self._fits.append((f, fit, tight or fit))
        if help_key:
            f.setProperty("help_key", help_key)
            lab.setProperty("help_key", help_key)
        self.addWidget(f)
        return f

    PCT_MIN, PCT_MAX = 1.0, 10000.0  # 0.23.3: scala da 1 % a 10 000 %; zero e negativi non valgono

    def _pct_field(self):
        """0.23.3: casella della scala in percentuale. Senza etichetta (il « %» è già scritto dentro) e larga quanto
        «888 %», niente freccette: è la casella più stretta della barra. Stessa altezza delle altre. Si scrive un
        numero e Invio: la selezione si scala di quel fattore e la casella torna a 100. Frecce della tastiera e rotella
        non fanno niente (una rotella per sbaglio scalerebbe di continuo). 0.25.0 (Ale): con le freccette la casella
        mostra di quanto è cambiata la selezione (101, 102…) finché resta selezionata; scelta un'altra volta, torna 100."""
        f = _PctField(100.0, 0, 10.0, " %", 40, None)
        f.setObjectName("numbar")
        f.setFixedHeight(self.FIELD_H)
        f.percent_ok = True  # «150%» e «+10%» valgono sul 100 della casella
        f.enable_arrows(lambda: 1.0)
        f.fit_text("888 %")
        f.setToolTip(tr("Scala la selezione in percentuale: 150 = una volta e mezza, 50 = metà, poi Invio. Resta fermo il "
                        "punto scelto nel quadratino a 9 punti.") + "\n" + tr("Freccette: 1 % a clic (Maiusc: 10 %)"))
        self._pct_run = None  # serie di clic sulle freccette: (passo di Annulla, percento in più o in meno, forme, punto)
        f.stepped.connect(self._pct_step)
        self.ed.selection_changed.connect(self._pct_end)  # prima di refresh: una selezione nuova riparte da 100
        f.setProperty("help_key", "num:scale")
        f.committed.connect(self._scale_pct)
        self.addWidget(f)
        return f

    def _scale_pct(self, v):
        """Scala uniforme della selezione modificabile attorno al punto di riferimento, un passo di Annulla «Scala».
        Il lucchetto delle proporzioni non conta: per un asse solo ci sono L e A."""
        try:
            if v <= 0 or v != v:
                from PySide6.QtWidgets import QToolTip

                QToolTip.showText(self.fpct.mapToGlobal(self.fpct.rect().bottomLeft()),
                                  tr("La percentuale deve essere maggiore di zero"), self.fpct)
                return
            v = min(self.PCT_MAX, max(self.PCT_MIN, v))
            # dopo le freccette la casella mostra per esempio 110: il numero scritto vale rispetto a quello mostrato
            # (150 = una volta e mezza la misura di partenza; «+10%» e «*2» come sempre)
            k = v / self._pct_shown()
            if abs(k - 1.0) < 1e-9 or not self.ed.editable() or self.node_tool() is not None:
                return
            b = self.ed.selection_bounds()
            a = self._anchor_pt(b)
            self._pct_run = None
            self.ed.transform(ops.about(QTransform.fromScale(k, k), a.x(), a.y()), tr("Scala"))
        finally:
            # anche con la casella ancora attiva (dopo Invio il cursore resta lì): se restasse scritto «150 %», uscendo
            # dalla casella il valore varrebbe di nuovo e la selezione si scalerebbe una seconda volta
            self._pct_show()

    def _pct_alive(self):
        """La serie di clic sulle freccette vale ancora: stessa selezione, stesso punto fermo e niente fatto nel mezzo."""
        run, st = self._pct_run, self.ed.undo_stack
        return (run is not None and bool(st) and st[-1] is run[0]
                and run[2:] == (tuple(s.id for s in self.ed.selection), self.anchor.value))

    def _pct_shown(self):
        """Il numero della casella: 100, oppure 100 più i punti della serie di freccette in corso."""
        return 100.0 + self._pct_run[1] if self._pct_alive() else 100.0

    def _pct_show(self):
        if not self._pct_alive():
            self._pct_run = None
        self.fpct.setValue(self._pct_shown())
        self.fpct._show()

    def _pct_end(self, *_):
        self._pct_run = None

    def _pct_step(self, n):
        """0.25.0: un clic su una freccetta. In una serie di clic si conta sempre dalla misura di partenza: tre su e tre
        giù riportano la forma identica, e la serie è un solo passo di Annulla. Qualunque altra cosa fatta nel mezzo
        (un'altra forma, un altro comando, un altro punto fermo) comincia una serie nuova."""
        try:
            if not self.ed.editable() or self.node_tool() is not None:
                return
            ids = tuple(s.id for s in self.ed.selection)
            run, st = self._pct_run, self.ed.undo_stack
            goes_on = self._pct_alive()
            total = min(self.PCT_MAX - 100, max(self.PCT_MIN - 100, (run[1] if goes_on else 0) + n))
            self._pct_run = None
            if goes_on:
                self.ed.undo()
            if total == 0:
                return
            b = self.ed.selection_bounds()
            a = self._anchor_pt(b)
            k = 1.0 + total / 100.0
            self.ed.transform(ops.about(QTransform.fromScale(k, k), a.x(), a.y()), tr("Scala"))
            if st:
                self._pct_run = (st[-1], total, ids, self.anchor.value)
        finally:
            self._pct_show()

    def _anchor_pt(self, b):
        from ..core import geom

        return geom.rect_anchor(b, self.anchor.value)

    def _fill_layers(self):
        """Voci del menu Livello: nome del livello se l'hai dato, altrimenti C00…C29, più T1."""
        layers = self.ed.doc.layers
        names = tuple((i, layers[i].name if i in layers else "") for i in range(len(LAYER_COLORS)))
        if names == self._layer_names:
            return
        self._layer_names = names
        self.layer_combo.blockSignals(True)
        self.layer_combo.clear()
        for i, name in names:
            self.layer_combo.addItem(_swatch(LAYER_COLORS[i]), f"C{i:02d}  {name}" if name else f"C{i:02d}", i)
        self.layer_combo.addItem(_swatch(TOOL_LAYER_COLOR), tr("T1  strumenti (mai inciso)"), TOOL_LAYER)
        self.layer_combo.blockSignals(False)

    def _sync_layer(self):
        self._fill_layers()
        sel_layers = {s.layer for s in self.ed.selection}
        cur = next(iter(sel_layers)) if len(sel_layers) == 1 else (None if sel_layers else self.ed.current_layer)
        self.layer_combo.blockSignals(True)
        idx = self.layer_combo.findData(cur) if cur is not None else -1
        self.layer_combo.setCurrentIndex(idx)  # -1 = livelli diversi nella selezione
        self.layer_combo.blockSignals(False)

    def _layer_picked(self, i):
        idx = self.layer_combo.itemData(i)
        if idx is not None:
            self.ed.set_layer(idx)

    def _center_on_bed(self):
        from PySide6.QtCore import QRectF

        self.ed.move_to(4, QRectF(0, 0, self.cv.bed_x, self.cv.bed_y))

    # ---- 0.18.2: raggio degli angoli
    def radius_shapes(self):
        """Forme della selezione modificabile che hanno un raggio degli angoli (rettangoli, poligoni, stelle)."""
        return [s for s in self.ed.editable() if isinstance(s, (RectShape, PolygonShape))]

    @staticmethod
    def shown_radius(s):
        """Raggio da mostrare: quello unico, o il più grande se il rettangolo ha angoli diversi (in mm, già limitato).
        0.20.5: nei rettangoli può essere negativo (verso l'interno); «il più grande» è quello più lontano da 0."""
        if isinstance(s, RectShape):
            if s.radii is not None:
                return max(s.corner_radii(), key=abs)
            return RectShape.clamp_radius(s.radius, s.max_radius())
        return max(0.0, min(s.radius, s.max_radius()))

    def _refresh_radius(self):
        rs = self.radius_shapes()
        self.frad.setEnabled(bool(rs))
        self.btn_corners.setEnabled(bool(rs) and all(isinstance(s, RectShape) for s in rs))
        if not rs:
            self.frad.setValue(0.0)
            self.frad.setToolTip(tr("Raggio degli angoli: per rettangoli, poligoni e stelle"))
            return
        s = rs[0]
        self.frad.setValue(self.shown_radius(s))
        tip = tr("Raggio degli angoli (mm) — massimo {0:.2f} mm", s.max_radius())
        if any(isinstance(x, RectShape) for x in rs):
            tip += "\n" + tr("Rettangoli: un valore negativo raccorda gli angoli verso l'interno")
        if isinstance(s, RectShape) and s.radii is not None:
            tip += "\n" + tr("Angoli diversi: qui il più grande; scrivendo un valore tornano tutti uguali")
        if len(rs) > 1:
            tip += "\n" + tr("Vale per tutte le {0} forme selezionate, ognuna al massimo possibile", len(rs))
        self.frad.setToolTip(tip)

    def set_radius(self, v):
        """Raggio unico per tutte le forme col raggio della selezione, ognuna limitata al suo massimo. Un passo."""
        rs = self.radius_shapes()
        if not rs:
            return

        def do():
            for s in rs:
                top = round(s.max_radius(), 2)
                if isinstance(s, RectShape):  # 0.20.5: negativo = verso l'interno, fino a -massimo
                    s.radius = RectShape.clamp_radius(v, top)
                    s.radii = None
                else:  # poligoni e stelle: solo arrotondati
                    s.radius = max(0.0, min(float(v), top))
                s.invalidate()

        self.ed.run(tr("Raggio angoli"), do)

    def set_corners(self, vals):
        """vals = [↖, ↗, ↘, ↙] per ogni rettangolo selezionato (None = torna a un raggio unico, il più grande)."""
        rs = [s for s in self.radius_shapes() if isinstance(s, RectShape)]
        if not rs:
            return

        def do():
            for s in rs:
                top = round(s.max_radius(), 2)
                if vals is None:
                    s.radius = RectShape.clamp_radius(max(s.corner_radii(), key=abs), top)
                    s.radii = None
                else:
                    s.radii = [RectShape.clamp_radius(x, top) for x in vals]
                s.invalidate()

        self.ed.run(tr("Raggio di un angolo") if vals is not None else tr("Raggio angoli"), do)

    def open_corners(self):
        rs = [s for s in self.radius_shapes() if isinstance(s, RectShape)]
        if not rs:
            return
        self.corners.load(rs[0])
        g = self.btn_corners.mapToGlobal(self.btn_corners.rect().bottomLeft())
        self.corners.move(g.x() - 40, g.y() + 4)
        self.corners.show()

    # ---- 0.25.0: con lo strumento Nodi e almeno un nodo scelto, X e Y parlano dei nodi
    def node_tool(self):
        """Lo strumento Nodi se ci sono nodi scelti, altrimenti None."""
        t = getattr(self.cv, "tool", None)
        return t if getattr(t, "name", "") == "nodes" and t.node_bounds() is not None else None

    def _node_look(self, on):
        """Il segno che X e Y sono del nodo: bordo colorato e spiegazione al passaggio del mouse."""
        if on == getattr(self, "_node_on", False):
            return
        self._node_on = on
        for f in (self.fx, self.fy):
            f.setStyleSheet(f"QLineEdit {{ border: 1px solid {C['accent']}; }}" if on else "")
            if on:
                f._tip = f.toolTip()
            f.setToolTip(tr("Posizione dei nodi scelti: scrivendo un numero si spostano solo loro") if on else f._tip)

    def refresh(self):
        sel = self.ed.selection
        on = bool(sel)
        for f in (self.fx, self.fy, self.fw, self.fh, self.fr, self.fpct):
            f.setEnabled(on and bool(self.ed.editable()))
        t = self.node_tool()
        self._node_look(t is not None)
        if t is not None:
            b = t.node_bounds()
            a = self._anchor_pt(b)
            self._pct_run = None
            self.fpct.setValue(100.0)
            self._sync_layer()
            self._refresh_radius()
            for f, v in ((self.fx, a.x()), (self.fy, a.y()), (self.fw, b.width()), (self.fh, b.height()), (self.fr, 0.0)):
                f.setValue(v)
            for f in (self.fw, self.fh, self.fr, self.fpct, self.frad, self.btn_corners, self.btn_center):
                f.setEnabled(False)
            n = len(t.chosen())
            self.info.setText(tr("Nodo") if n == 1 else tr("{0} nodi", n))
            return
        # 0.23.3: la casella della scala torna a 100 %; 0.25.0: non durante una serie di clic sulle freccette
        self.fpct.setValue(self._pct_shown())
        self.btn_center.setEnabled(on and bool(self.ed.editable()))
        self._sync_layer()
        self._refresh_radius()
        if self.corners.isVisible():
            rs = [s for s in self.radius_shapes() if isinstance(s, RectShape)]
            if rs:
                self.corners.load(rs[0])
            else:
                self.corners.hide()
        if not on:
            for f in (self.fx, self.fy, self.fw, self.fh, self.fr):
                f.setValue(0.0)
            self.info.setText(tr("Nessuna selezione"))
            return
        b = self.ed.selection_bounds()
        a = self._anchor_pt(b)
        self.fx.setValue(a.x())
        self.fy.setValue(a.y())
        self.fw.setValue(b.width())
        self.fh.setValue(b.height())
        if len(sel) == 1 and not isinstance(sel[0], GroupShape):
            t = sel[0].tf
            self.fr.setValue(math.degrees(math.atan2(t.m12(), t.m11())))
        else:
            self.fr.setValue(0.0)
        # 0.20.4: la descrizione si calcola solo quando si mostra (con migliaia di tracciati selezionati costava)
        self.info.setText(tr("{0} oggetti", len(sel)) if len(sel) > 1 else sel[0].describe())

    def _move(self, axis, v):
        t = self.node_tool()
        if t is not None:
            a = self._anchor_pt(t.node_bounds())
            t.shift_nodes(v - a.x() if axis == "x" else 0.0, v - a.y() if axis == "y" else 0.0)
            self.cv.viewport().update()
            return
        b = self.ed.selection_bounds()
        a = self._anchor_pt(b)
        d = v - (a.x() if axis == "x" else a.y())
        self.ed.transform(QTransform.fromTranslate(d, 0) if axis == "x" else QTransform.fromTranslate(0, d), tr("Sposta"))

    def _size(self, axis, v):
        if self.node_tool() is not None:
            return
        b = self.ed.selection_bounds()
        a = self._anchor_pt(b)
        w0, h0 = max(b.width(), 1e-9), max(b.height(), 1e-9)
        if axis == "w":
            sx = v / w0
            sy = sx if self.lock.isChecked() else 1.0
        else:
            sy = v / h0
            sx = sy if self.lock.isChecked() else 1.0
        self.ed.transform(ops.about(QTransform.fromScale(sx, sy), a.x(), a.y()), tr("Ridimensiona"))

    def _rotate(self, v):
        sel = self.ed.selection
        if self.node_tool() is not None:
            return
        cur = 0.0
        if len(sel) == 1 and not isinstance(sel[0], GroupShape):
            t = sel[0].tf
            cur = math.degrees(math.atan2(t.m12(), t.m11()))
        b = self.ed.selection_bounds()
        a = self._anchor_pt(b)
        r = QTransform()
        r.rotate(v - cur)
        self.ed.transform(ops.about(r, a.x(), a.y()), tr("Ruota"))


class CornerPopup(QFrame):
    """0.18.2: i quattro angoli del rettangolo sotto il pulsante della barra (come nel pannello Proprietà)."""

    ORDER = (("↖", 0, 0), ("↗", 0, 2), ("↘", 1, 2), ("↙", 1, 0))  # ordine dei raggi e posto nella griglia

    def __init__(self, bar):
        super().__init__(bar, Qt.Popup)
        self.bar = bar
        self.setObjectName("cornerPopup")
        self.setStyleSheet(f"QFrame#cornerPopup {{ background:{C['panel2']}; border:1px solid {C['border']}; "
                           f"border-radius:8px; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        self.each = QCheckBox(tr("Ogni angolo a parte"))
        self.each.setToolTip(tr("Un raggio per ogni angolo: per arrotondarne solo uno o alcuni (0 = spigolo vivo)")
                             + "\n" + tr("Un valore negativo raccorda l'angolo verso l'interno"))
        self.each.toggled.connect(self._toggled)
        v.addWidget(self.each)
        grid = QGridLayout()
        grid.setHorizontalSpacing(4)
        self.spins = []
        tips = (tr("Angolo in alto a sinistra"), tr("Angolo in alto a destra"), tr("Angolo in basso a destra"),
                tr("Angolo in basso a sinistra"))
        for (arrow, r_, c_), tip in zip(self.ORDER, tips):
            sp = _spin(-1000, 1000, 0, 2, 0.5, " mm")
            sp.setToolTip(tip)
            lab = QLabel(arrow)
            lab.setToolTip(tip)
            grid.addWidget(lab, r_, c_)
            grid.addWidget(sp, r_, c_ + 1)
            sp.valueChanged.connect(self._changed)
            self.spins.append(sp)
        v.addLayout(grid)
        self.lbl_max = QLabel("")
        self.lbl_max.setObjectName("muted")
        v.addWidget(self.lbl_max)
        self._loading = False

    def load(self, s):
        self._loading = True
        vals = s.corner_radii()
        for sp, x in zip(self.spins, vals):
            sp.setValue(x)
        self.each.setChecked(s.radii is not None)
        for sp in self.spins:
            sp.setEnabled(s.radii is not None)
        self.lbl_max.setText(tr("massimo {0:.2f} mm (metà del lato più corto)", s.max_radius()))
        self._loading = False

    def _toggled(self, on):
        for sp in self.spins:
            sp.setEnabled(on)
        if self._loading:
            return
        self.bar.set_corners([sp.value() for sp in self.spins] if on else None)

    def _changed(self, *_):
        if self._loading or not self.each.isChecked():
            return
        self.bar.set_corners([sp.value() for sp in self.spins])


def _swatch(color, size=12):
    """Quadratino colorato per menu e liste dei livelli."""
    from PySide6.QtGui import QIcon, QPainter, QPixmap

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, size, size, 3, 3)
    p.end()
    return QIcon(pm)


# ======================================================================= tavolozza
class PaletteBar(QToolBar):
    def __init__(self, editor):
        super().__init__(tr("Livelli (colori)"))
        self.setObjectName("palette")
        self.setMovable(False)
        self.ed = editor
        lab = QLabel(tr("Livello"))
        lab.setObjectName("numlabel")
        self.addWidget(lab)
        self.swatches = []
        for i, col in enumerate(LAYER_COLORS):
            sw = Swatch(col, f"{i:02d}", tr("Livello {0:02d} — clic: assegna alla selezione (o ai nuovi disegni)", i))
            sw.clicked.connect(lambda _=False, i=i: self.pick(i))
            self.addWidget(sw)
            self.swatches.append(sw)
        self.addSeparator()
        t1 = Swatch(TOOL_LAYER_COLOR, "T1", tr("Livello strumenti T1: guide e contorni che non vengono mai incisi"))
        t1.clicked.connect(lambda: self.pick(TOOL_LAYER))
        self.addWidget(t1)
        self.swatches.append(t1)
        editor.changed.connect(self.refresh)
        editor.selection_changed.connect(self.refresh)
        self.refresh()

    def pick(self, i):
        self.ed.set_layer(i)
        self.refresh()

    def refresh(self):
        used = {leaf.layer for s in self.ed.doc.shapes for leaf, _ in s.leaves()}
        sel_layers = {s.layer for s in self.ed.selection}
        cur = next(iter(sel_layers)) if len(sel_layers) == 1 else (None if sel_layers else self.ed.current_layer)
        for i, sw in enumerate(self.swatches):
            idx = TOOL_LAYER if i == len(LAYER_COLORS) else i
            sw.used = idx in used
            sw.current = idx == cur
            sw.update()


# ======================================================================= livelli
class FontCombo(QComboBox):
    """0.20.3: tendina dei caratteri che dice su quale voce sei mentre è aperta (mouse o frecce), così il testo sul
    piano si può vedere con quel carattere prima di sceglierlo. `hovered`: nome del carattere, None quando la tendina
    si chiude (scelta fatta o no: l'anteprima finisce sempre lì)."""

    hovered = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._open = False
        self.highlighted.connect(self._on_highlight)

    def _on_highlight(self, i):
        if self._open:
            data = self.itemData(i)
            if data:  # le intestazioni dei gruppi non sono caratteri
                self.hovered.emit(data)

    def showPopup(self):
        self._open = True
        super().showPopup()
        box = self.view().window()  # la finestrella dell'elenco: qualunque cosa la chiuda, l'anteprima finisce
        if box is not self.window() and not getattr(self, "_watched", False):
            box.installEventFilter(self)
            self._watched = True

    def _closed(self):
        was = self._open
        self._open = False
        if was:
            self.hovered.emit(None)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Hide:  # chiuso da Qt senza passare da hidePopup (clic fuori, finestra che cambia)
            self._closed()
        return super().eventFilter(obj, ev)

    def hidePopup(self):
        self._closed()  # prima di chiudere: se una voce è stata scelta, il cambio vero arriva dopo, dal testo com'era
        super().hidePopup()


def _spin(lo, hi, val, dec=1, step=1.0, suffix=""):
    heartbeat.beat()
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    w.setSuffix(suffix)
    w.setKeyboardTracking(False)
    return w


class CutSettingsDialog(QDialog):
    """Tutte le impostazioni di un livello, organizzate per modalità."""

    def __init__(self, cs, profile, parent=None):
        super().__init__(parent)
        self.cs = cs
        self.setWindowTitle(tr("Impostazioni di taglio — {0}", cs.label()))
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        head = QHBoxLayout()
        sw = Swatch(cs.color)
        sw.setFixedSize(30, 26)
        head.addWidget(sw)
        from PySide6.QtWidgets import QLineEdit

        self.name = QLineEdit(cs.name)
        self.name.setPlaceholderText(tr("Nome del livello (es. Taglio 3 mm)"))
        head.addWidget(self.name, 1)
        v.addLayout(head)
        f = QFormLayout()
        self.mode = QComboBox()
        for m in MODES:
            self.mode.addItem(MODE_LABELS[m], m)
        self.mode.setCurrentIndex(MODES.index(cs.mode))
        f.addRow(tr("Modalità"), self.mode)
        max_rate = min(profile.max_rate_x, profile.max_rate_y) if profile else 36000
        self.speed = units.SpeedSpin(1, max_rate, cs.speed, 100)
        self.speed_s = QLabel()
        self.speed_s.setObjectName("muted")
        self.speed.valueChanged.connect(lambda x: self.speed_s.setText("= " + units.other(x)))
        self.speed.valueChanged.emit(self.speed.value())
        f.addRow(tr("Velocità"), row(self.speed, self.speed_s))
        self.pmax = _spin(0, 100, cs.power_max, 1, 1, " %")
        self.pmin = _spin(0, 100, cs.power_min, 1, 1, " %")
        f.addRow(tr("Potenza massima"), self.pmax)
        f.addRow(tr("Potenza minima"), self.pmin)
        self.passes = QSpinBox()
        self.passes.setRange(1, 100)
        self.passes.setValue(cs.passes)
        f.addRow(tr("Passate"), self.passes)
        self.air = QCheckBox(tr("Air assist acceso per questo livello"))
        self.air.setChecked(cs.air)
        f.addRow("", self.air)
        self.const = QCheckBox(tr("Potenza costante (M3) invece che dinamica (M4)"))
        self.const.setChecked(getattr(cs, "constant_power", False))
        self.const.setToolTip(tr("Dinamica M4 (consigliata): la potenza segue la velocità reale, angoli e partenze non bruciano di più."))
        f.addRow("", self.const)
        self.output = QCheckBox(tr("Incidi questo livello (uscita attiva)"))
        self.output.setChecked(cs.output)
        f.addRow("", self.output)
        # 0.20.2: pausa prima del livello
        self.pause = QCheckBox(tr("Fermati prima di questo livello"))
        self.pause.setChecked(bool(getattr(cs, "pause_before", False)))
        self.pause.setToolTip(tr("Finito il livello prima, la macchina si ferma con laser e aria spenti e aspetta che "
                                 "tu prema Riprendi: per girare il pezzo, pulire, cambiare materiale o mettere a fuoco"))
        f.addRow("", self.pause)
        self.pause_msg = QLineEdit(getattr(cs, "pause_msg", "") or "")
        self.pause_msg.setMaxLength(80)
        self.pause_msg.setPlaceholderText(tr("Messaggio (facoltativo), per esempio «Gira il pezzo»"))
        f.addRow(tr("Messaggio della pausa"), self.pause_msg)
        self.pause_park = QCheckBox(tr("Durante la pausa porta la testa da parte"))
        self.pause_park.setChecked(bool(getattr(cs, "pause_park", False)))
        self.pause_park.setToolTip(tr("La testa va vicino all'angolo dell'homing, così il piano resta libero (solo "
                                      "partendo dalle coordinate della macchina)"))
        f.addRow("", self.pause_park)

        def _pause_state(on):
            self.pause_msg.setEnabled(on)
            self.pause_park.setEnabled(on)
        self.pause.toggled.connect(_pause_state)
        _pause_state(self.pause.isChecked())
        v.addLayout(f)
        self.tabs = QTabWidget()
        v.addWidget(self.tabs)
        # linea
        lt = QWidget()
        lf = QFormLayout(lt)
        self.kerf = _spin(-5, 5, cs.kerf, 3, 0.01, " mm")
        self.kerf.setToolTip(tr("Larghezza del taglio: i contorni esterni si allargano, i fori si stringono, i pezzi escono a misura."))
        lf.addRow(tr("Compensazione kerf"), self.kerf)
        self.tabs_on = QCheckBox(tr("Ponticelli (il pezzo resta attaccato al foglio)"))
        self.tabs_on.setChecked(cs.tabs)
        lf.addRow("", self.tabs_on)
        self.tab_size = _spin(0.1, 10, cs.tab_size, 2, 0.1, " mm")
        self.tab_count = QSpinBox()
        self.tab_count.setRange(1, 50)
        self.tab_count.setValue(cs.tab_count)
        lf.addRow(tr("Larghezza ponticello"), self.tab_size)
        lf.addRow(tr("Ponticelli per forma"), self.tab_count)
        # 0.21.0: linea tratteggiata (perforazione)
        self.perf_on = QCheckBox(tr("Linea tratteggiata (perforazione)"))
        self.perf_on.setToolTip(tr("Il laser taglia a tratti: un tratto acceso e uno spento, lungo tutta la linea. Per "
                                   "le pieghe del cartone, i talloncini da staccare, le linee da rompere a mano"))
        self.perf_on.setChecked(cs.perforate)
        lf.addRow("", self.perf_on)
        self.perf_cut = _spin(0.05, 1000, cs.perf_cut, 2, 0.5, " mm")
        self.perf_cut.setToolTip(tr("Lunghezza di ogni tratto tagliato"))
        self.perf_gap = _spin(0.05, 1000, cs.perf_gap, 2, 0.5, " mm")
        self.perf_gap.setToolTip(tr("Lunghezza di ogni tratto lasciato intero fra un taglio e l'altro"))
        lf.addRow(tr("Tratto acceso"), self.perf_cut)
        lf.addRow(tr("Tratto spento"), self.perf_gap)
        for wdg in (self.perf_cut, self.perf_gap):
            wdg.setEnabled(cs.perforate)
            self.perf_on.toggled.connect(wdg.setEnabled)
        # 0.23.6 (Costanzo): con più passate, una forma per volta
        self.passes_each = QCheckBox(tr("Tutte le passate su una forma, poi la successiva"))
        self.passes_each.setToolTip(tr("Con più passate: il laser finisce una forma (tutte le passate) prima di andare "
                                       "alla successiva, senza giri a vuoto; così si vede subito dalla prima forma se "
                                       "il taglio passa. Senza la spunta fa un giro intero di tutte le forme per ogni "
                                       "passata, e il materiale ha il tempo di raffreddarsi. Non vale se lo Z scende a "
                                       "ogni passata"))
        self.passes_each.setChecked(getattr(cs, "passes_each", False))
        lf.addRow("", self.passes_each)
        # 0.21.0 (rapporto H): lo Z scende fra una passata e l'altra (tagli spessi), solo con lo Z motorizzato
        self.z_step = _spin(0, 5, getattr(cs, "z_step", 0.0), 2, 0.1, " mm")
        self.z_step.setSpecialValueText(tr("fermo"))
        z_ok = bool(getattr(profile, "z_motor", False)) if profile is not None else False
        self.z_step.setToolTip(tr("Con più passate: dopo ogni passata lo Z scende di tanto, così il fuoco segue il "
                                  "taglio dentro il materiale. Finito il livello torna dov'era. Solo sui laser con "
                                  "l'asse Z motorizzato") + ("" if z_ok else "\n" + tr("Questo laser non ha l'asse Z "
                                                                                       "motorizzato (Laser → profilo)")))
        lf.addRow(tr("Abbassa lo Z a ogni passata"), self.z_step)
        self.tabs.addTab(lt, tr("Linea"))
        # riempimento
        ft = QWidget()
        ff = QFormLayout(ft)
        self.interval = _spin(0.01, 5, cs.interval, 3, 0.01, " mm")
        self.lpi = QLabel()
        self.lpi.setObjectName("muted")
        self.interval.valueChanged.connect(lambda x: self.lpi.setText(tr("= {0:.0f} righe/pollice", 25.4 / max(x, 1e-6))))
        self.interval.valueChanged.emit(self.interval.value())
        ff.addRow(tr("Interlinea"), row(self.interval, self.lpi))
        self.angle = _spin(-180, 180, cs.angle, 1, 15, " °")
        ff.addRow(tr("Angolo di scansione"), self.angle)
        self.cross = QCheckBox(tr("Tratteggio incrociato (seconda passata a +90°)"))
        self.cross.setChecked(cs.crosshatch)
        ff.addRow("", self.cross)
        self.bidir = QCheckBox(tr("Bidirezionale (incide andando e tornando)"))
        self.bidir.setChecked(cs.bidirectional)
        ff.addRow("", self.bidir)
        self.overscan = _spin(0, 30, cs.overscan, 1, 0.5, " mm")
        self.overscan.setToolTip(tr("Corsa extra a laser spento ai lati: la testa è già a velocità quando inizia a bruciare. "
                                 "FreeLaserCut la limita sempre ai bordi del piano."))
        ff.addRow(tr("Overscan"), self.overscan)
        self.grouping = QComboBox()
        for k, lab in (("auto", tr("Automatico: FreeLaserCut sceglie il più veloce")), ("together", tr("Tutte le forme insieme")),
                       ("each", tr("Forma per forma"))):
            self.grouping.addItem(lab, k)
        gi = self.grouping.findData(cs.fill_grouping)
        self.grouping.setCurrentIndex(max(gi, 0))
        ff.addRow(tr("Raggruppamento"), self.grouping)
        # 0.20.7: potenza che segue il grigio delle forme (SVG di Inkscape con riempimenti grigi)
        self.gray_power = QCheckBox(tr("Potenza dal grigio delle forme (nero = massima, bianco = minima)"))
        self.gray_power.setChecked(bool(getattr(cs, "gray_power", False)))
        self.gray_power.setToolTip(tr("Per i disegni SVG con riempimenti grigi: ogni forma si incide con la potenza "
                                      "del suo grigio, fra la Potenza minima e la massima. Il bianco non si incide. "
                                      "Le forme senza grigio usano la Potenza massima."))
        ff.addRow("", self.gray_power)
        # 0.21.0: rampa per i timbri in gomma
        self.ramp_on = QCheckBox(tr("Rampa (timbri in gomma): dal bordo la potenza sale dalla minima alla massima"))
        self.ramp_on.setToolTip(tr("Vicino al bordo della zona incisa la potenza è la Potenza minima e sale fino alla "
                                   "massima a questa distanza: intorno alle lettere in rilievo il fondo scende a "
                                   "scivolo e le sostiene, come nei timbri veri"))
        self.ramp_on.setChecked(bool(getattr(cs, "ramp", False)))
        ff.addRow("", self.ramp_on)
        self.ramp_len = _spin(0.05, 20, getattr(cs, "ramp_len", 1.0), 2, 0.1, " mm")
        self.ramp_len.setToolTip(tr("Larghezza dello scivolo intorno alle forme: di solito 0,5–2 mm"))
        self.ramp_len.setEnabled(self.ramp_on.isChecked())
        self.ramp_on.toggled.connect(self.ramp_len.setEnabled)
        ff.addRow(tr("Lunghezza della rampa"), self.ramp_len)
        # 0.21.2 (Mauro C., Ale): niente scatti veloci a laser spento dentro il riempimento
        steady_tip = tr("Dentro il riempimento anche i vuoti e il passaggio da una riga all'altra si fanno alla "
                        "velocità del livello, a laser spento, invece che veloci: meno vibrazioni e il pezzo non si "
                        "sposta. Con tanti vuoti grandi il lavoro dura un po' di più.")
        self.steady = QCheckBox(tr("Velocità costante anche a laser spento"))
        self.steady.setToolTip(steady_tip)
        self.steady.setChecked(bool(getattr(cs, "steady_travel", False)))
        ff.addRow("", self.steady)
        # 0.23.14 (richiesta di MicheleM; dalla 0.23.15 per tutti): finito il riempimento, ripassa il contorno delle
        # forme con la sua velocità, la sua potenza e le sue passate. I tre campi compaiono solo con la spunta.
        self.outline_on = QCheckBox(tr("Ripassa il contorno dopo il riempimento"))
        self.outline_on.setToolTip(tr("Finito il riempimento il laser ripassa il contorno delle stesse forme, con la "
                                      "velocità, la potenza e le passate che scegli qui sotto: i bordi vengono più "
                                      "netti. Aria e tipo di potenza sono quelli del livello."))
        self.outline_on.setChecked(bool(getattr(cs, "outline", False)))
        self.outline_speed = units.SpeedSpin(1, max_rate, getattr(cs, "outline_speed", 1500.0), 100)
        self.outline_power = _spin(0, 100, getattr(cs, "outline_power", 30.0), 1, 1, " %")
        self.outline_passes = QSpinBox()
        self.outline_passes.setRange(1, 100)
        self.outline_passes.setValue(int(getattr(cs, "outline_passes", 1)))
        self.outline_passes.setSuffix(" ×")
        self.outline_speed.setMinimumWidth(120)  # «1500 mm/min» intero
        for w_o, tip in ((self.outline_speed, tr("Velocità")), (self.outline_power, tr("Potenza massima")),
                         (self.outline_passes, tr("Passate"))):
            w_o.setToolTip(tip)
        self.outline_box = row(self.outline_speed, self.outline_power, self.outline_passes)
        ff.addRow("", self.outline_on)
        ff.addRow(tr("Contorno delle forme"), self.outline_box)
        lab_o = ff.labelForField(self.outline_box)
        for w_o in (self.outline_box, lab_o):
            w_o.setVisible(self.outline_on.isChecked())
        self.outline_on.toggled.connect(lambda on, lab_o=lab_o: (self.outline_box.setVisible(on),
                                                                lab_o.setVisible(on)))
        self.tabs.addTab(ft, tr("Riempimento"))
        # immagine
        it = QWidget()
        iff = QFormLayout(it)
        self.dpi = _spin(25, 1000, cs.dpi, 0, 10, " dpi")
        self.dpi_mm = QLabel()
        self.dpi_mm.setObjectName("muted")
        self.dpi.valueChanged.connect(lambda x: self.dpi_mm.setText(tr("= {0:.3f} mm fra le righe", 25.4 / max(x, 1))))
        self.dpi.valueChanged.emit(self.dpi.value())
        iff.addRow(tr("Risoluzione"), row(self.dpi, self.dpi_mm))
        self.dither = QComboBox()
        for d in DITHERS:
            self.dither.addItem(DITHER_LABELS[d], d)
        self.dither.setCurrentIndex(DITHERS.index(cs.dither))
        iff.addRow(tr("Metodo"), self.dither)
        self.negative = QCheckBox(tr("Negativo (inverte chiari e scuri)"))
        self.negative.setChecked(cs.negative)
        iff.addRow("", self.negative)
        self.dotc = _spin(0, 1, cs.dot_correction, 3, 0.01, " mm")
        self.dotc.setToolTip(tr("Accorcia ogni punto acceso: compensa lo spot del laser (circa metà della sua larghezza)."))
        iff.addRow(tr("Correzione punto"), self.dotc)
        self.hcell = _spin(0.2, 10, cs.halftone_cell, 2, 0.1, " mm")
        self.hcell.setToolTip(tr("Solo con il metodo «Mezzetinte (retino)»: la foto diventa punti tondi, come nelle foto "
                                 "dei giornali. La cella è la distanza fra un punto e l'altro: più grande = punti grossi e "
                                 "ben visibili, più piccola = immagine più fine. Sul legno di solito 0,5–1 mm."))
        self.hangle = _spin(0, 90, cs.halftone_angle, 0, 5, " °")
        self.hangle.setToolTip(tr("Solo con il metodo «Mezzetinte (retino)»: inclinazione della griglia dei punti. "
                                  "45° è il classico e si nota meno a occhio. Non cambia il movimento della testa."))
        from ..core import halftone as _ht

        self.hsize = _spin(_ht.SIZE_MIN, _ht.SIZE_MAX, _ht.clamp_size(cs.halftone_size), 0, 5, " %")
        self.hsize.setToolTip(halftone_size_tip())
        self.hcell_name = QLabel(tr("Retino: cella"))
        self.hangle_name = QLabel(tr("Retino: angolo"))
        self.hsize_name = QLabel(tr("Retino: dimensione del punto"))
        for lab_, w_ in ((self.hcell_name, self.hcell), (self.hangle_name, self.hangle), (self.hsize_name, self.hsize)):
            lab_.setToolTip(w_.toolTip())
            iff.addRow(lab_, w_)
        # 0.19.0: le misure dei punti che ne escono, aggiornate a ogni ritocco di cella, dimensione o risoluzione
        self.hnote = QLabel()
        self.hnote.setObjectName("muted")
        self.hnote.setWordWrap(True)
        self.hnote.setTextFormat(Qt.RichText)
        iff.addRow("", self.hnote)
        for w_ in (self.hcell, self.hsize, self.dpi):
            w_.valueChanged.connect(self._halftone_note)
        self.dither.currentIndexChanged.connect(self._dither_changed)
        from ..core import burn_curve as _bc

        self.curve = QComboBox()
        self.curve.addItem(tr("Nessuno (potenza in proporzione ai grigi)"), "")
        for c_ in _bc.load_all():
            if c_.ok:
                self.curve.addItem(c_.name, c_.uid)
        if cs.burn_curve and self.curve.findData(cs.burn_curve) < 0:
            self.curve.addItem(tr("(non c'è su questo computer)"), cs.burn_curve)
        self.curve.setCurrentIndex(max(0, self.curve.findData(cs.burn_curve)))
        self.curve.setToolTip(tr("Con il metodo Scala di grigi: i grigi della foto diventano toni equidistanti sul tuo "
                                 "materiale vero, imparato dalle foto dei test (Laser → Materiali → Materiali imparati). Senza, la "
                                 "potenza va in proporzione ai grigi e sul legno i toni scuri si impastano."))
        self.curve_name = QLabel(tr("Materiale imparato"))
        self.curve_name.setToolTip(self.curve.toolTip())
        iff.addRow(self.curve_name, self.curve)
        self._dither_changed()
        self.istart = QComboBox()
        for k, lab in IMAGE_STARTS.items():
            self.istart.addItem(lab, k)
        self.istart.setCurrentIndex(max(0, self.istart.findData(cs.image_start)))
        self.istart.setToolTip(tr("Da dove comincia l'incisione della foto e in che verso vanno le righe. I punti incisi "
                                  "sono gli stessi, cambia solo il percorso della testa. Di solito le righe orizzontali "
                                  "sono più veloci: lungo X si muove solo la testa, lungo Y tutto il portale. La "
                                  "correzione della scansione avanti e indietro, misurata lungo X, vale per le righe "
                                  "orizzontali."))
        iff.addRow(tr("Partenza della foto"), self.istart)
        # 0.25.0 (Evoluzione2): due foto vicine si incidevano sempre una dopo l'altra, con il doppio delle inversioni
        self.grouping_i = QComboBox()
        for k, lab in (("each", tr("Una foto per volta")), ("together", tr("Righe in comune")),
                       ("auto", tr("Automatico: FreeLaserCut sceglie il più veloce"))):
            self.grouping_i.addItem(lab, k)
        self.grouping_i.setCurrentIndex(max(0, self.grouping_i.findData(getattr(cs, "image_grouping", "each"))))
        self.grouping_i.setToolTip(tr("Con più foto vicine su questo livello: «Righe in comune» le incide insieme, riga per "
                                      "riga, con il laser spento fra una e l'altra: meno inversioni e di solito meno tempo. "
                                      "I punti incisi sono gli stessi. Conviene con le foto una accanto all'altra."))
        iff.addRow(tr("Raggruppamento"), self.grouping_i)
        self.bidir_i = QCheckBox(tr("Bidirezionale"))
        self.bidir_i.setChecked(cs.bidirectional)
        iff.addRow("", self.bidir_i)
        self.overscan_i = _spin(0, 30, cs.overscan, 1, 0.5, " mm")
        iff.addRow(tr("Overscan"), self.overscan_i)
        self.steady_i = QCheckBox(tr("Velocità costante anche a laser spento"))
        self.steady_i.setToolTip(steady_tip)
        self.steady_i.setChecked(bool(getattr(cs, "steady_travel", False)))
        iff.addRow("", self.steady_i)
        self.tabs.addTab(it, tr("Immagine"))
        self.mode.currentIndexChanged.connect(self._mode_tab)
        self._mode_tab()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Applica"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _dither_changed(self, *_):
        """Cella e angolo del retino servono solo alle mezzetinte: con gli altri metodi restano grigi."""
        on = self.dither.currentData() == "halftone"
        for w_ in (self.hcell, self.hangle, self.hsize, self.hcell_name, self.hangle_name, self.hsize_name):
            w_.setEnabled(on)
        self._halftone_note()
        if hasattr(self, "curve"):
            gray = self.dither.currentData() == "grayscale"
            self.curve.setEnabled(gray)
            self.curve_name.setEnabled(gray)

    def _halftone_note(self, *_):
        on = self.dither.currentData() == "halftone"
        self.hnote.setText(halftone_note(self.hcell.value(), self.hsize.value(), self.dpi.value()) if on else "")
        self.hnote.setVisible(on)

    def _mode_tab(self):
        m = self.mode.currentData()
        idx = {"line": 0, "fill": 1, "offset_fill": 1, "image": 2}[m]
        for i in range(3):
            self.tabs.setTabEnabled(i, i == idx or (m == "offset_fill" and i == 1))
        self.tabs.setCurrentIndex(idx)

    def values(self):
        m = self.mode.currentData()
        img = m == "image"
        return dict(name=self.name.text().strip(), mode=m, speed=self.speed.value(), power_max=self.pmax.value(),
                    power_min=self.pmin.value(), passes=self.passes.value(), air=self.air.isChecked(),
                    output=self.output.isChecked(), constant_power=self.const.isChecked(), kerf=self.kerf.value(),
                    tabs=self.tabs_on.isChecked(), tab_size=self.tab_size.value(), tab_count=self.tab_count.value(),
                    perforate=self.perf_on.isChecked(), perf_cut=self.perf_cut.value(), perf_gap=self.perf_gap.value(),
                    ramp=self.ramp_on.isChecked(), ramp_len=self.ramp_len.value(), z_step=self.z_step.value(),
                    passes_each=self.passes_each.isChecked(),
                    interval=self.interval.value(), angle=self.angle.value(), crosshatch=self.cross.isChecked(),
                    bidirectional=(self.bidir_i if img else self.bidir).isChecked(),
                    overscan=(self.overscan_i if img else self.overscan).value(),
                    steady_travel=(self.steady_i if img else self.steady).isChecked(),
                    fill_grouping=self.grouping.currentData(), image_grouping=self.grouping_i.currentData() or "each", dpi=self.dpi.value(), dither=self.dither.currentData(),
                    negative=self.negative.isChecked(), dot_correction=self.dotc.value(),
                    halftone_cell=self.hcell.value(), halftone_angle=self.hangle.value(),
                    halftone_size=self.hsize.value(),
                    image_start=self.istart.currentData() or "top", burn_curve=self.curve.currentData() or "",
                    pause_before=self.pause.isChecked(), pause_msg=self.pause_msg.text().strip(),
                    pause_park=self.pause_park.isChecked(), gray_power=self.gray_power.isChecked(),
                    **self._outline_values())

    def _outline_values(self):
        """0.23.14: i valori del contorno (spunta, velocità, potenza, passate)."""
        return dict(outline=self.outline_on.isChecked(), outline_speed=self.outline_speed.value(),
                    outline_power=self.outline_power.value(), outline_passes=self.outline_passes.value())


# colonne della tabella livelli
L_NAME, L_MODE, L_SPEED, L_POWER, L_PASSES, L_OUT, L_SHOW, L_AIR = range(8)
LAYER_COLS = (
    (tr("Livello"), tr("Nome del livello: doppio clic per rinominarlo (vuoto = C00…C29)")),
    (tr("Modalità"), tr("Linea, Riempimento, Riempimento offset o Immagine: doppio clic per cambiarla")),
    (units.speed_unit(), tr("Velocità: doppio clic per modificarla (unità in Impostazioni → Unità di misura)")),
    (tr("Pot. %"), tr("Potenza massima in percentuale: doppio clic per modificarla")),
    ("×", tr("Numero di passate: doppio clic per modificarlo")),
    (tr("Inc."), tr("Incidi: se tolto, il livello resta nel disegno ma non viene inciso")),
    (tr("Vis."), tr("Visibile sulla tela (non cambia cosa viene inciso)")),
    (tr("Aria"), tr("Air assist acceso durante questo livello")),
)
_CHECK_ATTR = {L_OUT: "output", L_SHOW: "show", L_AIR: "air"}
_EDIT_ATTR = {L_NAME: "name", L_MODE: "mode", L_SPEED: "speed", L_POWER: "power_max", L_PASSES: "passes"}


class _LayerDelegate(QStyledItemDelegate):
    """Modifica in linea dei livelli: nome, modalità, velocità, potenza e passate direttamente nella tabella.

    Il valore NON viene scritto nel modello della tabella: va all'editor (annullabile) e la tabella si ricostruisce
    da sola, a evento concluso (vedi LayersPanel._apply)."""

    def __init__(self, panel):
        super().__init__(panel.tree)
        self.panel = panel

    MARK = 14  # lato del segno del lavoro in corso, in fondo alla cella del nome

    def paint(self, painter, option, index):
        """0.23.12: accanto al nome, il segno del lavoro in corso (in incisione adesso / già inciso). Sta in fondo
        alla cella: le righe non si spostano quando compare, e il nome lungo si accorcia prima invece di finirci
        sotto. La riga evidenziata resta quella scelta dalla persona."""
        kind = self.panel.job_mark_at(index) if index.column() == L_NAME else None
        if kind is None:
            super().paint(painter, option, index)
            return
        from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem

        from . import job_marks

        w = self.MARK + 6
        full = QStyleOptionViewItem(option)
        self.initStyleOption(full, index)
        strip = full.rect.adjusted(full.rect.width() - w, 0, 0, 0)
        st = full.widget.style() if full.widget is not None else QApplication.style()
        painter.save()
        painter.setClipRect(strip)  # lo sfondo della riga (selezione compresa) anche sotto il segno
        st.drawPrimitive(QStyle.PE_PanelItemViewItem, full, painter, full.widget)
        painter.restore()
        short = QStyleOptionViewItem(option)
        short.rect = option.rect.adjusted(0, 0, -w, 0)
        super().paint(painter, short, index)
        dpr = painter.device().devicePixelRatioF() if painter.device() is not None else 1.0
        pm = job_marks.pixmap(kind, self.MARK, dpr)
        # subito dopo il nome; se il nome è lungo, in fondo alla cella (dove il nome è stato accorciato)
        text = st.subElementRect(QStyle.SE_ItemViewItemText, full, full.widget)
        x = min(strip.left() + 2, text.left() + full.fontMetrics.horizontalAdvance(full.text) + 10)
        self.panel._job_mark_x = x - full.rect.left()  # per le prove
        painter.drawPixmap(x, strip.top() + (strip.height() - self.MARK) // 2, pm)

    def createEditor(self, parent, option, index):
        col = index.column()
        cs = self.panel._cs_at(index)
        if cs is None or col not in _EDIT_ATTR:
            return None
        if col == L_NAME:
            from PySide6.QtWidgets import QLineEdit

            w = QLineEdit(parent)
            w.setPlaceholderText(f"C{cs.index:02d}")
        elif col == L_MODE:
            w = QComboBox(parent)
            for m in MODES:
                w.addItem(MODE_LABELS[m], m)
            # la scelta si applica subito, senza dover premere Invio
            w.activated.connect(lambda _=0, w=w: (self.commitData.emit(w),
                                                  self.closeEditor.emit(w, QStyledItemDelegate.NoHint)))
        elif col == L_SPEED:
            p = self.panel.get_profile()
            hi = min(p.max_rate_x, p.max_rate_y) if p else 36000
            w = units.SpeedSpin(1, max(hi, 1), cs.speed, 100, show_suffix=False)
        elif col == L_POWER:
            w = _spin(0, 100, cs.power_max, 1, 1, "")
        else:
            w = QSpinBox(parent)
            w.setRange(1, 100)
        w.setParent(parent)
        w.setAutoFillBackground(True)
        return w

    def setEditorData(self, w, index):
        cs = self.panel._cs_at(index)
        if cs is None:
            return
        col = index.column()
        if col == L_NAME:
            w.setText(cs.name)
            w.selectAll()
        elif col == L_MODE:
            w.setCurrentIndex(max(w.findData(cs.mode), 0))
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(0, w.showPopup)
        elif col == L_SPEED:
            w.setValue(cs.speed)
        elif col == L_POWER:
            w.setValue(cs.power_max)
        else:
            w.setValue(cs.passes)

    def setModelData(self, w, model, index):
        cs = self.panel._cs_at(index)
        if cs is None:
            return
        col = index.column()
        if col == L_NAME:
            val = w.text().strip()
        elif col == L_MODE:
            val = w.currentData()
        elif col in (L_SPEED, L_POWER):
            w.interpretText()
            val = float(w.value())
        else:
            w.interpretText()
            val = int(w.value())
        self.panel._apply(cs.index, {_EDIT_ATTR[col]: val})

    def updateEditorGeometry(self, w, option, index):
        r = option.rect
        if isinstance(w, QComboBox):
            r = r.adjusted(0, 0, 40, 0)  # le voci della modalità sono lunghe
        w.setGeometry(r)


class LayersPanel(QWidget):
    material_requested = Signal()
    defaults_requested = Signal()  # 0.23.4: «Usa questi livelli per i progetti nuovi»

    def __init__(self, editor, get_profile):
        super().__init__()
        self.ed = editor
        self.get_profile = get_profile
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 6)
        v.setSpacing(5)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([c[0] for c in LAYER_COLS])
        hi = self.tree.headerItem()
        for i, (_, tip) in enumerate(LAYER_COLS):
            hi.setToolTip(i, tip)
        self.tree.setProperty("help_key", "layers:table")
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked
                                  | QAbstractItemView.EditKeyPressed)
        self.tree.setItemDelegate(_LayerDelegate(self))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        hh = self.tree.header()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, 8):
            hh.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.currentItemChanged.connect(lambda *_: self._load_quick())
        v.addWidget(self.tree, 1)
        hint = QLabel(tr("Doppio clic su una cella per modificarla · tasto destro per altre opzioni"))
        hint.setObjectName("muted")
        hint.setStyleSheet(fontscale.css(f"color:{C['muted']}; font-size:7.5pt;"))
        v.addWidget(hint)
        bar = QHBoxLayout()
        for icon, tip, fn, key in (("chevron_up", tr("Sposta su (prima nell'ordine di lavoro)"), lambda: self.move(-1), "layers:up"),
                                   ("chevron_down", tr("Sposta giù"), lambda: self.move(1), "layers:down"),
                                   ("select_all", tr("Seleziona le forme di questo livello"), self.select_shapes, "layers:select"),
                                   ("settings", tr("Tutte le impostazioni…"), self.edit, "layers:settings")):
            b = QToolButton()
            b.setIcon(style.icon(icon))
            b.setToolTip(tip)
            b.setProperty("help_key", key)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        self.mat_btn = QPushButton(style.icon("library"), tr("Materiale…"))
        self.mat_btn.setToolTip(tr("Applica al livello i valori di un materiale (tabella Longer B1 40W + le tue voci)  Ctrl+M"))
        self.mat_btn.setProperty("help_key", "materials")
        self.mat_btn.clicked.connect(self.material_requested.emit)
        bar.addWidget(self.mat_btn)
        self.sort_btn = QPushButton(tr("Tagli per ultimi"))
        self.sort_btn.setToolTip(tr("Ordina: prima incisioni e riempimenti, per ultime le linee di taglio "
                                 "(così i pezzi non cadono prima di essere incisi)"))
        self.sort_btn.setProperty("help_key", "layers:sort")
        self.sort_btn.clicked.connect(self.sort_cuts_last)
        bar.addWidget(self.sort_btn)
        v.addLayout(bar)
        v.addWidget(section(tr("Impostazioni rapide")))
        g = QGridLayout()
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(3)
        self.q_mode = QComboBox()
        for m in MODES:
            self.q_mode.addItem(MODE_LABELS[m], m)
        self.q_speed = units.SpeedSpin(1, 36000, 1000, 100)
        self.q_pmax = _spin(0, 100, 20, 1, 1, " %")
        self.q_pmin = _spin(0, 100, 0, 1, 1, " %")
        self.q_passes = QSpinBox()
        self.q_passes.setRange(1, 100)
        self.q_interval = _spin(0.01, 5, 0.1, 3, 0.01, " mm")
        for r_, (lab, w, key) in enumerate(((tr("Modalità"), self.q_mode, "cs:mode"), (tr("Velocità"), self.q_speed, "cs:speed"),
                                            (tr("Potenza max"), self.q_pmax, "cs:power_max"),
                                            (tr("Potenza min"), self.q_pmin, "cs:power_min"),
                                            (tr("Passate"), self.q_passes, "cs:passes"),
                                            (tr("Interlinea"), self.q_interval, "cs:interval"))):
            l = QLabel(lab)
            l.setObjectName("muted")
            l.setProperty("help_key", key)
            w.setProperty("help_key", key)
            g.addWidget(l, r_ // 2, (r_ % 2) * 2)
            g.addWidget(w, r_ // 2, (r_ % 2) * 2 + 1)
        v.addLayout(g)
        for w in (self.q_mode,):
            w.currentIndexChanged.connect(self._quick_changed)
        for w in (self.q_speed, self.q_pmax, self.q_pmin, self.q_interval):
            w.valueChanged.connect(self._quick_changed)
        self.q_passes.valueChanged.connect(self._quick_changed)
        self._loading = False
        editor.changed.connect(self.refresh)
        editor.layer_assigned.connect(self.show_layer)
        self.refresh()

    def show_layer(self, index):
        """0.20.5: la riga evidenziata passa al livello appena assegnato alla selezione (segnalazione di Stefano
        Modena del 16/11: «l'ho messo verde, perché resta attivo il rosso?»). Se il livello non ha ancora forme, e
        quindi non ha una riga, non cambia niente. -> True se la riga c'è."""
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, Qt.UserRole) == index:
                if self.tree.currentItem() is not it:
                    self.tree.setCurrentItem(it)
                return True
        return False

    def _current_cs(self):
        it = self.tree.currentItem()
        if it is None:
            return None
        return self.ed.doc.layers.get(it.data(0, Qt.UserRole))

    # ---- 0.23.12: segni del lavoro in corso (li decide la finestra principale: job_marks)
    def set_job_marks(self, current, done):
        """current: indice del livello in incisione adesso (o None); done: indici dei livelli già incisi."""
        new = (current, frozenset(done or ()))
        if new == getattr(self, "_job_marks", (None, frozenset())):
            return
        self._job_marks = new
        self._apply_job_marks()
        self.tree.viewport().update()

    def job_mark_of(self, layer_index):
        from . import job_marks

        cur, done = getattr(self, "_job_marks", (None, frozenset()))
        return job_marks.kind_of(layer_index, cur, done)

    def job_mark_at(self, index):
        it = self.tree.topLevelItem(index.row()) if index.isValid() else None
        return None if it is None else self.job_mark_of(it.data(0, Qt.UserRole))

    def _apply_job_marks(self):
        """Suggerimento (e nome per i lettori di schermo) sulla cella del nome: il segno non è solo un disegno."""
        from . import job_marks

        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            t = job_marks.tip(self.job_mark_of(it.data(0, Qt.UserRole)))
            if it.toolTip(L_NAME) != t:
                it.setToolTip(L_NAME, t)
            it.setData(L_NAME, Qt.AccessibleDescriptionRole, t)

    def _cs_at(self, index):
        it = self.tree.topLevelItem(index.row()) if index.isValid() else None  # tabella piatta: riga = livello
        if it is None:
            return None
        return self.ed.doc.layers.get(it.data(0, Qt.UserRole))

    def refresh(self):
        cur = self._current_cs()
        cur_idx = cur.index if cur else None
        self._loading = True
        self.tree.blockSignals(True)
        self.tree.clear()
        layers = [cs for cs in self.ed.doc.used_layers() if cs.index != TOOL_LAYER]
        mono = style.mono_font(9)
        for cs in layers:
            it = QTreeWidgetItem()
            it.setData(0, Qt.UserRole, cs.index)
            it.setText(L_NAME, cs.label())
            it.setIcon(L_NAME, self._swatch_icon(cs.color))
            # 0.23.14: un livello che ripassa il contorno lo dice nella colonna della modalità
            it.setText(L_MODE, tr("{0} + contorno", MODE_LABELS[cs.mode]) if cs.outline_on() else MODE_LABELS[cs.mode])
            it.setText(L_SPEED, units.fmt(cs.speed, unit=False))
            it.setToolTip(L_SPEED, tr("{0:g} mm/min = {1:.1f} mm/s", cs.speed, cs.speed / 60))
            it.setText(L_POWER, f"{cs.power_max:g}")
            it.setText(L_PASSES, f"{cs.passes}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            for col, attr in _CHECK_ATTR.items():
                it.setCheckState(col, Qt.Checked if getattr(cs, attr) else Qt.Unchecked)
            for col in (L_SPEED, L_POWER, L_PASSES):
                it.setFont(col, mono)
                it.setTextAlignment(col, Qt.AlignRight | Qt.AlignVCenter)
            if not cs.output:
                for col in range(len(LAYER_COLS)):
                    it.setForeground(col, QColor(C["muted"]))
            self.tree.addTopLevelItem(it)
            if cs.index == cur_idx:
                self.tree.setCurrentItem(it)
        if self.tree.currentItem() is None and self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self._apply_job_marks()  # 0.23.12: la tabella è stata rifatta, i segni del lavoro in corso restano
        self.tree.blockSignals(False)
        self._loading = False
        self._load_quick()

    def _swatch_icon(self, color):
        return _swatch(color, 14)

    def _item_changed(self, it, col):
        """Spunte Inc./Vis./Aria.

        Il segnale arriva da DENTRO QTreeWidgetItem.setData: se qui ricostruissimo subito la tabella
        (editor.changed → refresh → tree.clear) l'elemento verrebbe distrutto mentre Qt lo sta ancora usando,
        e il programma si chiuderebbe (era il crash togliendo e rimettendo la spunta "Inc.").
        Per questo la modifica si applica un istante dopo, a evento concluso."""
        if self._loading or col not in _CHECK_ATTR:
            return
        self._apply(it.data(0, Qt.UserRole), {_CHECK_ATTR[col]: it.checkState(col) == Qt.Checked})

    def _apply(self, layer_index, vals):
        """Applica valori a un livello come azione annullabile, sempre fuori dall'evento della tabella."""
        def later():
            cs = self.ed.doc.layers.get(layer_index)
            if cs is None:
                return
            todo = {k: v for k, v in vals.items() if getattr(cs, k) != v}
            if not todo:
                self.refresh()  # es. spunta rimessa com'era: riallinea la tabella
                return

            def do():
                for k, v in todo.items():
                    setattr(cs, k, v)
            label = {"name": tr("Rinomina livello"), "mode": tr("Modalità livello"), "output": tr("Incidi livello"),
                     "show": tr("Mostra livello"), "air": tr("Aria livello")}.get(next(iter(todo)), "Impostazioni livello")
            self.ed.run(label, do)
        QTimer.singleShot(0, later)

    def _context_menu(self, pos):
        from PySide6.QtWidgets import QMenu

        it = self.tree.itemAt(pos)
        if it is None:
            return
        self.tree.setCurrentItem(it)
        cs = self._current_cs()
        m = QMenu(self)
        m.addAction(style.icon("settings"), tr("Tutte le impostazioni…"), self.edit)
        m.addAction(tr("Rinomina"), lambda: self.tree.editItem(it, L_NAME))
        mm = m.addMenu(tr("Modalità"))
        for mode in MODES:
            a = mm.addAction(MODE_LABELS[mode], lambda mode=mode: self._apply(cs.index, {"mode": mode}))
            a.setCheckable(True)
            a.setChecked(cs.mode == mode)
        m.addSeparator()
        m.addAction(tr("Incidi") if not cs.output else tr("Non incidere"),
                    lambda: self._apply(cs.index, {"output": not cs.output}))
        m.addAction(tr("Mostra") if not cs.show else tr("Nascondi"), lambda: self._apply(cs.index, {"show": not cs.show}))
        m.addAction(tr("Incidi solo questo livello"), lambda: self._solo(cs.index))
        m.addSeparator()
        m.addAction(style.icon("select_all"), tr("Seleziona le forme del livello"), self.select_shapes)
        m.addAction(style.icon("library"), tr("Applica un materiale…"), self.material_requested.emit)
        m.addAction(tr("Usa questi livelli per i progetti nuovi"), self.defaults_requested.emit)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _solo(self, layer_index):
        layers = [cs for cs in self.ed.doc.used_layers() if cs.index != TOOL_LAYER]

        def later():
            def do():
                for c in layers:
                    c.output = c.index == layer_index
            self.ed.run(tr("Incidi solo un livello"), do)
        QTimer.singleShot(0, later)

    def _load_quick(self):
        cs = self._current_cs()
        self._loading = True
        for w in (self.q_mode, self.q_speed, self.q_pmax, self.q_pmin, self.q_passes, self.q_interval):
            w.setEnabled(cs is not None)
        # 0.22.9 (Evo, K40): con la potenza sulla manopola della macchina i valori di potenza non contano: spenti
        knob = bool(getattr(self.get_profile(), "power_knob", False))
        for w in (self.q_pmax, self.q_pmin):
            if knob:
                w.setEnabled(False)
            w.setToolTip(tr("Su questa macchina la potenza si regola con la manopola: il lavoro accende e spegne "
                            "soltanto (la potenza dei livelli non conta)") if knob else "")
        if cs is not None:
            self.q_mode.setCurrentIndex(MODES.index(cs.mode))
            self.q_speed.setValue(cs.speed)
            self.q_pmax.setValue(cs.power_max)
            self.q_pmin.setValue(cs.power_min)
            self.q_passes.setValue(cs.passes)
            self.q_interval.setValue(cs.dpi and 25.4 / cs.dpi if cs.mode == "image" else cs.interval)
        self._loading = False

    def _quick_changed(self, *_):
        if self._loading:
            return
        cs = self._current_cs()
        if cs is None:
            return
        vals = dict(mode=self.q_mode.currentData(), speed=self.q_speed.value(), power_max=self.q_pmax.value(),
                    power_min=self.q_pmin.value(), passes=self.q_passes.value())
        iv = self.q_interval.value()
        if vals["mode"] == "image":
            vals["dpi"] = 25.4 / max(iv, 1e-3)
        else:
            vals["interval"] = iv
        self._apply(cs.index, vals)

    def edit(self):
        cs = self._current_cs()
        if cs is None:
            return
        dlg = CutSettingsDialog(cs, self.get_profile(), self)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.values()

            def do():
                for k, v in vals.items():
                    setattr(cs, k, v)
            self.ed.run(tr("Impostazioni di taglio"), do)

    def move(self, d):
        layers = [cs for cs in self.ed.doc.used_layers() if cs.index != TOOL_LAYER]
        cs = self._current_cs()
        if cs is None or cs not in layers:
            return
        i = layers.index(cs)
        j = i + d
        if not 0 <= j < len(layers):
            return
        layers[i], layers[j] = layers[j], layers[i]

        def do():
            for k, c in enumerate(layers):
                c.priority = k
        self.ed.run(tr("Ordine livelli"), do)

    def sort_cuts_last(self):
        layers = [cs for cs in self.ed.doc.used_layers() if cs.index != TOOL_LAYER]
        weight = {"image": 0, "fill": 1, "offset_fill": 2, "line": 3}

        def key(c):
            # a parità di modalità: prima i più leggeri (meno energia per mm)
            return (weight[c.mode], c.power_max * c.passes / max(c.speed, 1))

        ordered = sorted(layers, key=key)

        def do():
            for k, c in enumerate(ordered):
                c.priority = k
        self.ed.run(tr("Tagli per ultimi"), do)

    def select_shapes(self):
        cs = self._current_cs()
        if cs is not None:
            self.ed.select_layer(cs.index)


# ======================================================================= proprietà
class PropertiesPanel(QScrollArea):
    trace_requested = Signal()
    photo_requested = Signal()
    variables_requested = Signal()

    def __init__(self, editor, canvas):
        super().__init__()
        self.ed = editor
        self.cv = canvas
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.setWidget(self.host)
        self.lay = QVBoxLayout(self.host)
        self.lay.setContentsMargins(6, 4, 6, 6)
        self.lay.setSpacing(5)
        self.shape = None
        self._typing = QTimer(self)
        self._typing.setSingleShot(True)
        self._typing.setInterval(600)
        self._typing.timeout.connect(self.ed.commit)
        self.text_edit = None
        # 0.20.5 (Stefano Modena, 16/11): scelto uno strumento che ha le sue opzioni qui (Forme con la galleria,
        # rettangolo, poligono, stella), si vedono subito anche se c'è qualcosa di selezionato. Prima il pannello
        # restava sulle proprietà della selezione e la galleria compariva solo dopo aver disegnato una forma.
        self._tool_first = False
        editor.selection_changed.connect(self._selection_changed)
        editor.changed.connect(self._external_change)
        canvas.tool_changed.connect(self._tool_picked)
        self.rebuild()

    TOOLS_WITH_OPTIONS = ("special", "rect", "polygon", "star")

    def _tool_picked(self, name):
        self._tool_first = name in self.TOOLS_WITH_OPTIONS and bool(self.ed.selection)
        self.rebuild()

    def _selection_changed(self):
        self._tool_first = False  # una selezione nuova: tornano le proprietà di quello che è selezionato
        self.rebuild()

    def _external_change(self):
        # dopo annulla/ripeti la forma mostrata potrebbe essere stata ricreata
        if self._typing.isActive():
            return
        if self.shape is not None and self.shape not in self.ed.doc.shapes:
            self.rebuild()
            return
        self._update_radius_max()
        self._sync_radius()

    def _sync_radius(self):
        """0.18.2: il raggio si cambia anche dalla barra in alto: i campi del pannello seguono il dato (senza
        generare a loro volta una modifica)."""
        spins = getattr(self, "radius_spins", None) or []
        s = self.shape
        if not spins or not isinstance(s, (RectShape, PolygonShape)):
            return
        try:
            if isinstance(s, RectShape):
                vals = [RectShape.clamp_radius(s.radius, s.max_radius())] + s.corner_radii()
                each = getattr(self, "corner_each", None)
                if each is not None and each.isChecked() != (s.radii is not None):
                    each.blockSignals(True)
                    each.setChecked(s.radii is not None)
                    each.blockSignals(False)
                    spins[0].setEnabled(s.radii is None)
                    if spins[1:]:
                        spins[1].parentWidget().setVisible(s.radii is not None)
            else:
                vals = [max(0.0, min(s.radius, s.max_radius()))]
            for sp, v in zip(spins, vals):
                if abs(sp.value() - v) > 1e-9:
                    sp.blockSignals(True)
                    sp.setValue(v)
                    sp.blockSignals(False)
        except RuntimeError:  # pannello già ricostruito
            self.radius_spins = []

    def _update_radius_max(self):
        """0.17.15: il massimo del raggio segue le misure attuali (anche ridimensionando con il pannello aperto)."""
        lab = getattr(self, "radius_max", None)
        if lab is None or not isinstance(self.shape, RectShape):
            return
        try:
            lab.setText(tr("massimo {0:.2f} mm (metà del lato più corto)", self.shape.max_radius()))
        except RuntimeError:  # pannello già ricostruito
            self.radius_max = None

    def _clear(self):
        while self.lay.count():
            it = self.lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.text_edit = None
        self.radius_spins = []
        self.radius_max = None

    def rebuild(self):
        if self._typing.isActive():
            self._typing.stop()
            self.ed.commit()
        self._clear()
        sel = self.ed.selection
        tool_first = self._tool_first and bool(sel)
        self.shape = sel[0] if len(sel) == 1 and not tool_first else None
        s = self.shape
        if s is None:
            self._tool_options(0 if tool_first else len(sel))
        elif isinstance(s, TextShape):
            self._text(s)
        elif isinstance(s, RectShape):
            self._rect(s)
        elif isinstance(s, EllipseShape):
            self._ellipse(s)
        elif isinstance(s, PolygonShape):
            self._polygon(s)
        elif isinstance(s, ImageShape):
            self._image(s)
        elif isinstance(s, SpecialShape):
            self._special(s)
        elif isinstance(s, CodeShape):
            self._code(s)
        else:
            self._generic(s)
        if s is not None:
            self._common(s)
        self.lay.addStretch(1)
        from .widgets import shrinkable

        shrinkable(self.host)
        self._narrow()
        # il contenuto non deve mai comprimersi: se non ci sta, il pannello scorre
        self._fix_height()
        QTimer.singleShot(0, self._fix_height)

    def _narrow(self):
        """0.25.0 (Rino, Mac): con i caratteri larghi una sola riga lunga allargava tutto il pannello oltre il bordo. Le
        note vanno a capo; una casella troppo lunga si accorcia e il testo intero resta nel suggerimento."""
        for lab in self.host.findChildren(QLabel):
            if lab.objectName() == "muted":
                lab.setWordWrap(True)
        for box in self.host.findChildren(QCheckBox):
            box.setMinimumWidth(min(120, box.minimumSizeHint().width()))
            if not box.toolTip():
                box.setToolTip(box.text())

    def _fix_height(self):
        self.lay.invalidate()
        self.lay.activate()
        h = self.lay.sizeHint().height()
        if self.lay.hasHeightForWidth():  # righe andate a capo: servono più alte
            h = max(h, self.lay.heightForWidth(self.viewport().width()))
        self.host.setMinimumHeight(h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():
            self._fix_height()

    # ---- helper
    def _mod(self, label, **kw):
        if self.shape is not None:
            self.ed.modify(self.shape, label, **kw)

    def _form(self):
        w = QWidget()
        f = QFormLayout(w)
        f.setContentsMargins(0, 0, 0, 0)
        f.setVerticalSpacing(3)
        f.setHorizontalSpacing(8)
        f.setLabelAlignment(Qt.AlignLeft)
        # 0.25.0 (Rino, Mac): un campo che accanto al titolo non ci sta va sotto, non oltre il bordo del pannello
        f.setRowWrapPolicy(QFormLayout.WrapLongRows)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.lay.addWidget(w)
        return f

    def _tool_options(self, n):
        self.lay.addWidget(section(tr("Strumenti") if n == 0 else f"{n} oggetti selezionati"))
        if n:
            inf = ops.info(self.ed.selection)
            lab = QLabel(tr("Perimetro totale {0:.1f} mm · area {1:.1f} mm²\n{2} chiuse · {3} aperte · {4} nodi", inf['perimeter'], inf['area'], inf['closed'], inf['open'], inf['nodes']))
            lab.setObjectName("muted")
            self.lay.addWidget(lab)
            self._gray_row(self.ed.selection)  # 0.21.1: il grigio anche su più forme insieme
            return
        if getattr(self.cv.tool, "name", "") == "special":
            self._special_tool()
        f = self._form()
        o = self.cv.tool_options
        sides = QSpinBox()
        sides.setRange(3, 64)
        sides.setValue(o["sides"])
        sides.valueChanged.connect(lambda v: o.__setitem__("sides", v))
        f.addRow(tr("Lati del poligono"), sides)
        pts = QSpinBox()
        pts.setRange(3, 64)
        pts.setValue(o["star_points"])
        pts.valueChanged.connect(lambda v: o.__setitem__("star_points", v))
        f.addRow(tr("Punte della stella"), pts)
        ratio = _spin(0.05, 0.95, o["star_ratio"], 2, 0.05)
        ratio.valueChanged.connect(lambda v: o.__setitem__("star_ratio", v))
        f.addRow(tr("Rientranza stella"), ratio)
        rad = _spin(-500, 500, o["corner_radius"], 2, 0.5, " mm")
        rad.setToolTip(tr("Positivo: angoli arrotondati. Negativo: angoli raccordati verso l'interno. 0: spigoli vivi"))
        rad.valueChanged.connect(lambda v: o.__setitem__("corner_radius", v))
        f.addRow(tr("Raggio angoli rettangolo"), rad)
        self.lay.addWidget(section(tr("Testo nuovo")))
        self._font_controls(self.cv.text_defaults, None)
        tips = QLabel(tr("Suggerimenti\n· Clic su uno strumento e trascina sul piano\n· Doppio clic su un testo per modificarlo\n"
                      "· Doppio clic su una forma per modificarne i nodi\n· Spazio + trascina per spostare la vista"))
        tips.setObjectName("muted")
        tips.setWordWrap(True)
        self.lay.addWidget(tips)

    def _gallery(self, current, on_pick):
        """Griglia di pulsanti con tutte le forme della galleria."""
        grid = QGridLayout()
        grid.setSpacing(4)
        host = QWidget()
        host.setLayout(grid)
        grid.setContentsMargins(0, 0, 0, 0)
        for i, (key, spec) in enumerate(shapes_lib.SHAPES.items()):
            b = QToolButton()
            b.setIcon(shape_icon(key))
            b.setIconSize(QSize(32, 32))
            b.setStyleSheet("padding: 2px;")
            b.setToolTip(spec[0])
            b.setCheckable(True)
            b.setChecked(key == current)
            b.setAutoRaise(False)
            b.setFixedSize(44, 44)
            b.clicked.connect(lambda _=False, k=key: on_pick(k))
            grid.addWidget(b, i // 6, i % 6)
        self.lay.addWidget(host)

    def _special_tool(self):
        o = self.cv.tool_options
        cur = o.get("special", "arrow")
        self.lay.addWidget(section(tr("Galleria forme")))

        def pick(k):
            o["special"] = k
            self.rebuild()
        self._gallery(cur, pick)
        spec = shapes_lib.SHAPES[cur]
        lab = QLabel(tr("<b>{0}</b> · trascina sul piano (Maiusc = proporzioni giuste, Ctrl = dal centro) oppure fai clic per una forma da 30 mm.", spec[0]))
        lab.setWordWrap(True)
        lab.setObjectName("muted")
        self.lay.addWidget(lab)
        if spec[1] != "—":
            f = self._form()
            dec = spec[5]
            val = o.setdefault("special_param", {}).get(cur, spec[4])
            sp = _spin(spec[2], spec[3], val, dec, 1 if dec == 0 else 0.05)
            sp.valueChanged.connect(lambda v, k=cur: o["special_param"].__setitem__(k, v))
            f.addRow(spec[1], sp)

    def _special(self, s):
        self.lay.addWidget(section(s.describe()))

        def pick(k):
            if k != s.form:
                # 0.20.6: un ingranaggio nuovo ha i denti veri (opzioni vuote = valori predefiniti)
                self.ed.modify(s, tr("Cambia forma"), form=k, param=shapes_lib.default_param(k),
                               opts={} if k == "gear" else None)
                self.rebuild()
        self._gallery(s.form, pick)
        spec = shapes_lib.SHAPES[s.form]
        f = self._form()
        if spec[1] != "—":
            dec = spec[5]
            sp = _spin(spec[2], spec[3], s.param, dec, 1 if dec == 0 else 0.05)
            sp.valueChanged.connect(lambda v: self._mod(spec[1], param=v))
            f.addRow(spec[1], sp)
        if s.form == "gear":
            self._gear(s, f)
        lab = QLabel(tr("{0:.2f} × {1:.2f} mm (forma originale). Converti in tracciato (Ctrl+Maiusc+C) per modificarne i nodi.", s.w, s.h))
        lab.setObjectName("muted")
        lab.setWordWrap(True)
        self.lay.addWidget(lab)

    def _gear(self, s, f):
        """0.20.6: parametri dell'ingranaggio come nei programmi di disegno meccanico (core/gears)."""
        from ..core import gears

        if s.opts is None:  # ingranaggio di una versione precedente: resta com'era finché non si sceglie
            note = QLabel(tr("Ingranaggio delle versioni precedenti (denti semplici). Con i denti veri a evolvente "
                             "puoi scegliere modulo, angolo di pressione, gioco, foro e alleggerimenti."))
            note.setObjectName("muted")
            note.setWordWrap(True)
            f.addRow("", note)
            b = QPushButton(tr("Usa i denti veri (evolvente)"))
            b.clicked.connect(lambda: (self._mod(tr("Denti veri"), opts={}), self.rebuild()))
            f.addRow("", b)
            return
        z = int(round(s.param))
        m = s.gear_module()
        inf = gears.info(z, m, s.opts)

        def set_opt(label, key, value):
            o = dict(s.opts or {})
            o[key] = value
            self._mod(label, opts=gears.clean(o))

        def set_module(v):
            d = float(v) * (z + 2)  # diametro esterno vero; la ruota resta centrata dov'è
            sx, sy = s._scale()
            w2, h2 = d / sx, d / sy
            c = s.tf.map(QPointF(s.w / 2, s.h / 2))
            t = s.tf
            lin = QTransform(t.m11(), t.m12(), t.m21(), t.m22(), 0, 0)
            new_tf = QTransform.fromTranslate(-w2 / 2, -h2 / 2) * lin * QTransform.fromTranslate(c.x(), c.y())
            self._mod(tr("Modulo"), w=w2, h=h2, tf=new_tf)

        mod = _spin(0.1, 50.0, round(m, 3), 3, 0.25, " mm")
        mod.setToolTip(tr("Grandezza del dente: diametro primitivo = modulo × denti. Due ruote ingranano se hanno lo "
                          "stesso modulo e lo stesso angolo di pressione"))
        mod.valueChanged.connect(set_module)
        f.addRow(tr("Modulo"), mod)
        dims = QLabel(tr("esterno {0:.2f} · primitivo {1:.2f} · piede {2:.2f} mm\npasso {3:.2f} mm", inf["outer_d"],
                         inf["pitch_d"], inf["root_d"], inf["pitch"]))
        dims.setObjectName("muted")
        f.addRow(tr("Diametri"), dims)
        pa = QComboBox()
        for a in gears.PRESSURE_ANGLES:
            pa.addItem(f"{a:g}°", a)
        cur = float(s.opts.get("pa", 20.0))
        if pa.findData(cur) < 0:
            pa.addItem(f"{cur:g}°", cur)
        pa.setCurrentIndex(pa.findData(cur))
        pa.setToolTip(tr("20° è lo standard; 14,5° nelle ruote vecchie; 25° denti più robusti"))
        pa.currentIndexChanged.connect(lambda _i: set_opt(tr("Angolo di pressione"), "pa", pa.currentData()))
        f.addRow(tr("Angolo di pressione"), pa)
        bl = _spin(0.0, 2.0, float(s.opts.get("backlash", 0.0) or 0.0), 2, 0.05, " mm")
        bl.setToolTip(tr("Di quanto si assottiglia ogni dente: lascia spazio fra i denti (con il legno aiuta). Per "
                         "una coppia di ruote, metà su ciascuna"))
        bl.valueChanged.connect(lambda v: set_opt(tr("Gioco"), "backlash", v))
        f.addRow(tr("Gioco"), bl)
        fl = _spin(-0.01, 20.0, -0.01 if s.opts.get("fillet") is None else float(s.opts["fillet"]), 2, 0.1, " mm")
        fl.setSpecialValueText(tr("automatico"))
        fl.setToolTip(tr("Raccordo al piede del dente; automatico = 0,38 × modulo. Mai più largo del vano fra i denti"))
        fl.valueChanged.connect(lambda v: set_opt(tr("Raccordo al piede"), "fillet", None if v < 0 else v))
        f.addRow(tr("Raccordo al piede"), fl)
        ho = _spin(-0.01, 2000.0, -0.01 if s.opts.get("hole") is None else float(s.opts["hole"]), 2, 0.5, " mm")
        ho.setSpecialValueText(tr("automatico ({0:g} mm)", gears.hole_diameter(z, m, {})))
        ho.setToolTip(tr("Diametro del foro per l'albero; 0 = senza foro. Resta della stessa misura anche se "
                         "ingrandisci la ruota"))
        ho.valueChanged.connect(lambda v: set_opt(tr("Foro"), "hole", None if v < 0 else v))
        f.addRow(tr("Foro"), ho)
        fd = _spin(0.0, 1000.0, float(s.opts.get("flat", 0.0) or 0.0), 2, 0.1, " mm")
        fd.setToolTip(tr("Foro a D per gli alberi con il lato piatto: distanza dal centro al piatto (0 = foro tondo)"))
        fd.valueChanged.connect(lambda v: set_opt(tr("Foro a D"), "flat", v))
        f.addRow(tr("Foro a D"), fd)
        kw = _spin(0.0, 1000.0, float(s.opts.get("key_w", 0.0) or 0.0), 2, 0.5, " mm")
        kh = _spin(0.0, 1000.0, float(s.opts.get("key_h", 0.0) or 0.0), 2, 0.5, " mm")
        kw.setToolTip(tr("Cava per la linguetta: larghezza (0 = senza)"))
        kh.setToolTip(tr("Cava per la linguetta: profondità oltre il bordo del foro"))
        kw.valueChanged.connect(lambda v: set_opt(tr("Cava per linguetta"), "key_w", v))
        kh.valueChanged.connect(lambda v: set_opt(tr("Cava per linguetta"), "key_h", v))
        f.addRow(tr("Cava larghezza"), kw)
        f.addRow(tr("Cava profondità"), kh)
        sp = QComboBox()
        for n in gears.SPOKES:
            sp.addItem(tr("nessuno (ruota piena)") if n == 0 else tr("{0} finestre", n), n)
        sp.setCurrentIndex(max(0, sp.findData(int(s.opts.get("spokes", 0) or 0))))
        sp.setToolTip(tr("Finestre fra il mozzo e la corona: ruota più leggera e meno legno da tagliare. Solo se la "
                         "ruota è abbastanza grande"))
        sp.currentIndexChanged.connect(lambda _i: set_opt(tr("Alleggerimenti"), "spokes", sp.currentData()))
        f.addRow(tr("Alleggerimenti"), sp)

    def _code(self, s):
        from ..core import codes

        self.lay.addWidget(section(s.describe()))
        f = self._form()
        ed = QLineEdit(s.data)
        ed.setToolTip(tr("Variabili: {n} numero progressivo, {data}, colonne del CSV"))
        ed.editingFinished.connect(lambda: ed.text() != s.data and self._mod(tr("Contenuto del codice"), data=ed.text()))
        f.addRow(tr("Contenuto"), ed)
        if s.variable:
            f.addRow("", QLabel(tr("Ora mostra: «{0}»", s.shown_data())))
        if s.error:
            err = QLabel(s.error)
            err.setStyleSheet(css("color:#E5484D;"))
            err.setWordWrap(True)
            f.addRow("", err)
        b = QPushButton(tr("Modifica codice…"))
        b.clicked.connect(lambda: self.window().code_dialog())
        f.addRow("", b)
        lab = QLabel(tr("Incidi i codici in riempimento e prova la lettura col telefono prima di una serie."))
        lab.setObjectName("muted")
        lab.setWordWrap(True)
        self.lay.addWidget(lab)

    def _font_controls(self, d, shape):
        """Controlli carattere: d = dizionario di valori (default o forma)."""
        f = self._form()
        fam = FontCombo()
        fam.setEditable(False)
        fam.setMaxVisibleItems(24)
        fam.addItem(tr("— Linea singola (incisione veloce) —"))
        fam.model().item(0).setEnabled(False)
        for key, lab in textmod.SINGLE_LINE_FONTS.items():
            fam.addItem(lab, key)
        fam.insertSeparator(fam.count())
        fam.addItem(tr("— Font di sistema —"))
        fam.model().item(fam.count() - 1).setEnabled(False)
        heartbeat.beat()
        for name in textmod.system_families():
            heartbeat.beat()  # 0.22.6: con centinaia di caratteri installati questo giro dura: la schermata d'avvio batte
            fam.addItem(name, name)
            fam.setItemData(fam.count() - 1, QFont(name, 10), Qt.FontRole)
        i = fam.findData(d["family"])
        if i < 0:  # carattere non installato: ripiego su uno presente
            for alt in ("Arial", tr("Segoe UI"), "Inter", tr("DejaVu Sans"), tr("Liberation Sans")):
                i = fam.findData(alt)
                if i >= 0:
                    break
        if i < 0:
            i = next(k for k in range(fam.count()) if fam.itemData(k))
        fam.setCurrentIndex(i)
        if shape is None:
            d["family"] = fam.itemData(i)
        size = _spin(0.5, 500, d["size"], 2, 0.5, " mm")
        size.setToolTip(tr("Altezza reale delle MAIUSCOLE: 10 mm = una H alta 10 mm"))
        bold = QToolButton()
        bold.setIcon(style.icon("bold"))
        bold.setCheckable(True)
        bold.setChecked(d["bold"])
        italic = QToolButton()
        italic.setIcon(style.icon("italic"))
        italic.setCheckable(True)
        italic.setChecked(d["italic"])
        aligns = {}
        al_row = []
        for k, ic in (("left", "talign_left"), ("center", "talign_center"), ("right", "talign_right")):
            b = QToolButton()
            b.setIcon(style.icon(ic))
            b.setCheckable(True)
            b.setChecked(d["align"] == k)
            aligns[k] = b
            al_row.append(b)
        upper = QCheckBox("MAIUSCOLO")
        upper.setChecked(d["upper"])
        weld = QCheckBox(tr("Salda le lettere"))
        weld.setChecked(d["weld"])
        weld.setToolTip(tr("Unisce le lettere che si toccano: nessuna doppia bruciatura nei corsivi"))
        ls = _spin(-50, 50, d["letter_spacing"], 2, 0.1, " mm")
        ls.setToolTip(tr("Spaziatura orizzontale: mm in più (o in meno, con un valore negativo) fra una lettera e "
                         "l'altra. 0 = quella del carattere."))
        lsp = _spin(0.3, 5, d["line_spacing"], 2, 0.1, " ×")
        lsp.setToolTip(tr("Spaziatura verticale: distanza fra una riga e l'altra. 1 = normale (una volta e mezza "
                          "l'altezza delle maiuscole), 2 = il doppio."))
        fam.setToolTip(tr("Apri l'elenco e passa sui nomi (o usa le frecce): il testo selezionato si vede sul piano "
                          "con quel carattere; cambia davvero solo quando fai clic su un nome."))
        self.font_combo, self.letter_spin, self.line_spin = fam, ls, lsp
        f.addRow(tr("Carattere"), fam)
        f.addRow(tr("Altezza"), row(size, bold, italic))
        f.addRow(tr("Allineamento"), row(*al_row))
        f.addRow(tr("Spaziatura lettere"), ls)
        f.addRow(tr("Spaziatura righe"), lsp)
        f.addRow("", row(upper, weld))
        arc = _spin(-360, 360, d.get("arc", 0.0), 0, 15, "°")
        arc.setToolTip(tr("Testo curvo: ampiezza dell'arco occupato dal testo.\n"
                       "Positivo = a ponte (lettere sopra il cerchio), negativo = a sorriso, ±360° = cerchio intero.\n"
                       "0 = testo dritto."))
        arc_info = QLabel("")
        arc_info.setObjectName("muted")
        arc_info.setFont(style.mono_font(8.5))

        def arc_text():
            if shape is None or not shape.arc:
                arc_info.setText(tr("dritto") if not arc.value() else "")
                return
            plain = textmod.text_path(shape.shown_text(), shape.family, shape.size, shape.bold, shape.italic,
                                      shape.align, shape.letter_spacing, shape.line_spacing, shape.upper,
                                      shape.spacing_legacy)
            r = textmod.bend_radius(plain, shape.arc)
            arc_info.setText(tr("Ø {0:.1f} mm", abs(r) * 2))
        arc_text()
        f.addRow(tr("Curvatura"), row(arc, arc_info))

        def set_(key, val, label=tr("Carattere")):
            d[key] = val
            if shape is not None:
                self.ed.modify(shape, label, **{key: val})

        # 0.20.3: anteprima del carattere sul testo vero mentre scorri l'elenco. Non entra nella cronologia: alla
        # chiusura dell'elenco il testo torna com'era, poi (se hai scelto) arriva il cambio vero, annullabile.
        peek = {"orig": None}

        def preview(name):
            if shape is None:
                return
            if name is None:
                if peek["orig"] is not None:
                    shape.family, peek["orig"] = peek["orig"], None
                    shape.invalidate()
                    self.ed.preview_changed()
                return
            if peek["orig"] is None:
                peek["orig"] = shape.family
            if shape.family != name:
                shape.family = name
                shape.invalidate()
                self.ed.preview_changed()

        fam.hovered.connect(preview)
        fam.destroyed.connect(lambda *_: preview(None))  # pannello rifatto con l'elenco aperto: il testo torna com'era

        def choose(_i):
            preview(None)  # comunque sia arrivata la scelta, il cambio vero parte dal testo com'era
            if fam.currentData():
                set_("family", fam.currentData())
        fam.currentIndexChanged.connect(choose)
        size.valueChanged.connect(lambda v: set_("size", v, tr("Altezza testo")))
        bold.toggled.connect(lambda v: set_("bold", v))
        italic.toggled.connect(lambda v: set_("italic", v))
        upper.toggled.connect(lambda v: set_("upper", v))
        weld.toggled.connect(lambda v: set_("weld", v))
        ls.valueChanged.connect(lambda v: set_("letter_spacing", v))
        arc.valueChanged.connect(lambda v: (set_("arc", v, tr("Curvatura testo")), arc_text()))
        lsp.valueChanged.connect(lambda v: set_("line_spacing", v))
        for k, b in aligns.items():
            def on(checked, k=k):
                if checked:
                    for kk, bb in aligns.items():
                        if kk != k:
                            bb.blockSignals(True)
                            bb.setChecked(False)
                            bb.blockSignals(False)
                    set_("align", k)
            b.toggled.connect(on)

    def _text(self, s):
        self.lay.addWidget(section(tr("Testo")))
        te = QPlainTextEdit(s.text)
        te.setObjectName("textedit")
        te.setFixedHeight(84)
        te.setPlaceholderText(tr("Scrivi qui il testo (Invio = nuova riga)"))
        te.textChanged.connect(lambda: self._typed(te.toPlainText()))
        self.lay.addWidget(te)
        self.text_edit = te
        vb = QToolButton()
        vb.setText(tr("Inserisci variabile"))
        vb.setIcon(style.icon("variable"))
        vb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        vb.setPopupMode(QToolButton.InstantPopup)
        from PySide6.QtWidgets import QMenu
        from ..core import variables

        vm = QMenu(vb)
        items = [(tr("Numero di serie  {N}"), "{N}"), ("Numero a 3 cifre  {N:3}", "{N:3}"), ("Data  {DATA}", "{DATA}"),
                 ("Anno  {ANNO}", "{ANNO}"), ("Ora  {ORA}", "{ORA}")]
        items += [(f"Colonna CSV «{c}»", "{" + c + "}") for c in variables.columns()]
        for lab, tok in items:
            vm.addAction(lab, lambda tok=tok: te.insertPlainText(tok))
        vm.addSeparator()
        vm.addAction(tr("Numerazione e CSV…"), self.variables_requested.emit)
        vb.setMenu(vm)
        self.lay.addWidget(vb)
        if s.variable:
            shown = QLabel(tr("Ora mostra: «{0}»", s.shown_text()) + (tr("  (copia {0})", s.var_offset + 1) if s.var_offset else ""))
            shown.setWordWrap(True)
            shown.setObjectName("muted")
            self.lay.addWidget(shown)
        d = s.params()
        self._font_controls(d, s)
        if s.single_line:
            hint = QLabel(tr("Carattere a linea singola: usa un livello in modalità Linea per inciderlo con una passata."))
            hint.setWordWrap(True)
            hint.setObjectName("muted")
            self.lay.addWidget(hint)

        if isinstance(s, TextPathShape):
            b = QPushButton(tr("Posizione sulla curva…"))
            b.clicked.connect(lambda: self.window().text_path_dialog())
            self.lay.addWidget(b)
    def _typed(self, txt):
        s = self.shape
        if s is None:
            return
        if not self._typing.isActive():
            self.ed.begin(tr("Modifica testo"))
        s.text = txt
        s.invalidate()
        self.ed.preview_changed()
        self._typing.start()

    def focus_text(self):
        if self.text_edit is not None:
            self.text_edit.setFocus()
            self.text_edit.selectAll()

    def _rect(self, s):
        self.lay.addWidget(section(tr("Rettangolo")))
        f = self._form()
        mx = s.max_radius()  # 0.17.15: il massimo è quello delle misure attuali, e si vede
        # 0.20.5: da -massimo (angoli raccordati verso l'interno) a +massimo (arrotondati)
        inward = tr("Positivo: angoli arrotondati. Negativo: angoli raccordati verso l'interno. 0: spigoli vivi")
        r = _spin(-1000, 1000, RectShape.clamp_radius(s.radius, mx), 2, 0.5, " mm")
        r.setToolTip(inward)
        self.radius_max = QLabel()
        self.radius_max.setObjectName("muted")

        def clamp(sp, v):
            """Un valore oltre il massimo diventa il massimo (e si vede), invece di restare «bloccato»."""
            top = round(self.shape.max_radius(), 2) if isinstance(self.shape, RectShape) else abs(v)
            w = max(-top, min(v, top))
            if w != v:
                sp.blockSignals(True)
                sp.setValue(w)
                sp.blockSignals(False)
            return w

        r.valueChanged.connect(lambda v: self._mod(tr("Raggio angoli"), radius=clamp(r, v), radii=None))
        f.addRow(tr("Raggio angoli"), r)
        f.addRow("", self.radius_max)
        neg = QLabel(tr("Un valore negativo raccorda l'angolo verso l'interno"))
        neg.setObjectName("muted")
        neg.setWordWrap(True)
        f.addRow("", neg)
        # 0.17.13: raccordo anche su un angolo solo
        each = QCheckBox(tr("Ogni angolo a parte"))
        each.setToolTip(tr("Un raggio per ogni angolo: per arrotondarne solo uno o alcuni (0 = spigolo vivo)"))
        each.setChecked(s.radii is not None)
        f.addRow("", each)
        box = QWidget()
        g = QGridLayout(box)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(4)
        vals = list(s.radii) if s.radii is not None else [s.radius] * 4
        spins = []
        # ordine dei raggi: ↖ ↗ ↘ ↙; nella griglia come si vedono sul piano
        for i, (arrow, row_, col, tip) in enumerate((("↖", 0, 0, tr("Angolo in alto a sinistra")),
                                                     ("↗", 0, 2, tr("Angolo in alto a destra")),
                                                     ("↘", 1, 2, tr("Angolo in basso a destra")),
                                                     ("↙", 1, 0, tr("Angolo in basso a sinistra")))):
            sp = _spin(-1000, 1000, RectShape.clamp_radius(vals[i], mx), 2, 0.5, " mm")
            sp.setToolTip(tip + "\n" + inward)
            lab = QLabel(arrow)
            lab.setToolTip(tip)
            g.addWidget(lab, row_, col)
            g.addWidget(sp, row_, col + 1)
            spins.append(sp)

        def corner_changed(*_):
            self._mod(tr("Raggio di un angolo"), radii=[clamp(sp, sp.value()) for sp in spins])

        for sp in spins:
            sp.valueChanged.connect(corner_changed)
        self.corner_spins = spins
        self.corner_each = each
        self.radius_spins = [r] + spins
        self._update_radius_max()

        def toggled(on):
            box.setVisible(on)
            r.setEnabled(not on)
            if on:
                for sp in spins:
                    sp.blockSignals(True)
                    sp.setValue(r.value())
                    sp.blockSignals(False)
                self._mod(tr("Ogni angolo a parte"), radii=[r.value()] * 4)
            else:
                big = max((sp.value() for sp in spins), key=abs)
                r.blockSignals(True)
                r.setValue(big)
                r.blockSignals(False)
                self._mod(tr("Raggio angoli"), radii=None, radius=big)

        each.toggled.connect(toggled)
        box.setVisible(each.isChecked())
        r.setEnabled(not each.isChecked())
        f.addRow("", box)

    def _ellipse(self, s):
        self.lay.addWidget(section(tr("Ellisse")))
        lab = QLabel(tr("{0:.2f} × {1:.2f} mm (forma originale, prima delle trasformazioni)", s.w, s.h))
        lab.setObjectName("muted")
        self.lay.addWidget(lab)

    def _polygon(self, s):
        self.lay.addWidget(section(tr("Stella") if s.star else tr("Poligono")))
        f = self._form()
        sides = QSpinBox()
        sides.setRange(3, 64)
        sides.setValue(s.sides)
        sides.valueChanged.connect(lambda v: self._mod(tr("Lati"), sides=v))
        f.addRow(tr("Punte") if s.star else tr("Lati"), sides)
        if s.star:
            ratio = _spin(0.05, 0.95, s.star, 2, 0.05)
            ratio.valueChanged.connect(lambda v: self._mod(tr("Rientranza"), star=v))
            f.addRow(tr("Rientranza"), ratio)
        # 0.18.2: raggio degli angoli anche per poligoni e stelle (in mm veri, al massimo quello possibile)
        mx = s.max_radius()
        rad = _spin(0, 1000, min(s.radius, mx), 2, 0.5, " mm")

        def clamp(v):
            top = round(self.shape.max_radius(), 2) if isinstance(self.shape, PolygonShape) else v
            if v > top:
                rad.blockSignals(True)
                rad.setValue(top)
                rad.blockSignals(False)
                return top
            return v

        rad.valueChanged.connect(lambda v: self._mod(tr("Raggio angoli"), radius=clamp(v)))
        f.addRow(tr("Raggio angoli"), rad)
        lab = QLabel(tr("massimo {0:.2f} mm", mx))
        lab.setObjectName("muted")
        f.addRow("", lab)
        self.radius_spins = [rad]

    def _image(self, s):
        self.lay.addWidget(section(tr("Immagine")))
        f = self._form()
        img = self.ed.doc.images.get(s.image_id)
        if img is not None:
            dpi = img.width / max(s.w, 1e-6) * 25.4
            lab = QLabel(tr("{0} × {1} px  ·  {2:.0f} dpi alla dimensione attuale", img.width, img.height, dpi))
            lab.setObjectName("muted")
            self.lay.addWidget(lab)

        def slider(lo, hi, val, scale, label, key):
            sl = QSlider(Qt.Horizontal)
            sl.setRange(int(lo * scale), int(hi * scale))
            sl.setValue(int(val * scale))
            vl = QLabel(f"{val:g}")
            vl.setFixedWidth(36)
            vl.setFont(style.mono_font(9))
            sl.valueChanged.connect(lambda x: vl.setText(f"{x / scale:g}"))
            sl.sliderReleased.connect(lambda: self._mod(label, **{key: sl.value() / scale}))
            f.addRow(label, row(sl, vl, stretch=False))
            return sl

        slider(-100, 100, s.brightness, 1, tr("Luminosità"), "brightness")
        slider(-100, 100, s.contrast, 1, tr("Contrasto"), "contrast")
        slider(0.2, 4.0, s.gamma, 100, tr("Gamma"), "gamma")
        dp = QCheckBox(tr("Mostra il dithering sul disegno (come verrà inciso)"))
        dp.setChecked(self.cv.dither_preview)
        dp.toggled.connect(lambda v: (setattr(self.cv, "dither_preview", v), self.cv.sync()))
        self.lay.addWidget(dp)
        pb = QPushButton(style.icon("photo_prep"), tr("Prepara foto…"))
        pb.setToolTip(tr("Ritaglio, regolazioni, sfondo, forma e metodo di incisione con l'anteprima dei punti veri; "
                         "oppure la foto diventa linee e riempimenti  Ctrl+Alt+F"))
        pb.clicked.connect(self.photo_requested.emit)
        self.lay.addWidget(pb)
        if s.photo:
            pl = QLabel(tr("Foto preparata: riaprendo la finestra riparti dall'originale"))
            pl.setObjectName("muted")
            pl.setWordWrap(True)
            self.lay.addWidget(pl)
        tb = QPushButton(style.icon("trace"), tr("Vettorizza…"))
        tb.setToolTip(tr("Trasforma l'immagine in tracciati (contorno o linea centrale)  Alt+T"))
        tb.clicked.connect(self.trace_requested.emit)
        self.lay.addWidget(tb)
        cs = self.ed.doc.layers.get(s.layer)
        if cs is not None and cs.mode != "image":
            warn = QLabel(tr("⚠ Questa immagine è su un livello non in modalità Immagine: non verrà incisa."))
            warn.setWordWrap(True)
            warn.setStyleSheet(f"color:{C['warn']};")
            self.lay.addWidget(warn)

    def _generic(self, s):
        self.lay.addWidget(section(s.describe()))
        if ops.is_clip_group(s) and sum(isinstance(c, ImageShape) for c in s.children) == 1:
            # 0.21.1 (France_o): la foto ritagliata con una forma è un gruppo (foto + sagoma): da qui si riprepara la foto
            # come dal menu in alto, senza doverla prima «separare»
            pb = QPushButton(style.icon("photo_prep"), tr("Prepara foto…"))
            pb.setToolTip(tr("Ritaglio, regolazioni, sfondo, forma e metodo di incisione con l'anteprima dei punti veri; "
                             "oppure la foto diventa linee e riempimenti  Ctrl+Alt+F"))
            pb.clicked.connect(self.photo_requested.emit)
            self.lay.addWidget(pb)

    # ---- 0.21.1 (France_o): il grigio di una forma, scelto qui dentro (prima arrivava solo dai file SVG)
    def _gray_row(self, shapes):
        """Riga «Grigio» per le forme su un livello in Riempimento: 0% nero … 100% bianco, con il tono e la potenza che
        ne viene. Il primo grigio dato acceso anche «Potenza dal grigio» sul livello."""
        targets = self.ed.gray_targets(shapes)
        if not targets:
            return
        f = self._form()
        vals = {t.gray for t in targets}
        spin = QSpinBox()
        spin.setRange(-1, 100)
        spin.setSuffix(" %")
        spin.setSpecialValueText(tr("diversi") if len(vals) > 1 else tr("nessuno"))
        one = next(iter(vals)) if len(vals) == 1 else None
        spin.setValue(-1 if one is None else (one * 100 + 127) // 255)  # 0–255 → 0–100%, arrotondato
        spin.setToolTip(tr("Grigio del riempimento: 0% = nero (Potenza massima), 100% = bianco (non si incide), in mezzo "
                           "la potenza va in proporzione fino alla Potenza minima. «nessuno» = Potenza massima. Vale con "
                           "«Potenza dal grigio» acceso nelle impostazioni del livello (si accende da solo)."))
        swatch = QLabel()
        swatch.setFixedSize(18, 18)
        info = QLabel()
        info.setObjectName("muted")
        self.gray_spin = spin

        def show(v):
            g = None if v < 0 else (v * 255 + 50) // 100  # 0–100% → 0–255, 50% = 128
            col = "transparent" if g is None else f"rgb({g},{g},{g})"
            swatch.setStyleSheet(f"background:{col}; border:1px solid {C['border']}; border-radius:3px;")
            cs = self.ed.doc.layers.get(targets[0].layer)
            if cs is None or (v < 0 and len(vals) > 1):  # forme con grigi diversi: nessuna potenza sola da dire
                info.setText("")
                return
            from ..core.document import gray_power

            pw = gray_power(cs, g)  # senza grigio: Potenza massima
            info.setText(tr("potenza {0:.0f}%", pw) if pw > 0 else tr("non si incide"))

        def changed(v):
            show(v)
            if not self._typing.isActive():
                self.ed.begin(tr("Grigio della forma"))
            turned = self.ed.apply_gray(None if v < 0 else (v * 255 + 50) // 100, targets)
            if turned:
                self.ed.message.emit(tr("Acceso «Potenza dal grigio» sul livello: ogni forma si incide con la potenza "
                                        "del suo grigio"))
            self.ed.preview_changed()
            self._typing.start()

        show(spin.value())
        spin.valueChanged.connect(changed)
        f.addRow(tr("Grigio"), row(spin, swatch, info))

    def _common(self, s):
        self._gray_row([s])
        self.lay.addWidget(hline())
        inf = ops.info([s])
        b = s.bounds()
        lab = QLabel(tr("{0:.2f} × {1:.2f} mm  ·  perimetro {2:.1f} mm", b.width(), b.height(), inf['perimeter'])
                     + (tr("  ·  area {0:.1f} mm²", inf['area']) if inf["closed"] and not isinstance(s, ImageShape) else "")
                     + (tr("\n{0} nodi · ", inf['nodes']) + (tr("chiusa") if not inf["open"] else tr("{0} parti aperte", inf['open']))
                        if not isinstance(s, ImageShape) else ""))
        lab.setObjectName("muted")
        lab.setWordWrap(True)
        self.lay.addWidget(lab)
        lock = QCheckBox(tr("Bloccata (non si sposta né si modifica)"))
        lock.setChecked(s.locked)
        lock.toggled.connect(lambda v: self.ed.lock(v))
        self.lay.addWidget(lock)
