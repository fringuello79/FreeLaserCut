# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: strumento Linea, guida con Maiusc e aggancio ai bordi (due richieste di un utente, 9/12/2026).

1. Tenendo Maiusc la linea andava già a passi di 45°, ma non si vedeva niente che lo dicesse. Ora una guida tratteggiata
   passa dal nodo di partenza nella direzione tenuta, con l'angolo scritto accanto al mouse. Il punto dove va il nodo è
   lo stesso di prima (stesso conto): la guida si aggiunge e basta.
2. I nodi della linea si attaccavano solo a nodi, angoli, centri e metà. Ora, se nessuno di quelli è vicino, si
   attaccano al bordo delle forme (punto più vicino, oppure «a squadra» dall'ultimo nodo), come la Misura dalla 0.23.11.
   Mai alle foto. Con Maiusc la linea si ferma dove la guida incontra il bordo, senza perdere l'angolo.

Il dato: punti sul piano in millimetri. Strade che lo cambiano: movimento del mouse, clic, Maiusc e Alt (anche premuti
a mouse fermo), aggancio agli oggetti, griglia. Invarianti: il nodo va dove lo mostra l'anteprima; con Alt nessun
aggancio; lontano dalle forme tutto come nella 0.23.14 (confronto numerico con il conto di prima).

A. Il calcolo dell'incrocio fra guida e bordo.   G. La guida con Maiusc.   B. L'aggancio ai bordi.
N. Niente di rotto: confronto con il comportamento di prima, Misura, tempi.   F. Guasti messi apposta.
Uso: python tests/test_v2315_linea_guide_bordi.py [classica|banco]
"""
import math
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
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

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent, QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import lati  # noqa: E402
from freelasercut.core.document import EllipseShape, GroupShape, ImageShape, PathShape, RectShape  # noqa: E402
from freelasercut.ui import help_texts, main_window as mw, tools  # noqa: E402
from _uscita import esci  # noqa: E402

results = []
NO = Qt.KeyboardModifier.NoModifier
MAIUSC = Qt.KeyboardModifier.ShiftModifier
ALT = Qt.KeyboardModifier.AltModifier


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def vicino(p, q, tol=1e-6):
    if p is None or q is None:
        return False
    p = (p.x(), p.y()) if isinstance(p, QPointF) else p
    q = (q.x(), q.y()) if isinstance(q, QPointF) else q
    return math.hypot(p[0] - q[0], p[1] - q[1]) <= tol


def rett(x0, y0, x1, y1):
    pa = QPainterPath()
    pa.moveTo(x0, y0)
    for x, y in ((x1, y0), (x1, y1), (x0, y1), (x0, y0)):
        pa.lineTo(x, y)
    return pa


# ------------------------------------------------------------------ A. il calcolo
print("A. Incrocio fra la guida e un bordo")
pr = rett(50, 20, 90, 50)
check("A1 guida orizzontale contro un lato verticale: il punto esatto del lato",
      vicino(lati.incrocio_con_retta([pr], 10, 30, 1, 0, 50.4, 30.3, 1.0), (50, 30)))
check("A2 guida a 45° contro un lato verticale: sul lato e sulla guida",
      vicino(lati.incrocio_con_retta([pr], 20, 0, 1, 1, 49.7, 30.2, 1.0), (50, 30)))
check("A3 guida parallela al lato: nessun punto (non ce n'è uno solo)",
      lati.incrocio_con_retta([pr], 10, 20, 1, 0, 60, 20.2, 1.0) is None)
check("A4 l'incrocio cade oltre la fine del lato: nessun punto",
      lati.incrocio_con_retta([pr], 10, 60, 1, 0, 50.2, 59.5, 1.0) is None)
check("A5 lontano dal mouse più della tolleranza: nessun punto",
      lati.incrocio_con_retta([pr], 10, 30, 1, 0, 47.0, 30, 1.0) is None)
check("A6 direzione nulla o nessun contorno: None, senza errori",
      lati.incrocio_con_retta([pr], 10, 30, 0, 0, 50, 30, 1.0) is None
      and lati.incrocio_con_retta([], 10, 30, 1, 0, 50, 30, 1.0) is None)
cerchio = QPainterPath()
cerchio.addEllipse(QPointF(0, 0), 20, 20)
peggio, trovati = 0.0, 0
for k in range(8):  # le otto direzioni, da un punto dentro il cerchio: l'incrocio vero è a 20 mm dal centro
    ang = k * math.pi / 4
    ax, ay = 3.0, -2.0
    ux, uy = math.cos(ang), math.sin(ang)
    b_ = ax * ux + ay * uy
    tt = -b_ + math.sqrt(b_ * b_ - (ax * ax + ay * ay - 400.0))
    vero = (ax + tt * ux, ay + tt * uy)
    f = lati.incrocio_con_retta([cerchio], ax, ay, ux, uy, vero[0] + 0.2, vero[1] - 0.15, 0.6)
    if f is not None:
        trovati += 1
        peggio = max(peggio, math.hypot(f[0] - vero[0], f[1] - vero[1]),
                     abs((f[0] - ax) * uy - (f[1] - ay) * ux))  # distanza dalla guida
check("A7 su un cerchio, nelle otto direzioni: il punto è sul cerchio (entro 3 centesimi) e sulla guida",
      trovati == 8 and peggio < 0.03, (trovati, round(peggio, 5)))

# ------------------------------------------------------------------ finestra
w = mw.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
doc = w.editor.doc
cv = w.canvas


def svuota():
    for s in list(doc.shapes):
        w.editor.selection = [s]
        w.editor.delete()
    spin(0.05)


def evento(tipo, mod=NO, bottone=None, vista=None):
    btn = bottone if bottone is not None else (
        Qt.MouseButton.LeftButton if tipo != QEvent.Type.MouseMove else Qt.MouseButton.NoButton)
    v = vista if vista is not None else QPointF(-500, -500)
    return QMouseEvent(tipo, v, v, btn, Qt.MouseButton.NoButton, mod)


def linea():
    cv.set_tool("select")
    cv.set_tool("line")
    spin(0.03)
    return cv.tool


def muovi(x, y, mod=NO):
    cv.tool.move(evento(QEvent.Type.MouseMove, mod), QPointF(x, y))


def clic(x, y, mod=NO):
    cv.tool.press(evento(QEvent.Type.MouseButtonPress, mod), QPointF(x, y))
    cv.tool.release(evento(QEvent.Type.MouseButtonRelease, mod), QPointF(x, y))


def etichetta():
    return cv.snap_hint[1] if cv.snap_hint is not None else None


def prima(nodi, p, shift, alt):
    """Il conto della 0.23.14, riscritto qui: aggancio di sempre (salvo Alt), poi passi di 45° dall'ultimo nodo."""
    q = p if alt else cv.snap(p)
    if not shift or not nodi:
        return q
    a = nodi[-1]
    dx, dy = q.x() - a.x, q.y() - a.y
    ang = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
    L = math.hypot(dx, dy)
    return QPointF(a.x + L * math.cos(ang), a.y + L * math.sin(ang))


def tasto_maiusc(giu):
    ev = QKeyEvent(QEvent.Type.KeyPress if giu else QEvent.Type.KeyRelease, Qt.Key.Key_Shift, MAIUSC if giu else NO)
    (cv.keyPressEvent if giu else cv.keyReleaseEvent)(ev)


# ------------------------------------------------------------------ G. la guida con Maiusc
print("G. Guida con Maiusc")
svuota()
cv.snap_objects = True
cv.snap_grid = False
t = linea()
muovi(40, 40, MAIUSC)
check("G1 prima del primo nodo, anche con Maiusc: nessuna guida, il punto è quello del mouse",
      t.guida is None and vicino(t.cursor_pt, (40, 40)), (t.guida, t.cursor_pt))
clic(40, 40)
muovi(70, 43)
check("G2 senza Maiusc: nessuna guida, la linea segue il mouse", t.guida is None and vicino(t.cursor_pt, (70, 43))
      and t.guida_vista(cv.bed_to_view_tf()) is None, (t.guida, t.cursor_pt))
male = []
for k in range(8):
    ang = k * math.pi / 4
    for sposta in (-0.3, 0.0, 0.3):  # un po' prima e un po' dopo la direzione esatta (±17°: resta la stessa)
        mx, my = 40 + 37 * math.cos(ang + sposta), 40 + 37 * math.sin(ang + sposta)
        muovi(mx, my, MAIUSC)
        g = t.guida
        ok = (g is not None and vicino((g[0], g[1]), (40, 40))
              and abs(math.remainder(g[2] - ang, 2 * math.pi)) < 1e-9
              and vicino(t.cursor_pt, (40 + 37 * math.cos(ang), 40 + 37 * math.sin(ang)), 1e-6))
        if not ok:
            male.append((k, sposta, g, t.cursor_pt))
check("G3 con Maiusc, nelle otto direzioni: la guida parte dal nodo, ha l'angolo a passi di 45° e il punto resta "
      "alla stessa distanza dal nodo (37 mm), come prima", not male, male[:2])


def tf_vista():
    """Piano -> pixel della vista (la stessa che il piano passa agli strumenti quando disegna)."""
    return cv.bed_to_view_tf()


muovi(77, 40.5, MAIUSC)
gv = t.guida_vista(tf_vista())
nodo_v = tf_vista().map(QPointF(40, 40))
vp = cv.viewport().rect()
ok_retta = gv is not None and all(
    abs((p.x() - nodo_v.x()) * (gv[1].y() - gv[0].y()) - (p.y() - nodo_v.y()) * (gv[1].x() - gv[0].x())) < 1e-3
    for p in (gv[0], gv[1]))
fuori = gv is not None and not vp.contains(gv[0].toPoint()) and not vp.contains(gv[1].toPoint())
check("G4 la guida disegnata passa dal nodo, va oltre i bordi della vista nei due versi e dice l'angolo (0°)",
      ok_retta and fuori and gv[2] == "0°", gv)
muovi(40.2, 77, MAIUSC)
gv2 = t.guida_vista(tf_vista())
muovi(13, 13.4, MAIUSC)
gv3 = t.guida_vista(tf_vista())
check("G5 l'angolo scritto è quello della barra di stato: 90° lungo Y che cresce, −135° nella diagonale opposta",
      gv2 is not None and gv2[2] == "90°" and gv3 is not None and gv3[2] == "-135°", (gv2 and gv2[2], gv3 and gv3[2]))

# Maiusc premuto e lasciato a mouse fermo
muovi(70, 43)
p0 = QPointF(t.cursor_pt)
tasto_maiusc(True)
g_giu, p_giu = t.guida, QPointF(t.cursor_pt)
tasto_maiusc(False)
check("G6 Maiusc premuto a mouse fermo: guida e anteprima cambiano subito; lasciandolo tornano com'erano",
      g_giu is not None and vicino(p_giu, (40 + math.hypot(30, 3), 40)) and t.guida is None
      and vicino(t.cursor_pt, p0), (g_giu, p_giu, t.cursor_pt))

# la guida si vede davvero: confronto dei pixel lontano dal mouse, lungo la direzione
def foto():
    cv.viewport().update()
    spin(0.08)
    return cv.viewport().grab().toImage().convertToFormat(QImage.Format.Format_RGB32)


muovi(70, 43)
senza = foto()
muovi(70, 43, MAIUSC)
con = foto()
diversi_lungo, diversi_altrove = 0, 0
for xmm in range(85, 140, 3):  # oltre il mouse (70), sulla retta y = 40
    v = cv.to_view(QPointF(xmm, 40.0))
    for dy_ in (-1, 0, 1):
        x_, y_ = int(round(v.x())), int(round(v.y())) + dy_
        if vp.contains(x_, y_) and senza.pixel(x_, y_) != con.pixel(x_, y_):
            diversi_lungo += 1
            break
    v2 = cv.to_view(QPointF(xmm, 62.0))  # lontano dalla retta: niente deve cambiare
    x2, y2 = int(round(v2.x())), int(round(v2.y()))
    if vp.contains(x2, y2) and senza.pixel(x2, y2) != con.pixel(x2, y2):
        diversi_altrove += 1
check("G7 nel disegno vero la guida tratteggiata si vede oltre il mouse, lungo la direzione, e solo lì",
      diversi_lungo >= 4 and diversi_altrove == 0, (diversi_lungo, diversi_altrove))

# il nodo va dove lo mostra l'anteprima; la guida riparte dal nodo nuovo
muovi(70, 43, MAIUSC)
ant = QPointF(t.cursor_pt)
clic(70, 43, MAIUSC)
check("G8 clic con Maiusc: il nodo va dove lo mostrava l'anteprima (stessa Y del primo nodo)",
      len(t.nodes) == 2 and vicino((t.nodes[1].x, t.nodes[1].y), ant) and abs(t.nodes[1].y - 40) < 1e-9,
      (t.nodes[-1].x, t.nodes[-1].y, ant))
muovi(t.nodes[1].x + 1.5, 75, MAIUSC)
check("G9 dopo il clic la guida parte dal nodo nuovo", t.guida is not None
      and vicino((t.guida[0], t.guida[1]), (t.nodes[1].x, t.nodes[1].y)) and abs(t.guida[2] - math.pi / 2) < 1e-9, t.guida)
bk = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backspace, NO)
t.key(bk)
check("G10 tolto l'ultimo nodo con Backspace la guida vecchia sparisce", t.guida is None and len(t.nodes) == 1)
muovi(60, 61, MAIUSC)
check("G11 e al primo movimento riparte dal nodo rimasto", t.guida is not None and vicino((t.guida[0], t.guida[1]), (40, 40)))

# trascinando per fare una curva: tutto come prima, nessuna guida
t.press(evento(QEvent.Type.MouseButtonPress, NO), QPointF(60, 60))
muovi(66, 63, MAIUSC)
nd = t.nodes[-1]
check("G12 trascinando la maniglia di una curva: nessuna guida, maniglie come prima",
      t.guida is None and nd.cout == (66.0, 63.0) and nd.cin == (54.0, 57.0) and nd.smooth, (t.guida, nd.cout, nd.cin))
t.release(evento(QEvent.Type.MouseButtonRelease, NO), QPointF(66, 63))
n_prima = len(doc.shapes)
muovi(80, 80, MAIUSC)
t.key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, NO))
spin(0.05)
check("G13 finita la linea: la forma c'è, la guida no", len(doc.shapes) == n_prima + 1 and t.guida is None)
t = linea()
clic(10, 10)
muovi(30, 11, MAIUSC)
cv.set_tool("select")
check("G14 cambiando strumento a metà: nessuna guida resta, nessun errore", t.guida is None and cv.tool.name == "select")
t = linea()
clic(10, 10)
muovi(10, 10, MAIUSC)
check("G15 mouse esattamente sul nodo con Maiusc: nessuna guida (non c'è direzione), nessun errore",
      t.guida is None and vicino(t.cursor_pt, (10, 10)))
cv.set_tool("select")

# ------------------------------------------------------------------ B. aggancio ai bordi
print("B. Aggancio ai bordi")
svuota()
r1 = RectShape(30, 10)
r2 = RectShape(20, 300)  # alto: angoli e metà del lato sinistro restano lontani
r2.apply(QTransform.fromTranslate(80, -200))
w.editor.add([r1, r2], "prova")
spin(0.05)
b1, b2 = r1.bounds(), r2.bounds()
t = linea()
x_lato = b1.left() + 0.23 * b1.width()
muovi(x_lato, b1.top() + cv.px(4))
check("B1 prima del primo nodo, vicino a un lato: rombo «sul bordo», proprio sul lato",
      etichetta() == "sul bordo" and vicino(t.cursor_pt, (x_lato, b1.top())), (etichetta(), t.cursor_pt))
clic(x_lato, b1.top() + cv.px(4))
check("B2 il clic mette il nodo esattamente sul bordo", len(t.nodes) == 1 and vicino((t.nodes[0].x, t.nodes[0].y), (x_lato, b1.top())),
      t.nodes and (t.nodes[0].x, t.nodes[0].y))
muovi(b1.left() + cv.px(3), b1.top() + cv.px(2))
e_ang = etichetta()
muovi(b1.center().x() + cv.px(2), b1.top() + cv.px(2))
e_meta = etichetta()
check("B3 vicino all'angolo vince l'angolo e vicino alla metà la metà (come prima)",
      e_ang in ("angolo", "nodo") and e_meta in ("metà", "nodo"), (e_ang, e_meta))
muovi(x_lato, b1.top() + cv.px(4), ALT)
check("B4 con Alt nessun aggancio: il punto è quello del mouse", etichetta() is None
      and vicino(t.cursor_pt, (x_lato, b1.top() + cv.px(4))), (etichetta(), t.cursor_pt))
cv.snap_objects = False
muovi(x_lato + 3, b1.bottom() - cv.px(4))
check("B5 con «Aggancia agli oggetti» spento: nessun aggancio al bordo", etichetta() is None
      and vicino(t.cursor_pt, (x_lato + 3, b1.bottom() - cv.px(4))), (etichetta(), t.cursor_pt))
cv.snap_objects = True
muovi(b1.center().x(), b1.center().y() + cv.px(40))
check("B6 lontano da tutto: nessun rombo, il punto è quello del mouse", etichetta() is None
      and vicino(t.cursor_pt, (b1.center().x(), b1.center().y() + cv.px(40))))
cv.set_tool("select")

# a squadra dall'ultimo nodo
t = linea()
clic(40, 5 + 37.3, ALT)  # nodo libero, lontano da tutto
ay = t.nodes[0].y
muovi(b2.left() + cv.px(3), ay + cv.px(5))
check("B7 dall'ultimo nodo verso un lato: «a squadra», la linea arriva ad angolo retto",
      etichetta() == "a squadra" and vicino(t.cursor_pt, (b2.left(), ay)), (etichetta(), t.cursor_pt))
muovi(b2.left() + cv.px(3), ay + cv.px(30))
check("B8 più in là lungo il lato: «sul bordo» sotto il mouse", etichetta() == "sul bordo"
      and vicino(t.cursor_pt, (b2.left(), ay + cv.px(30))), (etichetta(), t.cursor_pt))

# con Maiusc la linea si ferma dove la guida incontra il bordo
muovi(b2.left() + cv.px(5), ay + cv.px(6), MAIUSC)
check("B9 con Maiusc verso il lato: il punto è sul bordo E sulla guida orizzontale",
      etichetta() == "sul bordo" and vicino(t.cursor_pt, (b2.left(), ay)) and t.guida is not None
      and abs(t.guida[2]) < 1e-9, (etichetta(), t.cursor_pt, t.guida))
dx45 = b2.left() - 40
muovi(b2.left() - cv.px(4), ay + dx45 + cv.px(3), MAIUSC)
check("B10 con Maiusc a 45° verso il lato: sul bordo e sulla diagonale esatta",
      etichetta() == "sul bordo" and vicino(t.cursor_pt, (b2.left(), ay + dx45)), (etichetta(), t.cursor_pt))
clic(b2.left() - cv.px(4), ay + dx45 + cv.px(3), MAIUSC)
check("B11 il clic mette il nodo lì: Δx = Δy fino al millesimo di micron", len(t.nodes) == 2
      and abs((t.nodes[1].x - 40) - (t.nodes[1].y - ay)) < 1e-9 and abs(t.nodes[1].x - b2.left()) < 1e-9,
      (t.nodes[-1].x, t.nodes[-1].y))
t.key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, NO))
spin(0.05)
cv.set_tool("select")
t = linea()
clic(b2.left() - 15, ay + 60, ALT)
muovi(b2.left() - cv.px(4), ay + 110, MAIUSC)  # guida verticale, parallela al lato vicino
check("B12 guida parallela al lato vicino: nessun aggancio al bordo, il punto resta sulla guida",
      etichetta() is None and abs(t.cursor_pt.x() - (b2.left() - 15)) < 1e-9, (etichetta(), t.cursor_pt))
cv.set_tool("select")

# la linea finita: nodi esatti, un solo passo di Annulla
svuota()
r1 = RectShape(30, 10)
w.editor.add([r1], "prova")
spin(0.05)
b1 = r1.bounds()
n0 = len(doc.shapes)
t = linea()
clic(b1.left() + 7.3, b1.top() - cv.px(4))
clic(b1.left() + 7.3 + 5, b1.top() - 25, ALT)
t.key(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, NO))
spin(0.05)
nuova = [s for s in doc.shapes if isinstance(s, PathShape)]
p0_ = nuova[-1].path().elementAt(0) if nuova else None
check("B13 la linea finita parte esattamente dal bordo", len(doc.shapes) == n0 + 1 and p0_ is not None
      and abs(p0_.x - (b1.left() + 7.3)) < 1e-9 and abs(p0_.y - b1.top()) < 1e-9, p0_ and (p0_.x, p0_.y))
w.editor.undo()
spin(0.05)
resto = doc.shapes[0].bounds() if doc.shapes else None
check("B14 un solo Annulla toglie la linea e lascia il resto", len(doc.shapes) == n0
      and isinstance(doc.shapes[0], RectShape) and resto == b1, (len(doc.shapes), resto))

# foto, forme nascoste, gruppi, forme pesanti
svuota()
from PIL import Image  # noqa: E402

doc.images["prova_linea"] = Image.new("L", (80, 40), 128)
im = ImageShape("prova_linea", 40.0, 20.0)
im.apply(QTransform.fromTranslate(100, 100))
w.editor.add([im], "foto")
spin(0.05)
bi = im.bounds()
t = linea()
muovi(bi.left() + 0.23 * bi.width(), bi.top() + cv.px(3))
check("B15 lungo il bordo di una foto: nessun aggancio «sul bordo»", etichetta() != "sul bordo"
      and vicino(t.cursor_pt, (bi.left() + 0.23 * bi.width(), bi.top() + cv.px(3))), (etichetta(), t.cursor_pt))
clic(bi.left() - 20, bi.top() + 6.1, ALT)
muovi(bi.left() + cv.px(3), bi.top() + 6.1 + cv.px(4))
e_foto1 = etichetta()
muovi(bi.left() + cv.px(4), bi.top() + 6.1 + cv.px(5), MAIUSC)
check("B16 nemmeno a squadra, nemmeno con Maiusc: le foto non hanno bordi a cui attaccarsi",
      e_foto1 not in ("sul bordo", "a squadra") and etichetta() is None, (e_foto1, etichetta()))
cv.set_tool("select")
svuota()
rn = RectShape(30, 10)
rn.apply(QTransform.fromTranslate(100, 100))
w.editor.add([rn], "nascosta")
rn.hidden = True
cv._snap_cache = None
t = linea()
muovi(100 + 7, 100 + cv.px(3))
check("B17 una forma nascosta non attira la linea", etichetta() is None, etichetta())
rn.hidden = False
cv.set_tool("select")
svuota()
ga, gb = RectShape(30, 10), EllipseShape(20, 20)
gb.apply(QTransform.fromTranslate(60, 40))
w.editor.add([ga, gb], "due")
w.editor.selection = [ga, gb]
w.editor.group()
spin(0.05)
grp = [s for s in doc.shapes if isinstance(s, GroupShape)]
t = linea()
bg = ga.bounds() if not grp else None
muovi(7.1, cv.px(3))
e_gr = etichetta()
check("B18 dentro un gruppo: ci si attacca al bordo delle forme del gruppo", len(grp) == 1 and e_gr == "sul bordo"
      and abs(t.cursor_pt.y()) < 1e-6, (len(grp), e_gr, t.cursor_pt))
cv.set_tool("select")
svuota()
pes = QPainterPath()
pes.moveTo(0, 0)
for i in range(1, 4500):
    pes.lineTo(i * 0.05, 0.0 if i % 2 else 0.02)
grossa = PathShape(pes)
w.editor.add([grossa], "pesante")
spin(0.05)
t = linea()
bp = grossa.bounds()
muovi(bp.left() + 0.31 * bp.width(), bp.top() - cv.px(5))
check("B19 forme con più di 4000 elementi: saltate, come per l'aggancio ai nodi", etichetta() != "sul bordo", etichetta())
cv.set_tool("select")

# griglia accesa
svuota()
rg = RectShape(30, 200)
w.editor.add([rg], "griglia")
cv.snap_grid = True
foto()  # il passo dell'aggancio è quello della griglia disegnata: prima si ridisegna
passo = cv.grid_step
rg.apply(QTransform.fromTranslate(-rg.bounds().left(), -rg.bounds().top()))  # lato sinistro su x = 0: sulla griglia
cv._snap_cache = None
spin(0.05)
bgx = rg.bounds()
t = linea()
yq = bgx.top() + 3 * passo + 0.3 * passo
muovi(bgx.left() + cv.px(3), yq)
attesa = (0.0, round(yq / passo) * passo)
check("B20 griglia accesa, lato che sta sulla griglia: il punto resta sul passo della griglia e sul bordo",
      abs(bgx.left()) < 1e-9 and vicino(t.cursor_pt, attesa) and passo == cv.grid_step, (t.cursor_pt, attesa, passo))
rg.apply(QTransform.fromTranslate(0.37 * passo, 0))
cv._snap_cache = None
spin(0.03)
bgx = rg.bounds()
yq = bgx.top() + 3 * passo + 0.3 * passo
muovi(bgx.left() + cv.px(3), yq)
check("B21 griglia accesa, lato fuori dalla griglia: vince il bordo («sul bordo»)",
      etichetta() == "sul bordo" and abs(t.cursor_pt.x() - bgx.left()) < 1e-6, (etichetta(), t.cursor_pt))
cv.snap_grid = False
cv.set_tool("select")

# ------------------------------------------------------------------ N. niente di rotto
print("N. Niente di rotto")
svuota()
rnd = random.Random(2315)
for griglia in (False, True):
    cv.snap_grid = griglia
    diversi, casi = [], 0
    t = linea()
    clic(200.0, 150.0, ALT)
    clic(213.7, 161.2, ALT)
    for _ in range(400):
        p = QPointF(rnd.uniform(120, 300), rnd.uniform(80, 230))
        sh, al = rnd.random() < 0.5, rnd.random() < 0.25
        mod = (MAIUSC if sh else NO) | (ALT if al else NO)
        muovi(p.x(), p.y(), mod)
        casi += 1
        if sh and not al:  # 0.24.0: con Maiusc e l'aggancio a un punto (qui il centro del piano) ci si ferma a squadra
            cv.snap(p)
            if cv.snap_hint is not None and cv.snap_hint[1] in t.PUNTI:
                continue
        if not vicino(t.cursor_pt, prima(t.nodes, p, sh, al), 1e-9):
            diversi.append((p, sh, al, t.cursor_pt))
    check(f"N1 piano senza forme, griglia {'accesa' if griglia else 'spenta'}: in {casi} movimenti a caso (con e senza "
          "Maiusc e Alt) il punto è identico a quello della 0.23.14", not diversi, diversi[:2])
    cv.set_tool("select")
cv.snap_grid = False
svuota()
r1 = RectShape(30, 10)
w.editor.add([r1], "prova")
spin(0.05)
b1 = r1.bounds()
t = linea()
diversi = []
for sh in (False, True):
    for (x, y) in ((b1.left() + cv.px(3), b1.top() + cv.px(2)), (b1.center().x() + cv.px(2), b1.bottom() - cv.px(2)),
                   (b1.center().x() + cv.px(1), b1.center().y() + cv.px(1))):
        muovi(x, y, MAIUSC if sh else NO)
        if not vicino(t.cursor_pt, prima(t.nodes, QPointF(x, y), sh, False), 1e-9):
            diversi.append((x, y, sh))
check("N2 angoli, metà e centri: prima del primo nodo il punto è lo stesso di prima, con e senza Maiusc", not diversi, diversi)
cv.set_tool("select")
check("N3 la Misura usa lo stesso aggancio di prima (ora nella base degli strumenti)",
      tools.MeasureTool.aggancia is tools.Tool.aggancia and tools.PenTool.aggancia is tools.Tool.aggancia
      and tools.MeasureTool.PUNTI == ("nodo", "angolo", "centro", "metà"))
cv.set_tool("measure")
mt = cv.tool
x_lato = b1.left() + 0.23 * b1.width()
q = mt.aggancia(QPointF(x_lato, b1.top() + cv.px(4)))
check("N4 e dà lo stesso risultato: «sul bordo» sul lato", etichetta() == "sul bordo" and vicino(q, (x_lato, b1.top())))
cv.set_tool("select")
for nome in ("select", "nodes", "rect", "ellipse", "freehand", "measure"):
    cv.set_tool(nome)
    tasto_maiusc(True)
    tasto_maiusc(False)
check("N5 Maiusc premuto e lasciato con gli altri strumenti: nessun errore, nessuno ha la guida",
      not any(hasattr(cv.tools[n], "maiusc") for n in ("select", "nodes", "rect", "measure")) if hasattr(cv, "tools")
      else True)
cv.set_tool("select")

# tempi: 300 forme, 1500 movimenti
svuota()
tante = []
for i in range(300):
    s = RectShape(8, 6) if i % 2 else EllipseShape(8, 6)
    s.apply(QTransform.fromTranslate(10 + (i % 20) * 14, 10 + (i // 20) * 12))
    tante.append(s)
w.editor.add(tante, "tante")
spin(0.1)
t = linea()
clic(5, 5, ALT)
muovi(20, 20)  # il primo movimento prepara i punti d'aggancio
t0 = time.perf_counter()
for i in range(1500):
    muovi(10 + rnd.uniform(0, 280), 10 + rnd.uniform(0, 180), MAIUSC if i % 3 == 0 else NO)
dt = (time.perf_counter() - t0) / 1500 * 1000
check("N6 con 300 forme sul piano un movimento del mouse costa meno di 3 ms", dt < 3.0, f"{dt:.2f} ms")
cv.set_tool("select")
titolo, testo, _ = help_texts.HELP["tool:line"] if hasattr(help_texts, "HELP") else ("", "", None)
if not testo:
    for nome_ in dir(help_texts):
        d_ = getattr(help_texts, nome_)
        if isinstance(d_, dict) and "tool:line" in d_:
            titolo, testo = d_["tool:line"][0], d_["tool:line"][1]
check("N7 la scheda d'aiuto dello strumento dice di Maiusc, della guida, del bordo e di Alt",
      all(x in str(testo) for x in ("Maiusc", "guida", "bordo", "Alt")), str(testo)[:120])
import json  # noqa: E402

manca = []
for lg in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
    tr_ = cat.get(str(testo)) if isinstance(testo, str) else None
    if not tr_ or tr_ == testo:
        manca.append(lg)
check("N8 la scheda d'aiuto è tradotta nelle cinque lingue", not manca, manca)

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti voluti")
svuota()
r2 = RectShape(20, 300)
r2.apply(QTransform.fromTranslate(80, -200))
w.editor.add([r2], "prova")
spin(0.05)
b2 = r2.bounds()


def scena_maiusc():
    tt_ = linea()
    clic(40, 42.3, ALT)
    muovi(b2.left() + cv.px(5), 42.3 + cv.px(6), MAIUSC)
    r = (etichetta(), QPointF(tt_.cursor_pt), tt_.guida)
    cv.set_tool("select")
    return r


buona = scena_maiusc()
vera = lati.incrocio_con_retta
lati.incrocio_con_retta = lambda *a, **k: None
rotta = scena_maiusc()
lati.incrocio_con_retta = vera
check("F1 senza il conto dell'incrocio, con Maiusc la linea non si ferma più sul bordo: la prova B9 lo vede",
      buona[0] == "sul bordo" and vicino(buona[1], (b2.left(), 42.3)) and not vicino(rotta[1], (b2.left(), 42.3)),
      (buona, rotta))
vero_c = tools.PenTool._constrain
tools.PenTool._constrain = lambda self, p, shift: p
rotta = scena_maiusc()
tools.PenTool._constrain = vero_c
check("F2 se Maiusc non tenesse più la direzione, il punto non starebbe sulla guida orizzontale: la prova lo vede",
      abs(rotta[1].y() - 42.3) > 1e-6 or rotta[2] is None or abs(rotta[2][2]) > 1e-9, rotta)
svuota()
doc.images["prova_linea"] = Image.new("L", (80, 40), 128)
im = ImageShape("prova_linea", 40.0, 20.0)
im.apply(QTransform.fromTranslate(100, 100))
w.editor.add([im], "foto")
spin(0.05)
bi = im.bounds()
vero_ct = tools.Tool.contorni


def con_foto(self, p, tol):
    out = vero_ct(self, p, tol)
    for s in self.cv.editor.doc.shapes:
        if isinstance(s, ImageShape):
            out.append(rett(s.bounds().left(), s.bounds().top(), s.bounds().right(), s.bounds().bottom()))
    return out


tools.Tool.contorni = con_foto
t = linea()
muovi(bi.left() + 0.23 * bi.width(), bi.top() + cv.px(3))
e_rotta = etichetta()
tools.Tool.contorni = vero_ct
muovi(bi.left() + 0.23 * bi.width(), bi.top() + cv.px(3))
check("F3 se le foto dessero i loro bordi, la linea ci si attaccherebbe: la prova B15 lo vede",
      e_rotta == "sul bordo" and etichetta() != "sul bordo", (e_rotta, etichetta()))
cv.set_tool("select")
svuota()
t = linea()
clic(40, 40)
muovi(70, 43)
senza = foto()
vera_gv = tools.PenTool.guida_vista
tools.PenTool.guida_vista = lambda self, tf: None
muovi(70, 43, MAIUSC)
con_rotta = foto()
tools.PenTool.guida_vista = vera_gv
diversi_lungo = 0
for xmm in range(85, 140, 3):
    v = cv.to_view(QPointF(xmm, 40.0))
    for dy_ in (-1, 0, 1):
        x_, y_ = int(round(v.x())), int(round(v.y())) + dy_
        if vp.contains(x_, y_) and senza.pixel(x_, y_) != con_rotta.pixel(x_, y_):
            diversi_lungo += 1
            break
check("F4 se la guida non venisse disegnata, il confronto dei pixel (G7) lo vedrebbe", diversi_lungo < 4, diversi_lungo)
cv.set_tool("select")

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
