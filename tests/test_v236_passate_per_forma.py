# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (Costanzo, 28/11/2026): «Tutte le passate su una forma, poi la successiva».

Con più passate in Linea il laser faceva sempre un giro intero di tutte le forme per ogni passata. Con la spunta nuova
(nelle impostazioni del livello, scheda Linea) finisce una forma prima di passare alla successiva. Di partenza è
spenta: i lavori di prima escono identici.

Prove: (A) senza la spunta il G-code è quello di prima; (B) con la spunta: ogni foro fa le sue passate di seguito, i
fori prima del contorno, stessa lunghezza incisa, meno strada a vuoto; (C) linee aperte avanti e indietro, ponticelli,
una passata sola, Z che scende a ogni passata, riempimento non toccato; (D) file del progetto e finestra del livello;
(E) traduzioni; (F) difetto rimesso apposta.
Uso: python tests/test_v236_passate_per_forma.py [classica|banco]
"""
import json
import math
import os
import re
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))

from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import CutSettings, Document, EllipseShape, PathShape, RectShape  # noqa: E402
from freelasercut.i18n import LANGUAGES, SOURCE  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from freelasercut.ui.panels_design import CutSettingsDialog  # noqa: E402

FORI = [(30, 30), (70, 30), (110, 30), (50, 60)]  # centri dei fori (diametro 10)


def documento(each, passes=3, **extra):
    d = Document()
    cs = d.layer(0)
    cs.mode, cs.passes, cs.speed, cs.power_max = "line", passes, 600, 80
    cs.passes_each = each
    for k, v in extra.items():
        setattr(cs, k, v)
    r = RectShape(130, 70, layer=0)
    r.apply(QTransform.fromTranslate(10, 10))
    d.add(r)
    for x, y in FORI:
        e = EllipseShape(10, 10, layer=0)
        e.apply(QTransform.fromTranslate(x - e.bounds().center().x(), y - e.bounds().center().y()))
        d.add(e)
    return d


def percorso(job):
    """-> lista di tratti [(acceso, x0, y0, x1, y1)] letta dal G-code (coordinate della macchina)."""
    x = y = 0.0
    s, g = 0.0, 0
    out = []
    for ln in job.lines:
        if ln.startswith(";"):
            continue
        m = re.match(r"^(G0|G1)\b", ln)
        if m:
            g = int(m.group(1)[1])
        if not re.match(r"^(G0|G1|X|Y|S)", ln):
            continue
        nx, ny = x, y
        for a, v in re.findall(r"([XYS])(-?\d+\.?\d*)", ln):
            if a == "X":
                nx = float(v)
            elif a == "Y":
                ny = float(v)
            else:
                s = float(v)
        if (nx, ny) != (x, y):
            out.append((g == 1 and s > 0, x, y, nx, ny))
            x, y = nx, ny
    return out


def lung(tr_, acceso):
    return sum(math.hypot(d - b, e - c) for on, b, c, d, e in tr_ if on == acceso)


def visite(tr_, prof):
    """Sequenza delle forme incise: indice del foro più vicino (entro 6 mm dal centro), o «R» per il rettangolo."""
    seq = []
    for on, x0, y0, x1, y1 in tr_:
        if not on:
            continue
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        quale = "R"
        for i, (cx, cy) in enumerate(FORI):
            if math.hypot(mx - cx, my - cy) < 6.5:
                quale = str(i)
        if not seq or seq[-1] != quale:
            seq.append(quale)
    return seq


prof = MachineProfile()
opts = gcode.JobOptions(start_from="absolute")

# ------------------------------------------------------------------ A. senza la spunta: come prima
d_no = documento(False)
job_no = gcode.generate(d_no, prof, opts)
d_old = documento(False)
del d_old.layer(0).__dict__["passes_each"]  # livello venuto da una versione di prima, senza il campo
vero_get = getattr(CutSettings, "passes_each", False)
job_old = gcode.generate(d_old, prof, opts)
check("A0 senza la spunta il G-code è identico a quello di un livello senza il campo nuovo", job_no.lines == job_old.lines
      and vero_get is False)
t_no = percorso(job_no)
v_no = visite(t_no, prof)
check("A1 senza la spunta: un giro di tutte le forme per ogni passata (ogni forma visitata 3 volte, mai di seguito)",
      len(v_no) == 15 and all(v_no.count(k) == 3 for k in "0123R"), v_no)

# ------------------------------------------------------------------ B. con la spunta
job_si = gcode.generate(documento(True), prof, opts)
t_si = percorso(job_si)
v_si = visite(t_si, prof)
check("B0 con la spunta: ogni forma si visita una volta sola (tutte le passate di seguito)", len(v_si) == 5
      and sorted(v_si) == sorted("0123R"), v_si)
check("B1 …e i fori vengono tutti prima del contorno che li contiene", v_si[-1] == "R", v_si)
check("B2 stessa lunghezza incisa (3 passate su tutto)", abs(lung(t_si, True) - lung(t_no, True)) < 0.05,
      (lung(t_si, True), lung(t_no, True)))
giro = 2 * (130 + 70)
check("B3 …cioè 3 volte il perimetro del rettangolo più i fori", lung(t_si, True) > 3 * giro
      and abs(lung(t_si, True) - 3 * (giro + 4 * math.pi * 10)) < 2.0, lung(t_si, True))
check("B4 molta meno strada a laser spento", lung(t_si, False) < 0.6 * lung(t_no, False),
      (round(lung(t_si, False)), round(lung(t_no, False))))
check("B5 il tempo stimato non cresce", job_si.seconds <= job_no.seconds + 0.01, (job_si.seconds, job_no.seconds))
i0 = v_si[0]
primi = [k for k, t in enumerate(t_si) if t[0]]
fuori = [t for t in t_si[primi[0]:] if not t[0]][:1]
conta = 0
for on, x0, y0, x1, y1 in t_si[primi[0]:]:
    if not on:
        break
    conta += math.hypot(x1 - x0, y1 - y0)
check("B6 sul primo foro il laser resta acceso per tre giri di fila, senza staccare", abs(conta - 3 * math.pi * 10) < 1.0,
      conta)

# ------------------------------------------------------------------ C. casi particolari
def linea_doc(each, passes):
    d = Document()
    cs = d.layer(0)
    cs.mode, cs.passes, cs.passes_each = "line", passes, each
    for y in (20, 40):
        qp = QPainterPath()
        qp.moveTo(10, y)
        qp.lineTo(110, y)
        d.add(PathShape(qp, layer=0))
    return d


for n in (2, 3):
    tl = percorso(gcode.generate(linea_doc(True, n), prof, opts))
    acc = [t for t in tl if t[0]]
    ok_len = abs(lung(tl, True) - n * 2 * 100) < 0.05
    stacchi = sum(1 for a, b in zip(acc, acc[1:]) if (a[3], a[4]) != (b[1], b[2]))
    check(f"C linee aperte, {n} passate: avanti e indietro sulla stessa linea, un solo stacco fra le due linee",
          ok_len and stacchi == 1, (lung(tl, True), stacchi))
tl_no = percorso(gcode.generate(linea_doc(False, 3), prof, opts))
check("C …e senza la spunta le linee aperte si fanno come prima (più stacchi)",
      sum(1 for a, b in zip([t for t in tl_no if t[0]], [t for t in tl_no if t[0]][1:]) if (a[3], a[4]) != (b[1], b[2])) > 1)
j1a, j1b = gcode.generate(documento(False, passes=1), prof, opts), gcode.generate(documento(True, passes=1), prof, opts)
check("C una passata sola: con o senza la spunta esce lo stesso G-code", j1a.lines == j1b.lines)
jt = gcode.generate(documento(True, tabs=True, tab_count=4, tab_size=1.0), prof, opts)
jt0 = gcode.generate(documento(False, tabs=True, tab_count=4, tab_size=1.0), prof, opts)
tt, tt0 = percorso(jt), percorso(jt0)
check("C con i ponticelli: stessa lunghezza incisa, ponticelli rispettati, meno strada a vuoto",
      abs(lung(tt, True) - lung(tt0, True)) < 0.05 and lung(tt, True) < lung(t_si, True) - 3 * 5 * 4 * 0.9
      and lung(tt, False) < lung(tt0, False), (lung(tt, True), lung(tt0, True), lung(t_si, True)))
pz = MachineProfile()
pz.z_motor = True
jz = gcode.generate(documento(True, z_step=0.5), pz, opts)
jz0 = gcode.generate(documento(False, z_step=0.5), pz, opts)
check("C con lo Z che scende a ogni passata la spunta non vale: giri interi, Z abbassato due volte",
      jz.lines == jz0.lines and sum(1 for ln in jz.lines if ln.startswith("G0 Z-")) == 2)
jf = gcode.generate(documento(True, mode="fill"), prof, opts)
jf0 = gcode.generate(documento(False, mode="fill"), prof, opts)
check("C il riempimento non cambia", jf.lines == jf0.lines)
job_si2 = gcode.generate(documento(True), prof, opts)
check("C stesso lavoro generato due volte: identico", job_si.lines == job_si2.lines)

# ------------------------------------------------------------------ D. file del progetto e finestra
def salva_e_rileggi(doc, cambia=None):
    p = os.path.join(TMP, f"prova{len(results)}.flc")
    doc.save(p)
    if cambia:  # il progetto è uno zip con dentro project.json: cambio solo quello
        with zipfile.ZipFile(p) as z:
            files = {n: z.read(n) for n in z.namelist()}
        files["project.json"] = cambia(files["project.json"].decode("utf-8")).encode("utf-8")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in files.items():
                z.writestr(n, data)
    return Document.load(p)


d = documento(True)
check("D0 la spunta si salva nel progetto e si rilegge", salva_e_rileggi(d).layer(0).passes_each is True)
p0 = os.path.join(TMP, "grezzo.flc")
d.save(p0)
with zipfile.ZipFile(p0) as _z:
    grezzo = _z.read("project.json").decode("utf-8")
check("D  (nel file il campo c'è, scritto come ci si aspetta)", len(re.findall(r'"passes_each": ?true', grezzo)) >= 1)
d3 = salva_e_rileggi(d, lambda r: re.sub(r'"passes_each": ?(true|false),?\s*', "", r))
check("D1 un progetto di prima (senza il campo): spunta spenta, il resto del livello com'era",
      d3.layer(0).passes_each is False and d3.layer(0).passes == 3)
d4 = salva_e_rileggi(d, lambda r: re.sub(r'"passes_each": ?true', '"passes_each": "si"', r))
check("D2 valore strano nel file: spunta spenta", d4.layer(0).passes_each is False)

w = MainWindow()
w.show()
t0 = time.time()
while time.time() - t0 < 0.3:
    app.processEvents()
cs = w.editor.doc.layer(0)
dlg = CutSettingsDialog(cs, w.profile, w)
check("D3 nella finestra del livello, scheda Linea, c'è la spunta, spenta di partenza",
      dlg.passes_each.text() == "Tutte le passate su una forma, poi la successiva" and not dlg.passes_each.isChecked()
      and dlg.passes_each.toolTip())
dlg.passes_each.setChecked(True)
check("D4 …e il valore esce con gli altri della finestra", dlg.values().get("passes_each") is True)
dlg.close()

# ------------------------------------------------------------------ E. traduzioni
mancano = []
for lang in [x for x in LANGUAGES if x != SOURCE]:
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    for k in ("Tutte le passate su una forma, poi la successiva", dlg.passes_each.toolTip()):
        if not cat.get(k) or cat[k] == k:
            mancano.append((lang, k[:30]))
check("E0 scritta e spiegazione tradotte in tutte le lingue", not mancano, mancano)

# ------------------------------------------------------------------ F. difetto rimesso apposta
vero_emit = gcode._emit_polys


def emit_senza_ritorno(wr, polys, cs_):
    vero_emit(wr, [gcode.geom.Poly(p.pts if p.closed else sorted(p.pts), p.closed) for p in polys], cs_)


gcode._emit_polys = emit_senza_ritorno
tl = percorso(gcode.generate(linea_doc(True, 3), prof, opts))
acc = [t for t in tl if t[0]]
check("F0 se le linee aperte si rifacessero sempre nello stesso verso ci sarebbero più stacchi: la prova C lo vedrebbe",
      sum(1 for a, b in zip(acc, acc[1:]) if (a[3], a[4]) != (b[1], b[2])) > 1)
gcode._emit_polys = vero_emit
d = documento(True)
d.layer(0).passes_each = False
check("F1 con la spunta ignorata le forme tornano a essere visitate 15 volte: la prova B0 lo vedrebbe",
      len(visite(percorso(gcode.generate(d, prof, opts)), prof)) == 15)
check("F2 rimesso tutto a posto", visite(percorso(gcode.generate(documento(True), prof, opts)), prof)[-1] == "R"
      and len(visite(percorso(gcode.generate(documento(True), prof, opts)), prof)) == 5)

w.editor.dirty = False
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
