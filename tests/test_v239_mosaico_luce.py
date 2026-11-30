# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9 (Ale, 30/11/2026: «mosaico omogeneo»). Nella foto del piano a mosaico si vedeva il riquadro di ogni
foto: la luce cala verso i bordi dell'immagine (lente, anello di luce che viaggia con la camera) e la camera cambia
esposizione e bianco fra una foto e l'altra. Ora la mappa della luce e il guadagno di ogni foto si ricavano dalle zone
che due foto hanno in comune, ogni foto viene corretta e i toni lenti si sfumano largo; i dettagli restano a giunta
stretta.

Foto finte con la camera simulata (lente e inclinazione vere), a cui la prova aggiunge una luce conosciuta: caduta
verso i bordi, centro della luce spostato, guadagno diverso per ogni foto, bianco che cambia.
(A) materiale tutto uguale: prima a riquadri, ora piatto; (B) materiale con trama e righe: i toni lenti tornano quelli
veri, i dettagli restano al loro posto e le righe non si sdoppiano; (C) senza difetti di luce il mosaico è quello di
prima; (D) le differenze vere del materiale restano (metà scuro, metà chiaro); (E) un riflesso bruciato in una foto non
rovina il conto; (F) una foto sola o foto senza zone in comune: niente correzione, e si dice perché; (G) tempi;
(H) guasti messi apposta.
Uso: python tests/test_v239_mosaico_luce.py
"""
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import head_camera as hc, head_grid as hg  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


SIZE = (640, 480)
BED = (300, 200)
ZONA = (70, 40, 230, 160)
PPM = 4.0


class FakeSim:
    settings = {130: 300.0, 131: 200.0}
    burn_marks = []
    is_open = True
    state = "Idle"
    power = 0
    pos = [0.0, 0.0, 0.0]

    def to_bed(self, x, y):
        return (x, y)


fs = FakeSim()
tm = hg.camera_model(SIZE, 0.12, angle=10, offset=(5, 30), tilt=2, k1=-0.15, k2=0.03, q=(0.01, 0.0))
cam = hc.SimHeadCamera(fs, model=tm, size=SIZE, seed=5)
cam.close()
MATERIALE = cam.material.copy()
yy, xx = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(np.float32)
U, V = (xx - SIZE[0] / 2) / (SIZE[0] / 2), (yy - SIZE[1] / 2) / (SIZE[1] / 2)
# la luce «vera» dentro l'immagine: cala verso i bordi, e il suo centro non è il centro dell'immagine
LUCE = np.exp(-0.30 * (U * U + V * V) - 0.10 * (U * U + V * V) ** 2 + 0.08 * U * V - 0.05 * U ** 3)


def foto(L, k, luce=True, guadagni=True, rumore=1.2, riflesso=False):
    fs.pos = [L[0], L[1], 0.0]
    f = cam._grab().astype(np.float32)
    rnd = np.random.default_rng(100 + k)
    if luce:
        f *= LUCE[..., None]
    if guadagni:
        g = 1.0 + 0.16 * math.sin(1.7 * k + 0.4)  # esposizione che cambia da una foto all'altra
        wb = np.array([1.0 + 0.05 * math.sin(0.9 * k), 1.0, 1.0 - 0.06 * math.sin(1.3 * k + 1.0)])  # bianco (B, G, R)
        f *= g * wb
    if riflesso:
        cv2.circle(f, (430, 170), 55, (255, 255, 255), -1)
    f += rnd.normal(0, rumore, f.shape)
    return np.clip(f, 0, 255).astype(np.uint8)


def mosaico(uniforme=True, zona=ZONA, sovr=0.3, quali=None, **kw):
    hc.Mosaic.UNIFORM = uniforme
    m = hc.Mosaic(BED, PPM)
    pts = hc.mosaic_positions(zona, tm.view_mm(), sovr)
    for k, P in enumerate(pts):
        if quali is not None and k not in quali:
            continue
        L = tm.head_for_camera(P)
        m.add(foto(L, k, riflesso=(kw.get("riflesso") == k), **{a: b for a, b in kw.items() if a != "riflesso"}),
              tm, L)
    out = m.image()
    hc.Mosaic.UNIFORM = True
    return m, out


def ritaglio(img, zona=ZONA, margine=6.0):
    x0, y0, x1, y1 = zona
    return img[int((BED[1] - y1 + margine) * PPM):int((BED[1] - y0 - margine) * PPM),
               int((x0 + margine) * PPM):int((x1 - margine) * PPM)]


def grigio(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)


def vero(zona=ZONA):
    ref = cv2.resize(cam.material, (int(BED[0] * PPM), int(BED[1] * PPM)), interpolation=cv2.INTER_AREA)
    return ritaglio(ref, zona)


def toni_lenti(a, b):
    """Scarto dei toni lenti fra il mosaico e il materiale vero: deviazione del rapporto sfocato (3 mm), in %."""
    ra = cv2.GaussianBlur(grigio(a), (0, 0), 3 * PPM)
    rb = cv2.GaussianBlur(grigio(b), (0, 0), 3 * PPM)
    r = ra / np.maximum(rb, 1.0)
    return float(100 * r.std() / r.mean())


N_FOTO = len(hc.mosaic_positions(ZONA, tm.view_mm(), 0.3))

# ------------------------------------------------------------------------------------------------ (A) tutto uguale
cam.material[:] = 150
m_old, old = mosaico(False)
m_new, new = mosaico(True)
g_old, g_new = grigio(ritaglio(old)), grigio(ritaglio(new))
p_old, p_new = 100 * g_old.std() / g_old.mean(), 100 * g_new.std() / g_new.mean()
check(f"A0 la prova usa abbastanza foto ({N_FOTO}) e la luce finta è forte (ai bordi cala di oltre il 25 %)",
      N_FOTO >= 6 and LUCE.min() < 0.75, (N_FOTO, float(LUCE.min())))
check("A1 materiale tutto uguale, mosaico com'era: si vedono i riquadri (luminosità che cambia di oltre il 5 %)",
      p_old > 5.0, p_old)
check("A2 con la luce pareggiata il materiale uguale torna piatto (sotto l'1,5 %)", p_new < 1.5 and m_new.light["ok"],
      (p_new, m_new.light))
giunta_old = float(np.abs(np.diff(cv2.GaussianBlur(g_old, (0, 0), 2), axis=1)).max())
giunta_new = float(np.abs(np.diff(cv2.GaussianBlur(g_new, (0, 0), 2), axis=1)).max())
check("A3 il gradino più forte fra due pixel vicini (la giunta che si vedeva) scende almeno a un quinto",
      giunta_new < giunta_old / 5 and giunta_new < 1.0, (giunta_old, giunta_new))
bgr = ritaglio(new).reshape(-1, 3).astype(np.float32)
check("A4 anche il colore è pareggiato (il bianco che cambiava da una foto all'altra): i tre colori restano uguali "
      "fra loro entro l'1,5 %", float(np.abs(bgr.mean(axis=0) / bgr.mean() - 1).max()) < 0.015
      and float((bgr[:, 2] / np.maximum(bgr[:, 0], 1)).std()) < 0.02,
      (bgr.mean(axis=0), float((bgr[:, 2] / np.maximum(bgr[:, 0], 1)).std())))
check("A5 la luminosità media resta quella di prima (la correzione non schiarisce né scurisce tutto: entro il 12 %)",
      abs(g_new.mean() / g_old.mean() - 1) < 0.12, (g_old.mean(), g_new.mean()))
vero_span = float(np.log(LUCE).max() - np.log(LUCE).min())
check("A6 la mappa trovata corregge quanto la luce finta (stessa escursione in logaritmo, entro il 25 %)",
      abs(m_new.light["span"] / vero_span - 1) < 0.25 and m_new.light["samples"] > 500,
      (m_new.light["span"], vero_span, m_new.light["samples"]))

# ------------------------------------------------------------------------------------------------ (B) trama e righe
cam.material[:] = MATERIALE
th = cam.material.shape[0]
for x in range(80, 225, 7):
    cv2.line(cam.material, (int(x * 8), 0), (int(x * 8), th), (30, 30, 30), 3)
m_old, old = mosaico(False)
m_new, new = mosaico(True)
ref = vero()
t_old, t_new = toni_lenti(ritaglio(old), ref), toni_lenti(ritaglio(new), ref)
check("B1 materiale con trama: i toni lenti del mosaico com'era si scostano dal vero di oltre il 5 %", t_old > 5.0,
      t_old)
check("B2 con la luce pareggiata lo scarto dei toni lenti scende sotto il 2 %, almeno tre volte meno",
      t_new < 2.0 and t_new < t_old / 3, (t_old, t_new))
mine = grigio(ritaglio(new))
res = cv2.matchTemplate(mine[8:-8, 8:-8], grigio(ref), cv2.TM_CCOEFF_NORMED)
_a, sc, _b, loc = cv2.minMaxLoc(res)
check("B3 i dettagli sono al loro posto (sotto 0,3 mm) e uguali al materiale vero",
      math.hypot(loc[0] - 8, loc[1] - 8) / PPM < 0.3 and sc > 0.85, (loc, sc))
prof = mine.mean(axis=0)
x0 = ZONA[0] + 6.0
cols = [int((x - x0) * PPM) for x in range(80, 225, 7) if 4 < (x - x0) * PPM < mine.shape[1] - 12]
widths = []
for cx in cols:
    seg = prof[max(0, cx - 10):cx + 10]
    widths.append(int((seg < seg.min() + 0.5 * (np.median(prof) - seg.min())).sum()))
check("B4 giunte nette: le righe del materiale restano sottili (niente linee doppie, come prima)",
      len(widths) > 12 and max(widths) <= 6, widths)
det_new = float((mine - cv2.GaussianBlur(mine, (0, 0), 4)).std())
det_ref = float((grigio(ref) - cv2.GaussianBlur(grigio(ref), (0, 0), 4)).std())
check("B5 il contrasto dei dettagli non viene appiattito (entro il 20 % di quello vero)",
      0.8 < det_new / det_ref < 1.2, (det_new, det_ref))

# ------------------------------------------------------------------------------------------------ (C) senza difetti
m_old, old = mosaico(False, luce=False, guadagni=False)
m_new, new = mosaico(True, luce=False, guadagni=False)
diff = np.abs(grigio(ritaglio(new)) - grigio(ritaglio(old)))
check("C1 foto senza difetti di luce: il mosaico resta quello di prima (differenza media sotto 1 livello su 255, "
      "al massimo 12)", float(diff.mean()) < 1.0 and float(np.percentile(diff, 99.9)) < 12,
      (float(diff.mean()), float(diff.max())))
check("C2 …e la correzione trovata è quasi nulla", m_new.light["ok"] and m_new.light["span"] < 0.05
      and float(np.abs(m_new.light["gains"]).max()) < 0.02, m_new.light)

# ------------------------------------------------------------------------------------------------ (D) differenze vere
cam.material[:] = 80
half = cam.material.shape[1] // 2
cam.material[:, half:] = 180
m_new, new = mosaico(True)
g = grigio(ritaglio(new))
w2 = g.shape[1] // 2
sx, dx = g[:, :w2 - 24], g[:, w2 + 24:]
check("D1 metà piano scuro e metà chiaro: la differenza vera resta (rapporto 2,25, entro il 6 %)",
      abs((dx.mean() / sx.mean()) / (180 / 80) - 1) < 0.06, dx.mean() / sx.mean())
check("D2 …e ogni metà è piatta (sotto il 2,5 %)", 100 * sx.std() / sx.mean() < 2.5
      and 100 * dx.std() / dx.mean() < 2.5, (100 * sx.std() / sx.mean(), 100 * dx.std() / dx.mean()))

# ------------------------------------------------------------------------------------------------ (E) riflesso
cam.material[:] = 150
m_new, new = mosaico(True, riflesso=2)
g = grigio(ritaglio(new))
piatto = g[g < 240]
check("E1 un riflesso bruciato in una foto: la correzione regge (fuori dal riflesso il piano resta piatto, sotto il "
      "2 %)", m_new.light["ok"] and 100 * piatto.std() / piatto.mean() < 2.0, 100 * piatto.std() / piatto.mean())

# ------------------------------------------------------------------------------------------------ (F) casi limite
m1, o1 = mosaico(True, quali={0})
hc.Mosaic.UNIFORM = False
mz = hc.Mosaic(BED, PPM)
L0 = tm.head_for_camera(hc.mosaic_positions(ZONA, tm.view_mm(), 0.3)[0])
mz.add(foto(L0, 0), tm, L0)
hc.Mosaic.UNIFORM = True
d1 = np.abs(o1.astype(np.float32) - mz.image().astype(np.float32))
check("F1 una foto sola: nessuna correzione (e lo si sa), immagine uguale a prima (a parte il rumore della camera)",
      not m1.light["ok"] and "una foto" in m1.light["why"] and float(d1.mean()) < 3.0, (m1.light, float(d1.mean())))
md = hc.Mosaic(BED, PPM)
for k, P in enumerate([(60, 60), (240, 150)]):  # due foto lontane: niente in comune
    L = tm.head_for_camera(P)
    md.add(foto(L, k), tm, L)
od = md.image()
check("F2 foto senza zone in comune: nessuna correzione, e il mosaico c'è lo stesso",
      not md.light["ok"] and "comune" in md.light["why"] and md.covered().any(), md.light)
check("F3 dove nessuna foto arriva resta il tratteggio", tuple(int(v) for v in od[8, 8]) in ((46, 40, 34), (70, 62, 54)))

# ------------------------------------------------------------------------------------------------ (G) tempi
cam.material[:] = MATERIALE
t0 = time.time()
mg = hc.Mosaic(BED, PPM)
pts = hc.mosaic_positions((20, 20, 280, 180), tm.view_mm(), 0.3)
for k, P in enumerate(pts):
    L = tm.head_for_camera(P)
    mg.add(foto(L, k), tm, L)
t1 = time.time()
mg.image()
t2 = time.time()
check(f"G1 tutto il piano ({len(pts)} foto): comporre con la luce pareggiata richiede pochi secondi",
      mg.light["ok"] and t2 - t1 < 20.0, (len(pts), round(t2 - t1, 1)))

# ------------------------------------------------------------------------------------------------ (H) guasti voluti
cam.material[:] = 150
vera_base = hc.Mosaic._basis
hc.Mosaic._basis = staticmethod(lambda u, v: np.zeros(u.shape + (10,)))  # guasto: nessuna mappa della luce
mh, oh = mosaico(True)
gh = grigio(ritaglio(oh))
hc.Mosaic._basis = staticmethod(vera_base)
check("H1 senza la mappa della luce (solo i guadagni) il materiale uguale non torna piatto: A2 lo vede",
      mh.light["ok"] and 100 * gh.std() / gh.mean() > 1.5, (mh.light.get("why"), 100 * gh.std() / gh.mean()))
vero_fit = hc.Mosaic._light_fit


def fit_senza_guadagni(self):
    g, c, n = vero_fit(self)
    return (None if g is None else np.zeros_like(g)), c, n


hc.Mosaic._light_fit = fit_senza_guadagni
mh, oh = mosaico(True)
gh = grigio(ritaglio(oh))
hc.Mosaic._light_fit = vero_fit
check("H2 senza i guadagni delle foto (solo la mappa) nemmeno: A2 lo vede", mh.light["ok"]
      and 100 * gh.std() / gh.mean() > 1.5, (mh.light.get("why"), 100 * gh.std() / gh.mean()))
mh, oh = mosaico(True)
gh = grigio(ritaglio(oh))
check("H3 rimesso a posto", mh.light["ok"] and 100 * gh.std() / gh.mean() < 1.5, mh.light.get("why"))

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
