# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (Ale, 4/12/2026): «creo un rettangolo, ne creo un altro subito dopo e il precedente sparisce dal
piano; se lo includo nel rettangolo di selezione riappare».

Causa: il livello su cui si disegnava era nascosto. Una forma su un livello nascosto si vede solo finché è selezionata
(il contorno della selezione); appena la selezione passa alla forma nuova, la precedente non si vede più, e con un
clic non si ritrova (il clic salta i livelli nascosti, il rettangolo di selezione no).

Correzione: quando si aggiunge qualcosa su un livello nascosto (disegno, incolla, duplica, serie, importa, contorno da
tagliare) il livello torna visibile, nella stessa azione (Annulla toglie la forma e rimette il livello nascosto), e la
barra di stato lo dice.

A. disegno vero con il mouse, strumento bloccato e no, sul piano disegnato davvero (pixel);
B. le altre strade (incolla, duplica, serie, gruppo con foglie su livelli nascosti, contorno da tagliare);
C. niente cambia quando il livello è visibile; gli altri livelli nascosti restano nascosti; annulla e ripeti;
F. guasto voluto: senza la correzione la forma sparisce (A lo vede).
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QImage, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from freelasercut.core.document import EllipseShape, GroupShape, RectShape  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui.editor import Editor  # noqa: E402

mw.apply_look(app)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def spin(s=0.25):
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


def foto():
    img = vp.grab().toImage().convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(bytes(img.constBits()), np.uint8).reshape(
        img.height(), img.bytesPerLine() // 4, 4)[:, :img.width(), :3].astype(int)


def vista(x, y):
    q = cv.to_view(QPointF(x, y))
    return QPoint(int(q.x()), int(q.y()))


def disegna(x0, y0, x1, y1):
    a, b = vista(x0, y0), vista(x1, y1)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
    spin(0.04)
    for i in range(1, 6):
        QTest.mouseMove(vp, QPoint(a.x() + (b.x() - a.x()) * i // 5, a.y() + (b.y() - a.y()) * i // 5))
        spin(0.02)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
    spin(0.3)


def pixel(x0, y0, x1, y1, vuoto):
    """Quanti pixel diversi dal piano vuoto nella zona della forma."""
    a = foto()
    k = vp.devicePixelRatioF()
    p0, p1 = vista(x0, y0), vista(x1, y1)
    xa, xb = sorted((int(p0.x() * k), int(p1.x() * k)))
    ya, yb = sorted((int(p0.y() * k), int(p1.y() * k)))
    d = np.abs(a - vuoto).sum(axis=2) > 40
    return int(d[max(ya - 3, 0):yb + 4, max(xa - 3, 0):xb + 4].sum())


def pulisci():
    ed.select_all()
    if ed.selection:
        ed.delete()
    spin(0.1)
    messaggi.clear()


def nascondi(*livelli):
    for k in livelli:
        ed.doc.layer(k).show = False
    ed.changed.emit()
    spin(0.1)


vuoto = foto()
LIV = ed.current_layer

# ------------------------------------------------------------------ A
print("A. Disegno con il mouse su un livello nascosto")
for modo in ("bloccato", "normale"):
    pulisci()
    nascondi(LIV)
    if modo == "bloccato":
        cv.lock_tool("rect")
    else:
        cv.set_tool("rect")
    spin(0.1)
    disegna(60, 60, 110, 100)
    primo = pixel(60, 60, 110, 100, vuoto)
    if modo != "bloccato":
        cv.set_tool("ellipse")
        spin(0.1)
    disegna(160, 60, 210, 100)
    dopo = pixel(60, 60, 110, 100, vuoto)
    secondo = pixel(160, 60, 210, 100, vuoto)
    if modo != "bloccato":
        cv.set_tool("rect")
        spin(0.1)
    disegna(60, 140, 110, 180)
    terzo = (pixel(60, 60, 110, 100, vuoto), pixel(160, 60, 210, 100, vuoto), pixel(60, 140, 110, 180, vuoto))
    check(f"A {modo}: la prima forma resta sul piano dopo la seconda e la terza (pixel {primo} → {dopo} → {terzo[0]})",
          len(ed.doc.shapes) == 3 and primo > 200 and dopo > 200 and min(terzo) > 200, (primo, dopo, secondo, terzo))
    check(f"A {modo}: il livello è tornato visibile e la barra di stato lo dice una volta sola",
          ed.doc.layer(LIV).show and len(messaggi) == 1 and f"C{LIV:02d}" in messaggi[0] and "nascosto" in messaggi[0],
          messaggi)
    cv.set_tool("select")
    spin(0.1)
    ed.select([])
    spin(0.2)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, vista(60, 80))
    spin(0.2)
    check(f"A {modo}: e con un clic sul bordo la prima forma si ritrova", len(ed.selection) == 1
          and ed.selection[0] is ed.doc.shapes[0], [type(s).__name__ for s in ed.selection])

# ------------------------------------------------------------------ B
print("B. Le altre strade")


def forma(x, y, liv):
    s = RectShape(20, 10)
    s.layer = liv
    s.apply(QTransform.fromTranslate(x, y))
    return s


pulisci()
ed.add([forma(40, 40, LIV)])
ed.select_all()
ed.copy()
nascondi(LIV)
ed.select_all()
messaggi.clear()
n0 = len(ed.doc.shapes)
ed.duplicate()
# 0.23.12 (N10b): le forme di un livello nascosto non si selezionano più, quindi non c'è niente da duplicare
check("B1 livello nascosto: «Seleziona tutto» non prende niente e Duplica non fa niente", ed.selection == []
      and len(ed.doc.shapes) == n0 and not ed.doc.layer(LIV).show)
messaggi.clear()
ed.paste()
check("B2 incolla su un livello nascosto: il livello torna visibile", ed.doc.layer(LIV).show and len(messaggi) == 1)
pulisci()
a, b = forma(40, 40, 5), EllipseShape(15, 15)
b.layer = 7
g = GroupShape([a, b]) if True else None
nascondi(5, 7, 9)
messaggi.clear()
ed.add([g])
check("B3 gruppo con forme su due livelli nascosti: tornano visibili tutti e due, in un messaggio solo; un terzo "
      "livello nascosto che non c'entra resta nascosto", ed.doc.layer(5).show and ed.doc.layer(7).show
      and not ed.doc.layer(9).show and len(messaggi) == 1 and "C05" in messaggi[0] and "C07" in messaggi[0], messaggi)
pulisci()
ed.doc.layer(LIV).name = "Taglio"
nascondi(LIV)
ed.add([forma(40, 40, LIV)])
check("B4 il messaggio dice anche il nome del livello, se ne ha uno", messaggi and "«Taglio»" in messaggi[-1], messaggi)
ed.doc.layer(LIV).name = ""

# ------------------------------------------------------------------ C
print("C. Che cosa non cambia; annulla e ripeti")
pulisci()
ed.doc.layer(LIV).show = True
nascondi(9)
messaggi.clear()
ed.add([forma(40, 40, LIV)])
check("C1 livello visibile: nessun messaggio, e un altro livello nascosto resta nascosto",
      not messaggi and ed.doc.layer(LIV).show and not ed.doc.layer(9).show, messaggi)
pulisci()
nascondi(LIV)
n0 = len(ed.doc.shapes)
ed.add([forma(40, 40, LIV)])
visto = ed.doc.layer(LIV).show
ed.undo()
tolta = len(ed.doc.shapes) == n0 and not ed.doc.layer(LIV).show
ed.redo()
check("C2 Annulla toglie la forma e rimette il livello nascosto; Ripeti la rimette e lo mostra di nuovo",
      visto and tolta and len(ed.doc.shapes) == n0 + 1 and ed.doc.layer(LIV).show)
e2 = Editor(type(ed.doc)())
check("C3 un progetto senza livelli nascosti: aggiungere non tocca i livelli",
      (lambda prima: (e2.add([forma(1, 1, 3)]), {k: c.show for k, c in e2.doc.layers.items() if k in prima} == prima)[1])(
          {k: c.show for k, c in e2.doc.layers.items()}))

# ------------------------------------------------------------------ F
print("F. Guasto voluto")
pulisci()
ed.doc.layer(LIV).show = True
vero = Editor._show_layers_of
Editor._show_layers_of = lambda self, shapes: []  # guasto: come prima della correzione
nascondi(LIV)
cv.lock_tool("rect")
spin(0.1)
disegna(60, 60, 110, 100)
disegna(160, 60, 210, 100)
sparita = pixel(60, 60, 110, 100, vuoto)
cv.set_tool("select")
ed.select([])
spin(0.2)
QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, vista(60, 80))
spin(0.2)
Editor._show_layers_of = vero
check("F1 guasto: senza la correzione la prima forma sparisce dal piano (0 pixel) e un clic non la ritrova: "
      "le prove A lo vedono", sparita == 0 and not ed.selection and len(ed.doc.shapes) == 2, (sparita, len(ed.selection)))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
