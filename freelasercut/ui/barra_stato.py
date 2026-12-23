# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Barra in basso: i messaggi lunghi non si tagliano più.

Un messaggio che non entra in una riga va a capo su due righe; se non bastano, le righe scorrono in verticale, una alla
volta, a ciclo (come un rullo), e il messaggio resta finché non ha fatto almeno un giro intero. I messaggi che entrano
in una riga si disegnano come sempre. Il testo del messaggio (currentMessage) non cambia mai."""
from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QStatusBar, QStyle, QStyleOption, QStylePainter

MARGINE = 6        # come la barra di Qt: spazio a sinistra del messaggio
PAUSA_MS = 2400    # quanto restano ferme le righe prima di scorrere
SCORRE_MS = 280    # durata dello scorrimento di una riga
PASSO_MS = 28      # un disegno ogni tanti millisecondi mentre scorre
CODA_MS = 1200     # tempo in più dopo il giro intero, prima che il messaggio se ne vada


def a_capo(testo, fm, larga):
    """Il testo spezzato in righe non più larghe di «larga» pixel: fra le parole; una parola più lunga della riga si
    spezza dove serve. Gli «a capo» del testo valgono come spazi."""
    parole = " ".join((testo or "").split()).split(" ")
    larga = max(int(larga), 1)
    righe, riga = [], ""
    for parola in parole:
        prova = parola if not riga else riga + " " + parola
        if fm.horizontalAdvance(prova) <= larga:
            riga = prova
            continue
        if riga:
            righe.append(riga)
        while fm.horizontalAdvance(parola) > larga and len(parola) > 1:  # parola più lunga della riga
            n = len(parola) - 1
            while n > 1 and fm.horizontalAdvance(parola[:n]) > larga:
                n -= 1
            righe.append(parola[:n])
            parola = parola[n:]
        riga = parola
    if riga:
        righe.append(riga)
    return righe


class BarraStato(QStatusBar):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._fissi = []        # i pezzi a destra (permanenti): il messaggio si ferma prima del primo
        self._righe = []        # il messaggio di adesso spezzato in righe (vuoto = entra in una riga)
        self._larga = -1        # larghezza per cui le righe sono state calcolate
        self._riga = 0          # prima riga mostrata
        self._frazione = 0.0    # 0..1 mentre scorre verso la riga dopo
        self._pausa = QTimer(self)
        self._pausa.setSingleShot(True)
        self._pausa.timeout.connect(self._scorri)
        self._passo = QTimer(self)
        self._passo.setInterval(PASSO_MS)
        self._passo.timeout.connect(self._avanza)
        self.messageChanged.connect(self._cambiato)

    # ------------------------------------------------------------ i pezzi a destra
    def addPermanentWidget(self, widget, stretch=0):
        self._fissi.append(widget)
        return super().addPermanentWidget(widget, stretch)

    def insertPermanentWidget(self, index, widget, stretch=0):
        self._fissi.append(widget)
        return super().insertPermanentWidget(index, widget, stretch)

    # ------------------------------------------------------------ misure
    def spazio_messaggio(self):
        """Il rettangolo dove si scrive il messaggio: dal margine sinistro al primo pezzo fisso che si vede."""
        destra = self.width() - 12
        for w in self._fissi:
            try:
                if w.isVisible() and w.width() > 0:
                    destra = min(destra, w.x() - 4)
            except RuntimeError:  # pezzo già distrutto
                continue
        return QRect(MARGINE, 0, max(destra - MARGINE, 0), self.height())

    def righe_visibili(self):
        """Quante righe di messaggio entrano nell'altezza della barra (1 o 2)."""
        fm = self.fontMetrics()
        return 2 if self.height() >= 2 * (fm.ascent() + fm.descent()) else 1

    def righe_messaggio(self, testo=None):
        """Le righe del messaggio per lo spazio di adesso; [] se entra in una riga sola."""
        testo = self.currentMessage() if testo is None else testo
        if not testo:
            return []
        fm, larga = self.fontMetrics(), self.spazio_messaggio().width()
        if "\n" not in testo and fm.horizontalAdvance(testo) <= larga:
            return []
        righe = a_capo(testo, fm, larga)
        return righe if len(righe) > 1 else []

    def scorre(self):
        """Il messaggio di adesso ha più righe di quante se ne vedono (quindi scorre)?"""
        return len(self._righe) > self.righe_visibili()

    def durata_giro(self, n_righe=None):
        """Millisecondi per vedere tutte le righe una volta e tornare alla prima."""
        n = (len(self._righe) if n_righe is None else n_righe) + 1  # più la riga vuota che separa fine e inizio
        return n * (PAUSA_MS + SCORRE_MS)

    # ------------------------------------------------------------ messaggi
    def showMessage(self, text, timeout=0):
        # un messaggio a tempo che deve scorrere resta almeno per un giro intero
        if timeout and text:
            righe = self.righe_messaggio(text)
            if len(righe) > self.righe_visibili():
                timeout = max(int(timeout), self.durata_giro(len(righe)) + CODA_MS)
        super().showMessage(text, timeout)

    def _cambiato(self, _testo=""):
        self._pausa.stop()
        self._passo.stop()
        self._riga, self._frazione = 0, 0.0
        self._ricalcola()
        self.update()

    def _ricalcola(self):
        self._larga = self.spazio_messaggio().width()
        self._righe = self.righe_messaggio()
        if self.scorre():
            if not (self._pausa.isActive() or self._passo.isActive()):
                self._pausa.start(PAUSA_MS)
        else:
            self._pausa.stop()
            self._passo.stop()
            self._riga, self._frazione = 0, 0.0

    def _scorri(self):
        if self.scorre():
            self._frazione = 0.0
            self._passo.start()

    def _avanza(self):
        self._frazione += PASSO_MS / float(SCORRE_MS)
        if self._frazione >= 1.0:
            self._frazione = 0.0
            self._riga = (self._riga + 1) % (len(self._righe) + 1)
            self._passo.stop()
            if self.scorre():
                self._pausa.start(PAUSA_MS)
        self.update(self.spazio_messaggio())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.currentMessage():
            self._ricalcola()

    # ------------------------------------------------------------ disegno
    def paintEvent(self, event):
        if self.currentMessage() and self.spazio_messaggio().width() != self._larga:
            self._ricalcola()  # un pezzo a destra è comparso o sparito: le righe si rifanno
        if not self.currentMessage() or not self._righe:
            super().paintEvent(event)  # niente messaggio, o entra in una riga: come sempre
            return
        p = QStylePainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        p.drawPrimitive(QStyle.PE_PanelStatusBar, opt)
        for w in self._fissi:
            try:
                if w.isVisible():
                    opt.rect = w.geometry().adjusted(-2, -1, 2, 1)
                    p.drawPrimitive(QStyle.PE_FrameStatusBarItem, opt)
            except RuntimeError:
                continue
        r = self.spazio_messaggio()
        fm = self.fontMetrics()
        alta = fm.ascent() + fm.descent()
        vis = self.righe_visibili()
        righe = self._righe
        p.setClipRect(r)
        p.setPen(self.palette().windowText().color())
        p.setRenderHint(QPainter.TextAntialiasing)
        if len(righe) <= vis:  # entra tutto: fermo, centrato in altezza
            y0 = (self.height() - alta * len(righe)) // 2
            for i, riga in enumerate(righe):
                p.drawText(QRect(r.left(), y0 + i * alta, r.width(), alta), int(Qt.AlignLeft | Qt.AlignVCenter), riga)
            return
        giro = righe + [""]  # una riga vuota fra la fine e l'inizio: si capisce dove ricomincia
        alto0 = (self.height() - alta * vis) // 2
        p.setClipRect(QRect(r.left(), alto0, r.width(), alta * vis))  # le righe entrano ed escono da una finestrella
        y0 = alto0 - int(round(self._frazione * alta))
        for i in range(vis + 1):
            riga = giro[(self._riga + i) % len(giro)]
            if riga:
                p.drawText(QRect(r.left(), y0 + i * alta, r.width(), alta), int(Qt.AlignLeft | Qt.AlignVCenter), riga)
