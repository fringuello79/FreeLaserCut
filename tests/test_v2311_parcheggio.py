# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: parcheggio della testa dopo l'homing (Roberto C., Falcon A1: in Falcon Design Space dopo l'homing
la testa va dietro a sinistra, così la camera sul coperchio vede il piano libero).

A. il punto del parcheggio per ogni scelta (a 10 mm dai bordi del piano), nessuno di serie;
B. il Falcon A1 10W parte con «dietro a sinistra»; gli altri modelli no; il profilo lo salva e lo rilegge;
C. con la macchina simulata: homing dal pulsante → testa al parcheggio; homing dentro un'altra procedura (ctl.home,
   come la calibrazione della camera) → la testa resta dov'è; scelta «resta dov'è» → niente movimento;
D. scheda Macchina: la scelta entra nel profilo; X. guasto voluto.
Uso: python tests/test_v2311_parcheggio.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import machines  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


# ------------------------------------------------------------------ A
print("A. Punto del parcheggio")
p = MachineProfile(bed_x=400, bed_y=300)
ATTESI = {"": None, "bl": (10, 290), "br": (390, 290), "fl": (10, 10), "fr": (390, 10), "c": (200, 150)}
male = []
for k, att in ATTESI.items():
    p.park_after_home = k
    if p.park_point() != (None if att is None else tuple(float(v) for v in att)):
        male.append((k, p.park_point()))
check("A1 ogni scelta dà il suo punto del piano, «resta dov'è» nessuno", not male, male)
check("A2 di serie nessun parcheggio", MachineProfile().park_after_home == "" and MachineProfile().park_point() is None)

# ------------------------------------------------------------------ B
print("B. Catalogo e profilo")
fal = machines.preset_profile("Creality Falcon A1 10W")
check("B1 il Falcon A1 10W parte con «dietro a sinistra»", fal.park_after_home == "bl")
check("B2 gli altri modelli no (Falcon A1 Pro, B1, Sculpfun)", all(machines.preset_profile(n).park_after_home == ""
      for n in ("Creality Falcon A1 Pro 20W", "Longer B1 40W", "Sculpfun S30 / S30 Pro / S30 Pro Max")))
fal.name = "prova parcheggio"
path = fal.save()
q = MachineProfile.load(path)
check("B3 salvato e riaperto: la scelta resta", q.park_after_home == "bl")

# ------------------------------------------------------------------ C
print("C. Con la macchina simulata")
w = mw.MainWindow()
w.resize(1300, 850)
w.show()
until(lambda: False, 0.3)
c = w.ctl
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None)
w.profile.park_after_home = "bl"
pt = w.profile.park_point()


def testa():
    h = w.canvas.head_pos()
    return (h.x(), h.y()) if h is not None else None


def vicino(a, b, tol=1.0):
    return a is not None and b is not None and abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol


w.acts["home"].trigger()
until(lambda: c.homed and c.last_status.get("state") == "Idle", 30)
check("C1 homing dal pulsante: la testa va al parcheggio (dietro a sinistra)", until(lambda: vicino(testa(), pt), 15),
      (testa(), pt))
c.home()  # come la calibrazione della camera: l'homing dentro una procedura
until(lambda: c.last_status.get("state") == "Home", 5)
until(lambda: c.homed and c.last_status.get("state") == "Idle", 30)
until(lambda: False, 1.0)
casa = testa()
check("C2 homing dentro un'altra procedura: la testa resta dov'è (la procedura la muove da sé)",
      casa is not None and not vicino(casa, pt), (casa, pt))
w.profile.park_after_home = ""
w.acts["home"].trigger()
until(lambda: c.last_status.get("state") == "Home", 5)
until(lambda: c.homed and c.last_status.get("state") == "Idle", 30)
until(lambda: False, 1.0)
check("C3 «resta dov'è»: nessun movimento dopo l'homing", vicino(testa(), casa), (testa(), casa))

# ------------------------------------------------------------------ D
print("D. Scheda Macchina")
mp = w.machine
k = mp.park_home.findData("br")
mp.park_home.setCurrentIndex(k)
mp.set_park(mp.park_home.currentData())
check("D1 la scelta nella scheda Macchina entra nel profilo", w.profile.park_after_home == "br")
mp.refresh_profile()
check("D2 e la scheda la mostra", mp.park_home.currentData() == "br")

# ------------------------------------------------------------------ X
print("X. Guasto voluto")
w.profile.park_after_home = "bl"
vero = w.home_user
w.home_user = lambda *_: c.home()  # guasto: il pulsante non dice che l'homing è dell'utente
w.acts["home"].triggered.disconnect()
w.acts["home"].triggered.connect(w.home_user)
w.acts["home"].trigger()
until(lambda: c.last_status.get("state") == "Home", 5)
until(lambda: c.homed and c.last_status.get("state") == "Idle", 30)
until(lambda: False, 1.0)
check("X1 senza il segnale «homing dell'utente» la testa non va al parcheggio (C1 lo vede)", not vicino(testa(), pt))
c.disconnect_port()

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
