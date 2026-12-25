# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0, piccole cose: A freccette dell'1 % sulla casella della percentuale; B anteprima del Test materiale e
del Test del kerf dove verranno incisi (Roberto C.); C proprietà che non escono dal pannello (Rino, Mac); X guasti voluti.
Uso: python tests/test_v240_piccole_cose.py [banco]
"""
import os
import sys
import tempfile
import time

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
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFont, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut import admin  # noqa: E402
from freelasercut.core.document import PolygonShape, RectShape, TextShape  # noqa: E402
from freelasercut.ui import panels_design as PD  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


def pompa(s=0.05):
    t = time.time()
    while time.time() - t < s:
        app.processEvents()
        time.sleep(0.005)


w = MainWindow()
w.resize(1366, 768)
w.show()
pompa(0.2)
ed, cv, bar = w.editor, w.canvas, w.numeric


def metti(rot=17):
    s = RectShape(37.3, 21.7, layer=1)
    s.set_transform(QTransform().rotate(rot) * QTransform.fromTranslate(120.123, 80.456))
    ed.doc.shapes[:] = [s]
    ed.select([s])
    pompa(0.02)
    return s


def misure():
    b = ed.selection_bounds()
    return b.x(), b.y(), b.width(), b.height()


def clic(su, volte=1, mod=Qt.NoModifier):
    f = bar.fpct
    for _ in range(volte):
        QTest.mouseClick(f, Qt.LeftButton, mod, QPoint(f.width() - 5, 4 if su else f.height() - 4))
    pompa(0.02)


# ---------------------------------------------------------------- A
metti()
m0, passi = misure(), len(ed.undo_stack)
check("A prima di tutto la casella dice 100", bar.fpct._value == 100.0 and bar.fpct.text().startswith("100"))
clic(True)
m = misure()
check("A (Ale) dopo un clic la casella dice 101", bar.fpct._value == 101.0 and bar.fpct.text().startswith("101"), bar.fpct.text())
check("A un clic su: 1 % più grande, centro fermo", abs(m[2] / m0[2] - 1.01) < 1e-9 and abs(m[3] / m0[3] - 1.01) < 1e-9
      and abs(m[0] + m[2] / 2 - m0[0] - m0[2] / 2) < 1e-6, (m0, m))
clic(True, 9)
m = misure()
check("A dieci clic: 110 % giusti (non composti), un solo Annulla", abs(m[2] / m0[2] - 1.10) < 1e-9
      and len(ed.undo_stack) == passi + 1, (m[2] / m0[2], len(ed.undo_stack) - passi))
check("A …e la casella dice 110", bar.fpct._value == 110.0 and bar.fpct.text().startswith("110"), bar.fpct.text())
clic(False, 10)
check("A tornati alla misura di partenza la casella dice 100", bar.fpct._value == 100.0)
check("A dieci su e dieci giù: misure identiche e nessun passo di Annulla in più", misure() == m0 and len(ed.undo_stack) == passi,
      (misure(), m0))
clic(False, 3)
check("A tre giù: 97 %, anche nella casella", abs(misure()[2] / m0[2] - 0.97) < 1e-9 and bar.fpct._value == 97.0)
ed.undo()
check("A un Annulla riporta tutta la serie, e la casella torna a 100", misure() == m0 and bar.fpct._value == 100.0)
clic(True, 1, Qt.ShiftModifier)
check("A con Maiusc 10 %", abs(misure()[2] / m0[2] - 1.10) < 1e-9)
check("A …e la casella dice 110", bar.fpct._value == 110.0)
forma = ed.selection[0]
ed.select([])
ed.select([forma])
pompa(0.02)
check("A (Ale) tolta la selezione e riselezionato: la casella riparte da 100", bar.fpct._value == 100.0
      and bar.fpct.text().startswith("100"), bar.fpct.text())
mr, pr = misure(), len(ed.undo_stack)
clic(True)
check("A …e il clic dopo conta dalla misura di adesso: 101, un passo di Annulla nuovo", bar.fpct._value == 101.0
      and abs(misure()[2] / mr[2] - 1.01) < 1e-9 and len(ed.undo_stack) == pr + 1, (bar.fpct._value, misure()[2] / mr[2]))
bar.fpct.setFocus()
pompa(0.02)
ed.select([])  # uscire dalla casella con «101» scritto non deve scalare di nuovo
bar.fpct.clearFocus()
pompa(0.02)
ed.select([forma])
check("A uscire dalla casella mentre dice 101 non scala un'altra volta", abs(misure()[2] / mr[2] - 1.01) < 1e-9)
metti()
clic(True, 1, Qt.ShiftModifier)
f = bar.fpct
f.setFocus()
f.selectAll()
QTest.keyClicks(f, "150")
QTest.keyClick(f, Qt.Key_Return)
check("A con la casella a 110, scrivere 150: una volta e mezza la misura di partenza, poi la casella torna a 100",
      abs(misure()[2] / m0[2] - 1.5) < 1e-9 and bar.fpct._value == 100.0, (misure()[2] / m0[2], bar.fpct._value))
metti()
clic(True, 1, Qt.ShiftModifier)
f.setFocus()
f.selectAll()
QTest.keyClicks(f, "+10%")
QTest.keyClick(f, Qt.Key_Return)
check("A con la casella a 110, «+10%»: un decimo in più della misura di adesso", abs(misure()[2] / m0[2] - 1.21) < 1e-9,
      misure()[2] / m0[2])
f.clearFocus()
metti()
clic(True, 1, Qt.ShiftModifier)
ed.transform(QTransform.fromTranslate(5, 0), "Sposta")
m1, passi = misure(), len(ed.undo_stack)
clic(True)
check("A un altro comando nel mezzo: serie nuova, dalla misura di adesso", abs(misure()[2] / m1[2] - 1.01) < 1e-9
      and len(ed.undo_stack) == passi + 1 and abs(misure()[0] + misure()[2] / 2 - m1[0] - m1[2] / 2) < 1e-6)
metti()
clic(False, 12, Qt.ShiftModifier)
check("A al minimo si ferma all'1 %, mai a zero", abs(misure()[2] / m0[2] - 0.01) < 1e-9, misure()[2] / m0[2])
metti()
f = bar.fpct
f.setFocus()
QTest.keyClick(f, Qt.Key_Up)
check("A le frecce della tastiera sulla casella restano spente", misure() == m0)
ed.select([])
clic(True)
check("A niente selezionato: niente", ed.doc.shapes[0].bounds().width() == m0[2])
metti()
f.setText("150")
QTest.keyClick(f, Qt.Key_Return)
check("A scrivere 150 e Invio va come prima", abs(misure()[2] / m0[2] - 1.5) < 1e-9)
destra = max((x.geometry().right() for x in bar.findChildren(QWidget) if x.isVisible() and x.parent() is bar), default=0)
if os.environ["FLC_UI"] == "classica":
    check("A a 1366 px la barra ha posto per tutti i campi numerici", bar.fr.isVisible() and bar.fr.geometry().right() <= bar.width(),
          (bar.fr.geometry(), bar.width()))

# ---------------------------------------------------------------- B
ed.select([])
ed.doc.shapes.clear()
prima = w.job
d = w.material_test()
pompa(0.4)
d.x0.setValue(150.0)
d.y0.setValue(90.0)
pompa(0.6)


def riquadro():
    pv = w._pv_sul_piano
    s = pv["pv"].segs
    acc = s[s[:, 4] > 0]
    ox, oy = pv["off"]
    return min(acc[:, 0].min(), acc[:, 2].min()) + ox, min(acc[:, 1].min(), acc[:, 3].min()) + oy


check("B Test materiale spostato: il piano lo mostra lì", cv._preview_items and abs(riquadro()[0] - 150) < 6
      and abs(riquadro()[1] - 90) < 6, riquadro())
check("B il lavoro pronto da avviare non cambia", w.job is prima)
d.reject()
pompa(0.1)
check("B chiusa la finestra l'anteprima della prova sparisce", not cv._preview_items)
vero = admin.unlocked
admin.unlocked = lambda qs=None: True
ed.doc.layer(2).mode = "line"
k = w.kerf_dialog()
pompa(0.1)
k.x0.setValue(210.0)
pompa(0.6)
check("B anche il Test del kerf", cv._preview_items and abs(riquadro()[0] - 210) < 0.5, riquadro())
k.reject()
pompa(0.1)
admin.unlocked = vero

# ---------------------------------------------------------------- C
pan = PD.PropertiesPanel(ed, cv)
pan.show()
for nome, s in (("rettangolo", RectShape(30, 20, layer=1)), ("poligono", PolygonShape(layer=1)),
                ("testo", TextShape("Ciao", layer=1))):
    ed.doc.shapes[:] = [s]
    ed.select([s])
    for largo in (420, 300, 264):
        pan.resize(largo, 700)
        pompa(0.05)
        fuori = [(type(x).__name__, x.mapTo(pan.host, QPoint(x.width(), 0)).x()) for x in pan.host.findChildren(QWidget)
                 if x.isVisibleTo(pan.host) and x.mapTo(pan.host, QPoint(x.width(), 0)).x() > pan.viewport().width() + 1]
        check(f"C {nome}, pannello largo {largo}: niente oltre il bordo", not fuori, (pan.viewport().width(), fuori[:6]))
        alto = max((x.mapTo(pan.host, QPoint(0, x.height())).y() for x in pan.host.findChildren(QWidget)
                    if x.isVisibleTo(pan.host)), default=0)
        check(f"C {nome}, {largo}: niente tagliato in basso", alto <= pan.host.height() + 1, (alto, pan.host.height()))
# caratteri più larghi (altri sistemi, ingrandimento dello schermo): il pannello non si allarga lo stesso
normale = QFont(app.font())
for per in (110, 120):
    f_ = QFont(normale)
    f_.setLetterSpacing(QFont.PercentageSpacing, per)
    app.setFont(f_)
    for nome, s in (("rettangolo", RectShape(30, 20, layer=1)), ("poligono", PolygonShape(layer=1)),
                    ("stella", PolygonShape(layer=1, star=0.5)), ("testo", TextShape("Ciao", layer=1))):
        ed.doc.shapes[:] = [s]
        ed.select([s])
        pan.resize(264, 700)
        pompa(0.05)
        check(f"C {nome}, caratteri larghi il {per} %: il pannello resta nel bordo e niente è tagliato in basso",
              pan.host.width() <= pan.viewport().width() + 1
              and pan.host.minimumSizeHint().width() <= pan.viewport().width() + 1
              and max((x.mapTo(pan.host, QPoint(0, x.height())).y() for x in pan.host.findChildren(QWidget)
                       if x.isVisibleTo(pan.host)), default=0) <= pan.host.height() + 1,
              (pan.host.width(), pan.host.minimumSizeHint().width(), pan.viewport().width()))
app.setFont(normale)

# ---------------------------------------------------------------- X
metti()
vera = PD.NumericBar._pct_step
PD.NumericBar._pct_step = lambda self, n: self._scale_pct(100.0 + n)  # guasto: ogni clic scala la misura già scalata
bar.fpct.stepped.disconnect()
bar.fpct.stepped.connect(lambda n: bar._pct_step(n))
clic(True, 10)
clic(False, 10)
check("X guasto voluto: contando dalla misura già scalata non si torna uguali", abs(misure()[2] - m0[2]) > 1e-4, misure())
PD.NumericBar._pct_step = vera

print(f"{sum(results)}/{len(results)} superati")
ed.dirty = False
esci(0 if all(results) else 1)
