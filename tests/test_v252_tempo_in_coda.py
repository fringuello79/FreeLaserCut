# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0 (Schivo): riprendendo un lavoro fermato il tempo che manca andava a zero con la macchina ancora al lavoro.

Le righe confermate ma ancora nella coda dei movimenti della scheda erano contate come fatte.
A  conti: coda da 15 a 127 posti, foto, tagli lunghi, misti, righe che svuotano la coda, macchina più lenta o più veloce
   della stima, con e senza stima: il numero resta vicino al vero e non va a zero prima della fine;
B  il programma vero con il simulatore: fermato e ripreso, una e due volte; nel Banco mai il numero del lavoro di prima;
X  guasto voluto: il conto di prima.
Uso: python tests/test_v252_tempo_in_coda.py [banco]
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


def lancia(w):
    MW.RIPRESA_ANSWER = "capo"
    w.start_job()
    MW.RIPRESA_ANSWER = None


import numpy as np  # noqa: E402
from freelasercut import job_clock  # noqa: E402
from freelasercut.job_clock import JobClock  # noqa: E402

# ================================================================ A  conti
print("--- A. conti")
rng = np.random.default_rng(5)


class Prima(JobClock):
    """Il conto della 0.25.1, per confronto."""

    def raw_left(self, now=None):
        self.tick(now)
        with self._lock:
            n, tot = self.done, self._est(self.total)
            fatto = self._est(n - 15) if n < self.total else tot
            w = min(job_clock.PRIOR_S, 0.2 * tot)
            return max(0.0, (tot - fatto) * (self.active + w) / (fatto + w))


def macchina(est, posti, lento, attese=(), passo=0.25, classe=JobClock, svuota=True, stima=True, dichiarati=0):
    """Una scheda con `posti` posti: conferma una riga quando c'è posto; alle righe `attese` solo a coda vuota.
    -> [(vero che manca, numero mostrato, righe confermate), …]"""
    est = np.asarray(est, float)
    n = len(est)
    fine = np.cumsum(est) * lento  # quando ogni riga è finita davvero
    conferma, prec = np.empty(n), 0.0  # quando ogni riga è confermata
    att = set(attese)
    for i in range(n):
        t = max(prec, fine[i - posti] if i >= posti else 0.0)
        if svuota and (i + 1) in att:
            t = max(t, fine[i - 1] if i else 0.0)
        conferma[i] = prec = t
    clk = classe(n, now=0.0, coda=dichiarati or posti)
    if stima:
        clk.set_estimate(np.cumsum(est))
    out, t = [], 0.0
    while t < fine[-1]:
        t += passo
        clk.tick(t)
        clk.progress(int(np.searchsorted(conferma, t, side="right")))
        out.append((max(fine[-1] - t, 0.0), clk.left(t), clk.done))
    return out


LAVORI = {
    "foto": ([0.02] * 20000, ()),
    "tagli lunghi": (list(rng.uniform(3, 12, 60)), ()),
    "un quadrato lento": ([0.0, 0.0, 1.0, 40.0, 40.0, 40.0, 40.0, 0.0], (1, 8)),
    "greca": ([0.3, 0.02] * 300, ()),
    "coda di una ripresa": ([0.0] * 7 + [1.5] + [0.4] * 80, (3,)),
    "foto poi tagli, con M5 fra i livelli": ([0.02] * 6000 + [0.0] + list(rng.uniform(1, 6, 80)) + [0.0, 0.5], (6001, 6082)),
    "M5 a ogni figura": (([0.5] * 6 + [0.0]) * 60, tuple(range(7, 421, 7))),
}


def giudica(s):
    """(errore massimo dopo i primi 5 s rispetto alla durata, secondi veri rimasti quando compare zero, salite)"""
    durata = s[0][0]
    dopo = [x for x in s[20:] if x[1] is not None]
    err = max((abs(a - b) / durata for a, b, _n in dopo), default=0.0)
    zero = max((a for a, b, _n in s if b is not None and b < 1.5), default=0.0)
    su = max((q[1] - p[1] for p, q in zip(dopo, dopo[1:])), default=0.0)
    return err, zero, su, sum(abs(a - b) for a, b, _n in dopo) / max(1, len(dopo)) / durata


for nome, (est, att) in LAVORI.items():
    fuori, presto, su, vecchio, medie = [], [], 0.0, 0.0, []
    for posti in (15, 35, 63, 127):
        for lento in (0.8, 1.0, 1.25, 1.6):
            for svuota in (True, False):
                e, z, r, em = giudica(macchina(est, posti, lento, att, svuota=svuota))
                _ev, zv, _rv, ev = giudica(macchina(est, posti, lento, att, svuota=svuota, classe=Prima))
                durata = sum(est) * lento
                # all'inizio c'è solo la stima: l'errore di partenza è quello della stima, e poi non deve crescere
                if e > abs(1 - 1 / lento) + 0.11:
                    fuori.append((posti, lento, svuota, round(e, 2)))
                # zero presto solo se la macchina è più lenta della stima e tutto stava già in coda: non si può sapere
                if z / durata > 3.0 / durata + max(0.04, 1 - 1 / lento if len(est) < posti * 2 + 20 else 0.0):
                    presto.append((posti, lento, svuota, round(z / durata, 2)))
                su, vecchio = max(su, r), max(vecchio, zv / durata)
                medie.append((em, ev))
    check(f"A1 {nome}: in 32 combinazioni l'errore non supera quello della stima di partenza (+ 11 %)", not fuori, fuori[:6])
    nuovo, prima = np.mean(medie, axis=0)
    check(f"A2 {nome}: vicino a zero solo alla fine (prima: anche con il {vecchio:.0%} del lavoro da fare), mai in salita",
          not presto and su < 0.01, (presto[:6], su))
    check(f"A2b {nome}: errore medio {nuovo:.1%}, prima {prima:.1%}: mai peggiore", nuovo <= prima * 1.05 + 0.002, (nuovo, prima))

s = macchina(LAVORI["coda di una ripresa"][0], 127, 1.0, (3,))
g = macchina(LAVORI["coda di una ripresa"][0], 127, 1.0, (3,), classe=Prima)
check("A3 caso di Schivo, tutto in coda appena ripreso: a metà il numero è quello vero (entro 2 s)",
      abs(s[len(s) // 2][0] - s[len(s) // 2][1]) < 2.0, s[len(s) // 2])
check("X1 guasto voluto (conto di prima): a metà dice zero, o quasi", g[len(g) // 2][1] < 0.35 * g[len(g) // 2][0], g[len(g) // 2])

for posti in (15, 127):
    s = [x for x in macchina([0.5] * 600, posti, 1.0, stima=False)]
    num = [x for x in s if x[1] is not None]
    check(f"A4 senza stima, {posti} posti: il numero c'è, a tutte le righe confermate non va a zero e alla fine sì",
          num and max(abs(a - b) for a, b, _n in num[40:]) < 0.12 * 300 and num[-1][1] < 6.0
          and next(x for x in s if x[2] >= 600)[1] > posti * 0.5 * 0.6, (posti, next(x for x in s if x[2] >= 600)))
c = JobClock(50, now=0.0, coda=127)
c.set_estimate(np.cumsum([1.0] * 50))
c.tick(1.0)
c.progress(50)
a = c.left(1.0)
c.tick(1.0, paused=True)
c.tick(100.0)
check("A5 in pausa con tutto in coda il numero resta fermo", abs(c.left(100.0) - a) < 0.1, (a, c.left(100.0)))
for strano in (None, 0, -3, "ciao", 5, 10 ** 9):
    check(f"A6 coda dichiarata strana ({strano!r}): fra 15 e 250", 15 <= JobClock(10, coda=strano).coda <= 250)
for posti, dichiarati in ((20, 63), (15, 127), (40, 15)):
    e, z, su, em = giudica(macchina(LAVORI["greca"][0], posti, 1.0, dichiarati=dichiarati))
    check(f"A7 la scheda dichiara {dichiarati} posti e ne riempie {posti}: numero giusto lo stesso", e < 0.08 and z < 9.0, (e, z))

# ================================================================ B  programma vero
print("--- B. il programma vero")
w = apri()
ctl = w.ctl
ctl.sim.speedup = 1


def testo():
    return w.banco.cockpit.left.text() if UI == "banco" else w.laser.eta.text()


def ferma():
    ctl.stop_job()
    until(lambda: not ctl.job_active, 5)
    spin(0.7)
    casa(w)


def segui():
    out = []
    while ctl.job_active and len(out) < 900:
        spin(0.2)
        if ctl.job_active:
            out.append((time.time(), ctl.job_time_left(), testo()))
    fine = time.time()
    return [(fine - t, v, x) for t, v, x in out]


for posti, riprese in ((15, 1), (127, 1), (127, 2)):
    disegno(w, 130)
    ctl.planner_blocks = ctl.sim.planner_size = posti
    tratti.clear()
    lancia(w)
    until(lambda: ctl.job_active, 5)
    until(lambda: len(tratti) > 60, 60)
    for k in range(riprese):
        ferma()
        w.resume_job()
        until(lambda: ctl.job_active, 5)
        if k + 1 < riprese:
            until(lambda: len(tratti) > 120, 60)
    s = segui()
    nome = f"{posti} posti, " + ("ripreso" if riprese == 1 else "ripreso due volte")
    tot = s[0][0]
    err = max((abs(a - b) for a, b, _x in s[10:] if b is not None), default=99)
    zero = max((a for a, b, _x in s if b is not None and b < 0.5), default=0.0)
    check(f"B1 {nome}: il numero c'è sempre e resta vicino al vero ({err:.0f} s su {tot:.0f})",
          all(b is not None for _a, b, _x in s[3:]) and err < 0.25 * tot, (err, tot))
    check(f"B2 {nome}: zero solo alla fine (mancavano {zero:.1f} s veri)", zero < 3.0, zero)
    scritto = [a for a, _b, x in s[10:] if x == "0:00" or "~0:00" in x]
    check(f"B3 {nome}: sullo schermo «0:00» solo alla fine", max(scritto, default=0.0) < 3.0, scritto[:3])

if UI == "banco":
    ck = w.banco.cockpit
    ck.left.setText("0:00")
    ck.eta.setText("finisce verso le 10:00")
    vero = ctl.job_time_left
    ctl.job_time_left = lambda: None
    ck._t0 = time.time()
    ck.tick()
    ctl.job_time_left = vero
    check("B4 Banco: se il tempo non si sa ancora, un trattino e non il numero di prima", ck.left.text() == "—" and not ck.eta.text(),
          ck.left.text())

print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
