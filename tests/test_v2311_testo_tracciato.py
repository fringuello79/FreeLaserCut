# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.11 — Testo su tracciato con le lettere rigide (segnalazione di Evoluzione2, 1/12/2026).

Su un tracciato disegnato a mano le lettere tonde («O», «R», «Q») venivano seghettate e storte: ogni punto della
lettera seguiva la direzione del pezzetto di curva sotto di lui, e gli spigolini della curva finivano dentro le
lettere. Adesso ogni lettera si sposta e ruota tutta insieme, senza deformarsi.

A. sulla curva liscia il testo sta dove stava (stesso verso, stessa posizione, stessa distanza);
B. sulla curva «a mano» ogni lettera è identica a quella dritta (solo spostata e ruotata): forma, area, perimetro;
C. i contorni di una lettera restano insieme (buco della O, puntino della i), le lettere vicine restano separate;
D. testo saldato: le lettere si mettono sulla curva prima di saldarle; curva chiusa e distanza dalla curva;
E. il progetto si salva e si riapre uguale;
F. guasti messi apposta.
"""
import math
import os
import random
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ.setdefault("FLC_UI", "classica")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtGui import QPainterPath  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core import geom, text as T  # noqa: E402
from freelasercut.core.document import Document, TextPathShape  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info)


def area(pts):
    return abs(sum(pts[i][0] * pts[i - 1][1] - pts[i - 1][0] * pts[i][1] for i in range(len(pts)))) / 2.0


def perimeter(pts):
    return sum(math.dist(pts[i], pts[i - 1]) for i in range(len(pts)))


def hand_curve(jitter=0.012, seed=3, n=400):
    """Ovale «disegnato a mano»: centinaia di pezzetti, ognuno un po' storto."""
    rnd = random.Random(seed)
    c = QPainterPath()
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        r = 1 + jitter * rnd.uniform(-1, 1)
        x, y = 60 * r * math.cos(a), 32 * r * math.sin(a)
        (c.moveTo if k == 0 else c.lineTo)(x, y)
    return c


def smooth_curve():
    c = QPainterPath()
    c.moveTo(0, 0)
    c.cubicTo(40, 50, 80, -50, 120, 0)
    return c


def contours(path, tol=0.01):
    return [p for p in geom.flatten(path, tol) if len(p.pts) >= 3]


def old_follow(path, curve, start=0.5, align="center", offset=0.0, reverse=False):
    """Il calcolo della 0.23.10 (punto per punto), per il confronto e per il guasto voluto."""
    cpolys = [p for p in geom.flatten(curve, 0.02) if len(p.pts) >= 2]
    cp = max(cpolys, key=lambda p: p.length())
    pts = list(cp.pts)
    if cp.closed:
        pts.append(pts[0])
    if reverse:
        pts.reverse()
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.dist(pts[i - 1], pts[i]))
    total = cum[-1]
    b = path.boundingRect()
    width = max(b.right(), 0.0)
    s0 = start * total - {"left": 0.0, "center": width / 2.0, "right": width}.get(align, width / 2.0)
    import bisect

    def at(s):
        if cp.closed:
            s %= total
        i = 1 if s <= 0 else (len(pts) - 1 if s >= total else max(1, bisect.bisect_left(cum, s)))
        (x1, y1), (x2, y2) = pts[i - 1], pts[i]
        seg = max(cum[i] - cum[i - 1], 1e-12)
        t = (s - cum[i - 1]) / seg
        return x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, (x2 - x1) / seg, (y2 - y1) / seg

    out = []
    for pl in geom.flatten(path, 0.01):
        src = list(pl.pts)
        dense = []
        for i in range(len(src) - 1):
            (x1, y1), (x2, y2) = src[i], src[i + 1]
            n = max(1, int(math.dist((x1, y1), (x2, y2)) / 0.3))
            dense += [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(n)]
        dense.append(src[-1])
        w = []
        for x, y in dense:
            px, py, tx, ty = at(s0 + x)
            d = y + offset
            w.append((px - ty * d, py + tx * d))
        out.append(geom.Poly(w, pl.closed))
    return geom.polys_to_path(out)


def rigid_ok(straight, placed, tol=1e-3):
    """Ogni contorno messo sulla curva ha la stessa area e lo stesso perimetro del contorno dritto (rigido)."""
    a, b = contours(straight), contours(placed)
    if len(a) != len(b):
        return False, f"contorni {len(a)} → {len(b)}"
    worst = 0.0
    for p, q in zip(a, b):
        worst = max(worst, abs(area(p.pts) - area(q.pts)) / max(area(p.pts), 1e-9),
                    abs(perimeter(p.pts) - perimeter(q.pts)) / max(perimeter(p.pts), 1e-9))
    return worst < tol, f"scarto massimo {worst * 100:.4f} %"


def max_dist_to(path, curve):
    cpts = [pt for p in geom.flatten(curve, 0.05) for pt in p.pts]
    return max(min(math.dist(q, c) for c in cpts) for p in geom.flatten(path, 0.2) for q in p.pts)


# ====================================================================== A. curva liscia: come prima
print("--- A. sulla curva liscia il testo resta dove stava")
txt = T.text_path("CURVA", "Arial", 8)
cur = smooth_curve()
new = T.follow_path(txt, cur, 0.5, "center", 0.0)
old = old_follow(txt, cur, 0.5, "center", 0.0)
bn, bo = new.boundingRect(), old.boundingRect()
check("A1 stesso centro (entro 0,6 mm)", math.dist((bn.center().x(), bn.center().y()), (bo.center().x(), bo.center().y())) < 0.6,
      f"{bn.center().x():.2f},{bn.center().y():.2f} contro {bo.center().x():.2f},{bo.center().y():.2f}")
check("A2 stessa ingombro (entro 1,5 mm per lato)", abs(bn.width() - bo.width()) < 1.5 and abs(bn.height() - bo.height()) < 1.5,
      f"{bn.width():.1f}×{bn.height():.1f} contro {bo.width():.1f}×{bo.height():.1f}")
check("A3 le lettere restano a ridosso della curva", max_dist_to(new, cur) < 8 * 1.2)
off = T.follow_path(txt, cur, 0.5, "center", 5.0).boundingRect()
check("A4 distanza dalla curva: il testo si allontana dalla stessa parte di prima",
      (off.center().y() - bn.center().y()) * (old_follow(txt, cur, 0.5, "center", 5.0).boundingRect().center().y()
                                               - bo.center().y()) > 0)
rev_n = T.follow_path(txt, cur, 0.5, "center", 0.0, True).boundingRect()
rev_o = old_follow(txt, cur, 0.5, "center", 0.0, True).boundingRect()
check("A5 al contrario: stessa parte della curva di prima", abs(rev_n.center().y() - rev_o.center().y()) < 0.8,
      f"{rev_n.center().y():.2f} contro {rev_o.center().y():.2f}")

# ====================================================================== B. curva a mano: lettere rigide
print("--- B. curva disegnata a mano: ogni lettera identica a quella dritta")
hand = hand_curve()
for word, fam in (("VERONICA", "Arial"), ("ROQ", "Arial"), ("GAIA", "Times New Roman"), ("ciao", "futural")):
    straight = T.text_path(word, fam, 14)
    placed = T.follow_path(straight, hand, 0.25, "center", 0.0, True)
    ok, info = rigid_ok(straight, placed)
    check(f"B «{word}» ({fam}): forme identiche, solo spostate e ruotate", ok, info)
straight = T.text_path("ROQ", "Arial", 14)
ok_old, info_old = rigid_ok(straight, old_follow(straight, hand, 0.25, "center", 0.0, True))
check("B il calcolo vecchio, sulla stessa curva, le deformava (il difetto è riprodotto)", not ok_old, info_old)
placed = T.follow_path(T.text_path("VERONICA", "Arial", 14), hand, 0.25, "center", 0.0, True)
check("B le lettere stanno sulla curva (nessuna più lontana dell'altezza del testo)", max_dist_to(placed, hand) < 14 * 1.2)

# ====================================================================== C. raggruppamento per lettera
print("--- C. contorni raggruppati per lettera")
g = T.glyph_groups(geom.flatten(T.text_path("VERONICA", "Arial", 14), 0.01))
check("C1 VERONICA = 8 lettere (il buco della O e della R stanno con la loro lettera)", len(g) == 8, len(g))
g = T.glyph_groups(geom.flatten(T.text_path("fili", "Arial", 14), 0.01))
check("C2 «fili»: 4 lettere (il puntino della i sta con la sua asta)", len(g) == 4, len(g))
g = T.glyph_groups(geom.flatten(T.text_path("AV", "Arial", 14), 0.01))
check("C3 «AV» (lettere che si toccano nel verso del testo): restano 2", len(g) == 2, len(g))
g = T.glyph_groups(geom.flatten(T.text_path("Àè", "Arial", 14), 0.01))
check("C4 lettere accentate: l'accento sta con la sua lettera", len(g) == 2, len(g))

# ====================================================================== D. saldato, chiusa, distanza
print("--- D. testo saldato, curva chiusa, distanza")
# elementi del percorso nel formato del file: [tipo, x, y] (0 = vai a, 1 = linea)
CIRCLE = [[0, 40.0, 0.0]] + [[1, 40 * math.cos(a / 90 * math.pi), 40 * math.sin(a / 90 * math.pi)] for a in range(1, 181)]
# «MMMMMM» con spaziatura −4 mm e saldato: tutte le lettere si toccano, saldate diventano un contorno solo
import numpy as np  # noqa: E402


def bend(path):
    """Quanto il testo è curvo: spessore della nuvola di punti attorno alla sua retta migliore (mm)."""
    P = np.array([q for p in geom.flatten(path, 0.05) for q in p.pts])
    P = P - P.mean(0)
    d = P @ np.linalg.svd(P, full_matrices=False)[2][1]
    return float(d.max() - d.min())


tp = TextPathShape("MMMMMM", "Arial", 14, curve=CIRCLE, weld=True, letter_spacing=-4.0)
CIRCLE_PATH = tp.curve_path()
bw = bend(tp.local_path())
check("D1 saldato: le lettere seguono il cerchio una per una (il testo è curvo, non dritto come un pezzo unico)",
      bw > 14 * 1.5, f"curvatura {bw:.1f} mm")
straight = T.text_path("ABC", "Arial", 10)
for st in (0.0, 0.99):
    placed = T.follow_path(straight, hand_curve(0.0), st, "center", 0.0)
    ok, info = rigid_ok(straight, placed)
    check(f"D3 curva chiusa, testo a cavallo del punto di partenza (start {st}): lettere intere", ok, info)
cur = smooth_curve()
cpts = [pt for p in geom.flatten(cur, 0.02) for pt in p.pts]


def centre_dist(d):
    gb = T.follow_path(T.text_path("I", "Arial", 10), cur, 0.5, "center", d).boundingRect()
    return min(math.dist((gb.center().x(), gb.center().y()), q) for q in cpts)


d0 = centre_dist(0.0)
check("D4 distanza +3 mm: il centro della lettera si allontana di 3 mm", abs(centre_dist(3.0) - d0 - 3.0) < 0.5,
      f"{centre_dist(3.0) - d0:.2f} mm")
check("D4 distanza −2 mm: il centro della lettera si avvicina di 2 mm", abs(d0 - centre_dist(-2.0) - 2.0) < 0.5,
      f"{d0 - centre_dist(-2.0):.2f} mm")

# ====================================================================== E. salva e riapri
print("--- E. salvataggio")
doc = Document()
tp = TextPathShape("VERONICA", "Arial", 14, curve=[[0, 0.0, 0.0], [2, 40.0, 50.0], [3, 80.0, -50.0], [3, 120.0, 0.0]],
                   start=0.5)
doc.add(tp)
fn = os.path.join(tempfile.mkdtemp(), "t.flcut")
doc.save(fn)
d2 = Document.load(fn)
a = tp.local_path().boundingRect()
bb = d2.shapes[0].local_path().boundingRect()
check("E il testo su tracciato si riapre identico", abs(a.width() - bb.width()) < 1e-6 and abs(a.height() - bb.height()) < 1e-6)

# ====================================================================== F. guasti voluti
print("--- F. guasti messi apposta")
vero = T.follow_path
T_follow_old = old_follow
straight = T.text_path("ROQ", "Arial", 14)
ok, _ = rigid_ok(straight, T_follow_old(straight, hand, 0.25, "center", 0.0, True))
check("F1 tornando al calcolo punto per punto, la prova B lo vede", not ok)
vero_g = T.glyph_groups
T.glyph_groups = lambda polys: [(min(p[0] for p in pl.pts), max(p[0] for p in pl.pts), [pl]) for pl in polys if pl.pts]
g = T.glyph_groups(geom.flatten(T.text_path("VERONICA", "Arial", 14), 0.01))
T.glyph_groups = vero_g
check("F2 se ogni contorno fosse una lettera a sé, la prova C1 lo vedrebbe", len(g) != 8, len(g))
weld_first = geom.polys_to_path(geom.union_all(geom.flatten(T.text_path("MMMMMM", "Arial", 14, letter_spacing=-4.0), 0.02)))
bw = bend(T.follow_path(weld_first, CIRCLE_PATH, 0.5, "center"))
check("F3 saldando prima di metterle sulla curva il testo resterebbe dritto come un pezzo unico: la prova D1 lo vede",
      bw <= 14 * 1.5, f"curvatura {bw:.1f} mm")

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
