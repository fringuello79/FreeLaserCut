# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0 (rapporto 2BCD, Deborah): un'incisione ferma all'82 %, Stop, Avvia… e il lavoro ricominciava da capo sul
pezzo già inciso; il punto raggiunto andava perso.

A  dopo lo Stop l'avviso con «Riprendi» compare subito (se serve, prima «Homing»); con l'allarme aspetta l'homing;
B  Avvia sullo stesso disegno chiede: riprendi, da capo, annulla; disegno cambiato, lavoro finito, macchina senza homing o
   lavoro che non si può riprendere (G92): nessuna domanda, come prima;
C  annullando il punto raggiunto resta; anche la ripresa di una ripresa si riconosce;
D  la ripresa riparte dalla riga che la testa stava eseguendo: nessun tratto saltato anche con una scheda che tiene tante
   righe nella coda dei movimenti (127 posti, Falcon A1), e pochi tratti ripassati;
E  programma chiuso e riaperto: la domanda c'è ancora;
F  riga rovinata (error:2) con il cavo: il messaggio parla del cavo; in Wi-Fi e con un G-code esterno come prima;
X  guasti voluti.
Uso: python tests/test_v240_ripresa.py [banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
detti = []
QMessageBox.question = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Yes)[1])
QMessageBox.information = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])


def _exec(self):
    detti.append(self.informativeText())
    for b in self.buttons():
        if self.buttonRole(b) == QMessageBox.AcceptRole:
            b.click()
            break
    return 0


QMessageBox.exec = _exec
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import main_window as MW  # noqa: E402
from _uscita import esci  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.003)


def until(cond, t=20.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        spin(0.01)
    return cond()


tratti = []  # (y, x0, x1) percorsi davvero a laser acceso


def apri():
    w = MW.MainWindow()
    w.resize(1500, 950)
    w.show()
    spin(0.3)
    w.laser.verify_first.setChecked(False)
    w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
    w.toggle_connection(quiet=True)
    until(lambda: w.ctl.connected and w.ctl.last_status.get("state") == "Idle", 8)
    spin(3.0)  # la lettura di «$I» e «$$» dopo il collegamento
    casa(w)
    sim = w.ctl.sim
    vero = sim._move_to

    def spia(target, feed, gen):
        a, p = list(sim.pos), sim.power
        vero(target, feed, gen)
        if p > 0 and a[:2] != sim.pos[:2]:
            tratti.append((round(a[0], 3), round(a[1], 3), round(sim.pos[0], 3), round(sim.pos[1], 3)))

    sim._move_to = spia
    return w


def casa(w):
    w.ctl.home()
    until(lambda: w.ctl.homed and w.ctl.last_status.get("state") == "Idle", 20)
    spin(0.3)


def disegno(w, n=60):
    """n righe orizzontali da 30 mm, a 1 mm l'una dall'altra: ogni riga è riconoscibile dalla sua Y."""
    from freelasercut.core.document import PathShape
    from PySide6.QtGui import QPainterPath

    doc = Document()
    cs = doc.layer(1)
    cs.mode, cs.speed, cs.power_max, cs.passes = "line", 6000.0, 50.0, 1
    pp = QPainterPath()
    for i in range(n):  # una greca: tanti tratti corti, tutti in fila
        pp.moveTo(20, 20 + i) if i == 0 else pp.lineTo(20 if i % 2 == 0 else 50, 20 + i)
        pp.lineTo(50 if i % 2 == 0 else 20, 20 + i)
    s = PathShape(pp, layer=1)
    doc.add(s)
    w.editor.set_document(doc)
    spin(0.2)


def lancia(w, risposta=None):
    MW.RIPRESA_ANSWER = risposta
    w.start_job()
    MW.RIPRESA_ANSWER = None


def ferma_a(w, quota):
    until(lambda: w.ctl.job_acked > quota * len(w.ctl.job_lines), 60)
    w.ctl.stop_job()
    until(lambda: not w.ctl.job_active, 5)
    spin(0.7)


w = apri()
ctl = w.ctl
ctl.sim.speedup = 8
disegno(w)
# ------------------------------------------------------------------ A avviso
print("--- A. avviso")
lancia(w)
check("A0 il lavoro parte", until(lambda: ctl.job_active, 5))
ferma_a(w, 0.5)
check("A1 dopo lo Stop: avviso con la percentuale e «Riprendi»", w.banner.isVisible() and "%" in w.banner_text.text()
      and w.banner_buttons.count() == 2 and w.banner_buttons.itemAt(0).widget().text() == "Riprendi", w.banner_text.text())
ctl.homed = False
w._avviso_ripresa()
check("A2 senza homing: prima «Homing»", w.banner_buttons.itemAt(0).widget().text() == "Homing")
w.banner_buttons.itemAt(0).widget().click()
until(lambda: ctl.homed, 20)
spin(0.5)
check("A3 fatto l'homing: «Riprendi»", w.banner_buttons.itemAt(0).widget().text() == "Riprendi")
w.show_banner("Allarme", "alarm")
check("A4 un allarme non si copre", not w._avviso_ripresa() and w.banner_text.text() == "Allarme")
w.banner.hide()

# ------------------------------------------------------------------ B Avvia chiede
print("--- B. Avvia")
chieste = []
vera = MW.MainWindow._chiedi_ripresa


def spia_domanda(self, job):
    chieste.append(self._stesso_lavoro(job))
    return vera(self, job)


MW.MainWindow._chiedi_ripresa = spia_domanda
at = w._interrupted[1]
lancia(w, "annulla")
check("B1 stesso disegno: chiede; «Annulla» non fa partire niente e il punto resta", chieste == [True] and not ctl.job_active
      and w._interrupted and w._interrupted[1] == at)
chieste.clear()
lancia(w, "riprendi")
check("B2 «Riprendi»: riparte da dove era", until(lambda: ctl.job_active, 5) and len(ctl.job_lines) < 150 - 0.3 * at,
      (len(ctl.job_lines), at))
check("B3 l'avviso sparisce", not w.banner.isVisible())
ferma_a(w, 0.4)
chieste.clear()
lancia(w, "annulla")
check("C1 fermata anche la ripresa: Avvia la riconosce", chieste == [True] and w._interrupted)
lancia(w, "capo")
check("B4 «Da capo»: il lavoro intero", until(lambda: ctl.job_active, 5) and len(ctl.job_lines) > 100, len(ctl.job_lines))
until(lambda: not ctl.job_active, 60)
spin(0.6)
chieste.clear()
lancia(w)
check("B5 lavoro finito bene: nessuna domanda", not chieste and not w.banner.isVisible() and until(lambda: ctl.job_active, 5))
ferma_a(w, 0.3)
w.editor.doc.layer(1).speed = 5000.0
w.editor.changed.emit() if hasattr(w.editor, "changed") else None
chieste.clear()
lancia(w)
check("B6 velocità cambiata: non è lo stesso lavoro, si parte come prima", chieste == [False]
      and until(lambda: ctl.job_active, 5), chieste)
ferma_a(w, 0.3)
w.profile.homing = False
MW.RIPRESA_ANSWER = "annulla"
check("B7 macchina senza homing: nessuna domanda e nessun avviso", w._chiedi_ripresa(w.build_job()) == "capo"
      and not w._avviso_ripresa())
w.profile.homing = True
lines, at = w._interrupted
w._interrupted = (["G92 X0 Y0"] + lines, at + 1)
check("B8 lavoro che non si può riprendere (G92): nessuna domanda", w._chiedi_ripresa(w.build_job()) == "capo"
      and not w._avviso_ripresa())
MW.RIPRESA_ANSWER = None
w._drop_interrupted()
chieste.clear()
lancia(w)
check("B9 scartato: nessuna domanda", not chieste)
ctl.stop_job()
spin(0.6)
w._drop_interrupted()

# ------------------------------------------------------------------ D niente saltato
print("--- D. copertura")


def quote(rr):
    """Millimetri incisi per ogni riga orizzontale della greca."""
    per = {}
    for x0, y0, x1, y1 in rr:
        if abs(y0 - y1) < 1e-6:
            per.setdefault(round(y0, 2), []).append((min(x0, x1), max(x0, x1)))
    out = {}
    for y, ii in per.items():
        ii.sort()
        tot, fine, somma = 0.0, -1e9, 0.0
        for a, b in ii:
            somma += b - a
            if b > fine:
                tot += b - max(a, fine)
                fine = b
        out[y] = (tot, somma)
    return out


def giro(posti, quota, n=60):
    disegno(w, n)
    ctl.planner_blocks = posti
    ctl.sim.planner_size = posti
    casa(w)
    tratti.clear()
    lancia(w)
    until(lambda: ctl.job_active, 5)
    until(lambda: len(tratti) > quota * (2 * n - 1), 60)
    barra = w.laser.progress
    intero, prima = len(ctl.job_lines), barra.value() / max(1, barra.maximum())
    ctl.stop_job()
    until(lambda: not ctl.job_active, 5)
    spin(0.7)
    in_coda = w._interrupted[1] - (w._interrupted_da if w._interrupted_da is not None else -999)
    casa(w)
    w.resume_job()
    until(lambda: ctl.job_active, 5)
    spin(0.05)
    avanti.append((prima, barra.value() / max(1, barra.maximum()), barra.maximum(), intero, ctl.progress_base))
    until(lambda: not ctl.job_active, 60)
    spin(0.3)
    q = quote(tratti)
    saltati = [y for y in range(20, 20 + n) if abs(q.get(float(y), (0, 0))[0] - 30) > 0.05]
    ripassati = sum(s - t for t, s in q.values())
    return saltati, ripassati, in_coda, len(q)


avanti = []  # (avanzamento allo Stop, alla ripartenza, massimo della barra, righe del lavoro intero, righe già fatte)
for posti, quota, righe in ((15, 0.3, 60), (63, 0.3, 90), (127, 0.2, 150), (127, 0.7, 60)):
    s, r, coda, n = giro(posti, quota, righe)
    prima, dopo, massimo, intero, base = avanti[-1]
    check(f"D3 (Ale) {posti} posti, fermo al {quota:.0%}: la barra della ripresa continua dal punto dello Stop "
          f"(era al {prima:.0%}, riparte dal {dopo:.0%}) e conta sul lavoro intero",
          base > 0 and abs(massimo - intero) <= 5 and prima - 0.45 <= dopo <= prima + 0.02 and dopo > 0.03,
          (prima, dopo, massimo, intero, base))
    check(f"D1 {posti} posti in coda, fermo al {quota:.0%}: nessun tratto saltato", not s and n == righe, (s, n, coda))
    check(f"D2 …e pochi ripassati ({r:.0f} mm su {30 * righe}; righe rimaste in coda {coda})", r < 150, r)

disegno(w, 20)
casa(w)
lancia(w)
until(lambda: ctl.job_active, 5)
check("D4 un lavoro nuovo riparte da zero: niente righe «già fatte»", ctl.progress_base == 0
      and w.laser.progress.maximum() == len(ctl.job_lines), (ctl.progress_base, w.laser.progress.maximum()))
until(lambda: not ctl.job_active, 60)
spin(0.3)

# ------------------------------------------------------------------ F riga rovinata
print("--- F. riga rovinata")
vera_res = ctl.resume
ctl.resume = lambda: None
w._job_is_external = False
detti.clear()
w._job_error(10, "X47.76 S54", 2, "numero")
check("F1 con il cavo si parla del cavo USB", any("cavo USB" in d and "rovinata" in d for d in detti), detti)
detti.clear()
w._job_error(10, "X47.76 S54", 20, "comando")
check("F2 un altro errore: niente cavo", not any("cavo" in d for d in detti), detti)
w._job_is_external = True
detti.clear()
w._job_error(10, "XX", 2, "numero")
check("F3 G-code esterno: può essere sbagliata davvero, niente cavo", not any("cavo" in d for d in detti), detti)
w._job_is_external = False
porta, ctl.port = ctl.port, "tcp://192.168.1.20:23"
detti.clear()
w._job_error(10, "X47.76 S54", 2, "numero")
check("F4 in Wi-Fi il messaggio di prima", any("Wi-Fi" in d for d in detti), detti)
ctl.port, ctl.resume = porta, vera_res

# ------------------------------------------------------------------ X guasti voluti
print("--- X. guasti voluti")
vera_l = type(ctl).job_stop_line
vere_r = MW.MainWindow._righe_da_rifare
type(ctl).job_stop_line = lambda self: None
MW.MainWindow._righe_da_rifare = lambda self: 40  # com'era
s, _r, _c, _n = giro(127, 0.3, 150)
check("X1 guasto (sempre 40 righe, com'era): con 127 posti dei tratti saltano e D1 se ne accorge", s)
MW.MainWindow._righe_da_rifare = vere_r
s, r, _c, _n = giro(127, 0.3, 150)
check("X2 senza la posizione della testa: niente saltato lo stesso (più righe rifatte)", not s, s)
type(ctl).job_stop_line = vera_l
vero_s = MW.MainWindow._stesso_lavoro
MW.MainWindow._stesso_lavoro = lambda self, job: False
disegno(w)
lancia(w)
ferma_a(w, 0.4)
MW.RIPRESA_ANSWER = "riprendi"
check("X3 guasto (disegno mai riconosciuto): B1 se ne accorge", w._chiedi_ripresa(w.build_job()) == "capo")
MW.MainWindow._stesso_lavoro = vero_s
MW.RIPRESA_ANSWER = None

# ------------------------------------------------------------------ E riaperto
print("--- E. programma riaperto")
import copy  # noqa: E402

doc = w.editor.doc
at = w._interrupted[1]
ctl.disconnect_port()
spin(0.3)
w.close()
spin(0.3)
w2 = MW.MainWindow()
w2.show()
spin(1.0)
w2.editor.set_document(doc)
spin(0.2)
check("E1 il lavoro ritrovato sul disco si riconosce dal disegno", w2._interrupted and w2._interrupted[1] == at
      and w2._stesso_lavoro(w2.build_job()), w2._interrupted and w2._interrupted[1])
check("E2 …con la riga dove si era fermata la testa", isinstance(w2._interrupted_da, int) and w2._interrupted_da <= at)
w2.editor.doc.layer(1).power_max = 20.0
check("E3 disegno diverso: non si riconosce", not w2._stesso_lavoro(w2.build_job()))
print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
