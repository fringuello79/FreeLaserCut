# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.25.1, Banco (rinosp, discussione 48): la barra delle misure si sposta e si allarga con il mouse, la freccetta «›» non è
più tagliata, la barra di scorrimento dei passi non tocca i pulsanti.
Uso: python tests/test_v251_barra_banco.py
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.ui import banco as B  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK   " if cond else "  KO   ") + name + ("" if cond else f"  → {info}"))


def pompa(t):
    fine = time.time() + t
    while time.time() < fine:
        app.processEvents()
        time.sleep(0.01)


def evento(w, tipo, g, bottone, premuti):
    app.sendEvent(w, QMouseEvent(tipo, QPointF(w.mapFromGlobal(g)), QPointF(g), bottone, premuti, Qt.NoModifier))
    pompa(0.03)


def tira(w, p, dx, dy, passi=3):
    g = w.mapToGlobal(p)
    evento(w, QEvent.MouseButtonPress, g, Qt.LeftButton, Qt.LeftButton)
    for k in range(1, passi + 1):
        evento(w, QEvent.MouseMove, g + QPoint(dx * k // passi, dy * k // passi), Qt.NoButton, Qt.LeftButton)
    evento(w, QEvent.MouseButtonRelease, g + QPoint(dx, dy), Qt.LeftButton, Qt.NoButton)
    pompa(0.1)


def doppio(w):
    evento(w, QEvent.MouseButtonDblClick, w.mapToGlobal(QPoint(3, 10)), Qt.LeftButton, Qt.LeftButton)
    evento(w, QEvent.MouseButtonRelease, w.mapToGlobal(QPoint(3, 10)), Qt.LeftButton, Qt.NoButton)
    pompa(0.1)


w = MainWindow()
w.resize(1300, 860)
w.show()
pompa(0.5)
ed, c = w.editor, w.banco.ctx
r = RectShape(75, 63)
r.apply(QTransform.fromTranslate(150, 180))
ed.doc.add(r)
r2 = RectShape(20, 20)
r2.apply(QTransform.fromTranslate(300, 60))
ed.doc.add(r2)


def scegli(*s):
    ed.select(list(s))
    pompa(0.3)


def dentro():
    return c.x() >= 0 and c.y() >= 0 and c.x() + c.width() <= w.canvas.width() and c.y() + c.height() <= w.canvas.height()


scegli(r)
serie = c.geometry()
check("A1 senza toccarla è come prima: accanto alla selezione, dentro lo spazio libero", c.isVisible() and c.posto is None
      and c.larga is None and dentro())
ext = c._ext
check("A2 la freccetta «›» si vede intera", ext.isVisible() and ext.x() + ext.width() <= w.numeric.width(),
      (ext.geometry(), w.numeric.width()))
forma = ed.selection_bounds()
tira(c.g_size, QPoint(3, 10), 250, 0)
check("B1 dal bordo destro si allarga e il sinistro resta fermo", c.width() > serie.width() + 150 and c.x() == serie.x(),
      (serie, c.geometry()))
tira(c.g_size, QPoint(3, 10), 5000, 0)  # quanto serve dipende dai caratteri del sistema
check("B2 …e ci stanno tutte le misure, o è larga fino al bordo del piano", not ext.isVisible()
      or c.x() + c.width() >= w.canvas.width() - 9, (c.geometry(), w.canvas.width()))
tira(c.g_size, QPoint(3, 10), -3000, 0)
check("B3 stretta al massimo resta leggibile", c.width() == c.MIN_W, c.width())
tira(c.g_size, QPoint(3, 10), 5000, 0)
check("B4 allargata oltre il bordo resta dentro", dentro() and c.width() <= c.sizeHint().width(), c.geometry())
doppio(c.g_size)
check("B5 doppio clic: larghezza di prima", c.width() == serie.width() and c.larga is None, (c.width(), serie.width()))

x, y = c.x(), c.y()
tira(c.g_move, QPoint(3, 10), -40, -200)
check("C1 dal bordo sinistro si sposta di quanto si trascina", abs(c.x() - x + 40) <= 1 and abs(c.y() - y + 200) <= 1, c.pos())
x, y = c.x(), c.y()
vuoto = next((QPoint(k, c.row2.height() // 2) for k in range(c.row2.width() - 1, 0, -1)
              if c.row2.childAt(QPoint(k, c.row2.height() // 2)) is None), QPoint(0, 0))
check("C2 (il punto usato è davvero vuoto)", c.row2.childAt(vuoto) is None)
tira(c.row2, vuoto, 30, 60)
check("C3 anche da uno spazio vuoto fra i pulsanti", abs(c.x() - x - 30) <= 1 and abs(c.y() - y - 60) <= 1, c.pos())
fermo = c.pos()
scegli(r2)
check("C4 cambiando selezione resta dove l'hai messa", (c.pos() - fermo).manhattanLength() <= 2, (c.pos(), fermo))
tira(c.g_move, QPoint(3, 10), 9000, 9000)
check("C5 trascinata fuori resta tutta dentro", dentro(), c.geometry())
salvata = c.posto
w.resize(1100, 760)
pompa(0.5)
check("C6 finestra più piccola: ancora tutta dentro", dentro() and c.posto == salvata, c.geometry())
w.resize(1300, 860)
pompa(0.5)
gem = B.ContextBar._leggi_numeri(c, "banco_ctx_pos", 2, 0.0, 1.0)
check("C7 la posizione si ricorda al prossimo avvio", gem is not None and abs(gem[0] - salvata[0]) < 1e-3, gem)
x = c.pos()
tira(c.g_move, QPoint(3, 10), 2, 1)
check("C8 un clic che trema non la sposta", c.pos() == x)
check("C9 il disegno non è cambiato e la selezione nemmeno", ed.selection == [r2]
      and r in ed.doc.shapes)
doppio(c.g_move)
scegli(r)
check("C10 doppio clic: di nuovo accanto alla selezione", c.posto is None and c.geometry() == serie, (c.geometry(), serie))
check("C11 …anche al prossimo avvio", c._leggi_numeri("banco_ctx_pos", 2, 0.0, 1.0) is None)
for brutto in ("x", "0.5", "2;0", "nan;0.1", "0.1;0.2;0.3", "-1;0"):
    w.qs.setValue("banco_ctx_pos", brutto)
    check(f"C12 valore rovinato «{brutto}»: si ignora", c._leggi_numeri("banco_ctx_pos", 2, 0.0, 1.0) is None)
w.qs.setValue("banco_ctx_pos", "")

f = w.banco.flow
m = f.steps_host.layout().contentsMargins
check("D1 passi che scorrono: spazio fra i pulsanti e la barra", f.scroll.verticalScrollBar().maximum() > 0
      and m().right() == B.SCROLL_GAP, (f.scroll.verticalScrollBar().maximum(), m().right()))
f.scroll.verticalScrollBar().setRange(0, 0)
check("D2 senza barra nessuno spazio perso", m().right() == 0)

print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
