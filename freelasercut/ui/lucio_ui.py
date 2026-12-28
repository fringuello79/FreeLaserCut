# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Lucio (0.23.6, in prova): l'assistente che risponde alle domande dentro il programma.

Idea di Ale (28/11/2026): un personaggio, la testa laser del logo con monocolo e papillon, che trova la risposta in
fretta, con un po' di ironia all'inglese, e che vola a mostrare il comando. Regole:
- solo con l'interfaccia in italiano, inglese o tedesco (le lingue in cui sono scritte le risposte: lucio/schede_*.py);
- si può spegnere: Impostazioni → Assistente Lucio → Acceso / Senza voli / Spento. Spento = niente pulsante e il
  motore non viene nemmeno caricato;
- non inventa: sceglie fra risposte scritte e controllate (lucio/motore.py); se non è sicuro propone, se non sa lo dice;
- mentre il laser lavora non vola e non apre menu: risponde solo a parole;
- una domanda parte verso chi sviluppa solo se la persona lo chiede, ogni volta, dopo aver visto il testo esatto
  (ripulito da email, telefoni, percorsi…). Niente file, foto, progetti, nome del PC.
Le frasi di Lucio non passano da tr(): è il suo archivio in italiano. Passano da tr() le voci di menu e la guida.
"""
import math
import os
import threading

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPlainTextEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget)

from .. import __version__, i18n, support
from ..i18n import tr
from . import style

MODI = ("on", "noflight", "off")
CHIAVE_MODO, CHIAVE_INVIO = "lucio_mode", "lucio_send_off"
POSE_DIR = os.path.join(style.ASSETS, "lucio")
ARANCIO = "#FF7A1A"
TOOL_LAYER = 30
PANNELLO_QSS = """
QFrame#lucioPanel { background: palette(window); border: 1px solid %(a)s; border-radius: 10px; }
QPushButton#lucioScelta { text-align: left; padding: 5px 9px; }
""" % {"a": ARANCIO}


LINGUE = ("it", "en", "de")  # le lingue in cui Lucio risponde (motore.LINGUE)


def disponibile():
    return i18n.language() in LINGUE


def _f(testo):
    """Una frase di Lucio nella lingua dell'interfaccia (in italiano è lei stessa)."""
    if i18n.language() == "it":
        return testo
    from ..lucio import motore
    return motore.lingua(i18n.language()).f(testo)


def modo(qs):
    v = str(qs.value(CHIAVE_MODO, "on") or "on")
    return v if v in MODI else "on"


def posa(nome, lato=96):
    """L'immagine di una posa, alla grandezza chiesta (None se il file manca: Lucio funziona lo stesso, senza faccia)."""
    p = os.path.join(POSE_DIR, nome + ".png")
    if not os.path.exists(p):
        return None
    pm = QPixmap(p)
    return pm.scaled(lato, lato, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pm.isNull() else None


# guance di ogni posa, in pixel della figura da 192 (le pose in volo non ci sono)
GUANCE = {
    "evviva": ((62, 103), (127, 104)),
    "fermo": ((62, 103), (127, 104)),
    "indica_dx": ((51, 105), (116, 106)),
    "indica_giu_dx": ((55, 105), (120, 106)),
    "indica_giu_sx": ((69, 102), (134, 103)),
    "indica_su_dx": ((56, 105), (121, 106)),
    "indica_su_sx": ((68, 103), (133, 104)),
    "indica_sx": ((71, 102), (136, 103)),
    "non_so": ((62, 104), (127, 105)),
    "saluta": ((57, 105), (122, 106)),
}


def faccia(lato=22):
    """La testa di Lucio (monocolo e papillon), ritagliata dalla posa «fermo»: riempie il pulsante, così si riconosce
    anche piccola. Se la figura manca, l'icona disegnata."""
    pm = QPixmap(os.path.join(POSE_DIR, "fermo.png"))
    if pm.isNull():
        return QIcon(os.path.join(style.ASSETS, "icons", "lucio.svg"))
    k = pm.width() / 192.0
    testa = pm.copy(QRect(int(30 * k), int(2 * k), int(132 * k), int(120 * k)))
    return QIcon(testa.scaled(lato * 3, lato * 3, Qt.KeepAspectRatio, Qt.SmoothTransformation))


BOTTONE_QSS = """
QToolButton#lucioButton { border: 1px solid %(a)s; border-radius: 6px; padding: 0px 7px 0px 3px; font-weight: 600; }
QToolButton#lucioButton:hover { background: rgba(255, 122, 26, 60); }
""" % {"a": ARANCIO}


# ---------------------------------------------------------------- quello che Lucio legge dal programma
def percorsi_menu(win):
    """{id(azione): [menu, sottomenu…, azione]} e il testo «Disponi → Allinea → Centra i centri»."""
    out = {}

    def giro(menu, via, nomi):
        for a in menu.actions():
            if a.isSeparator():
                continue
            t = a.text().replace("&", "").split("\t")[0]
            if a.menu():
                giro(a.menu(), via + [a], nomi + [t])
            elif id(a) not in out:
                out[id(a)] = (via + [a], nomi + [t])

    for top in win.menuBar().actions():
        if top.menu():
            giro(top.menu(), [top], [top.text().replace("&", "")])
    return out


def _dove(nomi):
    return " → ".join(n if i == 0 else "«{0}»".format(n) for i, n in enumerate(nomi))


IN_PROVA = ("axis_calib", "calibra_piano", "kerf_test", "pointer", "laser_on_cross", "cross_here")


def catalogo(win):
    """Una voce per ogni comando e per ogni scheda della guida, con il posto dove sta adesso nel programma."""
    from .help_texts import HELP

    menu = percorsi_menu(win)
    voci, viste = [], set()
    azioni = dict(win.acts)
    azioni.update({"tool:" + k: a for k, a in getattr(win, "tool_actions", {}).items()})
    for k, a in azioni.items():
        if k in IN_PROVA and not a.isVisible():  # chi non ha sbloccato le funzioni in prova non le troverebbe
            viste.add(k)
            continue
        testo = a.text().replace("&", "").split("\t")[0]
        h = HELP.get(k)
        via = menu.get(id(a))
        if k.startswith("tool:"):
            dove = _f("barra degli strumenti da disegno → «{0}»").format(testo)
        elif k.startswith("node_"):
            dove = _f("strumento «Modifica nodi», tasto destro su un nodo → «{0}»").format(testo)
        elif via:
            dove = _dove(via[1])
        else:
            dove = ""
        voci.append(dict(chiave=k, titolo=testo, dove=dove, tasti=a.shortcut().toString(),
                         testo=(h[1] if h else "") or a.statusTip() or a.toolTip()))
        viste.add(k)
    for k, h in HELP.items():
        if k not in viste and isinstance(h, tuple) and len(h) >= 2 and isinstance(h[1], str):
            voci.append(dict(chiave=k, titolo=str(h[0]), dove="", tasti="", testo=h[1]))
    return voci


def stato(win):
    """Quello che serve a «guardo io» (motore.controlla). Solo conteggi e nomi dei livelli: niente del disegno."""
    doc, ctl, prof = win.editor.doc, win.ctl, win.profile
    usati, fuori = set(), False
    for s in doc.shapes:
        b = s.bounds()
        if b.left() < -0.01 or b.top() < -0.01 or b.right() > prof.bed_x + 0.01 or b.bottom() > prof.bed_y + 0.01:
            fuori = True
        for leaf, _ in s.leaves():
            if leaf.layer != TOOL_LAYER and not leaf.hidden:
                usati.add(leaf.layer)
    livelli = []
    for i in sorted(usati):
        cs = doc.layer(i)
        livelli.append(dict(nome=cs.label(), forme=True, incidi=bool(cs.output), potenza=float(cs.power_max)))
    return dict(collegato=bool(ctl.connected), lavoro=bool(ctl.job_active or getattr(ctl, "checking", False)),
                livelli=livelli, fuori_piano=fuori)


# ---------------------------------------------------------------- il volo e l'anello
def _sopra_tutto(w):
    w.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput
                     | Qt.NoDropShadowWindowHint)
    w.setAttribute(Qt.WA_TranslucentBackground)
    w.setAttribute(Qt.WA_ShowWithoutActivating)
    w.setAttribute(Qt.WA_TransparentForMouseEvents)
    w.setFocusPolicy(Qt.NoFocus)


class Anello(QWidget):
    """Un contorno arancione che pulsa attorno al comando indicato. Non prende mai il mouse."""

    def __init__(self):
        super().__init__(None)
        _sopra_tutto(self)
        self._t = 0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)

    def mostra(self, rect_globale, ms=6000):
        self.setGeometry(rect_globale.adjusted(-5, -5, 5, 5))
        self._t = 0
        self.show()
        self.raise_()
        self._timer.start()
        QTimer.singleShot(ms, self.hide)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self._t += 1
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(ARANCIO)
        c.setAlpha(int(150 + 100 * math.sin(self._t / 3.0)))
        p.setPen(QPen(c, 3))
        p.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 6, 6)


class Volo(QWidget):
    """Lucio che vola: una finestrella trasparente sopra tutto, spinta dal getto blu dell'ugello."""
    arrivato = Signal()
    LATO = 84

    def __init__(self):
        super().__init__(None)
        _sopra_tutto(self)
        self.resize(self.LATO, self.LATO + 22)
        self._pm, self._getto, self._t = None, False, 0
        self._da, self._a, self._c = QPointF(), QPointF(), QPointF()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._passo)
        self.anim.finished.connect(self._fine)
        self._bob = QTimer(self)
        self._bob.setInterval(50)
        self._bob.timeout.connect(self._ondeggia)
        self._posa_fine, self._nascondi = "fermo", False

    def _metti(self, nome):
        self._pm = posa(nome, self.LATO)
        self.update()

    def vola(self, da, a, posa_fine="fermo", nascondi=False):
        """da, a: punti globali (centro di Lucio). Curva morbida, più alta se il tragitto è lungo."""
        self._da, self._a = QPointF(da), QPointF(a)
        d = math.hypot(a.x() - da.x(), a.y() - da.y())
        self._c = QPointF((da.x() + a.x()) / 2, min(da.y(), a.y()) - min(160.0, d * 0.25))
        self._posa_fine, self._nascondi = posa_fine, nascondi
        self._getto = True
        self._metti("volo_sx" if a.x() < da.x() - 20 else "volo_dx" if a.x() > da.x() + 20 else "volo_su")
        self.anim.stop()
        self.anim.setDuration(int(max(500, min(1400, 350 + d * 0.9))))
        self._passo(0.0)
        self.show()
        self.raise_()
        self._bob.start()
        self.anim.start()

    def _passo(self, t):
        t = float(t)
        u = 1 - t
        x = u * u * self._da.x() + 2 * u * t * self._c.x() + t * t * self._a.x()
        y = u * u * self._da.y() + 2 * u * t * self._c.y() + t * t * self._a.y()
        self.move(int(x - self.width() / 2), int(y - self.LATO / 2))

    def _fine(self):
        self._getto = not self._nascondi
        self._metti(self._posa_fine)
        if self._nascondi:
            self._bob.stop()
            self.hide()
        self.arrivato.emit()

    def _ondeggia(self):
        self._t += 1
        if self.anim.state() != QVariantAnimation.Running:  # fermo in aria: su e giù di poco
            self.move(self.x(), int(self._a.y() - self.LATO / 2 + 3 * math.sin(self._t / 4.0)))
        self.update()

    def ferma(self):
        self.anim.stop()
        self._bob.stop()
        self.hide()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self._getto:  # il getto blu sotto l'ugello, che tremola
            h = 16 + 5 * math.sin(self._t * 1.3)
            cx, cy = self.width() / 2, self.LATO - 6
            g = QRadialGradient(QPointF(cx, cy + h / 2), h)
            g.setColorAt(0, QColor(255, 255, 255, 230))
            g.setColorAt(0.35, QColor(120, 205, 255, 200))
            g.setColorAt(1, QColor(30, 144, 255, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy + h / 2), 7, h)
        if self._pm is not None:
            p.drawPixmap(int((self.width() - self._pm.width()) / 2), 0, self._pm)


# ---------------------------------------------------------------- la finestrella delle domande
class Pannello(QFrame):
    """Il fumetto di Lucio: figlio della finestra principale, in basso a destra sopra la barra di stato."""
    chiesto = Signal(str)

    def __init__(self, win):
        super().__init__(win)
        self.setObjectName("lucioPanel")
        self.setStyleSheet(PANNELLO_QSS)
        self.setFixedWidth(430)
        self.hide()
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        testa = QHBoxLayout()
        self.faccia = QLabel()
        self.faccia.setFixedSize(84, 84)
        self.faccia.setAlignment(Qt.AlignCenter)
        testa.addWidget(self.faccia, 0, Qt.AlignTop)
        col = QVBoxLayout()
        riga = QHBoxLayout()
        nome = QLabel("<b>Lucio</b>")
        # 0.23.12 (Ale, 5/12): tolta la scritta «IN PROVA» accanto al nome
        chiudi = QToolButton()
        chiudi.setText("✕")
        chiudi.setAutoRaise(True)
        chiudi.setToolTip(_f("Chiudi (Esc)"))
        chiudi.clicked.connect(self.hide)
        riga.addWidget(nome)
        riga.addStretch(1)
        riga.addWidget(chiudi)
        col.addLayout(riga)
        self.fumetto = QLabel()
        self.fumetto.setObjectName("lucioBubble")
        self.fumetto.setWordWrap(True)
        self.fumetto.setTextFormat(Qt.RichText)
        self.fumetto.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.fumetto.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(self.fumetto)
        area.setFixedHeight(84)
        self.area = area
        col.addWidget(area)
        testa.addLayout(col, 1)
        v.addLayout(testa)
        self.tasti = QVBoxLayout()   # proposte, «Mostrami», «Ti è stata utile?»
        self.tasti.setSpacing(4)
        v.addLayout(self.tasti)
        sotto = QHBoxLayout()
        self.campo = QLineEdit()
        self.campo.setPlaceholderText(_f("Scrivi la tua domanda, con parole tue…"))
        self.campo.setMaxLength(400)
        self.campo.returnPressed.connect(self._chiedi)
        self.b_chiedi = QPushButton(_f("Chiedi"))
        self.b_chiedi.clicked.connect(self._chiedi)
        sotto.addWidget(self.campo, 1)
        sotto.addWidget(self.b_chiedi)
        v.addLayout(sotto)
        # 0.23.12: chi scrive deve sapere che non parla con una persona (trasparenza verso l'utente)
        self.nota = QLabel(_f("Lucio è un assistente automatico: risponde dalle schede di FreeLaserCut, non è una "
                              "persona."))
        self.nota.setObjectName("muted")  # il grigio delle scritte secondarie di tutto il programma
        self.nota.setWordWrap(True)
        self.nota.setFont(style.ui_font(7.5))
        v.addWidget(self.nota)
        self._misura_nota()
        self.campo.installEventFilter(self)

    def eventFilter(self, o, e):
        if o is self.campo and e.type() in (QEvent.KeyPress, QEvent.ShortcutOverride) and e.key() == Qt.Key_Escape:
            if e.type() == QEvent.KeyPress:
                self.hide()
            e.accept()
            return True
        return super().eventFilter(o, e)

    def _chiedi(self):
        t = self.campo.text().strip()
        if t:
            self.campo.clear()
            self.chiesto.emit(t)

    def faccia_in_volo(self, via):
        """0.23.7 (Ale, 29/11): quando Lucio parte per mostrare un comando esce dal suo riquadro, che resta vuoto;
        al ritorno ci si rimette, fermo."""
        self._in_volo = bool(via)
        pm = getattr(self, "_pm_faccia", None) or posa("fermo", 84)
        self.faccia.setPixmap(QPixmap() if via or pm is None else pm)

    def di(self, html, faccia="fermo"):
        self.fumetto.setText(html)
        self._posa = faccia
        pm = posa(faccia, 84)
        if pm is not None:
            self._pm_faccia = pm
            if not getattr(self, "_in_volo", False):
                self.faccia.setPixmap(self._con_guance(pm))
        larg = self.width() - 84 - 20 - 6 - 18  # pannello − faccia − margini − spazio − barra di scorrimento
        self.area.setFixedHeight(int(min(250, max(84, self.fumetto.heightForWidth(larg) + 6))))
        self.area.verticalScrollBar().setValue(0)

    def arrossisci(self, ms=2600):
        """Un po' di rosa sulle guance, che sale e poi se ne va."""
        anim = getattr(self, "_anim_guance", None)
        if anim is None:
            anim = self._anim_guance = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.valueChanged.connect(self._guance_passo)
        anim.stop()
        anim.setDuration(int(ms))
        anim.start()

    def _guance_passo(self, t):
        t = float(t)
        self._rosa = min(1.0, t / 0.12) if t < 0.12 else (1.0 if t < 0.65 else max(0.0, (1.0 - t) / 0.35))
        pm = getattr(self, "_pm_faccia", None)
        if pm is not None and not getattr(self, "_in_volo", False):
            self.faccia.setPixmap(self._con_guance(pm))

    def _con_guance(self, pm):
        a = getattr(self, "_rosa", 0.0)
        g = GUANCE.get(getattr(self, "_posa", "fermo"))
        if a <= 0.01 or g is None or pm is None or pm.isNull():
            return pm
        out = QPixmap(pm)
        k = pm.width() / pm.devicePixelRatio() / 192.0
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)  # solo sopra la figura, mai sullo sfondo
        p.setPen(Qt.NoPen)
        for cx, cy in g:
            grad = QRadialGradient(QPointF(cx * k, cy * k), 11 * k)
            grad.setColorAt(0.0, QColor(255, 90, 110, int(150 * a)))
            grad.setColorAt(1.0, QColor(255, 90, 110, 0))
            p.setBrush(grad)
            p.save()
            p.translate(cx * k, cy * k)
            p.scale(1.0, 0.62)
            p.translate(-cx * k, -cy * k)
            p.drawEllipse(QPointF(cx * k, cy * k), 11 * k, 11 * k)
            p.restore()
        p.end()
        return out

    def togli_tasti(self):
        def svuota(lay):
            while lay.count():
                it = lay.takeAt(0)
                w = it.widget()
                if w is not None:  # nascosto subito: deleteLater da solo lo lascerebbe in vista fino al prossimo giro
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
                elif it.layout() is not None:
                    svuota(it.layout())
                    it.layout().deleteLater()

        svuota(self.tasti)

    def tasto(self, testo, slot, scelta=True):
        b = QPushButton(testo)
        if scelta:
            b.setObjectName("lucioScelta")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(slot)
        self.tasti.addWidget(b)
        b.show()  # subito: un figlio aggiunto dopo si mostra solo al giro dopo, e intanto l'altezza verrebbe sbagliata
        return b

    def riga_tasti(self, coppie):
        h = QHBoxLayout()
        out = []
        for testo, slot in coppie:
            if slot is None:
                h.addWidget(QLabel(testo))
                continue
            b = QPushButton(testo)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            h.addWidget(b)
            out.append(b)
        h.addStretch(1)
        self.tasti.addLayout(h)
        for i in range(h.count()):
            if h.itemAt(i).widget() is not None:
                h.itemAt(i).widget().show()
        return out

    def _misura_nota(self):
        """Altezza fissa della riga in fondo, dal testo andato a capo: la misura del pannello (piazza) non la saprebbe
        calcolare da sola. Si misura con il carattere con cui la riga si disegna davvero, cioè dopo lo stile del
        pannello: prima la si misurava con quello chiesto qui sopra, più piccolo, e su Windows la riga risultava di una
        sola riga mentre disegnata ne occupava due (la seconda restava tagliata: prove su Windows del 5/12/2026)."""
        self.nota.ensurePolished()
        m = self.layout().contentsMargins()
        larga = max(60, self.width() - m.left() - m.right() - 2 * self.frameWidth() - 2)
        self.nota.setMinimumHeight(0)  # con l'altezza fissata la misura non scende mai sotto quella di prima
        self.nota.setMaximumHeight(16777215)
        self.nota.setFixedHeight(self.nota.heightForWidth(larga) + 2)

    def piazza(self):
        w = self.parentWidget()
        lay = self.layout()
        self._misura_nota()  # la lingua, il carattere o la scala possono essere cambiati da quando è nato
        lay.invalidate()
        lay.activate()
        self.setFixedHeight(lay.sizeHint().height())
        sb = w.statusBar().height() if w.statusBar().isVisible() else 0
        self.move(max(4, w.width() - self.width() - 10), max(4, w.height() - sb - self.height() - 8))
        self.raise_()


class InvioDialog(QDialog):
    """Prima di mandare: il testo esatto che parte, ripulito e modificabile, e cosa lo accompagna."""

    def __init__(self, parent, pacco):
        super().__init__(parent)
        self.setWindowTitle(_f("Mandare la domanda a chi sviluppa FreeLaserCut?"))
        self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        v.addWidget(self._riga(_f("La domanda parte <b>anonima</b>: nessun nome, nessun indirizzo, nessun file. Serve a "
                               "insegnare a Lucio le risposte che ancora non sa. Non potremo risponderti di persona.")))
        v.addWidget(QLabel(_f("Questo è il testo che parte (lo puoi correggere):")))
        self.testo = QPlainTextEdit(pacco["domanda"])
        self.testo.setFixedHeight(90)
        v.addWidget(self.testo)
        extra = _f("Insieme partono solo: lingua (italiano), versione {0}, interfaccia {1}").format(
            pacco["versione"], pacco["interfaccia"])
        if pacco["proposte"]:
            extra += _f(", le risposte che Lucio aveva proposto ({0})").format(", ".join(pacco["proposte"]))
        if pacco["scelta"]:
            extra += _f(", quella che hai scelto ({0})").format(pacco["scelta"])
        v.addWidget(self._riga(extra + _f(".<br>Non scrivere nomi di persone, indirizzi o numeri di telefono.")))
        info = QLabel(_f("<a href='{0}#lucio'>Informativa sulla privacy</a>").format(support.PRIVACY_URL))
        info.setOpenExternalLinks(True)
        v.addWidget(info)
        self.mai = QCheckBox(_f("Non propormelo più"))
        v.addWidget(self.mai)
        bb = QDialogButtonBox()
        bb.addButton(_f("Manda"), QDialogButtonBox.AcceptRole)
        bb.addButton(_f("Non mandare"), QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    @staticmethod
    def _riga(html):
        lab = QLabel(html)
        lab.setWordWrap(True)
        return lab


# ---------------------------------------------------------------- Lucio
class LucioUI(QObject):
    inviato = Signal(bool, str)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.motore = None       # si costruisce alla prima domanda (0,3 s): chi non lo usa non lo paga
        self.pannello = None
        self.volo = None
        self.anello = None
        self.bottone = None
        self._ultima = None      # (domanda, esito, [id proposte])
        self._menu_aperti = []
        self.inviato.connect(self._inviato)
        self.azione = QAction(tr("Chiedi a Lucio…"), win)
        self.azione.setShortcut("Ctrl+F1")
        self.azione.setStatusTip(tr("Scrivi una domanda con parole tue: Lucio cerca la risposta e ti mostra il comando"))
        self.azione.setIcon(QIcon(os.path.join(style.ASSETS, "icons", "lucio.svg")))
        self.azione.triggered.connect(self.apri)
        self.azione.help_key = "lucio"
        win.acts["lucio"] = self.azione
        win.addAction(self.azione)
        self._menu()
        self.applica_modo()

    # ---- impostazioni
    def _menu(self):
        w = self.win
        m = QMenu(tr("Assistente Lucio"), w)
        self.m_modo = m
        m.addAction(self.azione)
        m.addSeparator()
        grp = QActionGroup(self)
        grp.setExclusive(True)
        self.a_modo = {}
        for k, nome in (("on", tr("Acceso")), ("noflight", tr("Senza voli")), ("off", tr("Spento"))):
            a = QAction(nome, w)
            a.setCheckable(True)
            a.triggered.connect(lambda _c=False, k=k: self.imposta_modo(k))
            grp.addAction(a)
            m.addAction(a)
            w.addAction(a)  # ogni comando dei menu resta agganciato alla finestra (vale anche col menu nascosto del Banco)
            self.a_modo[k] = a
        if getattr(w, "m_settings", None) is not None:
            w.m_settings.addMenu(m)
        if getattr(w, "m_help", None) is not None:
            voci = w.m_help.actions()  # seconda voce: la prima resta «Cerca un comando…»
            w.m_help.insertAction(voci[1] if len(voci) > 1 else None, self.azione)

    def modo(self):
        return modo(self.win.qs)

    def imposta_modo(self, k):
        self.win.qs.setValue(CHIAVE_MODO, k if k in MODI else "on")
        self.applica_modo()

    def applica_modo(self):
        k = self.modo()
        self.a_modo[k].setChecked(True)
        acceso = k != "off"
        self.azione.setEnabled(acceso)
        self.azione.setVisible(acceso)
        if acceso and self.bottone is None:
            banco = getattr(self.win, "banco", None)
            b = QToolButton()
            b.setObjectName("bcChip" if banco is not None else "lucioButton")
            # 0.23.6 (Ale, 28/11 sera: «l'icona in basso non si vede quasi per niente»): la faccia di Lucio grande
            # quanto il pulsante, con il nome accanto e il bordo arancione
            b.setIcon(faccia())
            b.setText("Lucio")
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(tr("Chiedi a Lucio…") + "  (Ctrl+F1)")
            b.setProperty("help_key", "lucio")
            b.clicked.connect(self.apri)
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda p: self.m_modo.popup(b.mapToGlobal(p)))
            cerca = getattr(banco, "search", None)
            lay = cerca.parentWidget().layout() if cerca is not None and cerca.parentWidget() is not None else None
            if banco is None:
                # alto quanto la casella «Cerca un comando»: la barra di stato non deve crescere di un pixel
                alto = int(getattr(getattr(self.win, "cmd_palette", None), "_height", 0) or 22)
                b.setStyleSheet(BOTTONE_QSS)
                b.setIconSize(QSize(alto - 2, alto - 2))
                b.setFixedHeight(alto)
                self.win.statusBar().insertPermanentWidget(4, b)  # subito dopo «Cerca un comando», che resta al posto 3
            elif lay is not None and lay.indexOf(cerca) >= 0:
                b.setIconSize(QSize(26, 26))
                lay.insertWidget(lay.indexOf(cerca) + 1, b)        # Banco: accanto a «Cosa vuoi fare?»
            else:
                b.deleteLater()
                b = None
            self.bottone = b
        if self.bottone is not None:
            self.bottone.setVisible(acceso)
        if not acceso:
            self.chiudi()

    # ---- apertura
    def chiudi(self):
        if self.pannello is not None:
            self.pannello.hide()
        self._atterra(subito=True)

    def apri(self, *_):
        if self.modo() == "off":
            return
        if self.pannello is None:
            self.pannello = Pannello(self.win)
            self.pannello.chiesto.connect(self.chiedi)
            self.win.installEventFilter(self)
            self._saluto()
        self.pannello.piazza()
        self.pannello.show()
        self.pannello.raise_()
        self.pannello.campo.setFocus(Qt.ShortcutFocusReason)

    def eventFilter(self, o, e):
        if o is self.win and e.type() == QEvent.Resize and self.pannello is not None and self.pannello.isVisible():
            QTimer.singleShot(0, self.pannello.piazza)
        return super().eventFilter(o, e)

    def _saluto(self):
        self.pannello.togli_tasti()
        self.pannello.di(_f("Buongiorno. Sono Lucio, testa laser a riposo e assistente di FreeLaserCut.<br>Chiedimi come "
                         "si fa "
                         "qualcosa, con parole tue: se la so te la mostro, se non la so te lo dico."), "saluta")

    def _pronto(self):
        if self.motore is None:
            from ..lucio import motore
            self._m = motore
            self.motore = motore.Lucio(catalogo(self.win), lingua=i18n.language())
        return self.motore

    # ---- domanda e risposta
    def _bersaglio(self, scheda):
        """La chiave del comando da mostrare per questa scheda, se ce n'è uno che esiste adesso."""
        cand = [scheda["mostra"]] if scheda.get("mostra") else [r[2:] for r in scheda.get("refs", ()) if r[:2] in ("A:", "H:")]
        for k in cand:
            if k in self.win.acts or (k.startswith("tool:") and k[5:] in getattr(self.win, "tool_actions", {})) \
                    or self._widget_guida(k) is not None:
                return k
        return None

    def _html_scheda(self, scheda):
        txt = scheda["risposta"]
        if scheda.get("controlla"):
            causa = self._m.controlla(stato(self.win), self.motore.L)
            if causa:
                txt = _f("<b>Ho dato un'occhiata io:</b> {0}<br><br><span style='color:gray'>Se non basta:</span> {1}").format(
                    _esc(causa), _esc(txt))
                return "<b>{0}</b><br>{1}".format(_esc(scheda["titolo"]), txt)
        return "<b>{0}</b><br>{1}".format(_esc(scheda["titolo"]), _esc(txt))

    def chiedi(self, domanda):
        m = self._pronto()
        esito, schede = m.rispondi(domanda)
        self._ultima = (domanda, esito, [s["titolo"] for s in schede])
        self._mostra_esito(domanda, esito, schede)
        from ..lucio import reazioni

        if reazioni.arrossisce(domanda) and self.pannello is not None:
            self.pannello.arrossisci()
        return esito, [s["id"] for s in schede]

    def _mostra_esito(self, domanda, esito, schede):
        p = self.pannello
        if p is None:
            self.apri()
            p = self.pannello
        p.togli_tasti()
        ap = self._m.apertura(domanda, esito, self.motore.L)
        capo = "<i>{0}</i><br><br>".format(_esc(ap)) if ap else ""
        if esito == "risposta":
            p.di(capo + "<br><br>".join(self._html_scheda(s) for s in schede), "evviva" if len(schede) == 1 else "fermo")
            for s in schede:
                k = self._bersaglio(s)
                if k:
                    nome = s["titolo"] if len(schede) > 1 else ""
                    p.tasto(_f("👉 Mostrami") + (" «{0}»".format(nome) if nome else ""), lambda _c=False, k=k: self.mostra(k),
                            scelta=False)
            p.riga_tasti([(_f("Ti è stata utile?"), None), (_f("Sì"), lambda: self._utile(True, schede)),
                          ("No", lambda: self._utile(False, schede))])
        elif esito == "chiedi":
            p.di(capo, "fermo")
            for s in schede:
                p.tasto(s["titolo"], lambda _c=False, s=s: self._scelta(domanda, s))
            p.tasto(_f("Nessuna di queste"), lambda: self._nessuna(domanda), scelta=False)
        else:
            p.di(capo + _f("Prova a dirlo con altre parole, oppure usa «Cerca un comando» (Ctrl+F)."), "non_so")
            self._offri_invio(domanda)
        p.piazza()
        p.campo.setFocus()

    def _scelta(self, domanda, scheda):
        self._ultima = (domanda, "chiedi", self._ultima[2] if self._ultima else [], scheda["titolo"])
        self._mostra_esito(domanda, "risposta", [scheda])

    def _nessuna(self, domanda):
        p = self.pannello
        p.togli_tasti()
        p.di(_f("Allora questa mi manca. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F)."), "non_so")
        self._offri_invio(domanda)
        p.piazza()

    def _utile(self, si, schede):
        p = self.pannello
        domanda = self._ultima[0] if self._ultima else ""
        p.togli_tasti()
        if si:
            p.di(p.fumetto.text() + _f("<br><br><i>Lieto di essere stato utile.</i>"), "evviva")
            for s in schede[:1]:
                k = self._bersaglio(s)
                if k:
                    p.tasto(_f("👉 Mostrami"), lambda _c=False, k=k: self.mostra(k), scelta=False)
        else:
            p.di(_f("Mi spiace, non era quella. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F)."), "non_so")
            self._offri_invio(domanda, utile=False, scelta=schede[0]["titolo"] if schede else "")
        p.piazza()

    # ---- domanda anonima
    def _offri_invio(self, domanda, utile=None, scelta=""):
        if self.win.qs.value(CHIAVE_INVIO, False) in (True, "true", "1", 1):
            return
        self.pannello.tasto(_f("✉ Manda la domanda a chi sviluppa (anonima)…"),
                            lambda: self.manda(domanda, utile=utile, scelta=scelta), scelta=False)

    def manda(self, domanda, utile=None, scelta=""):
        m = self._pronto() and self._m
        proposte = self._ultima[2] if self._ultima and self._ultima[0] == domanda else []
        if not scelta and self._ultima and len(self._ultima) > 3:
            scelta = self._ultima[3]
        pacco = m.pacchetto(domanda, __version__, "Banco" if getattr(self.win, "banco", None) else "Classica",
                            proposte, scelta, utile, lingua=i18n.language())
        dlg = InvioDialog(self.win, pacco)
        ok = dlg.exec() == QDialog.Accepted
        if dlg.mai.isChecked():
            self.win.qs.setValue(CHIAVE_INVIO, True)
        if not ok:
            return False
        pacco["domanda"] = m.pulisci(dlg.testo.toPlainText())  # ripulita di nuovo: può averci scritto altro
        if not pacco["domanda"]:
            return False
        self.pannello.togli_tasti()
        self.pannello.di(_f("Spedisco…"), "volo_su")
        threading.Thread(target=self._spedisci, args=(pacco,), daemon=True).start()
        return True

    def _spedisci(self, pacco):
        ok, info = spedisci(pacco)
        self.inviato.emit(ok, info)

    def _inviato(self, ok, info):
        if self.pannello is None:
            return
        if ok:
            self.pannello.di(_f("Spedita, grazie. Alla prossima versione proverò a saperla."), "evviva")
        else:
            self.pannello.di(_f("Non sono riuscito a spedirla ({0}). Nessun dato è partito.").format(_esc(info)), "non_so")
        self.pannello.piazza()

    # ---- mostrami
    def _widget_guida(self, chiave):
        for w in self.win.findChildren(QWidget):
            if w.property("help_key") == chiave and w.isVisible() and w.width() > 4:
                return w
        return None

    def mostra(self, chiave):
        """Porta la persona al comando: apre il menu e lo evidenzia, e se i voli sono accesi Lucio ci vola.
        -> "lavoro" (non fa niente), "menu", "barra", "campo", "cerca"."""
        w = self.win
        if w.ctl.job_active or getattr(w.ctl, "checking", False):
            self.pannello.di(self.pannello.fumetto.text() + _f("<br><br><i>Mentre il laser lavora non apro menu e non "
                             "svolazzo: te lo mostro appena ha finito.</i>"), "fermo")
            self.pannello.piazza()
            return "lavoro"
        self._atterra(subito=True)
        if chiave.startswith("tool:"):
            a = w.tool_actions.get(chiave[5:])
            bar = getattr(w, "tools_bar", None)
            wd = bar.widgetForAction(a) if (a is not None and bar is not None) else None
            if wd is None or not wd.isVisible():
                # 0.23.7: nel Banco gli strumenti non stanno nella barra di sinistra: il pulsante che porta quell'azione
                wd = next((x for x in w.findChildren(QToolButton)
                           if a is not None and x.defaultAction() is a and x.isVisible() and x.width() > 4), None)
            if wd is not None and wd.isVisible():
                self._indica(QRect(wd.mapToGlobal(QPoint(0, 0)), wd.size()))
                return "barra"
        a = w.acts.get(chiave)
        mb = w.menuBar()
        via = percorsi_menu(w).get(id(a)) if a is not None else None
        if via and mb.isVisible() and not mb.isNativeMenuBar():
            self._apri_menu(via[0])
            return "menu"
        wd = self._widget_guida(chiave)
        if wd is not None:
            self._indica(QRect(wd.mapToGlobal(QPoint(0, 0)), wd.size()))
            return "campo"
        # niente menu da aprire (Banco, Mac): la ricerca dei comandi con il nome già scritto
        nome = a.text().replace("&", "").split("\t")[0].rstrip("…") if a is not None else ""
        pal = getattr(getattr(w, "banco", None), "palette", None) or getattr(w, "cmd_palette", None)
        if pal is not None and nome:
            self.pannello.hide()
            pal.open()
            pal.edit.setText(nome)
            return "cerca"
        return "niente"

    def _apri_menu(self, via):
        """via: [azione del menu in alto, sottomenu…, azione]. Un passo per volta, per dare tempo ai menu di aprirsi."""
        mb = self.win.menuBar()
        self._menu_aperti = []
        mb.setActiveAction(via[0])
        menu = via[0].menu()
        self._menu_aperti.append(menu)

        def passo(i, menu):
            a = via[i]
            menu.setActiveAction(a)
            if a.menu() is not None and i < len(via) - 1:
                r = menu.actionGeometry(a)
                a.menu().popup(menu.mapToGlobal(r.topRight()))
                self._menu_aperti.append(a.menu())
                QTimer.singleShot(60, lambda: passo(i + 1, a.menu()))
            else:
                r = menu.actionGeometry(a)
                self._indica(QRect(menu.mapToGlobal(r.topLeft()), r.size()), menu)

        QTimer.singleShot(80, lambda: passo(1, menu))

    def _indica(self, rect, menu=None):
        if self.anello is None:
            self.anello = Anello()
        self.anello.mostra(rect)
        if menu is not None:
            try:
                menu.aboutToHide.connect(self._menu_chiuso, Qt.UniqueConnection)
            except (RuntimeError, TypeError):
                pass
        if self.modo() != "on" or QGuiApplication.platformName().startswith("wayland") or posa("fermo") is None:
            return
        if self.volo is None:
            self.volo = Volo()
            self.volo.arrivato.connect(self._arrivato)
        da = self._casa()
        if self._dal_pannello():
            self.pannello.faccia_in_volo(True)  # il riquadro resta vuoto finché Lucio è in giro
        scr = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        a_sinistra = rect.left() - Volo.LATO / 2 - 6 > g.left()  # Lucio a sinistra del comando, lo indica a destra
        x = rect.left() - Volo.LATO / 2 - 6 if a_sinistra else rect.right() + Volo.LATO / 2 + 6
        self.volo.vola(da, QPointF(x, rect.center().y() - 6), "indica_dx" if a_sinistra else "indica_sx")
        QTimer.singleShot(6500, self._atterra)

    def _dal_pannello(self):
        return self.pannello is not None and self.pannello.isVisible() and self.pannello.faccia.isVisible()

    def _casa(self):
        """Da dove parte e dove torna: il suo riquadro nel pannello, se è aperto (0.23.7); altrimenti il pulsante."""
        w = self.win
        if self._dal_pannello():
            f = self.pannello.faccia
            return QPointF(f.mapToGlobal(f.rect().center()))
        if self.bottone is not None and self.bottone.isVisible():
            return QPointF(self.bottone.mapToGlobal(self.bottone.rect().center()))
        return QPointF(w.mapToGlobal(QPoint(w.width() - 60, w.height() - 40)))

    def _arrivato(self):
        """Fine di un volo: se è quello del ritorno (Lucio non si vede più in aria) torna nel suo riquadro."""
        if self.volo is not None and not self.volo.isVisible() and self.pannello is not None:
            self.pannello.faccia_in_volo(False)

    def _menu_chiuso(self):
        if self.anello is not None:
            self.anello.hide()
        self._atterra()

    def _atterra(self, subito=False):
        if self.anello is not None and subito:
            self.anello.hide()
        v = self.volo
        if v is None or not v.isVisible():
            return
        if subito:
            v.ferma()
            if self.pannello is not None:
                self.pannello.faccia_in_volo(False)
        elif v.anim.state() != QVariantAnimation.Running:
            v.vola(QPointF(v.geometry().center()), self._casa(), "fermo", nascondi=True)


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def spedisci(pacco, send=None):
    """Manda la domanda con lo stesso ricevitore dei rapporti: uno zip con dentro solo domanda.json.
    -> (True, codice) | (False, motivo)."""
    import json
    import tempfile
    import zipfile

    from .. import diag, support

    codice = "LUCIO-" + diag.new_code().split("-", 1)[-1]
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    tmp.close()
    try:
        with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("domanda.json", json.dumps(pacco, ensure_ascii=False, indent=1))
        utente = {"oggetto": "Domanda a Lucio", "facevi": pacco["domanda"], "aspettavi": "", "successo": "",
                  "frequenza": ""}
        return (send or support.send)(tmp.name, codice, user=utente, contact="",
                                      summary=json.dumps(pacco, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def installa(win):
    """Chiamata dalla finestra principale. Niente Lucio se non parla la lingua dell'interfaccia (LINGUE)."""
    if not disponibile():
        return None
    return LucioUI(win)
