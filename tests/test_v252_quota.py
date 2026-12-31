# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: lo strumento Quota (il righello con il lucchetto) e il pulsante dei due righelli. Classica e Banco (argomento).

Matrice
A. Calcolo (ties_ui.quota_fra): lati verticali → X, lati orizzontali → Y, in mezzo → spazio vuoto fra i bordi
   affacciati, destra/sinistra/sopra/sotto, foro dentro un pezzo, centri, angoli in diagonale, coincidenti.
B. Con il mouse vero: due clic, trascinamento, valore scritto, Annulla nella finestra, valore lasciato com'era, un
   passo di Annulla, chi segue segue, clic nel vuoto, stesso oggetto, giro, asse già occupato, oggetto bloccato,
   Esc in due tempi, doppio clic sull'etichetta, primo oggetto eliminato fra i due clic.
C. Misura: non propone più di fissare niente e non cambia il disegno.
D. Pulsante: mostra l'ultimo righello usato, il riquadro ha i due strumenti, tasti M e D, linguetta del blocco.
E. G-code identico con e senza quota (a parità di posizioni).
X. Guasti messi apposta: la prova se ne accorge.
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
for k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[k] = "1"
if len(sys.argv) > 1:
    os.environ["FLC_UI"] = sys.argv[1]
BANCO = os.environ.get("FLC_UI") == "banco"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from freelasercut.core import gcode, ties  # noqa: E402
from freelasercut.core.document import EllipseShape, GroupShape, RectShape  # noqa: E402
from freelasercut.ui import ties_ui  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info != "" and not cond else ""), flush=True)


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol


def forma(c, w_, h_, x, y):
    s = c(w_, h_)
    s.set_transform(QTransform.fromTranslate(x, y))
    return s


def rect(w_, h_, x, y):
    return forma(RectShape, w_, h_, x, y)


P = QPointF
# ------------------------------------------------------------------ A. calcolo
R, S = rect(80, 50, 60, 100), rect(40, 40, 190, 115)


def q(a, b, r=R, s=S, tol=1.0):
    t = ties_ui.quota_fra(r, s, a, b, tol)
    return (t["axis"], t["er"], t["es"], round(t["d"], 4)) if t else None


check("A1 lato destro → lato sinistro: X, 50 mm", q(P(140, 117), P(190, 128)) == ("x", "max", "min", 50.0),
      q(P(140, 117), P(190, 128)))
check("A2 lato sinistro → lato sinistro: X, 130 mm", q(P(60, 117), P(190, 128)) == ("x", "min", "min", 130.0))
check("A3 metà dei lati affacciati, ad altezze diverse: X, non in diagonale", q(P(140, 125), P(190, 135)) ==
      ("x", "max", "min", 50.0), q(P(140, 125), P(190, 135)))
check("A4 clic in mezzo ai due: lo spazio vuoto", q(P(100, 120), P(210, 130)) == ("x", "max", "min", 50.0),
      q(P(100, 120), P(210, 130)))
check("A5 …anche al contrario (chi si sposta è a sinistra)", q(P(210, 130), P(100, 120), S, R) ==
      ("x", "min", "max", 50.0))
D = rect(40, 40, 70, 200)
check("A5b sfalsati: vale l'asse dove c'è spazio vuoto, non quello del mouse", q(P(70, 120), P(155, 202), R,
      rect(40, 40, 120, 200)) == ("y", "max", "min", 50.0))
check("A6 uno sopra l'altro, clic in mezzo: Y, 50 mm", q(P(100, 120), P(85, 215), R, D) == ("y", "max", "min", 50.0),
      q(P(100, 120), P(85, 215), R, D))
check("A7 lato di sopra → lato di sotto: Y", q(P(90, 150), P(80, 200), R, D) == ("y", "max", "min", 50.0))
check("A8 un lato e un clic in mezzo: comanda il lato", q(P(60, 117), P(210, 130)) in (("x", "min", "min", 130.0),),
      q(P(60, 117), P(210, 130)))
F = forma(EllipseShape, 10, 10, 70, 110)
check("A9 foro dentro il pezzo, dal lato sinistro: 10 mm dal bordo", q(P(60, 117), P(70, 115), R, F) ==
      ("x", "min", "min", 10.0), q(P(60, 117), P(70, 115), R, F))
t = ties_ui.quota_fra(R, S, P(100, 125), P(210, 135), 1.0)
check("A10 centro con centro: punto con punto, distanza vera", t["axis"] == "p" and t["er"] == ["center", "center"]
      and near(t["d"], (110 ** 2 + 10 ** 2) ** 0.5), t)
S1 = rect(40, 40, 190, 105)
check("A11 centri alla stessa altezza: X fra i centri", q(P(100, 125), P(210, 125), R, S1) ==
      ("x", "center", "center", 110.0), q(P(100, 125), P(210, 125), R, S1))
check("A12 angolo con angolo in diagonale: punto con punto", q(P(140, 150), P(190, 115))[0] == "p")
check("A13 due punti nello stesso posto: nessuna quota", ties_ui.quota_fra(R, rect(80, 50, 60, 100), P(100, 125),
                                                                        P(100, 125), 1.0) is None)
check("A14 la quota appena fatta non sposta niente", all(
    max(map(abs, ties.shift(ties_ui.quota_fra(R, x, a, b, 1.0), R.bounds(), x.bounds()))) < 1e-9
    for x, a, b in ((S, P(140, 117), P(190, 128)), (S, P(100, 125), P(210, 135)), (F, P(60, 117), P(70, 115)))))

# ------------------------------------------------------------------ B. con il mouse
w = MainWindow()
w.resize(1400, 850)
w.show()
app.processEvents()
ed, cv = w.editor, w.canvas
msgs, chiesti = [], []
ed.message.connect(msgs.append)
RISP = {"v": 20.0}
vero = ties_ui.chiedi_valore
ties_ui.chiedi_valore = lambda _cv, d: (chiesti.append(d), d if RISP["v"] == "ok" else RISP["v"])[1]


def reset(*forme):
    ed.doc.shapes = []
    for s in forme:
        ed.doc.add(s)
    ed.selection = []
    ed.changed.emit()
    cv.fit_rect(ed.doc.bounds().adjusted(-30, -30, 30, 30), 10)
    app.processEvents()
    chiesti.clear()
    msgs.clear()


def v(x, y):
    return cv.bed_to_view_tf().map(P(x, y)).toPoint()


def clic(x, y):
    QTest.mouseMove(cv.viewport(), v(x, y))
    QTest.mouseClick(cv.viewport(), Qt.LeftButton, Qt.NoModifier, v(x, y))
    app.processEvents()


def nuovi():
    a, b = rect(80, 50, 60, 100), forma(EllipseShape, 40, 40, 190, 115)
    reset(a, b)
    w.tool_actions["quota"].trigger()
    return a.id, b.id


def spazio(ia, ib):
    return ed.doc.find(ib).bounds().left() - ed.doc.find(ia).bounds().right()


ia, ib = nuovi()
QT = cv.tools["quota"]
check("B1 strumento Quota attivo", cv.tool is QT)
n0 = len(ed.undo_stack)
clic(140, 117)
check("B2 dopo il primo clic non cambia niente", QT.primo is not None and QT.primo[0] == ia and len(ed.undo_stack) == n0)
clic(190, 135)
check("B3 due clic e 20 mm: il cerchio va a 20 mm, in un passo", near(spazio(ia, ib), 20) and near(chiesti[0], 50, 1e-3)
      and len(ed.undo_stack) == n0 + 1 and len(ed.doc.find(ib).ties) == 1 and near(ed.doc.find(ia).bounds().left(), 60),
      (spazio(ia, ib), chiesti))
check("B4 si può mettere subito un'altra quota", cv.tool is QT and QT.primo is None)
ed.begin("Sposta")
ed.doc.find(ia).apply(QTransform.fromTranslate(-15, 7))
ed.commit()
check("B5 sposto il primo: il secondo resta a 20 mm", near(spazio(ia, ib), 20))
ed.undo()
ed.undo()
check("B6 Annulla: tutto come prima", near(spazio(ia, ib), 50) and ed.doc.find(ib).ties == [])

ia, ib = nuovi()
QTest.mousePress(cv.viewport(), Qt.LeftButton, Qt.NoModifier, v(140, 117))
QTest.mouseMove(cv.viewport(), v(170, 125))
QTest.mouseMove(cv.viewport(), v(190, 135))
QTest.mouseRelease(cv.viewport(), Qt.LeftButton, Qt.NoModifier, v(190, 135))
check("B7 trascinando dall'uno all'altro: lo stesso", near(spazio(ia, ib), 20), spazio(ia, ib))

ia, ib = nuovi()
n0 = len(ed.undo_stack)
RISP["v"] = None
clic(140, 117)
clic(190, 135)
check("B8 Annulla nella finestra: nessuna quota, niente spostato", ed.doc.find(ib).ties == [] and near(spazio(ia, ib), 50)
      and len(ed.undo_stack) == n0)
RISP["v"] = "ok"
clic(140, 117)
clic(190, 135)
check("B9 valore lasciato com'era: il lucchetto c'è e niente si sposta", len(ed.doc.find(ib).ties) == 1
      and near(spazio(ia, ib), 50))
clic(140, 117)
clic(190, 135)
check("B10 asse già occupato: rifiutata con il motivo", len(ed.doc.find(ib).ties) == 1 and "ha già una quota" in msgs[-1],
      msgs[-1:])
clic(190, 135)
clic(140, 117)
check("B11 al contrario si inseguirebbero: rifiutata", ed.doc.find(ia).ties == [] and "inseguirebbero" in msgs[-1])

ia, ib = nuovi()
RISP["v"] = 20.0
clic(170, 190 - 20)
check("B12 clic nel vuoto: non parte, e dice che cosa fare", QT.primo is None and "resta fermo" in msgs[-1], msgs[-1:])
clic(140, 117)
clic(60, 117)
check("B13 due volte lo stesso oggetto: aspetta l'altro", QT.primo is not None and "si sposta" in msgs[-1]
      and ed.doc.find(ia).ties == [])
QTest.keyClick(cv, Qt.Key_Escape)
check("B14 primo Esc: lascia il primo oggetto", QT.primo is None and cv.tool is QT)
QTest.keyClick(cv, Qt.Key_Escape)
check("B15 secondo Esc: torna a Selezione", cv.tool is cv.tools["select"])

ia, ib = nuovi()
ed.doc.find(ib).locked = True
clic(140, 117)
clic(190, 135)
check("B16 il secondo è bloccato: resta fermo lui e si sposta l'altro", near(ed.doc.find(ib).bounds().left(), 190)
      and near(spazio(ia, ib), 20) and len(ed.doc.find(ia).ties) == 1, (spazio(ia, ib), msgs[-1:]))
ia, ib = nuovi()
ed.doc.find(ia).locked = ed.doc.find(ib).locked = True
clic(140, 117)
clic(190, 135)
check("B17 bloccati tutti e due: rifiutata con il motivo", ed.doc.find(ib).ties == [] and "bloccata" in msgs[-1])

ia, ib = nuovi()
clic(140, 117)
ed.select([ed.doc.find(ia)])
ed.delete()
clic(190, 135)
check("B18 il primo eliminato fra i due clic: nessun errore, si ricomincia", ed.doc.find(ib).ties == [] and QT.primo is None)

ia, ib = nuovi()
clic(140, 117)
clic(190, 135)
cv.viewport().grab()
box = cv._tie_hits[0][0].center().toPoint()
RISP["v"] = 33.0
QTest.mouseClick(cv.viewport(), Qt.LeftButton, Qt.NoModifier, box)
QTest.mouseDClick(cv.viewport(), Qt.LeftButton, Qt.NoModifier, box)
check("B19 doppio clic sull'etichetta: 33 mm", near(spazio(ia, ib), 33), spazio(ia, ib))
check("B20 …e non resta una quota a metà", QT.primo is None and len(ed.doc.find(ib).ties) == 1)

g = GroupShape([rect(10, 10, 200, 100), rect(10, 10, 220, 130)])
a = rect(40, 60, 60, 90)
reset(a, g)
w.tool_actions["quota"].trigger()
RISP["v"] = 12.5
clic(100, 112)
clic(200, 108)
check("B21 un gruppo si sposta tutto insieme", near(spazio(a.id, g.id), 12.5) and near(ed.doc.find(g.id).bounds().width(), 30),
      spazio(a.id, g.id))

# finestra vera del valore: quello lasciato com'era non si arrotonda
from PySide6.QtWidgets import QInputDialog  # noqa: E402

salva = QInputDialog.getDouble
QInputDialog.getDouble = staticmethod(lambda *a_, **k_: (33.33, True))
check("B22 valore non toccato (33,3333 mostrato 33,33): resta esatto", vero(cv, 33.3333) == 33.3333)
QInputDialog.getDouble = staticmethod(lambda *a_, **k_: (40.0, True))
check("B23 valore cambiato: quello scritto", vero(cv, 33.3333) == 40.0)
QInputDialog.getDouble = salva

# ------------------------------------------------------------------ C. la Misura misura e basta
ia, ib = nuovi()
w.tool_actions["measure"].trigger()
n0 = len(ed.undo_stack)
QTest.mousePress(cv.viewport(), Qt.LeftButton, Qt.NoModifier, v(140, 125))
QTest.mouseMove(cv.viewport(), v(190, 135))
QTest.mouseRelease(cv.viewport(), Qt.LeftButton, Qt.NoModifier, v(190, 135))
cv.viewport().grab()
check("C1 Misura: legge e non lascia niente", cv.tool.a is not None and len(ed.undo_stack) == n0
      and ed.doc.find(ib).ties == [] and not hasattr(cv.tool, "fix"))

# ------------------------------------------------------------------ D. pulsante dei due righelli
rb = w.banco.ruler if BANCO else w.ruler
check("D1 il pulsante mostra Misura", rb.defaultAction() is w.tool_actions["measure"] and rb.isChecked())
rb.menu_box.open()
app.processEvents()
check("D2 il riquadro si apre con i due strumenti", rb.menu_box.isVisible() and list(rb.menu_box.righe) == ["measure", "quota"])
centro = rb.menu_box.mapTo(w, QPoint(0, 0))
check("D3 …tutto dentro la finestra", w.rect().contains(centro) and
      w.rect().contains(centro + QPoint(rb.menu_box.width() - 1, rb.menu_box.height() - 1)))
QTest.mouseClick(rb.menu_box.righe["quota"], Qt.LeftButton)
app.processEvents()
check("D4 clic su Quota: strumento attivo, il pulsante lo mostra, il riquadro si chiude", cv.tool is QT
      and rb.defaultAction() is w.tool_actions["quota"] and rb.isChecked() and not rb.menu_box.isVisible())
cv.set_tool("select")
check("D5 tornando a Selezione il pulsante resta sull'ultimo righello, spento", not rb.isChecked()
      and rb.defaultAction() is w.tool_actions["quota"])
check("D6 il pulsante è di un'azione sola", w.tool_actions["measure"] not in rb.actions())
check("D7 tasti M e D", w.tool_actions["measure"].shortcut().toString() == "M"
      and w.tool_actions["quota"].shortcut().toString() == "D")
r_ = ed.doc.shapes[0]
ed.select([r_])
cv.set_tool("nodes")
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402

ev = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_D, Qt.NoModifier, "d")
check("D8 con lo strumento Nodi il tasto D resta dei nodi", cv.tool.wants_key(ev))

# ------------------------------------------------------------------ E. G-code
ia, ib = nuovi()
RISP["v"] = 20.0
clic(140, 117)
clic(190, 135)
g1 = list(map(str, gcode.generate(ed.doc, w.profile).lines))
ed.doc.find(ib).ties = []
g2 = list(map(str, gcode.generate(ed.doc, w.profile).lines))
check("E1 G-code identico con e senza la quota", g1 == g2 and len(g1) > 5)

# ------------------------------------------------------------------ X. guasti messi apposta
presi = []


def guasto(nome, ogg, attr, valore, fallisce):
    prima = getattr(ogg, attr)
    setattr(ogg, attr, valore)
    try:
        presi.append(bool(fallisce()))
    finally:
        setattr(ogg, attr, prima)
    print(("  OK  " if presi[-1] else "  KO  ") + "X " + nome, flush=True)


guasto("senza il verso dei lati la quota va in diagonale", ties_ui, "_verso", lambda lato: "",
       lambda: q(P(140, 125), P(190, 135)) != ("x", "max", "min", 50.0))
D2 = rect(40, 40, 120, 200)
guasto("senza lo spazio vuoto fra i due l'asse è sbagliato", ties_ui, "_vuoto", lambda *a_: 0.0,
       lambda: q(P(70, 120), P(155, 202), R, D2) != ("y", "max", "min", 50.0))


def senza_controllo():
    a_, b_ = nuovi()
    clic(140, 117)
    clic(190, 135)
    clic(190, 135)
    clic(140, 117)
    return bool(ed.doc.find(a_).ties)


guasto("senza il controllo dei giri due oggetti si inseguono", ties, "check_new", lambda *a_: "", senza_controllo)
check("X guasti voluti: tutti presi", all(presi), presi)

print(f"\n{sum(results)}/{len(results)} superati")
sys.stdout.flush()
os._exit(0 if all(results) else 1)
