# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.13 — rapporti del 7/12/2026.

A. Test materiali (proposte di MicheleM, FLC-20261206-1132-DD55):
   - «Altezza delle scritte»: numeri, titolo, spazi in proporzione; con 2,6 mm tutto come prima;
   - «Note»: una riga sotto il titolo, mai più larga della griglia; anche il titolo non esce più dalla griglia;
   - cornice con potenza, velocità e passate (prima: 100 %, 600 mm/min, una passata, fisse);
   - valori assurdi e griglie salvate con le versioni vecchie.
B. Finestra del test: controlli nuovi, valori che arrivano al lavoro, si ricordano, si spengono con le scritte.
C. ATEZR P20 Plus 20W nel catalogo (LASER-20261206-1753-7695).
D. Lucio: quale telecamera comprare; «dare i vari livelli» porta alla scheda dei colori (it/en/de).
E. Frasi nuove nelle cinque lingue.
X. Guasti messi apposta.
Uso: python tests/test_v2313_lotto_0712.py [classica|banco]
"""
import json
import math
import os
import re
import sys
import tempfile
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
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.core import material_test as mt  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

PROF = MachineProfile()
PROF.bed_x, PROF.bed_y = 400.0, 400.0
NUM = re.compile(r"([XYFS])(-?\d+(?:\.\d+)?)")


def moves(job):
    """[(x, y, F, S, g1)] dalle righe del G-code, coordinate del lavoro (G55 = piano)."""
    out, x, y, f, s = [], 0.0, 0.0, 0.0, 0.0
    for ln in job.lines:
        t = ln.split(";")[0].strip()
        if not t or t[0] not in "GXYS":
            continue
        g1 = t.startswith("G1") or (not t.startswith("G0") and out and out[-1][4] and ("X" in t or "Y" in t))
        for k, v in NUM.findall(t):
            v = float(v)
            if k == "X":
                x = v
            elif k == "Y":
                y = v
            elif k == "F":
                f = v
            else:
                s = v
        if "X" in t or "Y" in t:
            out.append((x, y, f, s, g1 or t.startswith("G1")))
    return out


def burn_box(job):
    b = job.bounds
    return (b.left(), b.top(), b.right(), b.bottom())


def spec(**kw):
    base = dict(x0=40.0, y0=40.0, cell=10.0, gap=3.0, rows=4, cols=5, title="Tiglio 3 mm")
    base.update(kw)
    return mt.TestSpec(**base)


print("A. Test materiali")
# A1 partenza: è il test di sempre
s0 = spec()
L0 = mt.layout(s0)
check("A1 di partenza scritte alte 2,6 mm, cornice 100 % / 600 mm/min / 1 passata, niente note",
      (s0.text_size, s0.border_power, s0.border_speed, s0.border_passes, s0.notes) == (2.6, 100.0, 600.0, 1, ""))
check("A2 con 2,6 mm gli spazi sono quelli di prima (etichette 8 mm, titolo 7 mm)",
      (L0.lab, L0.H) == (8.0, 8.0 + 4 * 13.0 - 3.0 + 7.0) and mt.text_scale(s0) == 1.0, (L0.lab, L0.H))
# A3 scritte più piccole: la griglia si stringe in proporzione, i quadrati restano gli stessi
for ts in (1.3, 2.0, 5.2):
    s = spec(text_size=ts)
    L = mt.layout(s)
    k = ts / 2.6
    ok = math.isclose(L.lab, 8.0 * k) and math.isclose(L.H, 8.0 * k + 4 * 13.0 - 3.0 + 7.0 * k) and \
        math.isclose(L.gx0 - L0.gx0, 8.0 * (k - 1.0)) and mt.cell_rect(s, L, 1, 2)[2] == 10.0
    check(f"A3 scritte di {ts} mm: spazio delle etichette {8 * k:.2f} mm, titolo {7 * k:.2f} mm, quadrati uguali", ok,
          (L.lab, L.H))
j_small, j_std = mt.build(spec(text_size=1.3, cell=5.0, gap=1.0), PROF), mt.build(spec(cell=5.0, gap=1.0), PROF)
bs, bd = burn_box(j_small), burn_box(j_std)
check("A4 con quadrati da 5 mm e scritte da 1,3 mm il test inciso è più piccolo di prima (meno materiale)",
      (bs[2] - bs[0]) < (bd[2] - bd[0]) - 2.0 and (bs[3] - bs[1]) < (bd[3] - bd[1]) - 2.0, (bs, bd))
# A5 l'inciso cambia in proporzione: i bordi dell'inciso, rispetto al riquadro calcolato, si spostano come k
# (con 2,6 mm: scritte delle potenze fino a 1,5 mm a sinistra dell'angolo, unità 4,2 mm sotto, titolo 1,2 mm sopra)
rif = None
fuori = []
for ts in (2.6, 1.3, 2.0, 4.0, 10.0):
    for notes in ("", "Fuoco 50 mm, aria accesa"):
        s = spec(text_size=ts, notes=notes)
        L = mt.layout(s)
        b = burn_box(mt.build(s, PROF))
        k = L.k
        marg = (s.x0 - b[0], b[2] - (s.x0 + L.W), s.y0 - b[1], b[3] - (s.y0 + L.H))
        if rif is None:
            rif = marg
        # a sinistra i numeri delle potenze non scendono sotto 1,2 mm: lì vale il margine di sempre
        if any(mv > r * k + 0.15 for mv, r in list(zip(marg, rif))[1:]) or marg[0] > max(rif[0] * k, 1.6):
            fuori.append((ts, notes[:4], [round(v, 2) for v in marg], [round(v * k, 2) for v in rif]))
check("A5 con ogni altezza e con le note i margini dell'inciso cambiano in proporzione (niente scritte fuori posto)",
      not fuori and max(rif) < 4.5, (fuori, rif))
# A6 note: una riga in più sotto il titolo, mai più larga della griglia
sn = spec(notes="Pioppo 3 mm, 7/12, aria accesa, fuoco a 50 mm, lente pulita")
Ln = mt.layout(sn)
jn, jt = mt.build(sn, PROF), mt.build(spec(), PROF)
bn = burn_box(jn)
check("A6 le note aggiungono 4,5 mm in alto e si incidono (più righe di G-code)",
      math.isclose(Ln.H - L0.H, 4.5) and len(jn.lines) > len(jt.lines) + 20, (Ln.H - L0.H, len(jn.lines), len(jt.lines)))
check("A7 note lunghe: rimpicciolite, non più larghe della griglia",
      bn[2] <= Ln.gx0 + sn.cols * Ln.pitch - sn.gap + 0.4, (bn, Ln.gx0 + sn.cols * Ln.pitch - sn.gap))
lungo = spec(title="Titolo lunghissimo che prima usciva di molto dalla griglia e dalla cornice del test", border=True)
Ll = mt.layout(lungo)
mvl = moves(mt.build(lungo, PROF))
cornice = [m for m in mvl if m[4] and m[3] == PROF.s_max and m[2] == 600.0]
scritte = [m for m in mvl if m[4] and m[3] == round(lungo.label_power / 100 * PROF.s_max)]
xr = max(x for x, *_ in cornice) if cornice else 0
check("A8 titolo che anche al minimo è più largo della griglia: la cornice si allarga e lo contiene (prima lo tagliava "
      "fuori)", cornice and max(x for x, *_ in scritte) < xr - 1.0 and xr > Ll.gx0 + lungo.cols * Ll.pitch,
      (xr, max(x for x, *_ in scritte)))
check("A9 senza scritte le note non si incidono e non cambiano lo spazio (come il titolo)",
      len(mt.build(spec(labels=False, notes="x y z"), PROF).lines) == len(mt.build(spec(labels=False), PROF).lines)
      and mt.layout(spec(labels=False, text_size=1.3)).H == mt.layout(spec(labels=False)).H + 0.0)


# A10–A13 cornice
def border_moves(s):
    """Tratti accesi alla potenza e velocità della cornice, che seguono il suo rettangolo."""
    mv = moves(mt.build(s, PROF))
    S = round(s.border_power / 100.0 * PROF.s_max)
    return [m for m in mv if m[4] and m[3] == S and math.isclose(m[2], s.border_speed)]


bm1 = border_moves(spec(border=True))
check("A10 cornice di partenza come prima: 100 %, 600 mm/min, un giro (4 lati)", len(bm1) == 4, bm1)
bm3 = border_moves(spec(border=True, border_power=55.0, border_speed=420.0, border_passes=3))
check("A11 cornice al 55 %, 420 mm/min, 3 passate: 12 lati con quella potenza e quella velocità", len(bm3) == 12,
      len(bm3))
check("A12 le passate rifanno lo stesso rettangolo",
      bm3[:4] == bm3[4:8] == bm3[8:12] and {(round(x, 3), round(y, 3)) for x, y, *_ in bm3[:4]} ==
      {(round(x, 3), round(y, 3)) for x, y, *_ in bm1})
check("A13 senza cornice le sue impostazioni non contano",
      mt.build(spec(border_passes=9, border_power=5), PROF).lines == mt.build(spec(), PROF).lines)
# A14 valori assurdi (impostazioni rovinate)
strani = [float("nan"), float("inf"), -3.0, 0.0, 1000.0, "x", None]
ok = all(1.2 / 2.6 - 1e-9 <= mt.text_scale(spec(text_size=v)) <= 10.0 / 2.6 + 1e-9 for v in strani)
ok2 = [mt.border_passes(spec(border_passes=v)) for v in (0, -2, 999, "x", None, 2.7)] == [1, 1, 50, 1, 1, 2]
check("A14 altezze e passate assurde tornano dentro i limiti (niente G-code rotto)", ok and ok2)
try:
    jj = mt.build(spec(text_size=float("nan"), notes="n", border=True, border_passes="x"), PROF)
    ok = all("nan" not in ln.lower() and "inf" not in ln.lower() for ln in jj.lines)
except Exception as ex:  # noqa: BLE001
    ok = False
check("A15 un test con valori assurdi si costruisce lo stesso e il G-code ha solo numeri", ok)
# A16 griglia salvata da una versione vecchia (senza i campi nuovi): si legge come prima
vecchia = {k: v for k, v in asdict(replace(spec(), content=None)).items()
           if k not in ("notes", "text_size", "border_passes")}
names = {f for f in mt.TestSpec.__dataclass_fields__}
sv = mt.TestSpec(**{k: v for k, v in vecchia.items() if k in names})
check("A16 griglia salvata da una versione vecchia: stessa disposizione di prima (la lettura della foto non cambia)",
      (mt.layout(sv).gx0, mt.layout(sv).gy0, mt.layout(sv).H) == (L0.gx0, L0.gy0, L0.H))
# A17 riferimenti per la foto: con scritte piccole i quadrati si leggono dove sono incisi
sm = spec(text_size=1.6, markers=True, notes="nota")
Lm = mt.layout(sm)
jm = mt.build(sm, PROF)
cells = [mt.cell_rect(sm, Lm, r, c) for r in range(sm.rows) for c in range(sm.cols)]
mv = [m for m in moves(jm) if m[4]]
dentro = 0
for x, y, lato in cells:
    if any(x - 0.2 <= px <= x + lato + 0.2 and y - 0.2 <= py <= y + lato + 0.2 for px, py, *_ in mv):
        dentro += 1
check("A17 con i riferimenti e scritte piccole ogni quadrato calcolato per la foto è davvero inciso lì",
      dentro == len(cells), (dentro, len(cells)))

print("B. Finestra del test")
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)
w = mw.MainWindow()
w.show()
app.processEvents()
d = w.material_test()
app.processEvents()
check("B1 la finestra ha Note, Altezza delle scritte e la riga della cornice",
      all(hasattr(d, a) for a in ("notes", "text_size", "border_power", "border_speed", "border_passes")))
check("B2 di partenza: 2,6 mm, cornice 100 % · 600 · 1, riga della cornice spenta finché non spunti la cornice",
      (d.text_size.value(), d.border_power.value(), d.border_speed.value(), d.border_passes.value()) ==
      (2.6, 100.0, 600.0, 1) and not d.border_power.isEnabled() and not d.border_passes.isEnabled())
d.border.setChecked(True)
d.notes.setText("  Pioppo, aria accesa  ")
d.text_size.setValue(1.8)
d.border_power.setValue(70.0)
d.border_speed.setValue(500.0)
d.border_passes.setValue(2)
app.processEvents()
s = d.spec()
check("B3 i valori della finestra arrivano al test",
      (s.notes, s.text_size, s.border, s.border_power, s.border_speed, s.border_passes) ==
      ("Pioppo, aria accesa", 1.8, True, 70.0, 500.0, 2) and d.border_passes.isEnabled(), s)
job = d.build()
check("B4 il lavoro della finestra ha la cornice con 2 passate", len(border_moves(s)) == 8 and job is not None)
d.labels.setChecked(False)
app.processEvents()
check("B5 togliendo le scritte si spengono anche note e altezza", not d.notes.isEnabled() and not d.text_size.isEnabled())
d.labels.setChecked(True)
d.close()
app.processEvents()
app.processEvents()
d2 = w.material_test()
check("B6 altezza e cornice si ricordano; le note no (sono di quel test)",
      (d2.text_size.value(), d2.border_power.value(), d2.border_speed.value(), d2.border_passes.value(),
       d2.notes.text()) == (1.8, 70.0, 500.0, 2, ""))
w.qs.setValue("material_test_text_size", "rovinato")
w.qs.setValue("material_test_border_passes", "nan")
d2.close()
app.processEvents()
d3 = w.material_test()
check("B7 impostazioni salvate rovinate: si torna ai valori di partenza", (d3.text_size.value(),
                                                                         d3.border_passes.value()) == (2.6, 1))
d3.close()
app.processEvents()

print("C. ATEZR P20 Plus 20W")
from freelasercut import machines  # noqa: E402
from freelasercut.grbl import optical_watts  # noqa: E402

AT = "ATEZR P20 Plus 20W"
cat = {c[0]: c for c in machines.CATALOG}
names = machines.catalog_names()
check("C1 nel catalogo, una volta sola, con i dati del produttore: 430 × 430 mm, 20 W, partenza 10000 mm/min",
      names.count(AT) == 1 and len(names) == len(set(names)) and cat[AT][1:6] == ("ATEZR", 430, 430, "20 W", 10000))
p = machines.preset_profile(AT)
check("C2 profilo pronto: area, velocità, punto 0,08 × 0,06, 20 W, aria M8/M9",
      (p.bed_x, p.bed_y, p.max_rate_x, p.spot_x_mm, p.spot_y_mm) == (430.0, 430.0, 10000.0, 0.08, 0.06)
      and optical_watts(p.optical_power) == 20.0 and (p.air_on, p.air_off) == ("M8", "M9"))
nota = machines.NOTES.get(AT, "")
check("C3 la nota dice da dove vengono i dati e che la velocità non è dichiarata; niente voce fra le fonti ufficiali",
      "comunicato del produttore" in nota and "non dichiara la velocità massima" in nota
      and "Leggi dalla macchina" in nota and AT not in machines.SOURCES)


def idn(info=(), area=("430.000", "430.000")):
    i = machines.identify(["Grbl 1.1h ['$' for help]"], list(info), {130: area[0], 131: area[1]})
    return i, " | ".join(t for _k, t in i.notes)


i, testi = idn()
check("C4 scheda senza marca con 430 × 430: proposto l'ATEZR, con l'avviso che è solo dall'area",
      i.model == AT and "solo dall'area di lavoro" in testi, (i.model, testi))
i, _t = idn(["[MSG:ATEZR P20 PLUS]"])
check("C5 scheda che dice «ATEZR»: marca e modello riconosciuti", (i.vendor, i.model) == ("ATEZR", AT))
i, _t = idn(area=("400.000", "400.000"))
check("C6 con 400 × 400 l'ATEZR non c'entra", i.model != AT and AT not in i.candidates)
sito = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
check("C7 il sito lo elenca", "<b>ATEZR</b><span>P20 Plus 20W</span>" in sito)

print("D. Lucio")
from freelasercut.lucio.motore import Lucio  # noqa: E402

DOMANDE = {
    "it": ("che telecameta consigli da acquistare e costi poco? Esiste qualche schema di collegamento?",
           "Come fare a dare i vari livelli ad una lavorazione"),
    "en": ("which webcam should I buy, is there a wiring diagram?", "how do I give different layers to a job"),
    "de": ("welche Webcam soll ich kaufen?", "wie gebe ich einem Auftrag verschiedene Ebenen"),
}
for lg, (q1, q2) in DOMANDE.items():
    lu = Lucio(lingua=lg)
    e1, s1 = lu.rispondi(q1)
    e2, s2 = lu.rispondi(q2)
    check(f"D1 [{lg}] le due domande del 6/12 hanno la risposta giusta",
          e1 == "risposta" and s1[0]["id"] == "telecamera_da_comprare" and e2 == "risposta" and s2[0]["id"] == "colori",
          (e1, [x["id"] for x in s1], e2, [x["id"] for x in s2]))
    e3, s3 = lu.rispondi({"it": "si accende la webcam del pc", "en": "the PC's webcam switches on by itself",
                          "de": "die Webcam des PCs schaltet sich ein"}[lg])
    check(f"D2 [{lg}] la scheda della webcam del PC resta quella giusta", s3 and s3[0]["id"] == "webcam_pc",
          (e3, [x["id"] for x in s3]))
from freelasercut.lucio import schede_it  # noqa: E402

sc = [x for x in schede_it.SCHEDE if x["id"] == "telecamera_da_comprare"][0]
sorgenti = ""
for dp, _dn, fn in os.walk(os.path.join(ROOT, "freelasercut")):
    for f in fn:
        if f.endswith(".py") and "lucio" not in dp:
            sorgenti += open(os.path.join(dp, f), encoding="utf-8").read()
check("D3 le scritte citate dalla scheda esistono nel programma",
      all(r[2:] in sorgenti for r in sc["refs"] if r.startswith("T:")), sc["refs"])

print("E. Lingue")
FRASI = ["Es. 7/12, aria accesa, fuoco a 50 mm",
         "Una riga incisa sotto il titolo: materiale, data, impostazioni particolari",
         "Altezza dei numeri: più piccola per i quadrati piccoli. Titolo, note e spazi cambiano in proporzione",
         "Altezza delle scritte", "Potenza della cornice", "Velocità della cornice",
         "Passate della cornice: aumentale per tagliare i materiali spessi", nota, "Note", "Cornice"]
mancano = []
for lg in ("en", "es", "fr", "pt", "de"):
    c = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lg + ".json"), encoding="utf-8"))
    for f in FRASI:
        t = c.get(f)
        if not t or t == f or t.count("{") != f.count("{"):
            mancano.append((lg, f[:30]))
check("E1 frasi nuove tradotte nelle cinque lingue", not mancano, mancano)

print("F. Guardia fiamme: la finestra dell'allarme si legge in tutti e due i temi (rapporto 4B3A)")
from freelasercut import theme  # noqa: E402
from freelasercut.ui import fire_ui  # noqa: E402


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrasto(foglio, chiaro):
    vero = theme.LIGHT_UI
    theme.LIGHT_UI = chiaro
    try:
        t = theme.css(foglio)
    finally:
        theme.LIGHT_UI = vero
    fondo = re.search(r"background:\s*(#[0-9A-Fa-f]{6})", t).group(1)
    testo = re.search(r"QLabel \{ color:\s*(#[0-9A-Fa-f]{6})", t).group(1)
    a, b = sorted((_lum(fondo), _lum(testo)), reverse=True)
    return (a + 0.05) / (b + 0.05)


cs, cc = contrasto(fire_ui.ALARM_CSS, False), contrasto(fire_ui.ALARM_CSS, True)
check("F1 allarme: contrasto testo/fondo almeno 4,5:1 nel tema scuro e nel chiaro", cs >= 4.5 and cc >= 4.5,
      (round(cs, 1), round(cc, 1)))
src = open(os.path.join(ROOT, "freelasercut", "ui", "fire_ui.py"), encoding="utf-8").read()
check("F2 la finestra usa quel foglio di stile", "css(ALARM_CSS)" in src)

print("X. Guasti messi apposta")
vecchio = "QMessageBox { background:#3A1418; } QLabel { color:#FFD7DA; font-size:14px; }"
check("X5 colori di prima: F1 vede che nel tema chiaro non si legge", contrasto(vecchio, True) < 2.0,
      round(contrasto(vecchio, True), 2))
vero_scale = mt.text_scale
mt.text_scale = lambda s: 1.0
try:
    L = mt.layout(spec(text_size=1.3))
    guasto = math.isclose(L.lab, 8.0 * 1.3 / 2.6)
finally:
    mt.text_scale = vero_scale
check("X1 altezza ignorata: A3 se ne accorge", not guasto)
vero_bp = mt.border_passes
mt.border_passes = lambda s: 1
try:
    n = len(border_moves(spec(border=True, border_power=55.0, border_speed=420.0, border_passes=3)))
finally:
    mt.border_passes = vero_bp
check("X2 passate della cornice ignorate: A11 se ne accorge", n != 12, n)
vero = machines.CATALOG
machines.CATALOG = type(vero)(c for c in vero if c[0] != AT)
try:
    i, _t = idn()
finally:
    machines.CATALOG = vero
check("X3 modello tolto dal catalogo: C4 se ne accorge", i.model != AT, i.model)
vecchie = [x for x in schede_it.SCHEDE if x["id"] == "colori"][0]["domande"]
tolte = [q for q in vecchie if "livell" not in q or "dare" not in q]
lu = Lucio(lingua="it")
for x in lu.a.schede:
    if x["id"] == "colori":
        x["domande"] = tolte
from freelasercut.lucio.motore import Indice  # noqa: E402

lu.a = Indice(lu.a.schede, lu.L)
e, s_ = lu.rispondi(DOMANDE["it"][1])
check("X4 senza le domande nuove la domanda del 6/12 non trova più la scheda dei colori da sola (D1 serve)",
      not (e == "risposta" and s_ and s_[0]["id"] == "colori"), (e, [x["id"] for x in s_]))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
