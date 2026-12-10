# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.13 (Ale, 6/12: «che le lettere delle parole inserite su tracciato non collidano tra loro… si allontanino il
minimo indispensabile»). Con le lettere rigide (0.23.11), sul lato interno di una curva stretta o a uno spigolo le
teste delle lettere si chiudevano una sull'altra. Ora la lettera che arriverebbe più vicina di un filo (3 %
dell'altezza, almeno 0,15 mm) a una delle tre precedenti scorre in avanti lungo la curva del minimo che basta.

Il controllo qui usa un metodo diverso da quello del programma: sovrapposizioni con i percorsi di Qt e distanze
calcolate a forza bruta, lettera per lettera.
A dove non ci sono urti il tracciato è identico a prima, punto per punto;
B curva stretta e C spigolo: nessuna lettera ne tocca un'altra, distanza almeno un filo;
D il minimo: ogni lettera spostata sta a un filo (non di più) da quella che la fermava;
E il punto d'aggancio (inizio, centro, fine) resta dov'era;
F lettere che si toccano già nel testo dritto (spaziatura stretta) non si allargano; G carattere a linea singola;
H curva chiusa più corta del testo; I finestra «Testo su tracciato» e traduzioni; J file; K tempi;
X guasti voluti.
"""
import json
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PySide6.QtGui import QPainterPath  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core import geom, text as T  # noqa: E402
from freelasercut.core.document import TextPathShape  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


# ------------------------------------------------------------------ strumenti della prova
def testo(s="TESTO SU CURVA", size=10.0, spacing=0.0, family="Arial"):
    return T.text_path(s, family, size, False, False, "left", spacing, 1.0, False, False)


def cerchio(r, cx=0.0, cy=0.0):
    c = QPainterPath()
    c.addEllipse(cx - r, cy - r, 2 * r, 2 * r)
    return c


def arco(r, a0=200.0, a1=-20.0, n=200):
    """Arco aperto da sinistra a destra (in senso orario sul piano): le lettere «sopra» stanno fuori."""
    c = QPainterPath()
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        (c.moveTo if k == 0 else c.lineTo)(r * math.cos(a), -r * math.sin(a))
    return c


def retta(L=200.0):
    c = QPainterPath()
    c.moveTo(0, 0)
    c.lineTo(L, 0)
    return c


def morbida():
    c = QPainterPath()
    c.moveTo(0, 0)
    c.cubicTo(60, 30, 120, -30, 200, 0)
    return c


def spigolo():
    """Una «V» rovesciata con l'angolo a 60°: le lettere sotto stanno nell'angolo."""
    c = QPainterPath()
    c.moveTo(0, 0)
    c.lineTo(50, -86.6)
    c.lineTo(100, 0)
    return c


def lettere(src, out):
    """Il risultato diviso per lettera, con lo stesso numero di contorni di ogni lettera del testo dritto."""
    conta = [len(g[2]) for g in T.glyph_groups(geom.flatten(src, 0.01))]
    polys = geom.flatten(out, 0.01)
    res, i = [], 0
    for n in conta:
        res.append(polys[i:i + n])
        i += n
    return res


def qpath(polys):
    p = QPainterPath()
    for pl in polys:
        if len(pl.pts) < 2:
            continue
        p.moveTo(*pl.pts[0])
        for q in pl.pts[1:]:
            p.lineTo(*q)
        if pl.closed:
            p.closeSubpath()
    return p


def dist_bruta(A, B):
    """Distanza minima punto-lato, in Python puro (lenta ma diversa dal calcolo del programma)."""
    def lati(P):
        out = []
        for pl in P:
            pts = pl.pts
            n = len(pts)
            for k in range(n if pl.closed else n - 1):
                out.append((pts[k], pts[(k + 1) % n]))
        return out

    def bb(P):
        xs = [x for pl in P for x, _y in pl.pts]
        ys = [y for pl in P for _x, y in pl.pts]
        return min(xs), min(ys), max(xs), max(ys)

    a, b = bb(A), bb(B)
    gap = math.hypot(max(0.0, b[0] - a[2], a[0] - b[2]), max(0.0, b[1] - a[3], a[1] - b[3]))
    if gap > 3.0:
        return gap
    best = math.inf
    for X, Y in ((A, B), (B, A)):
        LY = lati(Y)
        for pl in X:
            for (px, py) in pl.pts:
                for (ax, ay), (bx, by) in LY:
                    dx, dy = bx - ax, by - ay
                    L2 = dx * dx + dy * dy
                    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
                    d = math.hypot(px - ax - t * dx, py - ay - t * dy)
                    if d < best:
                        best = d
    return best


def tocchi(src, out, quante=3):
    """Coppie di lettere (fra una e le tre precedenti) che si sovrappongono secondo Qt."""
    L = lettere(src, out)
    Q = [qpath(x) for x in L]
    return [(j, k) for k in range(len(L)) for j in range(max(0, k - quante), k) if Q[j].intersects(Q[k])]


def distanze(src, out, quante=3):
    L = lettere(src, out)
    return {(j, k): dist_bruta(L[j], L[k]) for k in range(len(L)) for j in range(max(0, k - quante), k)}


def punti(path):
    return [tuple((round(x, 9), round(y, 9)) for x, y in pl.pts) for pl in geom.flatten(path, 0.01)]


vero_separa = T._separa


def senza_separa(*a, **k):
    return [0.0] * len(a[0])


def prima(src, curve, *a):
    """Il calcolo della 0.23.12 (lettere rigide senza separazione)."""
    T._separa = senza_separa
    try:
        return T.follow_path(src, curve, *a)
    finally:
        T._separa = vero_separa


H = 10.0
src = testo()
h_txt = src.boundingRect().height()
FILO = T._filo(h_txt)

# ------------------------------------------------------------------ A: nessun urto → identico
for nome, curva, args in (("retta", retta(), (0.5, "center", 0.0, False)),
                          ("curva morbida", morbida(), (0.5, "center", 0.0, False)),
                          ("cerchio grande con le lettere fuori", cerchio(60), (0.25, "center", 0.0, True)),
                          ("arco largo, lettere fuori", arco(80), (0.5, "center", 0.0, False))):
    info = {}
    nuovo = T.follow_path(src, curva, *args, info=info)
    vecchio = prima(src, curva, *args)
    # 0.23.14: la regola vera, misurata qui con il metodo della prova e valida con qualunque carattere. Con l'Arial
    # di Windows (prove su GitHub della 0.23.13) la coppia «VA», stretta dalla crenatura, sull'arco largo finisce più
    # vicina di un filo e viene spostata di 0,09 mm: è giusto, ma la prova diceva «mai nessuna spinta» e falliva
    d_dritte, d_curva = distanze(src, src), distanze(src, vecchio)
    soglie = {k: min(FILO, v) for k, v in d_dritte.items() if v > 1e-6}
    margine = min(d_curva[k] - f for k, f in soglie.items())
    if margine > 0.01:
        check(f"A {nome}: nessuna coppia sotto la soglia → identico a prima punto per punto, nessuna spinta",
              punti(nuovo) == punti(vecchio) and info.get("spinta") == 0.0, (round(margine, 4), info))
    elif margine < -0.01:
        dopo = distanze(src, nuovo)
        check(f"A {nome}: con questo carattere una coppia era sotto la soglia ({margine:.3f} mm) → spostata del "
              "minimo, e ora ogni coppia sta alla sua soglia", info.get("spinta", 0.0) > 0
              and all(dopo[k] >= f - 0.005 for k, f in soglie.items()) and info["spinta"] < 14 * FILO,
              (round(margine, 4), info))
    else:
        check(f"A {nome}: coppia proprio sulla soglia ({margine:.4f} mm), vanno bene tutti e due gli esiti", True)

# ------------------------------------------------------------------ B, C: curva stretta, spigolo
casi = (("B cerchio di raggio 25, lettere dentro", cerchio(25), (0.75, "center", 0.0, False)),
        ("B2 arco di raggio 18, lettere dentro (distanza 3 mm verso il centro)", arco(18), (0.5, "center", 3.0, False)),
        ("C spigolo a 60°, lettere nell'angolo", spigolo(), (0.5, "center", -1.0, False)))
spinti = {}
for nome, curva, args in casi:
    vecchio = prima(src, curva, *args)
    info = {}
    nuovo = T.follow_path(src, curva, *args, info=info)
    tv, tn = tocchi(src, vecchio), tocchi(src, nuovo)
    d = distanze(src, nuovo)
    dmin = min(d.values())
    check(f"{nome}: prima le lettere si toccavano", len(tv) > 0, tv)
    check(f"{nome}: ora nessuna lettera ne tocca un'altra (Qt) e la distanza minima è almeno un filo "
          f"({FILO:.2f} mm)", not tn and dmin >= FILO - 0.005, (tn, round(dmin, 4), info))
    spinti[nome] = (curva, args, nuovo, info)

# ------------------------------------------------------------------ D: il minimo
curva, args, nuovo, info = spinti["B cerchio di raggio 25, lettere dentro"]
T_rec = {}


def spia(*a, **k):
    r = vero_separa(*a, **k)
    T_rec["spinte"] = r
    return r


T._separa = spia
T.follow_path(src, curva, *args)
T._separa = vero_separa
sp = T_rec["spinte"]
d = distanze(src, nuovo)
salti = [k for k in range(1, len(sp)) if sp[k] - sp[k - 1] > 1e-6]
vicine = [min(d[(j, k)] for j in range(max(0, k - 3), k)) for k in salti]
check("D ogni lettera spostata sta a un filo dalla più vicina, non di più (entro 0,02 mm)",
      salti and all(FILO - 0.005 <= v <= FILO + 0.02 for v in vicine), [round(v, 3) for v in vicine])
check("D2 la spinta cresce lettera per lettera (mai indietro)", all(b >= a for a, b in zip(sp, sp[1:])))

# ------------------------------------------------------------------ E: punto d'aggancio
gr = T.glyph_groups(geom.flatten(src, 0.01))
x0, x1 = gr[0][0], gr[-1][1]
c25 = cerchio(25)
tot = geom.flatten(c25, 0.02)[0].length()
for al in ("left", "center", "right"):
    inf = {}
    T.follow_path(src, c25, 0.75, al, 0.0, False, info=inf)
    w = x1 + inf["spinta"]  # il testo va da 0 (inizio della riga) alla fine dell'ultima lettera, più la spinta
    dove = inf["partenza"] + {"left": 0.0, "center": w / 2.0, "right": w}[al]
    check(f"E aggancio «{al}»: il punto della curva scelto resta dov'era (entro 0,01 mm)",
          inf["spinta"] > 0 and abs(dove - 0.75 * tot) < 0.01,
          (round(dove, 4), round(0.75 * tot, 4), inf))

# ------------------------------------------------------------------ F, G: lettere che si toccano apposta
stretto = testo("WAVE AVA", spacing=-1.8)
dr = T._distanze_dritte(T.glyph_groups(geom.flatten(stretto, 0.01)))
attaccate = sum(1 for riga in dr for v in riga if v < 1e-6)
info = {}
st_nuovo = T.follow_path(stretto, morbida(), 0.5, "center", 0.0, False, info=info)
check("F spaziatura stretta (lettere che si toccano già nel testo dritto): su una curva morbida nessuna spinta",
      attaccate > 0 and info["spinta"] == 0.0 and punti(st_nuovo) == punti(prima(stretto, morbida(), 0.5, "center",
                                                                                     0.0, False)), (attaccate, info))
lin = T.text_path("LINEA SINGOLA", "FLC Linea · Sans", 10.0, False, False, "left", 0.0, 1.0, False, False)
inf_l = {}
r_lin = T.follow_path(lin, cerchio(25), 0.75, "center", 0.0, False, info=inf_l)
inf_r = {}
T.follow_path(lin, retta(), 0.5, "center", 0.0, False, info=inf_r)
check("G carattere a linea singola: sulla retta nessuna spinta (i tratti di una lettera non si allargano), sulla "
      "curva stretta un risultato", inf_r["spinta"] == 0.0 and not r_lin.isEmpty() and math.isfinite(inf_l["spinta"]),
      (inf_r, inf_l))

# ------------------------------------------------------------------ H: curva chiusa corta
inf_c = {}
T.follow_path(testo("UN TESTO TROPPO LUNGO PER QUESTO CERCHIO"), cerchio(15), 0.75, "center", 0.0, False, info=inf_c)
inf_ok = {}
T.follow_path(src, cerchio(60), 0.25, "center", 0.0, True, info=inf_ok)
check("H curva chiusa più corta del testo: lo dice (e non lo dice quando c'è posto)",
      inf_c.get("manca") is True and inf_ok.get("manca") is False, (inf_c, inf_ok))

# ------------------------------------------------------------------ I: finestra e traduzioni
from freelasercut.ui import dialogs_textpath as DT  # noqa: E402


class FintoEditor:
    def begin(self, *_a):
        pass

    def preview_changed(self):
        pass

    def commit(self):
        pass

    def cancel(self):
        pass


class Finta(QWidget):
    def __init__(self):
        super().__init__()
        self.editor = FintoEditor()


main = Finta()


def forma(curva, s="TESTO SU CURVA", start=0.75, offset=0.0, reverse=False):
    sh = TextPathShape(s, "Arial", 10.0, curve=DT._elements(curva), start=start, offset=offset, reverse=reverse)
    return sh


dlg = DT.TextPathDialog(main, forma(cerchio(25)))
t1 = dlg.fit.text()
dlg2 = DT.TextPathDialog(main, forma(retta(), start=0.5))
dlg3 = DT.TextPathDialog(main, forma(cerchio(15), "UN TESTO TROPPO LUNGO PER QUESTO CERCHIO"))
check("I1 finestra: con la curva stretta dice di quanto ha allontanato le lettere (con la virgola)",
      t1.startswith("Lettere allontanate di ") and "," in t1.split(" mm")[0] and not dlg.fit.isHidden(), t1)
check("I2 …sulla retta non dice niente", dlg2.fit.isHidden() and dlg2.fit.text() == "")
check("I3 …con la curva chiusa corta lo dice in arancione e suggerisce di rimpicciolire",
      "più corta" in dlg3.fit.text() and "Rimpicciolisci" in dlg3.fit.text() and "color" in dlg3.fit.styleSheet(),
      dlg3.fit.text())
dlg.offset.setValue(-15.0)
app.processEvents()
check("I4 cambiando la distanza dalla curva il testo dell'avviso si rifà", dlg.fit.text() != t1, dlg.fit.text())
FRASI = ["La curva è più corta del testo: le lettere non ci stanno senza toccarsi. Rimpicciolisci il testo o allunga "
         "la curva", "Lettere allontanate di {0} mm in tutto lungo la curva, perché non si tocchino"]
manca = []
for lang in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8"))
    for f in FRASI:
        v = cat.get(f)
        if not v or v == f or ("{0}" in f) != ("{0}" in v):
            manca.append((lang, f[:30]))
check("I5 le due frasi nuove sono tradotte nelle cinque lingue, con lo stesso segnaposto", not manca, manca)
# 0.23.14: l'avviso solo per uno spostamento che si vede (almeno un filo), e mai «0,0 mm»
vero_follow = T.follow_path


def finta_spinta(mm):
    def f(path, curve, *a, info=None, **k):
        r = vero_follow(path, curve, *a, info=info, **k)
        if info is not None:
            info["spinta"] = mm
        return r
    return f


testi = {}
for mm in (0.004, 0.04, 0.09, FILO * 0.9, FILO * 1.1, 2.34):
    T.follow_path = finta_spinta(mm)
    d_ = DT.TextPathDialog(main, forma(arco(80), start=0.5))
    testi[mm] = d_.fit.text()
T.follow_path = vero_follow
check("I6 spostamenti sotto un filo (0,004 · 0,04 · 0,09 mm…): nessun avviso; sopra: avviso con il numero; mai «0,0»",
      all(testi[mm] == "" for mm in (0.004, 0.04, 0.09, FILO * 0.9)) and "2,3 mm" in testi[2.34]
      and testi[FILO * 1.1] != "" and not any("0,0 mm" in t for t in testi.values()), testi)

# ------------------------------------------------------------------ M: il tracciato si ricalcola solo quando serve
conta = {"n": 0}


def contato(*a, **k):
    conta["n"] += 1
    return vero_follow(*a, **k)


T.follow_path = contato
from PySide6.QtGui import QTransform  # noqa: E402

sh = forma(cerchio(25))
p_a = punti(sh.path())
n1 = conta["n"]
for k in range(20):  # trascinata, ruotata, ridimensionata: cambia solo la trasformazione
    sh.tf = QTransform().translate(3.0 * k, 2.0 * k).rotate(5.0 * k).scale(1 + 0.01 * k, 1.0)
    sh.invalidate()
    sh.path()
check("M1 spostando, ruotando e ridimensionando la forma (20 volte) le lettere non si rimettono sulla curva",
      n1 == 1 and conta["n"] == 1, (n1, conta["n"]))
sh.tf = QTransform()
sh.invalidate()
check("M2 …e rimessa al suo posto il tracciato è quello di prima, punto per punto", punti(sh.path()) == p_a
      and sh.fit_info.get("spinta", 0) > 1)
cambi = {"text": "ALTRO TESTO QUI", "family": "DejaVu Serif", "size": 12.0, "bold": True, "italic": True,
         "letter_spacing": 0.8, "upper": True, "start": 0.5, "align": "left", "offset": 2.0, "reverse": True,
         "weld": True, "curve": DT._elements(cerchio(40))}
non_visti = []
for campo, valore in cambi.items():
    sh2 = forma(cerchio(25), s="Testo su Curva")
    sh2.path()
    prima_n, prima_p = conta["n"], punti(sh2.path())
    setattr(sh2, campo, valore)
    sh2.invalidate()
    dopo_p = punti(sh2.path())
    # «salda» può lasciare il tracciato uguale; il carattere pure, se sul sistema quel carattere non c'è e Qt ne usa
    # un altro (Windows non ha «DejaVu Serif»: prova fallita su GitHub con la v0.23.14). Per questi due basta che
    # il tracciato sia stato ricalcolato
    if conta["n"] != prima_n + 1 or (dopo_p == prima_p and campo not in ("weld", "family")):
        non_visti.append(campo)
check(f"M3 cambiando uno qualsiasi dei {len(cambi)} dati (testo, carattere, misura, grassetto, corsivo, spaziatura, "
      "maiuscole, punto, allineamento, distanza, verso, salda, curva) il tracciato si ricalcola", not non_visti,
      non_visti)
sh3 = forma(cerchio(25), s="N{n}")
if sh3.variable:
    from freelasercut.core import variables as V

    a_ = punti(sh3.path())
    sh3.var_offset = (sh3.var_offset or 0) + 7
    sh3.invalidate()
    check("M4 testo variabile: quando cambia il valore mostrato il tracciato si ricalcola", punti(sh3.path()) != a_
          or sh3.shown_text() == "N{n}")
T.follow_path = vero_follow

# ------------------------------------------------------------------ J: file
sh = forma(cerchio(25))
sh.local_path()
par = sh.params()
check("J1 nel file niente di nuovo (la spinta si ricalcola, non si salva)",
      "fit_info" not in par and "fit_info" not in json.dumps(par))
sh2 = TextPathShape(par.pop("text"), par.pop("family"), par.pop("size"), **{k: v for k, v in par.items()
                                                                            if k not in ("kind", "layer")})
check("J2 riaperto dal file: stesso tracciato", punti(sh2.local_path()) == punti(sh.local_path()))

# ------------------------------------------------------------------ K: tempi
lungo = testo("LA VOLPE VELOCE SALTA IL CANE PIGRO E TORNA A CASA CON SETTANTA LETTERE IN FILA ORA")
t0 = time.time()
inf_k = {}
T.follow_path(lungo, arco(40), 0.5, "center", -12.0, False, info=inf_k)
dt = time.time() - t0
check("K 70 lettere su una curva stretta: meno di 4 s", dt < 4.0, round(dt, 2))

# ------------------------------------------------------------------ V: i conti svelti della 0.23.14 danno lo stesso
def lenta(A, B, oltre=None):
    """La distanza fra due lettere fatta per esteso: tocco e contenimento con i percorsi di Qt, poi ogni estremo di
    ogni lato contro ogni lato dell'altra, senza scartare niente."""
    A, B = T._lettera(A), T._lettera(B)
    SA, SB = A.segs(), B.segs()
    if not len(SA) or not len(SB):
        return math.inf
    if qpath(A.polys()).intersects(qpath(B.polys())):
        return 0.0
    best = math.inf
    for P, S in ((np.vstack([SA[:, 0:2], SA[:, 2:4]]), SB), (np.vstack([SB[:, 0:2], SB[:, 2:4]]), SA)):
        a, b = S[None, :, 0:2], S[None, :, 2:4]
        ab = b - a
        L2 = (ab ** 2).sum(-1)
        ap = P[:, None, :] - a
        tt = np.clip(np.where(L2 > 0, (ap * ab).sum(-1) / np.where(L2 > 0, L2, 1.0), 0.0), 0.0, 1.0)
        best = min(best, float(np.sqrt(((ap - tt[..., None] * ab) ** 2).sum(-1)).min()))
    return best


vera_d = T._distanza
male, provate = [], 0
for nome, (curva, args, nuovo, info) in spinti.items():
    for L in (lettere(src, prima(src, curva, *args)), lettere(src, nuovo)):
        for k in range(len(L)):
            for j_ in range(max(0, k - 3), k):
                esatta = lenta(L[j_], L[k])
                for soglia in (0.05, FILO, 1.0, None):
                    svelta = vera_d(L[j_], L[k], oltre=soglia)
                    provate += 1
                    if soglia is None or esatta <= soglia:
                        if abs(svelta - esatta) > 1e-9:
                            male.append((nome, j_, k, soglia, esatta, svelta))
                    elif not svelta > soglia:
                        male.append((nome, j_, k, soglia, esatta, svelta))
check(f"V1 distanza fra due lettere, conto svelto contro conto per esteso ({provate} confronti, lettere che si "
      "toccano, vicine e lontane, quattro soglie): uguale quando è sotto la soglia, sopra la soglia quando la supera",
      not male and provate > 300, male[:3])
conf = []
for nome, (curva, args, nuovo, info) in spinti.items():
    T._distanza = lenta
    inf_l = {}
    T.follow_path(src, curva, *args, info=inf_l)
    T._distanza = vera_d
    conf.append((nome[:2], round(info["spinta"], 4), round(inf_l["spinta"], 4)))
check("V2 le spinte calcolate con il conto svelto sono quelle del conto per esteso (entro 0,02 mm in tutto)",
      all(abs(a - b) < 0.02 for _n, a, b in conf), conf)

# ------------------------------------------------------------------ X: guasti voluti
curva, args, _n, _i = spinti["B cerchio di raggio 25, lettere dentro"]
T._separa = senza_separa
check("X1 guasto voluto «nessuna separazione»: B se ne accorge", tocchi(src, T.follow_path(src, curva, *args)))
T._separa = vero_separa
vf, vm = T.FILO_FRAZ, T.FILO_MIN
T.FILO_FRAZ, T.FILO_MIN = 0.0, 1e-4
d_x2 = min(distanze(src, T.follow_path(src, curva, *args)).values())
T.FILO_FRAZ, T.FILO_MIN = vf, vm
check("X2 guasto voluto «filo a zero»: la distanza minima scende sotto il filo e B se ne accorgerebbe",
      d_x2 < FILO - 0.005, round(d_x2, 4))
vd = T._distanza


def grossolana(A, B, oltre=None):
    return vd(A, B, oltre) - 0.05  # lettere tenute 0,05 mm più lontane del dovuto


T._distanza = grossolana
nuovo_x3 = T.follow_path(src, curva, *args)
T._distanza = vd
d3 = distanze(src, nuovo_x3)
T._separa = spia
T.follow_path(src, curva, *args)
T._separa = vero_separa
sp3 = T_rec["spinte"]
salti3 = [k for k in range(1, len(sp3)) if sp3[k] - sp3[k - 1] > 1e-6]
v3 = [min(d3[(j, k)] for j in range(max(0, k - 3), k)) for k in salti3]
check("X3 guasto voluto «più del minimo»: D se ne accorge", any(v > FILO + 0.02 for v in v3), [round(v, 3) for v in v3])
vdr = T._distanze_dritte
T._distanze_dritte = lambda groups, oltre=None: [[math.inf] * min(k, 3) for k in range(len(groups))]
inf_x4 = {}
T.follow_path(stretto, morbida(), 0.5, "center", 0.0, False, info=inf_x4)
T._distanze_dritte = vdr
check("X4 guasto voluto «lettere attaccate apposta separate lo stesso»: F se ne accorge", inf_x4["spinta"] > 0,
      inf_x4)
inf_x5 = {}
T.follow_path(src, c25, 0.75, "right", 0.0, False, info=inf_x5)
senza_assest = (inf_x5["partenza"] + inf_x5["spinta"]) + x1 + inf_x5["spinta"]  # partenza non spostata
check("X5 guasto voluto «aggancio non riassestato»: E se ne accorgerebbe (fine spostata della spinta)",
      abs(senza_assest - 0.75 * tot) > 0.5, round(senza_assest - 0.75 * tot, 3))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
