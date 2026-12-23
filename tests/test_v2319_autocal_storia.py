# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: storia delle calibrazioni della camera del piano (core/autocal_lavori.py).

Il dato: i file della calibrazione sul PC. `camera.json` è quella in uso, `camera_prima.json` quella messa da parte,
`camera_storia/NNNNNN-impronta.json` le ultime usate, nell'ordine in cui sono entrate in uso (stesso contenuto = una
voce sola).
Strade che lo cambiano: «Usa questa» e il giro della testa (sostituisci), «Torna alla calibrazione precedente» /
«Recupera la calibrazione successiva» (riprendi), «Scegli una calibrazione…» (scegli), l'apertura della finestra
(storia: mette in elenco quella in uso, anche se fatta con un altro modo di calibrare).
Invarianti: una calibrazione rimessa torna identica byte per byte; quella che esce dall'uso resta sempre da parte;
la storia non supera il numero previsto; un guasto nella storia non ferma mai «Usa questa»; il pulsante dice
«successiva» solo quando quella da parte è entrata in uso dopo quella di adesso.
Uso: python tests/test_v2319_autocal_storia.py
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.core import autocal_lavori as AL  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED = (400.0, 400.0)


def modello(dx):
    """Una calibrazione valida, diversa per ogni dx (solo prospettiva)."""
    g = np.array([(x, y) for x in (20.0, 200.0, 380.0) for y in (20.0, 200.0, 380.0)])
    return CC.fit(g, g * 2.0 + np.array([100.0 + dx, 50.0]), BED, (1280, 720))


def letto(p):
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def nuova():
    return os.path.join(tempfile.mkdtemp(prefix="flc_storia_"), "camera.json")


# ------------------------------------------------------------------ S1–S3: usa, torna, recupera
f = nuova()
AL.sostituisci(f, modello(0), {"method": "testa", "grossolana": {"viste": 20}})
t_a = letto(f)
AL.sostituisci(f, modello(7), {"method": "dai lavori", "dai_lavori": {"come": "da sola"}})
t_b = letto(f)
v = AL.storia(f)
check("S1 giro e poi primo lavoro: nella storia due voci in ordine, la seconda in uso e la prima da parte; il "
      "pulsante resta «Torna alla calibrazione precedente»", [x["metodo"] for x in v] == ["testa", "dai lavori"]
      and [x["in_uso"] for x in v] == [False, True] and [x["da_parte"] for x in v] == [True, False]
      and v[0]["grossolana"] and v[1]["come"] == "da sola" and not AL.da_parte_e_successiva(f), v)
AL.riprendi(f)
check("S2 «Torna alla calibrazione precedente»: in uso quella del giro, identica byte per byte; quella affinata è da "
      "parte, intatta; il pulsante diventa «Recupera la calibrazione successiva»", letto(f) == t_a
      and letto(AL.file_prima(f)) == t_b and AL.da_parte_e_successiva(f) and len(AL.storia(f)) == 2,
      AL.storia(f))
AL.riprendi(f)
check("S3 «Recupera la calibrazione successiva»: torna quella affinata, identica; il pulsante torna «Torna alla "
      "calibrazione precedente»; la storia ha sempre due voci", letto(f) == t_b and letto(AL.file_prima(f)) == t_a
      and not AL.da_parte_e_successiva(f) and len(AL.storia(f)) == 2)

# ------------------------------------------------------------------ S4–S6: scegli dall'elenco
AL.sostituisci(f, modello(11), {"method": "dai lavori", "dai_lavori": {"come": "usa questa"}})
t_c = letto(f)
v = AL.storia(f)
check("S4 terza calibrazione: tre voci, l'ultima in uso", len(v) == 3 and v[-1]["in_uso"] and v[1]["da_parte"], v)
ok = AL.scegli(f, v[0]["nome"])
check("S5 «Scegli una calibrazione…» sulla più vecchia: torna in uso identica, quella di adesso va da parte, il "
      "pulsante dice «successiva»; nessuna voce in più", ok and letto(f) == t_a and letto(AL.file_prima(f)) == t_c
      and AL.da_parte_e_successiva(f) and len(AL.storia(f)) == 3, AL.storia(f))
check("S6 scegliere quella già in uso non cambia niente; un nome che non c'è nemmeno",
      AL.scegli(f, [x for x in AL.storia(f) if x["in_uso"]][0]["nome"]) is False
      and AL.scegli(f, "000099-nonesiste.json") is False and AL.scegli(f, "../camera_prima.json") is False
      and letto(f) == t_a and letto(AL.file_prima(f)) == t_c)
AL.riprendi(f)
check("S6b dopo la scelta, lo stesso pulsante rimette quella di prima della scelta", letto(f) == t_c)

# ------------------------------------------------------------------ S7: PC che ha già due calibrazioni, senza storia
g = nuova()
modello(0).save(g, {"method": "testa", "created": "2026-12-20 20:43"})
modello(7).save(AL.file_prima(g), {"method": "dai lavori", "created": "2026-12-20 20:45"})
check("S7 PC senza storia, tornato indietro per errore (in uso quella delle 20:43, da parte quella delle 20:45): il "
      "pulsante dice subito «Recupera la calibrazione successiva» e l'elenco le ha tutte e due in ordine",
      AL.da_parte_e_successiva(g) and [x["quando"][-5:] for x in AL.storia(g)] == ["20:43", "20:45"], AL.storia(g))
h = nuova()
modello(7).save(h, {"method": "dai lavori", "created": "2026-12-20 20:45"})
modello(0).save(AL.file_prima(h), {"method": "testa", "created": "2026-12-20 20:43"})
check("S7b PC senza storia nel verso normale: «Torna alla calibrazione precedente», elenco in ordine",
      not AL.da_parte_e_successiva(h) and [x["quando"][-5:] for x in AL.storia(h)] == ["20:43", "20:45"])
k = nuova()
check("S7c nessuna calibrazione: elenco vuoto, nessun errore", AL.storia(k) == [] and not AL.da_parte_e_successiva(k))
AL.sostituisci(k, modello(3), {"method": "testa"})
check("S7d prima calibrazione in assoluto (da parte c'è solo il segno «nessuna»): una voce sola",
      len(AL.storia(k)) == 1 and not AL.da_parte_e_successiva(k))

# ------------------------------------------------------------------ S8: limite e doppioni
m = nuova()
for i in range(AL.STORIA_QUANTE + 5):
    AL.sostituisci(m, modello(20 + i), {"method": "dai lavori", "n": i})
v = AL.storia(m)
check("S8 diciassette calibrazioni di fila: ne restano %d, le più nuove, in ordine; quella in uso è l'ultima"
      % AL.STORIA_QUANTE, len(v) == AL.STORIA_QUANTE and v[-1]["in_uso"]
      and [x["nome"] for x in v] == sorted(x["nome"] for x in v)
      and json.loads(letto(os.path.join(AL.cartella_storia(m), v[0]["nome"])))["n"] == 5, len(v))
prima_n = len(AL.storia(f))
for _ in range(4):
    AL.riprendi(f)
    AL.storia(f)
check("S8b avanti e indietro quattro volte: nessuna voce doppia", len(AL.storia(f)) == prima_n, len(AL.storia(f)))

# ------------------------------------------------------------------ S9: guasti messi apposta
x = nuova()
AL.sostituisci(x, modello(0), {"method": "testa"})
with open(os.path.join(AL.cartella_storia(x), "000050-rotto00000.json"), "w", encoding="utf-8") as fh:
    fh.write("{ non è json")
with open(os.path.join(AL.cartella_storia(x), "000051-vuoto00000.json"), "w", encoding="utf-8") as fh:
    fh.write(json.dumps({"nessuna": True}))
check("S9 guasto: file rovinati nella cartella della storia: saltati, l'elenco resta giusto", len(AL.storia(x)) == 1)
y = nuova()
with open(AL.cartella_storia(y), "w", encoding="utf-8") as fh:
    fh.write("al posto della cartella c'è un file")
AL.sostituisci(y, modello(0), {"method": "testa"})
AL.sostituisci(y, modello(7), {"method": "dai lavori"})
t_y = letto(y)
AL.riprendi(y)
AL.riprendi(y)
check("S9b guasto: la cartella della storia non si può creare: «Usa questa» e «Torna…» funzionano lo stesso, "
      "l'elenco è vuoto e il pulsante resta «Torna alla calibrazione precedente»", letto(y) == t_y
      and AL.storia(y) == [] and not AL.da_parte_e_successiva(y) and AL.c_e_prima(y))

print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
sys.exit(0 if all(results) else 1)
