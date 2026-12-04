# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: la bocca delle fessure quando si cambia lo spessore (Schivo, 1/12/2026).

Schivo ha adattato a 4 mm un pezzo a petali con le fessure da 3,17: «sui petali sembra che l'incastro si restringe».
Le fessure si allargavano in fondo, ma se la parete non era un tratto solo fino all'imbocco (parete spezzata in due
tratti quasi dritti, petalo tondo che parte dalla parete con un arco fitto) i punti oltre la parete restavano dov'erano:
all'imbocco la fessura restava larga come prima (3,2 mm) e il pezzo da 4 non entrava. Con gli archi fitti, invece, la
fessura veniva saltata del tutto. Ora la bocca segue la parete (core/slots.py, _bocca), in «Adatta gli incastri allo
spessore» e in «Cambia la larghezza delle fessure»; sul contorno vero (_bocca_vera), perché sul file di Schivo i gruppetti
di tratti minuscoli lasciavano l'imbocco a 3,83; e la parete nuova finisce dove incontra il petalo (_senza_gradino),
senza il dentino che restava nel petalo. Sul file vero (non nel repository): 16 fessure a 3,15-3,2 mm prima, tutte a 4
dopo.

Pezzi disegnati qui (niente file degli utenti). A: il calcolo, misurato sulla geometria (nessun punto del contorno dentro
la fessura nuova, dal fondo fino a 1 mm fuori dal pezzo); B: casi che non devono cambiare rispetto a prima; C: nella
finestra, con Annulla; F: guasti messi apposta.
Uso: python tests/test_v2311_incastri_bocca.py [classica|banco]
"""
import importlib.util
import math
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtGui import QPainterPath  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core import slots  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


VECCHIO = '''
def _bocca(pts, n, group, moved, trial, ux, uy, d, old, a_in, c_in, a_out, c_out, lati=None):
    return set()


def _bocca_vera(q, P, link, mouths, old):
    return q
'''
# il calcolo di prima, per i guasti: stesso modulo con la bocca che non si sposta
_src = open(slots.__file__, encoding="utf-8").read()
_spec = importlib.util.spec_from_loader("slots_vecchio", loader=None)
vecchio = importlib.util.module_from_spec(_spec)
exec(compile(_src + VECCHIO, "slots_vecchio", "exec"), vecchio.__dict__)

R, DEP, N = 20.0, 8.0, 8


# l'imbocco del file di Schivo (albero di Natale, fessure da 3,175): dopo la parete, punti fitti che si aprono piano
# (distanza dall'ultimo punto della parete, quanto si apre), misurati sul suo SVG
BOCCA_SCHIVO = ((0.34, -0.003), (0.54, 0.014), (0.73, 0.091), (1.04, 0.27), (1.40, 0.506), (1.79, 0.804))
# un'apertura con un gruppetto di tratti da 0,1 mm a metà, che il calcolo semplifica in un angolo solo (come nel file
# di Schivo, dove l'imbocco restava a 3,83)
BOCCA_FITTA = ((0.5, 0.3), (0.6, 0.33), (0.7, 0.35), (0.8, 0.36), (1.5, 0.37), (2.2, 0.9))


def petali(w=3.17, narc=8, piega=0.0, dente=0.0, svasa=0.0, schivo=()):
    """Disco a 8 petali con 8 fessure radiali larghe w e profonde DEP. piega: gradi di cui la parete si apre negli
    ultimi 2 mm (parete in due tratti); dente: quanto un dentino a 1 mm dall'imbocco sporge nella fessura;
    svasa: quanto si apre l'imbocco (smusso a 45°). narc: punti dell'arco di ogni petalo."""
    pts, assi = [], []
    hw = w / 2
    for k in range(N):
        th = 2 * math.pi * k / N
        ux, uy = math.cos(th), math.sin(th)
        vx, vy = -uy, ux

        def P(r, s):
            return (r * ux + s * vx, r * uy + s * vy)

        rb = math.sqrt(R * R - (hw + svasa) ** 2)
        t = math.tan(math.radians(piega)) * 2
        assi.append((th, rb - DEP))
        lato = []  # lato a (s < 0) dall'imbocco al fondo
        if schivo:
            r_fine = rb - schivo[-1][0]
            lato += [P(r_fine + a, -hw - b) for a, b in reversed(schivo)]
            assi[-1] = (th, r_fine - (DEP - schivo[-1][0]))
            lato.append(P(r_fine, -hw))
            lato.append(P(rb - DEP, -hw))
            pts += lato
            pts += [P(*_rifletti(p, ux, uy, vx, vy)) for p in reversed(lato)]
            am = th + math.asin((hw + schivo[-1][1]) / R)
            nb = 2 * math.pi * (k + 1) / N - math.asin((hw + schivo[-1][1]) / R)
            for j in range(1, narc):
                a = am + (nb - am) * j / narc
                pts.append((R * math.cos(a), R * math.sin(a)))
            continue
        lato.append(P(rb, -hw - t - svasa))
        if svasa:
            lato.append(P(rb - svasa, -hw - t))
        if dente:
            lato += [P(rb - 0.8, -hw - t * 0.4), P(rb - 1.0, -hw + dente), P(rb - 1.2, -hw)]
        if piega:
            lato.append(P(rb - 2, -hw))
        lato.append(P(rb - DEP, -hw))
        pts += lato
        pts += [P(*_rifletti(p, ux, uy, vx, vy)) for p in reversed(lato)]
        am = th + math.asin((hw + t + svasa) / R)
        nb = 2 * math.pi * (k + 1) / N - math.asin((hw + t + svasa) / R)
        for j in range(1, narc):
            a = am + (nb - am) * j / narc
            pts.append((R * math.cos(a), R * math.sin(a)))
    return pts, assi


def _rifletti(p, ux, uy, vx, vy):
    r = p[0] * ux + p[1] * uy
    s = p[0] * vx + p[1] * vy
    return r, -s


def dentro(q, assi, w_nuova, dente=0.0):
    """Quanti punti del contorno stanno dentro la fessura nuova (meno larga di w_nuova − 2·dente al dentino), dal fondo
    a 1 mm fuori dal pezzo, e la larghezza più stretta trovata."""
    peggio, n = 99.0, 0
    for th, r0 in assi:
        ux, uy = math.cos(th), math.sin(th)
        vx, vy = -uy, ux
        for x, y in q:
            r, s = x * ux + y * uy, x * vx + y * vy
            if r0 + 0.05 < r < R + 1 and abs(s) < 3:
                peggio = min(peggio, 2 * abs(s))
                if abs(s) < w_nuova / 2 - dente - 1e-6:
                    n += 1
    return n, peggio


def adatta(mod, pts, old=3.17, new=4.0):
    out, tot, sk, _ch = mod.change_thickness([[(pts, True)]], old, new)
    return out[0][0][0], tot["fessura"], len(sk)


def larghezze(mod, pts, old=3.17, new=4.0):
    out, tot, sk, _ch = mod.resize([[(pts, True)]], old, new)
    return out[0][0][0], tot, sk


# ------------------------------------------------------------------ A. il calcolo
print("A. Bocca della fessura")
for piega in (0.5, 1.0, 3.0):
    pts, assi = petali(piega=piega)
    q, k, s = adatta(slots, pts)
    nd, w = dentro(q, assi, 4.0)
    check(f"A1 parete spezzata (si apre di {piega:g}° negli ultimi 2 mm): 8 fessure larghe 4 fino all'imbocco",
          k == 8 and s == 0 and nd == 0 and w >= 4.0 - 1e-6, (k, s, nd, round(w, 3)))
for narc in (40, 200):
    pts, assi = petali(narc=narc)
    q, k, s = adatta(slots, pts)
    nd, w = dentro(q, assi, 4.0)
    check(f"A2 petali tondi con arco fitto ({narc} punti): fessure cambiate (prima saltate), larghe 4 fino all'imbocco",
          k == 8 and s == 0 and nd == 0, (k, s, nd, round(w, 3)))
pts, assi = petali(dente=0.2)
q, k, s = adatta(slots, pts)
nd, w = dentro(q, assi, 4.0, dente=0.2)
check("A3 dentino che tiene il pezzo: si sposta con la parete, la presa resta di 0,2 mm per lato",
      k == 8 and nd == 0 and abs(w - 3.6) < 1e-3, (k, nd, round(w, 3)))
pts, assi = petali(svasa=0.5)
q, k, s = adatta(slots, pts)
nd, w = dentro(q, assi, 4.0)
check("A4 imbocco svasato: fessura larga 4 fino all'imbocco", k == 8 and nd == 0, (k, nd, round(w, 3)))
for nome, kw in (("parete spezzata", {"piega": 1.0}), ("arco fitto", {"narc": 200}), ("dentino", {"dente": 0.2})):
    pts, assi = petali(**kw)
    q, k, s = larghezze(slots, pts)
    nd, _w = dentro(q, assi, 4.0, dente=kw.get("dente", 0.0))
    check(f"A5 «Cambia la larghezza delle fessure», {nome}: stessa cosa", k == 8 and s == 0 and nd == 0, (k, s, nd))
pts, assi = petali(piega=1.0, w=4.0)
q, k, s = larghezze(slots, pts, 4.0, 3.17)
nd, w = dentro(q, assi, 3.17)
fondo = min(math.dist(q[i], q[i + 1]) for i in range(len(q) - 1) if abs(math.dist(q[i], q[i + 1]) - 3.17) < 0.01)
check("A6 stringendo (da 4 a 3,17): fondo giusto, l'imbocco resta aperto (non si chiude sotto la misura)",
      k == 8 and nd == 0 and abs(fondo - 3.17) < 1e-6, (k, nd, fondo))
pts, assi = petali(piega=1.0)
q, k, s = adatta(slots, pts)
prof = [math.dist(q[i], q[i + 1]) for i in range(len(q) - 1)]
fondi = [i for i, L in enumerate(prof) if abs(L - 4.0) < 1e-6]
check("A7 la profondità non cambia e il fondo è largo 4", len(fondi) == 8, len(fondi))
for nome, bocca in (("come nel file di Schivo", BOCCA_SCHIVO), ("con un gruppetto di tratti minuscoli", BOCCA_FITTA)):
    pts, assi = petali(w=3.175, schivo=bocca, narc=60)
    q, k, s = adatta(slots, pts, 3.175, 4.0)
    nd, w = dentro(q, assi, 4.0)
    check(f"A8 imbocco {nome} (punti fitti che si aprono piano): largo 4 fino all'imbocco",
          k == 8 and s == 0 and nd == 0, (k, s, nd, round(w, 3)))

# ------------------------------------------------------------------ B. come prima
print("B. Dove non cambia niente")
pts, assi = petali(narc=8)  # parete di un tratto solo fino all'arco, arco rado: già giusto prima
q_n, k_n, _s = adatta(slots, pts)
q_v, k_v, _s = adatta(vecchio, pts)


def sul_contorno(p, poly):
    best = 99.0
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
        best = min(best, math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t))
    return best


diversi = [i for i, (a, b) in enumerate(zip(q_n, q_v)) if math.dist(a, b) > 1e-9]
check("B1 parete di un tratto e arco rado: come prima, tranne l'ultimo punto di ogni parete, che finisce sul bordo del "
      "petalo invece di sporgere",
      k_n == k_v == 8 and len(q_n) == len(q_v) and len(diversi) == 16
      and all(sul_contorno(q_n[i], pts) < 1e-6 for i in diversi) and dentro(q_n, assi, 4.0)[0] == 0,
      (len(diversi), [round(sul_contorno(q_n[i], pts), 4) for i in diversi][:4]))


def rett(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


piastra = [(0, 0), (40, 0), (40, 20), (22, 20), (22, 12), (18, 12), (18, 20), (0, 20)]  # fessura da 4 dal bordo
foro = rett(5, 5, 9, 15)
for nome, polys in (("fessura dal bordo dritto", [[(piastra, True)]]),
                    ("foro rettangolare", [[(rett(0, 0, 30, 20), True)], [(foro, True)]]),
                    ("piastra con foro", [[(piastra, True), (rett(28, 4, 32, 14), True)]])):
    a = slots.change_thickness(polys, 4.0, 6.0)
    b = vecchio.change_thickness(polys, 4.0, 6.0)
    same = a[1] == b[1] and all(math.dist(p, r) < 1e-9 for sa, sb in zip(a[0], b[0])
                                for (pa, _c), (pb, _d) in zip(sa, sb) for p, r in zip(pa, pb))
    check(f"B2 {nome}: stesso risultato di prima", same and sum(a[1].values()) > 0, (a[1], b[1]))
smusso = [(0, 0), (40, 0), (40, 20), (22.3, 20), (22, 19.7), (22, 12), (18, 12), (18, 19.7), (17.7, 20), (0, 20)]
q, k, s = adatta(slots, smusso, 4.0, 6.0)
check("B3 fessura con smusso di 0,3 mm all'imbocco: lo smusso va sulla parete nuova, larga 6 fino in cima",
      k == 1 and min(abs(x - 20) for x, y in q if 12 < y <= 20) >= 3 - 1e-6, q)

# ------------------------------------------------------------------ C. nella finestra
print("C. Nella finestra, con Annulla")
from freelasercut.core.document import PathShape  # noqa: E402
from freelasercut.ui import dialogs_shapes, main_window as mw  # noqa: E402

w = mw.MainWindow()
pts, assi = petali(piega=1.0, narc=60)
path = QPainterPath()
path.moveTo(*pts[0])
for p in pts[1:]:
    path.lineTo(*p)
path.closeSubpath()
ps = PathShape(path, layer=0)
w.editor.add([ps], "prova")
res = dialogs_shapes.change_thickness(w.editor, [ps], 3.17, 4.0)
nuova = [s for s in w.editor.doc.shapes if s is not ps]
q = [tuple(p) for p in dialogs_shapes._shape_polys(nuova[0])[0][0]] if nuova else []
nd, wmin = dentro(q, assi, 4.0) if q else (None, None)
check("C1 «Adatta gli incastri allo spessore» sul pezzo a petali: 8 fessure, larghe 4 fino all'imbocco",
      res is not None and res[0]["fessura"] == 8 and res[1] == 0 and nd == 0, (res, nd, wmin))
w.editor.undo()
dopo = [tuple(p) for p in dialogs_shapes._shape_polys(w.editor.doc.shapes[0])[0][0]] if w.editor.doc.shapes else []
check("C2 Annulla rimette il pezzo com'era", len(w.editor.doc.shapes) == 1 and len(dopo) == len(pts)
      and all(math.dist(a, b) < 1e-6 for a, b in zip(dopo, pts)), (len(w.editor.doc.shapes), len(dopo), len(pts)))
w.editor.dirty = False
w.close()

# ------------------------------------------------------------------ F. guasti
print("F. Guasti messi apposta")
pts, assi = petali(piega=1.0)
q, k, s = adatta(vecchio, pts)
nd, wv = dentro(q, assi, 4.0)
check("F1 con il calcolo di prima l'imbocco resta stretto (il difetto di Schivo): A1 lo vede",
      k == 8 and nd > 0 and wv < 3.3, (k, nd, round(wv, 3)))
pts, assi = petali(narc=200)
q, k, s = adatta(vecchio, pts)
check("F2 con il calcolo di prima le fessure con l'arco fitto venivano saltate: A2 lo vede", k == 0 and s == 8, (k, s))
pts, assi = petali(dente=0.2)
vera = slots._bocca
slots._bocca = lambda *a: set()  # guasto: la bocca non si sposta
q, k, s = larghezze(slots, pts)
slots._bocca = vera
nd, _w = dentro(q, assi, 4.0, dente=0.2)
check("F3 bocca non spostata con il dentino: A5 lo vede", k == 8 and nd > 0, (k, nd))
vera_v = slots._bocca_vera
slots._bocca_vera = lambda q, *a: q  # guasto: bocca rifatta solo sulla copia semplificata
pts, assi = petali(w=3.175, schivo=BOCCA_FITTA, narc=60)
q, k, s = adatta(slots, pts, 3.175, 4.0)
slots._bocca_vera = vera_v
nd, w = dentro(q, assi, 4.0)
check("F4 bocca solo sulla copia semplificata: A8 lo vede (imbocco a pochi decimi sotto 4)", k == 8 and nd > 0,
      (k, nd, round(w, 3)))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
