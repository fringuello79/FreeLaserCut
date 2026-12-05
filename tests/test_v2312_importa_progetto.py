# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Importare un progetto .flcut dentro quello aperto (chiesto da Francesco, email del 4/12/2026).

Prima «Importa» di un .flcut apriva quel progetto al posto di quello aperto. Ora, se il progetto aperto ha già
qualcosa, le forme del .flcut entrano dentro con i loro livelli e parametri, in un'azione sola (Ctrl+Z le toglie).
Con il progetto vuoto resta tutto come prima: il .flcut si apre come progetto.

A. regole dei livelli (libero, uguale, diverso → livello libero, nessun livello libero, livello degli attrezzi)
B. forme: identificativi, distanze fisse, gruppi, foto con lo stesso identificativo, piani di lavoro del sorgente
C. dalla finestra: Importa, trascinamento, posizioni, annulla e ripeti, variabili dei testi, nome e file del progetto,
   livello nascosto, messaggi, file rovinato, progetto vuoto, stesso file due volte
X. guasti messi apposta
Uso: python tests/test_v2312_importa_progetto.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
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


from PIL import Image  # noqa: E402
from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
avvisi = []
QMessageBox.warning = staticmethod(lambda parent, titolo, testo, *a, **k: avvisi.append(testo) or QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from freelasercut.core import document as D  # noqa: E402
from freelasercut.core import variables  # noqa: E402
from freelasercut.core.document import Document, GroupShape, ImageShape, RectShape  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)


def rett(x, y, lato, livello):
    r = RectShape(lato, lato)
    r.tf = QTransform.fromTranslate(x, y)
    r.layer = livello
    return r


def progetto(forme, livelli=None):
    """forme: [(x, y, lato, livello)]; livelli: {indice: {campo: valore}}"""
    doc = Document()
    for f in forme:
        doc.add(f if not isinstance(f, tuple) else rett(*f))
    for idx, campi in (livelli or {}).items():
        cs = doc.layer(idx)
        for k, v in campi.items():
            setattr(cs, k, v)
    return doc


def dati(cs):
    return (cs.mode, cs.speed, cs.power_max, cs.passes)


# ====================================================================== A. regole dei livelli
print("--- A. livelli")
qui = progetto([(10, 10, 20, 1), (50, 10, 20, 2)], {1: dict(speed=1000, power_max=20), 2: dict(speed=2000, power_max=40)})
la = progetto([(10, 60, 20, 1), (50, 60, 20, 2), (90, 60, 20, 5)],
              {1: dict(speed=1000, power_max=20, name="Stesso"), 2: dict(speed=300, power_max=90, passes=3, mode="fill"),
               5: dict(speed=555, power_max=55)})
la.layer(1).show = False
p = D.import_plan(qui, la)
liv = [s.layer for s in p["shapes"]]
check("A1 livello usato con le stesse impostazioni (nome e «visibile» non contano): le forme restano lì",
      liv[0] == 1 and 1 not in p["layers"], (liv, list(p["layers"])))
check("A2 livello usato con impostazioni diverse: le forme passano sul primo livello libero, con le LORO impostazioni",
      liv[1] == 3 and p["moved"] == [(2, 3)] and dati(p["layers"][3]) == ("fill", 300, 90, 3) and p["layers"][3].index == 3,
      (liv, p["moved"]))
check("A3 livello non usato qui: prende le impostazioni del progetto importato",
      liv[2] == 5 and dati(p["layers"][5]) == ("line", 555, 55, 1))
check("A4 il progetto di arrivo non è stato toccato dal piano", dati(qui.layers[2]) == ("line", 2000, 40, 1)
      and 5 not in qui.layers and len(qui.shapes) == 2)
check("A5 «incidono allo stesso modo»: cambia con velocità, potenza, passate, modalità; non con nome e visibile",
      D.same_engraving(qui.layer(1), la.layer(1)) and not D.same_engraving(qui.layer(2), la.layer(2))
      and not D.same_engraving(D.default_layer(4), D.replace(D.default_layer(4), passes=2))
      if hasattr(D, "replace") else D.same_engraving(qui.layer(1), la.layer(1))
      and not D.same_engraving(qui.layer(2), la.layer(2)))
pieno = progetto([(5 * k, 5, 3, k) for k in range(0, 30)], {k: dict(speed=100 + k) for k in range(0, 30)})
la2 = progetto([(10, 60, 20, 7)], {7: dict(speed=9999)})
p2 = D.import_plan(pieno, la2)
check("A6 nessun livello libero: le forme restano sul loro livello con le impostazioni di qui, e il piano lo dice",
      p2["kept"] == [7] and p2["moved"] == [] and p2["shapes"][0].layer == 7 and 7 not in p2["layers"], p2["kept"])
att = progetto([(10, 10, 20, 30)], {30: dict(speed=111)})
la3 = progetto([(10, 60, 20, 30), (40, 60, 20, 31)], {30: dict(speed=222), 31: dict(speed=333)})
p3 = D.import_plan(att, la3)
check("A7 livelli degli attrezzi: mai spostati su un livello da incidere",
      [s.layer for s in p3["shapes"]] == [30, 31] and p3["moved"] == [] and p3["kept"] == [30] and 31 in p3["layers"])
due = progetto([(10, 10, 20, 1), (50, 10, 20, 2), (90, 10, 20, 3)], {k: dict(speed=100 * k) for k in (1, 2, 3)})
la4 = progetto([(10, 60, 20, 1), (50, 60, 20, 2), (90, 60, 20, 4)], {1: dict(speed=7), 2: dict(speed=8), 4: dict(speed=9)})
p4 = D.import_plan(due, la4)
check("A8 due livelli da spostare: due livelli liberi diversi, mai uno che il progetto importato usa già",
      p4["moved"] == [(1, 5), (2, 6)] and [s.layer for s in p4["shapes"]] == [5, 6, 4]
      and p4["layers"][5].speed == 7 and p4["layers"][6].speed == 8 and p4["layers"][4].speed == 9, p4["moved"])

# ====================================================================== B. forme
print("--- B. forme")
qui = progetto([(10, 10, 20, 1)])
la = progetto([(10, 60, 20, 1), (50, 60, 20, 1)])
la.shapes[1].ties = [{"ref": la.shapes[0].id, "axis": "x", "d": 5.0, "er": 1, "es": 0, "side": 1}]
ids = [s.id for s in la.shapes]
p = D.import_plan(qui, la)
check("B1 identificativi che qui non ci sono: restano, con le distanze fisse fra le forme importate",
      [s.id for s in p["shapes"]] == ids and p["shapes"][1].ties and p["shapes"][1].ties[0]["ref"] == ids[0])
la = progetto([(10, 60, 20, 1), (50, 60, 20, 1)])
la.shapes[0].id = qui.shapes[0].id
g = GroupShape([rett(0, 0, 5, 1), rett(9, 0, 5, 1)])
la.add(g)
p = D.import_plan(qui, la)
tutti = [s.id for s in D._deep(p["shapes"])]
check("B2 un identificativo già presente qui: tutte le forme importate ne prendono di nuovi (anche dentro i gruppi)",
      qui.shapes[0].id not in tutti and len(set(tutti)) == len(tutti) == 5)
img_a, img_b = Image.new("L", (4, 4), 10), Image.new("L", (4, 4), 200)


def con_foto(iid, img, livello=9):
    doc = Document()
    doc.images[iid] = img
    s = ImageShape(iid, 20, 20, 4, 4) if ImageShape.__init__.__code__.co_argcount >= 6 else ImageShape(iid, 20, 20)
    s.layer = livello
    doc.add(s)
    doc.layer(livello).mode = "image"
    return doc


try:
    qui_f, la_f = con_foto("abc", img_a), con_foto("abc", img_b)
    p = D.import_plan(qui_f, la_f)
    nuovo = p["shapes"][0].image_id
    ok_b3 = nuovo != "abc" and p["images"] == {nuovo: img_b} and qui_f.images["abc"] is img_a
    la_g = con_foto("abc", Image.new("L", (4, 4), 10))
    p = D.import_plan(qui_f, la_g)
    ok_b4 = p["shapes"][0].image_id == "abc"
    la_h = con_foto("zzz", img_b)
    p = D.import_plan(qui_f, la_h)
    ok_b5 = p["shapes"][0].image_id == "zzz" and p["images"] == {"zzz": img_b}
except Exception as ex:  # noqa: BLE001
    ok_b3 = ok_b4 = ok_b5 = False
    print("        errore nelle foto:", type(ex).__name__, ex)
check("B3 foto con lo stesso identificativo ma diversa: quella importata ne prende uno nuovo, quella di qui resta", ok_b3)
check("B4 stessa foto con lo stesso identificativo: resta com'è (non si raddoppia)", ok_b4)
check("B5 foto con un identificativo che qui non c'è: entra con il suo", ok_b5)
la = progetto([(10, 60, 20, 1)])
i2 = la.add_plate()
la.plates[i2].shapes = [rett(0, 0, 9, 4), rett(20, 0, 9, 4)]
la.current = i2
p = D.import_plan(progetto([(0, 0, 5, 1)]), la)
check("B6 progetto con più piani di lavoro: entrano le forme del piano che aveva aperto, e il piano dice quanti erano",
      len(p["shapes"]) == 2 and p["plates"] == 2 and p["plate_name"] == la.plate_name(i2), (len(p["shapes"]), p["plates"]))
p = D.import_plan(progetto([(0, 0, 5, 1)]), Document())
check("B7 progetto senza forme: piano vuoto, nessun errore", p["shapes"] == [] and p["layers"] == {} and p["moved"] == [])

# ====================================================================== C. dalla finestra
print("--- C. finestra")


def spin(t=0.15):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = mw.build_main_window()
w.resize(1400, 900)
w.show()
spin(0.5)
ed = w.editor
BX, BY = w.profile.bed_x, w.profile.bed_y
F_LA = os.path.join(TMP, "Portachiavi.flcut")
la = progetto([(30, 40, 20, 1), (60, 40, 20, 2)], {1: dict(speed=1500, power_max=30), 2: dict(speed=300, power_max=90, passes=3)})
variables.from_dict({"serial": 77, "step": 5})
la.save(F_LA)
variables.from_dict({"serial": 3, "step": 1})


def apri_qui():
    ed.set_document(progetto([(100, 100, 30, 2)], {2: dict(speed=2000, power_max=40)}))
    ed.doc.name = "Lavoro di oggi"
    ed.doc.path = os.path.join(TMP, "oggi.flcut")
    ed.dirty = False
    w._import_project_msg = ""
    spin(0.1)


apri_qui()
w.import_files([F_LA])
spin(0.2)
doc = ed.doc
check("C1 Importa di un .flcut con il progetto pieno: le due forme entrano, quella di qui resta (3 in tutto)",
      len(doc.shapes) == 3 and doc.name == "Lavoro di oggi" and doc.path.endswith("oggi.flcut"),
      (len(doc.shapes), doc.name, doc.path))
nuove = doc.shapes[1:]
check("C2 posizioni del progetto importato tenute (sono dentro il piano)", [(round(s.bounds().left(), 3), round(
    s.bounds().top(), 3)) for s in nuove] == [(30.0, 40.0), (60.0, 40.0)], [s.bounds() for s in nuove])
check("C3 livelli: C01 era libero e prende i suoi parametri; C02 era usato con altri: le forme importate vanno su C03 "
      "con i loro, e il C02 di qui non cambia", [s.layer for s in nuove] == [1, 3] and dati(doc.layers[1]) ==
      ("line", 1500, 30, 1) and dati(doc.layers[3]) == ("line", 300, 90, 3) and dati(doc.layers[2]) == ("line", 2000, 40, 1),
      ([s.layer for s in nuove], {k: dati(v) for k, v in doc.layers.items()}))
check("C4 le forme importate sono selezionate e ricordano il file da cui vengono", ed.selection == nuove
      and all(s.origin == "Portachiavi.flcut" for s in nuove) and "Portachiavi.flcut" in doc.import_order)
check("C5 la barra di stato dice che cosa è successo, livelli spostati compresi",
      "Importato il progetto «Portachiavi»: 2 oggetti" in w._import_project_msg and "C02 → C03" in w._import_project_msg
      and "Ctrl+Z" in w._import_project_msg and not avvisi, w._import_project_msg)
check("C6 le variabili dei testi restano quelle del progetto aperto (non quelle del file importato)",
      variables.STATE.get("serial") == 3 and variables.STATE.get("step") == 1, dict(variables.STATE))
check("C7 il progetto risulta modificato", ed.dirty)
ed.undo()
spin(0.1)
check("C8 Annulla, una volta sola: via le forme importate e i livelli tornano com'erano", len(ed.doc.shapes) == 1
      and 3 not in ed.doc.used_layer_indices() and dati(ed.doc.layers[2]) == ("line", 2000, 40, 1)
      and 1 not in ed.doc.used_layer_indices())
ed.redo()
spin(0.1)
check("C9 Ripeti: tornano le forme con i loro livelli", len(ed.doc.shapes) == 3 and [s.layer for s in ed.doc.shapes[1:]]
      == [1, 3] and dati(ed.doc.layers[3]) == ("line", 300, 90, 3))
w.import_files([F_LA])
spin(0.2)
ids = [s.id for s in D._deep(ed.doc.shapes)]
check("C10 lo stesso file importato due volte: altre due forme, nessun identificativo doppio; il C03 ormai uguale si "
      "riusa (nessun altro livello)", len(ed.doc.shapes) == 5 and len(set(ids)) == len(ids)
      and sorted(ed.doc.used_layer_indices()) == [1, 2, 3], (len(ed.doc.shapes), sorted(ed.doc.used_layer_indices())))
apri_qui()
w.import_files([F_LA], at=QPointF(200, 150))
spin(0.2)
b = D.ops.union_bounds(ed.doc.shapes[1:]) if hasattr(D, "ops") else None
from freelasercut.core import ops  # noqa: E402

b = ops.union_bounds(ed.doc.shapes[1:])
check("C11 trascinato sul piano: le forme importate sono centrate dove le hai lasciate, senza cambiare misura",
      abs(b.center().x() - 200) < 1e-6 and abs(b.center().y() - 150) < 1e-6 and abs(b.width() - 50) < 1e-6
      and abs(b.height() - 20) < 1e-6, (b.center(), b.width(), b.height()))
F_FUORI = os.path.join(TMP, "Grande.flcut")
progetto([(BX + 300, BY + 300, 20, 1), (BX + 340, BY + 300, 20, 1)]).save(F_FUORI)
apri_qui()
w.import_files([F_FUORI])
spin(0.2)
b = ops.union_bounds(ed.doc.shapes[1:])
check("C12 forme che cadrebbero fuori dal piano (progetto fatto per una macchina più grande): portate al centro",
      abs(b.center().x() - BX / 2) < 1e-6 and abs(b.center().y() - BY / 2) < 1e-6, (b.center(), BX, BY))
apri_qui()
ed.doc.layer(1).show = False
w.import_files([F_LA])
spin(0.2)
check("C13 il livello di arrivo era nascosto: torna visibile, così le forme importate si vedono", ed.doc.layer(1).show)
ed.set_document(Document())
ed.dirty = False
w.import_files([F_LA])
spin(0.3)
check("C14 progetto vuoto: il .flcut si apre come progetto, come prima (nome e file sono i suoi; variabili sue)",
      ed.doc.path == F_LA and len(ed.doc.shapes) == 2 and variables.STATE.get("serial") == 77, (ed.doc.path, dict(variables.STATE)))
variables.from_dict({"serial": 3, "step": 1})
F_ROTTO = os.path.join(TMP, "rotto.flcut")
open(F_ROTTO, "wb").write(b"non sono un progetto")
apri_qui()
avvisi.clear()
w.import_files([F_ROTTO])
spin(0.1)
check("C15 file rovinato: una frase chiara, niente errore tecnico, il progetto aperto resta com'è",
      len(avvisi) == 1 and "rotto.flcut" in avvisi[0] and "non è un progetto di FreeLaserCut o è rovinato" in avvisi[0]
      and "Traceback" not in avvisi[0] and len(ed.doc.shapes) == 1 and not ed.dirty, avvisi)
F_VUOTO = os.path.join(TMP, "Vuoto.flcut")
Document().save(F_VUOTO)
apri_qui()
w.import_files([F_VUOTO])
spin(0.1)
check("C16 progetto senza oggetti: lo dice e non cambia niente", len(ed.doc.shapes) == 1 and not ed.dirty
      and "niente da importare" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
F_SVG = os.path.join(TMP, "stella.svg")
open(F_SVG, "w").write('<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="20mm" viewBox="0 0 20 20">'
                       '<rect x="1" y="1" width="18" height="18" fill="none" stroke="red"/></svg>')
apri_qui()
w.import_files([F_LA, F_SVG])
spin(0.3)
check("C17 un progetto e un disegno insieme: entrano tutti e due (2 forme + 1), il disegno come sempre",
      len(ed.doc.shapes) == 4 and any(s.origin == "stella.svg" for s in ed.doc.shapes), len(ed.doc.shapes))
check("C18 nella finestra «Importa» i progetti .flcut si possono scegliere", "*.flcut" in mw.IMPORT_FILTER.split(";;")[0]
      and any("*.flcut *.fbrn" in x for x in mw.IMPORT_FILTER.split(";;")[1:]))
F_PIANI = os.path.join(TMP, "Due piani.flcut")
dp = progetto([(10, 10, 20, 1)])
k = dp.add_plate("Retro")
dp.plates[k].shapes = [rett(40, 40, 10, 6)]
dp.current = k
dp.save(F_PIANI)
apri_qui()
w.import_files([F_PIANI])
spin(0.2)
check("C19 progetto con due piani di lavoro: entra quello che aveva aperto («Retro») e la barra di stato lo dice",
      len(ed.doc.shapes) == 2 and ed.doc.shapes[1].layer == 6 and "2 piani di lavoro: importato «Retro»"
      in w._import_project_msg and len(ed.doc.plates) == 1, w._import_project_msg)

# ====================================================================== X. guasti messi apposta
print("--- X. guasti")
vera = D.same_engraving
D.same_engraving = lambda a, b: True
p = D.import_plan(progetto([(10, 10, 20, 2)], {2: dict(speed=2000)}), progetto([(10, 60, 20, 2)], {2: dict(speed=300)}))
D.same_engraving = vera
check("X1 guasto «livelli diversi presi per uguali» (il lavoro importato inciderebbe con parametri non suoi): A2 lo vede",
      p["moved"] == [] and p["shapes"][0].layer == 2)
vera_load = Document.load
Document.load = classmethod(lambda cls, path, keep_variables=False: vera_load.__func__(cls, path, False))
apri_qui()
variables.from_dict({"serial": 3, "step": 1})
w.import_files([F_LA])
spin(0.2)
Document.load = vera_load
sporcate = variables.STATE.get("serial")
variables.from_dict({"serial": 3, "step": 1})
check("X2 guasto «le variabili del file importato sostituiscono quelle del progetto aperto»: C6 lo vede", sporcate == 77,
      sporcate)
qui = progetto([(10, 10, 20, 1)])
la = progetto([(10, 60, 20, 1)])
la.shapes[0].id = qui.shapes[0].id
vera_r = D.renew_ids
D.renew_ids = lambda shape: shape
p = D.import_plan(qui, la)
D.renew_ids = vera_r
check("X3 guasto «identificativi doppi lasciati»: B2 lo vede", p["shapes"][0].id == qui.shapes[0].id)

ed.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
