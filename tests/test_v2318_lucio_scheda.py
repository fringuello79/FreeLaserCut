# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: scheda nuova di Lucio «calibrare la camera del piano con il puntino (e le misure della macchina)»,
dalle domande senza risposta LUCIO-20261215-1142-D09A e LUCIO-20261215-1758-614F (lotto 16/12, D);
schede «esportare o importare la libreria dei materiali» e «I miei siti» per le due funzioni nuove.

L1 domande vere nelle tre lingue di Lucio → la scheda giusta.   L2 stesse schede, stesso ordine, senza doppioni.
L3 parole senza senso → nessuna di queste schede.   F. guasto voluto: una scheda tolta, la prova se ne accorge.
Uso: python tests/test_v2317_lucio_schede.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from freelasercut.lucio import schede_de, schede_en, schede_it  # noqa: E402
from freelasercut.lucio.motore import Lucio  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


NUOVE = ["calibra_piano_puntino", "materiali_esporta", "miei_siti", "riferimento_tutto", "frecce_bordo"]
VERE = {
    "it": (("comando per calibratura misure piano con puntino",
            "calibrare le misure del piano con il puntino"),
           ("come faccio a esportare la libreria dei materiali?", "ho cambiato computer, come porto i miei materiali?",
            "posso importare i materiali di un amico?"),
           ("come aggiungo un sito che uso spesso?", "si può importare il file scaricato da un sito?"),
           ("se tolgo incidi dal livello della dima la scritta si sposta", "con l'origine utente spengo un livello e mi sposta tutto"),
           ("perché la freccia non va più avanti?", "dice già al bordo")),
    "en": (("calibrate the bed with the dot",),
           ("how do I export my material library?", "move my materials to a new computer"),
           ("how do I add a website I use often?",),
           ("if i turn off a layer the drawing moves",),
           ("why does the arrow not go further?",)),
    "de": (("arbeitsfläche mit dem punkt kalibrieren",),
           ("wie exportiere ich meine materialbibliothek?",),
           ("wie füge ich eine website hinzu, die ich oft nutze?",),
           ("wenn ich eine ebene ausschalte, verschiebt sich die zeichnung",),
           ("warum fährt der pfeil nicht weiter?",)),
}
# le schede vicine devono restare la prima risposta alle loro domande
VICINE = {"it": (("la camera non vede il puntino", "calibra_camera"), ("non riesco a calibrare la camera", "calibra_camera"),
                 ("le misure sul legno sono sbagliate", "misure_sbagliate"),
                 ("la testa sbatte durante la calibrazione della camera", "calibrazione_finecorsa"),
                 ("come salvo i valori trovati col test", "salva_materiale"), ("posso tagliare il pvc", "materiali"),
                 ("creare una scatola", "scatola")),
          "en": (("the camera doesn't match the engraved spot", "calibra_camera"),),
          "de": (("der kopf stößt bei der kalibrierung an", "calibrazione_finecorsa"),)}


def prima(lg, domanda):
    esito, schede = Lucio(lingua=lg).rispondi(domanda)
    return esito, (schede[0]["id"] if schede else None)


def l1():
    male = []
    for lg, gruppi in VERE.items():
        for attesa, domande in zip(NUOVE, gruppi):
            for d in domande:
                e, sid = prima(lg, d)
                if e != "risposta" or sid != attesa:
                    male.append((lg, d, e, sid))
    return not male, male


ok, info = l1()
check("L1 le domande vere nelle tre lingue hanno la loro scheda", ok, info)
male = [(lg, d, prima(lg, d)) for lg, coppie in VICINE.items() for d, attesa in coppie if prima(lg, d) != ("risposta", attesa)]
check("L1b le schede vicine (camera, misure, finecorsa, salvare un materiale, materiali, scatola) rispondono ancora alle loro domande", not male, male)
ids = [[s["id"] for s in m_.SCHEDE] for m_ in (schede_it, schede_en, schede_de)]
check("L2 le schede nuove ci sono nelle tre lingue, nello stesso ordine, senza doppioni",
      all(n in ids[0] for n in NUOVE) and ids[0] == ids[1] == ids[2] and len(set(ids[0])) == len(ids[0]))
strane = [prima(lg, d) for lg, d in (("it", "zorpo flimbo garunda"), ("en", "blorf quix zanderwomp"))]
check("L3 parole senza senso: nessuna delle schede nuove", all(sid not in NUOVE for _e, sid in strane), strane)
vecchie = schede_it.SCHEDE
schede_it.SCHEDE = [s for s in vecchie if s["id"] != "calibra_piano_puntino"]
try:
    import importlib

    from freelasercut.lucio import motore

    importlib.reload(motore)
    ok_g = motore.Lucio(lingua="it").rispondi("calibrare le misure del piano con il puntino")
    ok_g = bool(ok_g[1]) and ok_g[1][0]["id"] == "calibra_piano_puntino"
finally:
    schede_it.SCHEDE = vecchie
    importlib.reload(motore)
check("F guasto: scheda nuova tolta → la domanda non la trova più, la prova se ne accorge", not ok_g)
print(f"{sum(results)}/{len(results)} superati", flush=True)
esci(0 if all(results) else 1)
