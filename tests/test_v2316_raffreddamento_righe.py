# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.16 — Pause di raffreddamento: la riga nei pannelli del lavoro e le pause che restano (riesame di
punto D; rifiniture dopo il secondo riesame).

A. Riga di sola lettura «Pause di raffreddamento: ogni 30 min per 10 min · Cambia…» nel pannello Laser (Classica) e
   nel percorso del lavoro (Banco): nascosta con le pause spente o su un galvo, aggiornata cambiando le regolazioni e
   cambiando macchina; il collegamento apre la finestra delle regolazioni.
B. Pause che restano a lavoro in corso (GrblController.cool_left) contro una simulazione passo passo della regola
   dell'invio, in tutti gli stati: in attesa, decisa (armata), in corso, saltata.
C. Il tempo che manca dice «+ N pause»; nel Banco l'ora della fine le conta.
X. Guasti messi apposta.
Uso: python tests/test_v2316_raffreddamento_righe.py [classica|banco]
"""
import os
import random
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import raffreddamento  # noqa: E402
from freelasercut.grbl import GrblController  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


SKIP = raffreddamento.SKIP_LAST_S


# ============================================================ B. pause che restano
def finto(every, durata, active, nxt, armed=False, paused=False, skip=False):
    c = {"cfg": {"every_s": every, "for_s": durata}, "next": nxt, "armed": armed, "skip": skip,
         "paused": {"t_end": 0} if paused else None}
    return types.SimpleNamespace(_cool=c, job_clock=types.SimpleNamespace(active=active), job_time_left=lambda: None)


def passo_passo(every, active, nxt, rest, armed=False, paused=False, skip=False):
    """Fa scorrere il tempo di lavoro un secondo alla volta, come l'invio: alla scadenza si arma (o si salta se
    mancano meno di SKIP), la pausa armata si fa subito e la scadenza dopo parte dalla ripresa."""
    if skip:
        return 0
    n = 0
    fine = active + rest
    t = active
    if paused:
        nxt = active + every
    elif armed:
        n += 1
        nxt = active + every
    while t <= fine + 1e-9:
        if t >= nxt - 1e-9:
            if fine - t < SKIP - 1e-9:
                break
            n += 1
            nxt = t + every
        t += 1.0
    return n


rnd = random.Random(2316)
male = []
for _ in range(400):
    every = rnd.choice([60.0, 300.0, 1800.0])
    active = float(rnd.randrange(0, 5000))
    nxt = active + float(rnd.randrange(0, int(every) + 1))
    rest = float(rnd.randrange(0, 9000))
    stato = rnd.choice(["attesa", "armata", "in corso", "saltata"])
    kw = {"armed": stato == "armata", "paused": stato == "in corso", "skip": stato == "saltata"}
    got = GrblController.cool_left(finto(every, 600.0, active, nxt, **kw), rest)
    want = passo_passo(every, active, nxt, rest, **kw)
    if got != (want, want * 600.0):
        male.append((stato, every, active, nxt, rest, got, want))
check("B1 pause che restano = simulazione passo passo, 400 casi in tutti gli stati", not male, male[:3])
c0 = finto(1800.0, 600.0, 0.0, 1800.0)
check("B2 un'ora e mezza da fare con pause ogni 30 min: 2 (a 30 e a 60; a 90 è la fine)",
      GrblController.cool_left(c0, 5400.0) == (2, 1200.0), GrblController.cool_left(c0, 5400.0))
check("B3 pause spente, nessun lavoro, tempo non noto: 0",
      GrblController.cool_left(types.SimpleNamespace(_cool=None, job_clock=None, job_time_left=lambda: None), 999)
      == (0, 0.0) and GrblController.cool_left(c0, None) == (0, 0.0))

# 0.23.18: quello che resta della pausa in corso (per l'ora della fine)
_m = time.monotonic()
pl = GrblController.cool_pause_left
c_pausa = types.SimpleNamespace(_cool={"paused": {"t_end": _m + 300.0}})
check("B4 pausa in corso con 5 min davanti: ne restano circa 300 s", 299.0 <= pl(c_pausa) <= 300.0, pl(c_pausa))
check("B5 pausa scaduta che aspetta Riprendi, nessuna pausa, pause spente: 0",
      pl(types.SimpleNamespace(_cool={"paused": {"t_end": _m - 50.0}})) == 0.0
      and pl(types.SimpleNamespace(_cool={"paused": None})) == 0.0 and pl(types.SimpleNamespace(_cool=None)) == 0.0)
check("B6 dati della pausa rovinati: 0, nessun errore",
      pl(types.SimpleNamespace(_cool={"paused": {"t_end": None}})) == 0.0
      and pl(types.SimpleNamespace(_cool={"paused": {"for_s": 3}})) == 0.0)

# ============================================================ A e C. finestra vera
from freelasercut.ui import main_window  # noqa: E402


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
p = w.profile
riga = w.banco.flow.cool_line if UI == "banco" else w.laser.cool_line
check("A1 pause spente: la riga non si vede", not riga.isVisible() and riga.text() == "")
p.cool_on, p.cool_every_min, p.cool_for_min = True, 30.0, 10.0
w.cool_refresh()
spin(0.1)
check("A2 pause accese: «Pause di raffreddamento: ogni 30 min per 10 min · Cambia…»",
      riga.isVisible() and "ogni 30 min per 10 min" in riga.text() and "Cambia…" in riga.text(), riga.text())
p.cool_every_min, p.cool_for_min = 45.0, 7.5
w.cool_refresh()
check("A3 regolazioni cambiate: la riga le segue (anche i mezzi minuti)", "ogni 45 min per 7.5 min" in riga.text(),
      riga.text())
p.galvo = True
w.cool_refresh()
check("A4 galvo: la riga sparisce (lì le pause non si fanno)", not riga.isVisible())
p.galvo = False
aperte = []
orig = w.cool_dialog
w.cool_dialog = lambda *_: aperte.append(1)
riga.linkActivated.emit("cool")
w.cool_dialog = orig
check("A5 il collegamento «Cambia…» apre le regolazioni", aperte == [1])
from freelasercut.ui import raffreddamento_ui  # noqa: E402

_ex = raffreddamento_ui.CoolDialog.exec


def accetta_spenta(self):
    self.on.setChecked(False)
    return QDialog.Accepted


raffreddamento_ui.CoolDialog.exec = accetta_spenta
p.save = lambda: None
w.cool_dialog()
raffreddamento_ui.CoolDialog.exec = _ex
check("A6 pause spente dalla finestra delle regolazioni: la riga sparisce subito", not riga.isVisible())
p.cool_on = True
w.on_profile(p)
check("A7 cambio di macchina (on_profile): la riga si aggiorna", riga.isVisible())

# C. tempo che manca durante un lavoro (stato finto del controllo, nessuna macchina)
ctl = w.ctl
ctl.cool_left = lambda rest=None: (2, 1200.0)
ctl.job_time_left = lambda: 3600.0
ctl._job_active = True
if UI == "banco":
    tl = w.banco.cockpit
    ok = tl is not None
    if ok:
        tl._t0 = time.time() - 60
        type(ctl).job_active = property(lambda self: True)
        tl.tick()
        atteso = time.strftime("%H:%M", time.localtime(time.time() + 3600 + 1200))
        ok = "(+ 2 pause)" in tl.eta.text() and atteso in tl.eta.text()
    check("C1 Banco: «finisce verso le …» conta le pause e dice quante", ok, tl.eta.text() if tl else "nessuna scheda")
else:
    lp = w.laser
    lp._prog, lp._t0 = (10, 100), time.time() - 60
    type(ctl).job_active = property(lambda self: True)
    lp._show_eta()
    check("C1 Classica: «restante ~1 h 00 min + 2 pause (20 min)»", "+ 2 pause" in lp.eta.text(), lp.eta.text())
ctl.cool_left = lambda rest=None: (0, 0.0)
if UI == "banco" and tl is not None:
    tl.tick()
    check("C2 senza pause che restano niente «+ pause»", "pause" not in tl.eta.text(), tl.eta.text())
    # 0.23.18 (avanzo della 0.23.16): durante una pausa in corso l'ora della fine conta quello che ne resta
    ctl.cool_pause_left = lambda: 1800.0
    tl.tick()
    t_dopo = time.time()
    possibili = {time.strftime("%H:%M", time.localtime(t_dopo + d + 3600 + 1800)) for d in (-1, 0)}
    check("C3 Banco: in pausa con 30 min davanti, «finisce verso le» li conta", any(x in tl.eta.text()
          for x in possibili) and "pause" not in tl.eta.text(), (tl.eta.text(), possibili))
    ctl.cool_left = lambda rest=None: (1, 600.0)
    tl.tick()
    possibili = {time.strftime("%H:%M", time.localtime(time.time() + d + 3600 + 1800 + 600)) for d in (-1, 0)}
    check("C4 Banco: pausa in corso più una che verrà: contate tutte e due, «+ 1 pause» per quella che verrà",
          any(x in tl.eta.text() for x in possibili) and "(+ 1 pause)" in tl.eta.text(), tl.eta.text())
    del ctl.cool_pause_left
    ctl.cool_left = lambda rest=None: (0, 0.0)
else:
    w.laser._show_eta()
    check("C2 senza pause che restano niente «+ pause»", "pause" not in w.laser.eta.text(), w.laser.eta.text())

# ============================================================ X. guasti voluti
vero = GrblController.cool_left


def senza_salto(self, rest=None):
    c = self._cool
    if c is None or rest is None:
        return 0, 0.0
    every = c["cfg"]["every_s"]
    n = int(max(0.0, self.job_clock.active + rest - c["next"]) // every) + (1 if self.job_clock.active + rest
                                                                             >= c["next"] else 0)
    return n, n * c["cfg"]["for_s"]


GrblController.cool_left = senza_salto
try:
    r = GrblController.cool_left(c0, 5400.0)
finally:
    GrblController.cool_left = vero
check("X1 guasto «pausa contata anche a meno di 2 minuti dalla fine»: B2 se ne accorge", r != (2, 1200.0), r)
GrblController.cool_left = lambda self, rest=None: (0, 0.0) if self._cool is None or self._cool["paused"] else \
    vero(self, rest)
try:
    r = GrblController.cool_left(finto(600.0, 60.0, 0.0, 600.0, paused=True), 3600.0)
finally:
    GrblController.cool_left = vero
check("X2 guasto «durante una pausa le prossime non si contano»: la simulazione se ne accorge",
      r != (passo_passo(600.0, 0.0, 600.0, 3600.0, paused=True), passo_passo(600.0, 0.0, 600.0, 3600.0,
                                                                              paused=True) * 60.0))
vero_pl = GrblController.cool_pause_left
GrblController.cool_pause_left = lambda self: 0.0
try:
    r = GrblController.cool_pause_left(c_pausa)
finally:
    GrblController.cool_pause_left = vero_pl
check("X3 guasto «resto della pausa non contato»: B4 se ne accorge", not (299.0 <= r <= 300.0), r)
ok = sum(results)
print(f"\n[{UI}] {ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
