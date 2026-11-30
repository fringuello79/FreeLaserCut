# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10, tre richieste del 30/11/2026.

A. Rotella (Francesco): scorrendo la scheda Laser il mouse finiva sopra «Partenza» e la rotella cambiava la voce senza
   che lui se ne accorgesse. Ora i menu a scelta e le caselle con le frecce si cambiano con la rotella solo se ci hai
   cliccato dentro; altrimenti la rotella fa scorrere il pannello che li contiene (ui/rotella.py).
B. Incolla (Valerio): un'immagine copiata nel browser («Copia immagine») si incolla sul piano con Ctrl+V, come
   trascinare lo stesso file; anche un SVG copiato da un programma di disegno e i file copiati in una cartella. Le
   forme copiate in FreeLaserCut hanno la precedenza (ui/incolla.py).
C. Misura (un utente, via Ale): con lo strumento Misura, passando sopra un lato di una forma (il lato di una
   linguetta) se ne legge subito la lunghezza; il lato si colora (core/lati.py, ui/tools.py MeasureTool).
F. Guasti messi apposta: le prove li devono vedere.
Uso: python tests/test_v2310_rotella_incolla.py [classica|banco]
"""
import glob
import os
import sys
import tempfile
import time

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

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QPushButton, QScrollArea, QSpinBox,  # noqa: E402
                               QVBoxLayout, QWidget)

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import ops  # noqa: E402
from freelasercut.core.document import ImageShape, RectShape  # noqa: E402
from freelasercut.ui import incolla, main_window as mw, rotella  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def rotola(w, scatti=-1):
    """Un colpo di rotella (giù) sopra il centro di w."""
    c = QPointF(w.width() / 2, w.height() / 2)
    ev = QWheelEvent(c, QPointF(w.mapToGlobal(c.toPoint())), QPoint(0, 0), QPoint(0, 120 * scatti),
                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(w, ev)
    spin(0.03)


def pannello_lungo():
    """Una finestrella con un pannello che scorre: in mezzo un menu a scelta, una casella con le frecce e un menu a
    scelta modificabile, come nella scheda Laser."""
    d = QDialog()
    sa = QScrollArea(d)
    sa.setWidgetResizable(True)
    dentro = QWidget()
    v = QVBoxLayout(dentro)
    v.addSpacing(600)
    cb = QComboBox()
    cb.addItems(["Coordinate assolute", "Posizione attuale della testa", "Origine utente"])
    sp = QSpinBox()
    sp.setRange(0, 100)
    sp.setValue(50)
    ed = QComboBox()
    ed.setEditable(True)
    ed.addItems(["uno", "due", "tre"])
    for x in (cb, sp, ed):
        v.addWidget(x)
    v.addSpacing(600)
    sa.setWidget(dentro)
    lay = QVBoxLayout(d)
    lay.addWidget(sa)
    d.resize(300, 300)
    d.show()
    spin(0.2)
    sa.ensureWidgetVisible(cb)
    spin(0.1)
    return d, sa, cb, sp, ed


def avvia():
    w = mw.MainWindow()
    w.resize(1400, 900)
    w.show()
    spin(0.5)
    return w


# ------------------------------------------------------------------ A. rotella
print("A. Rotella sui menu a scelta e sulle caselle con le frecce")
w = avvia()
sf = w.laser.start_from
check("A1 «Partenza» non prende più il fuoco con la rotella (solo con clic o Tab)",
      sf.focusPolicy() == Qt.FocusPolicy.StrongFocus)
d, sa, cb, sp, ed = pannello_lungo()
sb = sa.verticalScrollBar()
v0, i0 = sb.value(), cb.currentIndex()
rotola(cb)
check("A2 menu a scelta non cliccato: la rotella non cambia la voce", cb.currentIndex() == i0, cb.currentIndex())
check("A3 …e fa scorrere il pannello che lo contiene", sb.value() > v0, (v0, sb.value()))
v1 = sb.value()
rotola(sp)
check("A4 casella con le frecce non cliccata: il numero resta, il pannello scorre", sp.value() == 50 and sb.value() > v1,
      (sp.value(), v1, sb.value()))
rotola(ed.lineEdit())
check("A5 menu a scelta modificabile, rotella sulla sua casella di testo: la voce resta", ed.currentIndex() == 0,
      ed.currentIndex())
sa.ensureWidgetVisible(cb)
spin(0.05)
cb.setFocus()
spin(0.05)
rotola(cb)
check("A6 dopo averci cliccato dentro la rotella lo cambia come prima", cb.currentIndex() == i0 + 1, cb.currentIndex())
sp.setFocus()
spin(0.05)
rotola(sp, 1)
check("A7 anche la casella con le frecce, se cliccata", sp.value() == 51, sp.value())
d.close()
# il pannello vero della scheda Laser
sf.setCurrentIndex(0)
w.setFocus()
spin(0.05)
area = rotella._area(sf)
i0 = sf.currentIndex()
rotola(sf)
check("A8 nella finestra vera: rotella sopra «Partenza» non cliccata, la scelta resta quella",
      sf.currentIndex() == i0 and area is not None, (sf.currentIndex(), area))
# una finestra aperta dopo (non fa parte della finestra principale)
d2 = QDialog()
l2 = QVBoxLayout(d2)
b2 = QPushButton("OK")
c2 = QComboBox()
c2.addItems(["a", "b"])
l2.addWidget(b2)
l2.addWidget(c2)
d2.show()
spin(0.1)
b2.setFocus()  # (un menu a scelta che ha il fuoco, perché è il primo della finestra, si cambia: è evidenziato)
spin(0.05)
rotola(c2)
check("A9 vale anche nelle finestre che si aprono dopo, e senza pannello che scorre non succede niente",
      c2.currentIndex() == 0 and c2.focusPolicy() == Qt.FocusPolicy.StrongFocus)
d2.close()
check("A10 il filtro è uno solo anche aprendo un'altra finestra", rotella.installa() is rotella.installa())

# ------------------------------------------------------------------ B. incolla
print("B. Incolla da fuori")
cbd = QGuiApplication.clipboard()
doc = w.editor.doc


def immagini():
    return [leaf for s in doc.all_shapes() for leaf, _ in s.leaves() if isinstance(leaf, ImageShape)]


def svuota():
    for s in list(doc.shapes):
        w.editor.selection = [s]
        w.editor.delete()
    spin(0.05)


def tmp_incolla():
    return glob.glob(os.path.join(tempfile.gettempdir(), "flc-incolla-*"))


prima_tmp = set(tmp_incolla())
img = QImage(300, 200, QImage.Format.Format_ARGB32)
img.fill(QColor(200, 30, 30, 255))
cbd.setImage(img)
spin(0.05)
w.canvas.cursor_bed = QPointF(120, 90)
n0 = len(doc.shapes)
w.acts["paste"].trigger()
spin(0.2)
ims = immagini()
check("B1 un'immagine copiata (come «Copia immagine» nel browser): Ctrl+V la mette sul piano come foto",
      len(doc.shapes) == n0 + 1 and len(ims) == 1, (len(doc.shapes), len(ims)))
if ims:
    s = doc.shapes[-1]
    b = ops.union_bounds([s])
    check("B2 stesse misure di un file scaricato senza risoluzione: 300 × 200 punti = 30 × 20 mm",
          abs(b.width() - 30) < 0.01 and abs(b.height() - 20) < 0.01, (b.width(), b.height()))
    check("B3 nel punto del piano dove sta il mouse", abs(b.center().x() - 120) < 0.01 and abs(b.center().y() - 90) < 0.01,
          (b.center().x(), b.center().y()))
    check("B4 il livello diventa un livello per le foto", doc.layer(ims[0].layer).mode == "image")
    check("B5 il progetto vuoto prende il nome «Immagine incollata»", doc.name == "Immagine incollata", doc.name)
check("B6 la cartella provvisoria è stata tolta", set(tmp_incolla()) == prima_tmp)
w.editor.undo()
spin(0.1)
check("B7 Annulla la toglie", len(doc.shapes) == n0 and not immagini())
# immagine trasparente
tr_img = QImage(100, 100, QImage.Format.Format_ARGB32)
tr_img.fill(QColor(0, 0, 0, 0))
cbd.setImage(tr_img)
w.acts["paste"].trigger()
spin(0.2)
ims = immagini()
check("B8 un'immagine con lo sfondo trasparente resta trasparente (la parte trasparente non si incide)",
      len(ims) == 1 and doc.images[ims[0].image_ids()[0]].mode == "RGBA" if ims else False)
svuota()
# forme copiate in FreeLaserCut: precedenza
r = RectShape(10, 10, 20, 20)
w.editor.add([r], "prova")
w.editor.selection = [r]
w.editor.copy()
spin(0.05)
n1 = len(doc.shapes)
w.acts["paste"].trigger()
spin(0.1)
check("B9 forme copiate in FreeLaserCut: Ctrl+V incolla le forme, come prima",
      len(doc.shapes) == n1 + 1 and not immagini() and incolla.cosa_ce() == "forme")
cbd.setImage(img)
spin(0.05)
w.acts["paste"].trigger()
spin(0.2)
check("B10 se dopo hai copiato un'immagine fuori, vince l'ultima cosa copiata: l'immagine", len(immagini()) == 1)
svuota()
# SVG da un programma di disegno
md = QMimeData()
md.setData("image/svg+xml", b'<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="10mm" viewBox="0 0 40 10">'
                            b'<rect x="0" y="0" width="40" height="10" fill="none" stroke="black"/></svg>')
cbd.setMimeData(md)
spin(0.05)
w.acts["paste"].trigger()
spin(0.2)
b = ops.union_bounds(doc.shapes) if doc.shapes else None
check("B11 un disegno SVG copiato si incolla come disegno (40 × 10 mm), non come foto",
      b is not None and not immagini() and abs(b.width() - 40) < 0.2 and abs(b.height() - 10) < 0.2,
      (b.width(), b.height()) if b else None)
svuota()
# file copiati in una cartella
cart = tempfile.mkdtemp()
fp = os.path.join(cart, "logo.png")
img.save(fp, "PNG")
fprog = os.path.join(cart, "progetto.flcut")
with open(fprog, "w") as f:
    f.write("{}")
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(fp)])
cbd.setMimeData(md)
spin(0.05)
w.acts["paste"].trigger()
spin(0.2)
check("B12 un file d'immagine copiato nella cartella si importa", len(immagini()) == 1)
svuota()
nome0 = doc.name
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(fprog)])
cbd.setMimeData(md)
spin(0.05)
w.acts["paste"].trigger()
spin(0.2)
check("B13 un progetto copiato nella cartella non si apre con Incolla (non cambia il progetto aperto)",
      doc is w.editor.doc and doc.name == nome0 and incolla.cosa_ce() is None)
# testo: niente da fuori
cbd.setText("https://esempio.invalid/foto.jpg")
spin(0.05)
n2 = len(doc.shapes)
w.acts["paste"].trigger()
spin(0.1)
check("B14 un indirizzo copiato non scarica niente da Internet", incolla.cosa_ce() is None and not immagini())
# immagine enorme: rifiutata con un messaggio
big = QImage(incolla.MAX_LATO + 1, 1, QImage.Format.Format_RGB32)
big.fill(QColor(255, 255, 255))
cbd.setImage(big)
spin(0.05)
n3 = len(doc.shapes)
w.acts["paste"].trigger()
spin(0.2)
check("B15 un'immagine assurda (più di 20 000 punti di lato) non si incolla e lo dice",
      len(doc.shapes) == n3 and "non c'è un'immagine" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
cbd.setImage(img)
spin(0.05)
w.acts["paste_in_place"].trigger()
spin(0.2)
b = ops.union_bounds([doc.shapes[-1]])
check("B16 «Incolla sul posto» con un'immagine: al centro del piano",
      abs(b.center().x() - w.profile.bed_x / 2) < 0.01 and abs(b.center().y() - w.profile.bed_y / 2) < 0.01)
svuota()

# ------------------------------------------------------------------ C. misura del lato
print("C. Misura: lunghezza del lato sotto il mouse")
from PySide6.QtCore import QEvent, QRectF  # noqa: E402
from PySide6.QtGui import QMouseEvent, QPainterPath  # noqa: E402

from freelasercut.core import lati  # noqa: E402
from freelasercut.core.document import EllipseShape, GroupShape  # noqa: E402


def lunghezze(path):
    return [(round(x.lunghezza(), 2), x.dritto, x.chiuso) for x in lati.lati(path)]


pr = QPainterPath()
pr.addRect(QRectF(0, 0, 30, 10))
check("C1 rettangolo 30 × 10: quattro lati dritti, 30, 10, 30, 10", lunghezze(pr) == [(30.0, True, False),
      (10.0, True, False)] * 2, lunghezze(pr))
pc = QPainterPath()
pc.addEllipse(QRectF(0, 0, 20, 20))
lc = lati.lati(pc)
check("C2 cerchio di 20 mm: un lato solo, la circonferenza (62,83 mm)", len(lc) == 1 and lc[0].chiuso
      and abs(lc[0].lunghezza() - 62.832) < 0.01, lunghezze(pc))
pa = QPainterPath()
pa.addRoundedRect(QRectF(0, 0, 40, 20), 5, 5)
la = lunghezze(pa)
check("C3 rettangolo con gli angoli arrotondati: il lato dritto (30 mm) è separato dall'arco dell'angolo (7,85 mm)",
      (30.0, True, False) in la and (10.0, True, False) in la and (7.85, False, False) in la, la)
pl = QPainterPath()  # un bordo con una linguetta: 10 dritto, su 8, in cima 5, giù 8, 15 dritto
pl.moveTo(0, 0)
pl.lineTo(5, 0)
pl.lineTo(10, 0)  # lo stesso lato spezzato in due segmenti in fila
for x, y in ((10, 8), (15, 8), (15, 0), (30, 0)):
    pl.lineTo(x, y)
v = lati.lato_vicino([pl], 12.5, 8.2, 0.5)
check("C4 linguetta: passando sopra la cima si legge 5 mm", v is not None and abs(v.lunghezza() - 5) < 1e-6,
      v.lunghezza() if v else None)
v = lati.lato_vicino([pl], 3, 0.1, 0.5)
check("C5 un lato spezzato in due segmenti sulla stessa retta conta come un lato solo (10 mm)",
      v is not None and abs(v.lunghezza() - 10) < 1e-6, v.lunghezza() if v else None)
check("C6 lontano da tutti i lati: niente", lati.lato_vicino([pl], 20, 5, 0.5) is None)
# nella finestra vera, con lo strumento Misura
svuota()
rr = RectShape(30, 10)
w.editor.add([rr], "prova")
spin(0.05)
cv = w.canvas
cv.set_tool("measure")
spin(0.05)
t = cv.tool
bb = rr.bounds()
messaggi = []
cv.status.connect(messaggi.append)


def muovi(x, y):
    ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(0, 0), QPointF(0, 0), Qt.MouseButton.NoButton,
                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    t.move(ev, QPointF(x, y))


muovi(bb.center().x(), bb.top() + cv.px(2))
check("C7 sopra il lato lungo del rettangolo: lato di 30 mm, scritto anche in basso",
      t.hover is not None and abs(t.hover.lunghezza() - 30) < 0.01 and messaggi and "lato 30.00 mm" in messaggi[-1],
      (t.hover.lunghezza() if t.hover else None, messaggi[-1:] if messaggi else None))
muovi(bb.left() + cv.px(1), bb.center().y())
check("C8 sopra il lato corto: 10 mm", t.hover is not None and abs(t.hover.lunghezza() - 10) < 0.01)
muovi(bb.center().x(), bb.center().y())
check("C9 in mezzo alla forma, lontano dai lati: niente lato evidenziato", t.hover is None)
svuota()
ee = EllipseShape(20, 20)
w.editor.add([ee], "prova")
spin(0.05)
be = ee.bounds()
muovi(be.center().x(), be.top() + cv.px(1))
check("C10 sopra un cerchio: la circonferenza", t.hover is not None and t.hover.chiuso
      and "circonferenza 62.83 mm" in t.testo_lato(t.hover), t.testo_lato(t.hover) if t.hover else None)
muovi(be.center().x(), be.top() + cv.px(1))
cv.set_tool("select")
spin(0.05)
check("C11 cambiando strumento il lato evidenziato non resta", cv.tools["measure"].hover is None)
svuota()

# ------------------------------------------------------------------ F. guasti
print("F. Guasti messi apposta")
rotella.togli()
d, sa, cb, sp, ed = pannello_lungo()
i0 = cb.currentIndex()
rotola(cb)
check("F1 senza il filtro la rotella cambierebbe la voce: le prove A2–A5 lo vedrebbero", cb.currentIndex() != i0)
d.close()
rotella.installa()
vera = incolla.incolla
incolla.incolla = lambda win, in_place=False: win.editor.paste(at=win.canvas.cursor_bed, in_place=in_place)
cbd.setImage(img)
spin(0.05)
w.acts["paste"].trigger()
spin(0.2)
check("F2 con l'Incolla di prima l'immagine non arriverebbe: la prova B1 lo vedrebbe", not immagini())
incolla.incolla = vera
vero_png = incolla._immagine_png


def png_96dpi(md, dest):
    im = md.imageData()
    im = im if isinstance(im, QImage) else QImage(im)
    return im.save(dest, "PNG")  # Qt scrive 96 punti per pollice


incolla._immagine_png = png_96dpi
w.acts["paste"].trigger()
spin(0.2)
b = ops.union_bounds([doc.shapes[-1]]) if doc.shapes else None
check("F3 tenendo la risoluzione di Qt (96 dpi) le misure sarebbero diverse: la prova B2 lo vedrebbe",
      b is not None and abs(b.width() - 30) > 1, b.width() if b else None)
incolla._immagine_png = vero_png
svuota()

vero_ang = lati.ANGOLO
lati.ANGOLO = 200.0  # guasto: nessuno spigolo
check("F4 senza spigoli il rettangolo sarebbe un lato solo: la prova C1 lo vedrebbe", len(lati.lati(pr)) == 1)
lati.ANGOLO = vero_ang

w.editor.dirty = False
w.close()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
