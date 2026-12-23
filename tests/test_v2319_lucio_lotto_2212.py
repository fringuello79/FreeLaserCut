# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: sei schede nuove di Lucio (strumento Misura, aprire un file ricevuto, risoluzione della
telecamera, velocità in mm/s, salvare il progetto, antivirus) e domande in più per telefono, Forbici, «Solo gli
oggetti selezionati», macchine con un sistema proprio, donazioni e versione, recupero, Wi-Fi, rapporto.
Dalle domande senza risposta dei lotti del 21 e 22/12.

L1 le domande vere, scritte come le hanno scritte, nelle tre lingue → la scheda giusta.
L1b le schede vicine rispondono ancora alle loro domande.   L2 stesse schede, stesso ordine, senza doppioni.
L3 parole senza senso → nessuna delle schede nuove.   L4 il telefono dice di non aprire il sito.
F guasto voluto: una scheda tolta, la prova se ne accorge.
Uso: python tests/test_v2319_lucio_lotto_2212.py
"""
import importlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from freelasercut.lucio import motore, schede_de, schede_en, schede_it  # noqa: E402
from freelasercut.lucio.motore import Lucio  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


NUOVE = ["misura_strumento", "apri_ricevuto", "camera_risoluzione", "unita_velocita", "salva_progetto", "antivirus"]
TOCCATE = NUOVE + ["telefono", "forbici", "solo_una_parte", "sistema_proprio", "gratis", "recupero", "wifi", "rapporto"]
VERE = {
    "it": (
        ("vorrei aprire un progetto che mi hanno inviato su messanger", "apri_ricevuto"),
        ("Si puo fare in modo che il pulsante solo gli oggetti selezionati resti sempre attivo?", "solo_una_parte"),
        ("non riesco a impostare la risoluzione per la fotocamera integrata del sculfun e 1 in modalita massima",
         "camera_risoluzione"),
        ("sto provando a collegare il telefono ma se vado sulla pagina freelasercut , mi fa vedere tutto il sito e non il "
         "programma come devo fare", "telefono"),
        ("quotare l'oggetto è possibile?", "misura_strumento"),
        ("sarebbe utile lo strumento gomma tipo quello di gimp per cancellare solo una parte di curva", "forbici"),
        ("come si misura un oggetto", "misura_strumento"), ("posso usare la velocità in mm/s", "unita_velocita"),
        ("come salvo il progetto", "salva_progetto"), ("l'antivirus dice che c'è un virus", "antivirus"),
        ("è compatibile con xtool m1", "sistema_proprio"), ("funziona con ender 3 marlin", "sistema_proprio"),
        ("come posso fare una donazione", "gratis"), ("quale versione ho installato", "gratis"),
        ("ho perso il lavoro dopo un crash", "recupero"), ("il wifi mi dà errore alla fine", "wifi")),
    "en": (
        ("how do i open a file i was sent", "apri_ricevuto"), ("how do i measure an object", "misura_strumento"),
        ("i can't set the camera resolution", "camera_risoluzione"), ("can i use speed in mm/s", "unita_velocita"),
        ("how do i save the project", "salva_progetto"), ("the antivirus says there is a virus", "antivirus"),
        ("on the phone i see the website not the program", "telefono"), ("is there an eraser tool", "forbici"),
        ("does it work with xtool m1", "sistema_proprio"), ("how can i donate", "gratis")),
    "de": (
        ("wie öffne ich eine datei die mir geschickt wurde", "apri_ricevuto"), ("wie messe ich ein objekt", "misura_strumento"),
        ("ich kann die kameraauflösung nicht einstellen", "camera_risoluzione"),
        ("kann ich die geschwindigkeit in mm/s verwenden", "unita_velocita"),
        ("wie speichere ich das projekt", "salva_progetto"), ("der virenscanner sagt es ist ein virus", "antivirus"),
        ("auf dem handy sehe ich die website nicht das programm", "telefono"), ("gibt es einen radiergummi", "forbici"),
        ("geht es mit xtool m1", "sistema_proprio"), ("wie kann ich spenden", "gratis")),
}
VICINE = {"it": (("controllare dal telefono", "telefono"), ("funzione forbici", "forbici"),
                 ("come taglio una linea in due", "spezza"), ("importare un svg", "importa"), ("misure esatte", "misure"),
                 ("mettere due pezzi a 5 mm", "distanza"), ("windows blocca l'installazione", "installazione"),
                 ("dove imposto il baud rate", "baud"), ("ho chiuso senza salvare", "recupero"),
                 ("si può esportare in dxf", "esporta"), ("le misure sul legno sono sbagliate", "misure_sbagliate"),
                 ("non riesco a calibrare la camera", "calibra_camera"), ("come aggiorno", "aggiornare"),
                 ("aprire un progetto senza perdere quello che ho", "importa_progetto"),
                 ("incido solo quello che ho selezionato", "solo_una_parte"), ("funziona con un laser a fibra", "galvo"),
                 ("il programma è gratis", "gratis"), ("collegare il laser in wifi", "wifi")),
          "en": (("trim lines", "forbici"), ("control from the phone", "telefono"), ("is the program free", "gratis")),
          "de": (("linien zuschneiden", "forbici"), ("vom handy steuern", "telefono"))}


def prima(lg, domanda):
    esito, schede = Lucio(lingua=lg).rispondi(domanda)
    return esito, (schede[0]["id"] if schede else None)


male = [(lg, d, prima(lg, d)) for lg, coppie in VERE.items() for d, attesa in coppie if prima(lg, d) != ("risposta", attesa)]
check("L1 le domande vere nelle tre lingue hanno la loro scheda", not male, male)
male = [(lg, d, prima(lg, d)) for lg, coppie in VICINE.items() for d, attesa in coppie if prima(lg, d) != ("risposta", attesa)]
check("L1b le schede vicine rispondono ancora alle loro domande", not male, male)
ids = [[s["id"] for s in m_.SCHEDE] for m_ in (schede_it, schede_en, schede_de)]
check("L2 le schede nuove ci sono nelle tre lingue, nello stesso ordine, senza doppioni",
      all(n in ids[0] for n in NUOVE) and ids[0] == ids[1] == ids[2] and len(set(ids[0])) == len(ids[0]))
doppie = [(m_.__name__, s["id"]) for m_ in (schede_it, schede_en, schede_de) for s in m_.SCHEDE
          if s["id"] in TOCCATE and len(set(s["domande"])) != len(s["domande"])]
check("L2b nessuna domanda scritta due volte nelle schede nuove o toccate", not doppie, doppie)
strane = [prima(lg, d) for lg, d in (("it", "zorpo flimbo garunda"), ("en", "blorf quix zanderwomp"), ("de", "krumpf zwibbel")) ]
check("L3 parole senza senso: nessuna scheda", all(sid is None for _e, sid in strane), strane)
tel = {lg: next(s for s in m_.SCHEDE if s["id"] == "telefono")["risposta"]
       for lg, m_ in (("it", schede_it), ("en", schede_en), ("de", schede_de))}
check("L4 la scheda del telefono dice che non è il sito e parla del codice QR",
      "sito" in tel["it"] and "QR" in tel["it"] and "website" in tel["en"] and "QR" in tel["en"] and "Website" in tel["de"])
vecchie = schede_it.SCHEDE
schede_it.SCHEDE = [s for s in vecchie if s["id"] != "misura_strumento"]
try:
    importlib.reload(motore)
    g = motore.Lucio(lingua="it").rispondi("quotare l'oggetto è possibile?")
    trovata = bool(g[1]) and g[1][0]["id"] == "misura_strumento"
finally:
    schede_it.SCHEDE = vecchie
    importlib.reload(motore)
check("F guasto: scheda nuova tolta → la domanda non la trova più, la prova se ne accorge", not trovata)
print(f"{sum(results)}/{len(results)} superati", flush=True)
esci(0 if all(results) else 1)
