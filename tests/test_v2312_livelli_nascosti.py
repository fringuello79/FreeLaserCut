# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N10b (seguito della 0.23.11): un livello nascosto non si seleziona in nessun modo.

Prima il clic saltava le forme dei livelli nascosti, ma il rettangolo di selezione, «Seleziona tutto», «Inverti
selezione», «Seleziona speciale» e «Seleziona le forme del livello» le prendevano: si spostavano o si cancellavano
forme che non si vedono. Regola unica, in `Editor.select` e nel piano; un gruppo è un oggetto solo e si seleziona
dalle parti che si vedono.

A. clic (anche col mouse vero)      B. rettangolo (dentro e «anche ciò che tocca», mouse vero)
C. Seleziona tutto, Inverti, speciale, forme del livello, selezione chiesta da fuori
D. livello nascosto con le forme già selezionate; Annulla e Ripeti
E. Elimina e Sposta non toccano i livelli nascosti      F. gruppi (misti, tutti nascosti, Separa)
G. Cambia livello verso un livello nascosto              H. nessun livello nascosto: tutto come prima
X. guasti messi apposta
Uso: python tests/test_v2312_livelli_nascosti.py [classica|banco]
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

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.core.document import Document, GroupShape, PathShape, RectShape  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui.canvas import Canvas  # noqa: E402
from freelasercut.ui.editor import Editor  # noqa: E402

mw.apply_look(app)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(s=0.2):
    e = time.time() + s
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


w = mw.build_main_window()
w.resize(1400, 900)
w.show()
spin(0.8)
cv, ed = w.canvas, w.editor
vp = cv.viewport()
messaggi = []
ed.message.connect(messaggi.append)


def rett(x, y, lato, livello):
    r = RectShape(lato, lato)
    r.tf = QTransform.fromTranslate(x, y)
    r.layer = livello
    return r


def aperta(x, y, livello):
    p = QPainterPath()
    p.moveTo(0, 0)
    p.lineTo(10, 0)
    p.lineTo(10, 8)
    s = PathShape(p)
    s.tf = QTransform.fromTranslate(x, y)
    s.layer = livello
    return s


def gruppo(*figli):
    g = GroupShape(list(figli))
    g.layer = figli[0].layer
    return g


def scena(nascosti=(2,)):
    """A (liv. 1, si vede) · B (liv. 2, nascosto) · D (liv. 3) · O1 aperta liv. 1 · O2 aperta liv. 2 ·
    GM gruppo misto (gv liv. 1 + gn liv. 2) · GN gruppo tutto sul liv. 2 · K dentro A, sul liv. 2."""
    doc = Document()
    f = {"A": rett(20, 20, 40, 1), "B": rett(80, 20, 20, 2), "D": rett(120, 20, 20, 3),
         "O1": aperta(20, 80, 1), "O2": aperta(50, 80, 2), "K": rett(30, 30, 10, 2)}
    f["gv"], f["gn"] = rett(160, 20, 20, 1), rett(190, 20, 20, 2)
    f["GM"] = gruppo(f["gv"], f["gn"])
    f["GN"] = gruppo(rett(160, 80, 10, 2), rett(180, 80, 10, 2))
    for k in ("A", "B", "D", "O1", "O2", "K", "GM", "GN"):
        doc.add(f[k])
    for k in (1, 2, 3):
        doc.layer(k).show = k not in nascosti
    ed.set_document(doc)
    w.act["fit"].trigger() if "fit" in getattr(w, "act", {}) else None
    spin(0.25)
    messaggi.clear()
    return f


def nomi(f, forme):
    inv = {id(v): k for k, v in f.items()}
    return sorted(inv.get(id(s), "?") for s in forme)


def vista(x, y):
    q = cv.to_view(QPointF(x, y))
    return QPoint(int(q.x()), int(q.y()))


def clic(x, y):
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, vista(x, y))
    spin(0.15)


def trascina(x0, y0, x1, y1):
    a, b = vista(x0, y0), vista(x1, y1)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
    spin(0.04)
    for i in range(1, 6):
        QTest.mouseMove(vp, QPoint(a.x() + (b.x() - a.x()) * i // 5, a.y() + (b.y() - a.y()) * i // 5))
        spin(0.02)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
    spin(0.25)


def bordi(s):
    b = s.bounds()
    return (round(b.left(), 6), round(b.top(), 6), round(b.width(), 6), round(b.height(), 6))


TUTTO = QRectF(0, 0, 400, 300)

# ------------------------------------------------------------ A. clic
f = scena()
check("A1 clic sul bordo di una forma del livello nascosto: niente", cv.hit_shape(QPointF(80, 30)) is None)
check("A2 clic su una forma che si vede: presa", cv.hit_shape(QPointF(20, 40)) is f["A"])
check("A3 gruppo misto: clic sulla parte che si vede prende il gruppo", cv.hit_shape(QPointF(160, 30)) is f["GM"])
check("A4 gruppo misto: clic sul bordo della parte nascosta non prende niente", cv.hit_shape(QPointF(210, 30)) is None)
check("A5 gruppo tutto su un livello nascosto: niente", cv.hit_shape(QPointF(160, 85)) is None)
check("A6 forma nascosta dentro una che si vede: il clic sul suo bordo non la prende",
      cv.hit_shape(QPointF(30, 35)) is None)
w.act["select"].trigger() if "select" in getattr(w, "act", {}) else None
spin(0.1)
clic(80, 30)
check("A7 mouse vero sul bordo di B (nascosta): selezione vuota", ed.selection == [], nomi(f, ed.selection))
clic(20, 40)
check("A8 mouse vero sul bordo di A: selezionata A", ed.selection == [f["A"]], nomi(f, ed.selection))
ed.select([])

# ------------------------------------------------------------ B. rettangolo
check("B1 rettangolo intorno a tutto: solo quello che si vede",
      nomi(f, cv.shapes_in_rect(TUTTO, False)) == ["A", "D", "GM", "O1"], nomi(f, cv.shapes_in_rect(TUTTO, False)))
check("B2 «anche ciò che tocca» sopra B, K, O2 e GN (nascoste): niente",
      all(cv.shapes_in_rect(r, True) == [] for r in (QRectF(85, 15, 30, 10), QRectF(45, 78, 20, 5),
                                                      QRectF(155, 78, 40, 20))))
check("B3 «anche ciò che tocca» sul bordo di K (nascosta, dentro A): prende A, che lì sotto c'è, e non K",
      cv.shapes_in_rect(QRectF(28, 33, 4, 4), True) == [f["A"]])
check("B4 gruppo misto: basta racchiudere la parte che si vede",
      cv.shapes_in_rect(QRectF(155, 15, 30, 30), False) == [f["GM"]])
check("B5 gruppo misto: toccare solo la parte nascosta non lo prende",
      cv.shapes_in_rect(QRectF(195, 15, 30, 10), True) == [])
trascina(5, 5, 300, 140)
check("B6 mouse vero, rettangolo intorno a tutto: A, D, O1 e il gruppo misto", nomi(f, ed.selection) ==
      ["A", "D", "GM", "O1"], nomi(f, ed.selection))
trascina(118, 60, 75, 12)
check("B7 mouse vero da destra a sinistra sopra B (nascosta): selezione vuota", ed.selection == [],
      nomi(f, ed.selection))

# ------------------------------------------------------------ C. comandi di selezione
ed.select_all()
check("C1 Seleziona tutto", nomi(f, ed.selection) == ["A", "D", "GM", "O1"], nomi(f, ed.selection))
ed.select([f["A"]])
ed.invert_selection()
check("C2 Inverti selezione", nomi(f, ed.selection) == ["D", "GM", "O1"], nomi(f, ed.selection))
messaggi.clear()
ed.select_open()
check("C3 Seleziona forme aperte: solo quella che si vede, e il conto è giusto", ed.selection == [f["O1"]]
      and messaggi and messaggi[-1].startswith("1 "), (nomi(f, ed.selection), messaggi))
ed.select([f["A"]])
ed.select_contained()
check("C4 Aggiungi le forme contenute: quella sul livello nascosto resta fuori", nomi(f, ed.selection) == ["A"],
      nomi(f, ed.selection))
messaggi.clear()
ed.select_layer(2)
check("C5 «Seleziona le forme» di un livello nascosto: niente, e la barra di stato dice perché", ed.selection == []
      and any("C02" in m and "nascosto" in m for m in messaggi), messaggi)
ed.select_layer(1)
check("C6 …di un livello che si vede: come prima", nomi(f, ed.selection) == ["A", "GM", "O1"], nomi(f, ed.selection))
for modo in ("replace", "add", "toggle"):
    ed.select([f["A"]])
    ed.select([f["B"], f["GN"], f["K"]], modo)
    check(f"C7 selezione chiesta da fuori ({modo}): le forme nascoste non entrano",
          ed.selection == ([] if modo == "replace" else [f["A"]]), nomi(f, ed.selection))
ed._reselect([f["A"].id, f["B"].id])
check("C8 selezione rimessa da Annulla/Ripeti: senza le forme nascoste", ed.selection == [f["A"]])

# ------------------------------------------------------------ D. nascondere con le forme selezionate
f = scena()
ed.select([f["A"], f["D"]])
cs3 = ed.doc.layer(3)
ed.run("Mostra livello", lambda: setattr(cs3, "show", False))
spin(0.1)
check("D1 nascondo il livello 3 con D selezionata: D esce dalla selezione", ed.selection == [f["A"]],
      nomi(f, ed.selection))
ed.undo()
spin(0.1)
check("D2 Annulla: il livello torna visibile e la selezione è quella di prima", ed.doc.layer(3).show
      and sorted(s.id for s in ed.selection) == sorted((f["A"].id, f["D"].id)))
ed.redo()
spin(0.1)
check("D3 Ripeti: di nuovo nascosto, D fuori dalla selezione", not ed.doc.layer(3).show
      and [s.id for s in ed.selection] == [f["A"].id])
f = scena()
pannello = getattr(w, "layers", None) or getattr(w, "layers_panel", None)
if pannello is not None and hasattr(pannello, "_apply"):
    ed.select([f["A"], f["D"]])
    pannello._apply(3, {"show": False})
    spin(0.3)
    check("D4 dalla casella «Vis.» dell'elenco Livelli: stessa cosa", ed.selection == [f["A"]]
          and not ed.doc.layer(3).show, nomi(f, ed.selection))

# ------------------------------------------------------------ E. Elimina e Sposta
f = scena()
prima = {k: bordi(f[k]) for k in ("B", "K", "O2", "GN")}
ed.select_all()
ed.transform(QTransform.fromTranslate(7, 3))
check("E1 Seleziona tutto + Sposta: le forme nascoste non si muovono", all(bordi(f[k]) == prima[k] for k in prima)
      and bordi(f["A"])[:2] == (27.0, 23.0), {k: bordi(f[k]) for k in prima})
ed.select_all()
ed.delete()
rimaste = nomi(f, ed.doc.shapes)
check("E2 Seleziona tutto + Elimina: restano tutte le forme dei livelli nascosti", rimaste == ["B", "GN", "K", "O2"]
      and all(bordi(f[k]) == prima[k] for k in prima), rimaste)
ed.undo()
check("E3 Annulla: tornano le forme eliminate", len(ed.doc.shapes) == 8)

# ------------------------------------------------------------ F. gruppi
f = scena()
messaggi.clear()
ed.select([f["GM"]])
check("F1 gruppo misto selezionato: la barra di stato avvisa che ha forme su livelli nascosti",
      ed.selection == [f["GM"]] and any("livelli nascosti" in m for m in messaggi), messaggi)
messaggi.clear()
ed.select([f["A"]])
check("F2 nessun avviso per le forme normali", not messaggi, messaggi)
ed.select([f["GM"]])
ed.ungroup()
spin(0.1)
check("F3 Separa un gruppo misto: resta selezionata solo la parte che si vede",
      len(ed.selection) == 1 and ed.selection[0].layer == 1 and len(ed.doc.shapes) == 9,
      [(s.layer, bordi(s)) for s in ed.selection])
check("F4 funzioni di base: gruppo vuoto e forma senza livello noto si possono selezionare",
      ed.on_shown_layer(GroupShape([]), {2}) and ed.on_shown_layer(rett(0, 0, 5, 17), {2})
      and not ed.partly_unseen(rett(0, 0, 5, 2), {2}))
g2 = gruppo(gruppo(rett(0, 0, 5, 2)), rett(9, 0, 5, 2))
g3 = gruppo(gruppo(rett(0, 0, 5, 2)), rett(9, 0, 5, 1))
check("F5 gruppi dentro gruppi: tutto nascosto = non selezionabile; una parte visibile = selezionabile",
      not ed.on_shown_layer(g2, {2}) and ed.on_shown_layer(g3, {2}) and ed.partly_unseen(g3, {2})
      and not ed.partly_unseen(g3, set()))

# ------------------------------------------------------------ G. Cambia livello verso un livello nascosto
f = scena()
ed.select([f["A"]])
messaggi.clear()
ed.set_layer(2)
spin(0.1)
check("G1 A spostata sul livello 2 (nascosto): il livello torna visibile, A resta selezionata, la barra lo dice",
      f["A"].layer == 2 and ed.doc.layer(2).show and ed.selection == [f["A"]]
      and any("C02" in m and "era nascosto" in m for m in messaggi), (ed.doc.layer(2).show, messaggi))
ed.undo()
spin(0.1)
check("G2 Annulla: A torna sul livello 1 e il livello 2 torna nascosto", ed.doc.shapes[0].layer == 1
      and not ed.doc.layer(2).show)

# ------------------------------------------------------------ H. nessun livello nascosto: come prima
f = scena(nascosti=())
check("H1 clic e rettangolo prendono tutto", cv.hit_shape(QPointF(80, 30)) is f["B"]
      and len(cv.shapes_in_rect(TUTTO, False)) == 8 and cv.hit_shape(QPointF(210, 30)) is f["GM"])
ed.select_all()
messaggi.clear()
ed.select([f["GM"]])
check("H2 Seleziona tutto prende tutto; nessun avviso sul gruppo", not messaggi and ed.hidden_layers() == set())
ed.select_layer(2)
check("H3 forme del livello 2", nomi(f, ed.selection) == ["B", "GN", "K", "O2"], nomi(f, ed.selection))
tante = Document()
for i in range(3000):
    tante.add(rett(i % 60 * 6, i // 60 * 6, 4, 1 + i % 3))
tante.layer(2).show = False
ed.set_document(tante)
t0 = time.perf_counter()
ed.select_all()
dt = time.perf_counter() - t0
check("H4 3 000 forme con un livello nascosto: Seleziona tutto resta immediato (2 000 prese)",
      len(ed.selection) == 2000 and dt < 1.0, (len(ed.selection), round(dt, 3)))

# ------------------------------------------------------------ X. guasti messi apposta
f = scena()
vera = Editor.on_shown_layer
Editor.on_shown_layer = lambda self, s, off=None: True
presi = nomi(f, cv.shapes_in_rect(TUTTO, False))
ed.select_all()
tutti = len(ed.selection)
Editor.on_shown_layer = vera
check("X1 guasto «il filtro lascia passare tutto»: B1 e C1 lo vedono", "B" in presi and tutti > 4, (presi, tutti))
f = scena()
ed.changed.disconnect(ed._drop_unseen)
ed.select([f["A"], f["D"]])
cs3 = ed.doc.layer(3)
ed.run("Mostra livello", lambda: setattr(cs3, "show", False))
spin(0.1)
resta = f["D"] in ed.selection
ed.changed.connect(ed._drop_unseen)
check("X2 guasto «la selezione non viene ripulita quando si nasconde un livello»: D1 lo vede", resta)
f = scena()
vera = Canvas._seen_path
Canvas._seen_path = staticmethod(lambda group, off: group.path())
preso = cv.shapes_in_rect(QRectF(195, 15, 30, 10), True)
Canvas._seen_path = vera
check("X3 guasto «del gruppo misto si guarda anche la parte nascosta»: B5 lo vede", preso == [f["GM"]])

ed.set_document(Document())
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
