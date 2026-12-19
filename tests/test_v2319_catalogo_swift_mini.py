# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: Atomstack Swift Mini nel catalogo (richiesta LASER-20261218-1239-734A, con le impostazioni lette
dalla scheda dell'utente: «AAS11A0090-CM-V1.01», Machine: SWIFT_MINI, $130=135, $131=145, $110=$111=10000).

Fonte: pagina ufficiale Atomstack (https://atomstack.com/en-eu/products/atomstack-swift-mini-laser-engraver, letta il
18/12/2026): area 135 × 145 mm, diodo da 3,5 W. Velocità: quella della scheda (la pagina non la dichiara).
(A) voce e fonte; (B) profilo pronto; (C) la scheda vera dell'utente viene riconosciuta (solo dall'area, quindi con
affidabilità media e l'avviso); (D) guasto voluto: area scambiata, la prova C se ne accorge.
Uso: python tests/test_v2319_catalogo_swift_mini.py
"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from freelasercut import machines as M  # noqa: E402

NOME = "Atomstack Swift Mini 3,5W"
ATTESO = (NOME, "Atomstack", 135, 145, "3,5 W", 10000)


def voce():
    righe = [c for c in M.CATALOG if c[0] == NOME]
    return righe[0] if len(righe) == 1 else None


# ------------------------------------------------------------------ A
check("A1 una voce sola con i dati della pagina ufficiale e della scheda", voce() == ATTESO, voce())
check("A2 fonte scritta: pagina Atomstack in https",
      M.SOURCES.get(NOME) == "https://atomstack.com/en-eu/products/atomstack-swift-mini-laser-engraver", M.SOURCES.get(NOME))
check("A3 nel catalogo che vede l'utente", NOME in M.catalog_names())
check("A4 le due Swift grandi non sono cambiate", [c for c in M.CATALOG if c[0] in ("Atomstack Swift 7W", "Atomstack Swift 12W")]
      == [("Atomstack Swift 7W", "Atomstack", 300, 300, "7 W", 10000), ("Atomstack Swift 12W", "Atomstack", 300, 300, "12 W", 10000)])

# ------------------------------------------------------------------ B
p = M.preset_profile(NOME)
check("B1 area 135 × 145 mm", (p.bed_x, p.bed_y) == (135.0, 145.0), (p.bed_x, p.bed_y))
check("B2 velocità massima 10000 mm/min (dalla scheda)", (p.max_rate_x, p.max_rate_y) == (10000.0, 10000.0))
check("B3 modo laser e potenza 0–1000", p.laser_mode and p.s_max == 1000.0, (p.laser_mode, p.s_max))

# ------------------------------------------------------------------ C la scheda vera dell'utente
SCHEDA = {0: "1", 1: "150", 22: "1", 30: "1000", 32: "1", 110: "10000", 111: "10000", 120: "1000", 121: "1000",
          130: "135", 131: "145", 132: "65"}
INFO = ["[VER:AAS11A0090-CM-V1.01.Oct 18 2025:,Machine:SWIFT_MINI]", "[OPT:MHSW,3000,4096]"]


def riconosci():
    return M.identify(banner=("Grbl 1.1f ['$' for help]",), info=INFO, settings=SCHEDA)


i = riconosci()
check("C1 la scheda dell'utente porta a questa voce", i.model == NOME, (i.vendor, i.model, i.candidates))
check("C2 riconosciuta solo dall'area: affidabilità media e avviso «controlla»",
      getattr(i, "confidence", "") == "media" and any("solo dall'area" in t for _k, t in i.notes), (i.confidence, i.notes))

# ------------------------------------------------------------------ D guasto voluto
vero = M.CATALOG
M.CATALOG = [(n, v, 145, 135, w, f) if n == NOME else (n, v, x, y, w, f) for n, v, x, y, w, f in vero]
check("D1 guasto: con X e Y scambiati la voce non coincide più (la prova A1 se ne accorge)", voce() != ATTESO)
M.CATALOG = vero
check("D2 rimesso com'era", voce() == ATTESO)

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.exit(0 if ok == len(results) else 1)
