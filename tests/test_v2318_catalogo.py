# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: catalogo, richieste di laser nuovi del 14–16/12/2026.

Entra solo ciò che ha una fonte del produttore: LUNYEE 4040 (pagina ufficiale lunyeecnc.com, tabella delle
caratteristiche: 400 × 400 mm, 5,5 e 10 W, 0,07 × 0,07 mm, 10 000 mm/min, GRBL 1.1f). Solo elenco: senza i dati di una
scheda vera non toglie il posto ad altri modelli nel riconoscimento automatico.
Restano fuori (niente fonte ufficiale o non GRBL certo): NEJE E40 (è un modulo, la macchina del rapporto ha una MKS
DLC32), LaserPecker LX2 (firmware non dichiarato), LDHTHOPI DM1, Elidor
Z6, Creality «Laser Module» per Ender (Marlin), «TTS 80 W» (modello non scritto).
Uso: python tests/test_v2318_catalogo.py
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from freelasercut import laser_request as lr  # noqa: E402
from freelasercut import machines  # noqa: E402

results = []
NOME = "LUNYEE 4040 (5,5W / 10W)"


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


voce = next((c for c in machines.CATALOG if c[0] == NOME), None)
check("L1 LUNYEE 4040 nel catalogo con i valori della pagina ufficiale",
      voce == (NOME, "LUNYEE", 400, 400, "5,5–10 W", 10000), voce)
p = machines.preset_profile(NOME)
check("L2 profilo: 400 × 400 mm, 10 000 mm/min, punto 0,07 × 0,07 mm",
      (p.bed_x, p.bed_y, p.max_rate_x, p.max_rate_y, p.spot_x_mm, p.spot_y_mm) == (400, 400, 10000, 10000, 0.07, 0.07),
      (p.bed_x, p.bed_y, p.max_rate_x, p.spot_x_mm))
check("L3 fonte scritta (pagina del produttore) e voce «solo elenco»",
      machines.SOURCES.get(NOME, "").startswith("https://www.lunyeecnc.com/") and NOME in machines.SOLO_ELENCO)
check("L4 nomi unici nel catalogo", len(machines.CATALOG) == len({c[0] for c in machines.CATALOG}))
check("L5 «Forse c'è già» la propone a chi scrive Lunyee 4040; non la propone per marche o codici diversi",
      lr.known("Lunyee", "4040") == [NOME] and lr.known("LUNYEE", "4040 Pro 10W") == [NOME]
      and NOME not in lr.known("Acmer", "4040") and NOME not in lr.known("Ortur", "") and lr.known("Lunyee", "") == [])
ident = machines.identify(banner=("Grbl 1.1f ['$' for help]",), info=["[VER:1.1f.20230101:]", "[OPT:VZ,15,128]"],
                          settings={30: "1000", 32: "1", 110: "10000", 111: "10000", 120: "1000", 121: "1000",
                                    130: "400", 131: "400"})
check("L6 una scheda GRBL 400 × 400 senza marca scritta non viene presa per una LUNYEE (solo elenco)",
      ident.model != NOME, (ident.vendor, ident.model))
with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as fh:
    sito = fh.read()
check("L7 il sito la elenca fra i laser compatibili", "<b>LUNYEE</b><span>4040 5,5W / 10W</span>" in sito)
# 0.24.0: l'Acmer S2 Pro è entrata: la pagina del produttore ora dà i dati e un rapporto (625F) ha la scheda vera
FUORI = ("E40", "LX2", "LDHTHOPI", "Elidor", "Ender", "TTS 80")
check("L8 nessuna voce per le richieste senza fonte ufficiale (NEJE E40, LaserPecker LX2, LDHTHOPI, "
      "Elidor Z6, modulo per Ender, TTS 80 W)", not [c[0] for c in machines.CATALOG if any(f.lower() in c[0].lower()
                                                                                          for f in FUORI)])

print(f"\n{sum(results)}/{len(results)} superati", flush=True)
sys.exit(0 if all(results) else 1)
