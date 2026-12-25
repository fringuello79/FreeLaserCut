# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0 (#47, JP): calibrare la telecamera su una macchina senza homing.

A la scheda rifiuta $H (error:5): si riconosce, il profilo lo ricorda, chi ha l'homing non cambia; B camera del piano e
della testa: niente $H, spiegazione e conferma; No = non parte; C giro di prova: a passi crescenti, piano, laser spento,
dentro l'area, da ogni angolo; D ferma, allarme e scheda riavviata durante il giro; X guasti voluti.
Uso: python tests/test_v240_senza_homing.py [banco]
"""
import os
import re
import sys
import tempfile
import threading
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
chieste = []
QMessageBox.question = staticmethod(lambda *a, **k: (chieste.append(a[2]), QMessageBox.Yes)[1])
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from _uscita import esci  # noqa: E402
import freelasercut.camera_panel as CP  # noqa: E402
from freelasercut import camera, sim  # noqa: E402
from freelasercut import head_camera as hc  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import area_gate, zero_mano  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

area_gate.ANSWER = "keep"
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


def finche(fn, t=30):
    t0 = time.time()
    while time.time() - t0 < t and not fn():
        app.processEvents()
        time.sleep(0.005)
    return bool(fn())


schede = []


def prepara(s):
    s.no_home = SENZA
    s.speedup = 10.0
    if SENZA:
        s.settings.pop(22, None)  # FluidNC: $$ non dice se l'homing c'è
    schede.append(s)


sim.SimSerial.preset = prepara
SENZA = False
w = MainWindow()
w.show()
righe = []
w.ctl.line_sent.connect(lambda l: righe.append(l))


def collega():
    w.ctl.connect_port(SIM_PORT)
    return finche(lambda: w.ctl.connected and w.ctl.board_settings and w.canvas.head_pos() is not None)


# ---------------------------------------------------------------- A
check("A simulatore con l'homing collegato", collega())
check("A con i finecorsa: niente 0 a mano", not zero_mano.senza_homing(w))
w.ctl.home()
check("A con i finecorsa l'homing si fa come prima", finche(lambda: w.ctl.homed) and not w.ctl.no_homing)
w.ctl.disconnect_port()
finche(lambda: not w.ctl.connected)
SENZA = True
check("A simulatore senza finecorsa collegato", collega())
check("A prima di provare il profilo crede che l'homing ci sia ($22 non detto)", w.profile.homing)
w.ctl.home()
check("A la scheda rifiuta $H: riconosciuto, niente posizione inventata", finche(lambda: w.ctl.no_homing)
      and not w.ctl.homed and finche(lambda: not w.profile.homing, 3))
check("A la macchina è senza homing", zero_mano.senza_homing(w))
p = MachineProfile.from_machine({130: "300", 131: "200"}, [], base=MachineProfile(homing=False))
check("A alla lettura dopo, senza $22, il profilo resta senza homing", p.homing is False)
check("A senza $22 un profilo nuovo resta con l'homing", MachineProfile.from_machine({130: "300"}, []).homing is True)
check("A se la scheda dichiara $22=1 l'homing torna", MachineProfile.from_machine({22: "1"}, [], base=p).homing is True)

# ---------------------------------------------------------------- B
partite = []


class Finta:
    zero_a_mano = False

    def __init__(self, *a, **k):
        sig = types.SimpleNamespace(connect=lambda *_a: None)
        self.progress = self.detected = self.need_user = self.photo_ready = self.finished = sig
        self.method = k.get("method")

    def start(self):
        partite.append((self.method, self.zero_a_mano))

    def cancel(self):
        pass


cp = w.camera
cp.src = types.SimpleNamespace(size=(1920, 1080), black=False, index=0, name="prova", stop=lambda: None, close=lambda: None,
                               get=lambda *a, **k: None, frames=lambda *a, **k: [])
cp._camera_del_piano_ok = lambda: True
vera = CP.AutoCam
CP.AutoCam = Finta


def prova(risposta, fn):
    zero_mano.ANSWER = risposta
    partite.clear()
    righe.clear()
    chieste.clear()
    fn()
    finche(lambda: False, 0.2)
    r = list(partite)
    cp.autocam = None
    for b in (cp.btn_cal, cp.btn_manual, cp.method, cp.combo):
        b.setEnabled(True)
    return r


r = prova(False, cp.calibrate)
check("B risposta Annulla: non parte e nessun $H", not r and not [x for x in righe if "$H" in x], (r, righe))
r = prova(True, cp.calibrate)
check("B confermato: parte con lo 0 a mano, senza $H", len(r) == 1 and r[0][1] is True and not [x for x in righe if "$H" in x],
      (r, righe))
r = prova(True, cp.manual_points)
check("B anche la foto dei dischi già incisi", r == [("photo", True)], r)
t = zero_mano.testo(w)
check("B il testo dice angolo, area e dove crede che sia la testa", "angolo dello 0" in t and "450 × 440" in t
      and "X 0, Y 0" in t, t)
zero_mano.ANSWER = None
check("B senza finestre e senza risposta: non si parte", not zero_mano.conferma(None, w, "x"))
hp = w.canvas.head_pos
w.canvas.head_pos = lambda: None
zero_mano.ANSWER = True
check("B posizione della testa sconosciuta: non si parte", not zero_mano.conferma(None, w, "x"))
w.canvas.head_pos = hp
# profilo che crede ancora all'homing: $H rifiutato, poi si riparte da sola con lo 0 a mano
w.profile.homing = True
w.ctl.no_homing = False
zero_mano.ANSWER = True
partite.clear()
righe.clear()
cp.calibrate()
check("B homing proposto e rifiutato dalla scheda: la calibrazione riparte con lo 0 a mano", finche(lambda: partite, 5)
      and partite[0][1] is True and len([x for x in righe if "$H" in x]) == 1, (partite, righe))
cp.autocam = None
CP.AutoCam = vera
for b in (cp.btn_cal, cp.btn_manual, cp.method, cp.combo):
    b.setEnabled(True)
testa = cp.head
if testa is not None:
    righe.clear()
    zero_mano.ANSWER = False
    r = testa.calibrate(ask=True)
    check("B camera della testa: Annulla = non parte, nessun $H", r is None and not [x for x in righe if "$H" in x], righe)

# ---------------------------------------------------------------- C
s = schede[-1]


class Prova(camera.AutoCam):
    def _calibrate(self):
        self.arrivata = True
        return None, "fine"


def giro(prof, attesa=60, durante=None):
    ac = Prova(w.ctl, cp.src, prof, method="target")
    ac.zero_a_mano = True
    ac.arrivata = False
    esiti = []
    ac.finished.connect(lambda m, t: esiti.append((m, t)))
    righe.clear()
    th = threading.Thread(target=ac._run, daemon=True)
    ac._t_start = time.time()
    th.start()
    if durante:
        durante(ac)
    finche(lambda: esiti, attesa)
    th.join(5)
    return ac, esiti


JOG = re.compile(r"\$J=G53 G21 X(-?[\d.]+) Y(-?[\d.]+) F(\d+)")
for corner in ("fl", "br"):
    prof = MachineProfile(homing=False, origin_corner=corner)
    prof.invert_x, prof.invert_y = prof.corner_inversion(corner, None)
    ac, es = giro(prof)
    passi = [tuple(float(v) for v in JOG.match(x).groups()) for x in righe if JOG.match(x)]
    dist = [(x * x + y * y) ** 0.5 for x, y, _f in passi]
    check(f"C 0 {corner}: quattro passi sempre più lontani dallo 0 della macchina", len(passi) == 4
          and all(a < b for a, b in zip(dist, dist[1:])) and dist[0] < 90, passi)
    check(f"C 0 {corner}: piano (F1500) e dentro l'area", all(f == 1500 for *_x, f in passi)
          and all(0 <= x <= 450 and 0 <= y <= 440 for x, y, _f in passi), passi)
    acc = [x for x in righe if re.search(r"M3|M4|S[1-9]|G1\b", x)]
    check(f"C 0 {corner}: mai il laser", not acc, acc)
    check(f"C 0 {corner}: poi la calibrazione parte, a velocità ridotta", ac.arrivata and ac.feed == 2500, (ac.arrivata, es))
check("C con l'homing niente giro di prova", not camera.AutoCam.zero_a_mano)

# ---------------------------------------------------------------- D
s.speedup = 1.0
w.ctl.goto_machine(0, 0, 6000)
finche(lambda: max(abs(s.pos[0]), abs(s.pos[1])) < 0.01, 60)


def ferma(ac):
    finche(lambda: s.pos[0] > 15, 20)
    ac.cancel()


ac, es = giro(MachineProfile(homing=False), 20, ferma)
finche(lambda: False, 0.8)
fermo = list(s.pos)
finche(lambda: False, 0.5)
check("D «Ferma» durante il giro: la testa si ferma subito, prima della fine del passo", es and not ac.arrivata
      and s.pos == fermo and s.pos[0] < 44.0, (fermo, s.pos, es))
s.speedup = 10.0


def allarme(ac):
    finche(lambda: s.pos[0] > 60, 20)
    s._emit("ALARM:1\r\n")
    s.state = "Alarm"


ac, es = giro(MachineProfile(homing=False), 20, allarme)
check("D finecorsa toccato durante il giro: si ferma e lo dice, la calibrazione non parte", es and es[0][0] is None
      and not ac.arrivata, es)

# finecorsa aggiunti dopo: se un homing riesce, il profilo torna a sapere che l'homing c'è
if SENZA:
    s.no_home = False
    s.state = "Idle"
    w.profile.homing = False
    w.ctl.no_homing = True
    w.ctl.home()
    check("D homing riuscito su un profilo «senza homing»: il profilo torna con l'homing",
          finche(lambda: w.ctl.homed, 15) and finche(lambda: w.profile.homing and not w.ctl.no_homing, 3),
          (w.ctl.homed, w.profile.homing, w.ctl.no_homing))
    s.no_home = True
    w.ctl.homed = False
    w.profile.homing = False

# ---------------------------------------------------------------- X
vecchia = zero_mano.senza_homing
zero_mano.senza_homing = lambda win: False
s.state = "Idle"
finche(lambda: w.ctl.last_status.get("state") == "Idle", 5)
w.ctl.no_homing = False
righe.clear()
CP.AutoCam = Finta
partite.clear()
cp.calibrate()
subito = list(partite)
cp._cal_after_home = False
CP.AutoCam = vera
zero_mano.senza_homing = vecchia
finche(lambda: False, 0.3)
check("X guasto voluto: senza il controllo si torna a chiedere $H", not subito and [x for x in righe if "$H" in x], righe)
passi = camera.AutoCam.PASSI_PROVA
check("X il primo passo è corto (10 % del piano)", passi[0] <= 0.1 and passi[-1] == 1.0 and list(passi) == sorted(passi))

print(f"{sum(results)}/{len(results)} superati")
sim.SimSerial.preset = None
cp.src = None
w.editor.dirty = False
w.ctl.disconnect_port()
esci(0 if all(results) else 1)
