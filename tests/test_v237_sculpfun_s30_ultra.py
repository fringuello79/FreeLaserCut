# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.7: Sculpfun S30 Ultra (11, 22 e 33 W) nel catalogo, chiesta da Michele V. (Ale, 29/11/2026).

Dati (letti il 29/11/2026):
- pagine ufficiali Sculpfun delle tre versioni: una struttura sola, tre teste a 455 nm; area venduta come 600 × 600 mm,
  «the real engraving area is 590x595mm» con i finecorsa; spot 0,08 × 0,08 mm (11 W) e 0,08 × 0,10 mm (22 e 33 W);
  scheda a 32 bit che comanda la pompa dell'aria (M8), USB e Bluetooth, fungo di emergenza e chiave;
- tabella delle impostazioni di diode-laser-wiki.com (non è una fonte Sculpfun) e impostazioni di una S30 Ultra vera
  pubblicate dal proprietario: $110/$111=6000, $120/$121=1000, $100/$101=80, $30=1000, $32=1, $22=1, $23=7;
  la tabella dà $130/$131=600;
- sorgente del firmware che Sculpfun pubblica per la serie S30 (Grbl_ESP32): 115200 baud, «[OPT:V,15,128]», marca
  scritta solo nei messaggi d'avvio, che di fabbrica sono spenti.

Casi: le tre voci (area, velocità, accelerazione, potenza, spot, porta, aria, fonte, nota); niente che non è
dichiarato; riconoscimento di una scheda senza marca con l'area dichiarata dalla scheda e con quella vera, con X e Y
scambiati, con le impostazioni di fabbrica e senza; con la marca; gli altri modelli com'erano; profilo costruito dalla
scheda; avviso sull'area vera; traduzioni; difetti rimessi apposta.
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
    print(("OK  " if cond else "NO  ") + name + (f"  [{info}]" if info and not cond else ""))


U11, U22, U33 = "Sculpfun S30 Ultra 11W", "Sculpfun S30 Ultra 22W", "Sculpfun S30 Ultra 33W"
S30U = (U11, U22, U33)
OLD = "Sculpfun S30 / S30 Pro / S30 Pro Max"
X5 = "Mecpow X5 Pro 33W"
X5_22 = "Mecpow X5 22W"  # 0.23.12: stessa area, entra fra i candidati
names = machines.catalog_names()
# 0.23.10: niente conto fisso (ogni modello nuovo lo rompeva): almeno i 77 di allora, più il generico
check("1 le tre voci della S30 Ultra sono nel catalogo, sceglibili, senza doppioni, più il generico",
      all(n in names for n in S30U) and len(machines.CATALOG) >= 77
      and len(names) == len(machines.CATALOG) + 1 == len(set(names))
      and names[-1] == machines.GENERIC, len(machines.CATALOG))
check("1 …nell'elenco stanno insieme, subito dopo la S30 di prima e prima della S9",
      [names.index(n) for n in S30U] == [names.index(OLD) + 1, names.index(OLD) + 2, names.index(OLD) + 3]
      and names.index("Sculpfun S9") in (names.index(OLD) + 4, names.index(OLD) + 5),  # 0.25.1: in mezzo la S6 Pro
      [n for n in names if "Sculpfun S" in n])
check("1 …la famiglia dichiarata è quella, con l'11 W per primo; le famiglie di prima ci sono ancora",
      machines.S30U == S30U and S30U in machines.FAMILIES and machines.E1 in machines.FAMILIES
      and machines.ICUBE_DUAL in machines.FAMILIES)
old = machines.preset_profile(OLD)
check("1 …la voce «S30 / S30 Pro / S30 Pro Max» resta 410 × 400 e 5–20 W, con la velocità corretta a 6000 mm/min "
      "(era 25000, più di quattro volte il limite di fabbrica della scheda)",
      next(c for c in machines.CATALOG if c[0] == OLD) == (OLD, "Sculpfun", 410, 400, "5–20 W", 6000)
      and (old.bed_x, old.bed_y, old.max_rate_x, old.max_rate_y) == (410.0, 400.0, 6000.0, 6000.0),
      (old.max_rate_x, old.max_rate_y))
pr = {n: machines.preset_profile(n) for n in S30U}
check("2 area vera 590 × 595 mm (quella dichiarata con i finecorsa)",
      all((p.bed_x, p.bed_y) == (590.0, 595.0) and p.travel() == (590.0, 595.0) for p in pr.values()),
      [(p.bed_x, p.bed_y) for p in pr.values()])
check("2 …la corsa di targa 600 × 600 è scritta a parte, e il controllo del profilo la nomina",
      all(machines.AREA_NOTE.get(n) == (600, 600) and pr[n].nominal_area() == (600.0, 600.0) for n in S30U)
      and any("600" in t and "590" in t for _k, t, _f in pr[U22].checks()), [t for _k, t, _f in pr[U22].checks()])
check("2 velocità 6000 mm/min e accelerazione 1000 mm/s², quelle di fabbrica della scheda",
      all((p.max_rate_x, p.max_rate_y, p.accel_x, p.accel_y) == (6000.0, 6000.0, 1000.0, 1000.0) for p in pr.values()),
      [(p.max_rate_x, p.accel_x) for p in pr.values()])
check("3 potenza per voce: 11, 22 e 33 W", [optical_watts(pr[n].optical_power) for n in S30U] == [11.0, 22.0, 33.0],
      [pr[n].optical_power for n in S30U])
check("3 spot dichiarato: 0,08 × 0,08 mm l'11 W; 0,08 × 0,10 mm il 22 e il 33 W",
      [(pr[n].spot_x_mm, pr[n].spot_y_mm) for n in S30U] == [(0.08, 0.08), (0.08, 0.10), (0.08, 0.10)]
      and all(n in machines.SPOTS for n in S30U), [(pr[n].spot_x_mm, pr[n].spot_y_mm) for n in S30U])
check("4 porta a 115200 baud, scala S 1000, modalità laser, homing acceso, aria con M8 e M9",
      all(p.baud == 115200 and p.s_max == 1000.0 and p.laser_mode and p.homing and (p.air_on, p.air_off) == ("M8", "M9")
          and p.rx_buffer == 128 for p in pr.values()) and not any(n in machines.BAUD or n in machines.AIR_ON for n in S30U))
check("5 niente che non è dichiarato: nessuna correzione della scansione, G55 non tolto, assi non invertiti, angolo "
      "dello 0 non indicato, piano non ruotato",
      not any(n in machines.SCAN or n in machines.NO_G55 or n in machines.CORNER for n in S30U)
      and all(not p.scan_offsets and not p.no_g55 and not p.invert_x and not p.invert_y and p.origin_corner == ""
              and p.rot() == 0 and not p.z_motor for p in pr.values()))
check("6 fonti ufficiali Sculpfun dichiarate, una pagina per potenza",
      all("sculpfun.com/products/sculpfun-s30-ultra-" in machines.SOURCES.get(n, "") and machines.SOURCES[n].startswith("https://")
          for n in S30U) and "11w" in machines.SOURCES[U11] and "22w" in machines.SOURCES[U22] and "33w" in machines.SOURCES[U33]
      and all(pr[n].name == n and pr[n].model == n and bool(pr[n].source) for n in S30U))
note = machines.NOTES.get(U11, "")
check("6 la nota è la stessa per le tre e dice le cose che servono per partire",
      all(machines.NOTES.get(n) == note for n in S30U)
      and all(w in note for w in ("11, 22 o 33 W", "590 × 595", "600 × 600", "Contorno", "alimentatore acceso", "chiave",
                                  "emergenza", "cavo USB", "Bluetooth", "Air assist", "M8", "6000 mm/min",
                                  "Leggi dalla macchina", "configurazione guidata", "Non ancora provata")), note)
check("6 …le note degli altri Sculpfun sono rimaste le loro",
      "S30 Ultra" not in machines.NOTES["Sculpfun E1 12W"] and "S30 Ultra" not in machines.NOTES["Sculpfun C1 3W"]
      and OLD not in machines.NOTES)

# ------------------------------------------------------------------ riconoscimento
# impostazioni di fabbrica della S30 Ultra (tabella di diode-laser-wiki.com e impostazioni di una macchina vera)
BOARD = {0: "10", 1: "25", 3: "4", 5: "0", 10: "1", 11: "0.010", 20: "0", 21: "1", 22: "1", 23: "7", 24: "200.000",
         25: "3000.000", 27: "2.000", 30: "1000.000", 31: "0.000", 32: "1", 100: "80.000", 101: "80.000",
         110: "6000.000", 111: "6000.000", 120: "1000.000", 121: "1000.000", 130: "600.000", 131: "600.000"}
plain = dict(banner=["Grbl 1.1h ['$' for help]"], info=["[VER:1.1h.20230313:]", "[OPT:V,15,128]"])
brand = dict(banner=["Grbl 1.1h ['$' for help]", "[MSG:Using machine:SculpFun S30]"], info=["[VER:1.1h.20230313:]", "[OPT:V,15,128]"])


def idn(settings=None, **kw):
    i = machines.identify(settings=BOARD if settings is None else settings, **(kw or plain))
    return i, " | ".join(t for _k, t in i.notes)


i, texts = idn()
check("7 scheda senza marca, 600 × 600 e impostazioni di fabbrica: proposta «S30 Ultra 11W», le altre due e l'altro "
      "modello con la stessa area fra i candidati", not i.vendor and i.model == U11
      and list(i.candidates) == [U11, U22, U33, X5, X5_22], (i.vendor, i.model, i.candidates))
check("7 …e lo dice: la testa non si legge dalla scheda, c'è un altro modello con quest'area, perché propone questa",
      "non si legge dalla scheda" in texts and "11 W" in texts and U22 in texts and U33 in texts and X5 in texts
      and "fabbrica" in texts, texts)
check("7 …avvisa che la scheda dichiara più dell'area vera, con la strada per sistemarlo",
      "600 × 600 mm di corsa" in texts and "590 × 595" in texts and "$130" in texts and "Contorno" in texts, texts)
check("7 …affidabilità mai «alta»: la marca non l'ha detta la scheda", i.confidence in ("media", "bassa"), i.confidence)
check("7 …la scheda ha l'homing e la modalità laser: nessun avviso su quelli",
      i.homing is True and i.laser_mode is True and "Homing disattivato" not in texts and "$32=0" not in texts, texts)
i, texts = idn({**BOARD, **{110: "20000.000", 111: "20000.000"}})
check("8 senza marca, 600 × 600 ma velocità non di fabbrica: non sceglie, mette in fila i candidati",
      not i.model and list(i.candidates) == [U11, U22, U33, X5, X5_22] and "Area di lavoro come" in texts and X5 in texts
      and "di corsa" not in texts, (i.model, i.candidates, texts))
i, texts = idn({**BOARD, **{100: "160.000", 101: "160.000"}})
check("8 …lo stesso con i passi cambiati", not i.model and X5 in i.candidates and U11 in i.candidates, (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "590.000", 131: "595.000", 110: "9000.000"}})
check("9 senza marca con l'area vera 590 × 595: proposta la S30 Ultra, candidati solo le sue tre voci",
      i.model == U11 and list(i.candidates) == list(S30U) and "solo dall'area di lavoro" in texts
      and "di corsa" not in texts, (i.model, i.candidates, texts))
i, texts = idn({**BOARD, **{130: "595.000", 131: "590.000"}})
check("9 …anche con X e Y scambiati", i.model == U11 and list(i.candidates) == list(S30U) and "di corsa" not in texts,
      (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "591.500", 131: "596.000"}})
check("9 …e a un paio di millimetri di distanza", i.model == U11, (i.model, i.candidates))
i, texts = idn(**brand)
check("10 scheda che scrive la marca, 600 × 600: Sculpfun S30 Ultra 11W, con le altre due fra i candidati e l'avviso "
      "sull'area", i.vendor == "Sculpfun" and i.model == U11 and list(i.candidates) == list(S30U)
      and "di corsa" in texts and X5 not in texts, (i.vendor, i.model, i.candidates, texts))
i, texts = idn({**BOARD, **{130: "590.000", 131: "595.000"}}, **brand)
check("10 …con la marca e l'area vera: la stessa proposta, senza l'avviso sull'area",
      i.vendor == "Sculpfun" and i.model == U11 and "di corsa" not in texts, (i.model, texts))
p = machines.build_profile(idn()[0], BOARD, plain["info"])
check("11 profilo costruito dalla scheda: S30 Ultra 11W, piano 600 × 600 come dice la scheda, 6000 mm/min, aria M8",
      p.model == U11 and (p.bed_x, p.bed_y) == (600.0, 600.0) and p.max_rate_x == 6000.0 and p.accel_x == 1000.0
      and (p.air_on, p.air_off) == ("M8", "M9") and p.homing and optical_watts(p.optical_power) == 11.0
      and (p.spot_x_mm, p.spot_y_mm) == (0.08, 0.08), (p.model, p.bed_x, p.bed_y, p.max_rate_x))

# ------------------------------------------------------------------ gli altri com'erano
i, texts = idn({130: "600.000", 131: "600.000"}, banner=["Grbl 1.1f ['$' for help]"], info=["[MSG:FW:MECPOW]"])
check("12 scheda Mecpow con 600 × 600: resta Mecpow X5 Pro 33W, senza S30 Ultra",
      i.vendor == "Mecpow" and i.model == X5 and not any(n in texts for n in S30U), (i.vendor, i.model, texts))
i, texts = idn({**BOARD, **{130: "410.000", 131: "400.000"}}, **brand)
check("12 scheda Sculpfun con 410 × 400: restano S10 e S30 di prima, la S30 Ultra non c'entra",
      i.vendor == "Sculpfun" and not i.model and set(i.candidates) == {"Sculpfun S10", OLD}, (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "400.000", 131: "320.000"}})
check("12 scheda senza marca con 400 × 320: resta la Sculpfun E1", i.model == "Sculpfun E1 12W"
      and list(i.candidates) == list(machines.E1), (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "300.000", 131: "300.000"}})
before_300 = sorted(n for n, _v, cx, cy, *_ in machines.CATALOG if (cx, cy) == (300, 300))
check("12 scheda senza marca con 300 × 300: i candidati sono i modelli da 300 × 300, come prima",
      (i.model in before_300 or sorted(i.candidates) == before_300) and not any(n in i.candidates for n in S30U),
      (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "600.000", 131: "400.000"}})
check("12 senza marca con 600 × 400: nessuna S30 Ultra", i.model not in S30U and not any(n in i.candidates for n in S30U),
      (i.model, i.candidates))
i, texts = idn({**BOARD, **{130: "640.000", 131: "640.000"}})
check("12 senza marca con 640 × 640: nessuna S30 Ultra", not i.model and not i.candidates, (i.model, i.candidates))

# ------------------------------------------------------------------ traduzioni
area_note = next(t for _k, t in machines.identify(settings=BOARD, **plain).notes if "di corsa" in t)
for lang in ("en", "es", "fr", "pt", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    t = loc.get(note, "")
    check(f"13 traduzione {lang} della nota: c'è, con aree, comandi dell'aria, velocità e nome",
          bool(t) and t != note and all(w in t for w in ("590 × 595", "600 × 600", "11, 22", "33 W", "M8", "M9",
                                                         "6000 mm/min", "100 mm/s", "USB", "Bluetooth", "S30 Ultra")), t[:80])
    k = next((k for k in loc if k.startswith("La scheda dichiara {0:g} × {1:g} mm di corsa")), "")
    check(f"13 traduzione {lang} dell'avviso sull'area: c'è, con i due segnaposto e le misure",
          bool(k) and all(w in loc[k] for w in ("{0:g}", "{1:g}", "590 × 595", "$130", "$131")) and loc[k] != k,
          loc.get(k, "")[:80])
    k = next((k for k in loc if k.startswith("Con quest'area c'è anche: {0}.")), "")
    check(f"13 traduzione {lang} dell'avviso sull'altro modello: c'è, con il segnaposto",
          bool(k) and "{0}" in loc[k] and "S30 Ultra" in loc[k] and loc[k] != k, loc.get(k, "")[:80])
check("13 l'avviso sull'area in italiano porta le misure lette", "600 × 600" in area_note and "590 × 595" in area_note,
      area_note)

# ------------------------------------------------------------------ difetti rimessi apposta
keep = machines.S30U_AREAS
machines.S30U_AREAS = ()
i, _t = idn()
check("D1 difetto: senza le aree della S30 Ultra una scheda da 600 × 600 torna a essere presa per l'altro modello",
      i.model == X5, (i.model, i.candidates))
machines.S30U_AREAS = keep
keep = machines._S30U_FACTORY
machines._S30U_FACTORY = ()
i, _t = idn({**BOARD, **{110: "20000.000", 111: "20000.000"}})
check("D2 difetto: senza il controllo delle impostazioni di fabbrica la S30 Ultra viene scelta anche quando non si sa",
      i.model == U11, (i.model, i.candidates))
machines._S30U_FACTORY = keep
keep = machines.FAMILIES
machines.FAMILIES = tuple(f for f in keep if f != machines.S30U)
i, _t = idn(**brand)
check("D3 difetto: senza la famiglia, con la marca non viene proposta nessuna voce", not i.model, (i.model, i.candidates))
machines.FAMILIES = keep
keep = dict(machines.AREA_NOTE)
for _n in S30U:
    del machines.AREA_NOTE[_n]
check("D4 difetto: senza la corsa di targa il profilo non sa più dei 600 × 600",
      machines.preset_profile(U11).nominal_area() == (590.0, 595.0))
machines.AREA_NOTE.update(keep)
i, texts = idn()
check("D5 rimesso tutto a posto, il riconoscimento torna quello giusto",
      i.model == U11 and list(i.candidates) == [U11, U22, U33, X5, X5_22] and "di corsa" in texts
      and machines.preset_profile(U11).nominal_area() == (600.0, 600.0), (i.model, i.candidates))

code_ = 0 if all(results) else 1
print(f"\n{sum(results)}/{len(results)} superati")
sys.exit(code_)
