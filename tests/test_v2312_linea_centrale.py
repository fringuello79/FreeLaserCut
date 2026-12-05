# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12: «Linea centrale dei tratti» non blocca più il programma (Stefano, 03/12/2026).

Con una foto, nella finestra Vettorizza immagine, il modo «Linea centrale dei tratti» lasciava la clessidra e il
programma fermo: l'unione delle catene dello scheletro confrontava tutte con tutte e ripartiva da capo a ogni unione
(con 1700 catene 85 secondi, con 7000 ore). Ora si cercano solo le catene con un estremo vicino (griglia degli
estremi) e le unioni si prendono nello stesso ordine di prima: il risultato è identico, il tempo è lineare.

A. Stesso risultato di prima: 500 insiemi a caso, casi tipici (croce, T, stella, scritte a mano), confini (distanza
   1,5 px, svolta di 35°), casi vuoti; tracciato finale identico a quello con l'unione di prima.
B. Tempi: foto finta con migliaia di catene, sia l'unione da sola sia la vettorizzazione intera; la finestra
   Vettorizza immagine passa alla linea centrale e risponde.
F. Guasti messi apposta: le prove li devono vedere.
Uso: python tests/test_v2312_linea_centrale.py
"""
import math
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402
from freelasercut.core import trace  # noqa: E402

i18n.set_language("it")
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


# ------------------------------------------------------------ riferimento: l'unione com'era fino alla 0.23.11
def vecchia(items, gap):
    opened = [list(map(tuple, a)) for a, c in items if not c]
    closed = [(a, True) for a, c in items if c]
    merged = True
    while merged:
        merged = False
        for i in range(len(opened)):
            for j in range(i + 1, len(opened)):
                a, b = opened[i], opened[j]
                for ra in (False, True):
                    for rb in (False, True):
                        aa = a[::-1] if ra else a
                        bb = b[::-1] if rb else b
                        if math.dist(aa[-1], bb[0]) <= gap and trace._straight(aa, bb):
                            opened[i] = aa + bb[1:]
                            del opened[j]
                            merged = True
                            break
                    if merged:
                        break
                if merged:
                    break
            if merged:
                break
    return closed + [(np.array(o), False) for o in opened]


def forma(r):
    return [(c, [tuple(round(float(v), 9) for v in p) for p in a]) for a, c in r]


def uguali(items, gap=1.5):
    return forma(vecchia(items, gap)) == forma(trace._join_chains(items, gap))


rnd = random.Random(2312)


def a_caso(m):
    pts = [(rnd.randint(0, 30) * 1.0, rnd.randint(0, 30) * 1.0) for _ in range(m // 2 + 2)]
    out = []
    for _ in range(m):
        p, q = rnd.choice(pts), rnd.choice(pts)
        mid = ((p[0] + q[0]) / 2 + rnd.uniform(-1, 1), (p[1] + q[1]) / 2 + rnd.uniform(-1, 1))
        L = [p, mid, q] if rnd.random() < 0.7 else [p, q]
        L = [(x + rnd.choice([0, 0, 0.5, 1.4, 1.5, 1.6]), y) for x, y in L]
        out.append((np.array(L), rnd.random() < 0.1))
    return out


def L(*pts):
    return (np.array(pts, float), False)


# ------------------------------------------------------------ A. stesso risultato
casi = [a_caso(rnd.randint(0, 45)) for _ in range(500)]
diversi = sum(0 if uguali(c) else 1 for c in casi)
check("A1 500 insiemi a caso: unioni identiche a prima", diversi == 0, f"{diversi} diversi")

croce = [L((0, 10), (10, 10)), L((10, 10), (20, 10)), L((10, 0), (10, 10)), L((10, 10), (10, 20))]
r = trace._join_chains(croce, 1.5)
check("A2 croce: due linee dritte che passano l'incrocio", len(r) == 2 and all(len(a) == 3 for a, _ in r)
      and uguali(croce), forma(r))
ti = [L((0, 0), (10, 0)), L((10, 0), (20, 0)), L((10, 0), (10, 10))]
r = trace._join_chains(ti, 1.5)
check("A3 T: il tratto dritto si unisce, la gamba resta a sé", len(r) == 2 and uguali(ti), forma(r))
stella = [L((0, 0), (10 * math.cos(k * math.pi / 3), 10 * math.sin(k * math.pi / 3))) for k in range(6)]
check("A4 stella a sei punte nello stesso punto: come prima", uguali(stella), forma(trace._join_chains(stella, 1.5)))
check("A5 confine 1,5 px: unite a 1,5, separate a 1,51",
      len(trace._join_chains([L((0, 0), (5, 0)), L((6.5, 0), (10, 0))], 1.5)) == 1
      and len(trace._join_chains([L((0, 0), (5, 0)), L((6.51, 0), (10, 0))], 1.5)) == 2)
s34, s36 = math.radians(34), math.radians(36)
check("A6 confine 35°: unite a 34°, separate a 36°",
      len(trace._join_chains([L((-5, 0), (0, 0)), L((0, 0), (5 * math.cos(s34), 5 * math.sin(s34)))], 1.5)) == 1
      and len(trace._join_chains([L((-5, 0), (0, 0)), L((0, 0), (5 * math.cos(s36), 5 * math.sin(s36)))], 1.5)) == 2)
anello = (np.array([(0, 0), (5, 0), (5, 5), (0, 0)], float), True)
check("A7 vuoto, una catena, solo chiuse: nessun errore e niente perso",
      trace._join_chains([], 1.5) == [] and len(trace._join_chains([L((0, 0), (1, 1))], 1.5)) == 1
      and forma(trace._join_chains([anello, anello], 1.5)) == forma([anello, anello]))


def scritta():
    img = np.full((300, 900), 255, np.uint8)
    cv2.putText(img, "Ciao Stefano", (20, 200), cv2.FONT_HERSHEY_SCRIPT_COMPLEX, 4, 0, 9, cv2.LINE_AA)
    cv2.line(img, (40, 260), (860, 240), 0, 7)
    cv2.circle(img, (800, 80), 40, 0, 6)
    return 1 - img.astype(np.float32) / 255


def elementi(path):
    return [(e.type, round(e.x, 6), round(e.y, 6)) for e in (path.elementAt(i) for i in range(path.elementCount()))]


d = scritta()
nuovo, info_n = trace.trace(d, 90, 30, "centerline", corner_deg=70)
vero = trace._join_chains
trace._join_chains = vecchia
vecchio, info_v = trace.trace(d, 90, 30, "centerline", corner_deg=70)
trace._join_chains = vero
check("A8 scritta a mano + linea + cerchio: tracciato identico a prima",
      elementi(nuovo) == elementi(vecchio) and info_n["curves"] == info_v["curves"] and info_n["curves"] > 5,
      f"{info_n} / {info_v}")


# ------------------------------------------------------------ B. tempi
def foto(W, H, seme=1):
    g = np.random.default_rng(seme)
    n = cv2.resize(g.random((H // 8, W // 8)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    return np.clip(n + 0.15 * g.random((H, W)), 0, 1).astype(np.float32)


trace.trace(foto(200, 150), 25, 18.75, "centerline")  # numba compila qui, fuori dai tempi
f = foto(1600, 1200)
img, k = trace.prepare(f, 8.0)
m = trace.mask_of(img, trace.otsu(img), False, 1)
sk = trace.skeleton(m)
cat = trace._chains(sk)
items = [(np.array(c, float), c[0] == c[-1] and len(c) > 3) for c, _a, _b in cat]
t = time.time()
r = trace._join_chains(items, 1.5)
dt = time.time() - t
check("B1 unione di migliaia di catene (foto 1600×1200) in pochi secondi", len(items) > 5000 and dt < 5.0,
      f"{len(items)} catene, {dt:.2f} s")
t = time.time()
path, info = trace.trace(f, 200, 150, "centerline", corner_deg=70)
dt = time.time() - t
check("B2 vettorizzazione intera della foto con la linea centrale: finisce", dt < 30 and info["curves"] > 1000,
      f"{dt:.1f} s, {info['curves']} tracciati")

from PIL import Image  # noqa: E402
from freelasercut.ui.dialogs_trace import TraceDialog  # noqa: E402


class _Img:
    w, h = 100.0, 75.0
    brightness = contrast = 0.0
    gamma = 1.0


pil = Image.fromarray(np.clip((1 - foto(800, 600, 7)) * 255, 0, 255).astype(np.uint8), "L")
dlg = TraceDialog(_Img(), pil)
t = time.time()
dlg.mode.setCurrentIndex(dlg.mode.findData("centerline"))
dlg.timer.stop()
dlg._run()
dt = time.time() - t
check("B3 finestra Vettorizza immagine: passa alla linea centrale e risponde", dt < 10 and dlg.result is not None
      and "tracciati" in dlg.info.text(), f"{dt:.1f} s · {dlg.info.text()}")
dlg.close()

# ------------------------------------------------------------ F. guasti messi apposta
import heapq as _hq  # noqa: E402


class _Pila:
    """Guasto: la coda delle unioni restituisce l'ultima messa invece della prima (ordine sbagliato)."""
    def __init__(self):
        self.heappush = lambda h, x: h.append(x)
        self.heappop = lambda h: h.pop()


trace.heapq = _Pila()
diversi = sum(0 if uguali(c) else 1 for c in casi[:200])
trace.heapq = _hq
check("F1 ordine delle unioni sbagliato: la prova A1 lo vede", diversi > 0, f"{diversi} diversi")

vero_st = trace._straight
trace._straight = lambda a, b: True
f2 = len(trace._join_chains([L((-5, 0), (0, 0)), L((0, 0), (5 * math.cos(s36), 5 * math.sin(s36)))], 1.5)) == 1
trace._straight = vero_st
check("F2 controllo della svolta saltato: la prova A6 lo vede", f2)

vero_floor = trace.math.floor
trace.math.floor = lambda x: vero_floor(x * 4)  # guasto: griglia degli estremi troppo fitta, i vicini sfuggono
f3 = len(trace._join_chains([L((0, 0), (5, 0)), L((6.5, 0), (10, 0))], 1.5)) == 2
trace.math.floor = vero_floor
check("F3 griglia degli estremi sbagliata: estremi a 1,5 px non uniti, la prova A5 lo vede", f3)

trace._join_chains = lambda items, gap: [(a, c) for a, c in items]  # guasto: nessuna unione
nuovo2, _i = trace.trace(d, 90, 30, "centerline", corner_deg=70)
trace._join_chains = vero
check("F4 unione tolta: la prova A8 vede il tracciato diverso", elementi(nuovo2) != elementi(vecchio))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
