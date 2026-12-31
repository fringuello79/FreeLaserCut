# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.25.0: Laser → Materiali → Test del kerf. Tre passi in una finestra: taglia un quadrato, misura pezzo e foro con il
calibro, usa il valore nel livello. Conti e lavoro in core/kerf_test.py. Per tutti dalla 1.0 (PER_TUTTI)."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ..core import kerf_test as KT
from ..i18n import tr
from . import style
from .style import C
from .widgets import section

PER_TUTTI = True  # 1.0: provato su un Longer B1 il 29/12/2026. False = solo con le funzioni in prova sbloccate


class _Disegno(QWidget):
    """Il pezzo e il foro con le misure da prendere: lo smusso lungo dice qual è X."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 150)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        L = min(h - 46.0, (w - 90.0) / 2.0)
        for i, (nome, pieno) in enumerate(((tr("Pezzo"), True), (tr("Foro"), False))):
            x0, y0 = 30.0 + i * (w / 2.0), 8.0
            path = KT.contorno(0, 0, L)
            p.save()
            p.translate(x0, y0 + L)
            p.scale(1, -1)
            if not pieno:
                p.fillRect(QRectF(-12, -8, L + 24, L + 16), QColor(C["panel2"] if "panel2" in C else "#808080"))
            p.setPen(QPen(QColor(C["accent"]), 1.6))
            p.setBrush(QColor(C["panel2"] if "panel2" in C else "#808080") if pieno else QColor(C["bg"] if "bg" in C else "#FFFFFF"))
            p.drawPath(path)
            p.restore()
            p.setPen(QColor(C["text"]))
            p.drawText(QRectF(x0 - 20, y0 + L + 8, L + 40, 16), Qt.AlignCenter, "↔ X")
            p.drawText(QRectF(x0 - 28, y0 + L / 2 - 10, 24, 20), Qt.AlignCenter, "↕ Y")
            p.drawText(QRectF(x0, y0 + L / 2 - 10, L * 0.8, 20), Qt.AlignCenter, nome)
        p.end()


class KerfDialog(QDialog):
    action = Signal(str, object)  # ("preview" | "frame" | "start", GcodeJob)

    def __init__(self, win):
        super().__init__(win)
        from .dialogs_materials import _dspin

        self.win = win
        self.setWindowTitle(tr("Test del kerf"))
        self.head_bed = None
        self.provato = None  # (documento, livello, valori) del test mandato: il kerf vale per quelli
        v = QVBoxLayout(self)
        intro = QLabel(tr("Il kerf è la larghezza della striscia che il laser toglie tagliando. Taglia un quadrato, misura "
                          "il pezzo e il foro con il calibro: FreeLaserCut trova il valore da mettere nel livello, e i "
                          "pezzi escono a misura."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        v.addWidget(section(tr("1 · Taglia il quadrato")))
        f = QFormLayout()
        self.livello = QComboBox()
        self.livello.setToolTip(tr("Il test usa velocità, potenza, passate e aria di questo livello, senza la compensazione"))
        f.addRow(tr("Livello di taglio"), self.livello)
        self.spessore = _dspin(0.1, 50, 3, 2, 0.5, " mm")
        f.addRow(tr("Spessore del materiale"), self.spessore)
        r = QHBoxLayout()
        self.x0, self.y0 = _dspin(0, 5000, 20, 1, 5, " mm"), _dspin(0, 5000, 20, 1, 5, " mm")
        for t, w_ in (("X", self.x0), ("Y", self.y0)):
            r.addWidget(QLabel(t))
            r.addWidget(w_)
        self.b_head = QPushButton(style.icon("position"), "")
        self.b_head.setToolTip(tr("Metti il test dove si trova ora la testa"))
        self.b_head.clicked.connect(self._at_head)
        r.addWidget(self.b_head)
        f.addRow(tr("Angolo in basso a sinistra"), r)
        v.addLayout(f)
        self.info = QLabel()
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        b = QHBoxLayout()
        self.b_prev = QPushButton(style.icon("preview"), tr("Anteprima"))
        self.b_frame = QPushButton(style.icon("frame"), tr("Contorno"))
        self.b_start = QPushButton(style.icon("play"), tr("Avvia il test"))
        self.b_start.setObjectName("primary")
        for w_, k in ((self.b_prev, "preview"), (self.b_frame, "frame"), (self.b_start, "start")):
            w_.clicked.connect(lambda _=False, k=k: self._emit(k))
            b.addWidget(w_)
        v.addLayout(b)
        v.addWidget(section(tr("2 · Misura con il calibro")))
        nota = QLabel(tr("Misura sulla faccia di sopra, quella dove è entrato il laser. Lo smusso più lungo sta sul lato X. "
                         "Il righello non basta: serve il calibro."))
        nota.setWordWrap(True)
        nota.setObjectName("muted")
        v.addWidget(nota)
        v.addWidget(_Disegno())
        g = QGridLayout()
        self.px, self.py, self.fx, self.fy = (_dspin(0, 500, 0, 2, 0.05, " mm") for _ in range(4))
        for w_ in (self.px, self.py, self.fx, self.fy):
            w_.setSpecialValueText("—")
            w_.valueChanged.connect(self._misura)
        g.addWidget(QLabel("X"), 0, 1)
        g.addWidget(QLabel("Y"), 0, 2)
        for i, (t, a, c) in enumerate(((tr("Pezzo"), self.px, self.py), (tr("Foro"), self.fx, self.fy))):
            g.addWidget(QLabel(t), i + 1, 0)
            g.addWidget(a, i + 1, 1)
            g.addWidget(c, i + 1, 2)
        v.addLayout(g)
        v.addWidget(section(tr("3 · Usa il risultato")))
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        v.addWidget(self.esito)
        b2 = QHBoxLayout()
        self.b_usa = QPushButton(tr("Usa nel livello"))
        self.b_usa.clicked.connect(self.usa)
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.reject)
        for w_ in (self.b_prev, self.b_frame, self.b_usa, self.b_head, chiudi):
            w_.setAutoDefault(False)
        b2.addStretch(1)
        b2.addWidget(self.b_usa)
        b2.addWidget(chiudi)
        v.addLayout(b2)
        self._riempi()
        for w_ in (self.spessore, self.x0, self.y0):
            w_.valueChanged.connect(self._cambia)
        self.livello.currentIndexChanged.connect(self._cambia)
        self._show_t = QTimer(self, singleShot=True, timeout=lambda: self._emit("show"))
        for w_ in (self.spessore, self.x0, self.y0):
            w_.valueChanged.connect(lambda *_: self.isVisible() and self._show_t.start(250))
        self.b_head.clicked.connect(lambda: self._show_t.start(250))
        self._cambia()

    # ---------------------------------------------------------------- 1
    def _doc(self):
        return self.win.editor.doc

    def _riempi(self):
        scelto = self.livello.currentData()
        self.livello.blockSignals(True)
        self.livello.clear()
        for cs in KT.livelli(self._doc()):
            self.livello.addItem(cs.label(), cs.index)
        i = self.livello.findData(scelto)
        self.livello.setCurrentIndex(max(i, 0) if self.livello.count() else -1)
        self.livello.blockSignals(False)

    def lato(self):
        return KT.lato(self.spessore.value())

    def lavoro(self):
        i = self.livello.currentData()
        if i is None:
            return None
        return KT.lavoro(self._doc(), i, self.win.profile, self.win.job_options(), self.x0.value(), self.y0.value(),
                         self.lato())

    def _valori(self, cs):
        return (cs.speed, cs.power_max, cs.power_min, cs.passes, cs.air, getattr(cs, "constant_power", None),
                getattr(cs, "z_step", None))

    def _cambia(self, *_):
        i = self.livello.currentData()
        for b in (self.b_prev, self.b_frame, self.b_start):
            b.setEnabled(i is not None)
        if i is None:
            self.info.setText(tr("Nessun livello in modalità Linea: il kerf si misura su un taglio."))
            return self._misura()
        cs = self._doc().layer(i)
        t = tr("Quadrato di {0:g} mm con i valori del livello: {1:g} %, {2:g} mm/min, passate {3}. Il pezzo deve staccarsi "
               "da solo.", self.lato(), cs.power_max, cs.speed, cs.passes)
        if getattr(self.win.profile, "power_knob", False):
            t += " " + tr("Sulla tua macchina la potenza la decide la manopola: lasciala com'è quando tagli davvero.")
        self.info.setText(t)
        self._misura()

    def _at_head(self):
        from . import head_here

        head_here.refresh(self)
        if self.head_bed is not None:
            self.x0.setValue(self.head_bed[0])
            self.y0.setValue(self.head_bed[1])

    def _emit(self, kind):
        job = self.lavoro()
        if job is None:
            return
        if job.warnings:
            self.info.setText("<span style='color:%s'>⚠ %s</span>" % (C["warn"], job.warnings[0]))
            if kind not in ("preview", "show"):
                return
        if kind == "start":
            i = self.livello.currentData()
            self.provato = (self._doc(), i, self._valori(self._doc().layer(i)), self.lato())
        self.action.emit(kind, job)

    # ---------------------------------------------------------------- 2 e 3
    def misura(self):
        L = self.provato[3] if self.provato is not None else self.lato()
        return KT.calcola(L, self.px.value(), self.py.value(), self.fx.value(), self.fy.value())

    def _misura(self, *_):
        m = self.misura()
        self.b_usa.setEnabled(m.ok and self.livello.currentData() is not None)
        if "manca" in m.errori:
            self.esito.setText(tr("Scrivi le quattro misure."))
            return
        if m.errori:
            perche = {"pezzo_foro": tr("Il pezzo risulta più grande del foro: controlla di non aver scambiato le misure."),
                      "troppo": tr("Il taglio risulterebbe più largo di 1 mm: controlla le misure."),
                      "scala": tr("Le misure sono lontane dal lato chiesto (X {0:+.2f} %, Y {1:+.2f} %): controlla le "
                                  "misure. Se sono giuste la macchina non è a misura, e il kerf non può rimediare.",
                                  m.scala_x * 100, m.scala_y * 100)}
            self.esito.setText("<span style='color:%s'>⚠ %s</span>" % (C["warn"], perche[m.errori[0]]))
            return
        t = "<b>" + tr("Kerf {0:.2f} mm (± {1:.2f})", m.kerf, m.incertezza) + "</b> · X {0:.2f} · Y {1:.2f}".format(
            m.kerf_x, m.kerf_y)
        if m.ovale:
            t += "<br>" + tr("X e Y sono diversi: il punto del laser non è rotondo. Si usa la media.")
        if max(abs(m.scala_x), abs(m.scala_y)) >= 0.0025:
            t += "<br>" + tr("A parte il kerf, la macchina fa i pezzi un po' diversi dal disegno: X {0:+.2f} %, "
                             "Y {1:+.2f} %.", m.scala_x * 100, m.scala_y * 100)
        if self._cambiato():
            t += "<br>" + tr("⚠ I valori del livello sono cambiati dopo il test: questo kerf vale per quelli di prima.")
        self.esito.setText(t)

    def _cambiato(self):
        if self.provato is None:
            return False
        doc, i, valori, _l = self.provato
        return doc is not self._doc() or i != self.livello.currentData() or valori != self._valori(doc.layer(i))

    def usa(self):
        """Scrive il kerf nel livello scelto: l'unico punto in cui il test cambia qualcosa. Si annulla con Ctrl+Z."""
        m, i = self.misura(), self.livello.currentData()
        if not m.ok or i is None:
            return False
        cs = self._doc().layer(i)
        k = round(m.kerf, 3)

        def fai():
            cs.kerf = k
            cs.clean()

        self.win.editor.run(tr("Kerf dal test"), fai)
        self.esito.setText("<b>" + tr("Fatto: compensazione kerf {0:g} mm nel livello {1}.", k, cs.label()) + "</b><br>"
                           + tr("Vale solo in questo progetto: salvalo, perché un progetto nuovo riparte senza. Per averla "
                                "sempre: Laser → Livelli → «Usa questi livelli per i progetti nuovi»."))  # 1.0
        return True

    def showEvent(self, ev):
        self._riempi()
        self._cambia()
        super().showEvent(ev)
