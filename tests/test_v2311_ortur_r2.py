# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: migliorie nate dalle segnalazioni di Jens (Ortur R2 Smart, 1/12/2026).

A. riconoscimento dalla scheda: «[MODEL:Ortur R2]» in $I (prima la R2 si riconosceva solo dall'area);
B. calibrazione della camera dall'alto (bersaglio inciso), con la macchina e la camera simulate:
   - disco di controllo a 8 mm dal primo, alla fine: se la macchina perde passi durante l'incisione (cinghia lenta),
     la calibrazione si ferma dicendo che la macchina ha perso la posizione e di controllare le cinghie, invece di
     «precisione troppo bassa»;
   - senza passi persi: calibrazione riuscita e scarto del disco di controllo piccolo;
   - foto finale senza la testa: mediana di tre foto con la testa in tre parcheggi diversi (prima la testa
     parcheggiata copriva l'ultimo disco);
C. il calcolo dello scarto (posizione_persa) su numeri noti; X. guasti voluti.
Uso: python tests/test_v2311_ortur_r2.py
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"]
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import camera as CAM, machines  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402


def spin(t):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


# ------------------------------------------------------------------ A. riconoscimento
print("A. Ortur R2 dalla scheda")
SET = {"130": "300.000", "131": "210.000", "110": "20040", "111": "20040", "120": "2000", "121": "1800", "32": "1",
       "22": "1", "30": "1000"}
INFO = ["[VER:1.1f.20220325:]", "[FIRMWARE:grblHAL]", "[MODEL:Ortur R2]", "[BOARD:Ortur R2]", "[PRODUCER:ORTUR]"]
i = machines.identify(banner=["GrblHAL 1.1f ['$' or '$HELP' for help]"], info=INFO, settings=SET)
check("A1 il file di Jens (300 × 210): Ortur R2 Smart 10 W, con la nota sul modulo",
      i.vendor == "Ortur" and i.model == "Ortur R2 Smart 10W / 1.3W IR" and any("R2" in t for _l, t in i.notes))
S2 = dict(SET, **{"131": "190.000"})
check("A2 area 300 × 190: il modulo da 20 W", machines.identify(info=["[MODEL:Ortur R2]"], settings=S2).model
      == "Ortur R2 Smart 20W")
S3 = dict(SET, **{"130": "310.000", "131": "220.000"})
check("A3 area un po' diversa (scheda modificata): resta una R2, non un'altra Ortur",
      machines.identify(info=["[MODEL:Ortur R2]"], settings=S3).model.startswith("Ortur R2"))
check("A4 le altre Ortur restano come prima (LM3 400 × 400)", machines.identify(
    banner=["Grbl 1.1f ORTUR"], info=["[MODEL:Ortur LM3]"], settings={"130": "400", "131": "400"}).model
    == "Ortur Laser Master 3 (10W)")

# ------------------------------------------------------------------ C. calcolo dello scarto
print("C. Scarto del disco di controllo")


class Lineare:
    def bed_to_img(self, pts):
        p = np.atleast_2d(np.asarray(pts, float))
        return np.stack([3.0 * p[:, 0] + 0.2 * p[:, 1] + 40, -2.5 * p[:, 1] + 700], axis=1)


m = Lineare()
b0, b1 = (20.0, 20.0), (28.0, 20.0)
i0, i1 = m.bed_to_img([b0])[0], m.bed_to_img([b1])[0]
check("C1 disco di controllo dove deve: scarto 0", abs(CAM.posizione_persa(m, (b0, i0, b1, i1))) < 1e-9)
i1s = m.bed_to_img([(28.0, 18.5)])[0]
check("C2 la macchina è scivolata di 1,5 mm in Y: scarto 1,5 mm", abs(CAM.posizione_persa(m, (b0, i0, b1, i1s)) - 1.5)
      < 1e-6)
check("C3 senza disco di controllo: niente numero", CAM.posizione_persa(m, None) is None)

# ------------------------------------------------------------------ B. calibrazione con la macchina simulata
print("B. Calibrazione con il bersaglio inciso")


class Scivola(list):
    """I segni del laser finiscono spostati di «passo» mm in Y per ogni disco già inciso: la cinghia che perde passi."""

    def __init__(self, passo):
        super().__init__()
        self.passo, self.dischi = passo, 0

    def append(self, p):
        super().append((p[0], p[1] - self.passo * self.dischi))


def calibra(passo=0.0, timeout=600):
    c = GrblController()
    c.connect_port(SIM_PORT)
    until(lambda: c.board_settings.get(130) is not None, 8)
    c.home()
    until(lambda: c.homed and c.last_status.get("state") == "Idle", 20)
    c.sim.speedup = 60
    if passo:
        c.sim.burn_marks = Scivola(passo)
        c.job_finished.connect(lambda ok, _m: setattr(c.sim.burn_marks, "dischi", c.sim.burn_marks.dischi + 1))
    cam = CAM.SimCamera(c.sim, occlude=True)
    spin(0.5)
    prof = MachineProfile()
    prof.negative_space = False
    ac = CAM.AutoCam(c, cam, prof, grid_n=5, method="target")
    res = {}
    ac.need_user.connect(lambda _m: ac.continue_())
    ac.finished.connect(lambda mdl, msg: res.update(model=mdl, msg=msg))
    ac.start()
    t = time.time()
    while "msg" not in res and time.time() - t < timeout:
        spin(0.05)
    return c, cam, ac, res


c, cam, ac, res = calibra()
check("B1 senza passi persi: calibrazione riuscita", res.get("model") is not None, res.get("msg"))
check("B2 il disco di controllo è stato inciso e trovato, scarto sotto 0,3 mm",
      ac.controllo is not None and ac.perso_mm is not None and ac.perso_mm < 0.3, (ac.controllo, ac.perso_mm))
uv = cam.true_img([ac.park])[0]
x, y = int(round(uv[0])), int(round(uv[1]))
patch = ac.last_photo[max(0, y - 6):y + 6, max(0, x - 6):x + 6]
check("B3 foto finale senza la testa: dove la testa era parcheggiata si vede il materiale",
      patch.size and float(np.mean(patch)) > 110, float(np.mean(patch)) if patch.size else None)
cam.close()
c.disconnect_port()
spin(0.3)
c, cam, ac, res = calibra(passo=0.12)
msg = res.get("msg") or ""
check("B4 la macchina perde 0,12 mm a disco (cinghia lenta): la calibrazione si ferma e dice perché",
      res.get("model") is None and "perso la posizione" in msg and "cinghie" in msg, msg[:160])
# 0.23.12 (Jens): la scheda simulata dichiara $1=25, cioè motori spenti da fermi
check("B4b …e nomina anche l'altra causa: motori spenti da fermi, con il rimando alla casella (0.23.12, M2)",
      "toglie corrente ai motori" in msg and "adesso 25" in msg
      and "«Tieni alimentati i motori durante la calibrazione» spuntata." in msg, msg[-260:])
# 1.0: il controllo dopo 18 dischi misura con i dischi vicini e vede già i 2,2 mm persi fin lì (18 × 0,12); prima
# si arrivava in fondo, a 37 dischi
check("B5 lo scarto del disco di controllo è quello dei passi persi (0,12 mm a disco: 18 dischi, o tutti e 37)",
      ac.perso_mm is not None and 2.0 < ac.perso_mm < 6.0, ac.perso_mm)
cam.close()
c.disconnect_port()
spin(0.3)

# ------------------------------------------------------------------ X. guasti voluti
print("X. Guasti voluti")
vero = CAM.posizione_persa
CAM.posizione_persa = lambda model, controllo: None  # guasto: niente disco di controllo
presto, CAM.PERSO_PRESTO = CAM.PERSO_PRESTO, {}  # …e nemmeno i controlli a metà (1.0)
c, cam, ac, res = calibra(passo=0.12)
msg = res.get("msg") or ""
CAM.posizione_persa, CAM.PERSO_PRESTO = vero, presto
check("X1 senza il disco di controllo i passi persi non si riconoscono (B4 lo vede)", "perso la posizione" not in msg,
      msg[:120])
cam.close()
c.disconnect_port()

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.exit(0 if ok == len(results) else 1)
