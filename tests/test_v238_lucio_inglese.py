# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.8 (Ale, 29/11/2026: «Lucio in inglese… va fatto»): Lucio risponde anche con l'interfaccia in inglese.

Ogni lingua di Lucio è un archivio (lucio/schede_it.py, lucio/schede_en.py); il motore è lo stesso.
Prove: (A) l'archivio inglese ha le stesse schede di quello italiano, e nelle risposte i nomi fra «…» sono i nomi veri
dei comandi con il programma in inglese; (B) con l'interfaccia in inglese Lucio c'è, trova i comandi chiesti per nome,
risponde a domande scritte con parole proprie, dice «non lo so» quando non sa, e parla inglese anche nel tono e nel
«guardo io»; (C) pannello, «Show me» e domanda anonima in inglese; (D) nessuna frase di Lucio resta senza traduzione:
ogni frase del programma passata dall'archivio ha la sua voce, e ogni voce corrisponde a una frase che esiste;
(E) l'italiano è rimasto com'era e nelle altre lingue Lucio non c'è; (F) guasti messi apposta.
Le domande di questa prova sono scritte per la prova: quelle vere degli utenti non stanno nel programma.
Uso: python tests/test_v238_lucio_inglese.py [classica|banco]
"""
import ast
import json
import os
import re
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_LANG"] = "en"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n, support  # noqa: E402

i18n.set_language("en")
from freelasercut.lucio import motore, schede_en, schede_it  # noqa: E402
from freelasercut.ui import lucio_ui, main_window as mw  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402

EN = json.load(open(os.path.join(ROOT, "freelasercut", "locale", "en.json"), encoding="utf-8"))


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def avvia():
    w = mw.MainWindow()
    w.resize(1400, 900)
    w.show()
    spin(0.5)
    return w


def chiudi(w):
    if getattr(w, "lucio", None) is not None:
        w.lucio.chiudi()
    w.editor.dirty = False
    w.close()
    spin(0.2)


def tasti(L):
    return [b for b in L.pannello.findChildren(QPushButton) if b.isVisible()]


def premi(L, inizio):
    for b in tasti(L):
        if b.text().startswith(inizio):
            b.click()
            spin(0.05)
            return True
    return False


# ------------------------------------------------------------------ A. l'archivio inglese
print("A. L'archivio inglese")
it_ids = [s["id"] for s in schede_it.SCHEDE]
check(f"A1 le stesse {len(it_ids)} schede dell'italiano, nello stesso ordine, senza doppioni",
      [s["id"] for s in schede_en.SCHEDE] == it_ids and len(set(it_ids)) == len(it_ids) and len(it_ids) >= 87)
it_per_id = {s["id"]: s for s in schede_it.SCHEDE}
diversi = [s["id"] for s in schede_en.SCHEDE if s["refs"] != it_per_id[s["id"]]["refs"]
           or bool(s.get("controlla")) != bool(it_per_id[s["id"]].get("controlla"))]
check("A2 riferimenti al programma e «guardo io» uguali a quelli della scheda italiana", not diversi, diversi[:5])
vuote = [s["id"] for s in schede_en.SCHEDE if len(s["titolo"]) < 4 or len(s["risposta"]) < 40 or len(s["domande"]) < 4
         or len(s["domande"]) < 0.6 * len(it_per_id[s["id"]]["domande"])]
check("A3 ogni scheda ha titolo, risposta e abbastanza modi di chiedere (almeno il 60% di quelli italiani)", not vuote,
      vuote[:6])
check("A4 le domande da principiante coprono gli stessi comandi dell'italiano, nessuno vuoto",
      set(schede_en.DOMANDE_COMANDI) == set(schede_it.DOMANDE_COMANDI) and all(schede_en.DOMANDE_COMANDI.values()),
      sorted(set(schede_it.DOMANDE_COMANDI) ^ set(schede_en.DOMANDE_COMANDI))[:6])


def _pulita(v):
    return v.replace("&", "").strip().rstrip("…:").strip()


NOMI_EN = {_pulita(v) for v in EN.values()}


def etichette_false(testi):
    """I nomi fra «…» che non sono un comando o una scritta del programma in inglese."""
    out = []
    for t in testi:
        for e in re.findall(r"«([^»]+)»", t):
            if "{0}" not in e and _pulita(e) not in NOMI_EN:
                out.append(e)
    return out


risposte_en = [s["risposta"] for s in schede_en.SCHEDE] + [s["titolo"] for s in schede_en.SCHEDE]
false = etichette_false(risposte_en)
n_et = sum(len(re.findall(r"«([^»]+)»", t)) for t in risposte_en)
check(f"A5 nelle risposte i {n_et} nomi fra «…» sono nomi veri del programma in inglese", not false and n_et > 150,
      false[:8])
false = etichette_false(list(schede_en.FRASI.values()))
check("A6 anche nelle frasi di contorno", not false, false)
ITALIANO = re.compile(r"\b(il|della|delle|degli|nel|nella|alla|che|con|sono|oppure|anche|livello|livelli|scheda|"
                      r"incidi|taglio|dove|questo|quella|perché|può)\b", re.I)
resti = [(s["id"], m.group(0)) for s in schede_en.SCHEDE
         for t in [s["titolo"], s["risposta"]] + list(s["domande"]) for m in [ITALIANO.search(t)] if m]
resti += [(k, m.group(0)) for k, v in schede_en.DOMANDE_COMANDI.items() for t in v for m in [ITALIANO.search(t)] if m]
resti += [("frase", m.group(0)) for v in schede_en.FRASI.values() for m in [ITALIANO.search(v)] if m]
check("A7 nessuna parola italiana rimasta nell'archivio inglese", not resti, resti[:8])
segna_it = [set(re.findall(r"\{[^}]*\}", k)) for k in schede_en.FRASI]
segna_en = [set(re.findall(r"\{[^}]*\}", v)) for v in schede_en.FRASI.values()]
check("A8 nelle frasi tradotte i segnaposto {0}, {1} sono gli stessi dell'italiano", segna_it == segna_en)
for nome in ("APERTURE", "APERTURE_SFOGO", "APERTURE_NON_SO", "APERTURE_FORSE"):
    if len(getattr(schede_en, nome)) != len(getattr(motore, nome)):
        check(f"A9 {nome}: tante battute quante in italiano", False)
        break
else:
    check("A9 le battute sono tante quante in italiano, e nessuna offende chi scrive",
          not [a for g in (schede_en.APERTURE_SFOGO, schede_en.APERTURE_NON_SO, schede_en.APERTURE_FORSE) for a in g
               if any(b in a.lower() for b in ("stupid", "idiot", "fool", "your fault", "dumb"))])
check("A10 il motore dichiara le lingue di Lucio e l'interfaccia le stesse (0.23.9: anche il tedesco)",
      motore.LINGUE == ("it", "en", "de") == lucio_ui.LINGUE)
radici = {p: schede_en.radice(p) for p in ("engraving", "engraved", "engraves", "engrave", "cutting", "cuts", "speed",
                                            "passes", "glasses", "copies", "lines", "moving")}
check("A11 le parole inglesi si riducono alla radice (engraving = engraved = engrave, cutting = cut, speed resta)",
      len({radici[p] for p in ("engraving", "engraved", "engraves", "engrave")}) == 1 and radici["cutting"] == "cut"
      and radici["cuts"] == "cut" and radici["speed"] == "speed" and radici["passes"] == "pass"
      and radici["glasses"] == "glass" and radici["copies"] == "copy", radici)

# ------------------------------------------------------------------ B. con l'interfaccia in inglese
print("B. Con l'interfaccia in inglese")
w = avvia()
L = w.lucio
banco = getattr(w, "banco", None) is not None
check("B1 in inglese Lucio c'è: comando «Ask Lucio» (Ctrl+F1), pulsante con la scheda della guida",
      L is not None and "lucio" in w.acts and w.acts["lucio"].shortcut().toString() == "Ctrl+F1"
      and "Lucio" in w.acts["lucio"].text() and "Chiedi" not in w.acts["lucio"].text()
      and L.bottone is not None and L.bottone.isVisible() and L.bottone.property("help_key") == "lucio")
t0 = time.time()
m = L._pronto()
check("B2 il motore carica l'archivio inglese, in meno di 3 secondi",
      m.L.codice == "en" and m.a.schede is schede_en.SCHEDE and time.time() - t0 < 3.0, round(time.time() - t0, 2))
titoli_b = [s["titolo"] for s in m.b.schede]
check("B3 le schede dei comandi hanno i nomi inglesi del programma e le domande inglesi",
      "Undo" in titoli_b and "Annulla" not in titoli_b
      and any("where is Undo" in s["domande"] for s in m.b.schede if s["id"] == "cmd:undo")
      and any("go back" in s["domande"] for s in m.b.schede if s["id"] == "cmd:undo"))
dove = [s["risposta"] for s in m.b.schede if s["id"] == "cmd:undo"][0]
check("B4 «Where: …» con il percorso inglese e la scorciatoia", dove.startswith("Where: ") and "Dove:" not in dove
      and "(shortcut Ctrl+Z)" in dove, dove[:80])

trovati = proposti = 0
persi = []
nomi = [(k, a.text().replace("&", "").split("\t")[0].rstrip("…")) for k, a in w.acts.items()
        if k != "lucio" and a.isVisible() and len(a.text()) > 3 and lucio_ui.percorsi_menu(w).get(id(a))]
t0 = time.time()
for k, nome in nomi:
    m.prima = None
    esito, ss = m.rispondi("where is the command " + nome)
    dentro = any(s["id"] == "cmd:" + k or s.get("mostra") == k or ("A:" + k) in s.get("refs", ())
                 or ("H:" + k) in s.get("refs", ()) or s["titolo"] == nome for s in ss)
    if dentro and esito == "risposta":
        trovati += 1
    elif dentro:
        proposti += 1
    else:
        persi.append(nome)
ms = (time.time() - t0) * 1000 / max(1, len(nomi))
check(f"B5 chiesto per nome, ogni comando dei menu viene trovato o proposto (almeno 95% su {len(nomi)})",
      len(nomi) > 150 and (trovati + proposti) >= 0.95 * len(nomi), (trovati, proposti, persi[:8]))
check("B6 almeno l'85% lo trova da solo, senza chiedere", trovati >= 0.85 * len(nomi), (trovati, len(nomi)))
check("B7 una risposta arriva in meno di 60 ms", ms < 60, round(ms, 1))

DOMANDE = [
    ("how can I make the outline get cut last?", {"ordine_livelli", "cmd:layers:sort"}),
    ("where's ungroup?", {"separa", "cmd:ungroup"}),
    ("I hit start but the laser engraves nothing", {"non_incide"}),
    ("how do I change the language of the program", {"lingua"}),
    ("I want the laser to do all the passes on one piece before moving on to the other", {"passate_forma"}),
    ("my computer's webcam turns on when I open the program", {"webcam_pc"}),
    ("how do I align two shapes while keeping one of them still", {"allinea"}),
    ("is it possible to make a dashed line?", {"tratteggio"}),
    ("how do I make two parts the same width", {"stessa_misura", "cmd:same_w"}),
    ("how do I undo the last thing I did", {"cmd:undo"}),
    ("how do I draw a circle", {"cerchio", "cmd:tool:ellipse"}),
    ("can I colour match my layers in american color spelling", set()),  # solo per vedere che non esplode
    ("how do I center two objects horizontally", {"allinea", "cmd:align_hcenter"}),
    ("the laser doesn't cut through 4 mm plywood in one pass", {"taglio_spesso"}),
    ("how do I engrave a tumbler", {"rotativo", "cmd:rotary"}),
]
giuste, male, contate = 0, [], 0
for q, attese in DOMANDE:
    m.prima = None
    esito, ss = m.rispondi(q)
    if not attese:
        continue
    contate += 1
    ids = {s["id"] for s in ss}
    if esito != "non_so" and ids & attese:
        giuste += 1
    else:
        male.append((q, esito, sorted(ids)))
check(f"B8 domande scritte con parole proprie: la risposta giusta c'è almeno in {contate - 1} su {contate} ({giuste})",
      giuste >= contate - 1, male)
m.prima = None
e1, s1 = m.rispondi("how do I centre two objects horizontally")
m.prima = None
e2, s2 = m.rispondi("how do I center two objects horizontally")
check("B9 grafia britannica e americana danno la stessa risposta (centre / center)",
      e1 == e2 and [s["id"] for s in s1] == [s["id"] for s in s2], (e1, e2))
m.prima = None
check("B10 parole senza senso: «non lo so», senza inventare", m.rispondi("xyzzy plugh frobnicate")[0] == "non_so")
fuori = [m.rispondi(q)[0] for q in ("how do you engrave on the moon", "can I engrave chocolate",
                                    "how much is a train ticket")]
check("B11 una domanda che parla d'altro non riceve mai una risposta sicura", "risposta" not in fuori, fuori)
m.prima = None
m.rispondi("how do I turn off a layer")
check("B12 una domanda di seguito («and hide it instead?») si appoggia a quella di prima",
      m.rispondi("and hide it instead?")[0] in ("risposta", "chiedi"))
arr = "how the bloody hell do you turn off a layer?!?"
ap1, ap2 = motore.apertura(arr, "risposta", m.L), motore.apertura(arr, "risposta", m.L)
check("B13 a una domanda arrabbiata risponde con una battuta garbata, in inglese, sempre la stessa",
      motore.sfogo(arr, m.L) and ap1 in schede_en.APERTURE_SFOGO and ap1 == ap2
      and not motore.sfogo("how do I turn off a layer?", m.L), (ap1,))
check("B14 «non lo so» e «forse cerchi» in inglese",
      motore.apertura("xyzzy", "non_so", m.L) in schede_en.APERTURE_NON_SO
      and motore.apertura("xyzzy", "chiedi", m.L) in schede_en.APERTURE_FORSE)
st = lucio_ui.stato(w)
c1 = motore.controlla(st, m.L) or ""
c2 = motore.controlla(dict(st, collegato=True, livelli=[dict(nome="C02", forme=True, incidi=False, potenza=50.0)]), m.L) or ""
c3 = motore.controlla(dict(st, collegato=True, livelli=[dict(nome="C02", forme=True, incidi=True, potenza=0.0)]), m.L) or ""
check("B15 «guardo io» parla inglese: laser scollegato, livello con Output spento, potenza a zero",
      "not connected" in c1 and "«Connect»" in c1 and "C02" in c2 and "«Output»" in c2 and "0 %" in c3
      and not ITALIANO.search(c1 + " " + c2 + " " + c3), (c1, c2, c3))
pk = motore.pacchetto("why no fire, write to mario.rossi@example.com", "0.23.8", "Classica", [], "", None, lingua="en")
check("B16 il pacchetto della domanda anonima dice la lingua giusta, con le stesse otto voci e la domanda ripulita",
      pk["lingua"] == "en" and "mario.rossi" not in pk["domanda"]
      and set(pk) == {"tipo", "domanda", "lingua", "versione", "interfaccia", "proposte", "scelta", "utile"})
check("B17 senza indicare la lingua il pacchetto resta quello di prima (italiano)",
      motore.pacchetto("x y", "0.23.8", "Classica")["lingua"] == "it")

# ------------------------------------------------------------------ C. pannello e domanda anonima
print("C. Pannello, Show me, domanda anonima")
L.apri()
spin(0.2)
P = L.pannello
scritte = " ".join(x.text() for x in P.findChildren(QLabel)) + " " + P.campo.placeholderText() + " " + P.b_chiedi.text()
check("C1 il pannello è in inglese: saluto, casella, pulsante Ask (0.23.12: senza la scritta BETA)",
      "Good day. I am Lucio" in scritte and "BETA" not in scritte and "IN PROVA" not in scritte
      and "your own words" in P.campo.placeholderText() and P.b_chiedi.text() == "Ask" and not ITALIANO.search(scritte),
      scritte[:200])
esito, ids = L.chiedi("how do I put the cut layer last")
spin(0.2)
check("C2 una domanda in inglese: risposta in inglese nel fumetto, con «Show me» e «Was that useful?»",
      esito == "risposta" and ("Cuts last" in P.fumetto.text() or "cut" in P.fumetto.text().lower())
      and any(b.text() == "👉 Show me" for b in tasti(L)) and not ITALIANO.search(re.sub(r"<[^>]+>", " ", P.fumetto.text())),
      (esito, ids, P.fumetto.text()[:120]))
if not banco:
    indicato = L.mostra("layers:sort") if hasattr(L, "mostra") else "niente"
    spin(0.4)
    check("C3 «Show me» indica il comando anche in inglese", indicato != "niente", indicato)
    L._atterra(subito=True) if hasattr(L, "_atterra") else None
esito, _ = L.chiedi("frobnicate xyzzy plugh")
spin(0.2)
check("C4 se non sa lo dice in inglese e offre di mandare la domanda (anonima)",
      esito == "non_so" and any(b.text().startswith("✉ Send the question") for b in tasti(L)),
      [b.text() for b in tasti(L)])
partiti, visto = [], {}
vero_send, vero_exec = support.send, lucio_ui.InvioDialog.exec


def finto_send(zip_path, code, user=None, contact="", summary="", **kw):
    with zipfile.ZipFile(zip_path) as z:
        partiti.append(dict(code=code, nomi=z.namelist(), dentro=json.loads(z.read("domanda.json").decode("utf-8"))))
    return True, code


def finto_exec(self):
    visto["titolo"] = self.windowTitle()
    visto["testo"] = " ".join(x.text() for x in self.findChildren(QLabel)) + " " + self.mai.text() + " " + \
        " ".join(b.text() for b in self.findChildren(QPushButton))
    return QDialog.Accepted


support.send = finto_send
lucio_ui.InvioDialog.exec = finto_exec
premi(L, "✉")
t0 = time.time()
while not partiti and time.time() - t0 < 5:
    spin(0.05)
spin(0.2)
check("C5 la finestra prima dell'invio è in inglese e dice «language (English)»",
      "developers" in visto.get("titolo", "") and "anonymously" in visto.get("testo", "")
      and "language (English)" in visto.get("testo", "") and "Don't send" in visto.get("testo", "")
      and "Privacy notice" in visto.get("testo", "") and not ITALIANO.search(re.sub(r"<[^>]+>", " ", visto.get("testo", ""))),
      visto)
check("C6 parte solo domanda.json, con lingua «en» e codice LUCIO-",
      len(partiti) == 1 and partiti[0]["nomi"] == ["domanda.json"] and partiti[0]["dentro"]["lingua"] == "en"
      and partiti[0]["code"].startswith("LUCIO-"), partiti)
support.send, lucio_ui.InvioDialog.exec = vero_send, vero_exec
chiudi(w)

# ------------------------------------------------------------------ D. nessuna frase senza traduzione
print("D. Nessuna frase di Lucio resta senza traduzione")
src_ui = open(os.path.join(ROOT, "freelasercut", "ui", "lucio_ui.py"), encoding="utf-8").read()
src_mo = open(os.path.join(ROOT, "freelasercut", "lucio", "motore.py"), encoding="utf-8").read()


def frasi_passate(src, nomi_funzione):
    """Le frasi scritte nel codice dentro _f("…"), f("…") o L.f("…")."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            nome = getattr(n.func, "id", None) or getattr(n.func, "attr", None)
            if nome in nomi_funzione:
                out.append(n.args[0].value)
    return out


usate = frasi_passate(src_ui, ("_f",)) + frasi_passate(src_mo, ("f",))
mancanti = sorted({u for u in usate if u not in schede_en.FRASI})
check(f"D1 ognuna delle {len(set(usate))} frasi del programma passate dall'archivio ha la sua voce inglese",
      not mancanti and len(set(usate)) >= 38, mancanti[:5])
orfane = sorted(k for k in schede_en.FRASI if k not in usate)
check("D2 ogni voce dell'archivio corrisponde a una frase che nel programma c'è ancora", not orfane, orfane[:5])
nude = []
for n in ast.walk(ast.parse(src_ui)):
    if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r"[a-zàèéìòù]{3,} [a-zàèéìòù]{2,}", n.value) \
            and ITALIANO.search(n.value) and n.value not in usate and not n.value.lstrip().startswith(("\n", "Q")):
        nude.append(n.value[:50])
doc = {ast.get_docstring(n, clean=False) for n in ast.walk(ast.parse(src_ui))
       if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module))}
tr_ui = set(frasi_passate(src_ui, ("tr",)))
nude = [x for x in nude if not any(d and x in d for d in doc) and not any(x in t for t in tr_ui)]
check("D3 nell'interfaccia di Lucio non restano frasi italiane scritte fuori da _f() e da tr()", not nude, nude[:5])
src_help = open(os.path.join(ROOT, "freelasercut", "ui", "help_texts.py"), encoding="utf-8").read()
check("D4 la scheda della guida (testo italiano) dice in quali lingue c'è Lucio",
      "Per ora c'è in italiano, in inglese e in tedesco." in src_help and "Per ora c'è solo in italiano" not in src_help)
for lingua in ("en", "es", "fr", "pt", "de"):
    d = EN if lingua == "en" else json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"),
                                                 encoding="utf-8"))
    chiavi = [k for k in d if k.startswith("Lucio è l'assistente di FreeLaserCut")]
    t = d[chiavi[0]] if len(chiavi) == 1 else ""
    check(f"D5 [{lingua}] la scheda della guida è tradotta e non dice più «solo in italiano»",
          len(chiavi) == 1 and chiavi[0].endswith("Per ora c'è in italiano, in inglese e in tedesco.") and t and t != chiavi[0]
          and not re.search(r"only speaks Italian|solo habla italiano|qu'italien|só fala italiano|nur Italienisch", t)
          and re.search(r"English|inglés|anglais|inglês|Englisch", t), t[-60:])
check("D6 con l'interfaccia in inglese la scheda della guida è quella inglese", "Italian, English and German" in HELP["lucio"][1])

# ------------------------------------------------------------------ E. italiano com'era, altre lingue senza Lucio
print("E. L'italiano è rimasto com'era; nelle altre lingue Lucio non c'è")
mi = motore.Lucio()
check("E1 senza indicare la lingua il motore è quello italiano di sempre",
      mi.L is motore.IT and mi.a.schede is schede_it.SCHEDE and motore.IT.frasi == {}
      and motore.IT.f("Dove: {0}. ") == "Dove: {0}. " and motore.parole("come incido le linee") == motore.parole(
          "come incido le linee", motore.IT))
mi.prima = None
check("E2 in italiano risponde come prima", mi.rispondi("come metto il livello di taglio per ultimo")[1][0]["id"]
      == "ordine_livelli" and "collegato" in (motore.controlla({"collegato": False}) or ""))
check("E3 una lingua che Lucio non parla ricade sull'italiano, senza errori", motore.lingua("es") is motore.IT)
i18n.set_language("it")
w = avvia()
L = w.lucio
L.apri()
spin(0.2)
scritte = " ".join(x.text() for x in L.pannello.findChildren(QLabel))
check("E4 con l'interfaccia in italiano il pannello è in italiano (saluto, Chiedi; 0.23.12: senza «IN PROVA»)",
      L is not None and "Buongiorno. Sono Lucio" in scritte and "IN PROVA" not in scritte
      and L.pannello.b_chiedi.text() == "Chiedi" and L._pronto().L.codice == "it", scritte[:120])
chiudi(w)
for lingua in ("es", "fr", "pt"):  # 0.23.9: in tedesco Lucio c'è (test_v239_lucio_tedesco)
    i18n.set_language(lingua)
    w = avvia()
    check(f"E5 [{lingua}] niente Lucio", w.lucio is None and "lucio" not in w.acts)
    chiudi(w)
i18n.set_language("en")

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti messi apposta")
finta = "Tick the «Colonna Che Non Esiste» column and then «Output»."
check("F1 un nome fra «…» che nel programma inglese non c'è: la prova A5 lo vede (e non confonde quello vero)",
      etichette_false([finta]) == ["Colonna Che Non Esiste"])
tolta = schede_en.FRASI.pop("Chiedi")
check("F2 una frase senza traduzione: la prova D1 la vede", "Chiedi" in {u for u in usate if u not in schede_en.FRASI})
schede_en.FRASI["Chiedi"] = tolta
schede_en.FRASI["Frase che nel programma non c'è più"] = "A phrase that is no longer in the program"
check("F3 una voce rimasta orfana: la prova D2 la vede",
      [k for k in schede_en.FRASI if k not in usate] == ["Frase che nel programma non c'è più"])
del schede_en.FRASI["Frase che nel programma non c'è più"]
vero_disp = lucio_ui.disponibile
lucio_ui.disponibile = lambda: i18n.language() == "it"
w = avvia()
check("F4 con il vecchio controllo (solo italiano) in inglese Lucio non ci sarebbe: la prova B1 lo vedrebbe",
      w.lucio is None)
chiudi(w)
lucio_ui.disponibile = vero_disp
vera_lingua = motore._archivio
motore._archivio = lambda codice: motore.IT
w = avvia()
check("F5 se il motore caricasse l'archivio italiano con l'interfaccia in inglese: la prova B2 lo vedrebbe",
      w.lucio._pronto().L.codice == "it")
chiudi(w)
motore._archivio = vera_lingua
w = avvia()
check("F6 rimesso a posto: archivio inglese", w.lucio._pronto().L.codice == "en")
chiudi(w)
check("F7 «center» senza il sinonimo non sarebbe «centre»: la prova B9 lo vedrebbe",
      schede_en.SINONIMI.get("center") == "centre"
      and motore.parole("center", motore.lingua("en")) == motore.parole("centre", motore.lingua("en"))
      and motore.parole("center", motore.IT) != motore.parole("centre", motore.IT))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _uscita import esci  # noqa: E402
esci(0 if ok == len(results) else 1)
