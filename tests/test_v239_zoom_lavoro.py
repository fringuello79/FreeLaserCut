# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9, Evoluzione2 (29/11, dopo la correzione della 0.23.8): «lo zoom del piano mentre lavora ha dei
ritardi».

Misura (lavoro tipo «Stella», 43 000 righe, finestra 1280×720, testa che si muove fra un passo e l'altro): un passo
della rotella costava da 0,4 a 2,8 s. L'ipotesi scritta il 29/11 (togliere l'immagine pronta durante lo zoom) è
sbagliata: col disegno diretto costa uguale. Il tempo va tutto nei tratti accesi dell'anteprima, disegnati con una
penna cosmetica da 1,2 pixel: Qt disegna le linee fino a 1 pixel per una strada molto più veloce. Con 1 pixel: 15-30 ms.

(A) la penna dei tratti accesi non supera 1 pixel; (B) passi di zoom durante il lavoro; (C) guasto voluto: con la
penna da 1,2 la prova (B) se ne accorge; (D) a vista ferma la testa che si muove resta leggera (immagine pronta); (E) la scia della bruciatura (Ale, 30/11:
anche lei a 1 pixel; dopo un'ora di lavoro 70-175 ms a passo di zoom con 2,2 pixel).
Uso: python tests/test_v239_zoom_lavoro.py [classica|banco]
"""
import os
import random
import statistics
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication, QGraphicsPathItem, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.ui import canvas as CV  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def stella(n):
    """Come in test_v238_invio_ridisegno: righe raster a tratti corti, avanti e indietro."""
    random.seed(7)
    g, y, d = ["G90 G21", "M4 S0", "G1 F9000"], 60.0, 1
    while len(g) < n:
        x0, x1 = (30.0, 55.0) if d > 0 else (55.0, 30.0)
        g += [f"G0 X{x0 - 2.5 * d:.3f} Y{y:.3f}", f"G1 X{x0:.3f}"]
        x, on = x0, True
        while (x1 - x) * d > 0.2:
            x += d * random.choice((0.125, 0.25, 0.375, 0.625, 1.0, 2.5))
            g.append(f"X{x:.3f} S{450 if on else 0}")
            on = not on
        g.append(f"X{x + 2.5 * d:.3f} S0")
        y += 0.125
        d = -d
    return g + ["M5 S0"]


w = MainWindow()
w.resize(1280, 720)
w.show()
for _ in range(20):
    app.processEvents()
cv = w.canvas
pv = gcode_preview.parse(stella(43000))
cv.set_preview(pv, (0.0, 0.0))
items = [it for it in cv._preview_items if isinstance(it, QGraphicsPathItem)]
cut = items[1]

# ------------------------------------------------------------------ A
check("A1 tratti accesi dell'anteprima: penna di 1 pixel al massimo", len(items) == 2 and cut.pen().widthF() <= 1.0,
      cut.pen().widthF())
check("A2 la penna resta cosmetica (stesso spessore a ogni zoom)", cut.pen().isCosmetic())

hx = [10.0]


def head():
    hx[0] += 0.5
    cv.set_head(hx[0], 10.0, "Run", 0.0)


def paint():
    t = time.perf_counter()
    cv.viewport().repaint()
    return (time.perf_counter() - t) * 1000


def zoom_giro():
    """Dalla vista intera, 14 passi della rotella verso l'anteprima, la testa che si muove fra un passo e l'altro."""
    cv.fit_bed()
    head()
    head()
    paint()
    centro = cv.mapFromScene(cut.sceneBoundingRect().center())
    out = []
    for _ in range(14):
        head()
        cv.touch_burst()
        cv.zoom_by(1.18, QPointF(centro))
        out.append(paint())
    cv.end_burst()
    return out


# ------------------------------------------------------------------ B
passi = zoom_giro()
print(f"    passi di zoom (ms): {[round(x) for x in passi]}", flush=True)
check("B1 nessun passo di zoom oltre 250 ms (prima: fino a 2800)", max(passi) < 250, f"{max(passi):.0f} ms")
check("B2 passo tipico sotto 100 ms", statistics.median(passi) < 100, f"{statistics.median(passi):.0f} ms")

# ------------------------------------------------------------------ D
riposo = []
for _ in range(6):
    head()
    riposo.append(paint())
check("D1 a vista ferma, la testa che si muove: ridisegno leggero (sotto 60 ms)", max(riposo) < 60,
      [round(x) for x in riposo])

# ------------------------------------------------------------------ C guasto voluto
cut.setPen(CV.cpen("#FF8A3D", 1.2, alpha=220))
lenti = zoom_giro()
print(f"    con la penna da 1,2 (ms): {[round(x) for x in lenti]}", flush=True)
check("C1 guasto voluto (penna da 1,2 come prima): la prova B se ne accorge",
      max(lenti) >= 250 or statistics.median(lenti) >= 100, f"{max(lenti):.0f} ms")
check("C2 e la differenza è grande (almeno 5 volte sul passo più lento)", max(lenti) >= 5 * max(passi),
      f"{max(lenti):.0f} contro {max(passi):.0f}")

# ------------------------------------------------------------------ E scia della bruciatura (Ale, 30/11: 1 pixel)
cut.setPen(CV.cpen("#FF8A3D", CV.PREVIEW_CUT_W, alpha=220))
check("E1 scia della bruciatura: penna di 1 pixel al massimo, cosmetica",
      cv._trail_item.pen().widthF() <= 1.0 and cv._trail_item.pen().isCosmetic(), cv._trail_item.pen().widthF())
for it in cv._preview_items:
    it.setVisible(False)
import math  # noqa: E402

yy = 60.0
for k in range(18000):  # un'ora di stati a 5 al secondo, avanti e indietro sulle righe
    cv.set_head(42.5 + 12.5 * math.sin(k * 0.7), yy, "Run", 0.5)
    if k % 6 == 5:
        yy += 0.125
cv._trail_item.setPath(cv._trail_path)
scia = zoom_giro()
print(f"    zoom con la scia di un'ora (ms): {[round(x) for x in scia]}", flush=True)
check("E2 zoom con la scia di un'ora: nessun passo oltre 80 ms (con 2,2 pixel: 70-175)", max(scia) < 80,
      f"{max(scia):.0f} ms")
cv._trail_item.setPen(CV.cpen(CV.BURN, 2.2))
scia_larga = zoom_giro()
print(f"    con la scia da 2,2 (ms): {[round(x) for x in scia_larga]}", flush=True)
check("E3 guasto voluto (scia da 2,2 come prima): almeno il doppio", max(scia_larga) >= 2 * max(scia),
      f"{max(scia_larga):.0f} contro {max(scia):.0f}")

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
