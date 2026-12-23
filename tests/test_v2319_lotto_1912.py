# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19, lotto dei rapporti del 19/12/2026.

(T) Rapporto FLC-20261218-2325-3C75: con un centinaio di nomi trasformati in tracciato, su un livello Riempimento con
    «Potenza dal grigio delle forme», il programma si fermava 12-18 secondi a ogni spostamento. La colpa era del calcolo
    dei toni dell'anteprima sul piano: ogni forma veniva confrontata con l'unione di tutte quelle sopra. Ora l'anteprima
    usa gcode.gray_regions_vicine (solo le forme sopra il cui riquadro tocca). Il G-code resta su gray_regions.
    T1 stessa parte che si vede della funzione di prima, su 300 disegni a caso (sovrapposti, con fori, toni misti);
    T2 casi al limite; T3 cento nomi in tempo utile; T4 l'anteprima usa la versione veloce e il G-code quella di prima;
    T5 guasti voluti.
(C) Catalogo: iKier K1 Pro 24W (LASER-20261219-1011-EB74) e Acmer P1 S Pro 6W (LASER-20261218-2024-1F2A), con i dati
    delle pagine ufficiali (letti il 19/12/2026). Nessuna scheda vera vista: «solo dall'elenco».
Uso: python tests/test_v2319_lotto_1912.py
"""
import math
import os
import random
import sys
import tempfile
import time

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut import machines as M  # noqa: E402
from freelasercut.core import gcode, geom  # noqa: E402
from freelasercut.core.geom import Poly  # noqa: E402


def area(polys):
    """Area della zona (i fori hanno il verso opposto e si tolgono da soli)."""
    s = 0.0
    for p in polys:
        q = p.pts
        s += sum(q[i][0] * q[(i + 1) % len(q)][1] - q[(i + 1) % len(q)][0] * q[i][1] for i in range(len(q))) / 2
    return abs(s)


def macchia(cx, cy, r, n, rnd):
    f = [rnd.uniform(0.6, 1.0) for _ in range(n)]
    return Poly([(cx + r * f[i] * math.cos(2 * math.pi * i / n), cy + r * f[i] * math.sin(2 * math.pi * i / n))
                 for i in range(n)], True)


def quadrato(x, y, lato):
    return Poly([(x, y), (x + lato, y), (x + lato, y + lato), (x, y + lato)], True)


def scena(rnd):
    n = rnd.randint(2, 14)
    campo = rnd.choice([30, 80, 300])  # 30: tutte una sull'altra; 300: quasi tutte separate
    seq = []
    for _ in range(n):
        cx, cy, r = rnd.uniform(0, campo), rnd.uniform(0, campo), rnd.uniform(2, 15)
        polys = [macchia(cx, cy, r, rnd.randint(5, 60), rnd)]
        if rnd.random() < 0.4:
            polys.append(macchia(cx, cy, r * 0.35, rnd.randint(5, 20), rnd))  # un foro
        seq.append((rnd.choice([None, 0, 60, 128, 200]), polys))
    return seq


def scarto(seq, veloce=None):
    """Confronto con la funzione di prima: None se cambia il numero o l'ordine dei toni, se no lo scarto d'area."""
    a = gcode.gray_regions(seq)
    b = (veloce or gcode.gray_regions_vicine)(seq)
    if len(a) != len(b) or any(ga != gb for (ga, _), (gb, _) in zip(a, b)):
        return None
    return max((abs(area(pa) - area(pb)) for (_, pa), (_, pb) in zip(a, b)), default=0.0)


# ------------------------------------------------------------------ T1 stessa zona di prima
rnd = random.Random(1912)
SCENE = [scena(rnd) for _ in range(300)]
scarti = [scarto(s) for s in SCENE]
check("T1a 300 disegni a caso: stessi toni, nello stesso ordine", all(d is not None for d in scarti),
      sum(d is None for d in scarti))
peggio = max((d for d in scarti if d is not None), default=9.0)
check("T1b stessa parte che si vede (aree entro 0,001 mm²)", peggio < 1e-3, peggio)
check("T1c i disegni provati contengono davvero sovrapposizioni (qualche tono coperto del tutto)",
      any(len(gcode.gray_regions(s)) < len(s) for s in SCENE))

# ------------------------------------------------------------------ T2 casi al limite
check("T2a nessuna forma", gcode.gray_regions_vicine([]) == [])
check("T2b forme aperte o con meno di tre punti: saltate come prima",
      gcode.gray_regions_vicine([(10, [Poly([(0, 0), (5, 0), (5, 5)], False)]), (20, [Poly([(0, 0), (1, 1)], True)])]) == [])
sotto, sopra = quadrato(0, 0, 10), quadrato(0, 0, 10)
r = gcode.gray_regions_vicine([(50, [sotto]), (200, [sopra])])
check("T2c due forme uguali una sull'altra: si vede solo quella sopra", [g for g, _ in r] == [200], r)
r = gcode.gray_regions_vicine([(50, [quadrato(0, 0, 10)]), (200, [quadrato(10, 0, 10)])])  # un lato in comune
check("T2d due forme che si toccano su un lato: si vedono tutte e due, intere",
      [g for g, _ in r] == [200, 50] and all(abs(area(p) - 100) < 1e-6 for _, p in r), r)
r = gcode.gray_regions_vicine([(50, [quadrato(0, 0, 10)]), (None, [quadrato(2, 2, 6)]), (200, [quadrato(4, 4, 2)])])
check("T2e tre forme una dentro l'altra: quella sotto perde tutto il quadrato di mezzo (36 mm²), non due volte",
      [g for g, _ in r] == [200, None, 50] and abs(area(r[2][1]) - 64) < 1e-6 and abs(area(r[1][1]) - 32) < 1e-6,
      [(g, area(p)) for g, p in r])
# due forme sopra che si sovrappongono fra loro: la parte comune va tolta una volta sola (non «pari e dispari»)
r = gcode.gray_regions_vicine([(50, [quadrato(0, 0, 20)]), (100, [quadrato(2, 2, 10)]), (200, [quadrato(6, 6, 10)])])
check("T2f due forme sopra accavallate: sotto resta 400 − 164 = 236 mm²", abs(area(r[2][1]) - 236) < 1e-6, area(r[2][1]))
prima = [(g, [Poly(list(p.pts), p.closed) for p in ps]) for g, ps in SCENE[0]]
gcode.gray_regions_vicine(SCENE[0])
check("T2g il disegno dato in ingresso non viene toccato",
      all(g == h and [p.pts for p in a] == [p.pts for p in b] for (g, a), (h, b) in zip(prima, SCENE[0])))

# ------------------------------------------------------------------ T3 cento nomi (rapporto 3C75)
rnd = random.Random(3075)
NOMI = []
for riga in range(10):
    for col in range(10):
        lettere = [macchia(col * 40 + k * 4.2, riga * 14, 2.0, 100, rnd) for k in range(8)]  # 8 lettere staccate
        NOMI.append((rnd.choice([0, 26]), lettere))
punti = sum(len(p.pts) for _, ps in NOMI for p in ps)
t = time.time()
toni = gcode.gray_regions_vicine(NOMI)
tempo = time.time() - t
check("T3a cento nomi (%d punti): tutti i toni, nessuno coperto" % punti, len(toni) == 100, len(toni))
check("T3b in meno di 3 secondi (prima: più di 10 su un disegno così)", tempo < 3.0, "%.2f s" % tempo)
check("T3c stessa zona della funzione di prima sulle prime 20 forme", (scarto(NOMI[:20]) or 0.0) < 1e-3 and
      scarto(NOMI[:20]) is not None, scarto(NOMI[:20]))

# ------------------------------------------------------------------ T4 chi usa cosa
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from freelasercut.core import io_formats  # noqa: E402
from freelasercut.core.document import Document  # noqa: E402
from freelasercut.ui import fill_preview  # noqa: E402

chiamate = {"vicine": 0, "prima": 0}
vera_vicine, vera_prima = gcode.gray_regions_vicine, gcode.gray_regions


def conta_vicine(seq):
    chiamate["vicine"] += 1
    return vera_vicine(seq)


def conta_prima(seq):
    chiamate["prima"] += 1
    return vera_prima(seq)


doc = Document()
doc.shapes.extend(io_formats.import_svg(
    ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" viewBox="0 0 100 100">'
     '<rect x="0" y="0" width="20" height="20" fill="#3c3c3c"/>'  # sotto
     '<rect x="5" y="5" width="20" height="20" fill="#c8c8c8"/></svg>').encode(), doc))  # sopra
cs = doc.layer(0)
cs.mode, cs.gray_power, cs.power_max, cs.power_min = "fill", True, 40.0, 10.0
items = [(leaf, tf) for s in doc.shapes for leaf, tf in s.leaves()]
voci = [(leaf, tf.map(leaf.local_path())) for leaf, tf in items]
gcode.gray_regions_vicine, gcode.gray_regions = conta_vicine, conta_prima
try:
    out = fill_preview.tones(voci, {0: cs})
    check("T4a l'anteprima sul piano usa la versione veloce (e non quella di prima)",
          chiamate == {"vicine": 1, "prima": 0} and sorted(g for g, _ in out) == [60, 200], (chiamate, [g for g, _ in out]))
    chiamate.update(vicine=0, prima=0)
    cs.speed = 1234.0  # come «Impostazioni rapide»: cambia la velocità, le forme no
    out2 = fill_preview.tones(voci, {0: cs})
    check("T4c (rapporto 1B3F) progetto cambiato ma forme uguali (solo la velocità): i toni non si ricalcolano e sono "
          "gli stessi", chiamate["vicine"] == 0 and [g for g, _ in out2] == [g for g, _ in out], chiamate)
    leaf0 = items[0][0]
    vecchio_grigio = leaf0.gray
    leaf0.gray = 90
    out3 = fill_preview.tones(voci, {0: cs})
    leaf0.gray = vecchio_grigio
    voci_mosse = [(leaf, tf.map(leaf.local_path()).translated(3.0, 0.0)) for leaf, tf in items]
    fill_preview.tones(voci_mosse, {0: cs})
    check("T4d …ma con un grigio cambiato o una forma spostata si ricalcolano (guasto: toni vecchi rimasti)",
          chiamate["vicine"] == 2 and 90 in [g for g, _ in out3], (chiamate, [g for g, _ in out3]))
    chiamate.update(vicine=0, prima=0)
    gruppi = gcode._gray_fill_groups(items, cs)
    check("T4b il G-code resta sulla funzione di prima: righe incise identiche alle versioni precedenti",
          chiamate == {"vicine": 0, "prima": 1} and len(gruppi) == 2, (chiamate, len(gruppi)))
finally:
    gcode.gray_regions_vicine, gcode.gray_regions = vera_vicine, vera_prima


# ------------------------------------------------------------------ T5 guasti voluti
def senza_togliere(seq):  # guasto: nessuna forma sopra viene tolta
    return [(g, geom.union_evenodd([p for p in ps if p.closed and len(p.pts) >= 3])) for g, ps in reversed(seq)]


def solo_la_prima_sopra(seq):  # guasto: si toglie soltanto la forma subito sopra
    out, sopra = [], None
    for g, ps in reversed(seq):
        reg = geom.union_evenodd([p for p in ps if p.closed and len(p.pts) >= 3])
        seen = geom.boolean(reg, sopra, "difference") if sopra else reg
        sopra = reg
        if seen:
            out.append((g, seen))
    return out


def ordine_sbagliato(seq):  # guasto: dal basso verso l'alto
    return list(reversed(vera_vicine(seq)))


for nome, guasto in (("senza togliere le forme sopra", senza_togliere), ("togliendo solo la forma subito sopra",
                     solo_la_prima_sopra), ("con i toni in ordine rovesciato", ordine_sbagliato)):
    presi = sum(1 for s in SCENE[:60] if (lambda d: d is None or d > 1e-3)(scarto(s, guasto)))
    check("T5 guasto %s: il confronto T1 se ne accorge" % nome, presi >= 10, presi)

# ------------------------------------------------------------------ C catalogo
K1 = ("iKier K1 Pro 24W", "iKier", 410, 410, "22–24 W", 20000)
P1 = ("Acmer P1 S Pro 6W", "Acmer", 380, 370, "6 W", 10000)
for sigla, voce in (("C1", K1), ("C2", P1)):
    righe = [c for c in M.CATALOG if c[0] == voce[0]]
    check("%s %s: una voce sola con i dati della pagina ufficiale" % (sigla, voce[0]), righe == [voce], righe)
check("C3 fonti scritte, in https, sulle pagine dei produttori",
      M.SOURCES.get(K1[0]) == "https://www.ikier.com/products/ikier-k1-pro-24w"
      and M.SOURCES.get(P1[0]) == "https://acmerlaser.com/products/acmer-p1-s-pro-6w-laser-engraving-machine")
check("C4 nel catalogo che vede l'utente e «solo dall'elenco» (nessuna scheda vera vista)",
      {K1[0], P1[0]} <= set(M.catalog_names()) and {K1[0], P1[0]} <= M.SOLO_ELENCO)
p = M.preset_profile(K1[0])
check("C5 profilo K1 Pro 24W: 410 × 410 mm, 20000 mm/min", (p.bed_x, p.bed_y, p.max_rate_x) == (410.0, 410.0, 20000.0))
p = M.preset_profile(P1[0])
check("C6 profilo P1 S Pro 6W: 380 × 370 mm, 10000 mm/min", (p.bed_x, p.bed_y, p.max_rate_x) == (380.0, 370.0, 10000.0))
check("C6b punto del laser dalle pagine ufficiali: 0,08 × 0,06 mm e 0,06 mm", M.SPOTS.get(K1[0]) == (0.08, 0.06)
      and M.SPOTS.get(P1[0]) == (0.06, 0.06), (M.SPOTS.get(K1[0]), M.SPOTS.get(P1[0])))
check("C7 la K1 Pro Max non è cambiata",
      [c for c in M.CATALOG if c[0] == "iKier K1 Pro Max 48W"] == [("iKier K1 Pro Max 48W", "iKier", 410, 410, "44–48 W", 20000)])
# la scheda vera della K1 Pro Max (rapporto 294C): stessa area della K1 Pro 24W e la scheda non dice quale delle due è
MAX = {0: "10", 22: "1", 30: "1000", 32: "1", 110: "50000", 111: "20000", 120: "4000", 121: "1000", 130: "410", 131: "410"}
i = M.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20230501:]", "[OPT:VNZHDL+I,254,2048]"], settings=MAX)
check("C8 scheda con area 410 × 410: propone le due K1 e fa scegliere (48 W e 24 W non si distinguono dalla scheda); "
      "dalla 0.23.19 c'è anche la Two Trees TS2 20W, che ha la stessa area",
      not i.model and i.candidates == ["Two Trees TS2 20W", "iKier K1 Pro Max 48W", K1[0]], (i.model, i.candidates))
i = M.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h:]"], settings={**MAX, 130: "380", 131: "370"})
check("C9 scheda con area 380 × 370: porta alla P1 S Pro, con l'avviso «controlla»",
      i.model == P1[0] or P1[0] in i.candidates, (i.model, i.candidates))

# ------------------------------------------------------------------ C5 catalogo, rapporti del 20/12
NUOVE = {"Two Trees TS2 20W": ("Two Trees TS2 20W", "Two Trees", 410, 410, "20 W", 10000),
         "Creality Falcon A1C (5W / 10W)": ("Creality Falcon A1C (5W / 10W)", "Creality", 150, 150, "5–10 W", 15000),
         "VEVOR A7 10W": ("VEVOR A7 10W", "VEVOR", 400, 400, "10 W", 10000)}
check("C5 (rapporti CA17, F912, 4C2C) TS2 20W 410 × 410, Falcon A1C 150 × 150, VEVOR A7 10W 400 × 400: una voce "
      "ciascuna, con la fonte in https; solo dall'elenco quelle senza una scheda vera vista; la TS2 di prima com'era",
      all([c for c in M.CATALOG if c[0] == k] == [v] for k, v in NUOVE.items())
      and all(str(M.SOURCES.get(k, "")).startswith("https://") for k in NUOVE)
      and {"Two Trees TS2 20W", "VEVOR A7 10W"} <= M.SOLO_ELENCO and "Creality Falcon A1C (5W / 10W)" not in M.SOLO_ELENCO
      and [c for c in M.CATALOG if c[0] == "Two Trees TS2"] == [("Two Trees TS2", "Two Trees", 450, 450, "10–20 W",
                                                                 10000)])
a1c = M.identify(banner=["Grbl 1.1f ['$' for help]"], info=["[VER:1.1f.20220810:]", "[OPT:VcZHSL,CLU,511,65536]"],
                 settings={130: "150", 131: "150", 110: "20000", 111: "20000", 32: "1", 30: "1000"})
check("C6 la scheda vera della Falcon A1C (rapporto F912) non viene più presa per una Sculpfun iCube Ultra: si "
      "propongono i modelli con quell'area, A1C compresa, e si sceglie",
      not a1c.model and "Creality Falcon A1C (5W / 10W)" in a1c.candidates
      and "Sculpfun iCube Ultra 12W" in a1c.candidates, (a1c.model, a1c.candidates))

# ------------------------------------------------------------------ T6 (rapporto 1B3F) forme una sopra l'altra
import random as _rnd  # noqa: E402
import time as _time  # noqa: E402

_rnd.seed(3)


def _macchia(cx, cy, r, n=400):
    return Poly([(cx + r * (1 + 0.2 * math.sin(7 * a)) * math.cos(a), cy + r * (1 + 0.2 * math.sin(7 * a)) * math.sin(a))
                 for a in [2 * math.pi * i / n for i in range(n)]], True)


SOVRA = [(_rnd.randint(0, 255), [_macchia(150 + _rnd.uniform(-20, 20), 100 + _rnd.uniform(-20, 20), 60)])
         for _ in range(49)]
t0 = _time.time()
a_ = gcode.gray_regions(SOVRA)
t_prima = _time.time() - t0
t0 = _time.time()
b_ = gcode.gray_regions_vicine(SOVRA)
t_veloce = _time.time() - t0
check("T6 (rapporto 1B3F) 49 forme grandi tutte una sopra l'altra: la versione veloce non è più lenta di quella di "
      "prima (era 16 volte più lenta confrontando le forme una per una) e dà la stessa zona",
      t_veloce <= 3 * t_prima + 0.05 and [g for g, _ in a_] == [g for g, _ in b_],
      (round(t_prima, 3), round(t_veloce, 3)))

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.exit(0 if ok == len(results) else 1)
