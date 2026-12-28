# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.1: rapporti dal 24 al 27/12 e punti rimasti dal controllo finale della 0.25.0.

A telecamera letta a bassa risoluzione anche se ne ha una piena (EF96, EF6B, 0649); B allarmi ed errori di grblHAL e
FluidNC; C permesso della macchina in memoria e disegno fermo mentre è aperta la domanda del Contorno; D puntatore
rosso; E forme doppie prima dell'avvio (4A91); F Forbici con Ctrl (058A); G catalogo; H novità con un augurio in cima;
I segno del kerf; L foto grandi, ordine dei piani dai comandi, novità in polacco; X guasti voluti.
Uso: python tests/test_v251_rapporti.py [banco]
"""
import json
import math
import os
import re
import sys
import tempfile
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
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from _uscita import esci  # noqa: E402
from freelasercut import admin, camera, grbl, grbl_codes as gc, machines, novita, remote  # noqa: E402
from freelasercut.core import geom, ops  # noqa: E402
from freelasercut.core.document import EllipseShape, PathShape, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import puntatore_ui as PU  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK   " if cond else "KO   ") + name + (f"  → {info}" if info != "" and not cond else ""))


def pompa(s=0.1):
    t = time.time() + s
    while time.time() < t:
        app.processEvents()
        time.sleep(0.005)


def finche(cond, s=20.0):
    t = time.time() + s
    while time.time() < t:
        if cond():
            return True
        pompa(0.03)
    return bool(cond())


# ================================================================ A  risoluzione della telecamera
# che cosa dà ogni camera, modo per modo: misura, "nera", None = non si apre (dai registri dei rapporti)
CAMERE = {
    0: {"dshow": None, "msmf": (640, 480), "msmf-1080": (1920, 1080), "dshow-mjpg": None, "dshow-nativa": None},  # EF96
    1: {"dshow": "nera", "msmf": "nera", "msmf-1080": (1920, 1080), "dshow-mjpg": "nera", "dshow-nativa": (640, 480)},
    2: {m: (640, 480) for m in ("dshow", "msmf", "msmf-1080", "dshow-mjpg", "dshow-nativa")},  # 640 × 480 davvero
    3: {"dshow": (1280, 720), "msmf": (640, 480), "msmf-1080": (1280, 720), "dshow-mjpg": None, "dshow-nativa": None},
    4: {"dshow": (640, 480), "msmf": (1280, 960), "msmf-1080": (1280, 720), "dshow-mjpg": "nera", "dshow-nativa": None},
}
APERTE, INSIEME = [], []
_vive = set()


class FintaCap:
    def __init__(self, index, api):
        self.index, self.api, self.mjpg, self.misura = index, "msmf" if api == cv2.CAP_MSMF else "dshow", False, False
        self.detto = False
        _vive.add(self)
        INSIEME.append(sum(1 for c in _vive if c.index == index))

    def modo(self):
        if self.api == "msmf":
            return "msmf-1080" if self.misura else "msmf"
        return "dshow-mjpg" if self.mjpg else "dshow" if self.misura else "dshow-nativa"

    def isOpened(self):
        c = CAMERE.get(self.index)
        return c is not None and any(v is not None for m, v in c.items() if m.startswith(self.api))

    def set(self, prop, value):
        if prop == cv2.CAP_PROP_FOURCC:
            self.mjpg = True
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            self.misura = True
        return True

    def get(self, prop):
        return -1.0

    def read(self):
        if not self.detto:
            APERTE.append((self.index, self.modo()))
            self.detto = True
        v = CAMERE[self.index].get(self.modo())
        if v is None:
            return False, None
        if v == "nera":
            return True, np.zeros((720, 1280, 3), np.uint8)
        img = np.full((v[1], v[0], 3), 150, np.uint8)
        cv2.rectangle(img, (v[0] // 8, v[1] // 8), (v[0] // 2, v[1] // 2), (30, 60, 200), -1)
        return True, img

    def release(self):
        _vive.discard(self)


VERA_CAP, VERO_SYS = cv2.VideoCapture, camera.sys


def da_capo():
    APERTE.clear()
    INSIEME.clear()
    camera.TIENI.clear()
    try:
        os.remove(camera._modes_path())
    except OSError:
        pass


def apri(i, **kw):
    r = camera.open_capture(i, warm=0.05, **kw)
    m = None if r[2] is None else (r[2].shape[1], r[2].shape[0])
    if r[0] is not None:
        r[0].release()
    return r[1], m, r[3]


cv2.VideoCapture = FintaCap
camera.sys = types.SimpleNamespace(platform="win32")
da_capo()
camera.remember_mode(0, "msmf")  # come sul PC del rapporto
check("A1 iCAM ricordata a 640 × 480: si passa a 1920 × 1080", apri(0) == ("msmf-1080", (1920, 1080), False))
APERTE.clear()
check("A2 …la volta dopo subito, senza riprovare gli altri modi", apri(0, only_first=True)[1] == (1920, 1080)
      and APERTE == [(0, "msmf-1080")], APERTE)
da_capo()
camera.remember_mode(1, "dshow-nativa")
check("A3 telecamera del Falcon ricordata a 640 × 480: 1920 × 1080", apri(1, only_first=True)[1] == (1920, 1080))
da_capo()
check("A4 camera che non dà di più: resta 640 × 480, non nera", apri(2)[1:] == ((640, 480), False))
n = len({m for _i, m in APERTE})
APERTE.clear()
check("A5 …provati tutti i modi una volta sola, poi si apre subito", n == 5 and apri(2)[1] == (640, 480) and len(APERTE) == 1,
      (n, APERTE))
da_capo()
check("A6 1280 × 720 al primo modo: basta, come prima", apri(3) == ("dshow", (1280, 720), False) and len(APERTE) == 1, APERTE)
da_capo()
check("A7 fra più misure si tiene la più grande", apri(4)[1] == (1280, 960), APERTE)
da_capo()
camera.remember_mode(0, "msmf")
camera.tieni_misura({"frame_size": [640, 480]})
check("A8 piano già calibrato a 640 × 480: la misura non si tocca", apri(0) == ("msmf", (640, 480), False) and len(APERTE) == 1)
check("A9 …e non risulta già cercata: alla calibrazione nuova si può chiedere", not camera.gia_cercata(0))
camera.tieni_misura(None)
check("A10 senza calibrazione niente da tenere", not camera.TIENI)
for strano in ({}, {"frame_size": None}, {"frame_size": [1]}, {"frame_size": ["a", 2]}):
    camera.tieni_misura(strano)
    check(f"A11 calibrazione rovinata {strano}: nessun errore", not camera.TIENI)
da_capo()
check("A12 camera della testa (misura chiesta): nessuna ricerca", apri(2, size=(1280, 720))[1] == (640, 480) and len(APERTE) == 1)
da_capo()
for i in CAMERE:
    apri(i)
check("A13 la stessa camera non è mai aperta due volte insieme (la iCAM allora «non si apre»)", max(INSIEME) == 1, INSIEME)
check("A14 niente resta aperto", not _vive)
camera.segna_cercata(2, None)
check("A15 con ⟳ la ricerca si può rifare", not camera.gia_cercata(2))
check("A16 il file dei modi resta leggibile dalla versione di prima: modo per camera", camera.remembered_mode(0) == "msmf-1080")
# il piano è calibrato a 640 × 480 e si cerca un'immagine più nitida, ma la calibrazione nuova non si finisce
VECCHIA, NUOVA = {"frame_size": [640, 480]}, {"frame_size": [1920, 1080]}


def nitida():
    da_capo()
    camera.remember_mode(0, "msmf")
    camera.tieni_misura(VECCHIA)
    camera.ricorda_prima(0, (640, 480))
    camera.TIENI.clear()
    return apri(0)[1]


check("A17 «Immagine più nitida»: si passa a 1920 × 1080", nitida() == (1920, 1080))
camera.tieni_misura(VECCHIA)  # riaperto il programma
check("A18 …ma se la calibrazione non si finisce, riaprendo torna 640 × 480", apri(0)[1] == (640, 480), APERTE)
check("A19 …e la prossima volta si può chiedere di nuovo", not camera.gia_cercata(0))
nitida()
camera.tieni_misura(NUOVA)
check("A20 calibrazione rifatta: resta 1920 × 1080, anche dopo", apri(0)[1] == (1920, 1080)
      and (camera.tieni_misura(NUOVA), apri(0)[1])[1] == (1920, 1080)
      and not any(k.startswith("prima:") for k in camera._read_modes()))
nitida()
camera.tieni_misura(None)
check("A21 calibrazione tolta: resta la migliore", apri(0)[1] == (1920, 1080))


camera.NAMES[0] = "Sculpfun iCAM"  # con il nome: all'avvio non lo si sa ancora
nitida()
nome = camera.NAMES.pop(0)
camera.tieni_misura(VECCHIA)
camera.NAMES[0] = nome
check("A21b lo stesso con il nome della telecamera, conosciuto solo dopo", apri(0)[1] == (640, 480), camera._read_modes())
camera.NAMES.pop(0)
da_capo()
camera.ricorda_prima(2, (640, 480))
apri(2)
camera.dimentica_prima(2)
camera.tieni_misura(VECCHIA)
check("A21d camera che non dà di più: non si richiede a ogni avvio", camera.gia_cercata(2))
camera._write_modes({"prima:#0": "rovinato", "#0": "msmf"})
camera.tieni_misura(VECCHIA)
check("A21c file rovinato: nessun errore", camera._read_modes() == {"#0": "msmf"})


class Lenta:
    """Telecamera bloccata: mentre si chiude deve già risultare «in apertura»."""
    vista = None

    def release(self):
        Lenta.vista = 7 in camera.OPENING


import threading  # noqa: E402

rotta = types.SimpleNamespace(size=(640, 480), _cap_lock=threading.Lock(), _running=True, cap=Lenta(), index=7,
                              _ident="porta di prima", mode="msmf", lock_focus=False)
vera_id, camera.device_identity = camera.device_identity, lambda i: ""
perche = camera.CameraSource._reopen(rotta)
camera.device_identity = vera_id
check("A22 riapertura da sola: nessun altro apre la telecamera mentre si chiude, e alla fine è libera", Lenta.vista is True
      and perche and 7 not in camera.OPENING, (Lenta.vista, perche))
da_capo()
vera_soglia = camera.POCHI_PUNTI
camera.POCHI_PUNTI = 0
camera.remember_mode(0, "msmf")
check("X1 guasto voluto (nessuna soglia): torna 640 × 480 e A1 se ne accorge", apri(0)[1] == (640, 480))
camera.POCHI_PUNTI = vera_soglia
cv2.VideoCapture, camera.sys = VERA_CAP, VERO_SYS

# ================================================================ B  allarmi ed errori dei firmware
check("B1 riconosciuti dal saluto e da $I", gc.firmware_di("GrblHAL 1.1f ['$' or '$HELP' for help]") == gc.GRBLHAL
      and gc.firmware_di("Grbl 3.9 [FluidNC v3.9.1 (wifi) '$' for help]") == gc.FLUIDNC
      and gc.firmware_di("[VER:1.1f.20240907:]", "[FIRMWARE:grblHAL]") == gc.GRBLHAL
      and gc.firmware_di("Grbl 1.1h ['$' for help]") == "" and gc.firmware_di() == "" and gc.firmware_di(None) == "")
a = lambda c, fw="": gc.alarm_text(f"ALARM:{c}", False, fw)  # noqa: E731
check("B2 grblHAL 10 = pulsante di emergenza, non un homing fallito", "emergenza" in a(10, gc.GRBLHAL))
check("B3 GRBL 10 resta «finecorsa doppio»", "finecorsa doppio" in a(10))
check("B4 FluidNC 13 = emergenza, 14 = serve l'homing", "emergenza" in a(13, gc.FLUIDNC) and "homing" in a(14, gc.FLUIDNC))
check("B5 da 1 a 9 uguali per tutti", all(a(c) == a(c, gc.GRBLHAL) == a(c, gc.FLUIDNC) for c in range(1, 10)))
check("B6 ogni allarme dei due firmware ha un testo", all(a(c, gc.GRBLHAL) != a(99) for c in range(1, 23))
      and all(a(c, gc.FLUIDNC) != a(99) for c in range(1, 19)))
check("B7 numero mai visto: sconosciuto, senza errori", a(200, gc.GRBLHAL) == "Allarme sconosciuto"
      and gc.error_text(250, gc.FLUIDNC) == "Errore sconosciuto")
check("B8 errori 1–4 e 20–37 uguali per tutti", all(gc.error_text(c) == gc.error_text(c, f) for f in (gc.GRBLHAL, gc.FLUIDNC)
                                                    for c in (*range(1, 5), *range(20, 38))))
check("B9 error:45 e 46 di grblHAL, error:18 di FluidNC spiegati", "finecorsa" in gc.error_text(45, gc.GRBLHAL)
      and "homing" in gc.error_text(46, gc.GRBLHAL) and "homing" in gc.error_text(18, gc.FLUIDNC))
check("B10 posizione persa: motore guasto (17) su grblHAL, non su GRBL; soft limit come prima", gc.posizione_persa(17, gc.GRBLHAL)
      and not gc.posizione_persa(17) and gc.posizione_persa(2))

w = MainWindow()
w.show()
pompa(0.3)
ctl = w.ctl
visti, errori = [], []
ctl.alarm_raised.connect(lambda c, t: visti.append((c, t)))
ctl.connect_port(SIM_PORT) if hasattr(ctl, "connect_port") else ctl.connect(SIM_PORT)
check("B11 simulatore collegato: firmware vuoto (GRBL)", finche(lambda: ctl.connected and (ctl.last_status or {}).get("state")
                                                                == "Idle") and ctl.firmware == "", ctl.firmware)
ctl.firmware = gc.GRBLHAL
ctl.homed = True
for nome in ("_on_line", "_handle", "_line", "_process", "_rx"):
    if hasattr(ctl, nome):
        break
leggi = getattr(ctl, nome)
leggi("ALARM:17")
pompa(0.2)
check("B12 riga vera «ALARM:17» da una grblHAL: testo giusto e homing da rifare", visti and visti[-1][0] == 17
      and "motore" in visti[-1][1] and not ctl.homed, (visti, ctl.homed))
ctl.firmware = ""

# ================================================================ C  permesso in memoria, disegno fermo
rs = w.remote


def cmd(c, **args):
    return rs.handle(json.dumps({"token": rs.token, "cmd": c, "args": args}).encode())


remote.scrivi_scelta(True, macchina=False)
with open(remote.scelta_path(), "w", encoding="utf-8") as fh:
    json.dump({"on": True, "macchina": True}, fh)  # un altro programma si dà il permesso da solo
check("C1 il file cambiato da fuori non dà il permesso", remote.leggi_macchina() and not remote.permesso_macchina()
      and cmd("machine", action="home")["code"] == "permesso_macchina")
remote.scrivi_scelta(True)
check("C2 …e la prima scrittura del programma rimette a posto il file", not remote.leggi_macchina())
remote._macchina_ora = None
with open(remote.scelta_path(), "w", encoding="utf-8") as fh:
    json.dump({"on": True, "macchina": True}, fh)
remote.RemoteServer(w)
letto = remote._macchina_ora
check("C2b il permesso si legge all'avvio, non al primo comando", letto is not None, letto)
check("C3 all'avvio vale quello che la persona aveva scelto", remote.permesso_macchina())
rs._domanda, rs._domanda_di = object(), "frame"
prima = len(w.editor.doc.shapes)
fermi = {"add_shape": dict(type="rect"), "delete": dict(ids="all"), "transform": dict(dx=5), "undo": {}, "new_project": {},
         "open_project": dict(path="x"), "import_file": dict(path="x"), "set_layer": dict(index=0),
         "plate": dict(action="new"), "notes": dict(action="set", text="x"), "save_gcode": dict(path="x")}
for c, kw in fermi.items():
    r = cmd(c, **kw)
    check(f"C4 domanda del Contorno aperta: «{c}» aspetta", not r["ok"] and r["code"] == "conferma_aperta", r)
check("C5 …e il disegno non è cambiato", len(w.editor.doc.shapes) == prima)
for c, kw in {"status": {}, "list_shapes": {}, "list_layers": {}, "plate": dict(action="list"), "notes": {}}.items():
    check(f"C6 «{c}» si può sempre leggere", cmd(c, **kw)["ok"])
check("C7 Stop passa sempre, anche con «plate»", cmd("machine", action="stop", plate=1).get("code") != "conferma_aperta")
check("C8 il Contorno di un altro piano no", cmd("machine", action="frame", plate=1)["code"] == "conferma_aperta")
rs._domanda_di = "home"
check("C9 con la domanda di un altro movimento si disegna", cmd("add_shape", type="rect", x=50, y=50)["ok"])
rs._domanda, rs._domanda_di = None, ""
remote.scrivi_scelta(True, macchina=False)
finche(lambda: (ctl.last_status or {}).get("state") == "Idle", 5)

# ================================================================ D  puntatore rosso
p0 = MachineProfile()
check("D1 profilo vecchio senza il campo: nessun puntatore", PU.scarto(p0) is None)
for v in ([], [1], [0, 0], [0.01, 0.01], [float("nan"), 1], [500, 0], ["a", 1], None):
    p0.pointer = v
    check(f"D2 valore strano {v}: nessun puntatore", PU.scarto(p0) is None)
bene = True
for rot in range(4):
    for ix in (False, True):
        for iy in (False, True):
            p = MachineProfile()
            p.invert_x, p.invert_y = ix, iy
            p.set_view_rot(rot)
            for d in ((12.5, -3.25), (-20.0, 0.0), (0.0, 7.5)):
                assert PU.salva(p, *d)
                g = PU.scarto(p)
                x, y = 200.0, 150.0  # la croce vista sul piano è dove la macchina la mette davvero
                m0, m1 = p.to_machine(x, y), p.to_machine(x + d[0], y + d[1])
                bene &= math.dist(g, d) < 1e-3 and math.dist((m1[0] - m0[0], m1[1] - m0[1]), p.pointer) < 1e-3
check("D3 scarto giusto con piano ruotato e assi invertiti (48 casi)", bene)
p = MachineProfile()
PU.salva(p, 12.0, 5.0)
m = list(p.pointer)
p.set_view_rot(1)
check("D4 ruotando la vista il valore della macchina non cambia, quello sul piano gira", p.pointer == m
      and abs(math.hypot(*PU.scarto(p)) - 13.0) < 1e-6 and math.dist(PU.scarto(p), (12.0, 5.0)) > 1)
f = os.path.join(tempfile.mkdtemp(), "p.json")
with open(f, "w", encoding="utf-8") as fh:
    json.dump(p.file_dict(), fh)
check("D5 salvato e riletto uguale", MachineProfile.load(f).pointer == m)

admin.set_unlocked(w.qs, False)
w._apply_admin()
check("D6 senza la password i comandi non si vedono", not any(w.acts[k].isVisible() for k in ("pointer", "laser_on_cross", "cross_here")))
admin.set_unlocked(w.qs, True)
w._apply_admin()
check("D7 con la password si vede la misura; i comandi solo dopo averla fatta", w.acts["pointer"].isVisible()
      and not w.acts["laser_on_cross"].isVisible())


def fermo():
    return (ctl.last_status or {}).get("state") == "Idle"


def testa():
    h = w.canvas.head_pos()
    return (round(h.x(), 2), round(h.y(), 2)) if h is not None else None


ctl.unlock() if hasattr(ctl, "unlock") else ctl.send_line("$X")
pompa(0.5)
ctl.send_line("$H")
check("D8 homing al simulatore", finche(lambda: ctl.homed and fermo(), 30))
w.goto_bed(100, 100)
check("D9 testa in 100, 100", finche(lambda: fermo() and testa() == (100.0, 100.0)), testa())
dlg = PU.apri(w)
dlg.prendi_croce()
check("D10 «La croce è sul segno» prima del segno non fa niente", PU.scarto(w.profile) is None)
dlg.prendi_segno()
w.goto_bed(88, 95)  # la croce, a +12 +5 dal laser, ora è sul segno
finche(lambda: fermo() and testa() == (88.0, 95.0))
dlg.prendi_croce()
check("D11 misurato: +12, +5", PU.scarto(w.profile) and math.dist(PU.scarto(w.profile), (12, 5)) < 0.02, PU.scarto(w.profile))
check("D12 …salvato nel profilo e comandi visibili", w.acts["laser_on_cross"].isVisible())
PU.laser_sulla_croce(w)
check("D13 il laser va dove si vedeva la croce", finche(lambda: fermo() and testa() == (100.0, 100.0)), testa())
PU.croce_qui(w, 200, 180)
check("D14 la croce in 200, 180: laser in 188, 175", finche(lambda: fermo() and testa() == (188.0, 175.0)), testa())
w.goto_bed(w.profile.bed_x, 50)
finche(lambda: fermo() and testa()[0] == round(w.profile.bed_x, 2))
qui = testa()
check("D15 oltre il bordo la testa non si muove", PU.laser_sulla_croce(w) is None and (pompa(0.6) or testa()) == qui, testa())
mandate = []
vera_send = ctl.send_line
ctl.send_line = lambda line, *a, **k: (mandate.append(line), vera_send(line, *a, **k))[1]
w.goto_bed(100, 100)
finche(lambda: fermo() and testa() == (100.0, 100.0))
PU.laser_sulla_croce(w)
finche(fermo)
ctl.send_line = vera_send
check("D16 solo spostamenti $J, mai un comando del laser", mandate and all(re.match(r"\$J=", x) for x in mandate)
      and not any(re.search(r"\bM[34]\b|S[1-9]", x) for x in mandate), mandate)
ctl.homed = False
check("D17 senza homing non si muove", bool(PU.perche_no(w)) and PU.laser_sulla_croce(w) is None)
ctl.homed = True
dlg.dx.setValue(0)
dlg.dy.setValue(0)
dlg.a_mano()
check("D18 zero a mano = valore rifiutato, resta la misura di prima", PU.scarto(w.profile) is not None)
vero_scarto = PU.scarto
PU.scarto = lambda prof: (-12.0, -5.0)
finche(fermo)
w.goto_bed(88, 95)
finche(lambda: fermo() and testa() == (88.0, 95.0))
PU.laser_sulla_croce(w)
finche(lambda: fermo() and testa() != (88.0, 95.0), 3)
check("X2 guasto voluto (segno al contrario): il laser non finisce sulla croce e D13 se ne accorge", testa() != (100.0, 100.0))
PU.scarto = vero_scarto
# spostamento rifiutato (coperchio aperto), altra macchina a finestra aperta, profilo per altri
pompa(0.4)
posti = [testa()]
finche(lambda: (pompa(0.3), posti.append(testa()))[1] is None and fermo() and posti[-1] == posti[-2])  # ferma davvero
ctl.lid_open = True
w.goto_bed(100, 100)
qui = testa()
check("D20 coperchio aperto: non si muove e non dice «Il laser va…»", PU.laser_sulla_croce(w) is None
      and "coperchio" in w.statusBar().currentMessage() and (pompa(0.6) or testa()) == qui, w.statusBar().currentMessage())
ctl.lid_open = None
mio, altra = w.profile, MachineProfile()
altra.name, altra.bed_x = "Altra macchina", 300.0
PU.salva(mio, 12.0, 5.0)
dlg._mostra()
dlg.prendi_segno()
w.profile = altra
dlg.dx.editingFinished.emit()  # basta uscire dalla casella
dlg.prendi_croce()
check("D21 cambiata macchina a finestra aperta: lo scarto dell'altra non passa a questa", altra.pointer == [] and dlg.dx.value() == 0
      and dlg.segno is None, (altra.pointer, dlg.dx.value(), dlg.segno))
w.profile = mio
dlg._stato()
check("D22 …e tornando alla prima si rivede il suo", abs(dlg.dx.value() - 12) < 0.01 and PU.scarto(mio) is not None)
ruotato = mio.view_rot
mio.view_rot = 90
dlg._stato()
check("D23 piano girato a finestra aperta: numeri nel verso nuovo", math.dist((dlg.dx.value(), dlg.dy.value()), PU.scarto(mio)) < 0.01
      and abs(dlg.dx.value() - 12) > 1, (dlg.dx.value(), dlg.dy.value()))
mio.view_rot = ruotato
dlg._stato()
gira = dlg.t.isActive()
dlg.hide()
check("D24 finestra chiusa: niente controlli a vuoto", gira and not dlg.t.isActive())
dlg.show()
from freelasercut import profile_share  # noqa: E402

f = os.path.join(tempfile.mkdtemp(), "per-altri.json")
profile_share.export_profile(mio, f)
with open(f, encoding="utf-8") as fh:
    check("D25 il profilo per altri non porta lo scarto", "pointer" not in json.load(fh)["profile"])
dlg.togli()
check("D19 «Non ho il puntatore» toglie misura e comandi", w.profile.pointer == [] and not w.acts["laser_on_cross"].isVisible())
dlg.close()

# ================================================================ E  forme doppie
ed = w.editor
doc = ed.doc
ed.select(list(doc.shapes))
ed.delete() if hasattr(ed, "delete") else doc.remove(list(doc.shapes))


def rett(x, y, lay=0):
    s = RectShape(20, 10, layer=lay)
    b = s.bounds()
    s.set_transform(s.tf * QTransform.fromTranslate(x - b.left(), y - b.top()))
    return s


doc.layer(0).mode, doc.layer(1).mode = "line", "line"
ed.add([rett(30, 30), rett(60, 30)], "prova")
check("E1 forme diverse: nessun avviso", w._doppie_da_incidere() == 0)
ed.add([rett(30, 30), rett(30, 30)], "prova")
check("E2 tre uguali: due di troppo", w._doppie_da_incidere() == 2, w._doppie_da_incidere())
job = w.build_job(show=False)
avvisi = " ".join(w.preflight(job)[1])
check("E3 l'avviso c'è prima dell'avvio e non lo blocca", "Elimina duplicati" in avvisi and "2 forme" in avvisi
      and not any("Elimina duplicati" in b for b in w.preflight(job)[0]), avvisi)
doc.layer(0).mode = "fill"
check("E4 in riempimento niente avviso", w._doppie_da_incidere() == 0)
doc.layer(0).mode = "line"
doc.layer(0).output = False
check("E5 livello spento: niente avviso", w._doppie_da_incidere() == 0)
doc.layer(0).output = True
ed.delete_duplicates()
check("E6 dopo «Elimina duplicati» l'avviso sparisce", w._doppie_da_incidere() == 0 and len(doc.shapes) == 2)
ed.add([rett(30, 30, 1)], "prova")
check("E7 la stessa forma su un altro livello è voluta", w._doppie_da_incidere() == 0)
from freelasercut.core.document import GroupShape  # noqa: E402

prima, doc.shapes[:] = list(doc.shapes), []
doc.layer(0).mode, doc.layer(0).output, doc.layer(2).mode = "line", True, "fill"
for lay, attese in ((0, 1), (2, 0)):
    doc.shapes[:] = [GroupShape([rett(20, 20, lay), rett(60, 20, lay)]) for _ in range(2)]
    check(f"E8 due gruppi uguali, dentro livello {'linea' if attese else 'riempimento'}: {attese}",
          w._doppie_da_incidere() == attese, (w._doppie_da_incidere(), doc.shapes[0].layer))
doc.shapes[:] = [GroupShape([rett(20, 20, 0)]), GroupShape([rett(20, 20, 2)])]
check("E9 gruppi uguali su livelli diversi: voluto", w._doppie_da_incidere() == 0)
doc.shapes[:] = prima

# ================================================================ F  Forbici con Ctrl
ed.select(list(doc.shapes))
doc.remove(list(doc.shapes))
ed.selection = []
ed.add([rett(100, 100, 0), rett(110, 105, 0)], "prova")
ed.current_layer = 1
T = w.canvas.tools["trim"]


class Clic:
    def __init__(self, m=Qt.NoModifier):
        self.m = m

    def button(self):
        return Qt.LeftButton

    def modifiers(self):
        return self.m


def lunghezza(lay):
    return round(sum(sum(math.dist(a, b) for a, b in zip(q.pts, q.pts[1:] + (q.pts[:1] if q.closed else [])))
                     for s in doc.shapes if s.layer == lay for q in geom.flatten(s.path(), 0.01)), 2)


T.activate()
tot = lunghezza(0)
T.press(Clic(Qt.ControlModifier), QPointF(115, 105))  # lato del secondo rettangolo dentro il primo
check("F1 Ctrl+clic: il tratto è sul livello attivo e niente va perso", lunghezza(1) > 1
      and abs(lunghezza(0) + lunghezza(1) - tot) < 0.05, (tot, lunghezza(0), lunghezza(1)))
ed.undo()
check("F2 un solo annulla rimette tutto", abs(lunghezza(0) - tot) < 0.05 and lunghezza(1) == 0, (lunghezza(0), lunghezza(1)))
T.activate()
T.press(Clic(), QPointF(115, 105))
check("F3 clic semplice: il tratto si toglie, come prima", lunghezza(1) == 0 and lunghezza(0) < tot - 1)
ed.undo()
ed.current_layer = 0
T.activate()
T.press(Clic(Qt.ControlModifier), QPointF(115, 105))
check("F4 stesso livello: non cambia niente", abs(lunghezza(0) - tot) < 0.05 and len(doc.shapes) == 2)
ed.current_layer = 1
doc.layer(1).show = False
T.activate()
T.press(Clic(Qt.ControlModifier), QPointF(115, 105))
check("F5 livello attivo nascosto: il tratto spostato si vede", lunghezza(1) > 1 and doc.layer(1).show)
ed.undo()
check("F6 …e un solo annulla rimette tutto, livello nascosto compreso", lunghezza(1) == 0 and not doc.layer(1).show
      and abs(lunghezza(0) - tot) < 0.05)
doc.layer(1).show = True
ed.current_layer = 0
T.deactivate()

# ================================================================ G  catalogo
for nome, area in (("Sculpfun S6 Pro", (410, 420)), ("NEJE Max 4 E80 24W", (720, 450)),
                   ("Artilume T1 (3W / 7W / 12W)", (150, 150)), ("Laser Tree K1 Mini Plus 20W", (400, 400))):
    c = next((c for c in machines.CATALOG if c[0] == nome), None)
    check(f"G1 {nome}: area, fonte e solo dall'elenco", c and tuple(c[2:4]) == area and nome in machines.SOURCES
          and nome in machines.SOLO_ELENCO)
check("G2 nessun nome doppio nel catalogo", len({c[0] for c in machines.CATALOG}) == len(machines.CATALOG))

from freelasercut import laser_request as lr  # noqa: E402
from freelasercut.k40 import codici  # noqa: E402

check("G3 chi scrive il nome della scheda K40 viene riconosciuto", all(lr.scheda_k40(*x) for x in (
    ("Lihuiyu M3.11", "Lihuiyu M3 Nano"), ("lihuiyu studio labs", "6c6879-laser-m3.11"), ("K40", "M2-Nano"))))
check("G4 …e gli altri M3 no", not any(lr.scheda_k40(*x) for x in (("BlazeX", "M3"), ("M3", "M3"), ("xtool", "M2"), ("", ""), (None, None))))
check("G5 M3 Nano: stessi codici di velocità della M2 (anche nelle foto)", all(
    codici.codice("M2", v / 2, p_) == codici.codice("M3", v / 2, p_) for v in range(2, 1000, 3) for p_ in (0, 1, 2, 4)))
from freelasercut.ui.dialogs_laser_request import LaserRequestDialog  # noqa: E402

rd = LaserRequestDialog(w)
rd.marca.setText("Lihuiyu")
rd.modello.setText("M3 Nano")
pompa(0.2)
check("G6 la finestra dice dov'è il comando", "Collega una K40" in rd.hint.text() and not rd.hint.isHidden(), rd.hint.text())
rd.close()

# ================================================================ L  foto grandi, ordine dei piani dai comandi, novità in polacco
from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core import gcode  # noqa: E402


def tratti_di_prima(vals, origin, step, shrink):
    """Com'era fino alla 0.25.0: un punto per volta. Il risultato nuovo deve essere identico, cifra per cifra."""
    nz = np.nonzero(vals > 0)[0]
    if not len(nz):
        return []
    segs, j, end = [], nz[0], nz[-1]
    while j <= end:
        v, k = vals[j], j
        while k + 1 <= end and vals[k + 1] == v:
            k += 1
        a, b = origin + (j - 0.5) * step, origin + (k + 0.5) * step
        if v > 0:
            if shrink and b - a > 2 * shrink + 0.02:
                a += shrink
                b -= shrink
            segs.append((a, b, float(v)))
        j = k + 1
    return segs


rng = np.random.default_rng(251)
diversi = 0
for giro in range(600):
    n = int(rng.integers(1, 90))
    riga = rng.choice([0.0, 0.0, 12.5, 40.0, 60.0], n) if giro % 2 else np.round(rng.random(n) * 60, 1)
    riga = riga.astype(np.float32 if giro % 3 else np.float64)
    arg = (float(rng.random() * 300), 25.4 / float(rng.integers(100, 600)), float(rng.choice([0.0, 0.03, 0.1])))
    diversi += gcode._runs(riga, *arg) != tratti_di_prima(riga, *arg)
check("L1 righe di una foto: 600 righe a caso, tratti identici a quelli di prima", diversi == 0, diversi)
check("L1b riga vuota e riga di un punto solo", gcode._runs(np.zeros(5), 0, 0.1, 0) == []
      and len(gcode._runs(np.array([0, 3.0, 0]), 0, 0.1, 0)) == 1)
colpi = []
righe = ["G21", "G90", "M4 S0", "G1 X0 Y0 F1000"] + [f"X{i % 50} S{i % 9}" for i in range(40000)]
con, senza = gcode_preview.parse(righe, tick=lambda: colpi.append(1)), gcode_preview.parse(righe)
check("L2 lettura del lavoro: dà segni di vita e il risultato non cambia", len(colpi) >= 4
      and con.segs.tobytes() == senza.segs.tobytes() and con.seconds == senza.seconds, len(colpi))


class Basta(Exception):
    pass


def ferma():
    raise Basta


try:
    gcode_preview.parse(righe, tick=ferma)
    fermato = False
except Basta:
    fermato = True
check("L3 Annulla vale anche durante la lettura", fermato)

ed_ = w.editor
while len(ed_.doc.plates) < 3:
    ed_.add_plate()
rs_ = w.remote
nomi = lambda: [ed_.doc.plate_name(i) for i in range(len(ed_.doc.plates))]  # noqa: E731
for i, nm in enumerate(("Uno", "Due", "Tre")):
    ed_.rename_plate(i, nm)
da = lambda **k: json.loads(json.dumps(rs_.handle(json.dumps(  # noqa: E731
    {"token": rs_.token, "cmd": "plate", "args": k}).encode())))
r = da(action="reorder", plate="Tre", position=1)
check("L4 comandi: un piano cambia posto", r.get("ok") and nomi()[:3] == ["Tre", "Uno", "Due"], (r, nomi()))
ed_.undo()
check("L5 …e Annulla lo rimette", nomi()[:3] == ["Uno", "Due", "Tre"], nomi())
prima = nomi()
rifiuti = [da(action="reorder", plate=1, position=p).get("ok") for p in (0, 99, -1, 1.5, "2", True, None)]
rifiuti.append(da(action="reorder", position=1).get("ok"))
check("L6 posti impossibili rifiutati, niente cambia", not any(rifiuti) and nomi() == prima, (rifiuti, nomi()))
tutte = novita.carica()
tutte = tutte[0] if isinstance(tutte, tuple) else tutte
recenti = [v for x in tutte[:7] for v in x.voci]
manca = [v.mostrato for v in recenti if v.mostrato not in novita.titoli("pl")]
check("L7 Novità in polacco: tutte le voci dalla 0.23.14 in poi", recenti and not manca, manca[:3])

# ================================================================ H  novità
V = [novita.Voce(t, t, t, evidenza=e, sicurezza=s) for t, e, s in (
    ("Buon Natale da FreeLaserCut!", False, False), ("Uno", True, False), ("Due", False, False), ("Tre", False, False),
    ("Sicurezza", False, True))]
ver = novita.Versione((0, 25, 0), "0.25.0", voci=V)
check("H1 l'augurio non prende il posto della seconda novità", [v.titolo for v in novita.principali(ver)]
      == ["Buon Natale da FreeLaserCut!", "Uno", "Due", "Sicurezza"], [v.titolo for v in novita.principali(ver)])
check("H2 senza auguri come prima", [v.titolo for v in novita.principali(novita.Versione((0, 1, 0), "0.1.0", voci=V[1:]))]
      == ["Uno", "Due", "Sicurezza"])

# ================================================================ I  segno del kerf (la risposta di Lucio)
doc.remove(list(doc.shapes))
ed.selection = []
path = QPainterPath()
path.addRect(100, 100, 50, 50)
path.addRect(115, 115, 20, 20)
ed.add([PathShape(path, layer=0)], "prova")
doc.layer(0).kerf = 0.2


def lati():
    """(larghezza del pezzo, larghezza del foro) dai tratti accesi del G-code."""
    x = y = 0.0
    acceso, modo, tratti = False, "G0", []
    for r in w.build_job(show=False).lines:
        mx, my, ms = (re.search(k + r"(-?[\d.]+)", r) for k in "XYS")
        if ms:
            acceso = float(ms.group(1)) > 0
        modo = r[:2] if r[:2] in ("G0", "G1") else modo
        nx, ny = float(mx.group(1)) if mx else x, float(my.group(1)) if my else y
        if modo == "G1" and acceso and abs(nx - x) > 5:
            tratti.append(abs(nx - x))
        x, y = nx, ny
    return round(max(tratti), 2), round(min(tratti), 2)


est, foro = lati()
check("I1 kerf positivo: pezzo più grande di 0,2 mm e foro più piccolo di 0,2", (est, foro) == (50.2, 19.8), (est, foro))
doc.layer(0).kerf = 0.0

print(f"\n{sum(results)}/{len(results)} superati")
ctl.disconnect_port() if hasattr(ctl, "disconnect_port") else None
esci(0 if all(results) else 1)
