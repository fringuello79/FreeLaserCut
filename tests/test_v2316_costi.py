# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.16 — Costi e preventivo del lavoro (richiesta di universalecinema-boop, issue #38; riesame,
punto E). Modello del dato e formule: in testa a `freelasercut/costi.py`.

A. Calcoli: casi scritti a mano con il risultato atteso al centesimo; 500 casi a caso contro un conto indipendente
   scritto qui; invarianti (totale = pezzo × quantità, IVA sul netto, guadagno = netto − costo).
B. Tempi: uguali all'anteprima (stessa funzione) su lavori veri; laser acceso dalla stima riga per riga rifatta da capo.
C. Pause di raffreddamento: stessa regola dell'invio, contro una simulazione passo passo.
D. Archivio locale: salva e rilegge, file rovinato, copia di riserva, valori senza senso, troppi materiali.
E. Progetto: chiave `preventivo` salvata solo se diversa da quella di serie, riletta e ripulita; progetto vecchio;
   la Galleria non la pubblica.
F. Riservatezza (riesame E.1): nessun valore dei costi nel rapporto per l'assistenza né nel profilo esportato.
G. Finestra: menu, campi, risultato, progetto «da salvare» ma non in Annulla, note, CSV, copia, tabella, G-code
   invariato, cambio di progetto con la finestra aperta.
X. Guasti messi apposta.
Uso: python tests/test_v2316_costi.py [classica|banco]
"""
import json
import math
import os
import random
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtGui import QGuiApplication, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import costi, gcode_preview, raffreddamento  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def eq(a, b, tol=0.005):
    return abs(float(a) - float(b)) <= tol


# ============================================================ A. calcoli
T0 = {"tempo": 1800.0, "acceso": 1200.0, "w": 100.0, "h": 50.0, "pause_s": 0.0}
M0 = {"costo_orario": 6, "watt_presa": 500, "sorgente_prezzo": 300, "sorgente_ore": 3000}
G0 = {"prezzo_kwh": 0.30, "tariffa_h": 20, "ricarico": 50, "iva": 22, "arrotonda": 0, "valuta": "€"}
P0 = {"quantita": 10, "pezzi_lavoro": 4, "prezzo_materiale": 20, "unita": "m2", "superficie": "lavoro",
      "margine_mm": 5, "sfrido": 10, "preparazione_min": 30, "rifinitura_min": 2, "extra": 0.5, "sconto": 0}


def caso(dp=None, dm=None, dg=None, dt=None, q=None):
    return costi.calcola(dict(P0, **(dp or {})), dict(M0, **(dm or {})), dict(G0, **(dg or {})),
                         dict(T0, **(dt or {})), q)


# Caso base fatto a mano: n = ceil(10/4) = 3 lavori
#   macchina 6 €/h × 0,5 h × 3 = 9,00 · energia 0,5 kW × 0,5 h × 0,30 × 3 = 0,225 · sorgente 0,10 €/h × 1/3 h × 3 = 0,10
#   superficie (100+10) × (50+10) mm = 0,0066 m² · materiale 20 × 0,0066 × 1,1 × 3 = 0,4356
#   lavoro 20 × (0,5 + 2/60 × 10) = 16,6667 · extra 0,5 × 10 = 5 · costo 31,4273
#   pezzo 31,4273/10 × 1,5 = 4,71409 → 4,71 · netto 47,10 · IVA 10,36 · totale 57,46 · guadagno 15,67
r = caso()
check("A1 caso base: lavori 3", r["lavori"] == 3, r["lavori"])
check("A1 caso base: voci al centesimo (9,00 · 0,23 · 0,10 · 0,44 · 16,67 · 5,00)",
      all(eq(r["voci"][k], v) for k, v in (("macchina", 9.0), ("energia", 0.225), ("sorgente", 0.10),
                                           ("materiale", 0.4356), ("lavoro", 16.6667), ("extra", 5.0))), r["voci"])
check("A1 caso base: superficie 0,0066 m²", eq(r["area_m2"], 0.0066, 1e-9), r["area_m2"])
check("A1 caso base: costo 31,43, pezzo 4,71, netto 47,10, IVA 10,36, totale 57,46, guadagno 15,67",
      eq(r["costo"], 31.4273) and r["pezzo"] == 4.71 and r["netto"] == 47.10 and r["iva"] == 10.36
      and r["totale"] == 57.46 and eq(r["guadagno"], 15.6727), r)
check("A2 sconto 100%: prezzo 0, guadagno −31,43", caso({"sconto": 100})["pezzo"] == 0.0
      and eq(caso({"sconto": 100})["guadagno"], -31.4273))
check("A3 arrotondamento a 0,50 per eccesso: 4,71 → 5,00, netto 50,00",
      caso(dg={"arrotonda": 0.5})["pezzo"] == 5.0 and caso(dg={"arrotonda": 0.5})["netto"] == 50.0)
check("A4 arrotondamento a 0,10: 4,71 → 4,80", caso(dg={"arrotonda": 0.1})["pezzo"] == 4.8)
check("A5 arrotondamento a 1: 4,71 → 5", caso(dg={"arrotonda": 1})["pezzo"] == 5.0)
check("A5b prezzo già sul passo non sale: 5,00 con passo 0,50 resta 5,00",
      costi.arrotonda(5.0, 0.5) == 5.0 and costi.arrotonda(4.8, 0.1) == 4.8 and costi.arrotonda(0.3, 0.1) == 0.3)
check("A6 materiale al foglio: 12 € × 3 lavori = 36, lo sfrido non conta",
      eq(caso({"unita": "foglio", "prezzo_materiale": 12})["voci"]["materiale"], 36.0)
      and eq(caso({"unita": "foglio", "prezzo_materiale": 12, "sfrido": 300})["voci"]["materiale"], 36.0))
check("A7 superficie scritta a mano 0,05 m²: materiale 20 × 0,05 × 1,1 × 3 = 3,30",
      eq(caso({"superficie": "mano", "area_m2": 0.05})["voci"]["materiale"], 3.30))
check("A7b margine 0: superficie 100 × 50 = 0,005 m²", eq(caso({"margine_mm": 0})["area_m2"], 0.005, 1e-12))
check("A8 ore di vita 0: usura della sorgente 0", caso(dm={"sorgente_ore": 0})["voci"]["sorgente"] == 0.0)
check("A9 laser acceso non noto: si usa il tempo intero (per eccesso) 0,10 × 0,5 × 3 = 0,15",
      eq(caso(dt={"acceso": None})["voci"]["sorgente"], 0.15))
check("A10 pause di raffreddamento nella macchina (6 × 40 min × 3 = 12,00), non nell'energia",
      eq(caso(dt={"pause_s": 600})["voci"]["macchina"], 12.0) and eq(caso(dt={"pause_s": 600})["voci"]["energia"], 0.225))
check("A11 lavori per la quantità: 1→1, 4→1, 5→2, 8→2, 9→3 (con 4 pezzi a lavoro)",
      [caso(q=k)["lavori"] for k in (1, 4, 5, 8, 9)] == [1, 1, 2, 2, 3])
check("A12 IVA 0: totale = netto", caso(dg={"iva": 0})["totale"] == caso(dg={"iva": 0})["netto"])
r = costi.calcola({"quantita": 1, "extra": 1.005}, {}, {}, {})
check("A13 mezzo centesimo per eccesso (1,005 → 1,01; il round di Python darebbe 1,00)", r["pezzo"] == 1.01, r["pezzo"])
r = costi.calcola({"quantita": "abc", "prezzo_materiale": float("nan"), "sfrido": -5, "sconto": 1e9,
                   "pezzi_lavoro": 0, "unita": "boh", "superficie": None}, {"costo_orario": float("inf")},
                  {"iva": "22", "arrotonda": 0.33, "valuta": "  "}, {"tempo": -5, "acceso": 1e12})
check("A14 ingressi rovinati riportati nei limiti, nessun errore",
      r["quantita"] == 1 and r["lavori"] == 1 and r["voci"]["materiale"] == 0 and r["pezzo"] == 0
      and r["valuta"] == "€" and r["iva_pct"] == 22.0 and r["tempo"] == 0, r)
check("A15 arrotondamento rovinato: il passo più vicino fra quelli ammessi",
      costi.pulisci_generali({"arrotonda": 0.33})["arrotonda"] == 0.5)
check("A16 quantità nella tabella: 1, 5, 10, 25, 50 più quella del preventivo, senza doppioni",
      [x["quantita"] for x in costi.scala(dict(P0, quantita=7), M0, G0, T0)] == [1, 5, 7, 10, 25, 50]
      and [x["quantita"] for x in costi.scala(P0, M0, G0, T0)] == [1, 5, 10, 25, 50])
check("A17 soldi: «1.234,50 €» in italiano, «€1,234.50» in inglese, negativo con il meno",
      costi.soldi(1234.5, "€", "it") == "1.234,50 €" and costi.soldi(1234.5, "€", "en") == "€1,234.50"
      and costi.soldi(-3, "€", "de") == "-3,00 €")


def indipendente(p, m, g, t, q):
    """Lo stesso conto scritto un'altra volta, voce per voce dal testo della proposta."""
    lavori = -(-q // p["pezzi_lavoro"])
    acc = t["tempo"] if t["acceso"] is None else min(t["acceso"], t["tempo"])
    voci = [m["costo_orario"] * (t["tempo"] + t["pause_s"]) / 3600 * lavori,
            m["watt_presa"] * t["tempo"] / 3.6e6 * g["prezzo_kwh"] * lavori,
            (m["sorgente_prezzo"] * acc / 3600 / m["sorgente_ore"] * lavori) if m["sorgente_ore"] else 0.0]
    if p["unita"] == "foglio":
        voci.append(p["prezzo_materiale"] * lavori)
    else:
        a = p["area_m2"] if p["superficie"] == "mano" else \
            (t["w"] + 2 * p["margine_mm"]) * (t["h"] + 2 * p["margine_mm"]) / 1e6
        voci.append(p["prezzo_materiale"] * a * (100 + p["sfrido"]) / 100 * lavori)
    voci.append(g["tariffa_h"] / 60 * (p["preparazione_min"] + p["rifinitura_min"] * q))
    voci.append(p["extra"] * q)
    costo = sum(voci)
    grezzo = costo * (100 + g["ricarico"]) * (100 - p["sconto"]) / 10000 / q
    passo = g["arrotonda"]
    pezzo = math.ceil(round(grezzo / passo, 6)) * passo if passo else math.floor(grezzo * 100 + 0.5 + 1e-7) / 100
    return costo, round(pezzo, 2), round(pezzo * q, 2)


rnd = random.Random(2316)
male = []
for i in range(500):
    p = {"quantita": rnd.choice([1, 2, 3, 7, 10, 25, 99]), "pezzi_lavoro": rnd.choice([1, 2, 4, 6]),
         "prezzo_materiale": round(rnd.uniform(0, 80), 2), "unita": rnd.choice(costi.UNITA),
         "superficie": rnd.choice(costi.SUPERFICI), "margine_mm": rnd.choice([0, 5, 12.5]),
         "area_m2": round(rnd.uniform(0, 0.5), 4), "sfrido": rnd.choice([0, 10, 35]),
         "preparazione_min": rnd.choice([0, 15, 90]), "rifinitura_min": rnd.choice([0, 1.5, 4]),
         "extra": round(rnd.uniform(0, 3), 2), "sconto": rnd.choice([0, 5, 20])}
    m = {"costo_orario": round(rnd.uniform(0, 15), 2), "watt_presa": rnd.choice([0, 80, 450, 1200]),
         "sorgente_prezzo": rnd.choice([0, 150, 900]), "sorgente_ore": rnd.choice([0, 1500, 8000])}
    g = {"prezzo_kwh": rnd.choice([0, 0.25, 0.41]), "tariffa_h": rnd.choice([0, 18, 35]),
         "ricarico": rnd.choice([0, 30, 100, 250]), "iva": rnd.choice([0, 10, 22]),
         "arrotonda": rnd.choice(costi.PASSI), "valuta": "€"}
    t = {"tempo": rnd.uniform(0, 20000), "acceso": rnd.choice([None, rnd.uniform(0, 25000)]),
         "w": rnd.uniform(0, 400), "h": rnd.uniform(0, 400), "pause_s": rnd.choice([0, 600, 3000])}
    r = costi.calcola(p, m, g, t)
    c, pz, net = indipendente(costi.pulisci_preventivo(p), m, g, t, p["quantita"])
    ok = (eq(r["costo"], c, 1e-6) and r["pezzo"] == pz and r["netto"] == net
          and r["netto"] == round(r["pezzo"] * r["quantita"], 2) and r["iva"] == round(r["netto"] * g["iva"] / 100, 2)
          and eq(r["guadagno"], r["netto"] - r["costo"], 1e-9) and r["totale"] == round(r["netto"] + r["iva"], 2)
          and all(v >= 0 for v in r["voci"].values()))
    if not ok:
        male.append((i, r["costo"], c, r["pezzo"], pz))
check("A18 500 casi a caso uguali al conto indipendente, con le invarianti", not male, male[:3])

# ============================================================ C. pause di raffreddamento
IMP = {"every_s": 1800.0, "for_s": 600.0}


def passo_passo(tempo, imp):
    """Come l'invio: scadenza ogni every_s di lavoro, pausa se al lavoro mancano almeno SKIP_LAST_S."""
    n, scad = 0, imp["every_s"]
    while scad <= tempo:
        if tempo - scad >= raffreddamento.SKIP_LAST_S:
            n += 1
        scad += imp["every_s"]
    return n


male = [s for s in (0, 119, 120, 1799, 1800, 1919, 1920, 1921, 3600, 3720, 3719, 7200, 36000, 1e6)
        if costi.pause(s, IMP) != (passo_passo(s, IMP), passo_passo(s, IMP) * 600.0)]
for _ in range(300):
    s, imp = rnd.uniform(0, 50000), {"every_s": rnd.choice([60, 600, 1800, 7200]), "for_s": rnd.choice([60, 600])}
    if costi.pause(s, imp) != (passo_passo(s, imp), passo_passo(s, imp) * imp["for_s"]):
        male.append(s)
check("C1 numero di pause uguale alla regola dell'invio (casi al limite e 300 a caso)", not male, male[:5])
check("C2 pause spente: nessuna", costi.pause(36000, None) == (0, 0.0))
check("C3 un'ora con pause ogni 30 min per 10: una sola (all'ora la pausa si salta)",
      costi.pause(3600, IMP) == (1, 600.0))

# ============================================================ D. archivio locale
D = tempfile.mkdtemp()
a = costi.Archivio(D)
check("D1 archivio nuovo vuoto, valori di serie", a.macchina("x") == costi.pulisci_macchina({}) and a.generali["valuta"]
      == "€" and not os.path.exists(os.path.join(D, costi.FILE)))
a.set_macchina("Longer_B1", {"costo_orario": 2.5, "watt_presa": 180, "sorgente_prezzo": 400, "sorgente_ore": 10000})
a.set_generali({"prezzo_kwh": 0.28, "tariffa_h": 25, "ricarico": 60, "iva": 22, "arrotonda": 0.5, "valuta": "CHF"})
a.ricorda_materiale("Compensato 3 mm", 18.5, "m2")
a.ricorda_materiale("Ardesia 20x20", 4.2, "foglio")
b = costi.Archivio(D)
check("D2 salvato e riletto uguale", b.macchina("Longer_B1") == a.macchina("Longer_B1") and b.generali == a.generali
      and b.materiali == a.materiali and b.nomi_materiali() == ["Ardesia 20x20", "Compensato 3 mm"])
check("D3 macchine diverse non si mescolano", b.macchina("K40") == costi.pulisci_macchina({}))
with open(os.path.join(D, costi.FILE), "w", encoding="utf-8") as fh:
    fh.write("{rovinato")
c = costi.Archivio(D)
check("D4 file rovinato: si riparte dalla copia di riserva, quello rovinato resta da parte",
      c.nota == "riserva" and c.generali["valuta"] == "CHF"
      and any(".rovinato-" in f for f in os.listdir(D)), (c.nota, os.listdir(D)))
D2 = tempfile.mkdtemp()
with open(os.path.join(D2, costi.FILE), "w", encoding="utf-8") as fh:
    json.dump({"macchine": {"m": {"costo_orario": "x", "watt_presa": -3, "sorgente_ore": 1e99}}, "generali": [],
               "materiali": {"": {"prezzo": 3}, "  Legno   rosso ": {"prezzo": "nan", "unita": "kg"}}}, fh)
c = costi.Archivio(D2)
check("D5 valori senza senso ripuliti (testo, negativi, enormi, nomi vuoti, unità sconosciute)",
      c.macchina("m") == {"costo_orario": 0.0, "watt_presa": 0.0, "sorgente_prezzo": 0.0, "sorgente_ore": 100000.0,
                          "watt_auto": True}  # 0.23.17: watt a 0 = da stimare
      and c.generali == costi.pulisci_generali({}) and c.materiali == {"Legno rosso": {"prezzo": 0.0, "unita": "m2"}},
      (c.macchine, c.materiali))
for i in range(costi.MAX_MATERIALI + 20):
    c.ricorda_materiale(f"mat {i}", i, "m2")
check("D6 al massimo 300 materiali: escono i più vecchi", len(c.materiali) == costi.MAX_MATERIALI
      and "mat 0" not in c.materiali and f"mat {costi.MAX_MATERIALI + 19}" in c.materiali)
D3 = os.path.join(tempfile.mkdtemp(), "file-non-cartella")
open(D3, "w").close()
c = costi.Archivio(D3)
check("D7 cartella che non si può scrivere: nessun errore, solo la nota", c.set_generali({"iva": 4}) is False
      and c.errore != "")

# ============================================================ E. progetto
from freelasercut.core.document import Document, RectShape  # noqa: E402

doc = Document()
doc.add(RectShape(10, 10))
p1 = os.path.join(_T, "senza.flc")
doc.save(p1)
with zipfile.ZipFile(p1) as z:
    meta = json.loads(z.read("project.json"))
check("E1 preventivo di serie: nessuna chiave nel file (i progetti restano come prima)", "preventivo" not in meta)
doc.preventivo = dict(P0, materiale="Pioppo 4 mm")
p2 = os.path.join(_T, "con.flc")
doc.save(p2)
with zipfile.ZipFile(p2) as z:
    meta = json.loads(z.read("project.json"))
d2 = Document.load(p2)
check("E2 preventivo salvato e riletto", meta.get("preventivo") == costi.pulisci_preventivo(doc.preventivo)
      and d2.preventivo == costi.pulisci_preventivo(doc.preventivo), meta.get("preventivo"))
check("E3 progetto vecchio senza chiave: preventivo vuoto", Document.load(p1).preventivo == {})
meta["preventivo"] = {"quantita": -4, "sfrido": "molto", "materiale": "x" * 500, "unita": 3}
with zipfile.ZipFile(p2, "w") as z:
    z.writestr("project.json", json.dumps(meta))
d3 = Document.load(p2)
check("E4 preventivo rovinato in un file: ripulito", d3.preventivo["quantita"] == 1 and d3.preventivo["sfrido"] == 0.0
      and len(d3.preventivo["materiale"]) == costi.MAX_NOME and d3.preventivo["unita"] == "m2")
meta["preventivo"] = "testo"
with zipfile.ZipFile(p2, "w") as z:
    z.writestr("project.json", json.dumps(meta))
check("E5 preventivo che non è un dizionario: ignorato", Document.load(p2).preventivo == {})
from freelasercut import galleria  # noqa: E402

doc.preventivo = dict(P0, materiale="Legno segreto", prezzo_materiale=991.37)
doc.notes = "prezzo 991.37"
dati, meta_g, _impronta = galleria.progetto_ripulito(doc, "prova")
with zipfile.ZipFile(__import__("io").BytesIO(dati)) as z:
    pubblicato = z.read("project.json").decode("utf-8")
check("E6 la Galleria non pubblica il preventivo (provato sul file che partirebbe, come le note)",
      "preventivo" not in meta_g and "991.37" not in pubblicato and "Legno segreto" not in pubblicato
      and doc.preventivo["prezzo_materiale"] == 991.37, pubblicato[:200])

# ============================================================ G. finestra (prima di F: serve il programma aperto)
_exec = QMessageBox.exec
QMessageBox.exec = lambda self: QMessageBox.Ok
from freelasercut.ui import costi_ui, main_window  # noqa: E402


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
ed = w.editor
ra = RectShape(40, 20)
ra.layer = 1
ra.tf = QTransform.fromTranslate(30, 60)
rb = RectShape(20, 20)
rb.layer = 7
rb.tf = QTransform.fromTranslate(90, 60)
ed.add([ra, rb])
c1 = ed.doc.layer(1)
c1.mode, c1.speed, c1.power_max, c1.passes = "fill", 3000, 30, 1
c7 = ed.doc.layer(7)
c7.mode, c7.speed, c7.power_max, c7.passes = "line", 600, 80, 2
ed.changed.emit()
spin(0.2)

# ---- B. tempi uguali all'anteprima
job = w.build_job(show=False)
lines_prima = list(job.lines)
t = costi.tempi(job)
pv = gcode_preview.parse(job.lines, profile=w.profile)
import numpy as np  # noqa: E402

acceso = float(np.asarray(pv.seg_times)[np.asarray(pv.segs)[:, 5] > 0].sum())
check("B1 tempo = quello dell'anteprima (stessa funzione)", t["tempo"] == job.seconds and t["tempo"] > 0, t)
check("B2 laser acceso = stima riga per riga rifatta da capo (entro 1 s) e minore del tempo",
      abs(t["acceso"] - acceso) < 1.0 and 0 < t["acceso"] < t["tempo"], (t["acceso"], acceso))
check("B3 rettangolo del lavoro dal lavoro preparato (≥ disegno: 80 × 20 mm)",
      t["w"] >= 79.9 and t["h"] >= 19.9, (t["w"], t["h"]))
check("B4 nessun lavoro: tutto a zero, laser acceso non noto", costi.tempi(None) == {"tempo": 0.0, "acceso": None,
                                                                                  "w": 0.0, "h": 0.0})

act = [a for a in w.laser_menu_actions() if a.text() == i18n.tr("Costi e preventivo del lavoro…")]
grp = w.m_laser_groups.get(i18n.tr("Ore, costi e manutenzione"))
check("G1 voce nel menu Laser → Ore, costi e manutenzione, prima delle ore",
      len(act) == 1 and grp is not None and [a.text() for a in grp.actions()][:2]
      == [i18n.tr("Costi e preventivo del lavoro…"), i18n.tr("Ore di lavoro e manutenzione…")])
# G0 (riesame 3, 5a): «Posizione attuale» con il laser scollegato: nessuna finestra, tempo vero, lavoro di prima intatto
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("current"))
spin(0.2)
avvisi = []
_info = QMessageBox.information
QMessageBox.information = staticmethod(lambda *a, **k: (avvisi.append(a[1:3]), QMessageBox.Ok)[1])
job_prima = w.job
d0 = costi_ui.apri(w)
spin(0.3)
check("G0 partenza dalla testa e laser scollegato: nessun avviso, tempo uguale a quello dal piano, il lavoro della "
      "finestra principale non cambia", not avvisi and eq(d0.t["tempo"], job.seconds, 1e-6) and w.job is job_prima,
      (avvisi, d0.t["tempo"], job.seconds))
d0.close()
spin(0.2)
_prep = costi_ui.CostiDialog._prepara
costi_ui.CostiDialog._prepara = lambda self: self.win.build_job(show=False)  # la strada di prima
avvisi.clear()
d0 = costi_ui.apri(w)
spin(0.3)
check("X guasto «tempo preparato come prima, con build_job»: G0 se ne accorge", bool(avvisi) or d0.t["tempo"] == 0)
d0.close()
spin(0.2)
costi_ui.CostiDialog._prepara = _prep
QMessageBox.information = _info
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
spin(0.2)
undo_prima = len(ed.undo_stack)
ed.dirty = False
act[0].trigger()
spin(0.3)
dlg = w._costi_dlg
check("G2 la finestra si apre, non bloccante, e un secondo clic la riporta davanti", dlg is not None
      and not dlg.isModal() and (act[0].trigger(), spin(0.1), w._costi_dlg is dlg)[-1])
check("G3 aprirla non cambia il progetto (non lo segna da salvare)", ed.dirty is False and ed.doc.preventivo == {})
check("G4 tempo della finestra = anteprima", eq(dlg.t["tempo"], job.seconds, 1e-6), (dlg.t, job.seconds))
dlg.q.setValue(10)
dlg.pl.setValue(4)
for parziale in ("Com", "Compens"):  # riesame 3, 3a: si scrive con delle pause
    dlg.mat.setEditText(parziale)
    spin(0.9)
dlg.mat.setEditText("Compensato 3 mm")
dlg.prezzo.setValue(20)
dlg.sfrido.setValue(10)
dlg.prep.setValue(30)
dlg.rif.setValue(2)
dlg.extra.setValue(0.5)
dlg.ricarico.setValue(50)
dlg.b_piu.setChecked(True)
dlg.orario.setValue(6)
dlg.watt.setValue(500)
dlg.s_prezzo.setValue(300)
dlg.s_ore.setValue(3000)
dlg.kwh.setValue(0.3)
dlg.tariffa.setValue(20)
dlg.iva.setValue(22)
spin(0.1)
atteso = costi.calcola(dict(P0, materiale="Compensato 3 mm"), M0, G0, dlg.t)
check("G5 risultato della finestra = calcolo con gli stessi valori", dlg.ris["pezzo"] == atteso["pezzo"]
      and dlg.ris["netto"] == atteso["netto"] and costi.soldi(atteso["pezzo"], "€", "it") in dlg.l_pezzo.text(),
      (dlg.ris["pezzo"], atteso["pezzo"], dlg.l_pezzo.text()))
check("G6 progetto «da salvare», preventivo nel progetto, Annulla non cambia",
      ed.dirty is True and ed.doc.preventivo["quantita"] == 10 and len(ed.undo_stack) == undo_prima)
check("G7 tabella delle quantità con «Più dettagli»: 5 righe", dlg.tab.rowCount() == 5
      and dlg.tab.item(2, 0).text() == "10")
check("G8 IVA mostrata", "IVA" in dlg.l_ordine.text())
dlg.salva_archivio()
arch = costi.Archivio(os.path.join(_T, "FreeLaserCut"))
key = dlg.key
check("G9b nessun nome scritto a metà fra i materiali ricordati", "Com" not in arch.materiali
      and "Compens" not in arch.materiali, arch.nomi_materiali())
check("G9 costi della macchina e generali nell'archivio locale, materiale ricordato",
      arch.macchina(key)["costo_orario"] == 6 and arch.generali["tariffa_h"] == 20
      and arch.materiale("Compensato 3 mm") == {"prezzo": 20.0, "unita": "m2"}, (key, arch.macchine))
check("G10 nessun campo dei costi nel profilo della macchina",
      not any(k in vars(w.profile) for k in list(costi.MACCHINA) + list(costi.GENERALI)))
dlg.mat.setEditText("")
dlg.prezzo.setValue(0)
dlg.mat.setEditText("Compensato 3 mm")
spin(0.05)
check("G11 scegliendo un materiale già usato torna il suo prezzo", dlg.prezzo.value() == 20.0)
dlg.sconto.setValue(100)
spin(0.05)
check("G12 guadagno negativo in rosso", "d9534f" in dlg.l_guadagno.styleSheet())
dlg.sconto.setValue(0)
note_prima = ed.doc.notes
check("G13 «Salva nelle note del progetto»: in fondo alle note, con la data", dlg.nelle_note()
      and ed.doc.notes.startswith(note_prima) and time.strftime("%d/%m/%Y") in ed.doc.notes
      and "Preventivo" in ed.doc.notes)
csvp = os.path.join(_T, "prev.csv")
dlg.salva_csv(csvp)
with open(csvp, encoding="utf-8-sig") as fh:
    righe = [r.split(";") for r in fh.read().strip().splitlines()]
d = {r[0]: r[1] for r in righe[1:]}
check("G14 CSV riletto: voci, totale e prezzo per pezzo come nella finestra",
      eq(float(d["totale"]), dlg.ris["totale"]) and eq(float(d["prezzo per pezzo"]), dlg.ris["pezzo"])
      and len(righe) == 1 + len(costi.VOCI) + 7, righe)
dlg.copia()
check("G15 «Copia»: il testo negli appunti", QGuiApplication.clipboard().text() == dlg.testo())
job2 = w.build_job(show=False)
check("G16 G-code identico prima e dopo (la finestra guarda soltanto)", list(job2.lines) == lines_prima)
w.profile.cool_on, w.profile.cool_every_min, w.profile.cool_for_min = True, 1, 1
dlg.ricalcola_tempo()
n_p, s_p = costi.pause(dlg.t["tempo"], raffreddamento.settings(w.profile))
check("G17 pause di raffreddamento contate nel tempo della macchina e scritte nella riga dei tempi",
      dlg.pause_n == n_p and n_p >= 1 and "pause di raffreddamento" in dlg.tempi.text(), (n_p, dlg.tempi.text()))
w.profile.cool_on = False
dlg.ricalcola_tempo()
# progetto nuovo con la finestra aperta: i campi tornano quelli del progetto nuovo
from freelasercut.core.document import Document as _D  # noqa: E402

vecchio = ed.doc
ed.set_document(_D())
spin(1.3)
check("G18 altro progetto aperto: la finestra rilegge il suo preventivo (vuoto)", dlg._doc is ed.doc
      and dlg.q.value() == 1 and vecchio.preventivo["quantita"] == 10, (dlg.q.value(),))
# G19: consuntivo con un lavoro vero sul simulatore (il simulatore di solito non conta: qui lo si accende)
from freelasercut.grbl import SIM_PORT  # noqa: E402

ed.set_document(vecchio)
spin(1.3)


def _exec_avvia(self):
    self._auto = next((b for b in self.buttons() if b.text() == i18n.tr("Avvia")), (self.buttons() or [None])[0])
    return 0


QMessageBox.exec = _exec_avvia
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
ctl = w.ctl
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
fine = time.time() + 30
while time.time() < fine and not (ctl.connected and ctl.last_status.get("state") == "Idle"):
    spin(0.05)
ctl.sim.speedup = 20
ctl.home()
fine = time.time() + 30
while time.time() < fine and not (ctl.homed and ctl.last_status.get("state") == "Idle"):
    spin(0.05)
w.laser.verify_first.setChecked(False)
w.ore.conta_sim = True
ore_prima = w.ore.store.conti(w.ore.chiave(), "tot")["lavori"]
finiti = []
ctl.job_finished.connect(lambda ok, msg: finiti.append(ok))
w.start_job()
fine = time.time() + 120
durante = None
while time.time() < fine and not finiti:
    spin(0.05)
    if durante is None and ctl.job_active:
        job_in_corso = w.job
        dlg.ricalcola_tempo()  # riesame 3, 5b: durante un lavoro non si prepara niente
        durante = (w.job is job_in_corso, "Lavoro in corso" in dlg.avviso.text(),
                   eq(dlg.t["tempo"], getattr(job_in_corso, "seconds", -1), 1e-6))
check("G18b durante un lavoro la finestra non prepara un lavoro nuovo: usa quello in corso e lo dice",
      durante == (True, True, True), durante)
spin(0.3)
u = w.ore.ultimo
check("G19 lavoro finito: le ore contate come prima e il tempo vero ricordato per il consuntivo",
      finiti == [True] and w.ore.store.conti(w.ore.chiave(), "tot")["lavori"] == ore_prima + 1
      and u is not None and u["key"] == dlg.key and u["tempo"] > 0, (finiti, u))
dlg.ricalcola_tempo()
check("G20 la finestra mostra l'ultimo lavoro vero e il prezzo con quel tempo",
      "Ultimo lavoro finito su questa macchina" in dlg.l_ultimo.text(), (dlg.l_ultimo.text(), u, dlg.righe, dlg.t))
# riesame 3, 2b: cambiato il disegno, il tempo vero di prima non è più di questo lavoro
extra_r = RectShape(30, 30)
extra_r.layer = 1
extra_r.tf = QTransform.fromTranslate(150, 60)
ed.add([extra_r])
spin(0.1)
dlg.ricalcola_tempo()
check("G21 disegno cambiato: il consuntivo dell'ultimo lavoro non si mostra più", dlg.l_ultimo.text() == "",
      dlg.l_ultimo.text())
_ultimo_vero = costi_ui.CostiDialog._ultimo


def _ultimo_senza_confronto(self, p, m, g):
    u0 = self.win.ore.ultimo
    self.l_ultimo.setText(tr_ultimo(u0) if u0 else "")


tr_ultimo = lambda u0: i18n.tr("Ultimo lavoro finito su questa macchina: {0} veri (stima {1}). Con quel tempo: {2} "
                               "al pezzo.", "x", "y", "z")
costi_ui.CostiDialog._ultimo = _ultimo_senza_confronto
dlg.aggiorna()
check("X guasto «consuntivo senza il confronto con il lavoro»: G21 se ne accorge", dlg.l_ultimo.text() != "")
costi_ui.CostiDialog._ultimo = _ultimo_vero
dlg.aggiorna()
# riesame 3, 2a: un errore nel ricordare l'ultimo lavoro non deve toccare il conto delle ore
from freelasercut.ui import contaore_ui  # noqa: E402

_tempo_vero = contaore_ui.time


class _TempoRotto:
    @staticmethod
    def time():
        raise RuntimeError("guasto voluto")


contaore_ui.time = _TempoRotto
ore_prima = w.ore.store.conti(w.ore.chiave(), "tot")["lavori"]
finiti.clear()
w.start_job()
fine = time.time() + 120
while time.time() < fine and not finiti:
    spin(0.05)
spin(0.3)
contaore_ui.time = _tempo_vero
check("X guasto «ricordare l'ultimo lavoro dà errore»: le ore del lavoro sono contate lo stesso",
      finiti == [True] and w.ore.store.conti(w.ore.chiave(), "tot")["lavori"] == ore_prima + 1, finiti)
w.ore.conta_sim = False
QMessageBox.exec = lambda self: QMessageBox.Ok
dlg.close()
spin(0.2)

# ============================================================ F. riservatezza
from freelasercut import diag, profile_share  # noqa: E402

UNICI = {"costo_orario": 123.47, "watt_presa": 4329.7, "sorgente_prezzo": 5678.93, "sorgente_ore": 8761.3}
GUNICI = {"prezzo_kwh": 0.787, "tariffa_h": 34.59, "ricarico": 77.7, "iva": 21, "arrotonda": 0, "valuta": "€"}
arch = costi.Archivio(os.path.join(_T, "FreeLaserCut"))
arch.set_macchina(key, UNICI)
arch.set_generali(GUNICI)
arch.ricorda_materiale("Materiale segreto", 991.37, "m2")
SEGNI = ("123.47", "4329.7", "5678.93", "8761.3", "0.787", "34.59", "991.37", "Materiale segreto")  # con i decimali: un numero intero può stare per caso in un registro


def tutto_zip(path):
    with zipfile.ZipFile(path) as z:
        return "\n".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())


rp = os.path.join(_T, "rapporto.zip")
diag.make_report(rp, win=w)
testo = tutto_zip(rp)
check("F1 rapporto per l'assistenza senza nessun valore dei costi", not [s for s in SEGNI if s in testo],
      [s for s in SEGNI if s in testo])
ep = os.path.join(_T, "profilo.json")
profile_share.export_profile(w.profile, ep)
with open(ep, encoding="utf-8") as fh:
    testo = fh.read()
check("F2 profilo esportato senza nessun valore dei costi", not [s for s in SEGNI if s in testo])

# ============================================================ X. guasti voluti
dg = os.path.join(_T, "FreeLaserCut", "diagnostica")
os.makedirs(dg, exist_ok=True)
import shutil  # noqa: E402

shutil.copyfile(arch.path, os.path.join(dg, "costi.json"))
diag.make_report(rp, win=w)
check("X1 guasto «archivio dei costi finito nel rapporto»: la prova se ne accorge",
      any(s in tutto_zip(rp) for s in SEGNI))
os.remove(os.path.join(dg, "costi.json"))
vero = costi.calcola


def senza_ceil(prev, mac, gen, t, quantita=None):
    p = costi.pulisci_preventivo(prev)
    return vero(dict(p, pezzi_lavoro=1, quantita=p["quantita"]), mac, gen,
                dict(t, tempo=t["tempo"] * p["quantita"] / p["pezzi_lavoro"] / max(1, p["quantita"])), quantita)


def sfrido_due_volte(prev, mac, gen, t, quantita=None):
    p = costi.pulisci_preventivo(prev)
    return vero(dict(p, prezzo_materiale=p["prezzo_materiale"] * (1 + p["sfrido"] / 100)), mac, gen, t, quantita)


def iva_sul_costo(prev, mac, gen, t, quantita=None):
    r = vero(prev, mac, gen, t, quantita)
    r["iva"] = round(r["costo"] * r["iva_pct"] / 100, 2)
    return r


def tempo_dalle_righe(prev, mac, gen, t, quantita=None):
    return vero(prev, mac, gen, dict(t, tempo=t["tempo"] * 0.8), quantita)


base = caso()
for nome, finta, guarda in (("quantità non arrotondata per eccesso", senza_ceil, "costo"),
                            ("sfrido applicato due volte", sfrido_due_volte, "costo"),
                            ("IVA sul costo invece che sul netto", iva_sul_costo, "iva"),
                            ("tempo da un'altra stima", tempo_dalle_righe, "costo")):
    costi.calcola = finta
    try:
        r = caso()
    finally:
        costi.calcola = vero
    check(f"X guasto «{nome}»: il caso fatto a mano se ne accorge", not eq(r[guarda], base[guarda]),
          (r[guarda], base[guarda]))
# preventivo che cambia il progetto senza richiesta: aprire la finestra non deve segnare il progetto
orig = costi_ui.CostiDialog.carica


def carica_che_scrive(self):
    orig(self)
    self._carico = False
    self.q.setValue(self.q.value() + 1)


costi_ui.CostiDialog.carica = carica_che_scrive
ed.dirty = False
try:
    d4 = costi_ui.apri(w)
    spin(0.2)
    check("X guasto «finestra che scrive nel progetto appena aperta»: la prova (G3) se ne accorge", ed.dirty is True)
    d4.close()
    spin(0.2)
finally:
    costi_ui.CostiDialog.carica = orig

QMessageBox.exec = _exec
ok = sum(results)
print(f"\n[{UI}] {ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
