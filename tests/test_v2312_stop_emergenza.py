# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — B3 (audit A, punto 4): lo «Stop» del programma non è un arresto di emergenza.

Lo Stop passa da computer, cavo e scheda: non ha le garanzie di un pulsante di emergenza (EN ISO 13850). Solo testi,
nessun cambiamento di comportamento:
A. in tutti i testi pubblici (codice, lingue, schede di Lucio, sito, README, CHANGELOG) la parola «emergenza» e le
   sue traduzioni compaiono solo per il pulsante vero della macchina (pulsante, fungo) o fra le domande che una
   persona può scrivere a Lucio; mai per un comando del programma. Ogni frase nuova fa fallire la prova;
B. la scheda d'aiuto dello Stop (sei lingue) e la scheda di Lucio (tre lingue) dicono che lo Stop non sostituisce
   il pulsante di emergenza; chi chiede a Lucio lo «stop di emergenza» riceve quella scheda;
X. guasti messi apposta.
Uso: python tests/test_v2312_stop_emergenza.py
"""
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


CERCA = re.compile(r"emergenz|emergency|notfall|not-?aus|not-?halt|emergencia|urgence|emergência|e-stop", re.I)
# il pulsante vero della macchina, nelle sei lingue
PULSANTE = re.compile(
    r"(pulsante|fungo) d(i |')emergenza"
    r"|emergency (stop )?button|emergency stop released"
    r"|(bot[oó]n|seta) de emergencia"
    r"|(bouton d')?arrêt d'urgence"
    r"|bot[aã]o de emergência"
    r"|not-aus-(pilz|taster|knopf)", re.I)
# domande che una persona può scrivere a Lucio (servono a capirla): file -> (frase, quante volte)
DOMANDE = {os.path.join("freelasercut", "lucio", "schede_it.py"): ("stop di emergenza", 2),
           os.path.join("freelasercut", "lucio", "schede_en.py"): ("emergency stop", 2),
           os.path.join("freelasercut", "lucio", "schede_de.py"): ("nothalt", 2)}
TESTI = (".py", ".md", ".txt", ".json", ".html", ".css", ".js", ".bat", ".sh", ".iss", ".nsi", ".xml", ".yml", ".yaml")
FUORI = ("tests" + os.sep, "licenze-terze-parti" + os.sep, ".git" + os.sep)


def guarda(testo, rel, domande=DOMANDE):
    """-> frasi fuori regola in questo testo"""
    frase, tetto = domande.get(rel, ("", 0))
    usate, fuori = 0, []
    for m in CERCA.finditer(testo):
        intorno = testo[max(0, m.start() - 30):m.end() + 30]
        if PULSANTE.search(intorno):
            continue
        if frase and frase in testo[max(0, m.start() - len(frase)):m.end() + len(frase)].lower() and usate < tetto \
                and re.search(r"['\"]" + re.escape(frase) + r"['\"]", testo[max(0, m.start() - len(frase) - 2):
                                                                             m.end() + len(frase) + 2], re.I):
            usate += 1
            continue
        fuori.append(" ".join(intorno.split()))
    return fuori


def tutto(radice=ROOT, domande=DOMANDE):
    guardati, trovate, fuori = 0, 0, []
    for cartella, sotto, files in os.walk(radice):
        sotto[:] = [d for d in sotto if d not in (".git", "__pycache__")]
        for f in files:
            rel = os.path.normpath(os.path.join(os.path.relpath(cartella, radice), f))
            # le cartelle del progetto non hanno spazi nel nome: una cartella con spazi è roba personale di chi prova
            if rel.startswith(FUORI) or (os.sep in rel and " " in rel.split(os.sep)[0]) or not f.lower().endswith(TESTI):
                continue
            t = open(os.path.join(cartella, f), encoding="utf-8", errors="replace").read()
            if f.endswith(".py"):  # frasi spezzate su più righe: «fungo di " "emergenza» è una frase sola
                t = re.sub(r"([\"'])[ \t]*\n[ \t]*\1", "", t)
            guardati += 1
            trovate += len(CERCA.findall(t))
            fuori += [(rel, x) for x in guarda(t, rel, domande)]
    return guardati, trovate, fuori


guardati, trovate, fuori = tutto()
check(f"A1 guardati {guardati} file: la parola compare {trovate} volte (la ricerca funziona)", guardati > 200
      and trovate >= 30, (guardati, trovate))
check("A2 «emergenza» e le sue traduzioni solo per il pulsante vero della macchina o fra le domande a Lucio",
      not fuori, fuori[:6])

# ------------------------------------------------------------ B. lo Stop dice che cosa non è
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.lucio import motore  # noqa: E402
from freelasercut.ui import help_texts  # noqa: E402

aiuto = next(v for v in vars(help_texts).values() if isinstance(v, dict) and "stop" in v and "pause" in v)["stop"][1]
check("B1 scheda d'aiuto dello Stop: «non sostituisce il pulsante di emergenza della macchina»",
      "Non sostituisce il pulsante di emergenza della macchina." in aiuto and "spegne il laser" in aiuto, aiuto)
attese = {"en": "does not replace the machine's emergency stop button", "es": "No sustituye al botón de emergencia",
          "fr": "ne remplace pas le bouton d'arrêt d'urgence", "pt": "Não substitui o botão de emergência",
          "de": "ersetzt nicht den Not-Aus-Taster"}
mancano = []
for lingua, parte in attese.items():
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    if parte not in cat.get(aiuto, ""):
        mancano.append(lingua)
check("B2 …tradotta nelle cinque lingue", not mancano, mancano)
for lingua, domanda, parte in (("it", "stop di emergenza", "non sostituisce il pulsante di emergenza della macchina"),
                               ("en", "emergency stop", "does not replace the machine's emergency stop button"),
                               ("de", "nothalt", "ersetzt nicht den Not-Aus-Taster der Maschine")):
    L = motore.lingua(lingua)
    scheda = next(s for s in L.schede if s["id"] == "pausa_stop")
    check(f"B3 Lucio ({lingua}): la scheda «Pausa, stop e ripresa» lo dice", parte in scheda["risposta"],
          scheda["risposta"][-140:])
    esito, ss = motore.Lucio((), lingua=lingua).rispondi(domanda)
    ids = [s.get("id") for s in ss]
    check(f"B4 Lucio ({lingua}): chi scrive «{domanda}» riceve quella scheda", esito in ("risposta", "chiedi")
          and "pausa_stop" in ids, (esito, ids))

# ------------------------------------------------------------ X. guasti messi apposta
for nome, frase in (("it", 'tr("Arresto di emergenza")'), ("en", '"Emergency stop": "Emergency stop",'),
                    ("de", '"Stopp": "Nothalt"'), ("fr", "« Arrêt d'urgence du programme »"[:0] + "bouton STOP = urgence"),
                    ("es", "Parada de emergencia"), ("pt", "Paragem de emergência")):
    check(f"X1 guasto ({nome}): un comando chiamato «{frase[:28]}…» viene visto",
          len(guarda("x = " + frase + "\n", os.path.join("freelasercut", "ui", "main_window.py"))) >= 1)
check("X2 le frasi del pulsante vero non fanno scattare la prova",
      guarda("tieni a portata il pulsante di emergenza; Not-Aus-Pilz entriegelt; arrêt d'urgence déverrouillé; "
             "emergency stop released; seta de emergencia; botão de emergência", "x.py") == [])
check("X3 una domanda a Lucio in più del previsto, o fuori dalle schede di Lucio, viene vista",
      len(guarda("['stop di emergenza', 'stop di emergenza', 'stop di emergenza']",
                 os.path.join("freelasercut", "lucio", "schede_it.py"))) == 1
      and len(guarda("['stop di emergenza']", os.path.join("freelasercut", "ui", "x.py"))) == 1)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
