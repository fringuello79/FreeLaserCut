# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: camera della testa sui piani piccoli e «Controlla» (issue #35, Longer Ray5 Mini 130 × 140).

Dati di partenza (rapporto FLC-20261207-2238-EAB4, file delle misure e miniature delle foto):
- testa mandata a X 129,914 su un piano di 130 durante la ricerca del puntino (le posizioni erano accettate fra 0 e il
  bordo, senza margine);
- griglia larga 123 mm su un piano largo 130, entrata solo mettendo a mano la testa al centro;
- in ogni foto l'80–90% dei puntini, una a 0,784 (soglia 0,80): il modulo laser copre il basso dell'immagine e il
  riconoscimento delle zone coperte non lo prendeva (cambia luce fra una foto e l'altra). Nelle quattro foto di cui il
  rapporto ha i dati mancano 27 puntini attesi su 298, tutti lì (tests/dati_v2315_puntini_eab4.json: solo numeri);
- «Controlla» diceva sempre «la camera o il supporto si sono mossi», con il peggiore di due numeri diversi.

Il modello del dato: punto del laser sul piano «come si vede», in mm. Zona sicura = piano (o corsa della scheda)
meno un margine = max(1,5 mm, $27 + 1 mm). Regole che le prove controllano con i numeri:
Z. la zona sicura e il margine.
G. griglia e centro: ogni puntino inciso sta nella zona sicura; il centro non si sposta più di quanto il cartone
   permette; sui piani grandi tutto come prima.
M. zone coperte dai puntini mancanti: dati veri, puntini persi a caso, riflesso in una foto sola, troppo coperto.
S. simulatore, piano 130 × 140 con la camera vera di quel rapporto e un pezzo che copre il basso dell'immagine e cambia
   luce: nessuno spostamento fuori dalla zona sicura, calibrazione riuscita; partenze a filo del bordo.
C. «Controlla»: una frase per prova con il suo numero; spostamenti dentro la zona sicura e fuori dalle zone coperte.
F. guasti messi apposta.
Uso: python tests/test_v2315_camera_testa_piani_piccoli.py
"""
import json
import math
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_NO_DIALOGS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import head_camera as hc, head_grid as hg  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def spin(t):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.01)


def until(fn, t=60.0):
    e = time.time() + t
    while time.time() < e and not fn():
        app.processEvents()
        time.sleep(0.02)
    return fn()


def profilo(bx, by, pull=None):
    p = MachineProfile()
    p.bed_x, p.bed_y = float(bx), float(by)
    p.raw_settings = {} if pull is None else {"27": str(pull)}
    return p


# ------------------------------------------------------------------ Z. zona sicura
print("Z. Zona sicura")
p130 = profilo(130, 140, "1.000")
check("Z1 margine = uscita dall'homing ($27) + 1 mm: con $27 = 1 sono 2 mm; zona 2–128 × 2–138",
      hc.safe_margin(p130) == 2.0 and hc.safe_box(p130) == (2.0, 2.0, 128.0, 138.0), hc.safe_box(p130))
check("Z2 senza $27, con $27 = 0, negativo o illeggibile: 1,5 mm",
      [hc.safe_margin(profilo(400, 400, v)) for v in (None, "0", "-3", "x", "")] == [1.5] * 5)
check("Z3 un $27 enorme non toglie mezzo piano: al massimo 6 mm; su un piano minuscolo mai più di un quarto",
      hc.safe_margin(profilo(400, 400, "25")) == 6.0 and hc.safe_margin(profilo(10, 30, "5")) == 2.5)
check("Z4 il punto X 129,914 del rapporto viene riportato a 128; dentro la zona non cambia niente",
      hc.clamp_safe(p130, 129.914, 0.2) == (128.0, 2.0) and hc.clamp_safe(p130, 63.6, 57.75) == (63.6, 57.75))
check("Z5 dentro/fuori: 128 dentro, 128,1 fuori; con un margine in più di 1,5 mm il limite è 126,5",
      hc.in_safe(p130, 128, 138) and not hc.in_safe(p130, 128.1, 50) and hc.in_safe(p130, 126.5, 50, shrink=1.5)
      and not hc.in_safe(p130, 126.6, 50, shrink=1.5))
check("Z6 «laser qui» e foto a mosaico restano come prima: fino al bordo del piano",
      hc.clamp_to_bed(p130, 129.914, -3) == (129.914, 0.0) and hc.clamp_to_bed(p130, 200, 200) == (130.0, 140.0))
st, why = hc.calibration_start((0.0, 0.0), (0.0, 25.0), (130, 140), margin=90, safe=2.0)
check("Z7 punto di partenza proposto per la calibrazione sul 130 × 140, testa nell'angolo: dentro la zona sicura, "
      "con la camera che arriva sopra il puntino", st is not None and hc.in_safe(p130, *st)
      and hc.in_safe(p130, st[0] - 0.0, st[1] - 25.0), (st, why))
st2, why2 = hc.calibration_start((0.0, 0.0), (0.0, 36.5), (40, 40), margin=90, safe=1.5)
st3, _w3 = hc.calibration_start((0.0, 0.0), (0.0, 37.5), (40, 40), margin=90, safe=1.5)
st4, _w4 = hc.calibration_start((0.0, 0.0), (0.0, 37.5), (40, 40), margin=90, safe=0.0)
check("Z8 ultimo tentativo a 1,5 mm dai bordi (prima era a 0 mm): se ci sta lo trova; una camera che ci starebbe "
      "solo a filo del bordo ora viene rifiutata con il motivo",
      st2 is not None and 1.5 - 1e-9 <= st2[0] <= 38.5 + 1e-9 and st2[1] - 36.5 >= 1.5 - 1e-9 and st2[1] <= 38.5 + 1e-9
      and st3 is None and bool(_w3) and st4 is not None, (st2, st3, st4))


# ------------------------------------------------------------------ G. griglia e centro
print("G. Griglia dentro la zona sicura")


def dentro(plan, G, box):
    """Ogni cerchio inciso, con il suo avvicinamento di 0,8 mm, sta nel riquadro? (dalle righe del G-code)"""
    lines = plan.gcode((G[0], G[1], lambda dx, dy: (dx, dy)), 100)
    xs, ys = [], []
    for ln in lines:
        mx, my = re.search(r"X(-?[\d.]+)", ln), re.search(r"Y(-?[\d.]+)", ln)
        if mx:
            xs.append(float(mx.group(1)))
        if my:
            ys.append(float(my.group(1)))
    r = plan.big / 2  # i cerchi G2 hanno il centro nel puntino: il bordo arriva a raggio dal centro
    X = G + plan.pts
    return (min(xs) >= box[0] - 1e-6 and max(xs) <= box[2] + 1e-6 and min(ys) - r >= box[1] - 1e-6
            and max(ys) + r <= box[3] + 1e-6 and X[:, 0].min() - r >= box[0] - 1e-6 and X[:, 0].max() + r <= box[2] + 1e-6)


VIEW, MMPX, SPREAD = (135.13, 75.99), 0.10555, 1.0788  # la camera del rapporto
di_serie, _ = hg.plan_grid(MMPX, VIEW, SPREAD)
check("G0 la griglia di sempre per questa camera: 13 × 7, 86 puntini, larga 123,25 mm (come nel rapporto)",
      (di_serie.nx, di_serie.ny, len(di_serie)) == (13, 7, 86) and abs(di_serie.size[0] - 123.25) < 0.01, di_serie.size)
BOX130 = hc.safe_box(p130)
plan, G, why = hg.place_grid((63.638, 57.75), BOX130, MMPX, VIEW, SPREAD)
check("G1 il caso del rapporto (puntino a X 63,6 su un piano di 130): stessa griglia, centro spostato di 1 mm, tutta "
      "dentro la zona sicura", plan is not None and (plan.nx, plan.ny) == (13, 7) and abs(G[0] - 64.63) < 0.02
      and G[1] == 57.75 and dentro(plan, G, BOX130), (G, why))
x_prima = float((np.array([63.638, 57.75]) + di_serie.pts)[:, 0].min() - di_serie.big / 2)
x_ora = float((G + plan.pts)[:, 0].min() - plan.big / 2)
check("G2 centrata sul puntino, com'era prima, il bordo del primo puntino arrivava a 2,01 mm dal bordo del piano "
      "(«per un pelo»: il numero è quello del rapporto); ora resta a 3 mm: zona sicura più 1 mm",
      abs(x_prima - 2.013) < 0.005 and abs(x_ora - 3.0) < 0.005
      and not dentro(di_serie, np.array([62.5, 57.75]), BOX130), (x_prima, x_ora))
check("G3 i puntini di prova non finiscono sotto un puntino della griglia: il buco li segue",
      float(np.hypot(*((G + plan.pts)[~plan.is_big] - np.array([63.638, 57.75])).T).min()) >= 0.8 * plan.pitch - 1e-6)
male, casi, rifiuti = [], 0, 0
for bx, by, pull in ((130, 140, "1"), (150, 150, None), (200, 200, "2"), (400, 400, None), (1300, 900, "5"),
                     (100, 60, None)):
    pr = profilo(bx, by, pull)
    box = hc.safe_box(pr)
    m = hc.safe_margin(pr)
    punti = [(bx / 2, by / 2), (10, by / 2), (bx - 10, by / 2), (bx / 2, 10), (bx / 2, by - 10), (m, m), (bx - m, by - m),
             (bx / 3, by / 4), (30, 30)]
    for view, mmpx in ((VIEW, MMPX), ((60.0, 45.0), 0.094), ((200.0, 150.0), 0.2)):
        for L0 in punti:
            casi += 1
            pl, Gc, perche = hg.place_grid(L0, box, mmpx, view, 1.0)
            if pl is None:
                rifiuti += 1
                if "non entra nel piano" not in str(perche) and "troppo piccola" not in str(perche):
                    male.append((bx, by, L0, perche))
                continue
            libero = [max(0.0, (hg.CARD_MM[a] - pl.size[a]) / 2 - hg.CARD_SLACK) for a in (0, 1)]
            if not dentro(pl, Gc, box) or pl.nx < 4 or pl.ny < 3 \
                    or any(abs(Gc[a] - L0[a]) > libero[a] + 1e-6 for a in (0, 1)):
                male.append((bx, by, view, L0, tuple(Gc), pl.size))
check(f"G4 matrice: 6 piani × 3 camere × 9 punti di partenza = {casi} casi. Dove la griglia si fa, ogni puntino è "
      "nella zona sicura, almeno 4 × 3, e il centro non si sposta più di quanto il cartone lascia libero; dove non "
      "si fa, lo dice", not male and 0 < rifiuti < casi, (len(male), male[:3], rifiuti))
uguali = True
for bx, by in ((400, 400), (1300, 900)):
    box = hc.safe_box(profilo(bx, by))
    for view, mmpx, sp in ((VIEW, MMPX, SPREAD), ((60.0, 45.0), 0.094, 1.0), ((200.0, 150.0), 0.2, 1.4)):
        a, _ = hg.plan_grid(mmpx, view, sp, hole_r=3.5)
        b, Gb, _w = hg.place_grid((bx / 2, by / 2), box, mmpx, view, sp, hole_r=3.5)
        uguali &= b is not None and np.array_equal(a.pts, b.pts) and tuple(Gb) == (bx / 2, by / 2) \
            and np.array_equal(a.control, b.control)
check("G5 piani grandi, testa lontana dai bordi: griglia e centro identici a prima, puntino per puntino", uguali)
pl, Gc, perche = hg.place_grid((120, 130), BOX130, MMPX, VIEW, SPREAD)
check("G6 puntino nell'angolo del piano piccolo: la griglia non si fa e il messaggio dice di andare verso il centro",
      pl is None and "centro del piano" in str(perche), perche)
pl, Gc, perche = hg.place_grid((30, 30), BOX130, MMPX, VIEW, SPREAD)
check("G7 puntino a 30 mm dai bordi: la griglia si restringe (meno colonne) e resta dentro",
      pl is not None and pl.nx < 13 and pl.nx >= 4 and dentro(pl, Gc, BOX130), (pl and (pl.nx, pl.ny), Gc))

# ------------------------------------------------------------------ M. zone coperte dai puntini mancanti
print("M. Zone coperte dai puntini mancanti")
D = json.load(open(os.path.join(ROOT, "tests", "dati_v2315_puntini_eab4.json"), encoding="utf-8"))
SIZE_R, PITCH_R = tuple(D["size"]), D["pitch_px"]
VERI = [(np.array(s["pred"], float), np.array(s["found"], bool)) for s in D["samples"]]


def in_zona(z, P):
    P = np.atleast_2d(np.asarray(P, float))
    o = np.zeros(len(P), bool)
    for r in z:
        o |= (P[:, 0] >= r[0]) & (P[:, 0] < r[2]) & (P[:, 1] >= r[1]) & (P[:, 1] < r[3])
    return o


def area(z, size):
    return sum((r[2] - r[0]) * (r[3] - r[1]) for r in z) / float(size[0] * size[1])


def visti(samples, z):
    out = []
    for pr, f in samples:
        iz = in_zona(z, pr)
        out.append((float(f.mean()), float((f & ~iz).sum() / max(1, (~iz).sum()))))
    return out


n_att = sum(len(p) for p, _f in VERI)
n_manc = sum(int((~f).sum()) for _p, f in VERI)
check("M0 i dati veri: 4 foto, 298 puntini attesi, 27 mancanti, tutti nella parte bassa dell'immagine (y > 480)",
      (len(VERI), n_att, n_manc) == (4, 298, 27)
      and all(float(p[~f][:, 1].min()) > 480 for p, f in VERI if (~f).any()), (n_att, n_manc))
t0 = time.perf_counter()
zv = hg.missing_zones(VERI, SIZE_R, PITCH_R, margin_px=41)
dt_z = time.perf_counter() - t0
cop = sum(int(in_zona(zv, p[~f]).sum()) for p, f in VERI)
trov = sum(int(in_zona(zv, p[f]).sum()) for p, f in VERI)
check("M1 sui dati veri la zona prende almeno 24 dei 27 puntini mancanti e al più 3 dei 271 trovati",
      cop >= 24 and trov <= 3, (cop, trov))
check("M2 la zona è dove sta il modulo laser nelle foto: in basso (y ≥ 440), fra il 10% e il 22% dell'immagine, e "
      "arriva al bordo inferiore", zv and min(r[1] for r in zv) >= 440 and 0.10 <= area(zv, SIZE_R) <= 0.22
      and max(r[3] for r in zv) == SIZE_R[1], (area(zv, SIZE_R), zv[:2]))
v = visti(VERI, zv)
check("M3 tolta la zona, ogni foto vede almeno il 95% dei puntini che deve vedere (prima: 0,803 la peggiore)",
      min(a for a, _b in v) < 0.81 and all(b >= 0.95 for _a, b in v), v)
check("M4 il conto costa pochi millisecondi", dt_z < 0.2, dt_z)
rng = np.random.default_rng(2315)
esiti = {}
for q in (0.05, 0.10, 0.20):
    con_zona, aiuto = 0, []
    for _ in range(120):
        R = [(p, rng.random(len(p)) > q) for p, _f in VERI]
        zz = hg.missing_zones(R, SIZE_R, PITCH_R, margin_px=41)
        con_zona += bool(zz)
        aiuto.append(max(b - a for a, b in visti(R, zz)))
    esiti[q] = (con_zona / 120.0, float(np.mean(aiuto)))
check("M5 puntini persi a caso (poca luce), senza niente davanti: al 5% mai una zona; al 10% e al 20% la foto più "
      "aiutata guadagna in media meno di un punto percentuale",
      esiti[0.05][0] == 0.0 and esiti[0.10][1] < 0.01 and esiti[0.20][1] < 0.01, esiti)
una = [(p.copy(), np.ones(len(p), bool)) for p, _f in VERI]
p0 = una[0][0]
una[0][1][(p0[:, 0] > 300) & (p0[:, 0] < 700) & (p0[:, 1] > 100) & (p0[:, 1] < 400)] = False
check("M6 un riflesso che cancella dieci e più puntini in UNA foto sola non è un pezzo della macchina: nessuna zona",
      int((~una[0][1]).sum()) >= 8 and hg.missing_zones(una, SIZE_R, PITCH_R) == [], int((~una[0][1]).sum()))
meta = [(p, p[:, 1] < 300) for p, _f in VERI]
check("M7 oltre il 35% dell'immagine senza puntini: non è una zona coperta, sono foto venute male (nessuna zona: la "
      "calibrazione si ferma come prima)", hg.missing_zones(meta, SIZE_R, PITCH_R) == [])
check("M8 con meno di 3 foto da punti diversi, o senza mancanti, niente zone",
      hg.missing_zones(VERI[:2], SIZE_R, PITCH_R) == []
      and hg.missing_zones([(p, np.ones(len(p), bool)) for p, _f in VERI], SIZE_R, PITCH_R) == []
      and hg.missing_zones(VERI, SIZE_R, 0) == [])
rett = (700.0, 0.0, 1100.0, 260.0)  # un pezzo in alto a destra, finto, sugli stessi puntini attesi
finti = [(p, ~((p[:, 0] >= rett[0]) & (p[:, 0] < rett[2]) & (p[:, 1] >= rett[1]) & (p[:, 1] < rett[3]))) for p, _f in VERI]
zf = hg.missing_zones(finti, SIZE_R, PITCH_R, margin_px=41)
yy, xx = np.mgrid[0:SIZE_R[1]:8, 0:SIZE_R[0]:8]
pts = np.stack([xx.ravel(), yy.ravel()], axis=1).astype(float)
vero = (pts[:, 0] >= rett[0]) & (pts[:, 0] < rett[2]) & (pts[:, 1] >= rett[1]) & (pts[:, 1] < rett[3])
stim = in_zona(zf, pts)
iou = float((vero & stim).sum() / max(1, (vero | stim).sum()))
check("M9 un pezzo finto in un altro punto dell'immagine (in alto a destra): la zona trovata lo ricalca (intersezione "
      "su unione ≥ 0,6) e arriva al bordo in alto", iou >= 0.6 and min(r[1] for r in zf) == 0.0, iou)

# ------------------------------------------------------------------ S. simulatore, piano 130 × 140
print("S. Simulatore: piano 130 × 140, camera del rapporto")
SIZE = (1280, 720)
PAR = {"A": [[-76.858912, -1.438548], [-1.172844, 77.701085]], "t": [3.807479, -25.069514],
       "g": [-0.023422, -0.03255], "k1": 0.169352, "k2": 0.147557, "q": [0.060457, 0.003024]}
VERA = hg.params_model({k: (np.array(v, float) if isinstance(v, list) else v) for k, v in PAR.items()}, SIZE)
PEZZO = [(350, 500, 1000, 720, 120)]  # il modulo laser: basso dell'immagine, circa il 15%
c = GrblController()
c.sim_travel = (130.0, 140.0)
prof = profilo(130, 140, "1.000")
c.connect_port(SIM_PORT)
spin(2.0)
c.sim.settings[27] = "1.000"
c.home()
until(lambda: c.homed, 20)
spin(1.0)
c.send_line("$$")
spin(1.0)
c.sim.speedup = 60
prof.negative_space = c.sim.negative
BOX = hc.safe_box(prof, c)
check("S0 il simulatore ha la corsa 130 × 140 con i limiti software; zona sicura 2–128 × 2–138",
      c.soft_limits() == (130.0, 140.0) and BOX == (2.0, 2.0, 128.0, 138.0), (c.soft_limits(), BOX))
mandate = []
c.line_sent.connect(mandate.append)
lavori = []


def vai(at):
    mx, my = prof.to_machine(*at)
    c.goto_machine(mx, my, 6000)
    until(lambda: c.last_status.get("state") == "Idle", 20)
    spin(0.5)


def spostamenti():
    """Tutti i punti dove la testa è stata mandata (piano, mm): gli spostamenti $J e le righe dei lavori incisi."""
    out = []
    for ln in mandate:
        m_ = re.match(r"\$J=G53 G21 X(-?[\d.]+) Y(-?[\d.]+)", ln)
        if m_:
            out.append(prof.to_bed(float(m_.group(1)), float(m_.group(2))))
    wx, wy = c.wco[0], c.wco[1]
    for job in lavori:
        x = y = None
        for ln in job:
            mx, my = re.search(r"X(-?[\d.]+)", ln), re.search(r"Y(-?[\d.]+)", ln)
            if mx:
                x = float(mx.group(1))
            if my:
                y = float(my.group(1))
            if (mx or my) and x is not None and y is not None:
                out.append(prof.to_bed(x + wx, y + wy))
    return np.array(out, float).reshape(-1, 2)


_stream = c.stream_job


def stream_spia(lines, *a, **k):
    lavori.append(list(lines))
    return _stream(lines, *a, **k)


c.stream_job = stream_spia
camere = []


def camera(**kw):
    while camere:
        camere.pop().close()
    kw.setdefault("occlude", PEZZO)
    kw.setdefault("occlude_change", 0.25)
    cam_ = hc.SimHeadCamera(c.sim, profile=prof, model=kw.pop("vera", VERA), size=SIZE, dot_r=0.25, beyond=185, **kw)
    camere.append(cam_)
    spin(0.3)
    return cam_


def calibra(at, **kw):
    c.sim.burn_marks.clear()
    cam_ = camera(**kw)
    vai(at)
    mandate.clear()
    lavori.clear()
    cal = hg.HeadGridCalibration(c, cam_, prof, 25.0, guess=tuple(VERA.offset), moves=True, wait_stable=1.0)

    def onesta(p):
        L = hc.head_on_bed(c, prof)
        t_ = VERA.bed_to_img(L, [cal.mark_bed])[0]
        cal.confirm(bool(np.hypot(*(np.asarray(p) - t_)) < 8))
    cal.need_confirm.connect(onesta)
    cal.need_click.connect(lambda _t: cal.cancel())
    cal.need_height.connect(lambda _t: cal.height_answer(None))
    cal.need_choice.connect(lambda _t: cal.choose(True))
    res = {}
    cal.finished.connect(lambda m_, msg: res.update(m=m_, msg=msg))
    cal.start()
    until(lambda: "msg" in res, 600)
    spin(0.5)
    return res.get("m"), res.get("msg", "tempo scaduto"), cal


def tutti_dentro(pts, box=BOX, tol=0.002):
    return len(pts) > 0 and bool(np.all((pts[:, 0] >= box[0] - tol) & (pts[:, 0] <= box[2] + tol)
                                        & (pts[:, 1] >= box[1] - tol) & (pts[:, 1] <= box[3] + tol)))


def fuori(pts, box=BOX):
    if not len(pts):
        return None
    return (round(float(pts[:, 0].min()), 3), round(float(pts[:, 0].max()), 3), round(float(pts[:, 1].min()), 3),
            round(float(pts[:, 1].max()), 3))


m1, msg1, cal1 = calibra((63.638, 57.75))
r1 = cal1.report
pts1 = spostamenti()
check("S1 il caso del rapporto (testa a X 63,6 Y 57,8, pezzo che copre il basso dell'immagine e cambia luce): la "
      "calibrazione riesce", m1 is not None and r1.get("quality", {}).get("max_mm", 9) < 0.5, msg1[:200])
check(f"S2 tutti i {len(pts1)} punti dove la testa è stata mandata (spostamenti e griglia incisa) stanno nella zona "
      "sicura 2–128 × 2–138", len(pts1) > 300 and tutti_dentro(pts1), fuori(pts1))
gs = r1.get("grid_shift") or (9, 9)
check("S3 la griglia è larga 123 mm e il suo centro è stato spostato di 1 mm per farla entrare",
      abs((r1.get("plan_size") or (0, 0))[0] - 123.24) < 0.1 and abs(gs[0] - 0.98) < 0.05 and gs[1] == 0.0,
      (r1.get("plan_size"), gs))
sb, sa = r1.get("seen_before_occluded") or [], r1.get("seen") or []
check("S4 come nel rapporto vero: il riconoscimento di prima non trova il pezzo (cambia luce) e almeno una foto è "
      "sotto la soglia di 0,80", r1.get("occluded_static") == [] and sb and min(sb) < 0.80, (r1.get("occluded_static"), sb))
zm = r1.get("occluded_missing") or []
yy, xx = np.mgrid[0:SIZE[1]:8, 0:SIZE[0]:8]
pts = np.stack([xx.ravel(), yy.ravel()], axis=1).astype(float)
vero = (pts[:, 0] >= 350) & (pts[:, 0] < 1000) & (pts[:, 1] >= 500)
stim = in_zona(zm, pts)
iou1 = float((vero & stim).sum() / max(1, (vero | stim).sum()))
check("S5 la zona trovata dai puntini mancanti ricalca il pezzo vero (intersezione su unione ≥ 0,7)", iou1 >= 0.7, iou1)
kinds = r1.get("shot_kinds") or []
zone_dopo = [s_ for s_, k_ in zip(sa, kinds) if k_ == "zone"]
check("S6 tolta quella zona le foto delle quattro zone passano tutte (≥ 0,85) e la zona resta nel modello salvato",
      len(zone_dopo) == 4 and min(zone_dopo) >= 0.85 and m1 is not None and len(m1.occluded) == len(zm) > 0,
      (sa, len(zm)))
err = hg.model_errors_px(m1, r1["obs_ctl"]) if m1 is not None else np.array([99.0])
check("S7 il modello trovato è quello vero: sui punti di controllo entro 2 pixel",
      float(np.max(err)) < 2.0, float(np.max(err)))

# partenze a filo del bordo
m2, msg2, cal2 = calibra((0.0, 70.0))
pts2 = spostamenti()
check("S8 partenza a filo del bordo sinistro (X 0): per prima cosa la testa entra nella zona sicura; nessun punto "
      "comandato fuori, e il puntino è stato inciso dove la testa è davvero (X 2)",
      tutti_dentro(pts2) and cal2.mark_bed is not None and abs(cal2.mark_bed[0] - 2.0) < 0.01
      and (m2 is not None or bool(msg2)), (fuori(pts2), cal2.mark_bed))
m2b, msg2b, cal2b = calibra((6.0, 70.0))
pts2b = spostamenti()
check("S9 partenza a 6 mm dal bordo: lì la griglia non entra, la calibrazione si ferma prima di inciderla e dice di "
      "andare verso il centro; nessun punto fuori", m2b is None and "centro del piano" in msg2b
      and not any(len(j) > 60 for j in lavori) and tutti_dentro(pts2b), (msg2b[:160], fuori(pts2b)))
m3, msg3, cal3 = calibra((100.0, 110.0))
pts3 = spostamenti()
check("S10 partenza verso l'angolo (X 100, Y 110): riesce o si ferma con un motivo, ma mai un punto fuori dalla zona "
      "sicura", tutti_dentro(pts3) and (m3 is not None or bool(msg3)), (fuori(pts3), msg3[:120]))

# ------------------------------------------------------------------ C. «Controlla»
print("C. «Controlla»")


def controlla(model, at, dot=False, **kw):
    cam_ = camera(**kw)
    vai(at)
    mandate.clear()
    lavori.clear()
    job = hg.HeadCheckJob(c, cam_, prof, model, dot=dot, power_pct=25.0)
    res = {}
    job.finished.connect(lambda r_, msg: res.update(r=r_, msg=msg))
    job.start()
    until(lambda: "msg" in res, 180)
    spin(0.3)
    return res.get("r"), res.get("msg", "tempo scaduto")


buono = m1 if m1 is not None else VERA
r, msg = controlla(buono, (65.0, 70.0))
check("C1 camera a posto: «ancora buona», con lo scarto in mm e in pixel e il numero degli spostamenti",
      r is not None and r["ok"] and r["moves_ok"] is True and "ancora buona" in msg and "spostamenti" in msg
      and len(r["errors_px"]) >= 3, (r, msg))
pc = spostamenti()
versi = {(round(mv["dx"]) > 0, round(mv["dx"]) < 0, round(mv["dy"]) > 0, round(mv["dy"]) < 0)
         for mv in (r["moves"] if r else [])}
check("C2 spostamenti di prova in versi diversi, ognuno da dove si è partiti (prima il terzo riportava la testa al "
      "via), tutti nella zona sicura; alla fine la testa torna al punto di partenza",
      r is not None and len(r["moves"]) >= 3 and len(versi) == len(r["moves"]) and tutti_dentro(pc)
      and float(np.hypot(*(hc.head_on_bed(c, prof) - np.array([65.0, 70.0])))) < 0.05
      and all(math.hypot(mv["dx"], mv["dy"]) >= hg.HeadCheckJob.MIN_STEP - 0.01 for mv in r["moves"]),
      (r and r["moves"], fuori(pc)))
mezzo = int(min(SIZE) // 8)


def tocca(mv):
    px, py = mv["pred"]
    return any(x0 < px + mezzo and x1 > px - mezzo and y0 < py + mezzo and y1 > py - mezzo
               for x0, y0, x1, y1 in buono.occluded)


check("C3 il riquadro seguito non tocca mai la zona coperta dal pezzo (verso il pezzo lo spostamento si accorcia o "
      "si salta)", r is not None and len(buono.occluded) > 0 and not any(tocca(mv) for mv in r["moves"]),
      r and r["moves"])
storta = VERA.copy()
storta.A = storta.A * 1.02
storta._refresh()
r, msg = controlla(buono, (65.0, 70.0), vera=storta)
check("C4 scala cambiata del 2% (camera più bassa): non tornano gli SPOSTAMENTI, con il loro numero; lo dice e dice "
      "di rifare la calibrazione", r is not None and not r["ok"] and r["moves_ok"] is False and r["dot_ok"] is None
      and "Spostando la testa" in msg and "Rifai" in msg and "laser e camera" not in msg, (r, msg))
urtata = VERA.copy()
urtata.t = urtata.t + np.array([1.0, 0.0])
urtata._refresh()
r, msg = controlla(buono, (65.0, 70.0), vera=urtata)
check("C5 camera urtata di 1 mm, senza puntino: gli spostamenti tornano (da soli non possono vederlo)",
      r is not None and r["ok"] and r["moves_ok"] is True, (r, msg))
c.sim.burn_marks.clear()
r, msg = controlla(buono, (65.0, 70.0), dot=True, vera=urtata)
check("C6 la stessa con il puntino: gli spostamenti tornano, il PUNTINO no (circa 1 mm); il messaggio dà i due "
      "numeri e parla della distanza fra laser e camera", r is not None and not r["ok"] and r["moves_ok"] is True
      and r["dot_ok"] is False and 0.6 < r["dot_mm"] < 1.4 and "ancora buona" in msg and "laser e camera" in msg
      and "Rifai" in msg, (r, msg))
pd = spostamenti()
check("C7 anche con il puntino tutti i punti comandati stanno nella zona sicura", tutti_dentro(pd), fuori(pd))
c.sim.burn_marks.clear()
r, msg = controlla(buono, (66.0, 72.0), dot=True)
check("C8 camera a posto, con il puntino: tutte e due le prove buone, ognuna con il suo numero",
      r is not None and r["ok"] and r["moves_ok"] is True and r["dot_ok"] is True and r["dot_mm"] < 0.3
      and "ancora buona" in msg and "puntino inciso è dove la camera lo aspetta" in msg, (r, msg))
c.sim.burn_marks.clear()
r, msg = controlla(buono, (66.0, 76.0), dot=True, vera=storta)
check("C9 scala cambiata, con il puntino: non tornano gli spostamenti; del puntino dice com'è andato",
      r is not None and not r["ok"] and r["moves_ok"] is False and r["dot_ok"] is not None
      and "Spostando la testa" in msg and "puntino" in msg and msg.count("Rifai") == 1, (r, msg))
# una calibrazione «col puntino» (senza lente): buona al centro, sbagliata lontano dal centro, come quella del rapporto
vecchia = hc.HeadModel(VERA.M, VERA.offset, SIZE)
r, msg = controlla(vecchia, (65.0, 70.0), occlude=[])
check("C10 calibrazione vecchia «col puntino» con questa lente: gli spostamenti non tornano e il messaggio lo "
      "spiega (precisa al centro, meno lontano dal centro)", r is not None and r["moves_ok"] is False
      and "col puntino" in msg and "Rifai" in msg, (r, msg))
r, msg = controlla(buono, (4.0, 60.0))
pe = spostamenti()
check("C11 partenza a 4 mm dal bordo sinistro: verso il bordo non c'è spazio e lo spostamento non si fa; gli altri "
      "sì, nessun punto fuori dalla zona sicura", r is not None and tutti_dentro(pe) and len(r["moves"]) >= 2
      and all(mv["dx"] >= -0.01 for mv in r["moves"]), (fuori(pe), r, msg))
r, msg = controlla(buono, (3.0, 3.0))
check("C11b nell'angolo, dove la camera guarda fuori dal piano: un motivo chiaro e nessuno spostamento di prova",
      r is None and bool(msg) and len(spostamenti()) == 0, (msg, fuori(spostamenti())))
c.sim.burn_marks.clear()
r, msg = controlla(buono, (65.0, 136.0), dot=True)
pb = spostamenti()
check("C12 con il puntino, dove la camera non arriva sopra il punto del laser (bordo in alto): nessun puntino "
      "inciso, e il messaggio dice di spostarsi, non che la camera si è mossa", r is None and "Nessun puntino" in msg
      and not lavori and tutti_dentro(pb), (msg, len(lavori), fuori(pb)))

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti voluti")
vero_margine = hc.safe_margin
hc.safe_margin = lambda p: 0.0
try:
    r, msg = controlla(buono, (128.9, 138.9))
    pg = spostamenti()
finally:
    hc.safe_margin = vero_margine
r, msg = controlla(buono, (128.9, 138.9))
pg2 = spostamenti()
check("F1 tolto il margine, «Controlla» da X 128,9 lascia la testa oltre 128: la prova lo vede; con il margine no",
      len(pg) > 0 and float(pg[:, 0].max()) > 128.5 and tutti_dentro(pg2) and float(pg2[:, 0].max()) <= 128.002,
      (fuori(pg), fuori(pg2)))
vera_zona = hg.missing_zones
hg.missing_zones = lambda *a, **k: []
try:
    mF, msgF, calF = calibra((63.638, 57.75))
finally:
    hg.missing_zones = vera_zona
saF = calF.report.get("seen") or [1.0]
check("F2 senza le zone dai puntini mancanti il caso del rapporto torna com'era: almeno una foto sotto 0,80 (o "
      "calibrazione da rifare)", min(saF) < 0.80 or mF is None, (saF, msgF[:120]))
vera_place = hg.place_grid


def come_prima(L0, box, mmpx, view, spread=1.0, hole_r=0.0, card=hg.CARD_MM):
    pl_, why_ = hg.plan_grid(mmpx, view, spread, hole_r)
    return pl_, (None if pl_ is None else np.asarray(L0, float)), why_


hg.place_grid = come_prima
try:
    plF, GF, _w = hg.place_grid((58.0, 57.75), BOX, MMPX, VIEW, SPREAD)
finally:
    hg.place_grid = vera_place
plV, GV, _w = hg.place_grid((58.0, 57.75), BOX, MMPX, VIEW, SPREAD)
check("F3 con la griglia centrata sul puntino come prima (puntino a X 58), la prova G vede i puntini fuori dal "
      "piano (X negativa); con la regola nuova sono dentro", plF is not None and not dentro(plF, GF, BOX)
      and float((GF + plF.pts)[:, 0].min()) < 0 and plV is not None and dentro(plV, GV, BOX))
check("F4 laser spento alla fine di tutto", c.sim.power == 0)
while camere:
    camere.pop().close()

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
