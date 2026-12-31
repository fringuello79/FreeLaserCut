# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Quote che tengono la distanza (0.23.0, per tutti dalla 1.0), parte 2 — sul piano, Classica e Banco (FLC_UI=banco).

Casi: comandi visibili a tutti, senza codice; un solo passo di Annulla; trascinando il riferimento chi segue si sposta
dal vivo; quota disegnata (verde), arancio se chi segue esce dall'area, nascosta con «Quote» spento; doppio clic sulla
quota: nuovo valore; tasto destro: Cambia, lucchetto, Togli; «Togli le quote»; G-code senza quote.
Lo strumento Quota (i due clic) è in test_v252_quota.py.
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
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from freelasercut import admin  # noqa: E402
from freelasercut.core import gcode, ties  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.ui import ties_ui  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

BANCO = os.environ.get("FLC_UI") == "banco"
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info != "" and not cond else ""))


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol


def rect(w, h, x, y):
    r = RectShape(w, h)
    r.set_transform(QTransform.fromTranslate(x, y))
    return r


w = MainWindow()
w.resize(1400, 850)
w.show()
app.processEvents()
ed, cv = w.editor, w.canvas
msgs = []
ed.message.connect(msgs.append)


def reset(*shapes):
    ed.doc.shapes = []
    for s in shapes:
        ed.doc.add(s)
    ed.selection = []
    ed.changed.emit()
    app.processEvents()


def gap_x(R, S):
    return S.bounds().left() - R.bounds().right()


def paint():
    cv.viewport().update()
    app.processEvents()
    img = cv.viewport().grab().toImage()  # disegna davvero la tela (e con lei quote e strumenti)
    app.processEvents()
    return img


# ------------------------------------------------------------------ per tutti, senza codice
admin.set_unlocked(w.qs, False)
w._apply_admin()
check("senza codice: i comandi delle quote ci sono", w.acts["ties_clear"].isVisible() and w.acts["ties_show"].isVisible()
      and w.tool_actions["quota"].isVisible())
check("«Togli le quote» e «Quota» nel menu Disponi/Allinea",
      any(w.acts["ties_clear"] in m.actions() and w.tool_actions["quota"] in m.actions()
          for m in w.findChildren(type(w.m_view))))
check("«Distanza esatta» non c'è più", "distance" not in w.acts)

# ------------------------------------------------------------------ un passo di Annulla
R, S = rect(20, 10, 10, 10), rect(10, 10, 50, 10)
reset(R, S)
n0 = len(ed.undo_stack)
why = ed.add_tie(S, R, ties.make_xy(R.id, R.bounds(), S.bounds(), "x", "max", "min", d=15))
check("quota con un valore nuovo: un passo, 15 mm, S segue R", why == "" and len(ed.undo_stack) == n0 + 1
      and near(gap_x(R, S), 15) and len(S.ties) == 1 and S.ties[0]["ref"] == R.id)
ed.begin("Sposta")
R.apply(QTransform.fromTranslate(8, 3))
ed.commit()
check("…R spostato: S tiene i 15 mm", near(gap_x(R, S), 15))
ed.undo()
ed.undo()
R2, S2 = ed.doc.find(R.id), ed.doc.find(S.id)
check("Annulla due volte: distanza e posizione di prima", near(S2.bounds().left(), 50) and S2.ties == [])
ed.redo()
check("Ripeti: di nuovo la quota", len(ed.doc.find(S.id).ties) == 1)

A, B, C = rect(20, 20, 20, 20), rect(20, 20, 80, 20), rect(20, 20, 20, 90)
reset(A, B, C)
ed.add_tie(B, A, ties.make_xy(A.id, A.bounds(), B.bounds(), "x", "max", "min"))
ed.add_tie(C, A, ties.make_xy(A.id, A.bounds(), C.bounds(), "y", "max", "min"))
cv.set_tool("select")

# ------------------------------------------------------------------ trascinamento dal vivo
st = cv.tools["select"]
ed.select([A])
st.orig = {A.id: (A, QTransform(A.tf))}
st._apply(QTransform.fromTranslate(12, 7))
check("trascinando A in diagonale: B segue in X (non in Y), C in Y (non in X), dal vivo",
      near(gap_x(A, B), 40) and near(B.bounds().top(), 20) and near(C.bounds().top(), 97) and near(C.bounds().left(), 20))
for s, tf0 in st.orig.values():
    s.set_transform(tf0)
cv.refresh_live([A])
check("…e tornano se il trascinamento torna indietro", near(B.bounds().left(), 80) and near(C.bounds().top(), 90))

# ------------------------------------------------------------------ quote sul piano
cv.fit_rect(ed.doc.bounds().adjusted(-20, -20, 20, 20), 10)
paint()
check("quote disegnate: due etichette", len(cv._tie_hits) == 2)
ed.select([])
img = paint()  # niente selezionato: le maniglie coprirebbero l'etichetta
box = cv._tie_hits[0][0]
col = img.pixelColor(int(box.left()) + 1, int(box.center().y()))
check("quota verde (bordo dell'etichetta)", col.green() > col.red(), col.name())
w.acts["ties_show"].trigger()
paint()
check("Quote spento: niente quote", not cv.show_ties and cv._tie_hits == [])
w.acts["ties_show"].trigger()
paint()
check("riacceso: quote di nuovo", cv.show_ties and len(cv._tie_hits) == 2)
hb = [h for h in cv._tie_hits if h[1] == B.id][0]
h = ties_ui.hit(cv, hb[0].center())
check("clic sull'etichetta: trovata la quota giusta", h is not None and h[0] is B)
ties_ui.edit_value(cv, B, 0, 25)
check("nuovo valore dalla quota: B si sposta a 25 mm", near(gap_x(A, B), 25))
m = ties_ui.menu(cv, B, 0, None, run=False)
names = [a.text() for a in m.actions()]
check("tasto destro: Cambia, lucchetto, Togli", len(names) == 3 and "Togli" in names[2])
m.actions()[1].trigger()
paint()
check("lucchetto aperto dal menu: quota grigia, B non segue", B.ties[0].get("on") is False and
      ed.ties_of(B) == [] and len(cv._tie_hits) == 2)
m = ties_ui.menu(cv, B, 0, None, run=False)
m.actions()[1].trigger()
check("lucchetto chiuso dal menu", ed.ties_of(B) != [])
ed.begin("Sposta")
B.apply(QTransform.fromTranslate(0, 0))
ed.commit()
ed.begin("Sposta")
A.apply(QTransform.fromTranslate(1000, 0))  # chi segue finisce fuori dall'area
ed.commit()
img = paint()
hb = [h for h in cv._tie_hits if h[1] == B.id]
check("chi segue fuori dall'area: la quota c'è (arancio)", hb != [])
ed.undo()
A, B = ed.doc.find(A.id), ed.doc.find(B.id)

# ------------------------------------------------------------------ Togli le quote
ed.select([B, ed.doc.find(C.id)])
check("Togli le quote: due tolte", w.clear_ties() == 2 and not ed.doc.find(B.id).ties)
ed.select([A])
check("…su oggetti senza: lo dice", w.clear_ties() == 0 and "non hanno" in msgs[-1])

# ------------------------------------------------------------------ senza codice guidano lo stesso; G-code
R, S = rect(20, 10, 10, 10), rect(10, 10, 50, 10)
S.ties = [ties.make_xy(R.id, R.bounds(), S.bounds(), "x", "max", "min")]
reset(R, S)
admin.set_unlocked(w.qs, False)
w._apply_admin()
ed.begin("Sposta")
R.apply(QTransform.fromTranslate(5, 0))
ed.commit()
paint()
check("una quota letta dal progetto guida e si vede", near(gap_x(R, S), 20) and len(cv._tie_hits) == 1)
g1 = "\n".join(map(str, gcode.generate(ed.doc, w.profile).lines))
S.ties = []
g2 = "\n".join(map(str, gcode.generate(ed.doc, w.profile).lines))
check("G-code: le quote non escono (uguale senza legami)", g1 == g2 and g1 != "")
admin.set_unlocked(w.qs, True)
w._apply_admin()

if BANCO:
    check("Banco: «Togli le quote» nel menu Allinea",
          any(w.acts["ties_clear"] in mm.actions() for mm in w.findChildren(type(w.m_view))))

print(f"\n{sum(results)}/{len(results)} superati")
sys.exit(0 if all(results) else 1)
