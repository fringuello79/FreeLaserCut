# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (Ale, 2/12 22:01: «Atomstack A10 V2 ce lo abbiamo? Aggiungi quelle che non abbiamo»).

Atomstack Maker A10 V2 e Maker A5 V2: macchine della serie «Maker», diverse dalla A10 Pro V2 già in catalogo, con un
solo manuale ufficiale (pagina dei download Atomstack). Area 400 × 400 mm e 24000 mm/min dalle schede dei rivenditori
(la pagina del prodotto non c'è più); alla connessione valgono i valori della scheda.
Casi: voci sceglibili, una volta sola, fra gli altri Atomstack; righe del catalogo; profilo pronto (area, velocità,
potenza, 115200 baud); fonte ufficiale; nota tradotta in 5 lingue che dice da dove vengono i valori; la A10 Pro V2 e
l'X30 Pro riconosciuto dal firmware restano come prima; una scheda Atomstack 400 × 400 propone anche le Maker; guasto
voluto: con la potenza della A10 V2 data alla A5 V2 la prova lo vede.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from freelasercut import machines  # noqa: E402
from freelasercut.grbl import optical_watts  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""))


A10, A5 = "Atomstack Maker A10 V2", "Atomstack Maker A5 V2"
PRO = "Atomstack A10 Pro V2"
X20, X30, X40 = ("Atomstack X20 Pro / S20 Pro / A20 Pro", "Atomstack X30 Pro / S30 Pro / A30 Pro",
                 "Atomstack X40 Pro / S40 Pro / A40 Pro")
names = machines.catalog_names()
check("le due voci si scelgono dall'elenco, una volta sola", names.count(A10) == 1 and names.count(A5) == 1)
check("nessun nome doppio nel catalogo", len({c[0] for c in machines.CATALOG}) == len(machines.CATALOG))
atom = [n for n in names if n.startswith("Atomstack")]
check("stanno con gli altri Atomstack, in ordine alfabetico", atom == sorted(atom, key=str.lower)
      and names.index(A10) == names.index(A5) - 1 and names.index("Atomstack Hurricane 55W CO2") < names.index(A10)
      and names.index(A5) < names.index("Atomstack Swift 12W"), atom)
row = {c[0]: c for c in machines.CATALOG}
check("righe del catalogo", row[A10] == (A10, "Atomstack", 400, 400, "10–12 W", 24000)
      and row[A5] == (A5, "Atomstack", 400, 400, "5,5–6 W", 24000), (row[A10], row[A5]))
check("la A10 Pro V2 resta com'era", row[PRO] == (PRO, "Atomstack", 410, 380, "10 W", 24000), row[PRO])
for n, w in ((A10, 12.0), (A5, 6.0)):
    p = machines.preset_profile(n)
    check(f"profilo pronto {n}: 400 × 400, 24000 mm/min, {w:g} W ottici al massimo, 115200 baud",
          p.name == n and (p.bed_x, p.bed_y) == (400.0, 400.0) and p.max_rate_x == p.max_rate_y == 24000.0
          and optical_watts(p.optical_power) == w and p.baud == 115200,
          (p.name, p.bed_x, p.bed_y, p.max_rate_x, p.optical_power, p.baud))
check("fonte: pagina ufficiale Atomstack (download del manuale)",
      all(machines.SOURCES.get(n, "").startswith("https://atomstack.com/") for n in (A10, A5)))
note = machines.NOTES.get(A10, "")
check("nota: dice da dove vengono area e velocità, che vale la scheda, il cavo USB, il fuoco fisso, mai provata",
      note == machines.NOTES.get(A5) and all(k in note for k in ("rivenditori", "lette dalla scheda", "CH340",
                                                                  "Fuoco fisso", "Non ancora provata")), note)
ok = True
for lang in ("en", "es", "fr", "pt", "de"):
    d = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8"))
    t = d.get(note, "")
    ok = ok and bool(t) and t != note and "CH340" in t and "400 × 400" in t and "24000" in t
check("nota tradotta in 5 lingue, con numeri e chip giusti", ok)

# ------------------------------------------------------------------ riconoscimento
SET = {"0": "10", "1": "25", "22": "1", "23": "3", "30": "1000.000", "32": "1", "100": "80.000", "101": "80.000",
       "110": "24000.000", "111": "24000.000", "120": "2500.000", "121": "2500.000", "130": "400.000", "131": "400.000"}
i = machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=["[VER:1.1h.20230101:ATOMSTACK]"], settings=dict(SET))
check("scheda Atomstack 400 × 400 che scrive la marca: fra i modelli da scegliere ci sono anche le due Maker",
      i.vendor == "Atomstack" and i.model == "" and {A10, A5, X20, X30, X40} == set(i.candidates), (i.model, i.candidates))
st = dict(SET, **{"110": "6000.000", "111": "6000.000", "120": "1000.000", "121": "1000.000"})
i = machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=["[VER:1.1h.2022070601:]", "[OPT:VZ,15,128]"],
                      settings=st)
check("l'X30 Pro riconosciuto dal firmware resta com'era (le Maker non entrano in quella strada)",
      i.model == X30 and i.candidates == [X30, X20, X40], (i.model, i.candidates))
st = dict(SET, **{"130": "410.000", "131": "380.000"})
i = machines.identify(banner=["Grbl 1.1h ['$' for help]"], info=["[VER:1.1h.20230101:ATOMSTACK]"], settings=st)
check("una scheda Atomstack 410 × 380 resta la A10 Pro V2", i.model == PRO, (i.model, i.candidates))

# ------------------------------------------------------------------ guasto voluto
vero = machines.CATALOG
machines.CATALOG = tuple((A5, "Atomstack", 400, 400, "10–12 W", 24000) if c[0] == A5 else c for c in vero)
check("guasto voluto (potenza della A10 V2 data alla A5 V2): la prova del profilo lo vede",
      optical_watts(machines.preset_profile(A5).optical_power) != 6.0)
machines.CATALOG = vero

print(f"\n{sum(results)}/{len(results)} controlli superati")
sys.exit(0 if all(results) else 1)
