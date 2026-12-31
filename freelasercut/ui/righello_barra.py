# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0 (Ale, 29/12/2026): un pulsante solo per i due righelli, con il suo piccolo menu.

Il righello misura e basta (Misura, M); il righello con il lucchetto mette una quota che tiene la distanza fra due
oggetti (Quota, D). Passando con il mouse sul pulsante compaiono i due strumenti; il pulsante
mostra l'ultimo usato. Le azioni sono quelle della finestra principale: qui non c'è nessun comando nuovo.
"""
from PySide6.QtCore import QPoint, QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from .. import fontscale
from ..i18n import tr
from ..theme import C
from . import style
from .nodi_barra import HIDE_MS, SHOW_MS, _Hover

STRUMENTI = ("measure", "quota")


def voci():
    """(strumento, nome, che cosa fa, icona, tasto)"""
    return [("measure", tr("Misura"), tr("Legge una distanza, non lascia niente sul disegno"), "measure", "M"),
            ("quota", tr("Quota"), tr("Tiene due oggetti alla distanza che scrivi"), "quota", "D")]


class RulerButton(QToolButton):
    """Il pulsante nella barra. `menu_box` è il riquadro con i due strumenti."""

    def __init__(self, win, side="right"):
        super().__init__()
        self.win = win
        self.setAutoRaise(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setDefaultAction(win.tool_actions["measure"])
        self.menu_box = RulerBox(win, self, side)
        win.canvas.tool_changed.connect(self._cambiato)

    def _cambiato(self, name):
        if name not in STRUMENTI:
            return
        act = self.win.tool_actions[name]
        prima = self.defaultAction()
        if act is prima:
            return
        self.setDefaultAction(act)
        self.removeAction(prima)  # altrimenti il pulsante risulterebbe di tutti e due (linguetta dello strumento bloccato)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)  # il triangolino nell'angolo: qui sotto c'è dell'altro
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["muted"]))
        r, k = self.rect(), 5
        x, y = r.right() - 2, r.bottom() - 2
        p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - k, y), QPointF(x, y - k)]))
        p.end()


class RulerBox(QFrame):
    def __init__(self, win, button, side):
        super().__init__(win)
        self.setObjectName("rulerBox")
        self.win, self.button, self.side = win, button, side
        self.righe = {}
        self._show_t = QTimer(self, singleShot=True, interval=SHOW_MS, timeout=self.open)
        self._hide_t = QTimer(self, singleShot=True, interval=HIDE_MS, timeout=self._maybe_hide)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(2)
        for nome, titolo, testo, icona, tasto in voci():
            b = QToolButton()
            b.setObjectName("rulerRow")
            b.setAutoRaise(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setAccessibleName(titolo)
            b.setAccessibleDescription(testo)
            h = QHBoxLayout(b)
            h.setContentsMargins(8, 5, 10, 5)
            h.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(style.icon(icona).pixmap(QSize(22, 22)))
            t = QLabel(f"<b>{titolo}</b><br><span style='color:{C['muted']}'>{testo}</span>")
            k = QLabel(tasto)
            k.setObjectName("rulerKey")
            for x in (ic, t, k):
                x.setAttribute(Qt.WA_TransparentForMouseEvents)
            h.addWidget(ic)
            h.addWidget(t, 1)
            h.addWidget(k)
            b.clicked.connect(lambda _=False, n=nome: self.scegli(n))
            v.addWidget(b)
            self.righe[nome] = b
        self.setStyleSheet(fontscale.css(f"""
QFrame#rulerBox {{ background: {C['panel']}; border: 1px solid {C['border']}; border-radius: 10px; }}
QToolButton#rulerRow {{ border: none; border-radius: 6px; background: transparent; }}
QToolButton#rulerRow:hover {{ background: {C['border']}; }}
QFrame#rulerBox QLabel {{ color: {C['text']}; background: transparent; }}
QFrame#rulerBox QLabel#rulerKey {{ color: {C['muted']}; }}
"""))
        self.misura()
        self.hide()
        self._hover = _Hover(self)
        button.installEventFilter(self._hover)
        self.installEventFilter(self._hover)
        win.canvas.tool_changed.connect(self._strumento_cambiato)

    def misura(self):
        m = [b.layout().sizeHint() for b in self.righe.values()]
        w, h = max(s.width() for s in m), max(s.height() for s in m)
        for b in self.righe.values():
            b.setFixedSize(w, h)
        self.adjustSize()

    def scegli(self, nome):
        self.close_bar()
        self.win.tool_actions[nome].trigger()

    # ---- comparsa: come la barretta dei nodi
    def open(self):
        win, b = self.win, self.button
        self.misura()
        g = b.mapTo(win, QPoint(0, 0))
        if self.side == "top":
            x, y = g.x() + b.width() // 2 - self.width() // 2, g.y() - self.height() - 6
        else:
            x, y = g.x() + b.width() + 6, g.y() - 8
        self.move(max(4, min(x, win.width() - self.width() - 4)), max(4, min(y, win.height() - self.height() - 4)))
        self.show()
        self.raise_()

    def _strumento_cambiato(self, _nome=None):
        """Scelto uno strumento, la barretta si chiude (metodo e non lambda: la barretta può sparire prima del piano)."""
        self.close_bar()

    def close_bar(self):
        self._show_t.stop()
        self._hide_t.stop()
        self.hide()

    def hover_in(self, obj):
        self._hide_t.stop()
        if obj is self.button and not self.isVisible() and self.button.isEnabled():
            self._show_t.start()

    def hover_out(self, obj):
        self._show_t.stop()
        if self.isVisible():
            self._hide_t.start()

    def _maybe_hide(self):
        if not (self.underMouse() or self.button.underMouse()):
            self.close_bar()
