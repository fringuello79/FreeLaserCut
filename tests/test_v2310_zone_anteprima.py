# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Ale, 30/11 18:30: «la traiettoria di anteprima […] deve essere implementata»): l'anteprima del
lavoro mostra il percorso vero della testa con le zone vietate: i giri intorno (viola, con le frecce) e le alzate
(azzurro a puntini, ⇧ ⇩). Le strade dell'anteprima sono le stesse che partono verso la scheda.
Uso: python tests/test_v2310_zone_anteprima.py [classica|banco]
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


from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
RISP = [QMessageBox.No]
QMessageBox.question = staticmethod(lambda *a, **k: RISP[0])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: QMessageBox.Yes

from freelasercut.core import zona as Z  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import zone_ui  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.1):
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


def entra(strade_bed, poly_bed):
    """Qualche tratto delle strade (mm sul piano) entra nel poligono?"""
    for _k, pts in strade_bed:
        for a, b in zip(pts, pts[1:]):
            if Z.taglia(poly_bed, a, b):
                return True
    return False


def viola(img):
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QColor(img.pixel(x, y))
            if c.blue() > 170 and c.red() < 140 and 50 < c.green() < 110:
                n += 1
    return n


w = MainWindow()
w.resize(1200, 800)
w.show()
spin(0.3)
c, cv, p = w.ctl, w.canvas, w.profile
p.homing = True
bx, by = float(p.bed_x), float(p.bed_y)
cx, cy = bx / 2, by / 2
# zona della macchina al centro del piano (piano non ruotato: telaio = piano)
p.zones = [{"forma": "rett", "x": cx - 15, "y": cy - 15, "w": 30, "h": 30, "nome": "perno"}]
w._zg_cache = None
zpoly_bed = [p.frame_to_plane(x, y) for x, y in Z.vietata_nel_telaio(p.zones[0], p.head_box)]
m = lambda x, y: p.to_machine(x, y)  # noqa: E731
a, b = m(cx - 60, cy), m(cx + 60, cy)
job = ["G90 G21", "M5 S0", f"G53 G0 X{a[0]:.3f} Y{a[1]:.3f}", "M3 S0",
       f"G53 G1 X{a[0] + 2:.3f} Y{a[1]:.3f} S300 F3000", "M5 S0", f"G53 G0 X{b[0]:.3f} Y{b[1]:.3f}", "M3 S0",
       f"G53 G1 X{b[0] + 2:.3f} Y{b[1]:.3f} S300 F3000", "M5 S0"]

# ------------------------------------------------------------------ senza scheda
n = zone_ui.anteprima(w, job)
check("A1 senza scheda, lavoro assoluto: l'anteprima trova il giro intorno alla zona", n == 1 and len(cv.zone_path) == 1
      and cv.zone_path[0][0] == "giro", (n, cv.zone_path))
check("A2 il giro, sul piano, non entra nella zona (con l'ingombro della testa)", not entra(cv.zone_path, zpoly_bed))
pts = cv.zone_path[0][1]
check("A3 parte dal punto di prima e arriva al punto dopo (mm sul piano)",
      abs(pts[0][0] - (cx - 58)) < 0.01 and abs(pts[-1][0] - (cx + 60)) < 0.01 and abs(pts[-1][1] - cy) < 0.01, pts)
cv.set_job_overlay(True)
cv.fit_view() if hasattr(cv, "fit_view") else None
spin(0.2)
img = cv.viewport().grab().toImage()
nv = viola(img)
check("A4 sul piano si vede (tratto viola)", nv > 20, nv)
check("A5 lavoro dalla testa senza scheda: nessuna strada (non si sa da dove parte)",
      zone_ui.anteprima(w, job, assoluto=False) is None and cv.zone_path == [])
ok_job = ["G90 G21", "M5 S0", f"G53 G0 X{a[0]:.3f} Y{a[1] + 60:.3f}", "M3 S300",
          f"G53 G1 X{a[0] + 5:.3f} Y{a[1] + 60:.3f} F3000", "M5 S0"]
check("A6 lavoro che non passa dalla zona: nessuna strada", zone_ui.anteprima(w, ok_job) == 0 and cv.zone_path == [])
bad_job = ["G90 G21", f"G53 G0 X{a[0]:.3f} Y{a[1]:.3f}", "M3 S300", f"G53 G1 X{b[0]:.3f} Y{b[1]:.3f} F3000", "M5"]
check("A7 lavoro che inciderebbe nella zona (verrà rifiutato): nessuna strada disegnata",
      zone_ui.anteprima(w, bad_job) is None and cv.zone_path == [])
p.zones = []
w._zg_cache = None
check("A8 senza zone: niente", zone_ui.anteprima(w, job) is None and cv.zone_path == [])
p.zones = [{"forma": "rett", "x": cx - 15, "y": cy - 15, "w": 30, "h": 30, "nome": "perno"}]
w._zg_cache = None

# ------------------------------------------------------------------ G-code da file
path = os.path.join(TMP, "giro.gcode")
with open(path, "w") as fh:
    fh.write("\n".join(job) + "\n")
w.run_gcode_file(path)
check("B1 G-code da file: l'anteprima mostra il giro", len(cv.zone_path) == 1, cv.zone_path)
cv.clear_preview()
check("B2 tolta l'anteprima, sparisce anche il giro", cv.zone_path == [])

# ------------------------------------------------------------------ con la scheda simulata: le strade vere
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None)
RISP[0] = QMessageBox.Yes  # conferma dell'homing con le zone attive
c.home()
until(lambda: c.homed_once and c.homed and c.last_status.get("state") == "Idle", 30)
zone_ui.anteprima(w, job)
prima = [list(s[1]) for s in cv.zone_path]
mandate = []
c.zone_path.connect(mandate.append)
alla_partenza = []  # 0.23.12: a lavoro finito il piano si libera, le strade si guardano quando partono
c.zone_path.connect(lambda *_: alla_partenza.append(len(cv.zone_path)))
fin = []
c.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
c.stream_job(job)
until(lambda: fin, 60)
check("C1 il lavoro con la scheda finisce", fin and fin[-1][0], fin)
vere = [[p.to_bed(x, y) for x, y in pts] for _k, pts in mandate[-1]] if mandate else None
check("C2 le strade dell'anteprima sono quelle partite verso la scheda (stessi punti)",
      vere is not None and len(vere) == len(prima) == 1 and len(vere[0]) == len(prima[0])
      and all(abs(u[0] - v[0]) < 1e-6 and abs(u[1] - v[1]) < 1e-6 for u, v in zip(vere[0][1:], prima[0][1:])),
      (prima, vere))
check("C3 quando il lavoro parte il piano mostra le strade vere", alla_partenza and alla_partenza[-1] == 1, alla_partenza)

# ------------------------------------------------------------------ guasti voluti
vero = cv.set_zone_path
cv.set_zone_path = lambda s: None  # guasto: le strade non arrivano al piano
cv.zone_path = []
zone_ui.anteprima(w, job)
check("D1 guasto voluto «strade non disegnate»: A1 se ne accorgerebbe", cv.zone_path == [])
cv.set_zone_path = vero
vero_bed = p.to_bed
p.to_bed = lambda x, y: (x, -y)  # guasto: Y rovesciato nella conversione
zone_ui.anteprima(w, job)
check("D2 guasto voluto «Y rovesciato»: A3 se ne accorgerebbe", not cv.zone_path
      or abs(cv.zone_path[0][1][-1][1] - cy) > 1, cv.zone_path)
p.to_bed = vero_bed

c.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
