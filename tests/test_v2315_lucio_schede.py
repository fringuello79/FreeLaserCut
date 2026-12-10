# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: le quattro schede nuove di Lucio.

- sposta_test_materiale: dove mettere il test materiale sul piano (domanda arrivata con i rapporti del 9/12);
- contorno_dopo_riempimento: «Ripassa il contorno dopo il riempimento», dalla 0.23.15 per tutti;
- linea_dritta_bordo: strumento Linea, guida con Maiusc e aggancio ai bordi;
- ore_laser_manutenzione: ore di lavoro del laser e promemoria di manutenzione (richiesta di Costanzo).

L1 domande vere nelle tre lingue di Lucio → la scheda giusta.   L2 stesse schede, stesso ordine, senza doppioni.
L3 i comandi citati esistono nel programma, scritti così.   L4 nelle risposte i comandi hanno il nome che la persona
vede nella sua lingua.   L5 parole senza senso → «non so».   F. guasto voluto.
Uso: python tests/test_v2315_lucio_schede.py
"""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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


NUOVE = ["sposta_test_materiale", "contorno_dopo_riempimento", "linea_dritta_bordo", "ore_laser_manutenzione"]
VERE = {
    "it": (("come sposto il test materiale in un altro punto del piano?", "il test materiale parte sempre dallo stesso angolo"),
           ("come ripasso il contorno dopo il riempimento?", "vorrei riempimento e linea sullo stesso livello"),
           ("come faccio a fare una linea perfettamente orizzontale?", "la linea non si aggancia al bordo del rettangolo"),
           ("c'è un contatore delle ore totali di lavoro del laser?", "vorrei un promemoria per la pulizia della lente",
            "posso vedere le ore di incisione e le ore di taglio?")),
    "en": (("how do I move the material test to another place on the bed?",),
           ("how do I go over the outline after the fill?", "fill and line on the same layer"),
           ("how can I draw a perfectly horizontal line?", "the line does not snap to the edge of the rectangle"),
           ("is there a counter of the total laser work hours?", "I would like a reminder to clean the lens")),
    "de": (("wie verschiebe ich den Materialtest an eine andere Stelle?",),
           ("wie fahre ich die Kontur nach der Füllung nach?", "Füllung und Linie auf derselben Ebene"),
           ("wie zeichne ich eine genau waagerechte Linie?", "die Linie rastet nicht an der Kante ein"),
           ("gibt es einen Zähler für die Arbeitsstunden des Lasers?", "ich möchte eine Erinnerung zum Reinigen der Linse")),
}


def prima_scheda(lg, domanda):
    esito, schede = Lucio(lingua=lg).rispondi(domanda)
    return esito, (schede[0]["id"] if schede else None)


for lg, gruppi in VERE.items():
    male = []
    for attesa, domande in zip(NUOVE, gruppi):
        for d in domande:
            e, sid = prima_scheda(lg, d)
            if e != "risposta" or sid != attesa:
                male.append((d, e, sid))
    check(f"L1 [{lg}] le domande vere hanno la loro scheda", not male, male)
ids = [[s["id"] for s in m_.SCHEDE] for m_ in (schede_it, schede_en, schede_de)]
check("L2 le tre schede ci sono nelle tre lingue, nello stesso ordine, senza doppioni",
      all(n in ids[0] for n in NUOVE) and ids[0] == ids[1] == ids[2] and len(set(ids[0])) == len(ids[0]))


def nuove(m_):
    return [s for s in m_.SCHEDE if s["id"] in NUOVE]


sorgenti = ""
for base, _dirs, files in os.walk(os.path.join(ROOT, "freelasercut")):
    if "lucio" in base:
        continue
    for f in files:
        if f.endswith(".py"):
            sorgenti += open(os.path.join(base, f), encoding="utf-8").read()
mancano = [(m_.__name__[-2:], r) for m_ in (schede_it, schede_en, schede_de) for s in nuove(m_) for r in s["refs"]
           if r.startswith("T:") and ('"' + r[2:] + '"') not in sorgenti]
check("L3 i comandi citati dalle schede esistono nel programma, scritti così", not mancano, mancano)
cat = {lg: json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
       for lg in ("en", "de")}
male, citati = [], 0
it_per_id = {s["id"]: s for s in nuove(schede_it)}
for lg, m_ in (("en", schede_en), ("de", schede_de)):
    for s in nuove(m_):
        for r in s["refs"]:
            if ("«" + r[2:] + "»") not in it_per_id[s["id"]]["risposta"]:
                continue  # in italiano è detto a parole (per esempio il suggerimento di un pulsante con sola icona)
            citati += 1
            nome = cat[lg].get(r[2:])
            if not nome or ("«" + nome + "»") not in s["risposta"]:
                male.append((lg, s["id"], r))
check("L4 i comandi che la risposta italiana cita fra «» hanno, in inglese e in tedesco, il nome che la persona vede",
      not male and citati >= 22, (citati, male))
senza_senso = [prima_scheda(lg, d)[0] for lg, d in (("it", "xyzzy plugh"), ("en", "blorf zzyx"), ("de", "blorf zzyx"))]
check("L5 parole senza senso: Lucio dice che non sa, in tutte e tre le lingue", senza_senso == ["non_so"] * 3, senza_senso)

# guasto voluto: tolta la scheda della linea, la domanda non trova più la sua risposta
tolta = [s for s in schede_it.SCHEDE if s["id"] == "linea_dritta_bordo"][0]
schede_it.SCHEDE.remove(tolta)
try:
    e, sid = prima_scheda("it", "come faccio a fare una linea perfettamente orizzontale?")
finally:
    schede_it.SCHEDE.append(tolta)
check("F1 senza la scheda nuova la domanda sulla linea orizzontale non ha più quella risposta: la prova L1 lo vede",
      sid != "linea_dritta_bordo", (e, sid))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
