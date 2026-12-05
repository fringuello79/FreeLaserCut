# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Mecpow X5 22W nel catalogo (chiesto da un utente, rapporto del 3/12/2026).

Stesso telaio e stessa scheda dell'X5 Pro 33W, testa da 22 W. Dati dalla scheda di un rivenditore (la pagina ufficiale
Mecpow oggi descrive solo l'X5 Pro 33W): la nota del modello lo dice e non c'è una voce fra le fonti ufficiali.
La scheda non distingue i due: il riconoscimento propone l'X5 Pro 33W e lascia scegliere.
Uso: python tests/test_v2312_mecpow_x5.py
"""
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

N22, N33 = "Mecpow X5 22W", "Mecpow X5 Pro 33W"
cat = {c[0]: c for c in machines.CATALOG}
names = machines.catalog_names()
check("1 nel catalogo, una volta sola, accanto all'X5 Pro", names.count(N22) == 1
      and abs(names.index(N22) - names.index(N33)) == 1 and len(names) == len(set(names)))
check("2 dati: Mecpow, 600 × 600 mm, 22 W, 28000 mm/min", cat[N22][1:6] == ("Mecpow", 600, 600, "22 W", 28000),
      cat[N22])
p22, p33 = machines.preset_profile(N22), machines.preset_profile(N33)
check("3 profilo pronto: area, velocità, punto 0,08 × 0,10", (p22.bed_x, p22.bed_y, p22.max_rate_x, p22.max_rate_y,
      p22.spot_x_mm, p22.spot_y_mm) == (600.0, 600.0, 28000.0, 28000.0, 0.08, 0.10),
      (p22.bed_x, p22.bed_y, p22.max_rate_x, p22.spot_x_mm, p22.spot_y_mm))
diversi = sorted(k for k, v in p22.file_dict().items() if p33.file_dict().get(k) != v)
check("4 uguale all'X5 Pro in tutto tranne nome e potenza (stesso telaio, stessa scheda)",
      set(diversi) <= {"model", "name", "optical_power", "notes", "note"} and "optical_power" in diversi, diversi)
check("5 potenza ottica 22 W; aria assistita M8/M9", optical_watts(p22.optical_power) == 22.0
      and (p22.air_on, p22.air_off) == ("M8", "M9"), (p22.optical_power, p22.air_on, p22.air_off))
check("6 niente voce fra le fonti ufficiali; la nota dice da dove vengono i dati",
      N22 not in machines.SOURCES and N33 in machines.SOURCES and "rivenditore" in machines.NOTES.get(N22, "")
      and "Leggi dalla macchina" in machines.NOTES[N22])
check("7 la famiglia dichiarata: X5 Pro per primo; le famiglie di prima ci sono ancora",
      machines.MECPOW_X5 == (N33, N22) and machines.MECPOW_X5 in machines.FAMILIES and machines.E1 in machines.FAMILIES
      and machines.S30U in machines.FAMILIES and machines.ICUBE_DUAL in machines.FAMILIES)


def idn(settings, banner=("Grbl 1.1h ['$' for help]",), info=("[MSG:MECPOW X5]",)):
    i = machines.identify(list(banner), list(info), settings)
    return i, " | ".join(t for _k, t in i.notes)


for area in ({130: "600", 131: "600"}, {130: "600.000", 131: "600.000"}, {130: "598.000", 131: "601.000"}):
    i, testi = idn(area)
    check(f"8 scheda Mecpow con {area[130]} × {area[131]}: propone l'X5 Pro 33W e lascia la scelta con l'X5 22W",
          i.vendor == "Mecpow" and i.model == N33 and list(i.candidates) == [N33, N22], (i.model, i.candidates))
    check("8 …e lo dice: la testa non si legge dalla scheda, se non è quella da 33 W scegli l'altra",
          "non si legge dalla scheda" in testi and "33 W" in testi and N22 in testi, testi)
for area, atteso in (({130: "400", 131: "400"}, None), ({130: "398", 131: "398"}, "Mecpow X4 Pro 40W"),
                     ({130: "360", 131: "360"}, None)):
    i, testi = idn(area)
    check(f"9 gli altri Mecpow come prima ({area[130]} × {area[131]}): l'X5 22W non c'entra",
          N22 not in testi and N22 not in i.candidates and i.model != N22 and (atteso is None or i.model == atteso),
          (i.model, i.candidates))
i, testi = idn({130: "600", 131: "600"}, info=())
check("10 scheda senza marca con 600 × 600: i due X5 sono fra i candidati, nessuno dei due scelto di nascosto",
      N22 in i.candidates and N33 in i.candidates and i.model not in (N22, N33), (i.model, i.candidates))
sito = open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8").read()
check("11 il sito lo elenca fra i Mecpow", "X5 22W · X5 Pro 33W" in sito)

# ------------------------------------------------------------ traduzioni della nota
import json  # noqa: E402

nota_it = machines.NOTES[N22]
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    cat_l = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    t = cat_l.get(nota_it, "")
    if not t or t == nota_it or "X5 Pro 33W" not in t:
        mancano.append(lingua)
check("12 la nota è tradotta nelle cinque lingue", not mancano, mancano)

# ------------------------------------------------------------ guasti messi apposta
vere = machines.FAMILIES
machines.FAMILIES = tuple(f for f in vere if f != machines.MECPOW_X5)
i, testi = idn({130: "600", 131: "600"})
machines.FAMILIES = vere
check("X1 guasto «famiglia non dichiarata»: nessun modello proposto (8 lo vede)", i.model != N33)
machines.FAMILIES = tuple(f if f != machines.MECPOW_X5 else (N22, N33) for f in vere)
i, testi = idn({130: "600", 131: "600"})
machines.FAMILIES = vere
check("X2 guasto «famiglia in ordine inverso» (proporrebbe la testa meno potente a chi ha la 33 W): 8 lo vede",
      i.model == N22)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
