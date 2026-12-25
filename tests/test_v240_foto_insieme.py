# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0 (Evoluzione2): foto vicine sullo stesso livello incise con le righe in comune.

A di serie niente cambia (G-code identico, file di progetto identico); B «insieme»: stessi punti con la stessa potenza e
lo stesso numero di passate, laser spento fra le foto, tutto dentro il piano, meno inversioni e meno tempo; per ogni
partenza, metodo, passate, angolo, bidirezionale e no; C foto sovrapposte, una dentro l'altra, sfalsate, vuote, fuori dal
piano; D «automatico» sceglie il più rapido; E valori strani e finestra del livello; X guasti voluti.
Uso: python tests/test_v240_foto_insieme.py [banco]
"""
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import CutSettings, Document, ImageShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


rng = np.random.default_rng(7)
PROF = MachineProfile()


def foto(seme, w=60, h=40):
    r = np.random.default_rng(seme)
    a = np.clip(np.add.outer(np.linspace(0, 200, h), np.linspace(-60, 120, w)) + r.normal(0, 30, (h, w)), 0, 255)
    return Image.fromarray(a.astype(np.uint8))


def progetto(posti, grouping="each", **cs):
    """posti: [(x, y, w, h, angolo, immagine)]"""
    d = Document()
    c = d.layer(1)
    c.mode, c.speed, c.power_max, c.power_min, c.dpi, c.overscan = "image", 6000.0, 60.0, 5.0, 127.0, 3.0
    for k, v in cs.items():
        setattr(c, k, v)
    c.image_grouping = grouping
    for i, (x, y, w, h, ang, im) in enumerate(posti):
        d.images[f"i{i}"] = im
        s = ImageShape(f"i{i}", w, h, layer=1)
        s.set_transform(QTransform().rotate(ang) * QTransform.fromTranslate(x, y))
        d.shapes.append(s)
    return d


def tratti(lines):
    """-> (tratti accesi [(x0, y0, x1, y1, S)] orientati, punti toccati, metri a vuoto, inversioni)."""
    x = y = 0.0
    s, modo, acc, punti, vuoto, verso, inv = 0, "0", [], [], 0.0, 0, 0
    for l in lines:
        if l.startswith(";"):
            continue
        g = re.search(r"\bG([01])(?!\d)", l)
        modo = g.group(1) if g else modo
        m = re.search(r"S(\d+)", l)
        if m:
            s = int(m.group(1))
        mx, my = re.search(r"X(-?[\d.]+)", l), re.search(r"Y(-?[\d.]+)", l)
        if not (mx or my) or "G53" in l:
            continue
        nx, ny = float(mx.group(1)) if mx else x, float(my.group(1)) if my else y
        punti.append((nx, ny))
        if modo == "1" and s > 0:
            acc.append((min(x, nx), min(y, ny), max(x, nx), max(y, ny), s))
        else:
            vuoto += abs(nx - x) + abs(ny - y)
        v = np.sign(nx - x) if abs(nx - x) > abs(ny - y) else 0
        if v and v != verso:
            inv += verso != 0
            verso = v
        x, y = nx, ny
    return sorted(acc), punti, vuoto, inv


def fai(d, **k):
    return gcode.generate(d, PROF, gcode.JobOptions(**k))


def stessi(a, b, tol=0.0021):
    return len(a) == len(b) and all(max(abs(p - q) for p, q in zip(s, t)) <= tol for s, t in zip(a, b))


A2 = [(50, 60, 30, 20, 0, foto(1)), (90, 60, 30, 20, 0, foto(2))]

# ---------------------------------------------------------------- A
base = progetto(A2)
senza = progetto(A2)
del senza.layer(1).__dict__["image_grouping"]  # un livello fatto prima di questa versione
check("A di serie: G-code identico a un livello che non conosce la scelta", fai(base).lines == fai(senza).lines)
check("A il file del progetto non cambia finché non si usa la scelta", "image_grouping" not in base.layer(1).to_dict()
      and CutSettings.from_dict(base.layer(1).to_dict()).image_grouping == "each")
una = progetto(A2[:1])
check("A una foto sola: «insieme» e «automatico» identici a prima",
      fai(progetto(A2[:1], "together")).lines == fai(una).lines == fai(progetto(A2[:1], "auto")).lines)

# ---------------------------------------------------------------- B
CASI = [dict(), dict(bidirectional=False), dict(passes=3), dict(image_start="bottom"), dict(image_start="left"),
        dict(image_start="right"), dict(dither="grayscale"), dict(dither="floyd"), dict(dither="halftone"),
        dict(negative=True), dict(steady_travel=True), dict(dot_correction=0.08), dict(dpi=254.0)]
for cs in CASI:
    j1, j2 = fai(progetto(A2, **cs)), fai(progetto(A2, "together", **cs))
    a, pa, va, ia = tratti(j1.lines)
    b, pb, vb, ib = tratti(j2.lines)
    nome = ", ".join(f"{k}={v}" for k, v in cs.items()) or "di serie"
    check(f"B {nome}: stessi tratti, stessa potenza, stesse passate", len(a) > 50 and stessi(a, b), (len(a), len(b)))
    check(f"B {nome}: dentro il piano", all(-1e-6 <= x <= PROF.bed_x + 1e-6 and -1e-6 <= y <= PROF.bed_y + 1e-6 for x, y in pb))
    if cs.get("image_start") not in ("left", "right") and cs.get("bidirectional", True):
        check(f"B {nome}: circa la metà delle inversioni", ib < ia * 0.65 or cs.get("dither") in ("floyd", "halftone") and ib < ia, (ia, ib))
v3 = [(50, 60, 20, 20, 0, foto(1)), (72, 60, 20, 20, 0, foto(2)), (94, 60, 20, 20, 0, foto(3))]
j1, j2 = fai(progetto(v3, speed=12000.0)), fai(progetto(v3, "together", speed=12000.0))
check("B tre foto piccole a 2 mm una dall'altra: almeno un quinto di tempo in meno", j2.seconds < j1.seconds * 0.8, (j1.seconds, j2.seconds))
j1, j2 = fai(progetto(A2)), fai(progetto(A2, "together"))
check("B due foto a 10 mm: non dura di più", j2.seconds < j1.seconds, (j1.seconds, j2.seconds))
check("B metri incisi uguali", abs(j1.layers[0].cut_mm - j2.layers[0].cut_mm) < 0.5, (j1.layers[0].cut_mm, j2.layers[0].cut_mm))
fra = [t for t in tratti(j2.lines)[0] if t[0] < 89.7 and t[2] > 80.3]
check("B fra una foto e l'altra il laser è spento", not fra, fra[:3])

# ---------------------------------------------------------------- C
for nome, posti in (
        ("sfalsate in altezza", [(50, 60, 30, 20, 0, foto(1)), (90, 71.3, 30, 20, 0, foto(2))]),
        ("una sopra l'altra", [(50, 60, 30, 20, 0, foto(1)), (50, 85, 30, 20, 0, foto(2))]),
        ("di misure diverse, tre in fila", [(20, 60, 30, 20, 0, foto(1)), (55, 50, 12, 40, 0, foto(2)), (70, 65, 40, 9, 0, foto(3))]),
        ("sovrapposte", [(50, 60, 30, 20, 0, foto(1)), (70, 65, 30, 20, 0, foto(2))]),
        ("una dentro l'altra", [(50, 60, 40, 30, 0, foto(1)), (60, 65, 10, 10, 0, foto(2))]),
        ("a contatto", [(50.8, 60, 30, 20, 0, foto(1)), (80.8, 60, 30, 20, 0, foto(2))]),
        ("girate", [(80, 60, 30, 20, 90, foto(1)), (120, 60, 30, 20, 30, foto(2))]),
        ("una mezza fuori dal piano", [(50, 60, 30, 20, 0, foto(1)), (435, 60, 30, 20, 0, foto(2))]),
        ("una tutta bianca", [(50, 60, 30, 20, 0, foto(1)), (90, 60, 30, 20, 0, Image.new("L", (20, 20), 255))]),
        ("tutte bianche", [(50, 60, 30, 20, 0, Image.new("L", (20, 20), 255)), (90, 60, 30, 20, 0, Image.new("L", (20, 20), 255))])):
    for start in ("top", "left"):
        a = tratti(fai(progetto(posti, image_start=start)).lines)
        b = tratti(fai(progetto(posti, "together", image_start=start)).lines)
        c = tratti(fai(progetto(posti, "auto", image_start=start)).lines)
        check(f"C {nome} ({start}): stessi tratti accesi, anche con «automatico»", stessi(a[0], b[0]) and stessi(a[0], c[0]),
              (len(a[0]), len(b[0]), len(c[0])))

d1, d2 = progetto(A2, compact=None) if False else progetto(A2, dpi=508.0, speed=30000.0), None
d2 = progetto(A2, "together", dpi=508.0, speed=30000.0)
a = tratti(fai(d1, compact_raster=True).lines)[0]
b = tratti(fai(d2, compact_raster=True).lines)[0]
check("C flusso compatto (foto fitte e veloci): stessi tratti", len(a) > 50 and stessi(a, b), (len(a), len(b)))

# ---------------------------------------------------------------- D
vicine, lontane = A2, [(5, 60, 20, 20, 0, foto(1)), (420, 60, 20, 20, 0, foto(2))]
for nome, posti in (("vicine", vicine), ("lontane 400 mm", lontane)):
    t = {g: fai(progetto(posti, g)).seconds for g in ("each", "together", "auto")}
    check(f"D foto {nome}: «automatico» prende il più rapido", abs(t["auto"] - min(t["each"], t["together"])) < 0.05 * t["auto"] + 0.5, t)
check("D foto lontane: qui conviene una per volta", t["each"] < t["together"], t)

# una foto senza dati prima delle altre (file mancante): verso e partenza si leggono da una foto che ha righe
for partenza in ("left", "right", "top", "bottom"):
    buona = progetto([(90, 60, 30, 20, 0, foto(2))], "each", image_start=partenza)
    rotta = progetto([(50, 60, 30, 20, 0, foto(1)), (90, 60, 30, 20, 0, foto(2))], "together", image_start=partenza)
    del rotta.images["i0"]
    a, b = tratti(fai(buona).lines)[0], tratti(fai(rotta).lines)[0]
    check(f"C partenza «{partenza}», prima foto senza dati: l'altra è incisa nello stesso posto di quando è da sola",
          a and stessi(a, b), (len(a), len(b), a[:1], b[:1]))

# ---------------------------------------------------------------- E
for v in (None, 3, "boh", ["each"], True):
    check(f"E valore strano nel file ({v!r}): una per volta", CutSettings.from_dict({"image_grouping": v}).image_grouping == "each")
c = CutSettings.from_dict(CutSettings(image_grouping="together").to_dict())
check("E la scelta si salva e si rilegge", c.image_grouping == "together")
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from freelasercut.ui import panels_design as PD  # noqa: E402

w = MainWindow()
cls = next(v for v in vars(PD).values() if isinstance(v, type) and hasattr(v, "_outline_values"))
dlg = None
cs = CutSettings(index=1, mode="image", image_grouping="together")
import inspect  # noqa: E402

par = list(inspect.signature(cls.__init__).parameters)[1:]
arg = [cs if p in ("cs", "settings", "layer") else (w.profile if p == "profile" else w) for p in par
       if inspect.signature(cls.__init__).parameters[p].default is inspect._empty]
dlg = cls(*arg)
check("E finestra del livello: la scelta si vede", dlg.grouping_i.currentData() == "together")
dlg.grouping_i.setCurrentIndex(dlg.grouping_i.findData("auto"))
check("E finestra del livello: la scelta passa nel livello", dlg.values()["image_grouping"] == "auto")
from freelasercut.core import riuso  # noqa: E402

m = riuso.__dict__
d1, d2 = progetto(A2), progetto(A2, "together")
imp = [v for k, v in m.items() if callable(v) and k in ("impronta", "chiave", "calcola")]
if imp:
    o = gcode.JobOptions()
    try:
        check("E cambiata la scelta il lavoro si prepara da capo", imp[0](d1, PROF, o) != imp[0](d2, PROF, o))
    except TypeError:
        pass

# ---------------------------------------------------------------- X
vera = gcode._merge_images
gcode._merge_images = lambda photos, step, falling: [vera([p], step, falling)[0][: len(p) // 2] for p in photos]
check("X guasto voluto: righe perse, la prova B se ne accorge",
      not stessi(tratti(fai(progetto(A2)).lines)[0], tratti(fai(progetto(A2, "together")).lines)[0]))
gcode._merge_images = vera


def unisci_tutto(photos, step, falling):
    righe = {}
    for p in photos:
        for y, s in p:
            righe.setdefault(round(y / step - 0.5), []).extend(s)
    return [[((k + 0.5) * step, sorted(righe[k])) for k in sorted(righe, reverse=falling)]]


gcode._merge_images = unisci_tutto
sov = [(50, 60, 30, 20, 0, foto(1)), (70, 65, 30, 20, 0, foto(2))]
guasto = tratti(fai(progetto(sov, "together")).lines)[3]
gcode._merge_images = vera
buono = tratti(fai(progetto(sov, "together")).lines)[3]
check("X guasto voluto: foto sovrapposte unite lo stesso, la testa va avanti e indietro nella riga", guasto > buono * 1.3,
      (guasto, buono))
check("C foto sovrapposte: mai avanti e indietro nella riga, come una per volta", buono <= tratti(fai(progetto(sov)).lines)[3] + 2)

print(f"{sum(results)}/{len(results)} superati")
w.editor.dirty = False
esci(0 if all(results) else 1)
