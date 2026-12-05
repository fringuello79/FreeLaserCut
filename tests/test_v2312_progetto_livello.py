# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — D2 della ricerca dei difetti, caso peggiore: progetto che si salva e non si riapre più.

Il livello di una forma letto dal file entrava nel progetto così com'era. Con «NaN» o un numero enorme il progetto si
apriva, si salvava, e poi non si riapriva più; con un testo o un elenco si apriva e poi cadeva al G-code.
Ora il livello è sempre un intero fra 0 e 99 (se non si capisce: il livello 1, come per una forma senza livello).

A. `clean_layer`: valori buoni, valori rovinati.
B. Progetto con il livello di una forma rovinato in 14 modi: si apre, dà il G-code, si salva, si riapre, annulla.
C. Anche dentro un gruppo.
D. I progetti buoni restano identici (livelli 0, 1, 29, 30, 31; salva e riapri byte per byte nel contenuto).
X. Guasti messi apposta.
Uso: python tests/test_v2312_progetto_livello.py
"""
import copy
import json
import os
import re
import sys
import tempfile
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[_k] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core import document, gcode  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, GroupShape, RectShape, clean_layer  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


NAN, INF = float("nan"), float("inf")
ROVINATI = [NAN, INF, -INF, 1e308, 10 ** 30, "abc", "", None, [1, 2], {"a": 1}, True, -1, 100, 3.5]

# ------------------------------------------------------------ A. clean_layer
check("A1 valori buoni restano: 0, 1, 29, 30, 31, 99", [clean_layer(v) for v in (0, 1, 29, 30, 31, 99)] == [0, 1, 29, 30, 31, 99])
check("A2 numeri interi scritti in altro modo: 7.0 e «12»", clean_layer(7.0) == 7 and isinstance(clean_layer(7.0), int)
      and clean_layer("12") == 12 and clean_layer(" 5 ") == 5)
check("A3 valori rovinati -> livello 1", all(clean_layer(v) == 1 and isinstance(clean_layer(v), int) for v in ROVINATI),
      [(repr(v), clean_layer(v)) for v in ROVINATI if clean_layer(v) != 1])

# ------------------------------------------------------------ progetto di base
TMP = tempfile.mkdtemp()
d = Document()
r = RectShape(40, 25)
r.layer = 0
r.apply(QTransform.fromTranslate(60, 60))
d.add(r)
e = EllipseShape(30, 18)
e.layer = 29
e.apply(QTransform.fromTranslate(140, 80))
d.add(e)
g1, g2 = RectShape(10, 10), RectShape(12, 8)
g1.layer, g2.layer = 30, 31
g1.apply(QTransform.fromTranslate(30, 150))
g2.apply(QTransform.fromTranslate(50, 150))
d.add(GroupShape([g1, g2]))
d.layer(0).mode, d.layer(29).mode = "fill", "line"
base = os.path.join(TMP, "base.flcut")
d.save(base)
with zipfile.ZipFile(base) as z:
    META = json.loads(z.read("project.json"))
    FILES = {n: z.read(n) for n in z.namelist()}


def scrivi(meta, path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("project.json", json.dumps(meta))  # json scrive NaN e Infinity come li rilegge Python
        for n, b in FILES.items():
            if n != "project.json":
                z.writestr(n, b)


def giro(meta, nome):
    """Apri, G-code, salva, riapri, copia per l'annulla. -> ("" se tutto bene, altrimenti dove cade), documento."""
    p = os.path.join(TMP, nome)
    scrivi(meta, p)
    fase = "apri"
    try:
        doc = Document.load(p)
        fase = "G-code"
        job = gcode.generate(doc, MachineProfile(), gcode.JobOptions())
        if any(re.search(r"nan|inf", ln, re.I) for ln in job.lines if not ln.startswith(";")):
            return "G-code con nan/inf", doc
        fase = "salva"
        out = os.path.join(TMP, "out_" + nome)
        doc.save(out)
        fase = "riapri"
        doc2 = Document.load(out)
        fase = "annulla"
        doc.restore(doc.snapshot())
        fase = "livelli"
        if not all(isinstance(leaf.layer, int) and 0 <= leaf.layer <= document.LAYER_MAX
                   for s in doc2.shapes for leaf, _ in s.leaves()):
            return "livello non valido dopo il giro", doc
    except Exception as ex:  # noqa: BLE001
        return f"{fase}: {type(ex).__name__}: {str(ex)[:60]}", doc if fase != "apri" else None
    return "", doc


# ------------------------------------------------------------ B. livello di una forma rovinato
male = []
for i, v in enumerate(ROVINATI):
    m = copy.deepcopy(META)
    m["shapes"][0]["layer"] = v
    esito, doc = giro(m, f"b{i}.flcut")
    if esito or doc.shapes[0].layer != 1:
        male.append((repr(v), esito or f"livello {doc.shapes[0].layer}"))
check(f"B1 livello rovinato in {len(ROVINATI)} modi: il progetto si apre, dà il G-code, si salva e si riapre", not male, male)
m = copy.deepcopy(META)
del m["shapes"][0]["layer"]
esito, doc = giro(m, "b_senza.flcut")
check("B2 forma senza livello: livello 1, come sempre", not esito and doc.shapes[0].layer == 1, esito)

# ------------------------------------------------------------ C. dentro un gruppo
gi = next(i for i, s in enumerate(META["shapes"]) if "children" in (s.get("p") or {}))
male = []
for i, v in enumerate((NAN, 1e308, "abc", [1])):
    m = copy.deepcopy(META)
    m["shapes"][gi]["p"]["children"][0]["layer"] = v
    esito, doc = giro(m, f"c{i}.flcut")
    if esito:
        male.append((repr(v), esito))
check("C1 livello rovinato di una forma dentro un gruppo: stesso esito", not male, male)

# ------------------------------------------------------------ D. i progetti buoni non cambiano
esito, doc = giro(copy.deepcopy(META), "d.flcut")
liv = sorted(leaf.layer for s in doc.shapes for leaf, _ in s.leaves())
check("D1 progetto buono: livelli 0, 29, 30, 31 intatti", not esito and liv == [0, 29, 30, 31], (esito, liv))
out = os.path.join(TMP, "d_out.flcut")
doc.save(out)
with zipfile.ZipFile(out) as z:
    meta2 = json.loads(z.read("project.json"))
check("D2 salvato di nuovo: forme identiche a prima", meta2["shapes"] == META["shapes"])

# ------------------------------------------------------------ X. guasti messi apposta
vera = document.clean_layer
document.clean_layer = lambda v, default=1: v
m = copy.deepcopy(META)
m["shapes"][0]["layer"] = NAN
esito_nan, _d = giro(m, "x1.flcut")
m["shapes"][0]["layer"] = "abc"
esito_abc, _d = giro(m, "x2.flcut")
document.clean_layer = vera
check("X1 senza la correzione: con NaN il progetto si apre e si salva ma non si riapre (il difetto)",
      esito_nan.startswith(("riapri", "annulla", "salva", "G-code")), esito_nan)
check("X2 senza la correzione: con un testo il progetto si apre e poi cade", bool(esito_abc) and not esito_abc.startswith("apri"),
      esito_abc)
document.clean_layer = lambda v, default=1: 1
esito, doc = giro(copy.deepcopy(META), "x3.flcut")
document.clean_layer = vera
liv = sorted(leaf.layer for s in doc.shapes for leaf, _ in s.leaves()) if doc is not None else None
check("X3 guasto «tutti i livelli a 1»: D1 lo vede", liv != [0, 29, 30, 31], liv)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
