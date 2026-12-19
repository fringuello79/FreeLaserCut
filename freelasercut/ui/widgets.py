# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Componenti riutilizzabili: campo numerico con calcoli e unità, ancoraggio a 9 punti, sezioni."""
import ast
import math
import operator
import re

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QStyle, QStyleOptionFrame, QToolButton,
                               QVBoxLayout, QWidget)

from ..theme import C
from .. import heartbeat
from . import style
from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402

_UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, '"': 25.4, "pt": 25.4 / 72.0}
_FUNCS = {"sqrt": math.sqrt, "sin": lambda d: math.sin(math.radians(d)), "cos": lambda d: math.cos(math.radians(d)),
          "tan": lambda d: math.tan(math.radians(d)), "abs": abs, "round": round, "min": min, "max": max}
_CONST = {"pi": math.pi, "e": math.e}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}


def _ev(node):
    if isinstance(node, ast.Expression):
        return _ev(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_ev(node.left), _ev(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_ev(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONST:
        return _CONST[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return float(_FUNCS[node.func.id](*[_ev(a) for a in node.args]))
    raise ValueError(tr("espressione non valida"))


def evaluate(text, current=None, percent=False):
    """'120/3' -> 40 · '2in' -> 50.8 · '+5' / '*2' / '/4' agiscono sul valore attuale · '10cm + 5' -> 105.

    0.23.3: con percent=True (campi L, A e «%» della barra delle misure) una percentuale in fondo vale sul valore
    attuale: '150%' -> una volta e mezza, '+10%' -> un decimo in più, '-10%' -> un decimo in meno. Negli altri campi
    (per esempio la potenza, che ha « %» come unità) il simbolo resta un errore come prima."""
    t = text.strip().replace(",", ".")
    if not t:
        raise ValueError("vuoto")
    if percent and current is not None and t.endswith("%"):
        body = t[:-1].strip()
        if not body or "%" in body:
            raise ValueError(tr("espressione non valida"))
        if body[0] in "+-":
            return current * (1.0 + _ev(ast.parse(body, mode="eval")) / 100.0)
        return current * _ev(ast.parse(body, mode="eval")) / 100.0
    if current is not None and t[0] in "+*/" and len(t) > 1:
        t = f"({current}){t}"
    # unità in fondo a tutta l'espressione: "1/2in" = mezzo pollice
    m = re.match(r'^(.*?)\s*(mm|cm|m|in|"|pt)$', t)
    if m and not re.search(r'(mm|cm|in|pt|")', m.group(1)) and not re.search(r'\dm\b', m.group(1)):
        return _ev(ast.parse(f"({m.group(1)})*{_UNITS[m.group(2)]}", mode="eval"))
    # unità sui singoli numeri: 10cm + 5 -> (10*10) + 5
    t = re.sub(r"(\d+(?:\.\d*)?|\.\d+)\s*(mm|cm|m|in|\"|pt)\b|(\d+(?:\.\d*)?)\s*\"",
               lambda m: f"({m.group(1) or m.group(3)}*{_UNITS[m.group(2) or chr(34)]})", t)
    return _ev(ast.parse(t, mode="eval"))


class NumField(QLineEdit):
    """Campo numerico: accetta calcoli e unità, Invio applica, Esc ripristina, rotella/frecce cambiano il valore."""

    committed = Signal(float)

    def __init__(self, value=0.0, decimals=2, step=1.0, suffix="", width=78, minimum=None, maximum=None):
        super().__init__()
        self.setObjectName("num")
        self.decimals = decimals
        self.step = step
        self.suffix = suffix
        self.minimum, self.maximum = minimum, maximum
        self._value = float(value)
        self.setFixedWidth(width)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setToolTip(tr("Accetta calcoli e unità: 120/3 · 2in · 5cm · +10 · *2 · /3"))
        self.editingFinished.connect(self._commit)
        self._show()

    def value(self):
        return self._value

    def setValue(self, v, emit=False):
        self._value = float(v)
        # 0.23.19 (rapporto FLC-20261217-1823-1BAA): prima, con il campo ancora a fuoco dopo Invio, il testo restava il
        # numero scritto mentre il valore era già un altro (ruotato un gruppo, la casella torna a 0): uscendo dal
        # campo il testo diverso veniva applicato di nuovo e il gruppo girava due volte. Il testo si tiene solo se la
        # persona lo sta ancora scrivendo
        if not self.hasFocus():
            self._show()
        elif not self.isModified():
            # 0.23.19: con il campo a fuoco il testo si tocca solo se cambia davvero, e se era tutto
            # selezionato (pronto per scriverci sopra) lo resta: un aggiornamento non deve far scrivere in coda
            nuovo = f"{self._value:.{self.decimals}f}" + self.suffix
            if nuovo != self.text():
                tutto = bool(self.text()) and self.selectedText() == self.text()
                self._show()
                if tutto:
                    self.selectAll()
        if emit:
            self.committed.emit(self._value)

    def _show(self):
        self.setText(f"{self._value:.{self.decimals}f}" + self.suffix)

    def _clamp(self, v):
        if self.minimum is not None:
            v = max(self.minimum, v)
        if self.maximum is not None:
            v = min(self.maximum, v)
        return v

    def _commit(self):
        txt = self.text().replace(self.suffix, "") if self.suffix else self.text()
        try:
            v = self._clamp(evaluate(txt, self._value, getattr(self, "percent_ok", False)))
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            self._show()
            return
        changed = abs(v - self._value) > 1e-12
        self._value = v
        self._show()
        if changed:
            self.committed.emit(v)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._show()
            self.clearFocus()
            return
        if e.key() in (Qt.Key_Up, Qt.Key_Down):
            k = self.step * (10 if e.modifiers() & Qt.ShiftModifier else 0.1 if e.modifiers() & Qt.ControlModifier else 1)
            self._value = self._clamp(self._value + (k if e.key() == Qt.Key_Up else -k))
            self._show()
            self.committed.emit(self._value)
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e):
        if not self.hasFocus():
            e.ignore()
            return
        k = self.step * (1 if e.angleDelta().y() > 0 else -1)
        self._value = self._clamp(self._value + k)
        self._show()
        self.committed.emit(self._value)

    # ---------------------------------------------------------------- 0.19.6: freccette dentro il campo
    ARROW_W = 9  # larghezza della zona delle freccette (px), dentro il bordo destro
    ARROW_STEP = 0.1  # passo di partenza di un clic; Maiusc = ×10 (la tastiera e la rotella non cambiano)

    def enable_arrows(self, step_fn=None):
        """Due triangolini discreti dentro il bordo destro: clic = ±passo, tenendo premuto ripete, Maiusc = ×10.
        step_fn() dà il passo (dalle Preferenze); il testo non finisce sotto le freccette."""
        self._arrows = True
        self._arrow_step_fn = step_fn
        self._hover = 0
        self._rep_dir = 0
        self._rep = QTimer(self)
        self._rep.timeout.connect(self._repeat)
        self.setTextMargins(0, 0, self.ARROW_W + 1, 0)
        self.setMouseTracking(True)

    def arrow_step(self):
        fn = getattr(self, "_arrow_step_fn", None)
        try:
            v = float(fn()) if fn is not None else self.ARROW_STEP
        except (TypeError, ValueError):
            v = self.ARROW_STEP
        return v if 0 < v <= 1000 else self.ARROW_STEP

    def _arrow_at(self, pos):
        """+1 sulla freccetta su, −1 su quella giù, 0 fuori."""
        if not getattr(self, "_arrows", False) or pos.x() < self.width() - self.ARROW_W - 2:
            return 0
        return 1 if pos.y() < self.height() / 2 else -1

    def nudge(self, direction, big=False):
        """Un clic su una freccetta (direction +1/−1): il valore cambia del passo (×10 con Maiusc) e si applica."""
        if self.hasFocus():
            self._commit()  # un numero scritto e non ancora confermato vale come punto di partenza
        k = self.arrow_step() * (10 if big else 1)
        self._value = self._clamp(round(self._value + direction * k, 9))
        self._show()
        self.committed.emit(self._value)

    def _repeat(self):
        if self._rep_dir:
            self._rep.setInterval(70)
            self.nudge(self._rep_dir, self._rep_big)

    # ---------------------------------------------------------------- 0.20.3: largo quanto serve al testo
    def fit_text(self, *samples):
        """Il campo si allarga quanto serve perché questi testi si vedano interi con il carattere vero del campo
        (mai più stretto della larghezza data alla creazione). Nei modelli «8» sta per una cifra qualsiasi: si usa la
        più larga. Dalla 0.19.6 le freccette prendevano 10 px e la prima cifra di «310.33 mm» usciva tagliata."""
        self._fit_samples = tuple(samples)
        self._fit_base = getattr(self, "_fit_base", self.width())
        self._refit()

    def text_room(self):
        """Larghezza (px) che resta al testo dentro il campo: tolti bordo, margini e freccette."""
        opt = QStyleOptionFrame()
        self.initStyleOption(opt)
        inner = self.style().subElementRect(QStyle.SubElement.SE_LineEditContents, opt, self)
        m = self.textMargins()
        return inner.width() - m.left() - m.right() - 2 * self.TEXT_PAD

    def _refit(self):
        samples = getattr(self, "_fit_samples", None)
        if not samples or getattr(self, "_fitting", False):
            return
        self._fitting = True
        try:
            self.ensurePolished()  # il carattere del foglio di stile vale solo dopo
            fm = QFontMetricsF(self.font())
            wide = max("0123456789", key=fm.horizontalAdvance)
            need = max(fm.horizontalAdvance(s.replace("8", wide)) for s in samples)
            w = max(self._fit_base, int(math.ceil(need + (self.width() - self.text_room()) + 1)))
            if w != self.width():
                self.setFixedWidth(w)
        finally:
            self._fitting = False

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):  # tema, lingua, foglio di stile del Banco
            self._refit()

    def showEvent(self, e):
        super().showEvent(e)
        self._refit()

    TEXT_PAD = 2  # margine che Qt tiene a sinistra e a destra del testo di una casella

    def mousePressEvent(self, e):
        d = self._arrow_at(e.position()) if e.button() == Qt.LeftButton else 0
        if d:
            self._rep_dir, self._rep_big = d, bool(e.modifiers() & Qt.ShiftModifier)
            self.nudge(d, self._rep_big)
            self._rep.start(400)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if getattr(self, "_rep_dir", 0):
            self._rep_dir = 0
            self._rep.stop()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseMoveEvent(self, e):
        if getattr(self, "_arrows", False):
            h = self._arrow_at(e.position())
            if h != self._hover:
                self._hover = h
                self.setCursor(Qt.ArrowCursor if h else Qt.IBeamCursor)
                self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if getattr(self, "_arrows", False) and self._hover:
            self._hover = 0
            self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if not getattr(self, "_arrows", False):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx = self.width() - 2 - self.ARROW_W / 2.0
        h = self.height()
        for d, cy in ((1, h * 0.30), (-1, h * 0.70)):
            col = QColor(C["accent_hi"] if self._hover == d else C["muted"])
            path = QPainterPath()
            if d > 0:
                path.moveTo(cx - 3, cy + 1.5)
                path.lineTo(cx + 3, cy + 1.5)
                path.lineTo(cx, cy - 1.5)
            else:
                path.moveTo(cx - 3, cy - 1.5)
                path.lineTo(cx + 3, cy - 1.5)
                path.lineTo(cx, cy + 1.5)
            path.closeSubpath()
            p.fillPath(path, col)
        p.end()


class AnchorPicker(QWidget):
    """Griglia 3×3 per scegliere il punto di riferimento (0 = basso-sinistra ... 8 = alto-destra).

    0.23.14 (discussione 37 su GitHub, MicheleVilla ed Evoluzione2: «i quadratini sono scuri e si confondono con lo
    sfondo, non li avevo visti»): nella scheda Laser è più grande (46 px invece di 35) e i punti hanno il bordo del
    colore dei testi secondari invece di quello dei bordi (contrasto con il pannello da 1,3 a oltre 5, in tutti e due
    i temi); il punto sotto il mouse si illumina e un clic prende sempre il punto più vicino."""

    changed = Signal(int)
    EDGE, FILL, EDGE_ON, FILL_ON, EDGE_HOVER = "muted", "panel2", "text", "accent", "text"  # chiavi di theme.C

    def __init__(self, value=0, cell=12, gap=4):  # nella barra numerica: cell=5, gap=2 (alta quanto i campi)
        super().__init__()
        self.value = value
        self.cell, self.gap = cell, gap
        self._hover = -1
        s = 3 * cell + 2 * gap + 2
        self.setFixedSize(s, s)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip(tr("Punto di riferimento"))

    def setValue(self, v):
        self.value = v
        self.update()

    def _rect(self, i):
        col, row = i % 3, i // 3
        x = 1 + col * (self.cell + self.gap)
        y = 1 + (2 - row) * (self.cell + self.gap)
        return QRectF(x, y, self.cell, self.cell)

    def _at(self, pos):
        """Il punto più vicino a una posizione dentro il riquadro (anche negli spazi fra un punto e l'altro)."""
        step = self.cell + self.gap
        col = min(2, max(0, int((pos.x() - 1 + self.gap / 2.0) // step)))
        row = min(2, max(0, int((pos.y() - 1 + self.gap / 2.0) // step)))
        return (2 - row) * 3 + col

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r_c = 2 if self.cell < 8 else 3
        for i in range(9):
            # mezzo pixel dentro: il bordo cade su una riga intera di pixel e resta del suo colore pieno (a cavallo
            # di due righe veniva sfumato con lo sfondo, cioè più scuro)
            r = self._rect(i).adjusted(0.5, 0.5, -0.5, -0.5)
            on = i == self.value
            edge = self.EDGE_ON if on else self.EDGE_HOVER if i == self._hover else self.EDGE
            p.setPen(QPen(QColor(C[edge]), 1.5 if on and self.cell >= 8 else 1))
            p.setBrush(QColor(C[self.FILL_ON if on else self.FILL]))
            p.drawRoundedRect(r, r_c, r_c)

    def mouseMoveEvent(self, e):
        h = self._at(e.position())
        if h != self._hover:
            self._hover = h
            self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._at(e.position())
        self.value = i
        self.update()
        self.changed.emit(i)


class Swatch(QToolButton):
    def __init__(self, color, label="", tooltip=""):
        super().__init__()
        self.color = color
        self.label = label
        self.current = False
        self.used = False
        self.setFixedSize(26, 22)
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(QColor("#FFFFFF" if self.current else (C["accent_hi"] if self.underMouse() else C["border"])),
                      2 if self.current else 1))
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(r, 4, 4)
        if self.label:
            p.setPen(QColor("#FFFFFF"))
            p.setFont(style.ui_font(7, style.QFont.Weight.DemiBold))
            p.drawText(r, Qt.AlignCenter, self.label)
        if self.used:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(r.right() - 4, r.top() + 4), 2, 2)


class SqueezeRow(QFrame):
    """Riga orizzontale che, quando lo spazio non basta, nasconde i pezzi facoltativi invece di uscire dal pannello
    (0.19.2: la riga di connessione del pannello Laser era più larga del pannello e veniva tagliata a destra,
    insieme a tutto quello che c'era sotto)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._optional = []

    def set_optional(self, widgets):
        """I pezzi che possono sparire, dal primo che si toglie all'ultimo."""
        self._optional = list(widgets)

    def _fixed_width(self):
        lay = self.layout()
        if lay is None:
            return 0
        m = lay.contentsMargins()
        ws = [lay.itemAt(i).widget() for i in range(lay.count())]
        fixed = [w for w in ws if w is not None and w not in self._optional]
        return m.left() + m.right() + sum(w.minimumSizeHint().width() if w.minimumWidth() == 0 else w.minimumWidth()
                                           for w in fixed) + lay.spacing() * max(0, len(fixed) - 1)

    def minimumSizeHint(self):
        h = super().minimumSizeHint().height()
        return QSize(self._fixed_width(), h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        lay = self.layout()
        if lay is None:
            return
        need = self._fixed_width()
        for w in reversed(self._optional):  # l'ultimo dell'elenco è quello che resta più a lungo
            add = w.sizeHint().width() + lay.spacing()
            show = need + add <= self.width()
            w.setVisible(show)
            if show:
                need += add


def shrinkable(root, cap=74):
    """Campi numerici e menu a tendina possono stringersi: il pannello si adatta alla larghezza dello schermo."""
    from PySide6.QtWidgets import QAbstractSpinBox, QComboBox

    for w in root.findChildren(QAbstractSpinBox) + root.findChildren(QComboBox):
        if w.minimumWidth() == 0:
            w.setMinimumWidth(min(w.minimumSizeHint().width(), cap))


def section(title):
    """Intestazione di sezione per i pannelli."""
    lab = QLabel(title.upper())
    lab.setStyleSheet(fontscale.css(
        f"color:{C['muted']}; font-size:7.5pt; font-weight:700; letter-spacing:0.6px; padding-top:4px;"))
    return lab


def hline():
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color:{C['border']}; background:{C['border']}; max-height:1px;")
    return f


def row(*widgets, stretch=True, spacing=6):
    heartbeat.beat()
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for x in widgets:
        if isinstance(x, str):
            lab = QLabel(x)
            lab.setObjectName("muted")
            h.addWidget(lab)
        else:
            h.addWidget(x)
    if stretch:
        h.addStretch(1)
    return w


# ================================================================ mezzetinte: le misure dei punti (0.19.0)
def halftone_size_tip():
    return tr("Solo con il metodo «Mezzetinte (retino)»: ingrandisce o rimpicciolisce tutti i punti lasciando ferma la "
              "distanza fra loro (la cella). 100% = il punto è grande quanto è scura la foto in quel posto. Più di "
              "100% = punti più grossi, incisione più scura; meno di 100% = punti più piccoli e staccati, incisione "
              "più chiara.")


def halftone_note(cell_mm, size_pct, dpi):
    """Le misure dei punti del retino, in parole, con gli avvisi quando servono (testo con il grassetto)."""
    from ..core import halftone

    d = halftone.dots(cell_mm, size_pct, dpi)
    text = tr("Punti del retino: il più grande {0:.2f} mm (nero pieno), il più piccolo {1:.2f} mm (zone chiare). "
              "Righe a {2:.2f} mm.", d["big"], d["small"], d["step"])
    if d["merged"]:
        text += " " + tr("Nel nero pieno i punti si fondono: nessun bianco fra loro.")
    if d["clamped"]:
        text += "<br>⚠ " + tr("La cella è più stretta di due righe: viene usata una cella di {0:.2f} mm. Aumenta la "
                              "cella o la risoluzione.", d["cell"])
    elif d["fine"]:
        text += "<br>⚠ " + tr("Nelle zone chiare i punti sarebbero più fini di una riga: lì il laser fa puntini singoli "
                              "e irregolari. Per averli tondi anche nei chiari aumenta la cella, la dimensione del punto "
                              "o la risoluzione.")
    return text
