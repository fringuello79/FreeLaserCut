# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.14 (rapporto FLC-20261207-1521-73A8, «il programma è molto lento»): le Forbici su un disegno vettorizzato
fermavano la finestra da 6 a 8 secondi a ogni passaggio del mouse. Misurato qui: 2.700 segmenti 1,8 s; 50.000 segmenti
400 s. Cause: (1) per trovare gli incroci ogni segmento si confrontava con ogni altro, in Python; (2) a ogni movimento
del mouse si rimisuravano tutti i segmenti di tutte le forme.
Ora: coppie cercate con una griglia (core/pairs.py), incroci calcolati tutti insieme con le stesse formule
(trim.hits_all), geometria delle forme tenuta in memoria finché il disegno non cambia (trim.Geo).

Il risultato deve essere quello di prima. Qui il calcolo di prima è ricopiato com'era (cuts_rif, nearest_rif) e si
confronta con quello nuovo su centinaia di disegni fatti a caso, compresi i casi difficili (linee sovrapposte, estremi
che toccano, doppioni, curve che si incrociano da sole).
P coppie di riquadri contro il confronto di tutti con tutti;  F curve appiattite insieme;  E punti di taglio uguali;  N linea sotto il mouse uguale;
C cache;  T tempi (rapporto fra nuovo e vecchio, non secondi fissi);  U strumento vero con clic;  X guasti voluti.
Uso: python tests/test_v2314_forbici_veloci.py [classica|banco]
"""
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.core import nodes, pairs, trim  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, GroupShape, ImageShape, PathShape, RectShape  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


# ------------------------------------------------------------------ il calcolo di prima (0.23.13), ricopiato
def cuts_rif(doc, shape):
    """Punti di taglio come li calcolava Trimmer._compute fino alla 0.23.13: ogni segmento con ogni altro."""
    T = trim.Trimmer.__new__(trim.Trimmer)
    T.shape = shape
    T.subs = nodes.from_path(shape.path())
    T.segs = trim.segments(T.subs)
    T._by = {(s.si, s.k): s for s in T.segs}
    T._sub = [dict() for _ in T.subs]
    for s in T.segs:
        T._sub[s.si][s.k] = s
    T._index = {id(sp): i for i, sp in enumerate(T.subs)}
    T.cuts = [[] for _ in T.subs]
    mine = T.segs
    sources = [("self", mine)]
    for s, subs in trim.cutter_subs(doc, shape.bounds()):
        if s is not shape:
            sources.append((s, trim.segments(subs)))
    found = [[] for _ in T.subs]
    for src, segs in sources:
        pts = [[] for _ in T.subs]
        ovl = [[] for _ in T.subs]
        for P in trim._free_ends(segs):
            for A in mine:
                bx = A.box
                if not (bx[0] - trim.TOUCH <= P[0] <= bx[2] + trim.TOUCH and bx[1] - trim.TOUCH <= P[1] <= bx[3] + trim.TOUCH):
                    continue
                t, d = trim._project(A, P)
                if d <= trim.TOUCH:
                    pts[A.si].append(A.k + t)
        for A in mine:
            n = trim.nseg(T.subs[A.si])
            for B in segs:
                if (src == "self" and B is A) or not trim._overlap(A.box, B.box):
                    continue
                nb = src == "self" and B.si == A.si
                hp, ho = trim._hits(A, B)
                for ta, tb in hp:
                    if nb and ((B.k == (A.k + 1) % n and ta > 1 - 1e-6 and tb < 1e-6)
                               or (A.k == (B.k + 1) % n and ta < 1e-6 and tb > 1 - 1e-6)):
                        continue
                    ta, _ = trim._newton(A, B, ta, tb)
                    pts[A.si].append(A.k + ta)
                for a0, a1 in ho:
                    ovl[A.si].append((A.k + a0, A.k + a1))
        for si in range(len(T.subs)):
            if pts[si] or ovl[si]:
                found[si].append((pts[si], ovl[si]))
    for si, sp in enumerate(T.subs):
        cuts = []
        for pts, ovl in found[si]:
            cuts += T._from_source(sp, pts, ovl)
        T.cuts[si] = T._dedup(sp, cuts)
    return T.cuts


def nearest_rif(doc, p, tol):
    """La linea sotto il mouse come la cercava trim.nearest fino alla 0.23.13: tutti i segmenti, uno alla volta."""
    best = None
    for s in reversed(doc.shapes):
        if not trim._visible(doc, s) or isinstance(s, ImageShape):
            continue
        if not s.bounds().adjusted(-tol, -tol, tol, tol).contains(p[0], p[1]):
            continue
        for si, sp in enumerate(nodes.from_path(s.path())):
            for k, (i, j) in enumerate(sp.segments()):
                t, d, _q = nodes.nearest_on_segment(sp, i, j, p)
                if d <= tol and (best is None or d < best[3] - 1e-9):
                    best = (s, si, k + t, d)
    return best


def uguali(c1, c2, eps=1e-9):
    return len(c1) == len(c2) and all(len(a) == len(b) and all(abs(x - y) <= eps for x, y in zip(a, b))
                                      for a, b in zip(c1, c2))


# ------------------------------------------------------------------ P: coppie di riquadri
rng = np.random.default_rng(20261208)


def tutte(A, B, m):
    out = set()
    for i, a in enumerate(A):
        for j, b in enumerate(B):
            if a[0] <= b[2] + m and b[0] <= a[2] + m and a[1] <= b[3] + m and b[1] <= a[3] + m:
                out.add((i, j))
    return out


def riquadri(n, tipo):
    c = rng.uniform(0, 100, (n, 2))
    if tipo == "piccoli":
        s = rng.uniform(0, 1.5, (n, 2))
    elif tipo == "punti":
        s = np.zeros((n, 2))
    elif tipo == "misti":  # uno su dieci è una linea lunga
        s = np.where(rng.random((n, 1)) < 0.1, rng.uniform(0, 120, (n, 2)), rng.uniform(0, 1, (n, 2)))
    elif tipo == "linee":
        s = np.c_[rng.uniform(0, 90, n), np.zeros(n)]
    elif tipo == "uguali":
        c[:] = 50.0
        s = np.ones((n, 2)) * 0.5
    else:  # "griglia": bordi che si toccano esattamente
        c = np.round(c)
        s = np.ones((n, 2))
    return np.c_[c, c + s]


male, casi = [], 0
for tipo in ("piccoli", "punti", "misti", "linee", "uguali", "griglia"):
    for n, m_ in ((0, 5), (1, 1), (30, 40), (70, 70), (150, 90), (300, 200)):
        for marg in (0.0, 1e-6, 1e-3, 0.7):
            A, B = riquadri(n, tipo), riquadri(m_, "piccoli" if tipo == "punti" else tipo)
            ia, ib = pairs.box_pairs(A, B, marg)
            got = list(zip(ia.tolist(), ib.tolist()))
            casi += 1
            if len(got) != len(set(got)) or set(got) != tutte(A, B, marg):
                male.append((tipo, n, m_, marg))
check(f"P1 coppie di riquadri: {casi} casi a caso (piccoli, punti, linee lunghe, uguali, bordi che si toccano, "
      "quattro margini) uguali al confronto di tutti con tutti, nessuna coppia doppia", not male, male[:5])
vecchio_blocco = pairs.BLOCK
pairs.BLOCK = 300
A = riquadri(500, "misti")
ia, ib = pairs.box_pairs(A, A, 1e-6)
pairs.BLOCK = vecchio_blocco
check("P2 anche spezzando il lavoro in blocchi piccoli", set(zip(ia.tolist(), ib.tolist())) == tutte(A, A, 1e-6)
      and len(ia) == len(set(zip(ia.tolist(), ib.tolist()))))
A = riquadri(200, "piccoli")
A[7] = [np.nan, 0, 1, 1]
A[9] = [0, 0, np.inf, 1]
ia, ib = pairs.box_pairs(A, riquadri(200, "piccoli"), 0.0)
check("P3 riquadri con valori non finiti: non toccano niente, nessun errore", not ({7, 9} & set(ia.tolist())))
big = np.c_[rng.uniform(0, 300, (120000, 2)), np.zeros((120000, 2))]
big[:, 2:] = big[:, :2] + rng.uniform(0, 1.0, (120000, 2))
t0 = time.time()
ia, ib = pairs.box_pairs(big, big, 1e-6)
check("P4 120.000 riquadri: meno di 15 secondi (tutti con tutti sarebbero 14 miliardi di confronti)",
      time.time() - t0 < 15.0 and len(ia) >= 120000, round(time.time() - t0, 1))


# ------------------------------------------------------------------ F: curve appiattite tutte insieme
curve = []
for k in range(3000):
    sc = 10 ** rng.uniform(-3, 2.5)
    c = rng.uniform(-1, 1, (4, 2)) * sc + rng.uniform(0, 300, 2)
    if k % 50 == 0:
        c[3] = c[0]  # chiusa su sé stessa (corda nulla)
    if k % 77 == 0:
        c[1], c[2] = c[0], c[3]  # dritta
    if k % 91 == 0:
        c[:] = c[0]  # un punto solo
    curve.append(tuple(tuple(map(float, q)) for q in c))
una = [trim._flatten(c, True) for c in curve]
insieme = trim.flatten_many(curve)
check("F1 3000 curve a caso (da un millesimo a 300 mm, anche chiuse, dritte, ridotte a un punto) appiattite tutte "
      "insieme: punti identici, numero per numero, a quelli di prima",
      len(una) == len(insieme) and all(a[0].shape == b[0].shape and np.array_equal(a[0], b[0])
                                       and np.array_equal(a[1], b[1]) for a, b in zip(una, insieme)))
check("F2 nessuna curva: elenco vuoto", trim.flatten_many([]) == [])


# ------------------------------------------------------------------ disegni a caso
def pline(pts, closed=False):
    pp = QPainterPath()
    pp.moveTo(*pts[0])
    for q in pts[1:]:
        pp.lineTo(*q)
    if closed:
        pp.closeSubpath()
    return PathShape(pp)


def curva(r, n=4, closed=False, at=None):
    at = at if at is not None else r.uniform(10, 90, 2)
    pp = QPainterPath()
    p0 = at + r.uniform(-20, 20, 2)
    pp.moveTo(*p0)
    for _ in range(n):
        a, b, c = (at + r.uniform(-25, 25, 2) for _ in range(3))
        pp.cubicTo(*a, *b, *c)
    if closed:
        pp.closeSubpath()
    return PathShape(pp)


def ellisse(r):
    e = EllipseShape(r.uniform(5, 40), r.uniform(5, 40))
    e.tf = QTransform().translate(r.uniform(10, 80), r.uniform(10, 80)).rotate(r.uniform(0, 90))
    return e


def rett(x, y, w, h, rot=0.0):
    s = RectShape(w, h)
    s.tf = QTransform().translate(x, y).rotate(rot)
    return s


def disegno(seed, tipo):
    r = np.random.default_rng(seed)
    doc = Document()
    S = doc.shapes
    if tipo == "linee":
        for _ in range(int(r.integers(3, 9))):
            S.append(pline([tuple(r.uniform(0, 100, 2)) for _ in range(int(r.integers(2, 7)))], bool(r.integers(0, 2))))
    elif tipo == "curve":
        for _ in range(int(r.integers(2, 6))):
            S.append(curva(r, int(r.integers(1, 6)), bool(r.integers(0, 2))))
        S.append(ellisse(r))
    elif tipo == "misto":
        for _ in range(int(r.integers(2, 5))):
            S.append(pline([tuple(r.uniform(0, 100, 2)) for _ in range(int(r.integers(2, 6)))], bool(r.integers(0, 2))))
        for _ in range(int(r.integers(1, 4))):
            S.append(curva(r, int(r.integers(1, 5)), bool(r.integers(0, 2))))
        S.append(ellisse(r))
        S.append(rett(r.uniform(0, 60), r.uniform(0, 60), r.uniform(5, 40), r.uniform(5, 40), r.uniform(0, 45)))
    elif tipo == "sovrapposte":  # lati in comune, doppioni, tratti sulla stessa retta, coordinate tonde
        x, y, w, h = (float(v) for v in r.integers(5, 40, 4))
        S.append(rett(x, y, w, h))
        S.append(rett(x + w, y, w, h))  # un lato in comune
        S.append(rett(x, y, w, h))  # doppione
        S.append(pline([(x - 5, y), (x + 2 * w + 5, y)]))  # sulla retta del lato basso, più lunga
        S.append(pline([(x + w / 2, y + h), (x + 1.5 * w, y + h)]))  # dentro due lati
        S.append(pline([(x + w / 2, y - 5), (x + w / 2, y + h + 5)]))  # incrocia
    elif tipo == "contatti":  # estremi che toccano una linea (contatto a T) e angoli che si toccano
        x, y = (float(v) for v in r.integers(10, 50, 2))
        S.append(pline([(x, y), (x + 40, y)]))
        S.append(pline([(x + 20, y), (x + 20, y + 30)]))  # T sul primo
        S.append(pline([(x + 40, y), (x + 40, y + 30), (x + 20, y + 30)]))  # angolo sull'estremo, poi tocca
        e = EllipseShape(20, 20)
        e.tf = QTransform().translate(x + 10, y - 20)
        S.append(e)  # il cerchio tocca la prima linea in un punto (tangente)
        S.append(pline([(x + 20, y - 40), (x + 20, y - 20)]))  # estremo esattamente sul cerchio
        S.append(curva(r, 3, False, at=np.array([x + 20, y])))
    elif tipo == "gruppo":
        a, b = pline([(10, 10), (60, 60)]), pline([(10, 60), (60, 10)])
        g = GroupShape([a, b])
        S.append(g)
        S.append(pline([(0, 35), (80, 35)]))
        S.append(curva(r, 3, True))
        hid = pline([(35, 0), (35, 80)])
        hid.hidden = True
        S.append(hid)
    elif tipo == "nodo":  # una curva che si incrocia da sola e una spezzata che ripassa su sé stessa
        pp = QPainterPath()
        pp.moveTo(10, 10)
        pp.cubicTo(120, 10, -40, 60, 70, 60)
        pp.cubicTo(100, 60, 100, 0, 40, 30)
        S.append(PathShape(pp))
        S.append(pline([(0, 0), (50, 0), (50, 20), (20, 20), (20, 0), (20, -10)]))
        S.append(curva(r, 4, True))
    return doc


TIPI = ("linee", "curve", "misto", "sovrapposte", "contatti", "gruppo", "nodo")
N_SEMI = 14
diversi, provate, con_tagli = [], 0, 0
for tipo in TIPI:
    for seme in range(N_SEMI):
        doc = disegno(1000 * TIPI.index(tipo) + seme, tipo)
        for s in doc.shapes:
            if s.hidden:
                continue
            nuovo = trim.Trimmer(doc, s).cuts
            rif = cuts_rif(doc, s)
            provate += 1
            con_tagli += any(rif)
            if not uguali(nuovo, rif):
                diversi.append((tipo, seme, doc.shapes.index(s), nuovo, rif))
check(f"E1 punti di taglio: {provate} forme in {len(TIPI) * N_SEMI} disegni a caso (linee, curve, lati in comune, "
      "doppioni, contatti a T, tangenti, gruppi, nascoste, curve che si incrociano da sole) uguali al calcolo di prima "
      "entro 1e-9", not diversi and con_tagli > provate // 2, (len(diversi), diversi[:1]))
check("E2 …e i disegni di prova hanno davvero dei tagli da trovare (non si confrontano elenchi vuoti)",
      con_tagli > 200, con_tagli)

# ------------------------------------------------------------------ N: la linea sotto il mouse
diversi, provati, trovati = [], 0, 0
for tipo in TIPI:
    for seme in range(6):
        doc = disegno(5000 + 1000 * TIPI.index(tipo) + seme, tipo)
        cache = {}
        r = np.random.default_rng(seme)
        punti = [tuple(r.uniform(-5, 105, 2)) for _ in range(60)]
        # anche punti proprio sulle linee e a un pelo dalla soglia
        for s in doc.shapes:
            for sp in nodes.from_path(s.path()):
                for nd in sp.nodes[:3]:
                    x, y = nd.pt()
                    punti += [(x, y), (x + 0.4999, y), (x, y + 0.5001), (x + 0.3, y - 0.3)]
        for p in punti:
            for tol in (0.5, 2.0):
                a, b = trim.nearest(doc, p, tol, cache), nearest_rif(doc, p, tol)
                provati += 1
                trovati += b is not None
                if (a is None) != (b is None) or (a is not None and (
                        a[0] is not b[0] or a[1] != b[1] or abs(a[2] - b[2]) > 1e-12 or abs(a[3] - b[3]) > 1e-12)):
                    diversi.append((tipo, seme, p, tol, a and a[1:], b and b[1:]))
check(f"N1 linea sotto il mouse: {provati} punti (a caso, sulle linee, a un pelo dalla soglia) → stessa forma, stesso "
      "sottotracciato, stesso punto e stessa distanza di prima", not diversi and trovati > 1000,
      (len(diversi), trovati, diversi[:1]))
doc = disegno(77, "misto")
p = (50.0, 50.0)
check("N2 senza cache il risultato è lo stesso", (lambda a, b: (a is None and b is None) or (a[1:] == b[1:]))(
    trim.nearest(doc, p, 60.0), trim.nearest(doc, p, 60.0, {})))

# ------------------------------------------------------------------ C: cache
cache = {}
g1 = trim.geo_of(doc.shapes[0], cache)
check("C1 la geometria di una forma si calcola una volta sola", trim.geo_of(doc.shapes[0], cache) is g1
      and trim.Trimmer(doc, doc.shapes[0], cache).segs is g1.segs)
altra = pline([(0, 0), (10, 10)])
cache[id(altra)] = g1  # un'altra forma finita per caso sulla stessa chiave
check("C2 una voce della cache di un'altra forma non si usa", trim.geo_of(altra, cache).shape is altra)

# ------------------------------------------------------------------ T: tempi su un disegno vettorizzato
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen  # noqa: E402

from freelasercut.core import trace  # noqa: E402


def al_tratto(W=1500, H=1500):
    """Un disegno al tratto (linee spesse che si incrociano, scritta) come quello del rapporto."""
    im = QImage(W, H, QImage.Format_Grayscale8)
    im.fill(255)
    q = QPainter(im)
    q.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor(0, 0, 0), 10)
    pen.setJoinStyle(Qt.RoundJoin)
    q.setPen(pen)
    for k in range(4):
        q.save()
        q.translate(350 + 230 * k, 600)
        q.rotate(-25 + 14 * k)
        q.drawRoundedRect(-140, -330, 280, 600, 25, 25)
        q.drawEllipse(QPointF(0, -60), 70, 85)
        q.restore()
    for k in range(3):
        cx, cy = 300 + 440 * k, 1150
        for rr in (50, 100, 150, 200):
            q.drawEllipse(QPointF(cx, cy), rr, rr * 0.8)
        for a in range(0, 360, 20):
            q.drawLine(QPointF(cx, cy), QPointF(cx + 205 * math.cos(math.radians(a)), cy + 170 * math.sin(math.radians(a))))
    f = QFont()
    f.setPixelSize(260)
    f.setBold(True)
    pp = QPainterPath()
    pp.addText(120, 1460, f, "LUCKY")
    q.drawPath(pp)
    q.end()
    arr = np.frombuffer(im.constBits(), np.uint8, im.sizeInBytes()).reshape(H, im.bytesPerLine())[:, :W]
    return 1.0 - arr.astype(float) / 255.0


path, info = trace.trace(al_tratto(), 270.0, 270.0, mode="outline", detail=0.5)
doc = Document()
vett = PathShape(path)
doc.shapes.append(vett)
nseg = sum(len(sp.segments()) for sp in nodes.from_path(vett.path()))
t0 = time.time()
rif = cuts_rif(doc, vett)
t_rif = time.time() - t0
cache = {}
t0 = time.time()
nuovo = trim.Trimmer(doc, vett, cache).cuts
t_new = time.time() - t0
check(f"T1 disegno vettorizzato ({nseg} segmenti): stessi punti di taglio di prima", nseg > 1200
      and uguali(nuovo, rif) and sum(len(c) for c in rif) > 20, (nseg, sum(len(c) for c in rif)))
check(f"T2 …in meno di un quinto del tempo (prima {t_rif:.2f} s, ora {t_new:.2f} s)", t_new < t_rif / 5.0,
      (round(t_rif, 2), round(t_new, 2)))
b = vett.bounds()
r = np.random.default_rng(5)
punti = [(r.uniform(b.left(), b.right()), r.uniform(b.top(), b.bottom())) for _ in range(40)]
t0 = time.time()
A = [nearest_rif(doc, p, 0.6) for p in punti]
t_rif = (time.time() - t0) / len(punti)
t0 = time.time()
B = [trim.nearest(doc, p, 0.6, cache) for p in punti]
t_new = (time.time() - t0) / len(punti)
stesso = all((x is None and y is None) or (x is not None and y is not None and x[1] == y[1]
                                           and abs(x[2] - y[2]) < 1e-12) for x, y in zip(A, B))
check(f"T3 movimento del mouse sul disegno vettorizzato: stessa linea trovata, almeno 10 volte più svelto "
      f"(prima {t_rif * 1000:.0f} ms, ora {t_new * 1000:.1f} ms)", stesso and t_new < t_rif / 10.0,
      (stesso, round(t_rif * 1000, 1), round(t_new * 1000, 2)))

# ------------------------------------------------------------------ U: lo strumento vero, con un clic
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1300, 850)
w.show()
app.processEvents()
ed, cv = w.editor, w.canvas
tool = cv.tools["trim"]


class Ev:
    def button(self):
        return Qt.LeftButton

    def buttons(self):
        return Qt.LeftButton

    def modifiers(self):
        return Qt.NoModifier


def metti(*shapes):
    ed.doc.shapes.clear()
    ed.selection = []
    ed.add(list(shapes))
    ed.select([])


metti(pline([(10, 30), (90, 30)]), pline([(30, 10), (30, 60)]), pline([(60, 10), (60, 60)]))
cv.set_tool("trim")
h = tool.find(QPointF(45, 30))
check("U1 tratto rosso fra i due incroci (da 30 a 60 mm)", h is not None
      and abs(h[4].boundingRect().left() - 30) < 1e-6 and abs(h[4].boundingRect().right() - 60) < 1e-6)
geo_prima = dict(tool._geo)
tool.press(Ev(), QPointF(45, 30))
app.processEvents()
orizz = [s for s in ed.doc.shapes if abs(s.bounds().height()) < 1e-6]
check("U2 clic: il tratto è tolto, restano i due pezzi ai lati", len(orizz) == 1 and len(nodes.from_path(orizz[0].path())) == 2
      or len(orizz) == 2, [(s.bounds().left(), s.bounds().right()) for s in orizz])
check("U3 dopo il clic la geometria in memoria è stata buttata (disegno cambiato)",
      geo_prima and not (set(geo_prima) & {k for k, g in tool._geo.items() if g is geo_prima.get(k)}))
h2 = tool.find(QPointF(20, 30))
check("U4 passando sul pezzo rimasto a sinistra: tratto da 10 a 30 mm (geometria nuova, non quella di prima)",
      h2 is not None and abs(h2[4].boundingRect().left() - 10) < 1e-6 and abs(h2[4].boundingRect().right() - 30) < 1e-6,
      h2 and (h2[4].boundingRect().left(), h2[4].boundingRect().right()))
ed.undo()
app.processEvents()
h3 = tool.find(QPointF(45, 30))
check("U5 Annulla: la linea è di nuovo intera e il tratto rosso torna quello di prima", h3 is not None
      and abs(h3[4].boundingRect().left() - 30) < 1e-6 and abs(h3[4].boundingRect().right() - 60) < 1e-6)



def sposta_sul_posto():
    """Una forma cambia senza diventare un altro oggetto (qui: la prima linea verticale va da x = 30 a x = 40)."""
    metti(pline([(10, 30), (90, 30)]), pline([(30, 10), (30, 60)]), pline([(60, 10), (60, 60)]))
    cv.set_tool("trim")
    tool.find(QPointF(45, 30))  # riempie la memoria
    v = next(s for s in ed.doc.shapes if abs(s.bounds().left() - 30) < 1e-6 and s.bounds().width() < 1e-6)
    v.tf = QTransform().translate(10, 0) * v.tf
    v.invalidate()
    ed.changed.emit()
    app.processEvents()
    h = tool.find(QPointF(50, 30))  # sull'orizzontale, fra la verticale spostata (40) e l'altra (60)
    return h is not None and abs(h[4].boundingRect().left() - 40) < 1e-6 and abs(h[4].boundingRect().right() - 60) < 1e-6


check("U6 una forma cambiata sul posto (stesso oggetto): il tratto rosso segue il disegno nuovo (da 40 a 60 mm)",
      sposta_sul_posto())

# ------------------------------------------------------------------ X: guasti voluti
def conta_diversi(tipi=("misto", "sovrapposte", "contatti", "nodo"), semi=4):
    n = 0
    for tipo in tipi:
        for seme in range(semi):
            d = disegno(1000 * TIPI.index(tipo) + seme, tipo)
            for s in d.shapes:
                if not s.hidden and not uguali(trim.Trimmer(d, s).cuts, cuts_rif(d, s)):
                    n += 1
    return n


vera = pairs.box_pairs
pairs.box_pairs = lambda A, B, m=0.0: tuple(x[::2] for x in vera(A, B, m))  # una coppia sì e una no
n1 = conta_diversi()
pairs.box_pairs = vera
check("X1 guasto voluto «metà delle coppie perse»: E1 se ne accorge", n1 > 0, n1)
veri_hits = trim.hits_all
trim.hits_all = lambda MA, MB, same: veri_hits(MA, MB, False)  # ogni nodo fra due segmenti diventa un incrocio
n2 = conta_diversi()
trim.hits_all = veri_hits
check("X2 guasto voluto «i nodi fra due segmenti contano come incroci»: E1 se ne accorge", n2 > 0, n2)
vero_m = trim.PAIR_M
trim.PAIR_M = -0.5  # riquadri ristretti: si perdono gli incroci vicino agli estremi dei tratti
n3 = conta_diversi()
trim.PAIR_M = vero_m
check("X3 guasto voluto «riquadri troppo stretti»: E1 se ne accorge", n3 > 0, n3)
vero_near = trim.Pieces.near
trim.Pieces.near = lambda self, p, tol: vero_near(self, p, tol * 0.4)  # si guarda troppo vicino
d = disegno(5003, "misto")
n4 = sum((trim.nearest(d, p, 2.0, {}) is None) != (nearest_rif(d, p, 2.0) is None)
         for p in [tuple(np.random.default_rng(1).uniform(0, 100, 2)) for _ in range(1)] +
         [tuple(v) for v in np.random.default_rng(2).uniform(0, 100, (300, 2))])
trim.Pieces.near = vero_near
check("X4 guasto voluto «si cercano solo le linee vicinissime»: N1 se ne accorge", n4 > 0, n4)
cv.set_tool("select")
tool._invalidate = lambda *_: setattr(tool, "hover", None)  # la memoria non si butta più (solo per questa prova)
guasto = not sposta_sul_posto()
cv.set_tool("select")
del tool._invalidate
check("X5 guasto voluto «memoria non buttata quando il disegno cambia»: U6 se ne accorge", guasto)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
