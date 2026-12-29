# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: «Affina con l'ultimo lavoro» (camera della testa, in prova) con telecamere molto diverse fra loro.

Foto simulate di un lavoro inciso, viste da camere da 0,3 a 8 megapixel, da 25 a 200 mm inquadrati, girate, specchiate,
verticali, inclinate, con lenti da normali a molto grandangolari. Per ognuna: camera urtata di 1,5° e 2 mm → la proposta
deve stare entro 0,15 mm dal vero su tutta l'immagine; calibrazione giusta → nessuna proposta che peggiori.
Uso: python tests/test_v252_camere_testa.py
"""
import math
import os
import sys

os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import head_grid as hg  # noqa: E402
from freelasercut.core import autocal_camera_testa as AT  # noqa: E402

results = []
Z = np.zeros(2)
C = np.array([200.0, 200.0])
ZONA = (2, 2, 398, 398)


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def camera(size, vista, ang=0, spec=False, lente=(0.05, 0.02), g=(0, 0), off=(0, -25)):
    """La camera vera: `vista` = mm inquadrati in larghezza, `off` = distanza dal laser."""
    w, h = size
    s, a = vista * math.hypot(w, h) / 2 / w, math.radians(ang)
    A = s * np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) @ np.diag([-1 if spec else 1, -1])
    m = hg.params_model({"A": A, "t": np.array(off, float), "g": np.array(g, float), "k1": lente[0], "k2": lente[1],
                         "q": np.array([0.02, -0.01])}, size)
    m.method, m.moves_with_head, m.quality = "grid", True, {"p95_mm": 0.27}
    return m.copy()


def poli(c, r, n, rot=0.0):
    a = np.linspace(0, 2 * np.pi, n + 1) + rot
    return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def targa(s=1.0):
    q = s * np.array([[-20, -20], [20, -20], [20, 20], [-20, 20], [-20, -20]])
    pp = (poli(C, 18 * s, 60), poli(C + [3 * s, 2 * s], 9 * s, 3, 0.3), poli(C + [-8 * s, -6 * s], 4 * s, 5, 0.2),
          C + q, poli(C + [9 * s, -9 * s], 3 * s, 40))
    return np.vstack([np.hstack([p[:-1], p[1:]]) for p in pp])


def sbaglio(m, V):
    w, h = V.frame_size
    g = np.stack([a.ravel() for a in np.meshgrid(np.linspace(0.05 * w, 0.95 * w, 11), np.linspace(0.07 * h, 0.93 * h, 7))], 1)
    return float(np.percentile(np.hypot(*(m.img_to_bed(Z, g) - V.img_to_bed(Z, g)).T), 95))


def urtata(V):
    return AT._modello(AT._posa(AT._v(hg.model_params(V)), np.array([1.6, -1.2, math.radians(1.5), 0.0])), V)


def scatta(V, tr, Ls):
    """Le foto di un'incisione su legno venato, con luce storta, sfocatura, rumore e testa incerta di 0,03 mm."""
    r = np.random.default_rng(1)
    w, h = V.frame_size
    px = np.stack([a.ravel() for a in np.meshgrid(np.arange(float(w)), np.arange(float(h)))], 1)
    R = V.img_to_bed(Z, px)
    lo, hi = np.nanmin(R, 0) + np.min(Ls, 0) - 3, np.nanmax(R, 0) + np.max(Ls, 0) + 3
    ppm = min(40, max(8, 1.3 / V.mm_per_px()), 9000 / max(hi - lo))
    n = [int(v) for v in np.ceil((hi - lo) * ppm)]
    img = 185 + 22 * (cv2.resize(r.uniform(0, 1, (max(2, n[1] // 40), max(2, n[0] // 40))).astype(np.float32), (n[0], n[1])) - 0.5)
    y, x = (np.arange(n[1], dtype=np.float32) / ppm)[:, None], (np.arange(n[0], dtype=np.float32) / ppm)[None]
    img = img - 35 * np.clip(np.sin(y / 1.1 + 0.9 * np.sin(x / 30)) ** 9, 0, 1)
    m = np.zeros(img.shape, np.uint8)
    for a, b, c, d in np.round((tr - np.tile(lo, 2)) * ppm * 16).astype(int):
        cv2.line(m, (int(a), int(b)), (int(c), int(d)), 255, max(1, round(0.25 * ppm)), cv2.LINE_AA, 4)
    img = (img * (1 - 0.5 * m.astype(np.float32) / 255)).astype(np.float32)
    out = []
    for L in Ls:
        X = np.nan_to_num((R + np.asarray(L) + r.normal(0, 0.03, 2) - lo) * ppm, nan=-99)
        f = cv2.remap(img, X[:, 0].reshape(h, w).astype(np.float32), X[:, 1].reshape(h, w).astype(np.float32),
                      cv2.INTER_LINEAR, borderValue=40)
        f = cv2.GaussianBlur(f, (0, 0), 0.9 * w / 1280 + 0.3) * (1 + 0.25 * np.linspace(-1, 1, w)[None])
        out.append((L, cv2.cvtColor(np.clip(f + r.normal(0, 2, f.shape), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)))
    return out


HD = (1280, 720)
CASI = [("0,3 Mpx, 60 mm", camera((640, 480), 60), 1.0), ("0,3 Mpx, 110 mm", camera((640, 480), 110), 1.0),
        ("HD da vicino, 25 mm", camera(HD, 25), 25 / 60), ("HD, 200 mm", camera(HD, 200), 1.0),
        ("Full HD, 60 mm", camera((1920, 1080), 60), 1.0), ("5 Mpx, 60 mm", camera((2592, 1944), 60), 1.0),
        ("8 Mpx, 25 mm", camera((3840, 2160), 25), 25 / 60), ("8 Mpx, 110 mm", camera((3840, 2160), 110), 1.0),
        ("girata di 90°", camera(HD, 100, 90), 1.0), ("girata di 37°", camera(HD, 100, 37), 1.0),
        ("specchiata", camera(HD, 100, 0, True), 1.0), ("verticale", camera((720, 1280), 60), 1.0),
        ("grandangolo molto forte", camera(HD, 100, lente=(0.31, 0.32)), 1.0),
        ("lente a barile", camera(HD, 100, lente=(-0.12, 0.02)), 1.0), ("inclinata", camera(HD, 100, g=(0.15, -0.1)), 1.0),
        ("a 9 cm dal laser", camera(HD, 100, off=(90, 20)), 1.0)]
for nome, V, scala in CASI:
    t, U = targa(scala), urtata(V)
    foto = scatta(V, t, AT.posizioni(U, t, ZONA))
    es, giusta = AT.misura(foto, t, U), AT.misura(foto, t, V)
    check(f"A {nome}: camera urtata, corretta entro 0,15 mm", es.ok and sbaglio(U, V) > 2 and sbaglio(es.modello, V) < 0.15
          and tuple(es.modello.frame_size) == tuple(V.frame_size), (es.ok, es.per_registro()))
    check(f"B {nome}: calibrazione giusta, nessuna proposta che peggiori", not giusta.ok
          or sbaglio(giusta.modello, V) < 0.15, giusta.per_registro())
    if nome == "8 Mpx, 25 mm":
        vecchio, AT.DENSITA_MAX = AT.DENSITA_MAX, 1e9
        check("G guasto voluto: senza rimpicciolire le foto questa camera non si corregge", not AT.misura(foto, t, U).ok)
        AT.DENSITA_MAX = vecchio
check("C le foto si rimpiccioliscono solo oltre 20 pixel per mm, con le proporzioni esatte", AT._alla_misura(
    camera(HD, 110)) is None and AT._alla_misura(camera((3840, 2160), 60))[0] * 9 == AT._alla_misura(
    camera((3840, 2160), 60))[1] * 16)
V = camera((3840, 2160), 60)
V.occluded = [[100, 200, 400, 600]]
P = AT._ridotto(V, (1280, 720))
g = np.array([[300.0, 500.0], [3000.0, 1900.0]])
check("D modello rimpicciolito: stesso punto del piano, zone coperte in proporzione, quello vero non cambia",
      np.allclose(P.img_to_bed(Z, g / 3), V.img_to_bed(Z, g), atol=1e-9) and np.allclose(P.occluded[0], [100 / 3, 200 / 3, 400 / 3, 200])
      and V.frame_size == (3840, 2160) and V.occluded == [[100, 200, 400, 600]])
print(f"\n{sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
