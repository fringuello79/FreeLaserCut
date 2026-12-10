# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: sei laser nel catalogo, chiesti con i rapporti del 9/12/2026.

- Artilume T1-P 7W (LASER-20261208-1814-40DC): i valori sono quelli che scrive la scheda vera della richiesta
  ([VER:1.1h.20260408:], [OPT:VPH,63,512], [MSG:Using machine:SC T1 P], $130=150, $131=200, $110=10000); il sito del
  produttore (artilumelab.com, letto il 9/12/2026) dà 6 × 8 pollici e 10 000 mm/min e non scrive la potenza.
- Enjoywood CEL-E10 Pro 10W: pagina ufficiale (enjoywoodtool.com, letta il 9/12/2026): 10 W, 410 × 400 mm,
  11 000 mm/min, punto 0,06 mm.
- Creality Falcon2 12W: negozio ufficiale Creality (letto il 9/12/2026): 12 W, punto 0,06 × 0,08 mm, 25 000 mm/min;
  area 400 × 415 mm dalle domande frequenti ufficiali della serie Falcon2.
- AlgoLaser DIY KIT MK3 15W (LASER-20261210-0052-63A6): pagina ufficiale (algolaser.com, letta il 9/12/2026):
  400 × 400 mm, 15 000 mm/min, moduli da 8, 15 e 20 W.
- Artilume U1 (LASER-20261209-1036-1A18, che dava «10 × 10 mm»): pagina ufficiale (artilumelab.com, letta il
  9/12/2026): 200 × 150 mm, 7000 mm/min, moduli da 3, 7 e 12 W.
- Acmer K1 (LASER-20261209-1954-9C24): pagina ufficiale (acmerlaser.com, letta il 10/12/2026): 150 × 150 mm,
  10 000 mm/min, moduli da 2,5, 3,5, 7 e 12 W. Non aggiunta la NEJE Max 4 (LASER-20261209-2035-A783): il sito del
  produttore dà tre aree diverse (750 × 460, 700 × 460, 720 × 450) e la richiesta una quarta (720 × 460), senza i
  dati della scheda.
Non aggiunti: Mecpow X3 Pro 10W (c'era già), Atomstack M50 (è un modulo laser, non una macchina), Atomstack A5 Pro
Plus (è la «Atomstack A5 Pro» che c'è già: 410 × 400 mm; i 40 W della richiesta sono la potenza assorbita), xTool S1
(non è una scheda GRBL da catalogo: va studiata a parte).

Casi: le tre voci con i loro valori, fonte, nota e punto del laser; il riconoscimento dalla scheda dell'Artilume (prima
«Laser GRBL 150×200»); le macchine di prima riconosciute come prima; nota tradotta; guasto voluto.
Uso: python tests/test_v2315_catalogo.py
"""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from freelasercut import i18n, machines  # noqa: E402
from _uscita import esci  # noqa: E402

i18n.set_language("it")
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


CAT = {c[0]: c for c in machines.CATALOG}
ATTESE = {"Artilume T1-P 7W": ("Artilume", 150, 200, "7 W", 10000),
          "Enjoywood CEL-E10 Pro 10W": ("Enjoywood", 400, 400, "10 W", 11000),
          "Creality Falcon2 12W": ("Creality", 400, 415, "12 W", 25000),
          "AlgoLaser DIY KIT MK3 15W": ("AlgoLaser", 400, 400, "15 W", 15000),
          "Artilume U1": ("Artilume", 200, 150, "3–12 W", 7000),
          "Acmer K1 (2,5W / 3,5W / 7W / 12W)": ("Acmer", 150, 150, "2,5–12 W", 10000)}
check("C1 le sei voci ci sono, con marca, area, potenza e velocità delle fonti",
      all(n in CAT and tuple(CAT[n][1:6]) == v for n, v in ATTESE.items()), [CAT.get(n) for n in ATTESE])
names = machines.catalog_names()
check("C2 sono sceglibili nell'elenco dei modelli e non ci sono doppioni",
      all(n in names for n in ATTESE) and len(names) == len(set(names)))
check("C3 ogni voce ha la pagina del produttore da cui vengono i dati",
      all(str(machines.SOURCES.get(n, "")).startswith("https://") for n in ATTESE)
      and "artilumelab.com" in machines.SOURCES["Artilume T1-P 7W"]
      and "enjoywoodtool.com" in machines.SOURCES["Enjoywood CEL-E10 Pro 10W"]
      and "creality.com" in machines.SOURCES["Creality Falcon2 12W"]
      and "algolaser.com" in machines.SOURCES["AlgoLaser DIY KIT MK3 15W"]
      and "artilumelab.com" in machines.SOURCES["Artilume U1"]
      and "acmerlaser.com/products/acmer-k1" in machines.SOURCES["Acmer K1 (2,5W / 3,5W / 7W / 12W)"])
check("C4 punto del laser dichiarato: Falcon2 12W 0,06 × 0,08, Enjoywood 0,06; per l'Artilume resta quello comune "
      "(il produttore non lo scrive)", machines.SPOTS.get("Creality Falcon2 12W") == (0.06, 0.08)
      and machines.SPOTS.get("Enjoywood CEL-E10 Pro 10W") == (0.06, 0.06) and "Artilume T1-P 7W" not in machines.SPOTS)
check("C5 Enjoywood: il produttore dichiara 410 × 400 senza dire quale lato è X; nel catalogo 400 × 400 e la nota lo "
      "dice", machines.AREA_NOTE.get("Enjoywood CEL-E10 Pro 10W") == (410, 400)
      and "410" in machines.NOTES.get("Enjoywood CEL-E10 Pro 10W", ""))
nota = machines.NOTES.get("Artilume T1-P 7W", "")
check("C6 Artilume: la nota dice da dove vengono i valori e che la potenza non si legge dalla scheda",
      "scheda" in nota and "7 W" in nota and "potenza" in nota, nota)
INFO = ["[VER:1.1h.20260408:]", "[OPT:VPH,63,512]", "[MSG:Using machine:SC T1 P]"]
IMP = {k: str(v) for k, v in {20: 1, 21: 1, 22: 1, 27: 2, 30: 1000, 31: 0, 32: 1, 100: 80, 101: 80, 110: 10000,
                              111: 10000, 120: 200, 121: 200, 130: 150, 131: 200}.items()}
ident = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=INFO, settings=IMP)
check("C7 la scheda vera della richiesta ora è riconosciuta: Artilume T1-P 7W (prima «Laser GRBL 150×200»)",
      ident.vendor == "Artilume" and ident.model == "Artilume T1-P 7W" and ident.rx_buffer == 512, (ident.vendor, ident.model))
prof = machines.base_profile(ident)
check("C8 il profilo di partenza ha il piano 150 × 200 e 7 W", (prof.bed_x, prof.bed_y) == (150, 200)
      and "7" in str(prof.optical_power), (prof.bed_x, prof.bed_y, prof.optical_power))
altra = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20260408:]", "[OPT:VPH,63,512]"],
                          settings=IMP)
check("C9 la stessa scheda senza la riga «SC T1 P» non viene presa per un'Artilume per la sola area",
      altra.vendor != "Artilume")
mks = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20220101:]", "[OPT:VPH,63,512]",
                                                                      "[MSG:Using machine:MKS DLC32]"],
                        settings={**IMP, 130: "400", 131: "400"})
check("C10 una scheda Makerbase resta Makerbase", mks.vendor == "Makerbase", mks.vendor)
falcon = machines.identify(banner=("Grbl 1.1f ['$' for help]",), info=["[VER:1.1f.20230414:CREALITY]", "[OPT:V,15,254]"],
                           settings={**IMP, 130: "400", 131: "415"})
check("C11 una Creality 400 × 415: fra i modelli proposti c'è anche la Falcon2 12W, insieme a quelli di prima",
      falcon.vendor == "Creality" and "Creality Falcon2 12W" in ([falcon.model] + list(falcon.candidates))
      and "Creality Falcon2 22W / 40W" in ([falcon.model] + list(falcon.candidates)), (falcon.model, falcon.candidates))
algo = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20230801:ALGOLASER]", "[OPT:VPH,63,512]"],
                         settings={**IMP, 130: "400", 131: "400", 110: "20000", 111: "20000"})
check("C13 una scheda AlgoLaser 400 × 400 resta riconosciuta come Alpha 22W, come prima (la DIY KIT MK3, aggiunta "
      "dalla sola pagina del produttore, si sceglie dall'elenco)", algo.vendor == "AlgoLaser"
      and algo.model == "AlgoLaser Alpha 22W", (algo.vendor, algo.model, algo.candidates))
u1 = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=INFO, settings={**IMP, 130: "200", 131: "150",
                                                                                   110: "7000", 111: "7000"})
check("C14 la scheda della T1-P resta T1-P anche ora che c'è la U1 (stessa area con i lati scambiati), con i lati "
      "in un verso e nell'altro", ident.model == "Artilume T1-P 7W" and u1.model == "Artilume T1-P 7W",
      (ident.model, u1.model))
K1 = "Acmer K1 (2,5W / 3,5W / 7W / 12W)"
check("C15 punto del laser: per le tre voci prese dalla sola pagina il produttore non lo scrive, resta quello comune",
      "AlgoLaser DIY KIT MK3 15W" not in machines.SPOTS and "Artilume U1" not in machines.SPOTS and K1 not in machines.SPOTS)
check("C16 le tre voci «solo dall'elenco» sono nel catalogo e sceglibili",
      machines.SOLO_ELENCO == {"AlgoLaser DIY KIT MK3 15W", "Artilume U1", K1} and all(n in names for n in machines.SOLO_ELENCO))
s1 = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20240101:ACMER]", "[OPT:VPH,63,512]"],
                       settings={**IMP, 130: "130", 131: "130", 110: "10000", 111: "10000"})
k1 = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20240101:ACMER]", "[OPT:VPH,63,512]"],
                       settings={**IMP, 130: "150", 131: "150", 110: "10000", 111: "10000"})
check("C17 una scheda Acmer 130 × 130 resta riconosciuta come S1, come prima; una Acmer 150 × 150 (area che prima non "
      "aveva nessun modello) viene proposta come K1", s1.model == "Acmer S1 (2,5W / 3,5W / 6W)" and k1.model == K1,
      (s1.model, s1.candidates, k1.model, k1.candidates))
check("C18 per la K1 nessun comando particolare inventato: aria, G55 e note sono quelli comuni",
      K1 not in machines.NO_G55 and K1 not in machines.NOTES and K1 not in getattr(machines, "AIR_ON", {}))
vero = machines.SOLO_ELENCO
machines.SOLO_ELENCO = frozenset()
try:
    g1 = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=INFO, settings=IMP)
    g2 = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=["[VER:1.1h.20230801:ALGOLASER]", "[OPT:VPH,63,512]"],
                           settings={**IMP, 130: "400", 131: "400", 110: "20000", 111: "20000"})
finally:
    machines.SOLO_ELENCO = vero
check("F2 guasto voluto (senza «solo dall'elenco»): la T1-P e l'Alpha 22W non sono più riconosciute da sole — le "
      "prove C7, C13 e C14 lo vedono", g1.model != "Artilume T1-P 7W" and g2.model != "AlgoLaser Alpha 22W",
      (g1.model, g2.model))
manca = []
for lg in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
    chiave = [k for k in cat if k.startswith("Artilume T1-P: area 150 × 200 mm")]
    if len(chiave) != 1 or not cat[chiave[0]] or cat[chiave[0]] == chiave[0] or "7" not in cat[chiave[0]]:
        manca.append(lg)
check("C12 la nota dell'Artilume è tradotta nelle cinque lingue", not manca, manca)
# guasto voluto: senza la parola chiave della scheda, la T1-P torna a non essere riconosciuta
veri = machines.VENDORS
machines.VENDORS = tuple(v for v in veri if v[0] != "Artilume")
try:
    rotta = machines.identify(banner=("Grbl 1.1h ['$' for help]",), info=INFO, settings=IMP)
finally:
    machines.VENDORS = veri
check("F1 tolta la parola chiave «SC T1», la scheda non viene più riconosciuta: la prova C7 lo vede",
      rotta.model != "Artilume T1-P 7W" or rotta.vendor != "Artilume", (rotta.vendor, rotta.model))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
