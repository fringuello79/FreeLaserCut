# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.8: il ridisegno del piano non ferma più l'invio delle righe (Evoluzione2, «foto Stella»).

Registrazioni USB del 29/11 sul diodo: durante il lavoro FreeLaserCut taceva circa 0,4 s dopo ogni risposta di stato
(80–90 % del tempo), la scheda restava senza righe e andava a scatti; nella verifica, con la testa ferma, mai.
Causa riprodotta: ogni spostamento della testa ridisegnava l'anteprima a tratti del lavoro (sotto i 60 000 tratti) e
Canvas.paintEvent, scritto in Python, teneva fermo Python (GIL) per tutta la durata: i fili che parlano con la scheda
non giravano.

Prove: (A) Canvas non ha un paintEvent in Python; (B) lavoro tipo Stella al simulatore con la finestra aperta: i fili
non restano fermi e le righe passano; (C) l'anteprima a tratti si riusa come immagine mentre la testa si muove e sta
nella vista, non a testa ferma, non ingrandita, mai quella a immagine; (D) la misura dei disegni durante un
trascinamento c'è ancora; (E) il meccanismo in piccolo: una vista con paintEvent in Python ferma un altro filo per
tutto il disegno, una senza no. Controllo fatto a mano il 29/11: sul codice della 0.23.7 B2 e B3 falliscono.
Uso: python tests/test_v238_invio_ridisegno.py [classica|banco]
"""
import os
import random
import sys
import tempfile
import threading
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
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QGraphicsItem, QGraphicsPathItem, QGraphicsView, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import gcode_preview, perfstats  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        app.processEvents()
        time.sleep(0.005)
    return bool(fn())


def stella(n):
    """Righe raster a tratti corti, avanti e indietro, come nelle registrazioni (niente potenze vere: simulatore)."""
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


def run(w, g, secs):
    """Manda il lavoro per secs secondi con la finestra aperta. -> (secondi in cui un filo Python è rimasto fermo
    più di 50 ms di fila, righe confermate)."""
    ctl, lat, stop = w.ctl, [], []

    def worker():
        last = time.perf_counter()
        while not stop:
            time.sleep(0.001)
            now = time.perf_counter()
            lat.append(now - last)
            last = now

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    ctl.stream_job(g)
    t0 = time.time()
    while time.time() - t0 < secs:
        app.processEvents()
        time.sleep(0.001)
    stop.append(1)
    th.join(2)
    done = ctl.box.summary().get("confermate", 0)
    ctl.stop_job()
    until(lambda: not ctl.job_active, 10)
    until(lambda: ctl.last_status.get("state") == "Idle", 10)
    return sum(x for x in lat if x > 0.05), done


w = MainWindow()
w.resize(1280, 720)
w.show()
cv = w.canvas
C = type(cv)

# ------------------------------------------------------------------ A. niente paintEvent in Python
py = [k.__name__ for k in C.__mro__ if k is not QGraphicsView and "paintEvent" in vars(k)
      and k.__module__.startswith("freelasercut")]
check("A0 il piano non ha un paintEvent scritto in Python (terrebbe fermo l'invio per tutto il disegno)", not py, py)

# ------------------------------------------------------------------ B. lavoro tipo Stella, finestra aperta
w.ctl.connect_port(SIM_PORT)
until(lambda: w.ctl.connected and w.ctl.last_status.get("state") == "Idle", 15)
G = stella(43000)
pv = gcode_preview.parse(G)
check("B0 il lavoro di prova ha l'anteprima a tratti (sotto i 60 000)", 30000 < len(pv.segs) <= gcode_preview.BIG,
      len(pv.segs))
cv.set_preview(pv, (0.0, 0.0))
items = [it for it in cv._preview_items if isinstance(it, QGraphicsPathItem)]
check("B1 a testa ferma l'anteprima si disegna direttamente (niente immagine pronta: lo zoom resta com'era)",
      len(items) == 2 and all(it.cacheMode() == QGraphicsItem.NoCache for it in items))
SECS = 8.0
stalled, done = run(w, G, SECS)
check("B2 i fili non restano fermi durante il lavoro (meno di 1 s su 8 in fermate oltre 50 ms)", stalled < 1.0,
      f"{stalled:.1f} s")
check("B3 le righe passano: almeno 60 al secondo al simulatore (prima della correzione: circa 13)",
      done / SECS >= 60, f"{done / SECS:.0f} righe/s")
check("C0 mentre la testa si muove l'anteprima si riusa come immagine",
      all(it.cacheMode() == QGraphicsItem.DeviceCoordinateCache for it in items))

# ------------------------------------------------------------------ C. quando sì e quando no
cv.zoom_by(40.0)
until(lambda: all(it.cacheMode() == QGraphicsItem.NoCache for it in items), 3)
check("C1 anteprima molto ingrandita (più grande della vista): disegno diretto",
      all(it.cacheMode() == QGraphicsItem.NoCache for it in items))
cv.fit_bed()
cv.set_head(10.0, 10.0, "Run", 0.0)
cv.set_head(11.0, 10.0, "Run", 0.0)
until(lambda: all(it.cacheMode() == QGraphicsItem.DeviceCoordinateCache for it in items), 5)
check("C2 tornata nella vista con la testa in movimento: di nuovo immagine pronta",
      all(it.cacheMode() == QGraphicsItem.DeviceCoordinateCache for it in items))
cv._head_moved_t = -1e9  # testa ferma da tanto
cv._preview_cache_update()
check("C3 testa ferma: al primo cambio di vista si torna al disegno diretto",
      all(it.cacheMode() == QGraphicsItem.NoCache for it in items))
big = gcode_preview.parse(stella(70000))
if len(big.segs) > gcode_preview.BIG:
    cv.set_preview(big, (0.0, 0.0))
    cv._preview_cache_update()
    check("C4 l'anteprima a immagine dei lavori grandi non viene toccata", len(cv._preview_items) == 1
          and not isinstance(cv._preview_items[0], QGraphicsPathItem))
cv.set_preview(pv, (0.0, 0.0))
items = [it for it in cv._preview_items if isinstance(it, QGraphicsPathItem)]

# ------------------------------------------------------------------ D. la misura dei disegni c'è ancora
# 0.25.0: poco dopo uno Stop compare l'avviso «Il lavoro si è fermato al…», che cambia la misura della tela
until(w.banner.isVisible, 3)
until(lambda: False, 0.3)
n0 = perfstats.DRAG["paints"]
cv.touch_burst()
cv.viewport().update()
until(lambda: perfstats.DRAG["paints"] > n0, 3)
check("D0 un disegno durante un trascinamento viene ancora contato (fra sfondo e primo piano)",
      perfstats.DRAG["paints"] > n0)
cv.end_burst()
n1 = perfstats.DRAG["paints"]
cv.viewport().update()
until(lambda: False, 0.3)
check("D1 fuori da un trascinamento non si conta niente", perfstats.DRAG["paints"] == n1 and cv._paint_t0 == 0.0)

# ------------------------------------------------------------------ E. il meccanismo, in piccolo
# Una vista con un disegno lento: con paintEvent ridefinito in Python un altro filo resta fermo quanto dura il disegno,
# senza no. È la ragione di A0; se un giorno PySide cambiasse comportamento, questa prova lo dice.
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QPainter, QPainterPath, QPen  # noqa: E402
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsScene  # noqa: E402


class Plain(QGraphicsView):
    pass


class Over(QGraphicsView):
    def paintEvent(self, e):
        super().paintEvent(e)


def mechanism(cls):
    v = cls()
    v.setScene(QGraphicsScene(v))
    v.resize(1000, 700)
    v.setRenderHints(QPainter.Antialiasing)
    v.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
    path, y = QPainterPath(), 0.0
    random.seed(3)
    for _ in range(4000):
        x = 0.0
        for _ in range(100):
            a = random.uniform(0.1, 1.2)
            path.moveTo(x, y)
            path.lineTo(x + a, y)
            x += a + random.uniform(0.1, 1.2)
        y += 0.125
    it = QGraphicsPathItem(path)
    pen = QPen()
    pen.setCosmetic(True)
    it.setPen(pen)
    head = QGraphicsEllipseItem(-1, -1, 2, 2)
    v.scene().addItem(it)
    v.scene().addItem(head)
    v.fitInView(it.boundingRect())
    v.show()
    until(lambda: False, 0.5)
    lat, stop, k = [], [], [0]

    def worker():
        last = time.perf_counter()
        while not stop:
            time.sleep(0.001)
            now = time.perf_counter()
            lat.append(now - last)
            last = now

    def move():
        k[0] += 1
        head.setPos(k[0] % 20, 1)

    tm = QTimer()
    tm.timeout.connect(move)
    tm.start(150)
    th = threading.Thread(target=worker, daemon=True)
    th.start()
    until(lambda: False, 3.0)
    stop.append(1)
    th.join(2)
    tm.stop()
    v.close()
    return max(lat)


worst_over, worst_plain = mechanism(Over), mechanism(Plain)
if worst_over > 0.04:
    check("E0 meccanismo: con paintEvent in Python un filo resta fermo per tutto il disegno; senza, no",
          worst_plain < worst_over / 2, (worst_over, worst_plain))
else:
    print(f"  --  [{UI}] E0 non valutabile: su questa macchina il disegno di prova dura solo {worst_over * 1000:.0f} ms")

print(f"\n{sum(results)}/{len(results)} prove superate")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _uscita import esci  # noqa: E402  su Windows os._exit con Qt in piedi può finire con «access violation»
esci(0 if all(results) else 1)
