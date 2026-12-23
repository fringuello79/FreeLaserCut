# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.24.0 (rapporto E8E3, MicheleM, GRBL 1.1h): in «Continuo», dopo tre o quattro clic veloci su una freccia la
scheda resta in Idle, non risponde più «ok» e riparte solo scollegandola.

Simulatore: jog_block = come GRBL 1.1, un secondo arresto (0x85) arrivato mentre la testa frena si esegue a movimento
finito e la scheda resta sospesa (stato Idle, righe non più lette fino al reset).
A  il difetto si riproduce con il modo di prima (0x85 a ogni rilascio, righe subito);
B  clic veloci su «Continuo»: mai un arresto mentre frena, la scheda risponde sempre, la testa si ferma al rilascio;
C  premuta e rilasciata mentre frena: quello spostamento non parte e non manda niente;
D  rilascio prima dell'«ok» (scheda lenta): la testa si ferma lo stesso; senza «ok» l'arresto parte entro 0,25 s;
E  movimento già finito: nessun arresto a vuoto;
F  «Sblocca»: avviso una volta sola, reset, frecce di nuovo pronte, posizione uguale; mai durante un lavoro;
G  Stop del contorno e joystick con la stessa scheda: nessun blocco;
X  guasti voluti.
Uso: python tests/test_v240_frecce_blocco.py [banco]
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
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import frenata  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.sim import SimSerial  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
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
        time.sleep(0.002)


def until(cond, t=10.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        spin(0.02)
    return cond()


w = MainWindow()
w.show()
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
ctl = w.ctl
until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
ctl.home()
check("0 collegato e homing fatto", until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20))
sim = ctl.sim
sim.jog_block = True
pad = w.laser.pad if hasattr(w.laser, "pad") else w.movement.pad if hasattr(w, "movement") else None
if pad is None:
    from freelasercut.ui.jogpad import JogPad

    pad = w.findChildren(JogPad)[0]
pad.get_feed = lambda: 6000.0
pad.cont.setChecked(True)
avvisi = []
ctl.jog_stuck.connect(lambda: avvisi.append(1))


def fermo(t=6):
    return until(lambda: not ctl.busy and ctl.last_status.get("state") == "Idle" and not ctl.frenata.attiva, t)


def centro():
    fermo()
    ctl.goto_machine(100, 100, 20000)
    until(lambda: abs(sim.pos[0] - 100) < 0.01 and abs(sim.pos[1] - 100) < 0.01, 10)
    spin(0.3)
    fermo()
    sim.jog_cancels.clear()
    avvisi.clear()


def clic(n, tenuto, pausa, dx=1):
    for _ in range(n):
        pad.jog_press(dx, 0)
        spin(tenuto)
        pad.jog_release()
        spin(pausa)


def risponde():
    """La scheda legge ancora le righe?"""
    ctl.send_line("G4 P0")
    return until(lambda: not ctl.busy, 1.0)


def rimetti():
    ctl.soft_reset()
    spin(0.3)
    fermo()


def vecchio_ferma(self, tag=None):  # com'era: 0x85 a ogni rilascio, righe nuove subito
    self.ctl.realtime(0x85)


# ------------------------------------------------------------------ A il difetto
vera_ferma, vera_tratt = frenata.Frenata.ferma, frenata.Frenata.trattiene


def come_prima(on):
    frenata.Frenata.ferma = vecchio_ferma if on else vera_ferma
    frenata.Frenata.trattiene = (lambda self, cmd: False) if on else vera_tratt


centro()
come_prima(True)
clic(6, 0.10, 0.03)
spin(0.5)
check("A1 con il modo di prima i clic veloci bloccano la scheda", sim.blocked and not risponde())
check("A2 …ed è proprio Idle, come nel rapporto", ctl.last_status.get("state") == "Idle", ctl.last_status.get("state"))
come_prima(False)
rimetti()

# ------------------------------------------------------------------ B clic veloci
for tenuto, pausa in ((0.10, 0.03), (0.03, 0.03), (0.15, 0.10), (0.25, 0.01), (0.01, 0.01)):
    centro()
    clic(10, tenuto, pausa, 1)
    ok = fermo(4)
    x0 = sim.pos[0]
    spin(0.4)
    check(f"B1 10 clic ({tenuto:g} s premuta, {pausa:g} s fra uno e l'altro): la scheda risponde",
          ok and not sim.blocked and risponde(), (sim.blocked, ctl.last_status))
    check("B2 …e la testa resta ferma dopo l'ultimo rilascio, lontana dal bordo",
          abs(sim.pos[0] - x0) < 1e-6 and sim.pos[0] < sim.bed_size()[0] - 5, sim.pos)
centro()
pad.jog_press(1, 0)
until(lambda: sim.pos[0] > 120, 5)
x0 = sim.pos[0]
pad.jog_release()
fermo()
check("B3 rilascio: la testa si ferma entro 5 mm (6000 mm/min)", 0 <= sim.pos[0] - x0 < 5, sim.pos[0] - x0)
check("B4 un arresto solo", len(sim.jog_cancels) == 1, sim.jog_cancels)

# ------------------------------------------------------------------ C premuta e rilasciata mentre frena
centro()
sim.jog_brake_s = 0.6
pad.jog_press(1, 0)
spin(0.3)
pad.jog_release()
spin(0.05)
n = len(sim.jog_cancels)
pad.jog_press(1, 0)
in_coda = ctl.queued("cont")
spin(0.05)
pad.jog_release()
check("C1 la freccia premuta mentre frena aspetta in coda, e rilasciata si toglie", in_coda == 1
      and ctl.queued("cont") == 0, (in_coda, ctl.queued("cont")))
fermo()
x0 = sim.pos[0]
spin(0.4)
check("C2 niente altro arresto e niente altro movimento", len(sim.jog_cancels) == n and sim.pos[0] == x0, sim.jog_cancels)
pad.jog_press(1, 0)
spin(0.2)
pad.jog_release()
spin(0.05)
pad.jog_press(1, 0)  # tenuta: parte appena la testa è ferma
check("C3 premuta mentre frena e tenuta: riparte da sola a testa ferma", until(lambda: sim.pos[0] > x0 + 40, 4), sim.pos)
pad.jog_release()
fermo()
sim.jog_brake_s = 0.15

# ------------------------------------------------------------------ D rilascio prima dell'ok
centro()
vero_ok = sim._ok
tardi = []


def ok_lento():
    tardi.append(time.monotonic())
    time.sleep(0.12)
    vero_ok()


sim._ok = ok_lento
pad.jog_press(1, 0)
pad.jog_release()
fermo()
sim._ok = vero_ok
check("D1 rilasciata prima dell'«ok»: la testa si ferma subito dopo", tardi and sim.pos[0] < 125 and risponde(), sim.pos)
centro()
sim._ok = lambda: None  # risposta persa
pad.jog_press(1, 0)
t0 = time.monotonic()
spin(0.02)
pad.jog_release()
until(lambda: sim.jog_cancels, 2)
sim._ok = vero_ok
check("D2 «ok» perso: l'arresto parte lo stesso entro 0,4 s", sim.jog_cancels and sim.jog_cancels[0][0] - t0 < 0.4,
      sim.jog_cancels)
rimetti()

# ------------------------------------------------------------------ E movimento già finito
centro()
ctl.goto_machine(sim.bed_size()[0] - 3, 100, 20000)
until(lambda: sim.pos[0] > sim.bed_size()[0] - 3.01, 5)
spin(0.5)
sim.jog_cancels.clear()
pad.jog_press(1, 0)  # pochi millimetri fino al bordo
spin(1.0)
pad.jog_release()
spin(0.3)
check("E1 arrivata al bordo da sola: al rilascio nessun arresto a vuoto", not sim.jog_cancels and risponde(),
      sim.jog_cancels)

# ------------------------------------------------------------------ F Sblocca
centro()
sim.blocked = True
pad.jog_press(1, 0)
check("F1 scheda bloccata: l'avviso compare", until(lambda: avvisi, 5) and until(lambda: pad.stuck.isVisibleTo(pad), 1))
spin(1.0)
check("F2 una volta sola", len(avvisi) == 1, len(avvisi))
pos = list(sim.pos)
ctl._job_active = True
ctl.jog_unblock()
check("F3 durante un lavoro «Sblocca» non fa niente", sim.blocked)
ctl._job_active = False
pad.b_unblock.click()
spin(0.4)
check("F4 «Sblocca»: la scheda risponde, la testa non si è mossa, l'avviso sparisce", risponde()
      and list(sim.pos) == pos and not pad.stuck.isVisibleTo(pad), sim.pos)
pad.jog_press(1, 0)
check("F5 le frecce funzionano di nuovo", until(lambda: sim.pos[0] > pos[0] + 5, 3))
pad.jog_release()
fermo()
sim.blocked = True
pad.jog_press(1, 0)
until(lambda: pad.stuck.isVisibleTo(pad), 5)
ctl.soft_reset()  # riavviata da un'altra parte del programma
check("F5b riavviata altrove (Stop, spegnimento): l'avviso va via da solo", until(lambda: not pad.stuck.isVisibleTo(pad), 3))
avvisi.clear()
fermo()
centro()
ctl.goto_machine(300, 100, 3000)
spin(3.0)
check("F6 spostamento lungo e normale: nessun avviso", not avvisi)
ctl.jog_cancel()
fermo()

# ------------------------------------------------------------------ G contorno e joystick
centro()
ctl.frame(50, 50, 150, 150, 6000)
spin(0.5)
ctl.stop_job()
fermo()
check("G1 Stop del contorno: la scheda risponde e la testa è ferma", not sim.blocked and risponde(), sim.jog_cancels)
centro()
for _ in range(6):
    pad.joy.start()
    pad.joy.set_vector(1, 0)
    spin(0.25)
    pad.joy.stop()
    spin(0.03)
fermo()
check("G2 joystick preso e lasciato in fretta: la scheda risponde", not sim.blocked and risponde(), sim.jog_cancels)

# ------------------------------------------------------------------ X guasti voluti
centro()
frenata.Frenata.trattiene = lambda self, cmd: False
frenata.Frenata.ferma = lambda self, tag=None: self._manda()
clic(10, 0.10, 0.03)
spin(0.5)
check("X1 guasto (arresti senza aspettare la frenata): B1 se ne accorge", sim.blocked)
come_prima(False)
rimetti()
centro()
frenata.Frenata.ferma = lambda self, tag=None: None
pad.jog_press(1, 0)
spin(0.2)
pad.jog_release()
spin(0.8)
check("X2 guasto (nessun arresto): B3 se ne accorge", sim.pos[0] > 130, sim.pos)
frenata.Frenata.ferma = vera_ferma
ctl.jog_cancel()
fermo()
tempo, frenata.Frenata.BLOCCATA_S = frenata.Frenata.BLOCCATA_S, 1e9
centro()
sim.blocked = True
pad.jog_press(1, 0)
spin(3.0)
check("X3 guasto (nessun controllo della scheda muta): F1 se ne accorge", not avvisi)
frenata.Frenata.BLOCCATA_S = tempo
rimetti()

ctl.disconnect_port()
print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
