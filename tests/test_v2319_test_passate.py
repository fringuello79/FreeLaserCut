# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 — Test materiale con le passate che cambiano a ogni riga (richiesta di Michele D.).

A. Numeri delle righe. B. G-code: ogni quadrato ripetuto le volte giuste, ordine, scritte, misure, limiti.
C. Finestra. D. Lingue e aiuto. X. Guasti messi apposta.
Uso: python tests/test_v2319_test_passate.py [classica|banco]
"""
import json
import os
import re
import sys
import tempfile
from collections import Counter
from dataclasses import asdict, replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
from freelasercut.core import material_test as mt, materials as mats  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

PROF = MachineProfile()
PROF.bed_x, PROF.bed_y = 400.0, 400.0
NUM = re.compile(r"([XYFS])(-?\d+(?:\.\d+)?)")


def burns(job):
    """[(x0, y0, x1, y1, F, S)] dei tratti con il laser acceso."""
    out, x, y, f, s, g1 = [], 0.0, 0.0, 0.0, 0.0, False
    for ln in job.lines:
        t = ln.split(";")[0].strip()
        if t.startswith("G10"):
            continue
        if re.match(r"G0?1\b", t):
            g1 = True
        elif re.match(r"G0?0\b", t):
            g1 = False
        v = {k: float(n) for k, n in NUM.findall(t)}
        f, s = v.get("F", f), v.get("S", s)
        nx, ny = v.get("X", x), v.get("Y", y)
        if g1 and s > 0 and (nx, ny) != (x, y):
            out.append((x, y, nx, ny, f, s))
        x, y = nx, ny
    return out


def per_cell(spec, job, length=False):
    """{(riga, colonna): lunghezza bruciata nel quadrato / quella di una passata}"""
    L = mt.layout(spec)
    got = Counter()
    for x0, y0, x1, y1, _f, _s in burns(job):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for r in range(mt.normal(spec).rows):
            for c in range(spec.cols):
                x, y, a = mt.cell_rect(spec, L, r, c)
                if x - 0.05 <= cx <= x + a + 0.05 and y - 0.05 <= cy <= y + a + 0.05:
                    got[(r, c)] += abs(x1 - x0) + abs(y1 - y0)
    return got


print("== A")
check("A1 da 1 a 10: tutte", mt.pass_rows(1, 10) == list(range(1, 11)))
check("A2 da 3 a 5", mt.pass_rows(3, 5) == [3, 4, 5])
check("A3 un numero solo", mt.pass_rows(4, 4) == [4])
check("A4 scritti al contrario: dal più piccolo", mt.pass_rows(6, 2) == [2, 3, 4, 5, 6])
ok = True
for a in range(1, 51):
    for b in range(a, 51):
        v = mt.pass_rows(a, b)
        ok &= v[0] == a and v[-1] == b and len(v) <= 10 and all(p < q for p, q in zip(v, v[1:]))
        ok &= all(isinstance(n, int) for n in v)
check("A5 tutte le coppie fra 1 e 50: interi crescenti, estremi compresi, mai più di 10 righe", ok)
check("A6 valori assurdi", mt.pass_rows(-3, 900)[0] == 1 and mt.pass_rows(-3, 900)[-1] == 50
      and mt.pass_rows(None, "x") == list(range(1, 11)) and max(mt.pass_rows(float("inf"), 1)) <= 50)

print("== B")
M = mt.TestSpec(mode="line", vary_passes=True, n_min=1, n_max=10, p_min=10, p_max=60, s_min=400, s_max=9000, cols=1,
                labels=False)
job = mt.build(M, PROF)
g = per_cell(M, job)
check("B1 il caso di Michele: 10 quadrati, passate 1…10 (40 mm di bordo ciascuna)",
      [round(g[(r, 0)] / 40.0, 2) for r in range(10)] == [float(n) for n in range(1, 11)], dict(g))
check("B2 una sola velocità (400) e una sola potenza (60 %)",
      {b[4] for b in burns(job)} == {400.0} and {round(b[5]) for b in burns(job)} == {round(PROF.s_max * 0.6)},
      ({b[4] for b in burns(job)}, {b[5] for b in burns(job)}))
F = replace(M, mode="fill", cols=3, n_min=2, n_max=4, s_min=1000, s_max=3000)
gf = per_cell(F, mt.build(F, PROF))
one = per_cell(replace(F, n_min=1, n_max=1), mt.build(replace(F, n_min=1, n_max=1), PROF))[(0, 0)]
check("B3 riempimento, 3 velocità: 2, 3, 4 volte in ogni colonna",
      all(abs(gf[(r, c)] / one - (2 + r)) < 0.02 for r in range(3) for c in range(3)), (one, dict(gf)))
ys = [round(b[1] + b[3], 1) for b in burns(job)]
check("B4 ordine: dal meno al più ripassato", ys[0] < ys[-1])
seen, last = [], None
L = mt.layout(F)
for b in burns(mt.build(F, PROF)):
    k = (int(((b[1] + b[3]) / 2 - L.gy0) // L.pitch), int(((b[0] + b[2]) / 2 - L.gx0) // L.pitch))
    if k != last:
        seen.append(k)
        last = k
sp = mt._steps(1000, 3000, 3)
en = [(2 + r) / sp[c] for r, c in seen]
check("B5 più velocità: ordine per energia, ogni quadrato finito prima del successivo",
      en == sorted(en) and len(seen) == 9, seen)
check("B6 numeri di riga: x1, x2…", [mt.row_label(M, p, n) for p, n in mt.grid_rows(M)] ==
      [f"x{n}" for n in range(1, 11)])
Lb = replace(M, labels=True)
jl = mt.build(Lb, PROF)
check("B7 con le scritte: stesse passate, scritte alla loro velocità",
      per_cell(Lb, jl) and {b[4] for b in burns(jl)} == {400.0, 3000.0})
check("B8 misure: 10 quadrati da 10 mm con 3 di spazio", abs(mt.layout(M).H - 127) < 1e-6, mt.layout(M).H)
check("B9 riferimenti per la foto mai incisi", not mt.layout(replace(F, markers=True)).marks)
check("B10 fuori dal piano: avvio bloccato", bool(getattr(mt.build(replace(M, y0=350), PROF), "out_of_area", "")))
a = mt.build(mt.TestSpec(passes=3), PROF).lines
check("B11 senza la spunta i numeri delle passate variabili non contano",
      a == mt.build(mt.TestSpec(passes=3, n_min=2, n_max=7), PROF).lines)
check("B12 tempo stimato: 10 righe più lunghe di 5",
      job.seconds > mt.build(replace(M, n_max=5), PROF).seconds > 0)
old = {k: v for k, v in asdict(mt.TestSpec()).items() if k not in ("vary_passes", "n_min", "n_max")}
check("B13 griglie salvate con le versioni di prima", not mt.TestSpec(**old).vary_passes)

print("== C")
from freelasercut.ui.main_window import MainWindow  # noqa: E402

win = MainWindow()
win.show()
app.processEvents()
d = win.material_test()
app.processEvents()
base = d.spec()
check("C1 si apre com'era: potenza da-a, passate un numero", d.p_min.isVisible() and d.rows.isVisible()
      and d.passes.isVisible() and not d.n_max.isVisible() and not base.vary_passes)
d.cols.setValue(4)
d.pick_r.setCurrentIndex(2)
d.vary.setChecked(True)
app.processEvents()
check("C2 con la spunta: una potenza, passate da-a, una colonna", not d.p_min.isVisible() and not d.rows.isVisible()
      and d.p_max.isVisible() and d.n_min.isVisible() and d.n_max.isVisible() and not d.passes.isVisible()
      and d.cols.value() == 1 and not d.s_max.isEnabled())
check("C3 la scelta di prima è tolta e la voce si chiama Passate", d.pick_r.currentIndex() == 0
      and d.pick_r_row.text() == "Passate")
check("C4 la lettura della foto è spenta", not d.markers.isEnabled() and not d.b_photo.isEnabled())
d.mode.setCurrentIndex(1)
d.p_max.setValue(60)
d.s_min.setValue(400)
s = d.spec()
gd = per_cell(replace(s, labels=False), mt.build(replace(s, labels=False), PROF))
check("C5 dalla finestra al G-code: 1…10 passate", [round(gd[(r, 0)] / 40) for r in range(10)] == list(range(1, 11)))
img = d.grid.grab()
check("C6 lo schema si disegna", not img.isNull())
check("C7 l'elenco delle righe dice le passate", [d.pick_r.itemText(i) for i in range(1, 11)] ==
      [str(n) for n in range(1, 11)], [d.pick_r.itemText(i) for i in range(d.pick_r.count())])
d.title.setText("Compensato prova")
d.pick_cell(6, 0)
d._save_material()
m = [u for u in mats.load_user() if u.name == "Compensato prova"]
check("C8 «Salva in libreria»: 7 passate, 60 %, 400 mm/min", len(m) == 1 and (m[0].passes, m[0].power, m[0].speed) ==
      (7, 60, 400), m)
d.cols.setValue(3)
check("C9 con più colonne la seconda velocità torna attiva", d.s_max.isEnabled())
d.remember_spec()
check("C10 il test con le passate non viene preso per quello della foto", d.photo_spec().vary_passes
      == d.spec().vary_passes and not d.photo_spec().markers)
if len(sys.argv) > 2:
    d.grab().save(sys.argv[2])
d.vary.setChecked(False)
app.processEvents()
check("C11 tolta la spunta: tutto come prima", d.cols.value() == 4 and d.p_min.isVisible() and d.rows.value() ==
      base.rows and d.passes.isVisible() and d.s_max.isEnabled() and d.pick_r_row.text() == "Potenza")
d.vary.setChecked(True)
d.seed(mats.Material("Tiglio", "taglio", 3, 80, 1000, 2, 0.0, "line", 0.1, "", ""))
check("C12 «Test intorno a questi valori» riporta la griglia di sempre", not d.spec().vary_passes and
      d.spec().passes == 2 and d.cols.value() == 4)
d.close()

print("== D")
for lang in ("en", "es", "fr", "pt", "de", "pl", "ru"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    ks = [k for k in cat if k == "Prova più passate" or k.startswith("Ogni riga del test ha") or
          "Con «Prova più passate»" in k]
    check(f"D {lang}: tre frasi, il nome del comando è lo stesso nell'aiuto", len(ks) == 3 and
          any("«" + cat["Prova più passate"] + "»" in cat[k] for k in ks), ks)

print("== X")
real = mt.grid_rows
mt.grid_rows = lambda sp_: [(p, 1) for p, _n in real(sp_)]
gx = per_cell(M, mt.build(M, PROF))
mt.grid_rows = real
check("X1 guasto: passate ignorate → B1 se ne accorge", [round(gx[(r, 0)] / 40) for r in range(10)] != list(range(1, 11)))
rw = mt.weight
mt.weight = lambda sp_, p, n, s_: -n
yx = [round(b[1] + b[3], 1) for b in burns(mt.build(M, PROF))]
mt.weight = rw
check("X2 guasto: ordine rovesciato → B4 se ne accorge", not yx[0] < yx[-1])

print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
