# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.13 (Ale, 6/12: «verifica che l'anteprima del tracciato, quando ci sono zone vietate, tenga conto delle zone»).
Due difetti veri, presenti dalla 0.23.9/0.23.10 alla 0.23.12:

1b (lavoro, sicurezza) — dopo un giro intorno a una zona, l'ultima riga del giro era la riga com'era. Il generatore
   non riscrive l'asse che non cambia («G0 X295»): per GRBL l'asse non scritto resta dove si trova, cioè all'ultimo
   punto del giro, e il disegno dopo veniva inciso spostato (oggetti allineati: caso comune). Ora, se la riga non ha
   sia X sia Y, l'arrivo si scrive prima in G53 con tutti e due gli assi; la riga com'era resta dopo (modo, Z).
1a (anteprima) — con un asse invertito o il piano ruotato il giro si disegnava specchiato (dentro la zona) o non si
   disegnava: i punti del giro, in coordinate macchina, non venivano girati come l'anteprima.

Le righe riscritte si rileggono con un lettore scritto qui apposta (non quello del programma), come farebbe GRBL.
- R riscrittura caso per caso (X sola, Y sola, G1 a laser spento, X e Y, jog assoluto e relativo, pollici, con Z,
  coordinate di lavoro spostate);
- S lavoro con due quadrati allineati ai lati di una zona: segni del laser identici al disegno, nessun trasferimento
  dentro la zona;
- P anteprima con la finestra vera nelle 16 combinazioni di assi invertiti e piano ruotato;
- M scheda simulata: segni del laser solo sul disegno;
- X guasti voluti.
Uso: python tests/test_v2313_zone_assi.py [classica|banco]
"""
import math
import os
import re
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


from freelasercut.core import zona as Z  # noqa: E402

# ------------------------------------------------------------------ lettore indipendente (come GRBL 1.1)
_W = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")


class Grbl:
    """Posizione macchina, modo, laser; registra i tratti incisi e i trasferimenti (coordinate macchina)."""

    def __init__(self, pos=(0.0, 0.0), wco=(0.0, 0.0)):
        self.x, self.y = pos
        self.z = 0.0
        self.wco = wco
        self.motion, self.abs, self.mm = 0, True, 1.0
        self.on, self.s = False, 0.0
        self.burns, self.moves = [], []

    def riga(self, line):
        s = line.split(";")[0]
        s = re.sub(r"\(.*?\)", "", s).strip().upper()
        if not s:
            return
        jog = s.startswith("$J=")
        if jog:
            s = s[3:]
        words = [(m.group(1), float(m.group(2))) for m in _W.finditer(s)]
        g53, absol, mm = False, self.abs, self.mm
        motion = self.motion
        ax = {}
        for l, v in words:
            if l == "G":
                g = round(v, 1)
                if g in (0, 1, 2, 3):
                    motion = int(g)
                elif g == 53:
                    g53 = True
                elif g == 90:
                    absol = True
                elif g == 91:
                    absol = False
                elif g == 20:
                    mm = 25.4
                elif g == 21:
                    mm = 1.0
            elif l == "M" and not jog:
                if v in (3, 4):
                    self.on = True
                elif v == 5:
                    self.on = False
            elif l == "S" and not jog:
                self.s = v
            elif l in "XYZ":
                ax[l] = v
        if not jog:  # il jog non cambia lo stato del parser
            self.motion, self.abs, self.mm = motion, absol, mm
        if not ax:
            return
        a = (self.x, self.y)
        for l, i in (("X", 0), ("Y", 1)):
            if l in ax:
                v = ax[l] * mm
                if g53:
                    n = v
                elif absol:
                    n = v + self.wco[i]
                else:
                    n = (self.x, self.y)[i] + v
                if i == 0:
                    self.x = n
                else:
                    self.y = n
        if "Z" in ax:
            self.z = ax["Z"] * mm if (g53 or absol) else self.z + ax["Z"] * mm
        b = (self.x, self.y)
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-9:
            return
        if not jog and motion == 1 and self.on and self.s > 0:
            self.burns.append((a, b))
        else:
            self.moves.append((a, b))


def leggi(lines, pos=(0.0, 0.0), wco=(0.0, 0.0)):
    g = Grbl(pos, wco)
    for ln in lines:
        g.riga(ln)
    return g


def tondo(segs, d=3):
    return sorted((round(a[0], d), round(a[1], d), round(b[0], d), round(b[1], d)) for a, b in segs)


MURO = {"forma": "rett", "x": 150, "y": 30, "w": 20, "h": 40}  # zona fra x 150 e 170, y 30..70
G = Z.Guardia([Z.vietata_nel_telaio(MURO)], limiti=(0, 0, 300, 300), nomi=["muro"])
POLY = G.vietate[0]


def nella_zona(segs):
    return sum(1 for a, b in segs if Z.taglia(POLY, a, b))


def caso(lines, pos=(0.0, 0.0), g54=(0.0, 0.0)):
    es = Z.controlla(list(lines), G, pos, g54=g54)
    return es, (leggi(es.righe, pos, g54) if es else None)


# ------------------------------------------------------------------ R: riscrittura caso per caso
es, g = caso(["G90 G21", "G0 X10 Y50", "G0 X290"])
check("R1 «G0 X290» dopo un giro: la testa arriva a X290 Y50 (non alla Y del giro)",
      es and es.strade and abs(g.x - 290) < 1e-6 and abs(g.y - 50) < 1e-6, (g and (g.x, g.y), es and es.righe))
check("R1b …e nessun trasferimento passa dentro la zona", g and nella_zona(g.moves) == 0)
MURO_H = {"forma": "rett", "x": 130, "y": 150, "w": 40, "h": 20}
GH = Z.Guardia([Z.vietata_nel_telaio(MURO_H)], limiti=(0, 0, 300, 300))
es = Z.controlla(["G90", "G0 X150 Y10", "G0 Y290"], GH, (0, 0))
gh = leggi(es.righe) if es else None
check("R2 «G0 Y290» (zona di traverso): arriva a X150 Y290", es and es.strade and gh
      and abs(gh.x - 150) < 1e-6 and abs(gh.y - 290) < 1e-6, gh and (gh.x, gh.y))
es, g = caso(["G90", "M4 S0", "G0 X10 Y50", "G1 X290 S0 F3000", "G1 X295 S500", "M5"])
check("R3 G1 a laser spento con la sola X, poi un tratto inciso: inciso da (290,50) a (295,50)",
      es and g and tondo(g.burns) == tondo([((290, 50), (295, 50))]), g and g.burns)
es, g = caso(["G90", "G0 X10 Y50", "G0 X290 Y50"])
blocco = es.righe[2:] if es else []
check("R4 riga con X e Y: riscritta come prima (ultima riga com'era, solo i punti intermedi in G53)",
      es and blocco[-1] == "G0 X290 Y50" and sum(1 for r in blocco if r.startswith("G53")) == len(es.strade[0][1]) - 2,
      blocco)
es, g = caso(["G90", "G0 X10 Y50", "$J=G90 G21 X290 F3000"])
check("R5 jog assoluto con la sola X: la testa arriva a X290 Y50", es and g and abs(g.x - 290) < 1e-6
      and abs(g.y - 50) < 1e-6, (g and (g.x, g.y), es and es.righe))
es, g = caso(["G90", "G0 X10 Y50", "$J=G91 G21 X280 F3000"])
check("R6 jog relativo: arriva a X290 Y50 come prima", es and g and abs(g.x - 290) < 1e-6 and abs(g.y - 50) < 1e-6,
      es and es.righe)
es, g = caso(["G90 G20", f"G0 X{10 / 25.4:.5f} Y{50 / 25.4:.5f}", f"G0 X{290 / 25.4:.5f}"])
check("R7 in pollici (G20), sola X: arriva a 290 mm, 50 mm (entro 0,01 mm)", es and g and abs(g.x - 290) < 0.01
      and abs(g.y - 50) < 0.01, (g and (g.x, g.y), es and es.righe))
es, g = caso(["G90", "G0 X10 Y50 Z0", "G0 X290 Z3"])
check("R8 riga con X e Z: X e Y giuste e la Z si muove come chiedeva la riga",
      es and g and abs(g.x - 290) < 1e-6 and abs(g.y - 50) < 1e-6 and abs(g.z - 3) < 1e-6, g and (g.x, g.y, g.z))
es, g = caso(["G90", "G0 X5 Y43", "G0 X285"], pos=(0, 0), g54=(5.0, 7.0))
check("R9 coordinate di lavoro spostate (G54 = 5, 7): arriva a X290 Y50 in coordinate macchina",
      es and g and abs(g.x - 290) < 1e-6 and abs(g.y - 50) < 1e-6, g and (g.x, g.y))
prima = ["G90", "G0 X10 Y50", "G0 X290", "G0 X10 Y50", "G0 X290 Y50"]
es = Z.controlla(prima, G, (0, 0))
n53 = sum(1 for r in es.righe if r.startswith("G53")) if es else -1
check("R10 solo le righe senza X o senza Y prendono un arrivo in più (uno solo, in G53)",
      es and len(es.strade) == 3 and n53 == sum(len(st[1]) - 2 for st in es.strade) + 1,
      (n53, [len(st[1]) for st in es.strade]))
check("R11 righe che non girano intorno a niente: identiche", Z.controlla(["G90", "G0 X10 Y50", "G0 X100"], G,
                                                                          (0, 0)).righe == ["G90", "G0 X10 Y50",
                                                                                            "G0 X100"])

# ------------------------------------------------------------------ S: due quadrati allineati
def quadrato(x, y, l=20):
    return [f"G0 X{x}", f"G1 X{x} Y{y + l} S600", f"G1 X{x + l}", f"G1 Y{y}", f"G1 X{x}"]


lav = ["G90 G21", "M4 S0", "G0 X100 Y40"] + quadrato(100, 40)[1:] + quadrato(200, 40) + ["M5", "G0 X0 Y0"]
vero = leggi(lav)
es = Z.controlla(lav, G, (0, 0))
dopo = leggi(es.righe) if es else None
check("S1 il lavoro com'è scritto passa dentro la zona (il caso)", nella_zona(vero.moves) > 0)
check("S2 con le zone: segni del laser identici al disegno (stessi tratti, al millesimo)",
      dopo and tondo(dopo.burns) == tondo(vero.burns), dopo and len(dopo.burns))
check("S3 …nessun trasferimento dentro la zona", dopo and nella_zona(dopo.moves) == 0)
check("S4 …e la testa finisce dove finiva", dopo and abs(dopo.x) < 1e-9 and abs(dopo.y) < 1e-9)

# ------------------------------------------------------------------ X1: guasto voluto sulla riscrittura
vero_xy = Z._xy_tutti
Z._xy_tutti = lambda line: True  # come la 0.23.12
es_g = Z.controlla(lav, G, (0, 0))
rotto = leggi(es_g.righe)
spost = len(set(tondo(rotto.burns)) - set(tondo(vero.burns)))
check("X1 guasto voluto «riga com'era» (0.23.12): S2 se ne accorge (tratti incisi fuori dal disegno)", spost > 0, spost)
_es, gr = caso(["G90", "G0 X10 Y50", "G0 X290"])
check("X1b …e R1 anche", gr and abs(gr.y - 50) > 1, gr and gr.y)
Z._xy_tutti = vero_xy

# ------------------------------------------------------------------ P: anteprima, 16 combinazioni
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: QMessageBox.Yes

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402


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


w = main_window.MainWindow()
w.resize(1300, 850)
w.show()
spin(0.3)
p = w.profile
p.bed_x, p.bed_y = 300.0, 300.0
p.zones = [{"forma": "rett", "x": 150, "y": 60, "w": 20, "h": 100, "nome": "muro"}]
w._zg_cache = None
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
qa = RectShape(20, 20)
qa.tf.translate(50, 100)
qb = RectShape(20, 20)
qb.tf.translate(250, 100)
w.editor.add([qa, qb])


def poli():
    return [[p.frame_to_plane(x, y) for x, y in Z.poligono(z)] for z in Z.pulisci(p.zones) if not z.get("spenta")]


def attraversa(pv, dx, dy):
    n = 0
    for s in pv.segs:
        if s[5] == 0:
            a, b = (s[0] + dx, s[1] + dy), (s[2] + dx, s[3] + dy)
            n += any(Z.taglia(q, a, b) for q in poli())
    return n


old = (p.view_rot, p.bed_x, p.bed_y, p.invert_x, p.invert_y)
male, giuste = [], 0
for rot in range(4):
    for ix in (False, True):
        for iy in (False, True):
            p.set_view_rot(rot)
            p.invert_x, p.invert_y = ix, iy
            # la zona sta sempre fra i due quadrati sul piano (come si vede): nel telaio dipende dalla rotazione
            fx = [p.plane_to_frame(u, v) for u, v in ((150, 60), (170, 160))]
            p.zones = [{"forma": "rett", "x": min(a for a, _b in fx), "y": min(b for _a, b in fx),
                        "w": 20 if rot % 2 == 0 else 100, "h": 100 if rot % 2 == 0 else 20, "nome": "muro"}]
            w._zg_cache = None
            job = w.build_job()
            pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=p)
            q = w.anteprima_reale(job, pv)
            ox, oy = w._preview_offset(job)
            info = w.ctl.zone_preview(job.lines) or {"strade": []}
            sul_piano = [[p.to_bed(x, y) for x, y in st[1]] for st in info["strade"]]
            uguali = len(q.strade) == len(sul_piano) and all(
                len(a[1]) == len(b) and all(abs(u[0] + ox - v[0]) < 0.05 and abs(u[1] + oy - v[1]) < 0.05
                                            for u, v in zip(a[1], b)) for a, b in zip(q.strade, sul_piano))
            ok = q.saltate == 0 and q.strade and attraversa(q, ox, oy) == 0 and uguali
            giuste += bool(ok)
            if not ok:
                male.append((rot * 90, ix, iy, q.saltate, len(q.strade), attraversa(q, ox, oy), uguali))
check("P1 16 combinazioni (piano 0/90/180/270°, X e Y invertiti o no): nell'anteprima nessun trasferimento dentro "
      "la zona, nessuna strada saltata", giuste == 16, male)
check("P2 …e i giri dell'anteprima stanno esattamente dove li disegna il piano (to_bed delle strade vere)",
      not any(not m[6] for m in male), male)

# X2: guasto voluto, anteprima senza girare i punti (0.23.12)
p.set_view_rot(0)
p.invert_x, p.invert_y = False, True
p.zones = [{"forma": "rett", "x": 150, "y": 60, "w": 20, "h": 100, "nome": "muro"}]
w._zg_cache = None
job = w.build_job()
pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=p)
ox, oy = w._preview_offset(job)
q_ok = w.anteprima_reale(job, pv)


class Diritto:
    """Un profilo che non gira niente (come la 0.23.12 dentro con_strade)."""

    def __getattr__(self, k):
        if k == "from_machine_delta":
            return lambda dx, dy: (dx, dy)
        return getattr(p, k)


info = w.ctl.zone_preview(job.lines)
q_rotto = gcode_preview.con_strade(pv, info["strade"], Diritto())
check("X2 guasto voluto «punti non girati» con Y invertita: P1 se ne accorge (giro dentro la zona o saltato)",
      q_ok.saltate == 0 and attraversa(q_ok, ox, oy) == 0
      and (q_rotto.saltate > 0 or attraversa(q_rotto, ox, oy) > 0), (q_rotto.saltate, attraversa(q_rotto, ox, oy)))
q_none = gcode_preview.con_strade(pv, info["strade"], None)
check("P3 senza profilo con_strade fa come prima (nessun giro dei punti)",
      len(q_none.strade) + q_none.saltate == len(info["strade"]))
p.set_view_rot(old[0])
p.view_rot, p.bed_x, p.bed_y, p.invert_x, p.invert_y = old
p.zones = [{"forma": "rett", "x": 150, "y": 60, "w": 20, "h": 100, "nome": "muro"}]
w._zg_cache = None

# ------------------------------------------------------------------ M: scheda simulata, oggetti allineati
c_ = w.ctl
c_.connect_port(SIM_PORT)
c_.sim.speedup = 50
until(lambda: c_.board_settings.get(130) is not None)
c_.home()
until(lambda: c_.homed_once and c_.homed and c_.last_status.get("state") == "Idle", 30)
spin(0.3)
w._zg_cache = None
job = w.build_job()
sim = c_.sim
sim.burn_marks.clear()
fin = []
c_.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
c_.stream_job(job.lines)
until(lambda: fin, 90)
check("M1 il lavoro con la zona parte e finisce sulla scheda simulata", fin and fin[-1][0], fin)
wco = tuple(c_.wco) if getattr(c_, "wco", None) else (0.0, 0.0)
atteso = leggi(job.lines, (0.0, 0.0), wco[:2] if len(wco) >= 2 else (0.0, 0.0))


def lontano(pt):
    best = 1e9
    for a, b in atteso.burns:
        ax, ay, bx, by = a[0], a[1], b[0], b[1]
        L2 = (bx - ax) ** 2 + (by - ay) ** 2
        t = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((pt[0] - ax) * (bx - ax) + (pt[1] - ay) * (by - ay)) / L2))
        best = min(best, math.hypot(pt[0] - ax - t * (bx - ax), pt[1] - ay - t * (by - ay)))
    return best


fuori = [m for m in sim.burn_marks if lontano(m) > 0.3]
check("M2 segni del laser solo sul disegno (nessuno spostato dopo il giro intorno alla zona)",
      sim.burn_marks and not fuori and atteso.burns, (len(sim.burn_marks), len(fuori), fuori[:3]))
c_.disconnect_port()
spin(0.2)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
