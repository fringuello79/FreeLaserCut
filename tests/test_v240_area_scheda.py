# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.24.0 (Roberto C., Creality Falcon A1 10 W, rapporti del 20/12): il profilo diceva 400 × 415 mm, la scheda
$130=381 e $131=305 con i limiti software spenti. Calibrazione e parcheggio mandavano la testa a Y 400 e Y 405: batteva
sul fondo (sempre a X 58,9 Y 308,7) e la scheda si riavviava. Il controllo guardava solo la targa del modello scelto.

A  conto (profile.board_excess): tolleranza, assi, piano ruotato, valori assenti o non credibili, K40, galvo, conferma;
B  Contorno, Avvio, «Vai qui», parcheggio, ripresa e «Parti da qui»: non si muove niente finché non si sceglie;
C  «Usa le misure della scheda»: area corretta, resta anche dopo una rilettura di «$$»; ripresa da ripreparare;
D  «Tengo la mia area»: non si richiede, resta dopo «$$» e dopo aver salvato e riaperto il profilo; si richiede se la scheda
   dice un altro valore;
E  frecce: mai oltre la corsa dichiarata finché non c'è una scelta;
F  avviso al collegamento;
G  coperchio: door_state=0 ferma, door_state=1 lascia passare, collegamento nuovo = non si sa;
H  messaggio dopo un riavvio in calibrazione: l'area se è lei la causa, altrimenti il cavo come prima;
I  stato della scheda arrivato a metà («Ov:100»): nessun errore nella finestra;
X  guasti voluti.
La porta del simulatore viene rinominata: così vale come una scheda vera.
Uso: python tests/test_v240_area_scheda.py [banco]
"""
import os
import re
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
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
detti = []
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])


def _exec(self):
    for b in self.buttons():
        if self.buttonRole(b) == QMessageBox.AcceptRole:
            b.click()
            break
    return 0


QMessageBox.exec = _exec

from freelasercut import camera as CAM  # noqa: E402
from freelasercut import grbl as G  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT, parse_status  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import area_gate as AG  # noqa: E402
from freelasercut.ui import jogpad  # noqa: E402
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
        time.sleep(0.005)


def until(cond, t=10.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        spin(0.02)
    return cond()


def profilo(tx=400.0, ty=415.0, **k):
    return MachineProfile(name="Falcon sbagliato", model="Creality Falcon 10W", bed_x=tx, bed_y=ty, homing=True,
                          negative_space=False, origin_corner="fl", tested_x=True, tested_y=True, **k)


# ------------------------------------------------------------------ A il conto
print("--- A. conto")
A1 = (381.0, 305.0)
check("A1 il caso di Roberto", profilo().board_excess(A1) == ((400.0, 415.0), A1))
check("A2 la targa del modello scelto non se ne accorge", profilo().area_excess() is None)
for tx, ty, atteso in ((381, 305, False), (386, 310, False), (386.1, 305, True), (381, 310.1, True), (300, 200, False),
                       (300, 415, True)):
    check(f"A3 profilo {tx} × {ty}: {'chiede' if atteso else 'passa'}", bool(profilo(tx, ty).board_excess(A1)) == atteso)
p = profilo()
p.set_view_rot(1)
check("A4 piano ruotato di 90°: si confrontano le corse della macchina", p.board_excess(A1) == ((400.0, 415.0), A1), p.travel())
check("A5 scheda che non dice niente", profilo().board_excess(None) is None)
check("A6 K40 e galvo: mai", profilo(k40_board="M2").board_excess(A1) is None and profilo(galvo=True).board_excess(A1) is None)
check("A7 confermata per questi quattro numeri", profilo(area_kept_board=[400, 415, 381, 305]).board_excess(A1) is None)
check("A8 …se cambia uno dei quattro si richiede", profilo(area_kept_board=[400, 415, 381, 300]).board_excess(A1) is not None
      and profilo(tx=410, area_kept_board=[400, 415, 381, 305]).board_excess(A1) is not None)
check("A9 conferma rovinata nel file: si richiede, senza errori", profilo(area_kept_board=["x", None]).board_excess(A1) is not None
      and profilo(area_kept_board=["x", 1, 2, 3]).board_excess(A1) is not None)

# ------------------------------------------------------------------ finestra e scheda
w = MainWindow()
w.resize(1500, 950)
w.show()
spin(0.3)
ctl = w.ctl
w.laser.verify_first.setChecked(False)
lavori, mandate = [], []
orig_run = w._run
w._run = lambda lines, *a, **k: lavori.append(len(lines))
ctl.line_sent.connect(mandate.append)


def collega(prof, corse=A1, limiti="0"):
    if ctl.connected:
        ctl.disconnect_port()
        spin(0.2)
    AG.ANSWER = AG.LID_ANSWER = None
    w.set_active_profile(prof)
    w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
    w.toggle_connection(quiet=True)
    until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
    ctl.port = "COM_PROVA"
    ctl.sim.speedup = 50
    ctl.sim.settings[130], ctl.sim.settings[131], ctl.sim.settings[20] = f"{corse[0]:.3f}", f"{corse[1]:.3f}", limiti
    ctl.home()
    until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20)
    rileggi()
    # Roberto: il modello sbagliato scelto a collegamento fatto, dopo la lettura di «$$»
    w.set_active_profile(prof)
    spin(1.5)  # la rilettura di «$$» dopo il cambio di profilo
    until(lambda: not ctl.busy, 3)
    prof.set_travel(*w._voluta)
    w.on_profile(prof)
    pulisci()


def rileggi():
    got = []
    f = lambda d: got.append(d)  # noqa: E731
    ctl.settings_ready.connect(f)
    ctl.request_settings()
    until(lambda: got, 6)
    ctl.settings_ready.disconnect(f)
    spin(0.1)


def pulisci():
    until(lambda: not ctl.busy and ctl.last_status.get("state") == "Idle", 5)
    mandate.clear()
    lavori.clear()
    detti.clear()


def mosse():
    spin(0.25)
    return [m for m in mandate if re.search(r"[XY]-?\d", m)]


w._voluta = (400.0, 415.0)
collega(profilo())
check("0 la scheda dichiara 381 × 305, il profilo dice 400 × 415", ctl.board_travel() == A1
      and w.profile.travel() == (400.0, 415.0), (ctl.board_travel(), w.profile.travel()))
r = RectShape(40, 30)
r.x, r.y = 100, 100
w.editor.add([r])
spin(0.1)

# ------------------------------------------------------------------ B niente parte
print("--- B. niente si muove senza una scelta")
w.profile.park_after_home = "bl"


def riga_di_mezzo():
    j = w.build_job()
    return j, len(j.lines) // 2


strade = {
    "Contorno": lambda: w.frame_job("box"),
    "Avvio": lambda: w.start_job(),
    "Vai qui": lambda: w.goto_bed(200, 410),
    "parcheggio dopo l'homing": lambda: w._park_after_home(),
    "Parti da qui": lambda: w.start_from_line(*riga_di_mezzo()),
}
for nome, fn in strade.items():
    pulisci()
    fn()
    check(f"B1 {nome}: niente parte", not mosse() and not lavori, (mandate, lavori))
job = w.build_job()
w._interrupted, w._interrupted_plate = (list(job.lines), len(job.lines) // 2), None
pulisci()
w.resume_job()
check("B2 ripresa di un lavoro: niente parte, e resta da riprendere", not mosse() and not lavori and w._interrupted)

# ------------------------------------------------------------------ E frecce
print("--- E. frecce")
box = jogpad.reach_box(ctl, w.profile)
check("E1 le frecce si fermano alla corsa della scheda anche con i limiti software spenti",
      abs(box[2] - 381) < 0.01 and abs(box[3] - 305) < 0.01, box)

# ------------------------------------------------------------------ C usa le misure della scheda
print("--- C. usa le misure della scheda")
AG.ANSWER = "use"
pulisci()
w.resume_job()
check("C1 ripresa: area corretta ma il lavoro vecchio non riparte da solo, e si dice perché", not lavori
      and w.profile.travel() == A1 and any("preparato" in d for d in detti), (lavori, w.profile.travel(), detti))
w._interrupted = None
AG.ANSWER = None
check("C2 il piano disegnato è quello nuovo", (w.canvas.bed_x, w.canvas.bed_y) == A1)
pulisci()
w.frame_job("box")
check("C3 ora il Contorno parte", mosse())
pulisci()
w._park_after_home()
ys = [float(m.group(1)) for x in mosse() for m in [re.search(r"Y(-?[\d.]+)", x)] if m]
check("C4 il parcheggio resta dentro la corsa (prima: Y 405)", ys and max(ys) <= 305, ys)
rileggi()
check("C5 dopo una rilettura di «$$» l'area è ancora quella", w.profile.travel() == A1, w.profile.travel())
pulisci()
w.start_job()
check("C6 l'Avvio parte", len(lavori) == 1)

# ------------------------------------------------------------------ D tengo la mia
print("--- D. tengo la mia area")
collega(profilo())
AG.ANSWER = "keep"
pulisci()
w.frame_job("box")
check("D1 «Tengo la mia area»: il Contorno parte", mosse() and w.profile.travel() == (400.0, 415.0))
AG.ANSWER = None
pulisci()
w.frame_job("box")
check("D2 la seconda volta non chiede più", mosse())
rileggi()
check("D3 la rilettura di «$$» non rimette l'area della scheda", w.profile.travel() == (400.0, 415.0), w.profile.travel())
q = MachineProfile.load(w.profile.save())
check("D4 salvato e riaperto: confermata ancora", q.board_excess(A1) is None and q.travel() == (400.0, 415.0))
ctl.sim.settings[131] = "300.000"
rileggi()
w.profile.set_travel(400, 415)
pulisci()
w.frame_job("box")
check("D5 la scheda dichiara un altro valore: si richiede", not mosse())
vecchio = profilo().file_dict()
vecchio.pop("area_kept_board")
import json  # noqa: E402

fp = os.path.join(tempfile.mkdtemp(), "vecchio.json")
json.dump(vecchio, open(fp, "w"))
check("D6 profilo salvato da una versione vecchia: si carica e chiede", MachineProfile.load(fp).board_excess(A1) is not None)
w._voluta = A1
collega(profilo(*A1))
pulisci()
w.frame_job("box")
check("D7 profilo giusto: nessuna domanda, tutto come prima", mosse())

# ------------------------------------------------------------------ F avviso al collegamento
print("--- F. avviso al collegamento")
w._voluta = (400.0, 415.0)
collega(profilo())
w.banner.hide()
w._check_board_travel()
check("F1 l'avviso dice le due misure", w.banner.isVisible() and "381" in w.banner_text.text() and "415" in w.banner_text.text(),
      w.banner_text.text())
w.use_board_travel(*A1)
check("F2 «Usa le misure della macchina» le applica e chiude l'avviso", w.profile.travel() == A1 and not w.banner.isVisible())
w._check_board_travel()
check("F3 a posto: nessun avviso", not w.banner.isVisible())

# ------------------------------------------------------------------ G coperchio
print("--- G. coperchio")
check("G1 la scheda non ne parla: si parte", ctl.lid_open is None)
ctl.sim._emit("door_state=0\r\n")
until(lambda: ctl.lid_open, 2)
for nome, fn in strade.items():
    pulisci()
    fn()
    check(f"G2 coperchio aperto, {nome}: niente parte", not mosse() and not lavori, (mandate, lavori))
check("G3 anche le calibrazioni", not AG.check(w, w, "prova"))
AG.LID_ANSWER = True
check("G4 «È chiuso, continua»", AG.ready(w, w))
AG.LID_ANSWER = None
ctl.sim._emit("door_state=1\r\n")
until(lambda: ctl.lid_open is False, 2)
pulisci()
w.frame_job("box")
check("G5 richiuso: si parte", mosse())
ctl.sim._emit("door_state=0\r\n")
until(lambda: ctl.lid_open, 2)
w._voluta = A1
collega(profilo(*A1))
check("G6 collegamento nuovo: non si sa", ctl.lid_open is None)

# ------------------------------------------------------------------ H riavvio in calibrazione
print("--- H. messaggio")
check("H1 profilo più grande della scheda: si parla dell'area", "381" in str(CAM.BoardRebooted(profilo(), A1))
      and "cavo" not in str(CAM.BoardRebooted(profilo(), A1)))
check("H2 profilo giusto o scheda che non dice: il cavo, come prima", "cavo" in str(CAM.BoardRebooted(profilo(*A1), A1))
      and "cavo" in str(CAM.BoardRebooted(profilo(), None)) and "cavo" in str(CAM.BoardRebooted()))

# ------------------------------------------------------------------ I stato a metà
print("--- I. stato a metà")
st = parse_status("<Idle|MPos:1.000,2.000,0.000|FS:0,0|Ov:100>", [0, 0, 0])
check("I1 «Ov:100» non si usa", "ov" not in st and st["MPos"][:2] == [1.0, 2.0])
w.laser._status(st)
check("I2 stato intero come prima", parse_status("<Idle|MPos:1,2,0|Ov:100,100,90>", [0, 0, 0])["ov"] == [100, 100, 90])

# ------------------------------------------------------------------ X guasti voluti
print("--- X. guasti voluti")
w._voluta = (400.0, 415.0)
collega(profilo())
vero = MachineProfile.board_excess
MachineProfile.board_excess = lambda self, board, tol=None: None
w.profile.park_after_home = "bl"
pulisci()
w._park_after_home()
ys = [float(m.group(1)) for x in mosse() for m in [re.search(r"Y(-?[\d.]+)", x)] if m]
check("X1 guasto (senza confronto con la scheda): il parcheggio va oltre la corsa, B1 e C4 se ne accorgono",
      ys and max(ys) > 305, ys)
MachineProfile.board_excess = vero
vera = G.GrblController.board_travel
G.GrblController.board_travel = G.GrblController.soft_limits
pulisci()
w.frame_job("box")
check("X2 guasto (corsa solo con i limiti software accesi, com'era): B1 se ne accorge", mosse())
G.GrblController.board_travel = vera

ctl.disconnect_port()
print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
