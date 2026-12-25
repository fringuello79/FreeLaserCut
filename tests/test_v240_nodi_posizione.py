# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.24.0 (Evoluzione2): nodi con le frecce e con le caselle X e Y; linea con Maiusc che si ferma sul nodo.

A frecce: 1, 10 e 0,1 mm, uno e più nodi, forme ruotate, specchiate, con parametri, su un altro piano; gli altri nodi e la
forma restano fermi, le maniglie seguono, freccia tenuta premuta = un Annulla; senza nodi scelti non si muove niente,
nemmeno la testa; B caselle: valore scritto = valore riletto, 9 pallini, L A % ↻ spente; C ritorno alla forma; D linea con
Maiusc (rapporto 8999); X guasti voluti.
Uso: python tests/test_v240_nodi_posizione.py [banco]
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
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut.core import nodes as N  # noqa: E402
from freelasercut.core.document import EllipseShape, PathShape, PolygonShape, RectShape  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


w = MainWindow()
w.resize(1500, 900)
w.show()
app.processEvents()
ed, cv, bar = w.editor, w.canvas, w.numeric
jog = []
cv.jog_requested.connect(lambda *a: jog.append(a))
FRECCE = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}


def premi(k, mod=Qt.NoModifier, ripeti=False):
    cv.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, mod, "", ripeti))
    app.processEvents()


def curva():
    p = QPainterPath(QPointF(100, 100))
    p.cubicTo(QPointF(110, 130), QPointF(130, 130), QPointF(140, 100))
    p.lineTo(QPointF(160, 120))
    p.lineTo(QPointF(150, 160))
    p.closeSubpath()
    return PathShape(p, layer=1)


def metti(s, tf=None):
    cv.set_tool("select")
    ed.doc.shapes[:] = [s]
    if tf is not None:
        s.set_transform(tf)
    ed.select([s])
    cv.set_tool("nodes")
    app.processEvents()
    return cv.tool


def punti(t):
    return [[(n.pt(), n.cin, n.cout) for n in sp.nodes] for it in t.items for sp in it.subs]


FORME = {
    "tracciato curvo": lambda: (curva(), None), "rettangolo": lambda: (RectShape(40, 20, layer=1), QTransform.fromTranslate(80, 90)),
    "rettangolo ruotato": lambda: (RectShape(40, 20, layer=1), QTransform().rotate(30) * QTransform.fromTranslate(120, 90)),
    "tracciato specchiato e stirato": lambda: (curva(), QTransform.fromScale(-1.5, 0.7) * QTransform.fromTranslate(400, 30)),
    "ellisse": lambda: (EllipseShape(30, 50, layer=1), QTransform.fromTranslate(80, 90)),
    "poligono": lambda: (PolygonShape(layer=1), QTransform.fromTranslate(90, 90))}
# ---------------------------------------------------------------- A
for nome, fa in FORME.items():
    male = []
    for k, (ux, uy) in FRECCE.items():
        for mod, d in ((Qt.NoModifier, 1.0), (Qt.ShiftModifier, 10.0), (Qt.ControlModifier, 0.1)):
            t = metti(*fa())
            t.sel = [(0, 0, 1)]
            prima, livello, passi = punti(t), ed.doc.shapes[0].layer, len(ed.undo_stack)
            premi(k, mod)
            dopo = punti(cv.tool)
            for i, (a, b) in enumerate(zip(prima[0], dopo[0])):
                mosso = i == 1
                for pa, pb in zip(a, b):
                    if (pa is None) != (pb is None):
                        male.append((k, d, i, "maniglia persa"))
                    elif pa is not None and math.dist((pa[0] + (ux * d if mosso else 0), pa[1] + (uy * d if mosso else 0)), pb) > 1e-3:
                        male.append((k, d, i, pa, pb))
            if len(prima[0]) != len(dopo[0]) or len(ed.undo_stack) != passi + 1 or ed.doc.shapes[0].layer != livello:
                male.append((k, d, "nodi, livello o Annulla", len(ed.undo_stack) - passi))
            if cv.tool.chosen() != [(0, 0, 1)]:
                male.append((k, d, "nodo non più scelto"))
            ed.undo()
    check(f"A {nome}: 12 mosse, si sposta solo il nodo scelto con le sue maniglie", not male, male[:3])
t = metti(curva())
t.sel = [(0, 0, 0), (0, 0, 2), (0, 0, 0)]
prima = punti(t)
premi(Qt.Key_Up)
dopo = punti(cv.tool)
check("A due nodi (uno scelto due volte): si spostano insieme, una volta sola",
      all(math.dist((a[0][0], a[0][1] + (1 if i in (0, 2) else 0)), b[0]) < 1e-3 for i, (a, b) in enumerate(zip(prima[0], dopo[0]))),
      (prima, dopo))
t = metti(curva())
t.sel = [(0, 0, 1)]
passi, x0 = len(ed.undo_stack), t.node_bounds().x()
premi(Qt.Key_Right)
for _ in range(20):
    premi(Qt.Key_Right, ripeti=True)
check("A freccia tenuta premuta: 21 mm e un solo Annulla", abs(cv.tool.node_bounds().x() - x0 - 21) < 1e-3
      and len(ed.undo_stack) == passi + 1, (cv.tool.node_bounds().x() - x0, len(ed.undo_stack) - passi))
premi(Qt.Key_Right)
check("A un'altra pressione è un altro passo", len(ed.undo_stack) == passi + 2)
ed.undo()
ed.undo()
app.processEvents()
check("A con gli Annulla il tracciato torna identico", abs(ed.doc.shapes[0].bounds().right() - curva().bounds().right()) < 1e-9)
t = metti(curva())
jog.clear()
b0, passi = ed.doc.shapes[0].bounds(), len(ed.undo_stack)
for k in FRECCE:
    premi(k)
check("A nessun nodo scelto: frecce ferme, né la forma né la testa", not jog and ed.doc.shapes[0].bounds() == b0
      and len(ed.undo_stack) == passi, jog)
n0 = len(ed.doc.plates)
ed.add_plate() if hasattr(ed, "add_plate") else None
if len(ed.doc.plates) > n0:
    ed.set_plate(len(ed.doc.plates) - 1)
    t = metti(curva())
    t.sel = [(0, 0, 1)]
    x0 = t.node_bounds().x()
    premi(Qt.Key_Left, Qt.ShiftModifier)
    check("A su un altro piano di lavoro", abs(cv.tool.node_bounds().x() - x0 + 10) < 1e-3)
    ed.set_plate(0)

# ---------------------------------------------------------------- B
t = metti(curva(), QTransform().rotate(20) * QTransform.fromTranslate(200, 0))
t.sel = [(0, 0, 1)]
t._tell()
app.processEvents()
q = t.node_bounds()
check("B X e Y mostrano il nodo", abs(bar.fx.value() - q.x()) < 1e-6 and abs(bar.fy.value() - q.y()) < 1e-6
      if hasattr(bar.fx, "value") else abs(bar.fx._value - q.x()) < 1e-6)
val = (lambda f: f.value()) if hasattr(bar.fx, "value") and callable(bar.fx.value) else (lambda f: f._value)
check("B il segno: bordo colorato, scritta «Nodo», spiegazione", bar.fx.styleSheet() and "Nodo" in bar.info.text()
      and "nodi scelti" in bar.fx.toolTip())
check("B L, A, rotazione e percentuale spente", not any(f.isEnabled() for f in (bar.fw, bar.fh, bar.fr, bar.fpct))
      and bar.fx.isEnabled() and bar.fy.isEnabled())
prima = punti(t)
bar.fx.committed.emit(222.5)
bar.fy.committed.emit(77.25)
app.processEvents()
dopo, q = punti(cv.tool), cv.tool.node_bounds()
check("B scritti 222,5 e 77,25: il nodo è lì, gli altri fermi", abs(q.x() - 222.5) < 1e-3 and abs(q.y() - 77.25) < 1e-3
      and all(math.dist(a[0], b[0]) < 1e-3 for i, (a, b) in enumerate(zip(prima[0], dopo[0])) if i != 1), (q, prima, dopo))
check("B le caselle rileggono quello che si è scritto", abs(val(bar.fx) - 222.5) < 1e-3 and abs(val(bar.fy) - 77.25) < 1e-3)
b0 = ed.doc.shapes[0].bounds()
bar.fw.committed.emit(10)
bar.fr.committed.emit(45)
bar.fpct.committed.emit(50)
check("B L, ↻ e % non fanno niente nemmeno se arriva un valore", ed.doc.shapes[0].bounds() == b0)
cv.tool.sel = [(0, 0, 0), (0, 0, 2)]
cv.tool._tell()
for a, (fx, fy) in ((0, (0, 0)), (4, (.5, .5)), (8, (1, 1))):
    bar.anchor.value = a
    bar.refresh()
    q = cv.tool.node_bounds()
    check(f"B due nodi, pallino {a}: il punto è quello dell'ingombro dei nodi", abs(val(bar.fx) - (q.x() + fx * q.width())) < 1e-6
          and abs(val(bar.fy) - (q.y() + fy * q.height())) < 1e-6 and "2" in bar.info.text(), (val(bar.fx), val(bar.fy), q))
bar.anchor.value = 4

# ---------------------------------------------------------------- C
cv.tool.sel = []
cv.tool._tell()
b = ed.selection_bounds()
check("C tolta la scelta dei nodi le caselle tornano alla forma", abs(val(bar.fw) - b.width()) < 1e-6 and bar.fw.isEnabled()
      and not bar.fx.styleSheet() and "nodi scelti" not in bar.fx.toolTip())
cv.tool.sel = [(0, 0, 1)]
cv.tool._tell()
cv.set_tool("select")
app.processEvents()
check("C con Selezione le caselle spostano la forma come prima", bar.fw.isEnabled() and not bar.fx.styleSheet())
b0 = ed.selection_bounds()
bar.fx.committed.emit(val(bar.fx) + 5)
check("C …tutta, senza deformarla", abs(ed.selection_bounds().x() - b0.x() - 5) < 1e-6
      and abs(ed.selection_bounds().width() - b0.width()) < 1e-6)

# ---------------------------------------------------------------- D
cv.set_tool("select")
r = RectShape(40, 30, layer=1)
r.set_transform(QTransform.fromTranslate(100, 100.0))
ed.doc.shapes[:] = [r]
ed.select([])
cv.snap_grid, cv.snap_objects = False, True
cv.set_tool("line")
t = cv.tool
px = cv.px(1)
for nome, ax, ay, nx, ny in (("orizzontale verso un nodo un po' più su", 60.0, 100.0 - 3 * px, 100.0, 100.0),
                             ("orizzontale verso un nodo un po' più giù", 60.0, 100.0 + 3 * px, 100.0, 100.0),
                             ("verticale", 100.0 + 3 * px, 60.0, 100.0, 100.0)):
    t.nodes = [N.Node(ax, ay)]
    q = t._punto(QPointF(nx + px, ny - px), True, False)
    lungo = q.x() - nx if nome.startswith("oriz") else q.y() - ny
    dritta = abs(q.y() - ay) < 1e-9 if nome.startswith("oriz") else abs(q.x() - ax) < 1e-9
    check(f"D Maiusc, {nome}: dritta e senza superarlo", abs(lungo) < 1e-6 and dritta, (q, lungo))
t.nodes = [N.Node(60.0, 100.0)]
q = t._punto(QPointF(100 + px, 100 + px), True, False)
check("D nodo proprio sulla direzione: la linea finisce esattamente lì", q == QPointF(100, 100), q)
t.nodes = [N.Node(70.0, 70.0)]
q = t._punto(QPointF(100 - px, 100), True, False)
check("D anche a 45°", math.hypot(q.x() - 100, q.y() - 100) < 1e-9, q)
t.nodes = [N.Node(300.0, 300.0)]
q = t._punto(QPointF(350, 303), True, False)
check("D lontano dai nodi: come prima (lunghezza del mouse)", abs(q.x() - 300 - math.hypot(50, 3)) < 1e-9 and q.y() == 300, q)
t.nodes = []
cv.set_tool("select")

if getattr(w, "banco", None) is not None:
    t = metti(curva())
    t.sel = [(0, 0, 1)]
    w.banco.locked = lambda: True
    passi = len(ed.undo_stack)
    premi(Qt.Key_Up)
    bar.fx.committed.emit(5)
    del w.banco.locked
    check("B Banco, piano in lavoro durante l'incisione: né frecce né caselle spostano i nodi", len(ed.undo_stack) == passi)

# ---------------------------------------------------------------- X
t = metti(curva())
t.sel = [(0, 0, 1)]
vera = N.Node.move
N.Node.move = lambda self, dx, dy: (setattr(self, "x", self.x + dx), setattr(self, "y", self.y + dy))
prima = punti(t)
premi(Qt.Key_Up)
dopo = punti(cv.tool)
N.Node.move = vera
check("X guasto voluto: maniglie dimenticate, la prova A se ne accorge",
      math.dist((prima[0][1][1][0], prima[0][1][1][1] + 1), dopo[0][1][1]) > 0.5, (prima[0][1], dopo[0][1]))

print(f"{sum(results)}/{len(results)} superati")
ed.dirty = False
esci(0 if all(results) else 1)
