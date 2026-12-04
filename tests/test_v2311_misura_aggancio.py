# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: la Misura si attacca anche al bordo e a squadra (richiesta di un utente via Ale, 1/12/2026).

Prima i capi della misura si attaccavano solo a nodi, angoli, centri e metà degli ingombri. Ora, se nessuno di quelli
è vicino, si attaccano a un punto qualsiasi del contorno («sul bordo») e, trascinando, al punto dove la misura incontra
il lato ad angolo retto («a squadra»): la distanza più corta (core/lati.py, ui/tools.py MeasureTool.aggancia).

A. Il calcolo: punto sul bordo, piede a squadra su un lato dritto e su un cerchio (da fuori e da dentro).
B. Nella finestra: precedenze (nodi e angoli prima del bordo), a squadra, Alt, Maiusc, aggancio spento, gruppi, foto,
   forme molto pesanti, tempi, scritte nelle cinque lingue, scheda d'aiuto.
F. Guasti messi apposta: le prove li devono vedere.
Uso: python tests/test_v2311_misura_aggancio.py [classica|banco]
"""
import math
import os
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
from PySide6.QtGui import QMouseEvent, QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import lati  # noqa: E402
from freelasercut.core.document import GroupShape, ImageShape, PathShape, RectShape  # noqa: E402
from freelasercut.ui import canvas as canvas_mod, help_texts, main_window as mw, tools  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def vicino(p, q, tol=1e-6):
    return p is not None and q is not None and math.hypot(p[0] - q[0], p[1] - q[1]) <= tol


def rett(x0, y0, x1, y1):
    pa = QPainterPath()
    pa.moveTo(x0, y0)
    for x, y in ((x1, y0), (x1, y1), (x0, y1), (x0, y0)):
        pa.lineTo(x, y)
    return pa


# ------------------------------------------------------------------ A. il calcolo
print("A. Punto sul bordo e piede a squadra")
pr = rett(0, 0, 30, 10)
check("A1 vicino al lato lungo: il punto del lato sotto il mouse", vicino(lati.punto_sul_bordo([pr], 12, 0.3, 0.5), (12, 0)))
check("A2 lontano dal contorno: niente", lati.punto_sul_bordo([pr], 12, 5, 0.5) is None)
check("A3 a squadra da sopra: il piede sul lato", vicino(lati.piede_a_squadra([pr], 12, -15, 13, 0.2, 1.5), (12, 0)))
check("A4 mouse lontano dal piede: niente squadra", lati.piede_a_squadra([pr], 12, -15, 20, 0.1, 1.0) is None)
check("A5 il piede cadrebbe fuori dal lato: niente squadra",
      lati.piede_a_squadra([pr], 40, -15, 29.5, 0.2, 1.0) is None)
check("A6 partenza già sul lato: non si attacca a sé stessa", lati.piede_a_squadra([pr], 12, 0, 12, 0.1, 1.0) is None)

cerchio = QPainterPath()
cerchio.addEllipse(QPointF(0, 0), 20, 20)  # quattro curve di Bézier, come i cerchi del programma


def giro(funz, r_a):
    """Partenze tutt'intorno al cerchio, a distanza r_a dal centro: quante volte il piede è giusto."""
    buoni, peggio = 0, 0.0
    for k in range(360):
        ang = math.radians(k + 0.37)
        ax, ay = r_a * math.cos(ang), r_a * math.sin(ang)
        vero = (20 * math.cos(ang), 20 * math.sin(ang))  # dove la linea dal centro taglia il cerchio
        mx, my = vero[0] + 0.25 * math.sin(ang), vero[1] - 0.25 * math.cos(ang)  # mouse un po' di lato
        f = funz([cerchio], ax, ay, mx, my, 0.6)
        if f is not None:
            e = math.hypot(f[0] - vero[0], f[1] - vero[1])
            peggio = max(peggio, e)
            buoni += e < 0.05
    return buoni, peggio


b_fuori, e_fuori = giro(lati.piede_a_squadra, 55.0)
check("A7 cerchio, partenza da fuori: piede trovato in tutti i 360 casi, entro 5 centesimi",
      b_fuori == 360, (b_fuori, round(e_fuori, 4)))
b_dentro, e_dentro = giro(lati.piede_a_squadra, 7.0)
check("A8 cerchio, partenza da dentro: piede trovato in tutti i 360 casi, entro 5 centesimi",
      b_dentro == 360, (b_dentro, round(e_dentro, 4)))
f = lati.piede_a_squadra([cerchio], 55, 0, 20.1, 0.2, 0.6)
check("A9 la misura a squadra dal cerchio è la distanza più corta (55 − 20 = 35 mm)",
      f is not None and abs(math.hypot(55 - f[0], 0 - f[1]) - 35) < 0.02, f)

# ------------------------------------------------------------------ B. nella finestra
print("B. Strumento Misura")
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


def evento(tipo, bottoni=Qt.MouseButton.NoButton, mod=Qt.KeyboardModifier.NoModifier):
    btn = Qt.MouseButton.LeftButton if tipo != QEvent.Type.MouseMove else Qt.MouseButton.NoButton
    return QMouseEvent(tipo, QPointF(0, 0), QPointF(0, 0), btn, bottoni, mod)


svuota()
r1 = RectShape(30, 10)
r2 = RectShape(20, 300)  # alto: gli angoli e la metà del lato sinistro restano lontani dal punto a squadra
r2.apply(QTransform.fromTranslate(80, -200))
w.editor.add([r1, r2], "prova")
spin(0.05)
cv.set_tool("measure")
spin(0.05)
t = cv.tool
cv.snap_objects = True
b1, b2 = r1.bounds(), r2.bounds()


def muovi(x, y, bottoni=Qt.MouseButton.NoButton, mod=Qt.KeyboardModifier.NoModifier):
    t.move(evento(QEvent.Type.MouseMove, bottoni, mod), QPointF(x, y))


def etichetta():
    return cv.snap_hint[1] if cv.snap_hint is not None else None


px9 = cv.px(9)
x_lato = b1.left() + 0.23 * b1.width()  # lontano dagli angoli e dalla metà del lato
muovi(x_lato, b1.top() + cv.px(4))
check("B1 passando vicino al lato: rombo «sul bordo», proprio sul lato",
      etichetta() == "sul bordo" and abs(cv.snap_hint[0].y() - b1.top()) < 1e-6
      and abs(cv.snap_hint[0].x() - x_lato) < 1e-6, (etichetta(), cv.snap_hint))
muovi(b1.left() + cv.px(3), b1.top() + cv.px(2))
check("B2 vicino all'angolo vince l'angolo (come prima)", etichetta() in ("angolo", "nodo"), etichetta())
muovi(b1.center().x() + cv.px(2), b1.top() + cv.px(2))
check("B3 vicino alla metà del lato vince la metà (come prima)", etichetta() in ("metà", "nodo"), etichetta())
muovi(b1.center().x(), b1.center().y() + cv.px(30))
check("B4 lontano da tutto: nessun rombo", etichetta() is None, etichetta())

# a squadra: dal centro del primo rettangolo al lato sinistro del secondo
t.press(evento(QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton), QPointF(b1.center().x(), b1.center().y()))
a = t.a
check("B5 la misura parte dal centro (aggancio di sempre)", a is not None and abs(a.x() - b1.center().x()) < 1e-6
      and abs(a.y() - b1.center().y()) < 1e-6, a)
messaggi = []
cv.status.connect(messaggi.append)
muovi(b2.left() + cv.px(2), a.y() + cv.px(5), Qt.MouseButton.LeftButton)
gap = b2.left() - a.x()
check("B6 arrivando sul lato vicino al punto ad angolo retto: «a squadra», distanza più corta",
      etichetta() == "a squadra" and abs(t.b.x() - b2.left()) < 1e-6 and abs(t.b.y() - a.y()) < 1e-6
      and messaggi and f"Distanza {gap:.3f} mm" in messaggi[-1], (etichetta(), t.b, messaggi[-1:]))
muovi(b2.left() + cv.px(2), a.y() + cv.px(25), Qt.MouseButton.LeftButton)
check("B7 più lontano dal punto a squadra: «sul bordo», dove si trova il mouse",
      etichetta() == "sul bordo" and abs(t.b.x() - b2.left()) < 1e-6 and abs(t.b.y() - (a.y() + cv.px(25))) < 1e-6,
      (etichetta(), t.b))
p_alt = QPointF(b2.left() + cv.px(2), a.y() + cv.px(5))
muovi(p_alt.x(), p_alt.y(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.AltModifier)
check("B8 con Alt il punto resta libero", abs(t.b.x() - p_alt.x()) < 1e-9 and abs(t.b.y() - p_alt.y()) < 1e-9, t.b)
muovi(b2.left() + cv.px(2), a.y() + cv.px(5), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
ang = math.degrees(math.atan2(t.b.y() - a.y(), t.b.x() - a.x()))
check("B9 con Maiusc la direzione resta bloccata ai 45° (come prima)", abs(round(ang / 45) * 45 - ang) < 1e-6, ang)
t.release(evento(QEvent.Type.MouseButtonRelease), t.b)
cv.snap_objects = False
muovi(x_lato, b1.top() + cv.px(4))
check("B10 con «Aggancia agli oggetti» spento niente bordo", etichetta() != "sul bordo", etichetta())
cv.snap_objects = True

# gruppi, foto, forme pesanti
svuota()
ga, gb = RectShape(60, 60), RectShape(60, 60)
gb.apply(QTransform.fromTranslate(100, 0))
g = GroupShape([ga, gb])
w.editor.add([g], "prova")
spin(0.05)
bg = gb.bounds()
muovi(bg.left() + 0.27 * bg.width(), bg.bottom() - cv.px(3))
check("B11 dentro un gruppo: il bordo di ogni forma", etichetta() == "sul bordo"
      and abs(cv.snap_hint[0].y() - bg.bottom()) < 1e-6, (etichetta(), cv.snap_hint))
svuota()
from PIL import Image  # noqa: E402

doc.images["prova_misura"] = Image.new("L", (40, 40), 200)
im = ImageShape("prova_misura", 60, 60)
w.editor.add([im], "prova")
spin(0.05)
bi = im.bounds()
muovi(bi.left() + 0.27 * bi.width(), bi.top() + cv.px(3))
check("B12 una foto non ha bordo a cui attaccarsi", etichetta() != "sul bordo", etichetta())
svuota()


passo = 4 * cv.px(9)  # nodi lontani fra loro: a metà di un tratto nessun nodo è vicino


def zigzag(n, y0):
    pa = QPainterPath()
    pa.moveTo(0, y0)
    for k in range(1, n):
        pa.lineTo(k * passo, y0 + (0.001 if k % 2 else 0.0))
    return pa


pesante = PathShape(zigzag(5000, 0))
media = PathShape(zigzag(3000, 200))
w.editor.add([pesante, media], "prova")
spin(0.1)
xm = (1100 + 0.5) * passo  # a metà di un tratto, lontano dagli angoli e dalle metà dell'ingombro
muovi(xm, -cv.px(4))
check("B13 forma con più di 4000 elementi (foto vettorizzata): saltata, come per i nodi", etichetta() != "sul bordo",
      etichetta())
t0 = time.perf_counter()
for k in range(20):
    muovi(xm + k * 0.01, 200 - cv.px(4))
dt = (time.perf_counter() - t0) / 20
check("B14 forma di 3000 elementi: si attacca e ogni movimento resta veloce (< 40 ms)",
      etichetta() == "sul bordo" and dt < 0.04, (etichetta(), round(dt * 1000, 1)))
svuota()

# scritte e scheda
for lingua, attesa in (("en", "on edge"), ("es", "sobre el borde"), ("fr", "sur le bord"), ("pt", "na borda"),
                       ("de", "auf der Kante")):
    i18n.set_language(lingua)
    chiavi = ("nodo", "angolo", "centro", "metà", "lato", "guida", "griglia", "sul bordo", "a squadra")
    nomi = [canvas_mod.etichetta_aggancio(k) for k in chiavi]
    check(f"B15 scritte dell'aggancio in {lingua}: tutte tradotte", nomi[7] == attesa
          and all(i18n._catalog.get(k) for k in chiavi) and "a squadra" not in nomi and "griglia" not in nomi, nomi)
i18n.set_language("it")
check("B16 in italiano restano com'erano", canvas_mod.etichetta_aggancio("nodo") == "nodo"
      and canvas_mod.etichetta_aggancio("sul bordo") == "sul bordo")
scheda = help_texts.lookup("tool:measure")
check("B17 la scheda d'aiuto della Misura spiega bordo, squadra e Alt",
      scheda is not None and "a squadra" in scheda[1] and "bordo" in scheda[1] and "Alt" in scheda[1], scheda)

# ------------------------------------------------------------------ F. guasti
print("F. Guasti messi apposta")
svuota()
r1 = RectShape(30, 10)
w.editor.add([r1], "prova")
spin(0.05)
b1 = r1.bounds()
vero_punti = tools.MeasureTool.PUNTI
tools.MeasureTool.PUNTI = ()  # guasto: il bordo vince sugli angoli
muovi(b1.left() + cv.px(3), b1.top() + cv.px(2))
check("F1 se il bordo vincesse sugli angoli la prova B2 lo vedrebbe", etichetta() not in ("angolo", "nodo"), etichetta())
tools.MeasureTool.PUNTI = vero_punti

vero_curva = lati._piedi_curva
lati._piedi_curva = lambda *a: []  # guasto: le curve non danno piedi
b_g, _e = giro(lati.piede_a_squadra, 55.0)
check("F2 senza il calcolo sulle curve il cerchio non darebbe piedi: la prova A7 lo vede", b_g < 360, b_g)
lati._piedi_curva = vero_curva

vero_tr = canvas_mod.tr
canvas_mod.tr = lambda s, *a: s  # guasto: scritte non tradotte
i18n.set_language("en")
check("F3 senza traduzione la prova B15 lo vedrebbe", canvas_mod.etichetta_aggancio("sul bordo") != "on edge")
canvas_mod.tr = vero_tr
i18n.set_language("it")
svuota()

w.editor.dirty = False
w.close()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
