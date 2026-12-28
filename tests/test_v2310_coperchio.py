# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10, rapporto FLC-20261130-0939-0CB6 (Atomstack Hurricane 55W CO2, camera sul coperchio).

Dal registro della comunicazione: con il coperchio aperto la scheda è nello stato «Door» e dice «[MSG:Check door]»;
all'accensione del laser (Contorno col puntino) manda «ALARM:13» e «ALARM:Door Open» e si riavvia. FreeLaserCut
scriveva «Allarme 13: Allarme sconosciuto» e «Allarme 0: Allarme sconosciuto».
(A) testo degli allarmi; (B) le righe vere del registro passate al controllo; (C) calibrazione e disco di prova
con il coperchio aperto: si ferma prima e lo spiega; (D) guasto voluto.
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
AVVISI = []
QMessageBox.warning = staticmethod(lambda *a, **k: AVVISI.append(a[2] if len(a) > 2 else "") or QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
from freelasercut import grbl_codes as G  # noqa: E402
from freelasercut.grbl import GrblController  # noqa: E402

# ------------------------------------------------------------------ A
check("A1 ALARM:Door Open → coperchio aperto", G.alarm_text("ALARM:Door Open") == G.DOOR_ALARM)
check("A2 ALARM:13 con il coperchio visto aperto → coperchio aperto", G.alarm_text("ALARM:13", True) == G.DOOR_ALARM)
check("A3 ALARM:13 senza coperchio (grblHAL: altro significato) → sconosciuto",
      G.alarm_text("ALARM:13", False) == "Allarme sconosciuto")
check("A4 gli allarmi di GRBL restano i loro", G.alarm_text("ALARM:1") == G.ALARMS[1]
      and G.alarm_text("ALARM:9", True) == G.ALARMS[9])
check("A5 riga strana: sconosciuto", G.alarm_text("ALARM") == "Allarme sconosciuto")

# ------------------------------------------------------------------ B
c = GrblController()
allarmi = []
c.alarm_raised.connect(lambda code, t: allarmi.append((code, t)))
c.last_status = {"state": "Door"}
for line in ("[MSG:Check door]", "ALARM:13", "ALARM:Door Open"):
    c._handle(line)
check("B1 righe vere del rapporto: due allarmi, tutti e due «coperchio aperto»",
      [t for _, t in allarmi] == [G.DOOR_ALARM, G.DOOR_ALARM], allarmi)
c2 = GrblController()
al2 = []
c2.alarm_raised.connect(lambda code, t: al2.append(t))
c2.last_status = {"state": "Idle"}
c2._handle("ALARM:13")
check("B2 ALARM:13 senza nessun segno di coperchio: resta sconosciuto", al2 == ["Allarme sconosciuto"], al2)
c3 = GrblController()
al3 = []
c3.alarm_raised.connect(lambda code, t: al3.append(t))
c3.last_status = {"state": "Idle"}
c3._handle("[MSG:Check door]")
c3._handle("ALARM:13")
check("B3 anche solo il messaggio della scheda basta", al3 == [G.DOOR_ALARM], al3)

# ------------------------------------------------------------------ C
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
cam = w.camera
import time  # noqa: E402

from freelasercut.grbl import SIM_PORT  # noqa: E402

w.ctl.connect_port(SIM_PORT)
end = time.time() + 15
while time.time() < end and not (w.ctl.connected and w.ctl.last_status.get("state") == "Idle"):
    app.processEvents()
    time.sleep(0.01)
w.ctl.homed = True
w.ctl.last_status = {"state": "Door"}  # come la Hurricane con il coperchio aperto (niente eventi fino alle prove)
cam.src = object()
cam._cal_missing = lambda: ""
partiti = []
cam._start_autocam = lambda m: partiti.append(m)
cam.calibrate()
check("C1 calibrazione con il coperchio aperto: non parte e lo spiega", not partiti and AVVISI
      and "coperchio" in AVVISI[-1], AVVISI[-1:])
mandati = []
w.ctl.stream_job = lambda lines, *a, **k: mandati.append(lines)
cam.test_disc()
check("C2 disco di prova con il coperchio aperto: niente laser, lo dice", not mandati and "coperchio" in cam.cal_text.text(),
      cam.cal_text.text())

w.ctl.disconnect_port()

# ------------------------------------------------------------------ D guasto voluto
orig = G.alarm_text
G.alarm_text = lambda line, door_seen=False, fw="": G.ALARMS.get(13, "Allarme sconosciuto")
check("D1 guasto voluto «come prima»: A1 se ne accorge", G.alarm_text("ALARM:Door Open") != G.DOOR_ALARM)
G.alarm_text = orig

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
