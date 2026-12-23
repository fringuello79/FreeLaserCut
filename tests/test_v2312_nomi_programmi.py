# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — A5 (audit K, punti 8 e 9).

A. Nei file pubblici (codice, CHANGELOG, README, sito, cataloghi delle lingue, schede di Lucio) non compaiono i nomi
   dei programmi di altri, salvo le eccezioni scritte qui sotto una per una con il loro motivo:
   - il riconoscimento tecnico (RICONOSCIMENTI-TECNICI.md) e i testi delle licenze di terzi;
   - i moduli del protocollo delle K40 (`freelasercut/k40/`): i comandi della scheda sono un linguaggio e il
     riconoscimento a chi li ha documentati sta nei commenti, al più quante volte ci sta oggi;
   - il nome dell'elemento radice dei file `.lbrn` che FreeLaserCut sa importare (è il formato del file);
   - l'app del costruttore nelle istruzioni di una macchina («chiudi … prima di collegare»).
   Ogni citazione nuova fa fallire la prova: va tolta, oppure aggiunta qui con il motivo.
B. Il pannello di Lucio dice che Lucio è un assistente automatico e non una persona, nelle sue tre lingue.
X. Guasti messi apposta.
Uso: python tests/test_v2312_nomi_programmi.py [classica|banco]
"""
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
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


# I nomi sono scritti a pezzi: questo file sta fra le prove, che non vengono guardate, ma così resta pulito anche lui
NOMI = ["Light" + "Burn", "Laser" + "GRBL", "Meer" + "K40t", "K40 " + "Whisperer", "RD" + "Works", "Ez" + "Cad",
        "xTool " + "Creative", "Laser" + "Web", "Benbox", "T2" + "Laser", "Cut" + "LabX", "Lase" + "rbox",
        "light" + "burnsoftware"]
CERCA = re.compile("|".join(re.escape(n) for n in NOMI), re.I)
TESTI = (".py", ".md", ".txt", ".json", ".html", ".css", ".js", ".bat", ".sh", ".iss", ".nsi", ".xml", ".yml", ".yaml",
         ".toml", ".cfg", ".ini", ".svg", ".desktop", ".spec", ".plist")
FUORI = ("tests" + os.sep, "licenze-terze-parti" + os.sep, ".git" + os.sep)
# file -> {nome in minuscolo: quante volte al più}, con il motivo
AMMESSI = {
    "RICONOSCIMENTI-TECNICI.md": None,  # il riconoscimento tecnico alle fonti: senza limite
    "LICENZE-TERZE-PARTI.md": None,
    os.path.join("freelasercut", "core", "lbrn.py"): {"lightburn": 1},  # elemento radice del formato .lbrn
    os.path.join("freelasercut", "machines.py"): {"cutlabx": 4},  # app del costruttore nelle note Carverall
    **{os.path.join("freelasercut", "locale", f"{l}.json"): {"cutlabx": 8} for l in ("en", "es", "fr", "pt", "de", "pl", "ru")},  # 0.23.18: polacco; 0.23.19: russo
    # protocollo delle K40 (M2 Nano): riconoscimento nei commenti
    os.path.join("freelasercut", "k40", "__init__.py"): {"meerk40t": 1},
    os.path.join("freelasercut", "k40", "codici.py"): {"meerk40t": 4},
    os.path.join("freelasercut", "k40", "da_gcode.py"): {"meerk40t": 2},
    os.path.join("freelasercut", "k40", "ponte.py"): {"meerk40t": 3},
    os.path.join("freelasercut", "k40", "scrittore.py"): {"meerk40t": 4},
}


def conta(radice=ROOT, ammessi=AMMESSI):
    """-> (file guardati, [(file, nome, trovati, ammessi)] fuori regola)"""
    guardati, fuori = 0, []
    for cartella, sotto, files in os.walk(radice):
        rel_c = os.path.relpath(cartella, radice)
        sotto[:] = [d for d in sotto if d not in (".git", "__pycache__", "node_modules")]
        for f in files:
            rel = os.path.normpath(os.path.join(rel_c, f))
            # le cartelle del progetto non hanno spazi nel nome: una cartella con spazi è roba personale di chi prova
            if rel.startswith(FUORI) or (os.sep in rel and " " in rel.split(os.sep)[0]) or not f.lower().endswith(TESTI):
                continue
            try:
                testo = open(os.path.join(cartella, f), encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            guardati += 1
            trovati = {}
            for m in CERCA.finditer(testo):
                trovati[m.group(0).lower()] = trovati.get(m.group(0).lower(), 0) + 1
            if not trovati or (rel in ammessi and ammessi[rel] is None):
                continue
            for nome, n in sorted(trovati.items()):
                tetto = (ammessi.get(rel) or {}).get(nome, 0)
                if n > tetto:
                    fuori.append((rel, nome, n, tetto))
    return guardati, fuori


guardati, fuori = conta()
check(f"A1 guardati i file pubblici ({guardati}): codice, CHANGELOG, README, sito, lingue, schede di Lucio",
      guardati > 250 and all(os.path.exists(os.path.join(ROOT, p)) for p in ("CHANGELOG.md", "README.md",
                                                                               os.path.join("docs", "index.html"))),
      guardati)
check("A2 nessun programma di altri nominato fuori dalle eccezioni scritte", not fuori, fuori[:8])
for pubblico in ("CHANGELOG.md", "README.md"):
    t = open(os.path.join(ROOT, pubblico), encoding="utf-8").read()
    check(f"A3 {pubblico}: nessun nome, senza eccezioni", not CERCA.search(t), CERCA.findall(t)[:5])
sito = []
for cartella, _s, files in os.walk(os.path.join(ROOT, "docs")):
    for f in files:
        if f.lower().endswith(TESTI):
            t = open(os.path.join(cartella, f), encoding="utf-8", errors="replace").read()
            if CERCA.search(t):
                sito.append(f)
check("A4 sito: nessun nome, senza eccezioni", not sito, sito)
schede = [f for f in os.listdir(os.path.join(ROOT, "freelasercut", "lucio")) if f.endswith(".py")
          and CERCA.search(open(os.path.join(ROOT, "freelasercut", "lucio", f), encoding="utf-8").read())]
check("A5 schede di Lucio: nessun nome, senza eccezioni", not schede, schede)
check("A6 le eccezioni scritte esistono ancora tutte (niente righe morte nell'elenco)",
      all(os.path.exists(os.path.join(ROOT, p)) for p in AMMESSI), [p for p in AMMESSI
                                                                   if not os.path.exists(os.path.join(ROOT, p))])

# ------------------------------------------------------------ B. Lucio dice che cos'è
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import i18n  # noqa: E402
from freelasercut.lucio import motore  # noqa: E402
from freelasercut.ui import lucio_ui  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)
FRASE = "Lucio è un assistente automatico: risponde dalle schede di FreeLaserCut, non è una persona."
attese = {"it": ("assistente automatico", "non è una persona"), "en": ("automated assistant", "not a person"),
          "de": ("automatischer Assistent", "kein Mensch")}
w = mw.build_main_window()
w.resize(1300, 850)
w.show()
app.processEvents()
for lingua, (a, b) in attese.items():
    i18n.set_language(lingua)
    p = lucio_ui.Pannello(w)
    p.di("Buongiorno.<br>" * 3)
    p.piazza()
    p.show()
    app.processEvents()
    t = p.nota.text()
    check(f"B1 {lingua}: la riga c'è, nella lingua giusta", a in t and b in t and "Lucio" in t and "FreeLaserCut" in t, t)
    check(f"B2 {lingua}: si vede intera dentro il pannello (niente testo tagliato)", p.nota.isVisibleTo(p)
          and p.nota.geometry().bottom() <= p.height() and p.nota.geometry().right() <= p.width()
          and p.nota.height() >= p.nota.heightForWidth(p.nota.width()) - 1
          and p.campo.geometry().bottom() < p.nota.geometry().top() and p.geometry().bottom() <= w.height()
          and p.geometry().top() >= 0,
          (p.nota.geometry(), p.size(), p.nota.heightForWidth(p.nota.width())))
    p.hide()
    p.deleteLater()
i18n.set_language("it")
# 5/12/2026, prove su Windows: la riga era misurata con un carattere più piccolo di quello con cui si disegna (lo stile
# del pannello lo cambia dopo): lì stava su una riga sola e disegnata ne occupava due, la seconda tagliata.
from freelasercut.ui import style  # noqa: E402

p = lucio_ui.Pannello(w)
check("B4 appena nato la riga ha già il carattere dello stile, non quello chiesto, e l'altezza è misurata con quello",
      abs(p.nota.font().pointSizeF() - style.ui_font(7.5).pointSizeF()) > 0.4
      and p.nota.height() >= p.nota.heightForWidth(p.width() - 22), (p.nota.font().pointSizeF(), p.nota.height()))
alte = []
for _i in range(4):
    p.di("Buongiorno.")
    p.piazza()
    p.show()
    app.processEvents()
    alte.append((p.nota.height(), p.height()))
check("B5 piazzato più volte: la riga e il pannello non crescono", len(set(alte)) == 1, alte)
corta = p.nota.height()
p.nota.setText(FRASE + " " + FRASE + " " + FRASE)  # una lingua dalle parole più lunghe, un carattere più largo…
p.piazza()
app.processEvents()
check("B6 testo che va su più righe: la riga cresce, resta intera dentro il pannello e sotto il campo",
      p.nota.height() > corta and p.nota.geometry().bottom() <= p.height()
      and p.campo.geometry().bottom() < p.nota.geometry().top(), (corta, p.nota.geometry(), p.size()))
vera = lucio_ui.Pannello._misura_nota
lucio_ui.Pannello._misura_nota = lambda self: None
q = lucio_ui.Pannello(w)
q.nota.setFixedHeight(corta)
q.nota.setText(FRASE + " " + FRASE + " " + FRASE)
q.piazza()
q.show()
app.processEvents()
tagliata = q.nota.height() <= corta
lucio_ui.Pannello._misura_nota = vera
check("X0 guasto voluto «la riga non si rimisura»: resta alta come prima, B6 lo vede", tagliata, q.nota.height())
for _p in (p, q):
    _p.hide()
    _p.deleteLater()
check("B3 la frase è nelle tabelle di Lucio in inglese e in tedesco (non resta in italiano)",
      all(motore.lingua(l).f(FRASE) != FRASE for l in ("en", "de")))

# ------------------------------------------------------------ X. guasti messi apposta
finta = os.path.join(TMP, "finta")
os.makedirs(os.path.join(finta, "freelasercut", "ui"))
os.makedirs(os.path.join(finta, "docs"))
os.makedirs(os.path.join(finta, "tests"))
open(os.path.join(finta, "freelasercut", "ui", "x.py"), "w").write("# come in " + NOMI[2] + "\n")
open(os.path.join(finta, "docs", "index.html"), "w").write("<p>meglio di " + NOMI[0].upper() + "</p>")
open(os.path.join(finta, "CHANGELOG.md"), "w").write("niente da dire\n")
open(os.path.join(finta, "tests", "t.py"), "w").write(NOMI[1])
_n, f2 = conta(finta, {})
check("X1 un commento e una pagina del sito che nominano un programma: trovati tutti e due (maiuscole comprese); "
      "la cartella delle prove resta fuori", sorted(x[0] for x in f2) == sorted([os.path.join("docs", "index.html"),
                                                                                 os.path.join("freelasercut", "ui", "x.py")]), f2)
_n, f3 = conta(ROOT, {k: v for k, v in AMMESSI.items() if "scrittore" not in k})
check("X2 tolta un'eccezione dall'elenco: la citazione viene vista", [x[0] for x in f3]
      == [os.path.join("freelasercut", "k40", "scrittore.py")], f3)
piu = dict(AMMESSI)
piu[os.path.join("freelasercut", "k40", "codici.py")] = {"meerk40t": 3}
_n, f4 = conta(ROOT, piu)
check("X3 una citazione in più del tetto scritto: vista", len(f4) == 1 and f4[0][2:] == (4, 3), f4)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
