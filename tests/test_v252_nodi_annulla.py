# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.2 (rapporto 804A): Annulla e Ripeti con lo strumento Nodi.

Il difetto: lavorando sui nodi e premendo Ctrl+Z, restavano disegnati e scelti i nodi nella posizione di PRIMA
dell'Annulla (non c'erano più nel documento), e le frecce non muovevano niente finché non si deselezionava tutto.

Il dato: i nodi dello strumento (`NodeTool.items`) sono una copia di lavoro delle forme del documento; Annulla e
Ripeti rimettono nel documento forme NUOVE (stessi id). Strade che cambiano le forme mentre lo strumento è aperto:
Annulla, Ripeti (menu e Ctrl+Z / Ctrl+Y), frecce, mouse, comandi della barretta. Invarianti: dopo Annulla/Ripeti i nodi
disegnati sono quelli del documento; la scelta dei nodi resta se il nodo esiste ancora, sparisce da sola se no; le frecce
muovono il nodo della forma rimessa; a metà di un trascinamento o di un passo aperto la copia di lavoro non si tocca.

A frecce e Annulla/Ripeti.   B mouse e comandi.   C più forme.   X guasti messi apposta.
Uso: python tests/test_v252_nodi_annulla.py [banco]
"""
import math
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QPainterPath, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut.core import nodes as N  # noqa: E402
from freelasercut.core.document import PathShape, RectShape  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


w = MainWindow()
w.resize(1500, 900)
w.show()
app.processEvents()
ed, cv = w.editor, w.canvas


def premi(k, mod=Qt.NoModifier):
    cv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mod, ""))
    app.processEvents()


def ridisegna():
    cv.viewport().repaint()
    app.processEvents()


def annulla():
    w.acts["undo"].trigger()
    app.processEvents()
    ridisegna()


def ripeti():
    w.acts["redo"].trigger()
    app.processEvents()
    ridisegna()


def triangolo(x=100.0, y=100.0):
    p = QPainterPath(QPointF(x, y))
    p.lineTo(QPointF(x + 40, y))
    p.lineTo(QPointF(x + 40, y + 40))
    p.closeSubpath()
    return PathShape(p, layer=1)


def metti(*forme):
    cv.set_tool("select")
    ed.doc.shapes[:] = list(forme)
    ed.undo_stack.clear()
    ed.redo_stack.clear()
    ed.select(list(forme))
    cv.set_tool("nodes")
    app.processEvents()
    return cv.tool


def nodi_doc(i=0):
    """Nodi della forma i del documento, in mm sul piano."""
    s = ed.doc.shapes[i]
    return [n.pt() for sp in N.from_path(s.path()) for n in sp.nodes]


def nodi_tool(k=0):
    return [n.pt() for sp in cv.tool.items[k].subs for n in sp.nodes]


def uguali(a, b):
    return len(a) == len(b) and all(math.dist(p, q) < 1e-6 for p, q in zip(a, b))


# ---------------------------------------------------------------- A
t = metti(triangolo())
t.sel = [(0, 0, 1)]
prima = nodi_doc()
premi(Qt.Key_Up, Qt.ShiftModifier)
check("A freccia: il nodo scelto sale di 10 mm", math.dist(nodi_doc()[1], (prima[1][0], prima[1][1] + 10)) < 1e-6,
      nodi_doc())
annulla()
check("A Annulla: il documento torna come prima", uguali(nodi_doc(), prima), nodi_doc())
check("A Annulla: i nodi disegnati sono quelli del documento (non quelli di prima dell'Annulla)",
      uguali(nodi_tool(), nodi_doc()), (nodi_tool(), nodi_doc()))
check("A Annulla: il nodo resta scelto", cv.tool.chosen() == [(0, 0, 1)], cv.tool.chosen())
premi(Qt.Key_Right)
check("A dopo Annulla la freccia muove subito il nodo, senza riselezionarlo",
      math.dist(nodi_doc()[1], (prima[1][0] + 1, prima[1][1])) < 1e-6, nodi_doc())
check("A ...e gli altri nodi restano fermi", uguali([nodi_doc()[0], nodi_doc()[2]], [prima[0], prima[2]]))
annulla()
premi(Qt.Key_Up, Qt.ShiftModifier)
annulla()
ripeti()
check("A Ripeti: documento con il nodo spostato di nuovo", math.dist(nodi_doc()[1], (prima[1][0], prima[1][1] + 10)) < 1e-6,
      nodi_doc())
check("A Ripeti: nodi disegnati = documento, nodo ancora scelto",
      uguali(nodi_tool(), nodi_doc()) and cv.tool.chosen() == [(0, 0, 1)], (nodi_tool(), cv.tool.chosen()))
# Ctrl+Z dalla tastiera, senza ridisegnare prima della freccia
t = metti(triangolo())
t.sel = [(0, 0, 2)]
prima = nodi_doc()
premi(Qt.Key_Left)
w.acts["undo"].trigger()
app.processEvents()
premi(Qt.Key_Down)
check("A Annulla e subito freccia (senza ridisegno): si muove il nodo della forma rimessa",
      math.dist(nodi_doc()[2], (prima[2][0], prima[2][1] - 1)) < 1e-6 and len(ed.undo_stack) == 1, nodi_doc())

# ---------------------------------------------------------------- B
t = metti(triangolo())
tf = cv.bed_to_view_tf()
a = tf.map(QPointF(140, 140)).toPoint()
b = tf.map(QPointF(150, 160)).toPoint()
vp = cv.viewport()
QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
QTest.mouseMove(vp, tf.map(QPointF(145, 150)).toPoint())
QTest.mouseMove(vp, b)
QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
app.processEvents()
spostato = nodi_doc()[2]
check("B trascinamento del nodo con il mouse", math.dist(spostato, (140, 140)) > 5, spostato)
annulla()
check("B Annulla del trascinamento: nodi disegnati = documento", uguali(nodi_tool(), nodi_doc()) and
      math.dist(nodi_doc()[2], (140, 140)) < 1e-6, (nodi_tool(), nodi_doc()))
check("B ...il nodo trascinato resta scelto", cv.tool.chosen() == [(0, 0, 2)], cv.tool.chosen())
# comando che toglie un nodo, poi Annulla: il nodo torna e la scelta si può usare
t = metti(triangolo())
t.sel = [(0, 0, 1)]
t.run("delete")
app.processEvents()
check("B Elimina nodo: 2 nodi", len(nodi_doc()) == 2, nodi_doc())
annulla()
check("B Annulla di Elimina nodo: 3 nodi, disegnati come nel documento", len(nodi_doc()) == 3 and
      uguali(nodi_tool(), nodi_doc()), (nodi_tool(), nodi_doc()))
check("B ...nessun nodo scelto che non esiste", all(cv.tool._valid(r) for r in cv.tool.sel), cv.tool.sel)
# nodo aggiunto a metà di un tratto e scelto, poi Annulla: il nodo non c'è più e la scelta sparisce da sola
t = metti(triangolo())
t.sel = [(0, 0, 0), (0, 0, 1)]
t.run("mid")
app.processEvents()
n4 = len(nodi_doc())
cv.tool.sel = [(0, 0, n4 - 1)]
annulla()
check("B Annulla di «nodo a metà»: torna a 3 nodi, la scelta del nodo sparito si toglie da sola",
      len(nodi_doc()) == 3 and all(cv.tool._valid(r) for r in cv.tool.sel), (n4, cv.tool.sel))
premi(Qt.Key_Up)
check("B ...e la freccia non muove niente né dà errori", len(nodi_doc()) == 3)

# ---------------------------------------------------------------- C
t = metti(triangolo(), triangolo(300, 100))
t.sel = [(0, 0, 1), (1, 0, 2)]
d0, d1 = nodi_doc(0), nodi_doc(1)
premi(Qt.Key_Up)
annulla()
check("C due forme: dopo Annulla tutte e due tornano e si disegnano come nel documento",
      uguali(nodi_doc(0), d0) and uguali(nodi_doc(1), d1) and uguali(nodi_tool(0), d0) and uguali(nodi_tool(1), d1))
check("C ...i due nodi restano scelti", sorted(cv.tool.chosen()) == [(0, 0, 1), (1, 0, 2)], cv.tool.chosen())
premi(Qt.Key_Down)
check("C la freccia li muove tutti e due", math.dist(nodi_doc(0)[1], (d0[1][0], d0[1][1] - 1)) < 1e-6 and
      math.dist(nodi_doc(1)[2], (d1[2][0], d1[2][1] - 1)) < 1e-6)
# forma con trasformazione (rettangolo spostato): diventa tracciato alla prima modifica, Annulla la rimette rettangolo
r = RectShape(40, 20, layer=1)
r.set_transform(QTransform.fromTranslate(80, 90))
t = metti(r)
t.sel = [(0, 0, 0)]
premi(Qt.Key_Right)
annulla()
check("C rettangolo: Annulla lo rimette rettangolo e i nodi disegnati sono i suoi",
      isinstance(ed.doc.shapes[0], RectShape) and uguali(nodi_tool(), nodi_doc()), type(ed.doc.shapes[0]).__name__)

# ---------------------------------------------------------------- X guasti
t = metti(triangolo())
t.sel = [(0, 0, 1)]
premi(Qt.Key_Up)
vecchi = nodi_tool()
t = cv.tool
t.drag = ("node", 0, 0, 1)  # a metà di un trascinamento
ed.undo()
ridisegna()
check("X a metà di un trascinamento la copia di lavoro non si ricarica", uguali(nodi_tool(), vecchi))
t.drag = None
ridisegna()
check("X finito il trascinamento si ricarica", uguali(nodi_tool(), nodi_doc()))
t = metti(triangolo())
t.sel = [(0, 0, 1)]
t._txn = True  # passo aperto
ed.doc.shapes[:] = [triangolo(200, 200)]
ridisegna()
check("X con un passo aperto la copia di lavoro non si ricarica", nodi_tool()[0] == (100.0, 100.0), nodi_tool())
t._txn = False
t = metti(triangolo())
t.sel = [(0, 0, 1)]
ed.doc.shapes[:] = []
ridisegna()
check("X forme sparite dal documento (senza passare dall'Annulla): niente nodi scelti, nessun errore", cv.tool.chosen() == [])
premi(Qt.Key_Up)
check("X ...la freccia senza forme non fa niente", ed.doc.shapes == [])
t = metti()
ridisegna()
check("X strumento Nodi senza forme: nessun errore", cv.tool.items == [] and cv.tool.chosen() == [])
t = metti(triangolo())
t.sel = [(0, 0, 7), (3, 0, 0), (0, 5, 0)]
annulla()
check("X scelta con indici sbagliati: si ignora", cv.tool.chosen() == [])

cv.set_tool("select")
ok = all(results)
print(f"\n{sum(results)}/{len(results)} controlli superati")
esci(0 if ok else 1)
