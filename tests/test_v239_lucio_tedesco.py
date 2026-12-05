# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9 (Ale, 30/11/2026: «Lucio in tedesco… dico poi a Peter di controllare»): Lucio risponde anche con
l'interfaccia in tedesco. Stesso motore, archivio lucio/schede_de.py.

Prove: (A) l'archivio tedesco ha le stesse schede di quello italiano, con i nomi veri dei comandi del programma in
tedesco fra «…», niente parole italiane o inglesi rimaste, frasi di contorno complete; dieresi e ß scritte in tutti i
modi danno le stesse parole; (B) con l'interfaccia in tedesco Lucio c'è, trova i comandi chiesti per nome, risponde a
domande scritte con parole proprie, dice «non lo so» alle parole a caso, «guardo io» in tedesco; (C) pannello in
tedesco; (D) ogni frase del programma passata dall'archivio ha la sua voce tedesca; (E) nelle lingue che Lucio non
parla non c'è; (F) guasti messi apposta.
Le domande di questa prova sono scritte per la prova. Il tedesco non è stato riletto da un madrelingua.
Uso: python tests/test_v239_lucio_tedesco.py [classica|banco]
"""
import ast
import json
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_LANG"] = "de"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("de")
from freelasercut.lucio import motore, schede_de, schede_en, schede_it  # noqa: E402
from freelasercut.ui import lucio_ui, main_window as mw  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402

DE = json.load(open(os.path.join(ROOT, "freelasercut", "locale", "de.json"), encoding="utf-8"))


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


# ------------------------------------------------------------------ A. l'archivio tedesco
print("A. L'archivio tedesco")
it_ids = [s["id"] for s in schede_it.SCHEDE]
check(f"A1 le stesse {len(it_ids)} schede dell'italiano, nello stesso ordine",
      [s["id"] for s in schede_de.SCHEDE] == it_ids and len(it_ids) >= 88)
it_per_id = {s["id"]: s for s in schede_it.SCHEDE}
check("A2 riferimenti al programma e «guardo io» uguali a quelli della scheda italiana",
      all(s["refs"] == it_per_id[s["id"]]["refs"] and bool(s.get("controlla")) == bool(it_per_id[s["id"]].get("controlla"))
          for s in schede_de.SCHEDE))
vuote = [s["id"] for s in schede_de.SCHEDE if len(s["titolo"]) < 4 or len(s["risposta"]) < 40 or len(s["domande"]) < 4
         or len(s["domande"]) < 0.6 * len(it_per_id[s["id"]]["domande"])]
check("A3 ogni scheda ha titolo, risposta e abbastanza modi di chiedere (almeno il 60% di quelli italiani)", not vuote,
      vuote[:6])
check("A4 le domande da principiante coprono gli stessi comandi dell'italiano, nessuno vuoto",
      set(schede_de.DOMANDE_COMANDI) == set(schede_it.DOMANDE_COMANDI) and all(schede_de.DOMANDE_COMANDI.values()),
      sorted(set(schede_it.DOMANDE_COMANDI) ^ set(schede_de.DOMANDE_COMANDI))[:6])


def _pulita(v):
    return v.replace("&", "").strip().rstrip("…:").strip()


NOMI_DE = {_pulita(v) for v in DE.values()}


def etichette_false(testi):
    return [e for t in testi for e in re.findall(r"«([^»]+)»", t) if "{0}" not in e and _pulita(e) not in NOMI_DE]


risposte = [s["risposta"] for s in schede_de.SCHEDE] + [s["titolo"] for s in schede_de.SCHEDE]
false = etichette_false(risposte)
n_et = sum(len(re.findall(r"«([^»]+)»", t)) for t in risposte)
check(f"A5 nelle risposte i {n_et} nomi fra «…» sono nomi veri del programma in tedesco", not false and n_et > 150,
      false[:8])
check("A6 anche nelle frasi di contorno", not etichette_false(list(schede_de.FRASI.values())),
      etichette_false(list(schede_de.FRASI.values())))
ALTRO = re.compile(r"\b(il|della|delle|nel|nella|che|sono|oppure|livello|scheda|incidi|perché|the|and|with|"
                   r"layer|engrave|which|your)\b", re.I)
resti = [(s["id"], m.group(0)) for s in schede_de.SCHEDE for t in [s["titolo"], s["risposta"]] + list(s["domande"])
         for m in [ALTRO.search(t)] if m]
resti += [(k, m.group(0)) for k, v in schede_de.DOMANDE_COMANDI.items() for t in v for m in [ALTRO.search(t)] if m]
resti += [("frase", m.group(0)) for v in schede_de.FRASI.values() for m in [ALTRO.search(v)] if m]
check("A7 nessuna parola italiana o inglese rimasta nell'archivio tedesco", not resti, resti[:8])
check("A8 nelle frasi tradotte i segnaposto {0}, {1} sono gli stessi dell'italiano",
      [set(re.findall(r"\{[^}]*\}", k)) for k in schede_de.FRASI]
      == [set(re.findall(r"\{[^}]*\}", v)) for v in schede_de.FRASI.values()])
check("A9 le battute sono tante quante in italiano",
      all(len(getattr(schede_de, n)) == len(getattr(motore, n))
          for n in ("APERTURE", "APERTURE_SFOGO", "APERTURE_NON_SO", "APERTURE_FORSE")))
check("A10 il tedesco è fra le lingue del motore e dell'interfaccia", "de" in motore.LINGUE and "de" in lucio_ui.LINGUE)
L_de = motore.lingua("de")
uguali = [(a, b) for a, b in (("für", "fuer"), ("Größe", "groesse"), ("Maße", "masse"), ("ändern", "aendern"),
                              ("Schlüssel", "schluessel")) if motore.parole(a, L_de) != motore.parole(b, L_de)]
check("A11 dieresi e ß scritte in tutti i modi danno le stesse parole (für = fuer, Größe = groesse, Maße = masse)",
      not uguali, uguali)
r = {p: schede_de.radice(p) for p in ("gravieren", "graviere", "graviert", "ebenen", "ebene", "schneiden", "schneide")}
check("A12 le parole tedesche si riducono alla radice (gravieren = graviere = graviert, Ebenen = Ebene)",
      len({r["gravieren"], r["graviere"], r["graviert"]}) == 1 and r["ebenen"] == r["ebene"]
      and r["schneiden"] == r["schneide"], r)

# ------------------------------------------------------------------ B. con l'interfaccia in tedesco
print("B. Con l'interfaccia in tedesco")
w = avvia()
L = w.lucio
check("B1 in tedesco Lucio c'è: comando «Lucio fragen» (Ctrl+F1)",
      L is not None and "lucio" in w.acts and w.acts["lucio"].shortcut().toString() == "Ctrl+F1"
      and "Lucio" in w.acts["lucio"].text() and "Chiedi" not in w.acts["lucio"].text())
t0 = time.time()
m = L._pronto()
check("B2 il motore carica l'archivio tedesco, in meno di 3 secondi",
      m.L.codice == "de" and m.a.schede is schede_de.SCHEDE and time.time() - t0 < 3.0, round(time.time() - t0, 2))
undo = [s for s in m.b.schede if s["id"] == "cmd:undo"]
check("B3 le schede dei comandi hanno i nomi tedeschi, «Wo: …» e le domande tedesche",
      undo and "rückgängig" in undo[0]["titolo"].lower() and undo[0]["risposta"].startswith("Wo: ")
      and "Dove:" not in undo[0]["risposta"] and "zurueck" in undo[0]["domande"],
      undo[0]["titolo"] if undo else None)
trovati = proposti = 0
persi = []
nomi = [(k, a.text().replace("&", "").split("\t")[0].rstrip("…")) for k, a in w.acts.items()
        if k != "lucio" and a.isVisible() and len(a.text()) > 3 and lucio_ui.percorsi_menu(w).get(id(a))]
for k, nome in nomi:
    m.prima = None
    esito, ss = m.rispondi("wo ist der befehl " + nome)
    dentro = any(s["id"] == "cmd:" + k or s.get("mostra") == k or ("A:" + k) in s.get("refs", ())
                 or ("H:" + k) in s.get("refs", ()) or s["titolo"] == nome for s in ss)
    if dentro and esito == "risposta":
        trovati += 1
    elif dentro:
        proposti += 1
    else:
        persi.append(nome)
check(f"B4 chiesto per nome, ogni comando dei menu viene trovato o proposto (almeno 95% su {len(nomi)})",
      len(nomi) > 150 and (trovati + proposti) >= 0.95 * len(nomi), (trovati, proposti, persi[:8]))
check("B5 almeno l'80% lo trova da solo, senza chiedere", trovati >= 0.80 * len(nomi), (trovati, len(nomi)))
DOMANDE = [
    ("wie lege ich den schnitt ans ende", {"ordine_livelli", "cmd:layers:sort"}),
    ("wo ist gruppierung aufheben", {"separa", "cmd:ungroup"}),
    ("ich drücke start aber der laser graviert nichts", {"non_incide"}),
    ("wie ändere ich die sprache", {"lingua"}),
    ("die webcam meines computers geht an wenn ich das programm öffne", {"webcam_pc"}),
    ("kann man eine gestrichelte linie machen", {"tratteggio"}),
    ("wie mache ich zwei teile gleich breit", {"stessa_misura", "cmd:same_w"}),
    ("wie zeichne ich einen kreis", {"cerchio", "cmd:tool:ellipse"}),
    ("der laser schneidet 4 mm sperrholz nicht in einem durchgang", {"taglio_spesso"}),
    ("wie graviere ich einen becher", {"rotativo", "cmd:rotary"}),
    ("mein svg mit farbverlauf wird schwarz", {"sfumature_svg"}),
    ("wie verbinde ich den laser über wlan", {"wifi", "cmd:wifi_wizard"}),
]
male = []
for q, attese in DOMANDE:
    m.prima = None
    esito, ss = m.rispondi(q)
    if esito == "non_so" or not ({s["id"] for s in ss} & attese):
        male.append((q, esito, [s["id"] for s in ss]))
check(f"B6 domande scritte con parole proprie: la risposta giusta c'è almeno in {len(DOMANDE) - 1} su {len(DOMANDE)}",
      len(male) <= 1, male)
m.prima = None
check("B7 parole senza senso: «non lo so», senza inventare", m.rispondi("xyzzy plugh frobnicate")[0] == "non_so")
fuori = [m.rispondi(q)[0] for q in ("wie graviert man auf dem mond", "was kostet eine zugfahrkarte")]
check("B8 una domanda che parla d'altro non riceve mai una risposta sicura", "risposta" not in fuori, fuori)
arr = "wie zum teufel schalte ich diese verdammte ebene aus?!?"
check("B9 a una domanda arrabbiata risponde con una battuta garbata in tedesco, sempre la stessa",
      motore.sfogo(arr, m.L) and motore.apertura(arr, "risposta", m.L) in schede_de.APERTURE_SFOGO
      and motore.apertura(arr, "risposta", m.L) == motore.apertura(arr, "risposta", m.L))
st = lucio_ui.stato(w)
c1 = motore.controlla(st, m.L) or ""
c2 = motore.controlla(dict(st, collegato=True, livelli=[dict(nome="C02", forme=True, incidi=False, potenza=50.0)]), m.L)
check("B10 «guardo io» parla tedesco: laser scollegato, livello con Ausgabe spento",
      "nicht verbunden" in c1 and "«Verbinden»" in c1 and "C02" in (c2 or "") and "«Ausgabe»" in (c2 or ""), (c1, c2))
pk = motore.pacchetto("warum feuert er nicht", "0.23.9", "Classica", [], "", None, lingua="de")
check("B11 il pacchetto della domanda anonima dice «de»", pk["lingua"] == "de")

# ------------------------------------------------------------------ C. pannello
print("C. Pannello")
L.apri()
spin(0.2)
P = L.pannello
scritte = " ".join(x.text() for x in P.findChildren(QLabel))
check("C1 il pannello è in tedesco: saluto, casella, pulsante Fragen (0.23.12: senza «IM TEST»)",
      "Guten Tag. Ich bin Lucio" in scritte and "IM TEST" not in scritte and "IN PROVA" not in scritte
      and "eigenen Worten" in P.campo.placeholderText() and P.b_chiedi.text() == "Fragen", scritte[:160])
esito, _ = L.chiedi("wie lege ich den schnitt ans ende")
spin(0.2)
check("C2 una domanda in tedesco: risposta in tedesco con «Zeig es mir»",
      esito == "risposta" and "Schnitte zuletzt" in P.fumetto.text(), P.fumetto.text()[:120])
chiudi(w)

# ------------------------------------------------------------------ D. nessuna frase senza traduzione
print("D. Nessuna frase di Lucio resta senza traduzione")
src_ui = open(os.path.join(ROOT, "freelasercut", "ui", "lucio_ui.py"), encoding="utf-8").read()
src_mo = open(os.path.join(ROOT, "freelasercut", "lucio", "motore.py"), encoding="utf-8").read()


def frasi_passate(src, nomi_funzione):
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            if (getattr(n.func, "id", None) or getattr(n.func, "attr", None)) in nomi_funzione:
                out.append(n.args[0].value)
    return out


usate = set(frasi_passate(src_ui, ("_f",)) + frasi_passate(src_mo, ("f",)))
check("D1 ogni frase del programma passata dall'archivio ha la sua voce tedesca",
      not (usate - set(schede_de.FRASI)), sorted(usate - set(schede_de.FRASI))[:5])
check("D2 le voci tedesche sono le stesse di quelle inglesi (nessuna in più, nessuna in meno)",
      set(schede_de.FRASI) == set(schede_en.FRASI), sorted(set(schede_de.FRASI) ^ set(schede_en.FRASI))[:5])
check("D3 la scheda della guida in tedesco dice che Lucio parla tedesco", "Deutsch" in HELP["lucio"][1], HELP["lucio"][1][-80:])

# ------------------------------------------------------------------ E. le altre lingue
print("E. Nelle lingue che Lucio non parla")
for lingua in ("es", "fr", "pt"):
    i18n.set_language(lingua)
    w = avvia()
    check(f"E1 [{lingua}] niente Lucio", w.lucio is None and "lucio" not in w.acts)
    chiudi(w)
i18n.set_language("de")

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti messi apposta")
check("F1 un nome fra «…» che nel programma tedesco non c'è: la prova A5 lo vede",
      etichette_false(["Setz das Häkchen bei «Spalte Gibt Es Nicht» und bei «Ausgabe»."]) == ["Spalte Gibt Es Nicht"])
tolta = schede_de.FRASI.pop("Chiedi")
check("F2 una frase senza traduzione: la prova D1 la vede", "Chiedi" in (usate - set(schede_de.FRASI)))
schede_de.FRASI["Chiedi"] = tolta
vera = schede_de.radice
schede_de.radice = lambda w_: w_
L_finta = motore.Lingua("de", schede_de)
check("F3 senza la radice e senza dieresi uguali, «Größe» e «groesse» sarebbero parole diverse: la prova A11 lo vede",
      motore.parole("Größe", L_finta) != motore.parole("groesse", L_finta))
schede_de.radice = vera

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
