# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: dal collegamento con Claude (MCP) si gestiscono i piani di lavoro e le note del progetto.

Da dove viene (10/12/2026): preparando un progetto con un piano per pezzo, il collegamento non sapeva creare un piano,
passare da un piano all'altro né rinominarlo, e non scriveva le note: si è dovuto cliccare sullo schermo. Mentre si
lavorava la persona ha cambiato piano e una forma è finita sul piano sbagliato.

Modello del dato. I piani sono l'elenco `doc.plates` (nome, forme, uid); quello attivo è `doc.current`; i livelli sono
in comune. Da fuori un piano si indica con il numero (1 = primo, come sullo schermo) o con il nome.
- `flc_plate`: list, new, select, rename, duplicate, delete, move. Creare, rinominare ed eliminare non passano
  dall'annulla (come dal programma): eliminare un piano con delle forme chiede confirm=true; l'ultimo piano e quello in
  incisione non si eliminano. I nomi dati da qui non si ripetono.
- `plate` negli strumenti che lavorano sulle forme: quelli che scrivono rendono attivo quel piano (si vede dove finisce
  il disegno), quelli che leggono no. Senza `plate` tutto resta come prima.
- `flc_notes`: get, append, set (sopra una nota già scritta serve replace=true e torna il testo di prima).

Prove: (A) come si indica un piano; (B) flc_plate, azione per azione, riuscita e rifiuto; (C) `plate` negli strumenti
che scrivono, con la persona che cambia piano fra un comando e l'altro, e il G-code del piano giusto; (D) letture senza
cambiare piano; (E) macchina; (F) note; (G) stato, compatibilità, schemi MCP allineati; (H) trascinamento in corso;
(K) guasti voluti.
Uso: python tests/test_v2315_mcp_piani.py [classica|banco]
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import mcp_server, remote  # noqa: E402
from freelasercut.core.document import NOTES_MAX, Document  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


w = main_window.MainWindow()
w.show()
app.processEvents()
rs = w.remote
if rs is None:  # porta occupata sulla macchina di prova: il server si costruisce a mano, i comandi sono gli stessi
    rs = remote.RemoteServer.__new__(remote.RemoteServer)
    rs.win = w
    rs.token = "prova"
    from collections import deque

    rs.console = deque(maxlen=200)
ed = w.editor


def doc():
    return ed.doc


def cmd(_c, **args):
    """Il giro vero: testo JSON come arriva dal server MCP -> risposta."""
    return rs.handle(json.dumps({"token": rs.token, "cmd": _c, "args": args}).encode("utf-8"))


def ok(_c, **args):
    r = cmd(_c, **args)
    assert r.get("ok"), (_c, args, r)
    return r["result"]


def err(_c, **args):
    r = cmd(_c, **args)
    return "" if r.get("ok") else str(r.get("error"))


def nomi():
    return [doc().plate_name(i) for i in range(len(doc().plates))]


def conta():
    return [len(p.shapes) for p in doc().plates]


def nuovo_progetto(piani=1):
    ed.set_document(Document())
    for _ in range(piani - 1):
        ed.add_plate()
    ed.set_plate(0)
    ed.dirty = False
    app.processEvents()


cambi = []
ed.plates_changed.connect(lambda: cambi.append(doc().current))

# ================================================================== A. come si indica un piano
print("--- A. numero o nome")
nuovo_progetto(3)
ed.rename_plate(1, "Stella")
ed.rename_plate(2, "Pizzo")
pi = rs._plate_index
check("A1 numero da 1: 1 = primo piano, 3 = terzo; 2.0 vale 2", pi(1) == 0 and pi(3) == 2 and pi(2.0) == 1)
check("A2 nome esatto e nome senza badare alle maiuscole", pi("Stella") == 1 and pi("pizzo") == 2 and pi(" Pizzo ") == 2)
check("A3 il nome predefinito («Piano 1») e il numero scritto come testo", pi("Piano 1") == 0 and pi("2") == 1)


def rifiuta(ref):
    try:
        pi(ref)
    except remote.RemoteError as ex:
        return str(ex)
    return ""


check("A4 numero che non c'è (0, 4, -1): rifiutato, e il messaggio elenca i piani",
      all("«Stella»" in rifiuta(n) and "«Pizzo»" in rifiuta(n) for n in (0, 4, -1)), rifiuta(0))
check("A5 nome che non c'è, testo vuoto, vero/falso, niente: rifiutati",
      all(rifiuta(x) for x in ("Abete", "", "  ", True, False, None, 1.5, [1])))
ed.rename_plate(0, "Stella")  # dal programma due piani possono avere lo stesso nome
check("A6 due piani con lo stesso nome: il nome è rifiutato e si chiede il numero; con il numero va",
      "numero" in rifiuta("Stella") and pi(1) == 0 and pi(2) == 1, rifiuta("Stella"))
ed.rename_plate(0, "7")
check("A7 un piano che si chiama «7»: «7» è il suo nome, non il settimo piano", pi("7") == 0)

# ================================================================== B. flc_plate
print("--- B. flc_plate")
nuovo_progetto(1)
r = ok("plate", action="list")
check("B1 list su un progetto nuovo: un piano, attivo, senza forme",
      r == {"active": 1, "plates": [{"number": 1, "name": "Piano 1", "shapes": 0, "active": True}]}, r)
r = ok("plate", action="new")
check("B2 new senza nome: «Piano 2», diventa attivo, il progetto risulta modificato",
      nomi() == ["Piano 1", "Piano 2"] and doc().current == 1 and r["active"] == 2 and ed.dirty, (nomi(), r))
r = ok("plate", action="new", name="Stella")
check("B3 new con il nome: «Stella», attivo", nomi()[-1] == "Stella" and doc().current == 2 and r["plates"][2]["active"])
r = ok("plate", action="new", name="stella")
check("B4 new con un nome che c'è già: prende un numero, i nomi restano diversi",
      nomi()[-1] == "stella 2" and len(set(n.casefold() for n in nomi())) == 4, nomi())
check("B5 new con un nome non valido (due righe, troppo lungo, un numero al posto del testo): rifiutato, nessun piano in più",
      err("plate", action="new", name="a\nb") and err("plate", action="new", name="x" * 81)
      and err("plate", action="new", name=5) and len(doc().plates) == 4)
r = ok("plate", action="select", plate=1)
check("B6 select con il numero", doc().current == 0 and r["active"] == 1)
ok("plate", action="select", plate="Stella")
check("B7 select con il nome", doc().current == 2)
check("B8 select senza piano o di un piano che non c'è: rifiutato, resta dov'era",
      err("plate", action="select") and err("plate", action="select", plate=9) and doc().current == 2)
ok("plate", action="rename", name="Cristallo")
check("B9 rename senza piano: rinomina quello attivo", nomi()[2] == "Cristallo")
ok("plate", action="rename", plate=1, name="Cristallo")
check("B10 rename con un nome già usato: prende un numero", nomi()[0] == "Cristallo 2", nomi())
ok("plate", action="rename", plate=1, name="Cristallo 2")
check("B11 rename con lo stesso nome che ha già: resta com'è (niente «3»)", nomi()[0] == "Cristallo 2", nomi())
check("B12 rename senza nome o con il nome vuoto: rifiutato",
      err("plate", action="rename", plate=1) and err("plate", action="rename", plate=1, name="  ")
      and nomi()[0] == "Cristallo 2")
ok("plate", action="select", plate=1)
a = ok("add_shape", type="rect", width=20, height=10, x=30, y=30)
b = ok("add_shape", type="circle", width=12, x=80, y=40)
r = ok("plate", action="duplicate")
k = len(doc().plates) - 1
copie = doc().plates[k].shapes
check("B13 duplicate: piano nuovo in fondo, attivo, con le copie delle forme (stesse misure, id nuovi)",
      doc().current == k and len(copie) == 2 and {s.id for s in copie}.isdisjoint({a["id"], b["id"]})
      and abs(copie[0].bounds().width() - 20) < 1e-6 and abs(copie[1].bounds().width() - 12) < 1e-6
      and len(doc().plates[0].shapes) == 2, (conta(), nomi()))
ok("plate", action="duplicate", plate=1, name="Foglie")
check("B14 duplicate con il nome", nomi()[-1] == "Foglie" and conta()[-1] == 2)
# ---- delete
n_prima, nomi_prima = conta(), nomi()
e = err("plate", action="delete", plate="Foglie")
check("B15 delete di un piano con delle forme senza conferma: rifiutato, niente è cambiato, il messaggio dice quante "
      "forme e che non si annulla", "2 oggetti" in e and "annullare" in e and conta() == n_prima and nomi() == nomi_prima, e)
check("B16 …e una conferma che non è «vero» (testo \"true\", 1) non basta",
      err("plate", action="delete", plate="Foglie", confirm="true") and err("plate", action="delete", plate="Foglie", confirm=1)
      and conta() == n_prima)
check("B17 delete senza dire quale piano: rifiutato (non si elimina mai «quello attivo» per sottinteso)",
      err("plate", action="delete") and err("plate", action="delete", confirm=True) and conta() == n_prima)
r = ok("plate", action="delete", plate="Foglie", confirm=True)
check("B18 delete con la conferma: il piano non c'è più, gli altri sono intatti, la risposta dice che cosa è stato tolto",
      "Foglie" not in nomi() and conta() == n_prima[:-1] and r["deleted"] == "Foglie" and r["shapes_deleted"] == 2, r)
vuoto = nomi().index("Piano 2") + 1
r = ok("plate", action="delete", plate=vuoto)
check("B19 delete di un piano vuoto: non serve la conferma", "Piano 2" not in r["plates"][vuoto - 1]["name"]
      and len(doc().plates) == len(n_prima) - 2, nomi())
ok("plate", action="select", plate=1)
uid = doc().plates[0].uid
w._job_plate, w.ctl._job_active = uid, True
e = err("plate", action="delete", plate=1, confirm=True)
r = ok("plate", action="list")
w._job_plate, w.ctl._job_active = None, False
check("B20 delete del piano che il laser sta incidendo: rifiutato anche con la conferma; list lo segna",
      "incisione" in e and len(doc().plates[0].shapes) == 2 and r["plates"][0].get("engraving") is True
      and "engraving" not in r["plates"][1], (e, r))
nuovo_progetto(1)
ok("add_shape", type="rect", width=10, x=20, y=20)
check("B21 delete dell'unico piano: rifiutato anche con la conferma",
      "unico" in err("plate", action="delete", plate=1, confirm=True) and len(doc().plates) == 1 and conta() == [1])
# ---- move
nuovo_progetto(2)
ed.rename_plate(1, "Arrivo")
s1 = ok("add_shape", type="rect", width=20, height=10, x=40, y=40)
s2 = ok("add_shape", type="circle", width=10, x=90, y=40)
r = ok("plate", action="move", ids=[s1["id"]], plate="Arrivo")
check("B22 move: la forma passa sull'altro piano nella stessa posizione; il piano attivo non cambia",
      r["moved"] == 1 and conta() == [1, 1] and doc().current == 0 and doc().plates[1].shapes[0].id == s1["id"]
      and abs(doc().plates[1].shapes[0].bounds().center().x() - 40) < 1e-6, (r, conta()))
ok("undo")
check("B23 …e si annulla dal piano di partenza: la forma torna qui e sparisce di là", conta() == [2, 0])
check("B24 move sullo stesso piano, senza piano, con id che non ci sono: rifiutato, niente si sposta",
      err("plate", action="move", ids=[s1["id"]], plate=1) and err("plate", action="move", ids=[s1["id"]])
      and err("plate", action="move", ids=["non-esiste"], plate=2) and conta() == [2, 0])
check("B25 azione sconosciuta: rifiutata", "action" in err("plate", action="svuota"))

# ================================================================== C. plate negli strumenti che scrivono
print("--- C. il piano di destinazione")
nuovo_progetto(3)
for i, nm in enumerate(("Cristallo", "Stella", "Pizzo")):
    ed.rename_plate(i, nm)
cambi.clear()
r = ok("add_shape", type="rect", width=20, height=10, x=30, y=30, plate="Stella")
check("C1 add_shape con plate: la forma è su quel piano, che diventa attivo (si vede), e la risposta lo dice",
      conta() == [0, 1, 0] and doc().current == 1 and r["plate"] == "Stella" and cambi, (conta(), r.get("plate")))
ed.set_plate(0)  # la persona, nel frattempo, apre un altro piano
r = ok("add_shape", type="circle", width=12, x=70, y=30, plate="Stella")
check("C2 la persona cambia piano fra un comando e l'altro: con plate la forma finisce lo stesso dove deve",
      conta() == [0, 2, 0] and doc().current == 1 and r["plate"] == "Stella", conta())
ed.set_plate(0)
r = ok("add_text", text="Pizzo", x=50, y=50, size=8, font="futural", plate=3)
check("C3 add_text con plate (numero)", conta() == [0, 2, 1] and doc().current == 2 and r["plate"] == "Pizzo", conta())
r = ok("add_shape", type="rect", width=5, x=10, y=10)
check("C4 senza plate: come prima, sul piano attivo; con più piani la risposta dice quale",
      conta() == [0, 2, 2] and r["plate"] == "Pizzo")
ed.set_plate(0)
stella = [s.id for s in doc().plates[1].shapes]
r = ok("transform", ids=[stella[0]], dx=10, plate="Stella")
check("C5 transform con plate: sposta la forma di quel piano (di 10 mm esatti)",
      doc().current == 1 and abs(doc().plates[1].shapes[0].bounds().center().x() - 40) < 1e-6)
ed.set_plate(0)
e = err("transform", ids=[stella[0]], dx=10)
check("C6 senza plate, dal piano sbagliato: la forma non si trova (come prima) e non si sposta",
      "non trovate" in e and abs(doc().plates[1].shapes[0].bounds().center().x() - 40) < 1e-6, e)
r = ok("select", ids="all", plate=2)
check("C7 select con plate", doc().current == 1 and sorted(r) == sorted(stella))
ed.set_plate(2)
ok("delete", ids=[stella[1]], plate="Stella")
check("C8 delete con plate: toglie la forma di quel piano e solo quella", conta() == [0, 1, 2])
ed.set_plate(0)
ok("undo", plate="Stella")
check("C9 undo con plate: annulla l'ultima azione di quel piano (la sua cronologia)", conta() == [0, 2, 2] and doc().current == 1)
ok("redo", plate=2)
check("C10 redo con plate", conta() == [0, 1, 2])
ok("undo", plate=2)
ed.set_plate(0)
r = ok("arrange", action="duplicate", ids="all", plate="Stella")
check("C11 arrange con plate", conta() == [0, 4, 2] and doc().current == 1)
svg = os.path.join(_T, "pezzo.svg")
with open(svg, "w", encoding="utf-8") as fh:
    fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="30mm" height="20mm" viewBox="0 0 30 20">'
             '<rect x="1" y="1" width="28" height="18" fill="none" stroke="black"/></svg>')
ed.set_plate(1)
r = ok("import_file", path=svg, x=60, y=60, plate="Cristallo")
check("C12 import_file con plate: il file entra su quel piano", conta()[0] >= 1 and conta()[1:] == [4, 2] and doc().current == 0, conta())
check("C13 plate che non c'è: rifiutato prima di fare qualunque cosa, e il messaggio elenca i piani",
      "«Stella»" in err("add_shape", type="rect", width=5, plate="Abete") and conta()[1:] == [4, 2]
      and err("add_shape", type="rect", width=5, plate=0) and err("add_shape", type="rect", width=5, plate=True))
n0 = conta()
r = cmd("add_shape", type="rect", width=5, x=10, y=10, plate=None)
check("C14 plate vuoto (null): come non averlo messo", r.get("ok") and conta()[doc().current] == n0[doc().current] + 1)
ok("undo")
# ---- il G-code del piano giusto (controllo numerico: le righe sono quelle che il programma prepara per quel piano)
nuovo_progetto(2)
ed.rename_plate(1, "Secondo")
ok("add_shape", type="rect", width=40, height=20, x=60, y=60, layer=1, plate=1)
ok("add_shape", type="circle", width=15, x=100, y=100, layer=1, plate=2)
ed.set_plate(0)
g1, g2 = os.path.join(_T, "uno.gcode"), os.path.join(_T, "due.gcode")
r2 = ok("save_gcode", path=g2, plate="Secondo")
ed.set_plate(1)  # la persona guarda il secondo piano
r1 = ok("save_gcode", path=g1, plate=1)
ed.set_plate(1)
atteso2 = "\n".join(w.build_job(show=False).lines) + "\n"
ed.set_plate(0)
atteso1 = "\n".join(w.build_job(show=False).lines) + "\n"
t1, t2 = open(g1, encoding="utf-8").read(), open(g2, encoding="utf-8").read()
check("C15 save_gcode con plate: ogni file ha le righe del suo piano, identiche a quelle preparate dal programma",
      t1 == atteso1 and t2 == atteso2 and t1 != t2 and r1["lines"] == len(atteso1.splitlines()), (len(t1), len(t2)))
r = ok("estimate_job", plate="Secondo")
b = r["bounds_mm"]
check("C16 estimate_job con plate: ingombro del cerchio del secondo piano (15 × 15 mm attorno a 100;100)",
      b is not None and abs(b[2] - 15) < 0.5 and abs(b[3] - 15) < 0.5 and abs(b[0] + b[2] / 2 - 100) < 0.5, b)

# ================================================================== D. letture
print("--- D. leggere un piano senza cambiarlo")
nuovo_progetto(2)
ed.rename_plate(1, "Altro")
ok("add_shape", type="rect", width=40, height=20, x=60, y=60, plate=1)
ok("add_shape", type="circle", width=15, x=200, y=150, plate=2)
ok("add_shape", type="circle", width=10, x=220, y=150, plate=2)
ed.set_plate(0)
cambi.clear()
sel0 = ok("select", ids="all")
r = ok("list_shapes", plate="Altro")
check("D1 list_shapes con plate: le forme di quel piano; il piano attivo e la selezione restano quelli, nessun "
      "cambio sullo schermo", len(r) == 2 and all(x["type"] == "ellipse" for x in r) and doc().current == 0
      and not cambi and [s.id for s in ed.selection] == sel0, (len(r), cambi))
r1 = ok("snapshot", width=400)
r2 = ok("snapshot", width=400, plate=2, ids="all")
check("D2 snapshot con plate: disegna le forme di quel piano (i due cerchi più 5 mm per lato: 42,5 × 25 mm da 187,5;137,5), senza cambiare piano",
      r2["area_mm"] == [187.5, 137.5, 42.5, 25.0] and r2["png_base64"] != r1["png_base64"]
      and doc().current == 0 and not cambi, r2["area_mm"])
check("D3 «selection» di un altro piano non esiste: rifiutata", "selezione" in err("snapshot", plate=2, ids="selection")
      and doc().current == 0)
e = err("snapshot", plate=2, ids=["non-esiste"])
check("D4 una lettura che fallisce a metà lascia il piano attivo com'era", e and doc().current == 0 and not cambi
      and len(doc().shapes) == 1)
check("D5 list_shapes senza plate: come prima (piano attivo)", len(ok("list_shapes")) == 1)

# ================================================================== E. macchina
print("--- E. macchina")
remote.scrivi_scelta(True, macchina=True)  # 0.24.0: permesso a parte
ed.set_plate(0)
r = cmd("machine", action="console", plate=2)
check("E1 machine con plate su un'azione che non riguarda i piani (console): il piano non cambia", r.get("ok") and doc().current == 0)
e = err("machine", action="frame", plate="Abete")
check("E2 machine frame con un piano che non c'è: rifiutato", "Abete" in e and doc().current == 0, e)
e = err("machine", action="start_job", plate=2)
check("E3 machine start_job con plate, macchina non collegata: rifiutato (nessun avvio), e il piano chiesto è quello attivo",
      "connessa" in e and doc().current == 1, e)

# ================================================================== F. note
print("--- F. note del progetto")
nuovo_progetto(2)
nt = w.notes_tab
r = ok("notes", action="get")
check("F1 get su un progetto nuovo: vuote", r == {"text": "", "chars": 0, "max_chars": NOTES_MAX}, r)
r = ok("notes", action="append", text="Prima riga")
check("F2 append su note vuote: il testo è nel progetto, nel foglietto «Note» e il progetto risulta modificato",
      doc().notes == "Prima riga" and nt.edit.toPlainText() == "Prima riga" and ed.dirty and r["chars"] == 10, doc().notes)
ok("notes", action="append", text="Seconda riga\r\nTerza")
check("F3 append: va a capo da solo; i fine riga di Windows diventano normali",
      doc().notes == "Prima riga\nSeconda riga\nTerza" and nt.edit.toPlainText() == doc().notes, repr(doc().notes))
e = err("notes", action="set", text="Tutto nuovo")
check("F4 set sopra una nota già scritta senza replace: rifiutato, la nota resta",
      "replace" in e and "append" in e and doc().notes.startswith("Prima riga"), e)
r = ok("notes", action="set", text="Tutto nuovo", replace=True)
check("F5 set con replace=true: sostituisce e restituisce il testo di prima",
      doc().notes == "Tutto nuovo" and r["previous"] == "Prima riga\nSeconda riga\nTerza" and nt.edit.toPlainText() == "Tutto nuovo")
nt.edit.undo()
app.processEvents()
check("F6 Ctrl+Z nel foglietto delle note annulla la scrittura di Claude", doc().notes == "Prima riga\nSeconda riga\nTerza", repr(doc().notes))
prima = doc().notes
check("F7 testo oltre il limite: rifiutato per intero (niente tagli a metà), la nota resta",
      "massimo" in err("notes", action="set", text="x" * (NOTES_MAX + 1), replace=True)
      and "massimo" in err("notes", action="append", text="x" * NOTES_MAX) and doc().notes == prima)
check("F8 senza testo, con un numero al posto del testo, append vuoto, azione sconosciuta: rifiutati",
      err("notes", action="set") and err("notes", action="append", text=5) and err("notes", action="append", text="  ")
      and err("notes", action="cancella") and doc().notes == prima)
ok("plate", action="rename", plate=2, name="Provino")
ok("add_shape", type="rect", width=10, x=20, y=20, plate="Provino")
f = os.path.join(_T, "con note.flcut")
ok("save_project", path=f)
d2 = Document.load(f)
check("F9 salvato e riaperto: note, nomi dei piani e forme sono nel file",
      d2.notes == prima and d2.plate_name(1) == "Provino" and [len(p.shapes) for p in d2.plates] == [0, 1] and not ed.dirty)
ed.set_plate(0)
ok("notes", action="append", text="dal primo piano")
ed.set_plate(1)
check("F10 le note sono del progetto, non del piano: da un altro piano si legge lo stesso testo",
      ok("notes", action="get")["text"].endswith("dal primo piano"))
nuovo_progetto(1)
app.processEvents()
check("F11 progetto nuovo: note vuote anche nel foglietto", ok("notes", action="get")["chars"] == 0 and nt.edit.toPlainText() == "")
r = ok("notes", action="set", text="")
check("F12 set vuoto su note vuote: niente da fare, il progetto non risulta modificato", r["chars"] == 0 and not ed.dirty)

# ================================================================== G. stato, compatibilità, schemi
print("--- G. stato, compatibilità, schemi MCP")
nuovo_progetto(1)
r = ok("add_shape", type="rect", width=20, height=10, x=30, y=30)
check("G1 con un piano solo la risposta di add_shape è quella di prima (nessuna voce «plate»)",
      "plate" not in r and set(r) == {"id", "type", "name", "layer", "x", "y", "width", "height", "center", "locked"}, sorted(r))
ok("plate", action="new", name="Due")
ok("notes", action="append", text="abc")
st = ok("status")
check("G2 status: le voci di prima più il numero del piano attivo e la lunghezza delle note",
      st["plate"] == "Due" and st["plates"] == ["Piano 1", "Due"] and st["plate_number"] == 2 and st["notes_chars"] == 3
      and {"document", "shapes", "selection", "bed_mm", "machine", "layers", "undo"} <= set(st), sorted(st))
check("G3 un comando che non lavora sui piani rifiuta «plate» come ogni argomento sconosciuto",
      "argomenti non validi" in err("list_layers", plate=1) and "argomenti non validi" in err("notes", action="get", plate=1))
check("G4 richiesta con il token sbagliato: rifiutata",
      not rs.handle(json.dumps({"token": "x", "cmd": "plate", "args": {"action": "new"}}).encode()).get("ok")
      and len(doc().plates) == 2)
tools = {t[1]: t for t in mcp_server.TOOLS}
con_plate = {c for c, t in tools.items() if "plate" in t[3]["properties"]}
check("G5 schemi MCP e server allineati: «plate» è negli strumenti che lo accettano e solo in quelli",
      con_plate == set(remote.PIANO_CMDS) | {"plate", "machine"}, sorted(con_plate ^ (set(remote.PIANO_CMDS) | {"plate", "machine"})))
check("G6 ogni strumento MCP ha il suo comando nel programma; i due nuovi ci sono; nomi senza doppioni",
      all(callable(getattr(rs, "c_" + c, None)) for c in tools) and {"plate", "notes"} <= set(tools)
      and len(tools) == len(mcp_server.TOOLS) == 33 and len({t[0] for t in mcp_server.TOOLS}) == 33, len(mcp_server.TOOLS))
check("G7 negli schemi: chi legge dice che non cambia piano, chi scrive dice che lo rende attivo",
      "non cambia" in tools["list_shapes"][3]["properties"]["plate"]["description"]
      and "non cambia" in tools["snapshot"][3]["properties"]["plate"]["description"]
      and all("lo diventa" in tools[c][3]["properties"]["plate"]["description"] for c in remote.PIANO_SCRITTURA))
check("G8 le istruzioni per Claude dicono di passare sempre plate con più piani e non danno per scontata una macchina",
      "flc_plate" in mcp_server.INSTRUCTIONS and "passa sempre plate" in mcp_server.INSTRUCTIONS
      and "Longer" not in mcp_server.INSTRUCTIONS and "conferma" in mcp_server.INSTRUCTIONS)
check("G9 gli schemi sono JSON valido e ogni «required» è fra le proprietà",
      all(set(t[3]["required"]) <= set(t[3]["properties"]) for t in mcp_server.TOOLS)
      and json.loads(json.dumps([t[3] for t in mcp_server.TOOLS])))

# ================================================================== H. trascinamento in corso
print("--- H. la persona sta trascinando qualcosa")
nuovo_progetto(2)
ok("add_shape", type="rect", width=20, height=10, x=30, y=30, plate=1)
vero_bottoni, vero_pending = QApplication.mouseButtons, ed._pending
QApplication.mouseButtons = staticmethod(lambda: Qt.LeftButton)
ed._pending = ("finto",)
try:
    stato = (conta(), doc().current, nomi())
    e1 = err("plate", action="select", plate=2)
    e2 = err("plate", action="new")
    e3 = err("plate", action="duplicate", plate=1)
    e4 = err("add_shape", type="rect", width=5, plate=2)
    letto = cmd("list_shapes", plate=2)
    check("H1 con il mouse premuto a metà di un'azione: cambiare piano, crearne o duplicarne uno e scrivere su un altro "
          "piano sono rifiutati, e niente cambia", all("trascinamento" in e for e in (e1, e2, e3, e4))
          and (conta(), doc().current, nomi()) == stato, (e1, e2, e3, e4))
    check("H2 …ma leggere un altro piano si può", letto.get("ok") and letto["result"] == [] and doc().current == 0)
finally:
    QApplication.mouseButtons = vero_bottoni
    ed._pending = vero_pending
check("H3 finito il trascinamento tutto torna a funzionare", ok("plate", action="select", plate=2)["active"] == 2)

# ================================================================== K. guasti voluti
print("--- K. guasti voluti")


def gara():
    """Il caso da cui nasce la modifica: la persona cambia piano e Claude aggiunge sul piano che aveva scelto."""
    nuovo_progetto(2)
    ed.rename_plate(1, "Stella")
    ed.set_plate(0)
    cmd("add_shape", type="rect", width=5, x=10, y=10, plate="Stella")
    return conta() == [0, 1]


vero = rs._on_plate
rs._on_plate = lambda c, fn, ref, args: fn(**args)  # come prima della modifica: il piano chiesto non conta
check("K1 guasto voluto (il piano chiesto viene ignorato): la prova C2 se ne accorge", not gara())
rs._on_plate = vero
check("K1b …e senza il guasto passa", gara())

vero = remote.PIANO_LETTURA
remote.PIANO_LETTURA = frozenset()  # le letture cambiano piano come le scritture
nuovo_progetto(2)
cambi.clear()
cmd("list_shapes", plate=2)
check("K2 guasto voluto (la lettura cambia il piano sotto gli occhi): la prova D1 se ne accorge", doc().current != 0 or cambi)
remote.PIANO_LETTURA = vero
nuovo_progetto(2)
cambi.clear()
cmd("list_shapes", plate=2)
check("K2b …e senza il guasto passa", doc().current == 0 and not cambi)

vero = rs._unique_plate_name
rs._unique_plate_name = lambda name, skip=None: name
nuovo_progetto(1)
cmd("plate", action="new", name="Stella")
cmd("plate", action="new", name="Stella")
check("K3 guasto voluto (nomi doppi ammessi): la prova B4 se ne accorge", len(set(nomi())) < len(nomi()))
rs._unique_plate_name = vero

vero = rs._write_notes
rs._write_notes = lambda new: None
nuovo_progetto(1)
cmd("notes", action="append", text="x")
check("K4 guasto voluto (le note non vengono scritte): la prova F2 se ne accorge", doc().notes != "x")
rs._write_notes = vero

nuovo_progetto(2)
ok("add_shape", type="rect", width=5, x=10, y=10, plate=2)
ed.remove_plate(1)  # quello che farebbe delete senza la domanda di conferma
check("K5 guasto voluto (eliminare senza conferma): l'invariante di B15, «niente è cambiato», se ne accorge", conta() != [0, 1])

print(f"\n{sum(results)}/{len(results)} controlli passati [{UI}]")
esci(0 if all(results) else 1)
