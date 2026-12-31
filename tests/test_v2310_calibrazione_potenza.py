# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Mauro, 30/11: «con la potenza e velocità che hai fissato tu ho inciso bene anche il piano
d'appoggio… può essere una buona idea poter decidere almeno la potenza?»).

Prima i dischi della calibrazione della camera dall'alto erano sempre al 40% e a 1000 mm/min (4 cerchi sullo stesso
punto). Ora: potenza e velocità scelte nel pannello della camera, con un valore di partenza secondo la potenza del
laser, ricordate nel profilo; disco di prova dove sta la testa.

(A) potenza del laser letta dal profilo e valore di partenza; (B) G-code dei dischi (griglia e disco singolo) con la
potenza e la velocità scelte, mai oltre; (C) disco di prova: relativo, torna al punto di partenza, laser spento alla
fine; letto da un modello di GRBL; (D) pannello della camera: caselle, profilo salvato, conferma, niente con la macchina
scollegata o occupata; (E) guasti voluti. Uso: python tests/test_v2310_calibrazione_potenza.py [classica|banco]
"""
import math
import os
import re
import sys
import tempfile
import threading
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


from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
RISPOSTA = [QMessageBox.Yes]
QMessageBox.question = staticmethod(lambda *a, **k: RISPOSTA[0])
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import camera as CAM  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

# ------------------------------------------------------------------ A
p = MachineProfile()
CASI = (("55 W (CO2)", 55, 12), ("44–48 W (4 diodi, 450–460 nm)", 48, 12), ("20–40 W", 40, 12),
        ("20 W", 20, 20), ("10 W · 1,3 W IR", 10, 30), ("5,5 W", 5.5, 40), ("1,6–5,5 W", 5.5, 40), ("", None, 40),
        ("non so", None, 40))
for txt, w, pct in CASI:
    p.optical_power = txt
    check(f"A1 «{txt}»: {w} W → partenza {pct}%", p.laser_watts() == w and p.target_power() == pct,
          (p.laser_watts(), p.target_power()))
p.optical_power = "55 W (CO2)"
p.target_pct = 7
check("A2 potenza scelta: vale quella", p.target_power() == 7)
for bad in (0, -3, 150, "x", None):
    p.target_pct = bad
    if p.target_power() != 12:
        check(f"A3 valore strano {bad!r}: torna quella di partenza", False, p.target_power())
        break
else:
    check("A3 valori strani (0, negativi, oltre 100, testo): torna quella di partenza", True)
p.target_pct = 0
for v, att in ((1000, 1000), (50, 100), (99999, 20000), ("x", 1000)):
    p.target_feed = v
    if p.target_speed() != att:
        check(f"A4 velocità {v!r}", False, p.target_speed())
        break
else:
    check("A4 velocità fra 100 e 20 000 mm/min", True)
q = MachineProfile()
q.target_pct, q.target_feed = 9.0, 1800.0
r = MachineProfile.load(q.save())
check("A5 si salva con il profilo e si rilegge", (r.target_pct, r.target_feed) == (9.0, 1800.0))


# ------------------------------------------------------------------ B
def potenze(lines):
    return [float(m) for l in lines for m in re.findall(r"S(-?[\d.]+)", l)]


lin = CAM.disc_lines(10.0, 20.0, 120.0, 1500.0)
check("B1 disco: 4 cerchi, potenza e velocità scelte, mai oltre", lin.count("S0") == 4
      and max(potenze(lin)) == 120.0 and all("F1500" in l for l in lin if l.startswith("G1") and "S120" in l)
      and all("S0" in l for l in lin if l.startswith("G1") and "F1500" not in l), lin[:3])


class FintaScheda(QObject):
    job_finished = Signal(bool, str)

    def __init__(self):
        super().__init__()
        self.connected, self.reboots, self.wco = True, 0, (0.0, 0.0)
        self.last_status = {"state": "Idle"}
        self.jobs = []

    def stream_job(self, lines):
        self.jobs.append(list(lines))
        threading.Timer(0.05, lambda: self.job_finished.emit(True, "")).start()


prof = MachineProfile()
prof.optical_power, prof.s_max, prof.target_pct, prof.target_feed = "55 W (CO2)", 1000.0, 0.0, 1000.0
fs = FintaScheda()
ac = CAM.AutoCam(fs, None, prof)
check("B2 calibrazione: potenza di partenza del CO2 da 55 W (12%), 1000 mm/min", (ac.target_pct, ac.target_feed)
      == (12.0, 1000.0), (ac.target_pct, ac.target_feed))
ac._wait_idle = lambda *a, **k: None
t = threading.Thread(target=ac._burn_disc, args=(100.0, 80.0))
t.start()
end = time.time() + 5
while t.is_alive() and time.time() < end:
    app.processEvents()
    time.sleep(0.01)
job = fs.jobs[-1] if fs.jobs else []
check("B3 disco della calibrazione: S al 12% di $30 (120), mai oltre", job and max(potenze(job)) == 120.0, job[:4])
prof.target_pct, prof.target_feed = 25.0, 3000.0
ac2 = CAM.AutoCam(fs, None, prof)
check("B4 valori scelti nel pannello arrivano alla calibrazione", (ac2.target_pct, ac2.target_feed) == (25.0, 3000.0))
src = open(CAM.__file__, encoding="utf-8").read()
check("B5 nel codice della calibrazione non è rimasto un 40% fisso", "self._s(40)" not in src and "F1000" not in src)

# ------------------------------------------------------------------ C
td = CAM.test_disc_lines(200.0, 800.0)


def modello(lines):
    """Posizione finale, tratti accesi (raggi), modo a fine programma, laser spento alla fine."""
    x = y = 0.0
    rel, s, laser, raggi = False, 0.0, False, []
    for l in lines:
        w = dict(re.findall(r"([A-Z])(-?[\d.]+)", l))
        gs = [float(v) for v in re.findall(r"G(\d+)", l)]
        if 91 in gs:
            rel = True
        if 90 in gs:
            rel = False
        if "M" in w:
            laser = w["M"] in ("3", "4")
        if "S" in w:
            s = float(w["S"])
        if 2 in gs:
            raggi.append(abs(float(w["I"])))
            continue  # cerchio intero: torna dove era
        if "X" in w:
            x = x + float(w["X"]) if rel else float(w["X"])
        if "Y" in w:
            y = y + float(w["Y"]) if rel else float(w["Y"])
    return (x, y), raggi, rel, laser, s


fine, raggi, rel, laser, s = modello(td)
check("C1 disco di prova: in relativo, la testa torna dov'era", math.hypot(*fine) < 1e-9, fine)
check("C2 quattro cerchi da 2 a 0,5 mm", raggi == [2.0, 1.5, 1.0, 0.5], raggi)
check("C3 alla fine laser spento (M5 S0) e di nuovo in assoluto (G90)", not laser and s == 0 and not rel
      and td[-1] == "G90" and td[-2] == "M5 S0")
check("C4 potenza mai oltre quella scelta, spostamenti fra i cerchi a S0", max(potenze(td)) == 200.0
      and all(" S" not in l for l in td if l.startswith("G0")))

# ------------------------------------------------------------------ D
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
cam = w.camera
w.profile.optical_power, w.profile.target_pct, w.profile.target_feed = "40 W (CO2)", 0.0, 1000.0
cam._target_load()
check("D1 caselle nel pannello della camera, con la partenza del laser (40 W → 12%)",
      hasattr(cam, "target_pct") and cam.target_pct.value() == 12 and cam.target_feed.value() == 1000)
cam.target_pct.setValue(8)
cam.target_feed.setValue(2500)
check("D2 cambiate: nel profilo della macchina", (w.profile.target_pct, w.profile.target_feed) == (8.0, 2500.0))
r = MachineProfile.load(os.path.join(os.path.dirname(w.profile.save()), os.path.basename(w.profile.save())))
check("D3 e salvate", (r.target_pct, r.target_feed) == (8.0, 2500.0))
mandati = []
orig_stream = w.ctl.stream_job
w.ctl.stream_job = lambda lines, *a, **k: mandati.append(list(lines))
cam.test_disc()
check("D4 macchina scollegata: niente disco, il pannello lo dice", not mandati and "Connetti" in cam.cal_text.text(),
      cam.cal_text.text())
from freelasercut.grbl import SIM_PORT  # noqa: E402

w.ctl.connect_port(SIM_PORT)
end = time.time() + 15
while time.time() < end and not (w.ctl.connected and w.ctl.last_status.get("state") == "Idle"):
    app.processEvents()
    time.sleep(0.01)
RISPOSTA[0] = QMessageBox.No
cam.test_disc()
check("D5 alla domanda «No»: niente laser", not mandati)
RISPOSTA[0] = QMessageBox.Yes
cam.test_disc()
smax = float(w.profile.s_max)
check("D6 alla domanda «Sì»: un disco al 8% di $30 e 2500 mm/min, dove sta la testa",
      len(mandati) == 1 and max(potenze(mandati[0])) == round(0.08 * smax, 6)
      and all("F2500" in l or "S0 F" in l for l in mandati[0] if l.startswith("G1")) and mandati[0][0].startswith("G91"),
      mandati[:1])
check("D7 il pannello spiega come leggere il segno", "abbassa la potenza" in cam.cal_text.text())
w.ctl._job_active = True
cam.test_disc()
check("D8 con un lavoro in corso: niente disco", len(mandati) == 1 and "ferma" in cam.cal_text.text())
w.ctl._job_active = False
w.ctl.stream_job = orig_stream

# ------------------------------------------------------------------ E guasti voluti
orig = MachineProfile.target_power
MachineProfile.target_power = lambda self: 40.0  # guasto: come prima, 40% per tutti
pp = MachineProfile()
pp.optical_power = "55 W (CO2)"
check("E1 guasto voluto «40% per tutti»: A1 se ne accorge", pp.target_power() != 12)
MachineProfile.target_power = orig
orig_td = CAM.test_disc_lines
CAM.test_disc_lines = lambda s, f: [l for l in orig_td(s, f) if l != "G90"]  # guasto: resta in relativo
check("E2 guasto voluto «resta in G91»: C3 se ne accorge", modello(CAM.test_disc_lines(200.0, 800.0))[2])
CAM.test_disc_lines = orig_td

w.ctl.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
