# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — iKier X5 Pro 5W nel catalogo (chiesto da Francesco, email del 4/12/2026).

Dal manuale del produttore: 5 W, area 410 × 380 mm, punto 0,06 × 0,06 mm. La velocità massima non è dichiarata:
10000 mm/min, e la nota lo dice. Stessa area della Atomstack A10 Pro V2: se la scheda non dice la marca il
riconoscimento non sceglie più da solo la A10 Pro V2 (10 W, 24000 mm/min) ma lascia scegliere, e lo scrive.
Uso: python tests/test_v2312_ikier_x5.py
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut import machines  # noqa: E402
from freelasercut.grbl import optical_watts  # noqa: E402

IK, A10 = "iKier X5 Pro 5W", "Atomstack A10 Pro V2"
cat = {c[0]: c for c in machines.CATALOG}
names = machines.catalog_names()
check("1 nel catalogo, una volta sola", names.count(IK) == 1 and len(names) == len(set(names)))
check("2 dati del manuale: iKier, 410 × 380 mm, 5 W; velocità di partenza 10000 mm/min",
      cat[IK][1:6] == ("iKier", 410, 380, "5 W", 10000), cat[IK])
p = machines.preset_profile(IK)
check("3 profilo pronto: area, velocità, punto 0,06 × 0,06, 5 W, aria M8/M9",
      (p.bed_x, p.bed_y, p.max_rate_x, p.spot_x_mm, p.spot_y_mm) == (410.0, 380.0, 10000.0, 0.06, 0.06)
      and optical_watts(p.optical_power) == 5.0 and (p.air_on, p.air_off) == ("M8", "M9"))
nota = machines.NOTES.get(IK, "")
check("4 la nota dice da dove vengono i dati e che la velocità non è dichiarata; niente voce fra le fonti ufficiali",
      "manuale del produttore" in nota and "non dichiara la velocità massima" in nota and "Leggi dalla macchina" in nota
      and IK not in machines.SOURCES)
check("5 la A10 Pro V2 resta com'era", cat[A10] == (A10, "Atomstack", 410, 380, "10 W", 24000))


def idn(info=(), area=("410.000", "380.000")):
    i = machines.identify(["Grbl 1.1h ['$' for help]"], list(info), {130: area[0], 131: area[1]})
    return i, " | ".join(t for _k, t in i.notes)


i, testi = idn()
check("6 scheda senza marca con 410 × 380: non sceglie da sola (prima diceva A10 Pro V2 da 10 W): lascia i due "
      "candidati e lo scrive", not i.model and list(i.candidates) == [A10, IK]
      and "Area di lavoro come: Atomstack A10 Pro V2, iKier X5 Pro 5W. Scegli il modello giusto nell'elenco." in testi,
      (i.model, i.candidates, testi))
i, testi = idn(["[MSG:IKIER X5 PRO]"])
check("7 scheda che dice «IKIER»: riconosciuto l'iKier X5 Pro", (i.vendor, i.model) == ("iKier", IK), (i.vendor, i.model))
i, testi = idn(["[MSG:ATOMSTACK]"])
check("8 scheda che dice «ATOMSTACK» con 410 × 380: resta la A10 Pro V2", (i.vendor, i.model) == ("Atomstack", A10))
i, testi = idn(area=("410.000", "400.000"))
check("9 con 410 × 400 l'iKier non c'entra", IK not in i.candidates and i.model != IK and IK not in testi)
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    c = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    if not c.get(nota) or c[nota] == nota:
        mancano.append(lingua)
check("10 la nota è tradotta nelle cinque lingue", not mancano, mancano)
sito = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
check("11 il sito lo elenca", "<b>iKier</b><span>X5 Pro 5W</span>" in sito)
vero = machines.CATALOG
machines.CATALOG = type(vero)(c for c in vero if c[0] != IK)
try:
    i, _t = idn()
finally:
    machines.CATALOG = vero
check("X1 guasto «modello tolto dal catalogo»: la scheda senza marca torna a essere presa per la A10 Pro V2 (6 lo vede)",
      i.model == A10, (i.model, i.candidates))
i, _t = idn()
check("X2 rimesso il catalogo, tornano i due candidati", list(i.candidates) == [A10, IK])

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
