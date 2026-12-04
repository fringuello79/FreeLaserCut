# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: K40, foto e riempimenti nel modo raster anche con «Spostamenti a vuoto più lenti».

Rapporti FLC-20261202-1833-5554 e FLC-20261202-1843-8F10 (Evoluzione2, 0.23.10): con lo spostamento lento acceso ogni
G0 diventa «G1 S0 F<lenta>», anche il cambio di riga dentro foto e riempimenti; il traduttore vedeva un'altra velocità e
non entrava mai nel modo raster: inversioni a piena velocità (i «botti»), passi persi, figura spostata di circa 1 cm.

Casi (ognuno con G-code vero di gcode.generate, tradotto e fatto eseguire alla scheda finta):
A. i due lavori dei rapporti (sfumatura 43,83 × 30,32 mm a 8500 mm/min, 4 ovali riempiti): con lo spostamento lento
   modo raster usato, nessuna inversione a piena velocità, stessi punti bruciati e stessa posizione finale del lavoro
   normale, nessun pericolo;
B. matrice: foto avanti e indietro / in un verso solo / senza rincorsa, riempimento, riempimento incrociato, foto e
   taglio × spostamento lento sì/no × avvicinamento lento sì/no: stessi tratti bruciati (posizione e velocità) del
   lavoro normale, nessun pericolo, nessun colpo; con lo spostamento lento lo stesso numero di lavori raster che senza;
C. vicino al bordo sinistro (niente modo raster, come senza spostamento lento): stessi punti bruciati, nessun pericolo;
D. casi costruiti: un tratto ACCESO a un'altra velocità fa ancora uscire dal modo raster; un cambio di riga a laser
   spento lento ma troppo lungo (salto di molte righe) fa ancora uscire; un tratto spento lento dentro la riga resta
   dentro; fuori dal modo raster i tratti spenti restano lenti come chiesto (non diventano spostamenti veloci);
E. GRBL: il G-code non cambia (la correzione è solo nel traduttore della K40);
F. guasti voluti: la condizione di prima, la velocità ignorata anche con il laser acceso, il laser spento ignorato del
   tutto: ogni guasto è scoperto da almeno un controllo.
"""
import os
import sys
import tempfile
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from k40_scheda_finta import SchedaFinta  # noqa: E402

from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, ImageShape, RectShape  # noqa: E402
from freelasercut.k40 import da_gcode  # noqa: E402
from freelasercut.k40.scrittore import DATI, MIL_PER_MM  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

results = []
LENTA = 4000.0  # mm/min, come nel profilo di Evo


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def profilo(lento=False, avvicinamento=False):
    p = MachineProfile.k40()
    p.slow_travel, p.slow_approach, p.travel_feed = lento, avvicinamento, LENTA
    return p


def lavoro(build, lento=False, avvicinamento=False):
    d = Document()
    build(d)
    return gcode.generate(d, profilo(lento, avvicinamento), gcode.JobOptions(start_from="absolute", no_g55=True)).lines


def simula(righe, raster, modulo=da_gcode):
    pezzi, _ = modulo.traduci(righe, raster=raster)
    dati = b"".join(p[1] for p in pezzi if p[0] == DATI)
    f = SchedaFinta(scala=1e-7)
    f._testo = dati.decode("ascii")
    f._leggi()
    f.chiudi()
    return f, dati


def bruciati(f):
    return sorted(zip(f.accesi, f.accesi_v))


def uguali(fn, fr):
    a, b = bruciati(fn), bruciati(fr)
    return (len(a) == len(b) and all(sa == sb and abs(va - vb) <= 0.01 * max(va, vb) + 0.1
                                     for (sa, va), (sb, vb) in zip(a, b)) and (fn.x, fn.y) == (fr.x, fr.y))


def esito(righe, modulo=da_gcode):
    """-> dizionario con i numeri del lavoro raster confrontato con il lavoro normale (stesso G-code)."""
    fn, _ = simula(righe, False, modulo)
    fr, dr = simula(righe, True, modulo)
    return {"uguale": uguali(fn, fr) and bool(fr.accesi), "pericoli": fr.pericoli, "colpi": len(fr.colpi),
            "colpi_normale": len(fn.colpi), "raster": fr.lavori_raster, "dati": dr, "fr": fr, "fn": fn}


# ------------------------------------------------------------------ lavori
def sfumatura(d, x=106.35, bidir=True, overscan=None):
    a = np.tile(np.linspace(0, 255, 438).astype(np.uint8), (303, 1))
    d.images["g"] = Image.fromarray(a)
    im = ImageShape("g", 43.83, 30.32, layer=3)
    im.apply(QTransform.fromTranslate(x, 137.37))
    d.add(im)
    cs = d.layer(3)
    cs.mode, cs.dither, cs.dpi, cs.speed, cs.bidirectional = "image", "grayscale", 254.0, 8500, bidir
    if overscan is not None:
        cs.overscan = overscan


def ovali(d):
    for i in range(4):
        e = EllipseShape(30, 18)
        e.layer = 1
        e.apply(QTransform.fromTranslate(60 + i * 40, 100))
        d.add(e)
    cs = d.layer(1)
    cs.mode, cs.speed, cs.power = "fill", 8100, 20


def riempimento(d, incrociato=False):
    e = EllipseShape(40, 25)
    e.apply(QTransform.fromTranslate(150, 100))
    e.layer = 0
    d.add(e)
    cs = d.layer(0)
    cs.mode, cs.speed, cs.interval, cs.crosshatch = "fill", 6000, 0.1, incrociato


def foto_e_taglio(d):
    sfumatura(d, x=40.0)
    r = RectShape(50, 30)
    r.apply(QTransform.fromTranslate(150, 120))
    r.layer = 1
    d.add(r)
    cs = d.layer(1)
    cs.mode, cs.speed = "line", 600


# ====================================================================== A. i lavori dei rapporti
print("--- A. i lavori dei rapporti 5554 e 8F10")
for nome, build, n_raster in (("sfumatura 43,83 × 30,32 mm (8F10)", sfumatura, 1), ("4 ovali riempiti (5554)", ovali, 4)):
    righe = lavoro(build, lento=True, avvicinamento=True)
    check(f"A {nome}: nel G-code i cambi di riga sono G1 S0 F{LENTA:g} (come nel rapporto, nessun G0)",
          not any(r.startswith("G0") for r in righe) and sum(f"F{LENTA:g}" in r for r in righe) > 10,
          sum(f"F{LENTA:g}" in r for r in righe))
    e = esito(righe)
    check(f"A {nome}: modo raster usato ({n_raster} lavori), nessuna inversione a piena velocità "
          f"(lavoro normale: {e['colpi_normale']})", e["raster"] == n_raster and e["colpi"] == 0
          and e["colpi_normale"] > 100, (e["raster"], e["colpi"], e["colpi_normale"]))
    check(f"A {nome}: stessi punti bruciati, stesse velocità e stessa posizione finale del lavoro normale",
          e["uguale"], (len(e["fr"].accesi), len(e["fn"].accesi)))
    check(f"A {nome}: nessun pericolo (laser acceso senza dati, fuori dal piano, «F» a metà)", not e["pericoli"],
          e["pericoli"][:3])
    if build is sfumatura:
        rif = esito(lavoro(build))
        check("A sfumatura: con e senza spostamento lento gli stessi tratti bruciati",
              bruciati(e["fr"]) == bruciati(rif["fr"]), (len(e["fr"].accesi), len(rif["fr"].accesi)))
        def corsa(dati):
            i = dati.find(b"NRB")
            return dati[i:dati.index(b"FNSE", i) + 4] if i >= 0 else b""

        check("A sfumatura: il lavoro raster (dall'entrata a «FNSE») è identico byte per byte al lavoro senza "
              "spostamento lento; cambiano solo la strada fino al disegno e il ritorno, che restano lenti",
              corsa(e["dati"]) and corsa(e["dati"]) == corsa(rif["dati"]), (len(corsa(e["dati"])), len(corsa(rif["dati"]))))

# ====================================================================== B. matrice
print("--- B. matrice dei lavori × spostamento lento × avvicinamento lento")
LAVORI = {
    "foto avanti e indietro": lambda d: sfumatura(d),
    "foto in un verso solo": lambda d: sfumatura(d, bidir=False),
    "foto senza rincorsa": lambda d: sfumatura(d, overscan=0.0),
    "riempimento": riempimento,
    "riempimento incrociato": lambda d: riempimento(d, True),
    "foto e poi un taglio": foto_e_taglio,
}
for nome, build in LAVORI.items():
    base = esito(lavoro(build))
    for lento in (False, True):
        for avv in (False, True):
            e = esito(lavoro(build, lento, avv))
            tag = f"B {nome}, lento {'sì' if lento else 'no'}, avvicinamento {'sì' if avv else 'no'}"
            check(f"{tag}: stessi tratti bruciati del lavoro normale, nessun pericolo, colpi e lavori raster come "
                  f"senza spostamenti lenti ({base['colpi']} e {base['raster']})",
                  e["uguale"] and not e["pericoli"] and e["colpi"] == base["colpi"] and e["raster"] == base["raster"] >= 1,
                  (e["uguale"], e["pericoli"][:2], e["colpi"], base["colpi"], e["raster"], base["raster"]))

# ====================================================================== C. vicino al bordo
print("--- C. foto attaccata al bordo sinistro")
for lento in (False, True):
    e = esito(lavoro(lambda d: sfumatura(d, x=1.0, overscan=0.5), lento))
    vicini = [s for s in e["fr"].accesi_raster if min(s[0], s[2]) < 5.0 * MIL_PER_MM - 1]
    check(f"C bordo, lento {'sì' if lento else 'no'}: stessi punti bruciati, nessun pericolo, niente modo raster "
          "a meno di 5 mm dal bordo", e["uguale"] and not e["pericoli"] and not vicini,
          (e["uguale"], e["pericoli"][:2], len(vicini)))

# ====================================================================== D. casi costruiti
print("--- D. casi costruiti")
# tre righe con i cambi di riga lenti (si entra nel modo raster)…
TESTA = ["G90 G21", "M4 S0", "G1 X100 Y50 S0 F4000", "X102 F3500", "X110 S1000", "X112 S0", "Y50.254 F4000",
         "X110 F3500", "X102 S1000", "X100 S0", "Y50.508 F4000", "X102 F3500", "X110 S1000", "X112 S0",
         "Y50.762 F4000", "X110 F3500", "X102 S1000", "X100 S0"]
CODA = ["M5 S0", "G1 X10 Y10 F4000"]
e = esito(TESTA + CODA)
check("D righe con i cambi di riga lenti: modo raster, stessi punti bruciati, nessun colpo",
      e["raster"] == 1 and e["uguale"] and e["colpi"] == 0 and not e["pericoli"], (e["raster"], e["colpi"]))
e = esito(TESTA + ["Y51.016 F4000", "X102 F1200", "X110 S1000", "X112 S0"] + CODA)
check("D riga ACCESA a un'altra velocità: si esce dal modo raster e la riga ha la sua velocità (20 mm/s)",
      e["uguale"] and not e["pericoli"] and e["fr"].comandi.count("S1E") >= 2
      and any(abs(v - 20.0) < 0.5 for v in e["fr"].accesi_v), (e["fr"].comandi.count("S1E"), set(e["fr"].accesi_v)))
e = esito(TESTA + ["Y52.286 F4000", "X102 F3500", "X110 S1000", "X112 S0"] + CODA)
check("D salto lento di molte righe a laser spento: si esce dal modo raster, stessi punti bruciati",
      e["uguale"] and not e["pericoli"] and e["fr"].comandi.count("S1E") >= 2, e["fr"].comandi.count("S1E"))
rif = esito(TESTA + ["Y51.016 F4000", "X102 F3500", "X104 S1000", "X106 S0", "X110 S1000", "X112 S0"] + CODA)
e = esito(TESTA + ["Y51.016 F4000", "X102 F3500", "X104 S1000", "X106 S0 F4000", "X110 S1000 F3500", "X112 S0"] + CODA)
check("D tratto spento lento dentro la riga: si resta nel modo raster (stessi lavori dello stesso tratto alla velocità "
      "della riga), stessi punti bruciati", e["raster"] == 1 and e["uguale"] and not e["pericoli"]
      and e["fr"].comandi.count("S1E") == rif["fr"].comandi.count("S1E"),
      (e["raster"], e["fr"].comandi.count("S1E"), rif["fr"].comandi.count("S1E")))
# fuori dal modo raster: un taglio con spostamenti lenti fra i pezzi
TAGLIO = ["G90 G21", "M4 S0", "G1 X50 Y50 S0 F4000", "X80 S1000 F600", "Y70", "X50", "Y50", "G1 X120 Y90 S0 F4000",
          "X140 S1000 F600", "M5 S0"]
pezzi, _ = da_gcode.traduci(TAGLIO, raster=True)
dati = b"".join(p[1] for p in pezzi if p[0] == DATI)
check("D taglio: gli spostamenti lenti fra i pezzi restano lavori lenti (66,7 mm/s, «CV2171043067»), "
      "nessuno spostamento veloce «S1P»", b"CV2171043067" in dati and b"S1P" not in dati, dati[:80])

# ====================================================================== E. GRBL
print("--- E. GRBL: G-code invariato")
p = MachineProfile()
p.slow_travel, p.travel_feed = True, LENTA
d = Document()
sfumatura(d)
g1 = gcode.generate(d, p, gcode.JobOptions(start_from="absolute")).lines
check("E profilo GRBL con spostamenti lenti: i cambi di riga restano G1 S0 alla velocità scelta (come prima)",
      sum(f"F{LENTA:g}" in r for r in g1) > 100 and not any(r.startswith("G0 ") for r in g1),
      sum(f"F{LENTA:g}" in r for r in g1))
check("E nessun file del G-code toccato dalla correzione (solo il traduttore della K40)",
      "_altra_velocita" not in open(os.path.join(ROOT, "freelasercut", "core", "gcode.py"), encoding="utf-8").read())

# ====================================================================== G. G-code a caso
print("--- G. 200 G-code a caso: cambi di riga G0 o G1 S0 lenti")
import random  # noqa: E402


def righe_a_caso(rng, lento):
    """Righe con passo, lunghezze, velocità, verso e buchi a caso; ogni riga ha X, Y, S e F scritti per esteso."""
    L = ["G90 G21", "M4 S0"]
    passo = rng.choice([0.1, 0.254, 0.127, 0.0846, 0.2, 0.3, 0.05])
    x0, y = rng.uniform(10, 200), rng.uniform(5, 150)
    F, Fv = rng.choice([1800, 3500, 6000, 8500, 12000]), rng.choice([600, 1500, 3000, 4000, 7000])
    bidir = rng.random() < 0.7

    def vuoto(x, y_):
        L.append(f"G1 X{x:.3f} Y{y_:.3f} S0 F{Fv}" if lento else f"G0 X{x:.3f} Y{y_:.3f}")

    vuoto(x0, y)
    verso = 1
    for _ in range(rng.randint(3, 14)):
        a, b = x0 + rng.uniform(0, 5), x0 + rng.uniform(15, 60)
        if verso < 0:
            a, b = b, a
        L.append(f"G1 X{a:.3f} Y{y:.3f} S0 F{F}")
        x = a
        while (b - x) * verso > 0.5:
            x2 = x + verso * rng.uniform(0.3, 6.0)
            if (b - x2) * verso < 0:
                x2 = b
            L.append(f"G1 X{x2:.3f} Y{y:.3f} S{rng.choice([0, 1000, 1000])} F{F}")
            x = x2
        y += passo * (rng.choice([1, 1, 1, 2, 3]) if rng.random() < 0.9 else 30)
        if bidir:
            verso = -verso
            vuoto(x + verso * -1.0 * -1, y)
        else:
            vuoto(min(a, b) - 1.0 if verso > 0 else max(a, b) + 1.0, y)
    L += ["M5 S0"]
    return L


# il traduttore della 0.23.10 (condizione di prima), per vedere che la correzione non aggiunge mai colpi
PRIMA = types.ModuleType("da_gcode_0_23_10")
PRIMA.__dict__["__package__"] = "freelasercut.k40"
_s = open(da_gcode.__file__, encoding="utf-8").read()
exec(compile(_s.replace("return m.modo == 1 and m.laser and m.v != v", "return m.modo == 1 and m.v != v"),
             "da_gcode_0_23_10", "exec"), PRIMA.__dict__)
rng = random.Random(20261203)
falliti, entrati_lento, diversi, peggio, meglio = [], 0, 0, 0, 0
for i in range(200):
    seme = rng.random()
    lento = righe_a_caso(random.Random(seme), True)
    e, e0, ep = esito(lento), esito(righe_a_caso(random.Random(seme), False)), esito(lento, PRIMA)
    if not e["uguale"] or e["pericoli"]:
        falliti.append((i, e["pericoli"][:1]))
    entrati_lento += e["raster"]
    diversi += e["raster"] != e0["raster"]
    peggio += e["colpi"] > ep["colpi"]
    meglio += e["colpi"] < ep["colpi"]
check("G 200 casi con i cambi di riga lenti: stessi punti bruciati del lavoro normale, nessun pericolo", not falliti,
      falliti[:3])
check(f"G …in ogni caso tanti lavori raster quanti con i cambi di riga in G0 ({entrati_lento} in tutto, almeno 100)",
      diversi == 0 and entrati_lento >= 100, (diversi, entrati_lento))
check(f"G …rispetto alla 0.23.10 mai un colpo in più, e meno colpi in {meglio} casi su 200 (almeno 100)",
      peggio == 0 and meglio >= 100, (peggio, meglio))

# ====================================================================== F. guasti voluti
print("--- F. guasti voluti")
SORGENTE = open(da_gcode.__file__, encoding="utf-8").read()
GUASTI = {
    "condizione di prima (velocità diversa rifiutata anche a laser spento)": "return m.modo == 1 and m.v != v",
    "velocità ignorata anche con il laser acceso": "return False",
    "velocità guardata solo a laser spento (al contrario)": "return m.modo == 1 and not m.laser and m.v != v",
}
CASI_F = {
    "sfumatura con spostamento lento": lambda mod: (lambda e: e["raster"] == 1 and e["colpi"] == 0 and e["uguale"])(
        esito(lavoro(sfumatura, True), mod)),
    "riga accesa a un'altra velocità": lambda mod: (lambda e: e["uguale"] and any(
        abs(v - 20.0) < 0.5 for v in e["fr"].accesi_v))(
        esito(TESTA + ["Y51.016 F4000", "X102 F1200", "X110 S1000", "X112 S0"] + CODA, mod)),
}
GIUSTO = "return m.modo == 1 and m.laser and m.v != v"
check("F nel codice c'è la condizione giusta (una volta sola)", SORGENTE.count(GIUSTO) == 1)
for nome, riga in GUASTI.items():
    mod = types.ModuleType("da_gcode_guasto")
    mod.__dict__["__package__"] = "freelasercut.k40"
    exec(compile(SORGENTE.replace(GIUSTO, riga), "da_gcode_guasto", "exec"), mod.__dict__)
    scoperto = [c for c, prova in CASI_F.items() if not prova(mod)]
    check(f"F guasto «{nome}» scoperto", bool(scoperto), scoperto)
check("F senza guasti tutti i casi passano", all(prova(da_gcode) for prova in CASI_F.values()))

ok = sum(results)
print(f"\n{ok}/{len(results)} OK")
sys.exit(0 if ok == len(results) else 1)
