# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.19 — «Calibra gli assi»: il lavoro che incide i segni da misurare.

Quattro righe sottili lunghe 20 mm: due per l'asse X della macchina, a `dist_x` mm una dall'altra, e due per l'asse Y.
Si misura fra i centri delle due righe dello stesso asse.

Il dato. Tutto si decide nelle coordinate della MACCHINA (mm della scheda): $100 è dell'asse X della scheda, non del
lato orizzontale del piano come lo si vede (con il piano ruotato sono diversi). Le righe partono dal punto vicino
all'angolo dell'homing (`profile.home_point`, 10 mm dai bordi) e vanno verso il centro del piano.
Ogni riga si raggiunge dalla stessa parte: a 5 mm prima lungo l'asse misurato, poi G1 a laser spento e lento
(300 mm/min) fino al punto, poi si incide muovendo SOLO l'altro asse. Così il gioco delle cinghie è uguale per le due
righe e non entra nella misura.
1.0: gli spostamenti a vuoto (andata a ogni riga, ritorno al riposo) non sono più G0, che va alla velocità massima
della scheda: G1 a laser spento alla velocità dei movimenti automatici (`giri.velocita`, 3000 mm/min al massimo e mai
oltre la scheda). Un passo perso fra una riga e l'altra falserebbe proprio la misura che si sta facendo.
Inizio e fine come la prova della scansione (core/scan_test.py): G90 G21, M5 S0, G55 (o G54 con `no_g55`), aria del
profilo, M4 S0; alla fine M5, aria spenta, testa al punto di riposo, G54. Niente G91 e niente righe «$».
"""
import time
from dataclasses import dataclass

from PySide6.QtCore import QRectF

from . import calibra_assi as CA
from .. import giri
from .gcode import GcodeJob, LayerStats
from freelasercut.i18n import tr  # noqa: E402

LUNGHEZZA = 20.0  # mm di ogni riga
AVVICINAMENTO = 5.0  # mm prima della riga, lungo l'asse misurato
LENTO = 300.0  # mm/min dell'ultimo tratto a laser spento
STACCO_Y = 30.0  # le righe di Y partono 30 mm più in là delle righe di X (non si toccano)
SPOSTAMENTI = {"prima": 0.0, "seconda": 25.0, "verifica": 50.0}


@dataclass
class Spec:
    dist_x: float = 300.0
    dist_y: float = 300.0
    potenza: float = 30.0  # %
    velocita: float = 1000.0  # mm/min
    lunghezza: float = LUNGHEZZA
    assi: tuple = ("X", "Y")
    spostamento: float = 0.0  # mm di lato: seconda prova 25, verifica 50 (le righe non si sovrappongono)


def versi(profile):
    """Verso (+1/−1) degli assi della macchina dall'angolo dell'homing verso il centro del piano."""
    hx, hy = profile.to_machine(*profile.home_point(10.0))
    cx, cy = profile.to_machine(float(profile.bed_x) / 2.0, float(profile.bed_y) / 2.0)
    return (1.0 if cx >= hx else -1.0), (1.0 if cy >= hy else -1.0)


def righe(spec, profile):
    """Le righe da incidere in coordinate MACCHINA: [(asse misurato, (mx0, my0), (mx1, my1))]. L'inizio è il punto da
    cui parte l'incisione (raggiunto dalla parte dell'angolo dell'homing)."""
    hx, hy = profile.to_machine(*profile.home_point(10.0))
    sx, sy = versi(profile)
    s, l = float(spec.spostamento), float(spec.lunghezza)
    out = []
    if "X" in spec.assi:
        for k in (0, 1):
            x = hx + sx * k * float(spec.dist_x)
            out.append(("X", (x, hy + sy * s), (x, hy + sy * (s + l))))
    if "Y" in spec.assi:
        for k in (0, 1):
            y = hy + sy * (STACCO_Y + k * float(spec.dist_y))
            out.append(("Y", (hx + sx * s, y), (hx + sx * (s + l), y)))
    return out


def _dentro(profile, pts):
    w, h = float(profile.bed_x), float(profile.bed_y)
    for mx, my in pts:
        u, v = profile.to_bed(mx, my)
        if not (-0.01 <= u <= w + 0.01 and -0.01 <= v <= h + 0.01):
            return False
    return True


def build(spec, profile):
    """-> GcodeJob oppure None se le righe (con l'avvicinamento) non stanno nel piano o i dati non valgono."""
    t0 = time.time()
    try:
        dx, dy, pw, f = float(spec.dist_x), float(spec.dist_y), float(spec.potenza), float(spec.velocita)
    except (TypeError, ValueError):
        return None
    if not (dx >= 20.0 and dy >= 20.0 and 0.0 < pw <= 100.0 and f > 0) or not spec.assi:
        return None
    rr = righe(spec, profile)
    sx, sy = versi(profile)
    punti = []
    for asse, a, b in rr:
        prima = (a[0] - sx * AVVICINAMENTO, a[1]) if asse == "X" else (a[0], a[1] - sy * AVVICINAMENTO)
        punti += [prima, a, b]
    if not _dentro(profile, punti):
        return None
    no55 = bool(getattr(profile, "no_g55", False))
    off = tuple(getattr(profile, "wcs_offset", (0.0, 0.0))) if no55 else (0.0, 0.0)
    smax = float(profile.s_max or 1000.0)
    s_val = round(pw / 100.0 * smax, 1)
    L = [tr("; FreeLaserCut — calibrazione degli assi (segni da misurare)"), "G90 G21", "M5 S0"]
    L += ["G54"] if no55 else ["G10 L2 P2 X0 Y0", "G55"]
    on, off_air = profile.air_cmds() if hasattr(profile, "air_cmds") else ("M8", "M9")
    if on:
        L.append(on)
    L.append("M4 S0")

    def xy(p):
        return f"X{p[0] - off[0]:.3f} Y{p[1] - off[1]:.3f}"

    vuoto = giri.velocita(profile)
    for asse, a, b in rr:
        prima = (a[0] - sx * AVVICINAMENTO, a[1]) if asse == "X" else (a[0], a[1] - sy * AVVICINAMENTO)
        L.append(f"G1 {xy(prima)} F{vuoto:.0f} S0")
        L.append(f"G1 {xy(a)} F{LENTO:.0f} S0")
        altro = f"Y{b[1] - off[1]:.3f}" if asse == "X" else f"X{b[0] - off[0]:.3f}"
        L.append(f"G1 {altro} F{f:.0f} S{s_val:g}")
        L.append("S0")
    L.append("M5 S0")
    if off_air:
        L.append(off_air)
    rx, ry = profile.to_machine(*(profile.rest_point() if hasattr(profile, "rest_point") else (0.0, 0.0)))
    L.append(f"G1 X{rx - off[0]:.3f} Y{ry - off[1]:.3f} F{vuoto:.0f} S0")
    L.append("G54")
    job = GcodeJob()
    job.lines = L
    bed = [profile.to_bed(*p) for _a, p0, p1 in rr for p in (p0, p1)]
    us, vs = [p[0] for p in bed], [p[1] for p in bed]
    job.bounds = QRectF(min(us), min(vs), max(us) - min(us), max(vs) - min(vs))
    tutti = [profile.to_bed(*p) for p in punti]
    mu, mv = [p[0] for p in tutti], [p[1] for p in tutti]
    job.motion_bounds = QRectF(min(mu), min(mv), max(mu) - min(mu), max(mv) - min(mv))
    job.layers.append(LayerStats(0, tr("calibrazione degli assi"), "line", len(rr), len(rr) * float(spec.lunghezza), 0, f, pw))
    mx0, my0 = profile.to_machine(0.0, 0.0)
    job.out_to_bed = (-mx0 + off[0], -my0 + off[1])
    from .. import gcode_preview
    from .gcode import orient_job_preview

    job.preview = gcode_preview.parse(job.lines, profile=profile)
    orient_job_preview(job, profile, lambda u, v: (profile.to_machine(u, v)[0] - off[0], profile.to_machine(u, v)[1] - off[1]))
    job.seconds = job.preview.seconds
    job.gen_ms = (time.time() - t0) * 1000
    job.calibra_assi = {"dist": (dx, dy), "assi": tuple(spec.assi), "spostamento": float(spec.spostamento)}
    return job


def distanze(profile, strumento="righello"):
    """Distanze di serie fra le righe (X, Y): la più lunga che sta nella corsa (CA.distanza_prova); con il calibro al
    massimo 150 mm (i calibri comuni arrivano a 150). None per un asse senza corsa sufficiente."""
    tx, ty = profile.travel()
    out = []
    for corsa, extra in ((tx, 0.0), (ty, STACCO_Y)):
        d = CA.distanza_prova(float(corsa) - extra)
        if d is not None and strumento == "calibro":
            d = min(d, 150.0)
        out.append(d)
    return tuple(out)
