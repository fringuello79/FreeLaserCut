# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: la funzione principale della versione in evidenza («★» davanti al titolo nel CHANGELOG) e la
scheda di Lucio «Autocalibrazione».

N1 il lettore riconosce la stella, la toglie da titolo e riga e mette la voce fra le principali anche se non è fra le
prime due; le altre voci restano come prima.   N2 la riga della finestra Novità: stella, grassetto, cornice, già
aperta; il titolo tradotto si trova con la riga senza stella.   N3 la finestra dell'aggiornamento (note della Release
dal CHANGELOG, mostrate in Markdown) tiene la stella e il grassetto in cima.   L scheda di Lucio nelle tre lingue.
F guasti voluti.
Uso: python tests/test_v2319_novita_evidenza.py
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication, QTextBrowser  # noqa: E402

from freelasercut import novita as N  # noqa: E402
from freelasercut.lucio import schede_de, schede_en, schede_it  # noqa: E402
from freelasercut.lucio.motore import Lucio  # noqa: E402
from _uscita import esci  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


TESTO = """# Novità di FreeLaserCut

## 9.9.9 — 19/12/2026
- **Sicurezza: una cosa importante.** Testo.
- **Una correzione.** (rapporto di Rino) Testo.
- **★ Autocalibrazione della telecamera dall'alto.** Si accende in *Laser → Telecamere → Autocalibrazione…* con la
  spunta **«Attiva l'autocalibrazione»**.
- **Un'altra voce.** Testo.

## 9.9.8 — 1/12/2026
- **Voce vecchia con ★ in mezzo al titolo.** Testo.
"""
vers = N.leggi(TESTO)
voci = vers[0].voci
stella = voci[2]
check("N1 la voce con «★» è in evidenza, titolo e riga senza la stella", stella.evidenza
      and stella.titolo == "Autocalibrazione della telecamera dall'alto"
      and stella.mostrato == "Autocalibrazione della telecamera dall'alto" and "★" in stella.testo,
      (stella.titolo, stella.mostrato, stella.evidenza))
check("N1b le altre voci non sono in evidenza (anche con ★ in mezzo al titolo)",
      not any(v.evidenza for i, v in enumerate(voci) if i != 2) and not vers[1].voci[0].evidenza)
pr = N.principali(vers[0])
check("N1c «Solo le principali»: le prime due, quella di sicurezza e quella in evidenza (anche se è la terza)",
      [v.titolo for v in pr] == [voci[0].titolo, voci[1].titolo, stella.titolo], [v.titolo for v in pr])

from freelasercut.ui import dialogs_novita  # noqa: E402

r = dialogs_novita._Riga(stella, "it")
check("N2 riga in evidenza: cornice sua, stella, titolo in grassetto, spiegazione già aperta",
      r.objectName() == "novitaEvidenza" and r.findChild(type(r.testo), "novitaStella") is not None
      and "<b>" in r.testo.text() and r.aperta and r.dettaglio is not None, (r.objectName(), r.testo.text()))
r2 = dialogs_novita._Riga(voci[3], "it")
check("N2b riga normale: come prima, chiusa", r2.objectName() == "novitaRiga" and not r2.aperta
      and r2.findChild(type(r.testo), "novitaStella") is None)
check("N2c titolo tradotto trovato con la riga senza stella (inglese, tedesco, russo)",
      N.titolo_in(stella, "en") == "Auto-calibration of the overhead camera"
      and N.titolo_in(stella, "de") == "Autokalibrierung der Kamera von oben"
      and N.titolo_in(stella, "ru") == "Автокалибровка верхней камеры")

# N3: le note della Release le scrive il flusso di costruzione prendendo la sezione della versione dal CHANGELOG;
# le mostra la finestra dell'aggiornamento della versione installata con QTextBrowser.setMarkdown
import re  # noqa: E402

m = re.search(r"^## " + re.escape("9.9.9") + r"\b[^\n]*\n(.*?)(?=^## |\Z)", TESTO, re.S | re.M)
tb = QTextBrowser()
tb.setMarkdown(m.group(1).strip())
piano = tb.toPlainText()
html = tb.toHtml()
check("N3 note della Release: la voce con la stella c'è, in grassetto, con la spunta da mettere",
      "★ Autocalibrazione della telecamera dall'alto." in piano and "Attiva l'autocalibrazione" in piano
      and "font-weight:700" in html, piano[:200])
flusso = open(os.path.join(ROOT, ".github", "workflows", "installatore.yml"), encoding="utf-8").read()
check("N3b il flusso prende ancora le note dalla sezione della versione nel CHANGELOG (stessa espressione)",
      'r"^## " + re.escape(ver) + r"\\b[^\\n]*\\n(.*?)(?=^## |\\Z)"' in flusso)

# L: scheda di Lucio
DOMANDE = {"it": ("come attivo l'autocalibrazione", "la camera si calibra da sola",
                  "tornare alla calibrazione precedente della camera"),
           "en": ("auto calibration", "how do I turn on auto-calibration"),
           "de": ("autokalibrierung", "wie schalte ich die autokalibrierung ein")}
VICINE = {"it": (("la camera non vede il puntino", "calibra_camera"), ("non riesco a calibrare la camera", "calibra_camera"),
                 ("come calibro gli assi", "calibra_assi"),
                 ("calibrare il piano con il puntino", "calibra_piano_puntino")),
          "en": (("the camera doesn't match the engraved spot", "calibra_camera"),),
          "de": (("der kopf stößt bei der kalibrierung an", "calibrazione_finecorsa"),)}


def prima(lg, d):
    e, s = Lucio(lingua=lg).rispondi(d)
    return e, (s[0]["id"] if s else None)


male = [(lg, d, prima(lg, d)) for lg, dd in DOMANDE.items() for d in dd if prima(lg, d) != ("risposta", "autocalibrazione")]
check("L1 le domande sull'autocalibrazione nelle tre lingue trovano la scheda", not male, male)
male = [(lg, d, prima(lg, d)) for lg, cc in VICINE.items() for d, a in cc if prima(lg, d) != ("risposta", a)]
check("L2 le schede vicine sulle camere rispondono ancora alle loro domande", not male, male)
ids = [[s["id"] for s in m_.SCHEDE] for m_ in (schede_it, schede_en, schede_de)]
check("L3 la scheda c'è nelle tre lingue, stesso ordine, senza doppioni, e porta alla voce del menu",
      "autocalibrazione" in ids[0] and ids[0] == ids[1] == ids[2] and len(set(ids[0])) == len(ids[0])
      and all("A:autocal" in [s for s in m_.SCHEDE if s["id"] == "autocalibrazione"][0]["refs"]
              for m_ in (schede_it, schede_en, schede_de)))

# F: guasti voluti
vera = N.STELLA
N.STELLA = "☆"  # stella sbagliata: la voce non è più in evidenza
g = N.leggi(TESTO)
N.STELLA = vera
check("F1 guasto: segno sbagliato → N1 se ne accorgerebbe (voce non in evidenza)", not g[0].voci[2].evidenza)
vecchie = schede_it.SCHEDE
schede_it.SCHEDE = [s for s in vecchie if s["id"] != "autocalibrazione"]
try:
    import importlib

    from freelasercut.lucio import motore

    importlib.reload(motore)
    e_g = motore.Lucio(lingua="it").rispondi("come attivo l'autocalibrazione")
    trovata = bool(e_g[1]) and e_g[1][0]["id"] == "autocalibrazione"
finally:
    schede_it.SCHEDE = vecchie
    importlib.reload(motore)
check("F2 guasto: scheda tolta → la domanda non la trova più, L1 se ne accorge", not trovata)

print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
esci(0 if all(results) else 1)
