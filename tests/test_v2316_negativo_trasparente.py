# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16 (Giuseppe, Telegram 10/12): foto senza sfondo in negativo, passata da «Prepara foto», incideva anche lo
sfondo. «Prepara foto» restituiva sempre un'immagine a soli grigi con il bianco al posto di ciò che non è foto
(trasparenza, sfondo tolto, fuori dalla forma, bordo sfumato): il negativo trasformava quel bianco in nero.
Ora l'immagine tiene la trasparenza («LA») e il negativo vale solo sulla foto.

A  il caso di Giuseppe in numeri: punti accesi nello sfondo, prima e dopo Prepara foto, normale e negativo
B  matrice: PNG trasparente, sfondo tolto, forma ovale, bordo sfumato, foto piena × normale/negativo × punti/grigi
C  G-code: foto piena (niente trasparenza) identica a prima, byte per byte; con forma netta il G-code a negativo spento
   è identico a prima; con il bordo sfumato le differenze sono contate (dichiarate, sotto la soglia)
D  progetto salvato e riaperto: la trasparenza resta, stesso G-code
E  scheda «Linee e riempimenti»: l'anteprima compone sul bianco (non mostra ciò che c'è sotto la trasparenza)
X  guasti voluti
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
import cv2  # noqa: E402

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core import gcode, imaging, photo  # noqa: E402
from freelasercut.core.document import Document, ImageShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


rng = np.random.default_rng(2316)
H, W = 240, 320
yy, xx = np.mgrid[:H, :W]
disc = (xx - W / 2) ** 2 + (yy - H / 2) ** 2 < 70 ** 2
far = (xx - W / 2) ** 2 + (yy - H / 2) ** 2 > 90 ** 2  # sfondo sicuro, lontano dal bordo
gray = np.clip(rng.normal(110, 40, (H, W)), 0, 255).astype(np.uint8)

png = np.zeros((H, W, 4), np.uint8)
png[..., :3] = gray[..., None]
png[..., 3] = np.where(disc, 255, 0)
PNG = Image.fromarray(png, "RGBA")
WHITE_BG = np.full((H, W, 3), 255, np.uint8)
WHITE_BG[disc] = gray[disc][:, None]
OPAQUE_WHITE = Image.fromarray(WHITE_BG, "RGB")
PHOTO = Image.fromarray(np.dstack([gray] * 3), "RGB")


def lit(pil, neg, dither="jarvis", where=far):
    d, _ = photo.engrave_preview(pil, 64, 48, 254, dither, negative=neg)
    m = np.asarray(Image.fromarray(where).resize((d.shape[1], d.shape[0]), Image.NEAREST))
    return float((d[m] > (0.5 if dither != "grayscale" else 0.02)).mean()) * 100


def st(**k):
    s = photo.PhotoSettings()
    for a, b in k.items():
        setattr(s, a, b)
    return s


# ---------------------------------------------------------------- A
proc = photo.process(PNG, st())
check("A1 il PNG senza sfondo passato da Prepara foto tiene la trasparenza (immagine LA)", proc.mode == "LA", proc.mode)
check("A2 in negativo lo sfondo non si incide (0% dei punti accesi), come il PNG non passato da Prepara foto",
      lit(proc, True) == 0.0 and lit(PNG, True) == 0.0, (lit(proc, True), lit(PNG, True)))
check("A3 normale: sfondo spento come prima", lit(proc, False) == 0.0)
inside = disc & ((xx - W / 2) ** 2 + (yy - H / 2) ** 2 < 60 ** 2)
check("A4 dentro la foto il negativo incide come sul PNG (differenza < 1 punto percentuale)",
      abs(lit(proc, True, where=inside) - lit(PNG, True, where=inside)) < 1.0,
      (lit(proc, True, where=inside), lit(PNG, True, where=inside)))

# ---------------------------------------------------------------- B
cases = {"PNG trasparente": (PNG, st()), "sfondo tolto": (OPAQUE_WHITE, st(bg_remove=True)),
         "forma ovale": (PHOTO, st(mask="oval")), "ovale con bordo sfumato": (PHOTO, st(mask="oval", edge_fade=30.0))}
bad = []
for name, (src, s) in cases.items():
    out = photo.process(src, s)
    a = np.asarray(out.convert("RGBA").getchannel("A")).astype(np.float32) / 255.0
    # lontano 8 px dal bordo: l'anteprima rimpicciolisce, e i punti sul confine sono della foto
    empty = cv2.erode((a < 0.01).astype(np.uint8), np.ones((17, 17), np.uint8)).astype(bool)
    if not empty.any():
        bad.append((name, "nessuna parte trasparente"))
        continue
    for neg in (False, True):
        for dith in ("jarvis", "grayscale"):
            v = lit(out, neg, dith, where=np.asarray(Image.fromarray(empty).resize((W, H), Image.NEAREST))
                    if empty.shape != (H, W) else empty)
            if v > 0.0:
                bad.append((name, neg, dith, round(v, 2)))
check("B1 matrice: dove la foto non c'è (trasparente, sfondo tolto, fuori dalla forma) nessun punto acceso, normale e "
      "negativo, punti e grigi", not bad, bad)
full = photo.process(PHOTO, st())
check("B2 foto piena senza forma: resta a soli grigi (L) come prima", full.mode == "L", full.mode)


# ---------------------------------------------------------------- C
def job(pil, neg, dither="jarvis"):
    d = Document()
    d.images["i"] = pil
    cs = d.layer(0)
    cs.mode = "image"
    cs.negative = neg
    cs.dither = dither
    cs.dpi = 127.0
    s = ImageShape("i", 64.0, 48.0, layer=0)
    d.add(s)
    return gcode.generate(d, MachineProfile(), gcode.JobOptions()).lines


def old_process(src, s, process=None):
    """Com'era nella 0.23.15: il bianco al posto della trasparenza (calcolato dalla nuova, con la trasparenza netta
    il risultato è lo stesso numero)."""
    out = (process or photo.process)(src, s)
    if out.mode == "L":
        return out
    la = np.asarray(out).astype(np.float32)
    g = la[..., 0] * (la[..., 1] / 255.0) + 255.0 * (1.0 - la[..., 1] / 255.0)
    return Image.fromarray(np.clip(np.rint(g), 0, 255).astype(np.uint8), "L")


same_full = all(job(full, n, dd) == job(Image.fromarray(np.asarray(full), "L"), n, dd)
                for n in (False, True) for dd in ("jarvis", "grayscale"))
check("C1 foto piena: G-code identico (normale e negativo, punti e grigi)", same_full)
sharp = photo.process(PHOTO, st(mask="oval"))
check("C2 forma netta, negativo spento: G-code identico a prima (punti e grigi)",
      all(job(sharp, False, dd) == job(old_process(PHOTO, st(mask="oval")), False, dd) for dd in ("jarvis", "grayscale")))
soft = photo.process(PHOTO, st(mask="oval", edge_fade=30.0))
soft_old = old_process(PHOTO, st(mask="oval", edge_fade=30.0))
d_new, _ = photo.engrave_preview(soft, 64, 48, 254, "jarvis")
d_old, _ = photo.engrave_preview(soft_old, 64, 48, 254, "jarvis")
moved = float((d_new != d_old).mean()) * 100
lit_new, lit_old = float(d_new.mean()) * 100, float(d_old.mean()) * 100
k = 10  # 10 punti a 254 dpi = 1 mm: il tono che si vede sul pezzo


def tone(dd):
    hh, ww = (dd.shape[0] // k) * k, (dd.shape[1] // k) * k
    return dd[:hh, :ww].reshape(hh // k, k, ww // k, k).mean(axis=(1, 3))


tone_diff = float(np.abs(tone(d_new.astype(np.float32)) - tone(d_old.astype(np.float32))).max())
check("C3 bordo sfumato, negativo spento: il tono di ogni millimetro quadrato resta quello di prima (differenza "
      "massima < 0,15) e i punti accesi sono quasi gli stessi (< 0,5 punti percentuali); con il retino a diffusione "
      "dell'errore i punti possono cambiare posto", tone_diff < 0.15 and abs(lit_new - lit_old) < 0.5,
      (round(tone_diff, 3), round(lit_new, 2), round(lit_old, 2)))
print(f"      (bordo sfumato: {moved:.1f}% dei punti cambiano posto; tono di 1 mm² al massimo {tone_diff:.3f}; "
      f"accesi {lit_new:.2f}% contro {lit_old:.2f}%)")
burn_old = gcode_preview.parse(job(old_process(PNG, st()), True)).cut_len
burn_new = gcode_preview.parse(job(proc, True)).cut_len
check("C4 il caso di Giuseppe nel G-code: in negativo la lunghezza incisa scende (niente più rettangolo intorno)",
      burn_new < 0.6 * burn_old, (round(burn_new), round(burn_old)))
print(f"      (negativo: {burn_old:.0f} mm incisi prima, {burn_new:.0f} mm ora)")

# ---------------------------------------------------------------- D
d = Document()
d.images["i"] = soft
d.layer(0).mode = "image"
d.add(ImageShape("i", 64.0, 48.0, layer=0))
path = os.path.join(tempfile.mkdtemp(), "prova.flc")
d.save(path)
d2 = Document.load(path)
img2 = next(iter(d2.images.values()))
check("D1 progetto salvato e riaperto: l'immagine tiene la trasparenza, pixel identici",
      img2.mode == "LA" and np.array_equal(np.asarray(img2), np.asarray(soft)), img2.mode)
check("D2 …e lo stesso G-code", gcode.generate(d2, MachineProfile(), gcode.JobOptions()).lines
      == gcode.generate(d, MachineProfile(), gcode.JobOptions()).lines)

# ---------------------------------------------------------------- E
oval = photo.process(PHOTO, st(mask="oval"))
g = imaging.gray_on_white(oval)
la = np.asarray(oval)
check("E1 grigio composto sul bianco: fuori dalla forma bianco, dentro la foto",
      int(g[la[..., 1] == 0].min()) == 255 and np.array_equal(g[la[..., 1] == 255], la[..., 0][la[..., 1] == 255]))
check("E2 (perché serve) convert('L') mostrerebbe la foto anche fuori dalla forma",
      int(np.asarray(oval.convert("L"))[la[..., 1] == 0].min()) < 255)

# ---------------------------------------------------------------- X  guasti voluti
vero = photo.process


def come_prima(src, s):
    out = vero(src, s)
    return old_process(src, s, vero) if out.mode == "LA" else out


photo.process = come_prima
try:
    ok_a2 = lit(photo.process(PNG, st()), True) == 0.0
finally:
    photo.process = vero
check("X1 guasto voluto (bianco al posto della trasparenza, com'era): A2 lo coglie", not ok_a2)
vero_ga = imaging.alpha_of
imaging.alpha_of = lambda pil: None
try:
    ok_b = lit(proc, True) == 0.0
finally:
    imaging.alpha_of = vero_ga
check("X2 guasto voluto (trasparenza ignorata nelle regolazioni): A2 lo coglie", not ok_b)

print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
