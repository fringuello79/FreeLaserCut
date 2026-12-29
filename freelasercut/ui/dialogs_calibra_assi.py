# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.19 — Laser → Configurazione della macchina → Calibra gli assi (per tutti dalla 1.0).

Tre passi: 1 Incidi (quattro righe), 2 Misura (due numeri), 3 Applica (scrive $100/$101 con lo Scrittore e rifà
l'homing). I conti stanno in core/calibra_assi.py, il
lavoro dei segni in core/calibra_assi_lavoro.py, la scrittura in calibra_assi_scrivi.py: qui solo la finestra.
Chiudere la finestra in qualsiasi momento non scrive niente.
"""
import math

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QToolButton, QVBoxLayout,
                               QWidget)

from .. import machines
from ..calibra_assi_scrivi import Scrittore, condizioni
from ..core import calibra_assi as CA
from ..core import calibra_assi_lavoro as LAV
from ..i18n import tr
from . import style
from .widgets import section

STRUMENTI = (("righello", "Righello o metro (± 0,5 mm)"), ("calibro", "Calibro (± 0,1 mm)"))

PER_TUTTI = True  # 1.0: provata su un Longer B1 il 29/12/2026. False = solo con le funzioni in prova sbloccate


def numero(testo):
    """«298,4» o «298.4» -> 298.4; None se non è un numero positivo finito."""
    try:
        v = float(str(testo).strip().replace(",", "."))
    except ValueError:
        return None
    return v if math.isfinite(v) and v > 0 else None


def fmt(v, dec=3):
    """Numero con il separatore decimale della lingua (punto in inglese, virgola nelle altre)."""
    from .. import i18n

    s = f"{v:.{dec}f}"
    return s if i18n.language() == "en" else s.replace(".", ",")


def frase(r, chiesta):
    """La frase sotto un campo di misura, dal risultato di CA.valuta / CA.conferma."""
    e = r.get("esito")
    if e == "non_valida":
        return ""
    u = (r.get("incertezza") or 0.0) * 100
    if e == "giusta":
        return tr("Giusto entro quello che puoi misurare (± {0} %). Non cambio niente.", fmt(u, 2))
    m = (r.get("macchina") or 0.0) * 100
    verso = tr("in più") if m > 0 else tr("in meno")
    if e == "applica":
        return tr("La macchina fa lo {0} % {1} (± {2} %). Passi da {3} a {4}.", fmt(abs(m), 2), verso, fmt(u, 2),
                  fmt(r["passi"]), fmt(r["passi_nuovi"]))
    if e == "discordi":
        return tr("Le due prove non concordano: non è un problema di passi. Controlla cinghie, pulegge e viti. "
                  "Non cambio niente.")
    testo = tr("È una correzione grande ({0} %). Prima di cambiare, incidi di nuovo e rimisura.", fmt(abs(m), 1))
    if r.get("causa") == "micropassi_o_puleggia":
        testo += " " + tr("La macchina fa circa la metà (o il doppio): di solito sono i micropassi o una puleggia "
                          "diversa.")
    return testo


def voci_redo(profile, correzione, esistenti=()):
    """Che cosa ricontrollare dopo: solo le voci che esistono per questo profilo."""
    out = []
    c = max(abs(correzione[0]), abs(correzione[1]))
    for k in ("camera_piano", "camera_testa"):
        if k in esistenti:
            out.append(k)
    if getattr(profile, "zones", None):
        out.append("zone")
    tx, ty = profile.travel()
    n = spostamento_mm(profile, correzione)
    if max(correzione) > 0 and n >= 0.5:
        out.append("area")
    if c > 0.02 and getattr(profile, "scan_offsets", None):
        out.append("scansione")
    return out


def spostamento_mm(profile, correzione):
    """N = |correzione| × corsa, arrotondato in su al mezzo millimetro."""
    tx, ty = profile.travel()
    n = max(abs(correzione[0]) * float(tx), abs(correzione[1]) * float(ty))
    return math.ceil(n * 2 - 1e-9) / 2.0


TESTI_REDO = {
    "camera_piano": "Calibrazione della camera dall'alto: rifalla",
    "camera_testa": "Calibrazione della camera sulla testa: rifalla",
    "zone": "Zone vietate alla testa: possono essere spostate fino a {0} mm, controllale",
    "area": "Adesso la testa arriva fino a {0} mm più in là: se prima arrivava giusta al bordo, riduci l'area nella "
            "scheda Macchina",
    "scansione": "Correzione della scansione avanti e indietro: rifai la prova",
}


def testo_redo(k, n):
    return tr(TESTI_REDO[k], fmt(n, 1)) if "{0}" in TESTI_REDO[k] else tr(TESTI_REDO[k])


class CalibraAssiDialog(QDialog):
    action = Signal(str, object)  # ("preview" | "frame" | "start", GcodeJob)

    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.win = win
        self.ctl, self.profile = win.ctl, win.profile
        self.setWindowTitle(tr("Calibra gli assi"))
        self.misure = {}  # asse -> [risultato prima prova, risultato seconda prova]
        self.incisa = None  # distanze (X, Y) dell'ultimo lavoro avviato
        self.scrittore = Scrittore(self.ctl, self.profile, self._salva_profilo, self,
                                   rotativo=lambda: bool(win.rotary_settings()))
        self.scrittore.progresso.connect(lambda m: self.esito.setText(m))
        self.scrittore.finito.connect(self._scritto)
        v = QVBoxLayout(self)
        intro = QLabel(tr("Corregge la macchina quando un pezzo da 100 mm esce da 99 o da 101. Non serve dopo aver "
                          "cambiato solo il modulo laser, e non sistema cerchi che non si chiudono o linee a zig-zag: lì "
                          "è la meccanica (cinghie, viti)."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.b_prima = QPushButton(tr("Rimetti i valori di prima"))
        self.b_prima.clicked.connect(self._rimetti)
        hb = QHBoxLayout()
        hb.addWidget(self.banner, 1)
        hb.addWidget(self.b_prima)
        v.addLayout(hb)
        self.cond = QLabel()
        self.cond.setWordWrap(True)
        v.addWidget(self.cond)

        # ---- 1 Incidi
        v.addWidget(section(tr("1 · Incidi")))
        t1 = QLabel(tr("Metti due strisce di cartoncino (o di nastro di carta) larghe almeno 5 cm lungo i due lati. "
                       "FreeLaserCut incide due righe sottili per ogni asse."))
        t1.setWordWrap(True)
        v.addWidget(t1)
        f1 = QFormLayout()
        self.strumento = QComboBox()
        for k, t in STRUMENTI:
            self.strumento.addItem(tr(t), k)
        self.strumento.currentIndexChanged.connect(self._strumento_cambiato)
        f1.addRow(tr("Con che cosa misuri?"), self.strumento)
        self.dist = {}
        riga = QHBoxLayout()
        for a in "XY":
            sp = QDoubleSpinBox()
            sp.setDecimals(0)
            sp.setRange(20.0, 3000.0)
            sp.setSuffix(" mm")
            sp.valueChanged.connect(self._aggiorna)
            self.dist[a] = sp
            riga.addWidget(QLabel(a))
            riga.addWidget(sp)
        f1.addRow(tr("Distanza fra le righe"), riga)
        v.addLayout(f1)
        nota = QLabel(tr("Più è lunga, più la misura è precisa."))
        nota.setObjectName("muted")
        v.addWidget(nota)
        self.b_avanzate = QToolButton(text=tr("Avanzate"), checkable=True)
        self.avanzate = QWidget()
        fa = QFormLayout(self.avanzate)
        self.potenza = QDoubleSpinBox(suffix=" %", decimals=0)
        self.potenza.setRange(1.0, 100.0)
        self.potenza.setValue(self.profile.target_power())
        self.velocita = QDoubleSpinBox(suffix=" mm/min", decimals=0)
        self.velocita.setRange(100.0, 20000.0)
        self.velocita.setValue(self.profile.target_speed())
        fa.addRow(tr("Potenza dei segni"), self.potenza)
        fa.addRow(tr("Velocità dei segni"), self.velocita)
        self.avanzate.setVisible(False)
        self.b_avanzate.toggled.connect(self.avanzate.setVisible)
        v.addWidget(self.b_avanzate)
        v.addWidget(self.avanzate)
        hb = QHBoxLayout()
        self.b_ante = QPushButton(style.icon("preview"), tr("Anteprima"))
        self.b_cont = QPushButton(tr("Contorno"))
        self.b_avvia = QPushButton(style.icon("play", "#FFFFFF"), tr("Avvia"))
        self.b_avvia.setObjectName("primary")
        self.b_ante.clicked.connect(lambda: self._lavoro("preview", "prima"))
        self.b_cont.clicked.connect(lambda: self._lavoro("frame", "prima"))
        self.b_avvia.clicked.connect(lambda: self._lavoro("start", "prima"))
        for b in (self.b_ante, self.b_cont, self.b_avvia):
            hb.addWidget(b)
        hb.addStretch(1)
        v.addLayout(hb)

        # ---- 2 Misura
        v.addWidget(section(tr("2 · Misura")))
        t2 = QLabel(tr("Misura da centro a centro delle due righe, in un punto qualsiasi."))
        t2.setWordWrap(True)
        v.addWidget(t2)
        g = QGridLayout()
        self.campi, self.frasi, self.campi2 = {}, {}, {}
        for i, a in enumerate("XY"):
            self.campi[a] = QLineEdit()
            self.campi2[a] = QLineEdit()
            self.campi2[a].setPlaceholderText(tr("seconda prova"))
            self.campi2[a].setVisible(False)
            self.frasi[a] = QLabel()
            self.frasi[a].setWordWrap(True)
            self.etichette = getattr(self, "etichette", {})
            self.etichette[a] = QLabel()
            for c in (self.campi[a], self.campi2[a]):
                c.textChanged.connect(self._aggiorna)
            g.addWidget(self.etichette[a], 2 * i, 0)
            g.addWidget(self.campi[a], 2 * i, 1)
            g.addWidget(self.campi2[a], 2 * i, 2)
            g.addWidget(self.frasi[a], 2 * i + 1, 0, 1, 3)
        v.addLayout(g)
        self.b_seconda = QPushButton(tr("Incidi la seconda prova"))
        self.b_seconda.clicked.connect(lambda: self._lavoro("start", "seconda"))
        self.b_seconda.setVisible(False)
        v.addWidget(self.b_seconda)
        # struttura della macchina (solo se serve: struttura ignota e X, Y discordi)
        self.domanda = QWidget()
        dq = QVBoxLayout(self.domanda)
        dq.setContentsMargins(0, 0, 0, 0)
        dq.addWidget(QLabel(tr("Com'è fatta la tua macchina?")))
        self.kin = QButtonGroup(self)
        for k, t in (("cartesiana", "Un motore muove il ponte, l'altro la testa"),
                     ("corexy", "Due motori fermi negli angoli, cinghie incrociate"),
                     ("non_so", "Non lo so")):
            rb = QRadioButton(tr(t))
            rb.setProperty("kin", k)
            self.kin.addButton(rb)
            dq.addWidget(rb)
        self.kin.buttonClicked.connect(self._struttura)
        self.domanda.setVisible(False)
        v.addWidget(self.domanda)

        # ---- 3 Applica
        v.addWidget(section(tr("3 · Applica")))
        self.piano = QLabel()
        self.piano.setWordWrap(True)
        v.addWidget(self.piano)
        hb = QHBoxLayout()
        self.b_applica = QPushButton()
        self.b_applica.setObjectName("primary")
        self.b_applica.clicked.connect(self._applica)
        self.b_verifica = QPushButton(tr("Rifai la prova"))
        self.b_verifica.clicked.connect(lambda: self._lavoro("start", "verifica"))
        self.b_verifica.setVisible(False)
        b_chiudi = QPushButton(tr("Chiudi"))
        b_chiudi.clicked.connect(self.close)
        hb.addWidget(self.b_applica)
        hb.addWidget(self.b_verifica)
        hb.addStretch(1)
        hb.addWidget(b_chiudi)
        v.addLayout(hb)
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        v.addWidget(self.esito)
        self._strumento_cambiato()
        self._timer = QTimer(self, interval=500, timeout=self._aggiorna)
        self._timer.start()
        self._aggiorna()

    # ------------------------------------------------------------ dati
    def strumento_scelto(self):
        return self.strumento.currentData() or "righello"

    def _strumento_cambiato(self, *_):
        d = LAV.distanze(self.profile, self.strumento_scelto())
        for a, val in zip("XY", d):
            if val is not None:
                self.dist[a].setValue(val)
        self._aggiorna()

    def spec(self, quale="prima"):
        return LAV.Spec(dist_x=self.dist["X"].value(), dist_y=self.dist["Y"].value(), potenza=self.potenza.value(),
                        velocita=self.velocita.value(), spostamento=LAV.SPOSTAMENTI[quale])

    def chieste(self):
        return self.incisa or (self.dist["X"].value(), self.dist["Y"].value())

    def passi_ora(self):
        bs = self.ctl.board_settings or {}
        try:
            return float(bs[100]), float(bs[101])
        except (KeyError, TypeError, ValueError):
            return float(self.profile.steps_x), float(self.profile.steps_y)

    def risultati(self):
        """-> {asse: risultato finale o None}, più quale asse chiede una seconda prova."""
        out, seconda = {}, False
        passi = self.passi_ora()
        st = self.strumento_scelto()
        for k, a in enumerate("XY"):
            chiesta = self.chieste()[k]
            m1, m2 = numero(self.campi[a].text()), numero(self.campi2[a].text())
            if m1 is None:
                out[a] = None
                continue
            r1 = CA.valuta(chiesta, m1, passi[k], st)
            if r1["esito"] in ("conferma", "grande"):
                seconda = True
                if m2 is not None:
                    r1 = CA.conferma(r1, CA.valuta(chiesta, m2, passi[k], st))
            out[a] = r1
        return out, seconda

    def cinematica(self):
        return CA.cinematica(getattr(self.ctl, "board_info", []) or [], getattr(self.profile, "model", ""),
                             getattr(self.profile, "kinematics", ""), machines.COREXY)

    def decisione(self):
        r, _s = self.risultati()
        return CA.decidi(self.cinematica(), r.get("X"), r.get("Y"))

    # ------------------------------------------------------------ vista
    def _aggiorna(self, *_):
        rot = bool(self.win.rotary_settings())
        cc = condizioni(self.ctl, self.profile, rot)
        self.cond.setText("  ".join(("✔ " if ok else "✘ ") + t for _k, ok, t in cc))
        tutte = all(ok for _k, ok, _t in cc)
        occupato = self.scrittore.occupato
        for b in (self.b_avvia, self.b_cont):
            b.setEnabled(tutte and not occupato)
        self.b_ante.setEnabled(not occupato)
        cal = getattr(self.profile, "axis_cal", None) or {}
        if cal.get("prima") and cal.get("dopo"):
            self.banner.setText(tr("Calibrata il {0}: X {1} → {2}, Y {3} → {4}.", str(cal.get("quando", ""))[:10],
                                   fmt(cal["prima"][0]), fmt(cal["dopo"][0]), fmt(cal["prima"][1]),
                                   fmt(cal["dopo"][1])))
            self.banner.setVisible(True)
            self.b_prima.setVisible(True)
            self.b_prima.setEnabled(tutte and not occupato)
        else:
            self.banner.setVisible(False)
            self.b_prima.setVisible(False)
        ch = self.chieste()
        for k, a in enumerate("XY"):
            self.etichette[a].setText(tr("Lungo {0} (chiesti {1} mm) misuri:", a, fmt(ch[k], 0)))
        r, seconda = self.risultati()
        for k, a in enumerate("XY"):
            ra = r.get(a)
            self.frasi[a].setText(frase(ra, ch[k]) if ra else "")
            bordo = "border: 1px solid #E5484D;" if self.campi[a].text().strip() and numero(self.campi[a].text()) is None else ""
            self.campi[a].setStyleSheet(bordo)
        self.b_seconda.setVisible(seconda)
        for a in "XY":
            self.campi2[a].setVisible(seconda)
        d = self.decisione()
        self.domanda.setVisible(d["esito"] == "domanda")
        homing = bool(getattr(self.profile, "homing", True))
        self.b_applica.setText(tr("Applica e rifai l'homing") if homing else tr("Riporta la testa e applica"))
        pronto = d["esito"] == "applica"
        self.b_applica.setEnabled(pronto and tutte and not occupato)
        if pronto:
            adesso = self.passi_ora()
            nuovi = d["passi_nuovi"]
            righe = [tr("X: da {0} a {1}", fmt(adesso[0]), fmt(nuovi[0] if nuovi[0] is not None else adesso[0])),
                     tr("Y: da {0} a {1}", fmt(adesso[1]), fmt(nuovi[1] if nuovi[1] is not None else adesso[1]))]
            if homing:
                passi = tr("Che cosa succede: 1) copia di sicurezza delle impostazioni della scheda; 2) scrivo i valori "
                           "nuovi e li rileggo; 3) la macchina rifà l'homing.")
            else:
                passi = tr("Che cosa succede: 1) la testa torna al punto di partenza; 2) copia di sicurezza delle "
                           "impostazioni della scheda; 3) scrivo i valori nuovi e li rileggo.")
            redo = voci_redo(self.profile, d["correzione"], self.win.calibrazioni_esistenti())
            n = spostamento_mm(self.profile, d["correzione"])
            dopo = ("<br>" + tr("Da ricontrollare dopo:") + "<br>• " + "<br>• ".join(testo_redo(k, n) for k in redo)) if redo else ""
            self.piano.setText("<br>".join(righe) + "<br>" + passi + dopo)
        elif d["esito"] == "niente":
            self.piano.setText(tr("Tutto giusto: non c'è niente da cambiare."))
        elif d["esito"] == "meccanica":
            self.piano.setText(tr("X e Y chiedono correzioni diverse su una macchina con le cinghie incrociate: non sono "
                                  "i passi. Controlla cinghie e pulegge. Non cambio niente."))
        elif d["esito"] == "serve_altro_asse":
            self.piano.setText(tr("Scrivi anche la misura dell'altro asse."))
        else:
            self.piano.setText("")

    # ------------------------------------------------------------ azioni
    def _lavoro(self, kind, quale):
        job = LAV.build(self.spec(quale), self.profile)
        if job is None:
            QMessageBox.warning(self, tr("Calibra gli assi"), tr("Le righe non stanno nel piano: accorcia la distanza."))
            return None
        if kind == "start":
            self.incisa = (self.dist["X"].value(), self.dist["Y"].value())
            if quale == "verifica":
                for a in "XY":
                    self.campi[a].clear()
                    self.campi2[a].clear()
        self.action.emit(kind, job)
        return job

    def _struttura(self, b):
        k = b.property("kin")
        if k in ("cartesiana", "corexy"):
            self.profile.kinematics = k
            self._salva_profilo()
        else:
            self.esito.setText(tr("Senza sapere com'è fatta la macchina non scrivo niente: con X e Y diversi, "
                                  "scrivere su una macchina a cinghie incrociate la farebbe andare storta."))
        self._aggiorna()

    def _salva_profilo(self):
        try:
            self.profile.save()
        except OSError:
            pass

    def _applica(self):
        d = self.decisione()
        if d["esito"] != "applica":
            return
        adesso = self.passi_ora()
        nuovi = tuple(n if n is not None else a for n, a in zip(d["passi_nuovi"], adesso))
        redo = voci_redo(self.profile, d["correzione"], self.win.calibrazioni_esistenti())
        self.scrittore.avvia(nuovi, adesso, redo=redo)
        self._aggiorna()

    def _rimetti(self):
        cal = getattr(self.profile, "axis_cal", None) or {}
        if not cal.get("prima"):
            return
        self.scrittore.avvia(tuple(cal["prima"]), self.passi_ora(), ripristina=True)
        self._aggiorna()

    def _scritto(self, ok, codice, msg):
        self.esito.setText(("✔ " if ok else "✘ ") + msg)
        if ok and not self.scrittore.ripristina:
            self.b_verifica.setVisible(True)
        self.win.statusBar().showMessage(msg, 10000)
        self._aggiorna()

    def closeEvent(self, e):
        if self.scrittore.occupato:  # mentre scrive non si chiude: lo Scrittore deve finire (o tornare indietro)
            e.ignore()
            return
        super().closeEvent(e)
