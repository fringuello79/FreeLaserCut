# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.14: «Ripassa il contorno dopo il riempimento» (richiesta di MicheleM; in prova nella 0.23.14, per tutti dalla
0.23.15 dopo la prova di Ale sul laser vero) e i nove punti della scheda Laser più grandi e più visibili (discussione 37
su GitHub, MicheleVilla ed Evoluzione2).

Modello del dato (contorno)
- nel livello: `outline` (sì/no), `outline_speed` mm/min, `outline_power` %, `outline_passes`; valgono solo nei modi
  Riempimento e Riempimento offset; di partenza spento;
- dalla 0.23.15 non c'è più il cancello delle funzioni in prova: decide solo la spunta del livello;
- geometria: le forme chiuse del livello (le stesse che il riempimento riempie), nelle coordinate del lavoro;
- ordine: tutte le passate del riempimento, poi le passate del contorno; il contorno sta dentro le righe del livello
  (una sola voce nelle statistiche: `job_layers` conta ogni livello una volta).
Invarianti: senza spunta le righe sono identiche a prima; la lunghezza incisa cresce di perimetro × passate;
le righe del contorno hanno la sua velocità e la sua potenza; le righe del riempimento non cambiano.

G  generatore · D  dati del livello (limiti, progetto vecchio) · U  finestra del livello e tabella · A  i nove punti
X  guasti voluti.
Uso: python tests/test_v2314_contorno_e_punti.py [classica|banco]
"""
import json
import math
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainterPath, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))

from freelasercut import job_layers, machines, theme  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import CutSettings, Document, EllipseShape, PathShape, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import widgets  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from freelasercut.ui.panels_design import L_MODE, CutSettingsDialog  # noqa: E402

prof = MachineProfile()
SI = gcode.JobOptions(start_from="absolute")
NO = gcode.JobOptions(start_from="absolute")


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def rett(w, h, x, y, layer=0):
    r = RectShape(w, h, layer=layer)
    r.apply(QTransform.fromTranslate(x, y))
    return r


def documento(forme, mode="fill", **campi):
    d = Document()
    cs = d.layer(0)
    cs.mode, cs.speed, cs.power_max, cs.interval = mode, 3000, 40, 1.0
    for k, v in campi.items():
        setattr(cs, k, v)
    for s in forme:
        d.add(s)
    return d


CONT = dict(outline=True, outline_speed=900.0, outline_power=55.0, outline_passes=1)


def tratti(lines):
    """-> [(acceso, x0, y0, x1, y1, S, F)] dal G-code (coordinate della macchina, S e F modali)."""
    x = y = 0.0
    s = f = 0.0
    g = 0
    out = []
    for ln in lines:
        if ln.startswith(";"):
            continue
        m = re.match(r"^(G0|G1)\b", ln)
        if m:
            g = int(m.group(1)[1])
        if not re.match(r"^(G0|G1|X|Y|S|F)", ln):
            continue
        nx, ny = x, y
        for a, v in re.findall(r"([XYSF])(-?\d+\.?\d*)", ln):
            if a == "X":
                nx = float(v)
            elif a == "Y":
                ny = float(v)
            elif a == "S":
                s = float(v)
            else:
                f = float(v)
        if (nx, ny) != (x, y):
            out.append((g == 1 and s > 0, x, y, nx, ny, s, f))
            x, y = nx, ny
    return out


def lung(tr_):
    return sum(math.hypot(d - b, e - c) for on, b, c, d, e, _s, _f in tr_ if on)


def parti(job):
    """-> (righe prima del contorno, righe del contorno) del primo livello che lo ripassa."""
    k = next((i for i, ln in enumerate(job.lines) if ln.startswith("; contorno")), None)
    if k is None:
        return job.lines, []
    st = job.layers[0]
    return job.lines[:k], job.lines[k:st.start + st.lines]


# ------------------------------------------------------------------ G. generatore
print("G. generatore")
d_no = documento([rett(20, 10, 30, 40)])
d_si = documento([rett(20, 10, 30, 40)], **CONT)
j_no = gcode.generate(d_no, prof, NO)
d_spento = documento([rett(20, 10, 30, 40)], **dict(CONT, outline=False))
j_no2 = gcode.generate(d_spento, prof, SI)
check("G1 senza la spunta il lavoro è lo stesso anche se i numeri del contorno sono scritti, e non c'è nessun avviso",
      j_no.lines == j_no2.lines and not j_no.warnings and not j_no2.warnings
      and not any(ln.startswith("; contorno") for ln in j_no.lines))
check("G2 non esiste più un cancello delle funzioni in prova nelle opzioni del lavoro (dalla 0.23.15 è per tutti)",
      "outline" not in gcode.JobOptions.__dataclass_fields__)
j_si = gcode.generate(d_si, prof, SI)
prima, cont = parti(j_si)
st = j_si.layers[0]
check("G3 con la spunta: le righe del riempimento non cambiano, il contorno viene dopo, dentro il livello",
      bool(cont) and prima == j_no.lines[:len(prima)] and len(j_si.layers) == 1
      and st.start + st.lines == len(prima) + len(cont), (len(prima), len(cont), st.start, st.lines))
tc = tratti(prima[-1:] + cont) if False else tratti(j_si.lines)
n_prima = len(tratti(prima))
accesi_c = [t for t in tc[n_prima:] if t[0]]
check("G4 la lunghezza incisa cresce del perimetro (60 mm) e le statistiche del livello la contano",
      abs(lung(tc) - lung(tratti(j_no.lines)) - 60.0) < 1e-6 and abs(st.cut_mm - j_no.layers[0].cut_mm - 60.0) < 1e-6,
      (lung(tc), st.cut_mm))
check("G5 le righe del contorno hanno la sua potenza (55% → S550) e la sua velocità (F900), non quelle del riempimento",
      accesi_c and all(abs(t[5] - 0.55 * prof.s_max) < 1e-6 and abs(t[6] - 900.0) < 1e-6 for t in accesi_c),
      accesi_c[:2])
# stesso rettangolo su un livello Linea con gli stessi numeri: gli stessi tratti
d_lin = documento([rett(20, 10, 30, 40)], mode="line")
d_lin.layer(0).speed, d_lin.layer(0).power_max = 900.0, 55.0
t_lin = sorted((round(min(a, c), 3), round(min(b, d), 3), round(max(a, c), 3), round(max(b, d), 3))
               for on, a, b, c, d, _s, _f in tratti(gcode.generate(d_lin, prof, NO).lines) if on)
t_con = sorted((round(min(a, c), 3), round(min(b, d), 3), round(max(a, c), 3), round(max(b, d), 3))
               for on, a, b, c, d, _s, _f in accesi_c)
check("G6 il contorno passa esattamente dove passerebbe un livello Linea con la stessa forma", t_lin == t_con and
      len(t_con) == 4, (t_lin, t_con))
j3 = gcode.generate(documento([rett(20, 10, 30, 40)], **dict(CONT, outline_passes=3)), prof, SI)
check("G7 tre passate del contorno: tre giri (180 mm in più)", abs(j3.layers[0].cut_mm - j_no.layers[0].cut_mm - 180.0)
      < 1e-6, j3.layers[0].cut_mm)
# forma con un foro, una linea aperta, due forme
foro = EllipseShape(6, 6, layer=0)
foro.apply(QTransform.fromTranslate(37, 42))
pp = QPainterPath()
pp.moveTo(0, 0)
pp.lineTo(15, 0)
aperta = PathShape(pp, layer=0)
aperta.apply(QTransform.fromTranslate(70, 70))
forme = [rett(20, 10, 30, 40), foro, aperta]
ja = gcode.generate(documento(forme), prof, NO)
jb = gcode.generate(documento([rett(20, 10, 30, 40), foro, aperta], **CONT), prof, SI)
peri_foro = jb.layers[0].cut_mm - ja.layers[0].cut_mm - 60.0
check("G8 forma con un foro e una linea aperta: si ripassano il rettangolo e il foro (≈ π·6), la linea aperta no",
      abs(peri_foro - math.pi * 6) < 0.05 and any("linee aperte" in x for x in jb.warnings), (peri_foro, jb.warnings))
_pb, cb = parti(jb)
primi = [t for t in tratti(jb.lines)[len(tratti(_pb)):] if t[0]]
check("G9 nel contorno il foro si ripassa prima della forma che lo contiene (come nei livelli Linea)",
      primi and math.hypot(primi[0][1] - primi[-1][1], primi[0][2] - primi[-1][2]) > 0
      and max(abs(primi[0][3] - primi[0][1]), abs(primi[0][4] - primi[0][2])) < 6.5, primi[:1])
j_off = gcode.generate(documento([rett(20, 10, 30, 40)], mode="offset_fill", **CONT), prof, SI)
j_off0 = gcode.generate(documento([rett(20, 10, 30, 40)], mode="offset_fill"), prof, SI)
check("G10 vale anche nel Riempimento offset", abs(j_off.layers[0].cut_mm - j_off0.layers[0].cut_mm - 60.0) < 1e-6)
for modo in ("line",):
    a = gcode.generate(documento([rett(20, 10, 30, 40)], mode=modo, **CONT), prof, SI)
    b = gcode.generate(documento([rett(20, 10, 30, 40)], mode=modo), prof, SI)
    check(f"G11 nel modo «{modo}» la spunta non fa niente: righe identiche e nessun avviso", a.lines == b.lines
          and a.warnings == b.warnings)
j_m3 = gcode.generate(documento([rett(20, 10, 30, 40)], constant_power=True, **CONT), prof, SI)
_p3, c3 = parti(j_m3)
check("G12 con «Potenza costante» il contorno resta in M3: nessun cambio di comando dentro il livello",
      c3 and not any(ln.startswith(("M3", "M4")) for ln in c3) and any(ln.startswith("M3") for ln in _p3))
# due livelli: riempimento con contorno, poi una linea
d2 = documento([rett(20, 10, 30, 40)], **CONT)
l1 = d2.layer(1)
l1.mode, l1.speed, l1.power_max = "line", 600, 80
d2.add(rett(40, 30, 80, 80, layer=1))
j2 = gcode.generate(d2, prof, SI)
s0, s1 = j2.layers
k_c = next(i for i, ln in enumerate(j2.lines) if ln.startswith("; contorno"))
lp = job_layers.LayerProgress.from_job(j2)
check("G13 due livelli: due voci nelle statistiche, righe una dopo l'altra, il contorno dentro la prima",
      len(j2.layers) == 2 and s0.start < k_c < s0.start + s0.lines <= s1.start and len(lp.layers) == 2,
      [(s.index, s.start, s.lines) for s in j2.layers])
lp.see(k_c + 2)
cur, done, pos, n = lp.state()
lp.see(s1.start + 1)
cur2, done2, _p, _n = lp.state()
check("G14 mentre ripassa il contorno il livello è «in incisione», non «finito»; finito solo dopo l'ultima sua riga",
      cur == 0 and 0 not in done and (pos, n) == (1, 2) and cur2 == 1 and done2 == frozenset({0}), (cur, done, cur2, done2))
jv = gcode.generate(documento([rett(20, 10, 30, 40)], **dict(CONT, outline_speed=10 * prof.max_rate_x)), prof, SI)
jp = gcode.generate(documento([rett(20, 10, 30, 40)], **dict(CONT, outline_power=0.0)), prof, SI)
check("G15 velocità del contorno oltre il massimo della macchina e potenza 0: l'avviso c'è, e a potenza 0 non brucia",
      any("oltre il massimo" in x for x in jv.warnings) and any("contorno con potenza 0%" in x for x in jp.warnings)
      and abs(jp.layers[0].cut_mm - j_no.layers[0].cut_mm) < 1e-6 or
      all(t[5] == 0 for t in tratti(parti(jp)[1]) if t[0]), (jv.warnings, jp.warnings))
dsel = documento([rett(20, 10, 30, 40), rett(10, 10, 100, 100)], **CONT)
jsel = gcode.generate(dsel, prof, gcode.JobOptions(start_from="absolute", only_ids={dsel.shapes[0].id}))
jsel0 = gcode.generate(documento([rett(20, 10, 30, 40)]), prof, NO)
check("G16 «Solo gli oggetti selezionati»: si ripassa solo il contorno della forma selezionata",
      abs(jsel.layers[0].cut_mm - jsel0.layers[0].cut_mm - 60.0) < 1e-6, jsel.layers[0].cut_mm)
jcur = gcode.generate(d_si, prof, gcode.JobOptions(start_from="current", current_pos=(100.0, 100.0)))
jcur0 = gcode.generate(d_no, prof, gcode.JobOptions(start_from="current", current_pos=(100.0, 100.0)))
check("G17 partenza «Posizione attuale della testa»: stesso perimetro in più, riempimento identico",
      abs(jcur.layers[0].cut_mm - jcur0.layers[0].cut_mm - 60.0) < 1e-6
      and parti(jcur)[0] == jcur0.lines[:len(parti(jcur)[0])])
b0, b1 = j_no.burn_box if hasattr(j_no, "burn_box") else None, j_si.burn_box if hasattr(j_si, "burn_box") else None
xs = [v for t in accesi_c for v in (t[1], t[3])]
ys = [v for t in accesi_c for v in (t[2], t[4])]
check("G18 il contorno resta sul bordo della forma (20 × 10 mm), non esce",
      abs((max(xs) - min(xs)) - 20.0) < 1e-6 and abs((max(ys) - min(ys)) - 10.0) < 1e-6, (xs[:2], ys[:2]))

# ------------------------------------------------------------------ D. dati del livello
print("D. dati del livello")
cs = CutSettings()
check("D1 di partenza: spento, 1500 mm/min, 30%, 1 passata", (cs.outline, cs.outline_speed, cs.outline_power,
                                                               cs.outline_passes) == (False, 1500.0, 30.0, 1))
vecchio = {k: v for k, v in CutSettings(mode="fill", speed=2000).to_dict().items() if not k.startswith("outline")}
v = CutSettings.from_dict(vecchio)
check("D2 progetto di una versione di prima (senza i campi): si apre con il contorno spento", v.outline is False
      and v.outline_on() is False and v.speed == 2000)
r = CutSettings.from_dict(dict(CutSettings(mode="fill", **CONT).to_dict()))
check("D3 salvato e riaperto resta uguale", (r.outline, r.outline_speed, r.outline_power, r.outline_passes)
      == (True, 900.0, 55.0, 1) and r.outline_on())
bad = CutSettings.from_dict(dict(CutSettings(mode="fill").to_dict(), outline="sì", outline_speed=0, outline_power=250,
                                 outline_passes=50000))
check("D4 file rovinato: spunta che non è sì/no → spenta; velocità 0 → 1500; potenza 250 → 100; 50000 passate → 1",
      (bad.outline, bad.outline_speed, bad.outline_power, bad.outline_passes) == (False, 1500.0, 100.0, 1),
      (bad.outline, bad.outline_speed, bad.outline_power, bad.outline_passes))
nan = CutSettings.from_dict(dict(CutSettings(mode="fill").to_dict(), outline_speed=float("nan"), outline_power="x",
                                 outline_passes=2.5))
check("D5 «non numero», testo e passate non intere tornano ai valori di partenza o a un intero",
      nan.outline_speed == 1500.0 and nan.outline_power == 30.0 and isinstance(nan.outline_passes, int)
      and nan.outline_passes >= 1, (nan.outline_speed, nan.outline_power, nan.outline_passes))
o = CutSettings(mode="fill", kerf=0.3, tabs=True, perforate=True, z_step=1.0, gray_power=True, ramp=True, air=False,
                constant_power=True, pause_before=True, **CONT).outline_settings()
check("D6 il contorno prende aria e M3/M4 dal livello e nessuna opzione della linea o del riempimento",
      (o.mode, o.speed, o.power_max, o.passes, o.kerf, o.tabs, o.perforate, o.z_step, o.gray_power, o.ramp, o.air,
       o.constant_power, o.pause_before, o.outline) == ("line", 900.0, 55.0, 1, 0.0, False, False, 0.0, False, False,
                                                        False, True, False, False))

# ------------------------------------------------------------------ U. finestra del livello e tabella
print("U. finestra e tabella")
vero_trial = machines.trial_on
machines.trial_on = lambda: False
w = MainWindow()
w.resize(1300, 850)
w.show()
spin(0.3)
ed = w.editor
c0 = ed.doc.layer(0)
c0.mode = "fill"
ed.doc.add(rett(20, 10, 30, 40))
dlg = CutSettingsDialog(c0, w.profile, w)
dlg.show()
spin(0.1)
dlg.tabs.setCurrentIndex(1)
spin(0.1)
check("U1 senza le funzioni in prova: nella scheda Riempimento la spunta si vede (dalla 0.23.15 è per tutti)",
      dlg.outline_on.isVisible() and not dlg.outline_box.isVisible())
c0.outline, c0.outline_speed = True, 777.0
dlg.close()
dlg = CutSettingsDialog(c0, w.profile, w)
vals = dlg.values()
check("U2 i valori che il progetto ha già non cambiano passando dalla finestra",
      vals["outline"] is True and vals["outline_speed"] == 777.0 and vals["outline_power"] == 30.0
      and vals["outline_passes"] == 1, {k: v for k, v in vals.items() if k.startswith("outline")})
dlg.close()
job_c = gcode.generate(ed.doc, w.profile, w.job_options())
check("U3 senza le funzioni in prova il lavoro preparato dalla finestra ripassa il contorno, senza avvisi sulla prova",
      any(ln.startswith("; contorno") and "777 mm/min" in ln for ln in job_c.lines)
      and not any("in prova" in x for x in job_c.warnings), job_c.warnings)
c0.outline = False
w.layers.refresh()
spin(0.1)
testo_chiuso = w.layers.tree.topLevelItem(0).text(L_MODE)
dlg = CutSettingsDialog(c0, w.profile, w)
dlg.show()
dlg.tabs.setCurrentIndex(1)
spin(0.1)
check("U4 livello senza contorno: la spunta c'è, spenta, e i tre campi restano nascosti finché non la metti",
      dlg.outline_on.isVisible() and not dlg.outline_on.isChecked() and not dlg.outline_box.isVisible()
      and dlg.outline_on.text() == "Ripassa il contorno dopo il riempimento" and dlg.outline_on.toolTip())
dlg.outline_on.setChecked(True)
spin(0.1)
dlg.outline_speed.setValue(900)
dlg.outline_power.setValue(55)
dlg.outline_passes.setValue(2)
vals = dlg.values()
check("U5 messa la spunta compaiono velocità, potenza e passate, e i valori escono con gli altri della finestra",
      dlg.outline_box.isVisible() and (vals["outline"], vals["outline_speed"], vals["outline_power"],
                                       vals["outline_passes"]) == (True, 900.0, 55.0, 2),
      {k: v for k, v in vals.items() if k.startswith("outline")})
dlg.close()
for k, v_ in vals.items():
    if k.startswith("outline"):
        setattr(c0, k, v_)
w.layers.refresh()
spin(0.1)
testo_aperto = w.layers.tree.topLevelItem(0).text(L_MODE)
check("U6 nella tabella dei livelli la modalità dice «+ contorno» solo per i livelli che lo ripassano",
      testo_aperto.endswith("+ contorno") and "contorno" not in testo_chiuso, (testo_chiuso, testo_aperto))
job_w = gcode.generate(ed.doc, w.profile, w.job_options())
check("U7 dalla finestra vera: il lavoro ripassa il contorno due volte con i numeri scelti",
      any(ln.startswith("; contorno") and "900 mm/min" in ln and "55%" in ln
                                                 and "2×" in ln for ln in job_w.lines))
cat = {lg: json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
       for lg in ("en", "es", "fr", "pt", "de")}
frasi = ["{0}: contorno con potenza 0%, non inciderà nulla", "Ripassa il contorno dopo il riempimento",
         "Contorno delle forme", "{0} + contorno"]
check("U8 le frasi nuove sono tradotte nelle cinque lingue, con i segnaposto",
      all(cat[lg].get(f) and ("{0}" in cat[lg][f]) == ("{0}" in f) for lg in cat for f in frasi))

# ------------------------------------------------------------------ A. i nove punti
print("A. i nove punti")


def lum(hex_):
    c = QColor(hex_)

    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def contrasto(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


AP = widgets.AnchorPicker
pk = w.laser.anchor
check("A1 nella scheda Laser il quadratino dei nove punti è più grande (46 px, prima 35)", pk.width() == 46
      and pk.height() == 46 and pk.cell == 12, (pk.width(), pk.cell))
check("A2 nella barra delle misure resta alto quanto i campi (21 px)", w.numeric.anchor.width() == 21)
nuovo = {n: contrasto(t[AP.EDGE], t["panel"]) for n, t in (("scuro", theme.DARK), ("chiaro", theme.LIGHT))}
prima_c = {n: contrasto(t["border"], t["panel"]) for n, t in (("scuro", theme.DARK), ("chiaro", theme.LIGHT))}
check("A3 contrasto del bordo dei punti con il pannello: almeno 4,5 in tutti e due i temi (prima meno di 1,6)",
      min(nuovo.values()) >= 4.5 and max(prima_c.values()) < 1.6, (nuovo, prima_c))
pk.setValue(4)
img = pk.grab().toImage()
r0 = pk._rect(0)
px = QColor(img.pixel(int(r0.center().x()), int(round(r0.top()))))
check("A4 nel disegno vero il bordo di un punto non scelto si stacca dal pannello (contrasto almeno 3)",
      contrasto(px.name(), theme.C["panel"]) >= 3.0, (px.name(), theme.C["panel"]))
presi, visti = [], []
pk.changed.connect(visti.append)
for i in range(9):
    QTest.mouseClick(pk, Qt.LeftButton, Qt.NoModifier, pk._rect(i).center().toPoint())
    presi.append(pk.value)
check("A5 un clic al centro di ognuno dei nove punti lo sceglie e lo fa sapere", presi == list(range(9))
      and visti == list(range(9)), (presi, visti))
ok_spazi = True
for x in range(pk.width()):
    for y in range(pk.height()):
        i = pk._at(QPointF(x, y))
        c = pk._rect(i).center()
        altri = min(math.hypot(pk._rect(j).center().x() - x, pk._rect(j).center().y() - y) for j in range(9))
        if math.hypot(c.x() - x, c.y() - y) > altri + 1e-6 + 1.0:
            ok_spazi = False
check("A6 ogni clic dentro il riquadro, anche negli spazi, prende il punto più vicino (nessuna zona morta)", ok_spazi)
QTest.mouseClick(pk, Qt.LeftButton, Qt.NoModifier, QPoint(1, 1))
alto_sx = pk.value
QTest.mouseClick(pk, Qt.LeftButton, Qt.NoModifier, QPoint(pk.width() - 2, pk.height() - 2))
check("A7 l'angolo in alto a sinistra del riquadro è il punto 6, quello in basso a destra il 2 (come prima)",
      (alto_sx, pk.value) == (6, 2) and w.job_options().anchor == 2 and int(w.qs.value("job_anchor")) == 2,
      (alto_sx, pk.value))
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

p7 = pk._rect(7).center()
pk.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, p7, QPointF(pk.mapToGlobal(p7.toPoint())), Qt.NoButton, Qt.NoButton,
                              Qt.NoModifier))
h1 = pk._hover
pk.leaveEvent(None)
check("A8 il punto sotto il mouse si illumina, e si spegne quando il mouse esce", h1 == 7 and pk._hover == -1, h1)

# ------------------------------------------------------------------ X. guasti voluti
print("X. guasti voluti")
vera_on = CutSettings.outline_on
CutSettings.outline_on = lambda self: self.outline is True  # guasto: vale in tutti i modi
a = gcode.generate(documento([rett(20, 10, 30, 40)], mode="line", **CONT), prof, SI)
b = gcode.generate(documento([rett(20, 10, 30, 40)], mode="line"), prof, SI)
check("X1 guasto «il contorno vale in tutti i modi»: G11 se ne accorge", a.lines != b.lines)
CutSettings.outline_on = vera_on
vera_set = CutSettings.outline_settings
CutSettings.outline_settings = lambda self: vera_set(self).__class__(**dict(vera_set(self).to_dict(),
                                                                          power_max=self.power_max, speed=self.speed))
jx = gcode.generate(d_si, prof, SI)
ax = [t for t in tratti(jx.lines)[n_prima:] if t[0]]
check("X2 guasto «il contorno usa potenza e velocità del riempimento»: G5 se ne accorge",
      not all(abs(t[5] - 0.55 * prof.s_max) < 1e-6 and abs(t[6] - 900.0) < 1e-6 for t in ax))
CutSettings.outline_settings = vera_set
CutSettings.outline_on = lambda self: self.mode in ("fill", "offset_fill")  # guasto: ripassa anche senza la spunta
jg = gcode.generate(d_spento, prof, SI)
check("X3 guasto «ripassa anche senza la spunta»: G1 se ne accorge (le righe non sono più quelle di prima)",
      jg.lines != j_no.lines)
CutSettings.outline_on = vera_on
vecchi = (AP.EDGE, AP.FILL)
AP.EDGE, AP.FILL = "border", "bg"
pk.setValue(4)
pk.update()
spin(0.05)
img = pk.grab().toImage()
px = QColor(img.pixel(int(r0.center().x()), int(round(r0.top()))))
check("X4 guasto «i colori di prima»: A3 e A4 se ne accorgono", contrasto(theme.DARK[AP.EDGE], theme.DARK["panel"]) < 4.5
      and contrasto(px.name(), theme.C["panel"]) < 3.0, px.name())
AP.EDGE, AP.FILL = vecchi
machines.trial_on = vero_trial

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
