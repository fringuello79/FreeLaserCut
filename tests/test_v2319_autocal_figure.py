# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: Autocalibrazione, il disegno ritrovato dalle righe che si vedono (core/autocal_figure.py).

Fatto da cui nasce (B1 del 22/12): foto di prima quasi nera e foto di dopo chiara, legno bianco pieno, calibrazione a
mano sbagliata del 20 % in una direzione, un ovale finito per metà fuori dal legno. L'incisione si vedeva a occhio, la
misura si arrendeva.

Foto finte di una telecamera vera (posa e focale note) sopra un nido d'ape con un pannello di legno; la verità è nota,
l'errore si misura in millimetri. Casi: A luce diversa fra le due foto; B partenza molto sbagliata; C pezzi mancanti;
D righe deboli su bianco pieno; E disegni che non c'entrano: rifiutati; F stesse foto, stesso risultato; X guasto.
Uso: python tests/test_v2319_autocal_figure.py
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.core import autocal_figure as AF  # noqa: E402
from freelasercut.core import autocal_lavori as AL  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED, W, H = (450.0, 440.0), 1920, 1080


def telecamera(f=1500.0, alta=900.0, gx=9.0, gy=-6.0, gz=181.0, cx=235.0, cy=205.0):
    """Omografia piano → foto di una telecamera appesa sopra il piano (gradi, mm, px)."""
    a, b, c = np.radians([180 + gx, gy, gz])
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    R = Rx @ Ry @ Rz
    t = -R @ np.array([cx, cy, alta])
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    M = K @ np.c_[R[:, :2], t]
    return M / M[2, 2]


def modello(M):
    return CC.CameraModel(M, None, 0, (225, 220), (225, 220), BED, (W, H))


VERA = modello(telecamera())


def poli(p, chiuso=True):
    p = np.asarray(p, float)
    q = np.roll(p, -1, axis=0) if chiuso else p[1:]
    return np.c_[p if chiuso else p[:-1], q]


def ovale(x, y, a, b, n=48):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return poli(np.c_[x + a * np.cos(t), y + b * np.sin(t)])


FIGURE = [poli([(215, 350), (300, 350), (300, 400), (215, 400)]), ovale(170, 378, 17, 21),
          poli([(105, 362), (142, 362), (142, 390), (105, 390)]), ovale(299, 226, 5.2, 98)]
LAVORO = np.concatenate(FIGURE)
LEGNO = [np.array([(80, 335), (325, 335), (325, 425), (80, 425)], float), np.array([(280, 60), (325, 60), (325, 425), (280, 425)], float)]


def foto(tratti, luce=1.0, forza=0.45, rumore=2.0, seme=1, legno=235.0, coperti=()):
    """La foto del piano: nido d'ape scuro, legno chiaro, righe incise solo dove c'è il legno."""
    rng = np.random.default_rng(seme)
    s = np.full((H, W), 38.0, np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    s += 45.0 * ((np.sin(xx / 3.1) * np.sin(yy / 2.7 + (xx // 10) * 0.9)) > 0.35)
    m = np.zeros((H, W), np.uint8)
    for q in LEGNO:
        cv2.fillPoly(m, [np.round(VERA.bed_to_img(q)).astype(np.int32)], 255)
    s[m > 0] = legno
    r = np.zeros((H, W), np.uint8)
    for t in np.asarray(tratti).reshape(-1, 4):
        a, b = VERA.bed_to_img(t.reshape(2, 2))
        cv2.line(r, tuple(np.round(a * 16).astype(int).tolist()), tuple(np.round(b * 16).astype(int).tolist()), 255, 1, cv2.LINE_AA, 4)
    r = r.astype(np.float32) / 255.0 * (m > 0)
    for x0, y0, x1, y1 in coperti:
        q = np.round(VERA.bed_to_img(np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float))).astype(np.int32)
        n = np.zeros((H, W), np.uint8)
        cv2.fillPoly(n, [q], 1)
        r[n > 0] = 0
    s = s * (1.0 - forza * r)
    s = cv2.GaussianBlur(s, (0, 0), 0.7) * luce + rng.normal(0, rumore, (H, W)).astype(np.float32)
    return cv2.cvtColor(np.clip(s, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def sbagliata(sx=0.8, sy=1.0, gradi=1.0, dx=12.0, dy=-9.0):
    """La calibrazione di partenza: quella vera con scale, rotazione e posto sbagliati."""
    c, a = np.array([225.0, 220.0]), math.radians(gradi)
    A = np.eye(3)
    A[:2, :2] = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]) @ np.diag([sx, sy])
    A[:2, 2] = c - A[:2, :2] @ c + [dx, dy]
    return modello(VERA.H @ A)


GROSSA = {"nadir": (225.0, 220.0), "scala_min": -0.06, "scala_max": 0.06}


def errore(prop, punti):
    return np.hypot(*(prop.img_to_bed(VERA.bed_to_img(punti)) - punti).T)


def misura(prima, dopo, partenza, tratti=LAVORO, grossa=GROSSA):
    return AL.misura(prima, dopo, tratti, BED, partenza, (), 3.0, grossolana=grossa)


SUL = AF._punti(LAVORO)
g_ = np.stack(np.meshgrid(np.linspace(40, 410, 6), np.linspace(40, 400, 6)), -1).reshape(-1, 2)
PIANO = g_
prima_nera, dopo = foto([], luce=0.42, seme=2), foto(LAVORO, luce=1.2)
part = sbagliata()
es = misura(prima_nera, dopo, part)
e1 = errore(es.proposta, SUL) if es.ok else np.array([99.0])
e2 = errore(es.proposta, PIANO) if es.ok else np.array([99.0])
check(f"A1 foto di prima buia, dopo bianca, partenza sbagliata di {errore(part, SUL).max():.0f} mm: misurato, sul lavoro "
      f"{np.percentile(e1, 95):.2f} mm (≤ 1), sul resto del piano {e2.max():.1f} mm (≤ 6)",
      es.ok and np.percentile(e1, 95) <= 1.0 and e2.max() <= 6.0, (es.motivo, e1.max(), e2.max(), es.dati))
check("A2 il registro dice che si è usata la seconda strada, e perché la prima non bastava",
      es.dati.get("righe") is True and bool(es.dati.get("prima_strada")), es.dati)
es2 = misura(prima_nera, dopo, part)
check("F1 stesse foto, stesso risultato", es2.ok and es.ok and np.allclose(es2.proposta.H, es.proposta.H))
for nome, p in (("scala X 0,78 e Y 1,1", sbagliata(0.78, 1.1, -2.0, -20, 15)), ("scala 1,2 e ruotata di 4°", sbagliata(1.2, 1.15, 4.0, 25, 10)),
                ("spostata di 60 mm", sbagliata(0.97, 1.02, 0.5, 45, -40))):
    e = misura(prima_nera, dopo, p)
    r = float(np.percentile(errore(e.proposta, SUL), 95)) if e.ok else 99.0
    check(f"B {nome}: ritrovato, {r:.2f} mm sul lavoro (≤ 1)", e.ok and r <= 1.0, (e.motivo, r, e.dati))
meta = foto(LAVORO, luce=1.2, coperti=[(90, 340, 190, 420), (280, 60, 330, 250)])
e = misura(prima_nera, meta, part)
vis = np.concatenate([AF._punti(FIGURE[0])])
r = float(np.percentile(errore(e.proposta, vis), 95)) if e.ok else 99.0
check("C1 due figure mancanti e mezzo ovale: " + (f"misurato, {r:.2f} mm dove si vede (≤ 1,2)" if e.ok else
      "troppo poco, si astiene (mai una proposta sbagliata)"), not e.ok or r <= 1.2, (e.motivo, r, e.dati))
una = foto(LAVORO, luce=1.2, coperti=[(280, 60, 330, 340)])
e = misura(prima_nera, una, part)
r = float(np.percentile(errore(e.proposta, SUL), 95)) if e.ok else 99.0
check(f"C2 l'ovale non inciso per niente: misurato con le altre tre figure, e l'ovale torna lo stesso ({r:.2f} mm, ≤ 2,5)",
      e.ok and r <= 2.5, (e.motivo, r, e.dati))
debole = foto(LAVORO, luce=1.25, forza=0.28)
e = misura(foto([], luce=1.25, seme=5), debole, part)
r = float(np.percentile(errore(e.proposta, SUL), 95)) if e.ok else 99.0
check(f"D1 righe deboli su legno bianco pieno: {r:.2f} mm (≤ 1)", e.ok and r <= 1.0, (e.motivo, r, e.dati))
ALTRI = {"una L e un triangolo": np.concatenate([poli([(110, 345), (300, 345), (300, 360), (130, 360), (130, 410), (110, 410)]),
                                                 poli([(200, 380), (260, 380), (230, 415)])]),
         "lo stesso specchiato": np.c_[410 - LAVORO[:, 0], LAVORO[:, 1], 410 - LAVORO[:, 2], LAVORO[:, 3]],
         "griglia fitta": np.concatenate([poli([(110 + 18 * i, 340), (110 + 18 * i, 420)], False) for i in range(11)])}
for nome, t in ALTRI.items():
    e = misura(prima_nera, dopo, part, t)
    check(f"E disegno che non c'entra ({nome}): nessuna proposta", not e.ok, (e.fiducia, e.dati))
e = misura(prima_nera, foto([], luce=1.2, seme=9), part)
check("E4 niente inciso: nessuna proposta", not e.ok, e.dati)
for nome, t in (("un cerchio solo", ovale(170, 378, 17, 17)), ("un rettangolino", poli([(105, 362), (142, 362), (142, 390), (105, 390)]))):
    e = misura(prima_nera, foto(t, luce=1.2, seme=4), part, t)
    p0, p1 = errore(part, PIANO).max(), errore(e.proposta, PIANO).max() if e.ok else 0.0
    check(f"G lavoro piccolissimo ({nome}): " + (f"il resto del piano non peggiora ({p0:.0f} → {p1:.0f} mm)" if e.ok else "si astiene"),
          not e.ok or p1 <= p0 * 1.1, (p0, p1, e.dati))
limite, AL.PIANO_INCERTO_MM = AL.PIANO_INCERTO_MM, 1e9
cer = ovale(170, 378, 17, 17)
e = misura(prima_nera, foto(cer, luce=1.2, seme=4), part, cer)
AL.PIANO_INCERTO_MM = limite
check("X1 guasto: senza il limite sull'incertezza un cerchio da solo rovinerebbe il resto del piano (G se ne accorge)",
      e.ok and errore(e.proposta, PIANO).max() > errore(part, PIANO).max() * 1.1)
print(f"\n{sum(results)}/{len(results)} prove passate")
sys.exit(0 if all(results) else 1)
