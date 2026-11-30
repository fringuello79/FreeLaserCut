# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10: Ortur R2 Smart, chiesta con «Chiedi di aggiungere il tuo laser» (LASER-B4B7, 30/11/2026).
Pagina ufficiale Ortur: 300 × 210 mm con il modulo da 10 W o l'IR da 1,3 W, 300 × 190 con il 20 W, 20 000 mm/min.
Casi: voci sceglibili, senza doppioni; area e velocità; fonte; profilo dal modello; un guasto voluto (area del 20 W
uguale a quella del 10 W) viene visto.
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from freelasercut import machines  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""))


R10, R20 = "Ortur R2 Smart 10W / 1.3W IR", "Ortur R2 Smart 20W"
names = machines.catalog_names()
check("1 le due voci si scelgono dall'elenco, una volta sola", names.count(R10) == 1 and names.count(R20) == 1)
check("2 nessun nome doppio, generico in fondo", len(names) == len(set(names)) == len(machines.CATALOG) + 1
      and names[-1] == machines.GENERIC)
a = machines.preset_profile(R10)
b = machines.preset_profile(R20)
check("3 10 W e IR: 300 × 210, 20.000 mm/min", (a.bed_x, a.bed_y, a.max_rate_x, a.max_rate_y)
      == (300.0, 210.0, 20000.0, 20000.0), (a.bed_x, a.bed_y, a.max_rate_x))
check("4 20 W: 300 × 190, 20.000 mm/min", (b.bed_x, b.bed_y, b.max_rate_x) == (300.0, 190.0, 20000.0),
      (b.bed_x, b.bed_y, b.max_rate_x))
check("5 fonte: pagina ufficiale Ortur", all(machines.SOURCES.get(n, "").startswith("https://ortur.net/")
                                            for n in (R10, R20)))
check("6 produttore Ortur, G55 sì (scheda GRBL di Ortur)", all(c[1] == "Ortur" for c in machines.CATALOG
                                                             if c[0] in (R10, R20)) and not a.no_g55 and not b.no_g55)
# guasto voluto: area del 20 W come il 10 W
orig = machines.CATALOG
machines.CATALOG = tuple((c[0], c[1], c[2], 210, *c[4:]) if c[0] == R20 else c for c in orig)
g = machines.preset_profile(R20)
check("7 guasto voluto (20 W con 210 mm): la prova 4 lo vede", (g.bed_x, g.bed_y) != (300.0, 190.0))
machines.CATALOG = orig

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
