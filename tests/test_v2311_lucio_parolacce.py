# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: Lucio e le parolacce, più le schede nuove nate dalle domande girate da Ale.

(A) le schede nuove rispondono alle domande vere; (B) una battuta diversa per ogni parolaccia, sempre la stessa per la
stessa domanda, mai offensiva; (C) la parolaccia non cambia la risposta; (D) solo una parolaccia; (E) inglese e
tedesco come prima; (F) guasti voluti.
Uso: python tests/test_v2311_lucio_parolacce.py [classica|banco]
"""
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.lucio import motore  # noqa: E402
from freelasercut.ui import lucio_ui, main_window as mw  # noqa: E402

w = mw.MainWindow()
CAT = lucio_ui.catalogo(w)
m = motore.Lucio(CAT, lingua="it")


def chiedi(q):
    m.prima = None
    e, ss = m.rispondi(q)
    return e, [s["id"] for s in ss]


# ------------------------------------------------------------------ A schede nuove
print("A. Schede nuove")
NUOVE = (
    ("Avendo un'area piccola di lavoro (150x150) mi capita di dover dividere un progetto in più fogli.... devo creare "
     "più file o c'è un modo più veloce?", "piani"),
    ("windows non vede l'incisore attaccato all'usb", "porta_non_vista"),
    ("come giro di 45 gradi la scritta", "ruotare"),
    ("il computer si è spento mentre lavoravo, ho perso tutto?", "recupero"),
    ("il mio laser è 400x400 ma il programma mostra un piano più piccolo", "area_lavoro"),
    ("il mio laser non ha l'homing", "senza_finecorsa"),
    ("che vuol dire alarm:2 quando parto", "allarmi_errori"),
    ("gira su ubuntu?", "sistemi"),
    ("è a pagamento?", "gratis"),
    ("voglio lo sfondo nero del programma", "tema"),
    ("il lavoro ci mette 3 ore, come lo velocizzo", "lavoro_lungo"),
    ("il cerchio inciso misura 48 invece di 50", "misure_sbagliate"),
    ("il pvc si può tagliare", "materiali"),
    ("il legno si annerisce attorno alle lettere", "bordi_bruciati"),
    ("fa un sacco di fumo", "fumo"),
    ("durante la foto la testa si ferma e riparte", "scatti_lavoro"),
    ("come salvo i valori trovati col test", "salva_materiale"),
)
male = [(q[:40], chiedi(q)) for q, atteso in NUOVE if chiedi(q) != ("risposta", [atteso])]
check(f"A1 le {len(NUOVE)} domande hanno la loro scheda, con una risposta sicura", not male, male[:4])
pvc = next(s for s in m.a.schede if s["id"] == "materiali")["risposta"]
check("A2 la scheda dei materiali dice per prima cosa di non lavorare il PVC", pvc.startswith("Mai PVC"))

# ------------------------------------------------------------------ B battute
print("B. Battute sulle parolacce")
P = motore.PAROLACCE
check("B1 ogni gruppo ha almeno due battute e un'espressione che si compila", P and all(len(b) >= 2 and re.compile(e)
                                                                                     for _n, e, b in P))
ESEMPI = {"bestemmia": "porco dio", "cazzo": "cazzo", "minchia": "minchia", "merda": "merda", "vaffa": "vaffanculo",
          "stronzo": "stronzo", "coglione": "coglione", "porca": "porca puttana", "culo": "culo", "palle": "che palle",
          "bastardo": "bastardo", "insulto": "idiota", "schifo": "fa schifo", "cavolo": "cavolo",
          "cacchio": "cacchio", "accidenti": "accidenti", "mannaggia": "mannaggia", "diavolo": "diavolo",
          "maledetto": "maledetto"}
sbagliati = []
for nome, _e, battute in P:
    q = f"{ESEMPI[nome]}, come si fa una scatola?"
    ap = motore.apertura(q, "risposta")
    if not any(ap.startswith(b) for b in battute) or ap != motore.apertura(q, "risposta"):
        sbagliati.append((nome, ap[:40]))
check(f"B2 ognuno dei {len(P)} gruppi risponde con una delle sue battute, sempre la stessa per la stessa domanda",
      not sbagliati and len(ESEMPI) == len(P), sbagliati[:4])
viste = {motore.apertura(f"{ESEMPI[n]} {i}", "risposta") for n, _e, _b in P for i in range(6)}
check("B3 le battute cambiano: almeno 30 aperture diverse su 19 parolacce", len(viste) >= 30, len(viste))
ap = motore.apertura("porco dio, non trovo Separa", "risposta")
bestemmie = next(b for n, _e, b in P if n == "bestemmia")
check("B4 una bestemmia ha le sue battute (non quelle di «porca»)", any(ap.startswith(b) for b in bestemmie), ap)
ap = motore.apertura("mannaggia, che cavolo succede", "risposta")
check("B5 vince la parolaccia che compare per prima", any(ap.startswith(b) for n, _e, bb in P if n == "mannaggia"
                                                         for b in bb), ap)
brutte = ("stupid", "idiot", "scem", "cretin", "imbecill", "colpa tua")
tutte = [b for _n, _e, bb in P for b in bb]
check("B6 nessuna battuta offende chi scrive", not [b for b in tutte if any(x in b.lower() for x in brutte)])
PESANTI = [re.compile(e, re.I) for n, e, _b in P if n in ("bestemmia", "cazzo", "minchia", "merda", "vaffa",
                                                         "stronzo", "coglione", "culo", "bastardo", "insulto")]
check("B7 le battute non ripetono le parolacce pesanti", not [b for b in tutte if any(r.search(b) for r in PESANTI)])
check("B8 parole innocenti non sono parolacce (porcellana, calcolo, palline, dio mio)",
      not any(motore.parolaccia(q) for q in ("porcellana", "il calcolo del tempo", "palline di natale", "dio mio")))
check("B9 domanda gentile: le aperture di sempre", motore.apertura("come si fa una scatola", "risposta")
      in motore.APERTURE)
ap = motore.apertura("cavolo, non so cosa scegliere", "chiedi")
check("B10 con «Forse cerchi» la battuta è seguita dalla riga che introduce le proposte",
      any(ap.endswith(f) for f in motore.APERTURE_FORSE), ap)

# ------------------------------------------------------------------ C la parolaccia non cambia la risposta
print("C. La risposta non cambia")
COPPIE = (("come si fa la scatola", "minchia come si fa la scatola"),
          ("non trovo il test materiale", "cazzo non trovo il test materiale"),
          ("il taglio non passa", "merda il taglio non passa"),
          ("il laser non si accende", "porca puttana il laser non si accende"),
          ("dove sono i salvataggi automatici?", "accidenti, dove sono i salvataggi automatici?"))
diverse = [(b[:30], chiedi(a), chiedi(b)) for a, b in COPPIE if chiedi(a) != chiedi(b)]
check(f"C1 {len(COPPIE)} domande con e senza parolaccia: stessa risposta", not diverse, diverse[:3])

# ------------------------------------------------------------------ D solo una parolaccia
print("D. Solo una parolaccia")
e, ids = chiedi("vaffanculo")
ap = motore.apertura("vaffanculo", e)
check("D1 «non lo so», battuta e «che cosa ti serve?»", e == "non_so" and not ids
      and ap.endswith(motore.SOLO_PAROLACCIA), ap)

# ------------------------------------------------------------------ E inglese e tedesco
print("E. Inglese e tedesco")
for cod, mod in (("en", "schede_en"), ("de", "schede_de")):
    L = motore.lingua(cod)
    arch = __import__("freelasercut.lucio." + mod, fromlist=["x"])
    q = "damn, how do I turn off a layer?" if cod == "en" else "verdammt, wie schalte ich eine Ebene aus?"
    check(f"E1 {cod}: niente battute italiane, le aperture di prima", not L.parolacce
          and motore.apertura(q, "risposta", L) in arch.APERTURE_SFOGO)

# ------------------------------------------------------------------ F guasti voluti
print("F. Guasti voluti")
orig = motore.senza_parolacce
motore.senza_parolacce = lambda d, L=None: d
check("F1 guasto «la parolaccia resta nella domanda»: C1 se ne accorge",
      chiedi("minchia come si fa la scatola") != chiedi("come si fa la scatola"))
motore.senza_parolacce = orig
salvate = motore.IT.parolacce
motore.IT.parolacce = []
check("F2 guasto «battute spente»: B2 se ne accorge", motore.apertura("cazzo, come si fa", "risposta")
      not in [b for _n, _e, bb in P for b in bb])
motore.IT.parolacce = salvate

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
