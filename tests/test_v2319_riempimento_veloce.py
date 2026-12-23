# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: la zona riempita sul piano si rifà solo quando cambia davvero il disegno (rapporti di Evoluzione2:
FLC-20261220-1729-1B3F «forti rallentamenti» e il file «etichetta 10», con un tracciato da 15 941 punti su un livello
a riempimento: ogni clic della velocità bloccava la finestra per secondi).

Il dato: per ogni forma sul piano, `ShapeItem.geom_rev`, che cresce solo se cambiano il tracciato, le foglie, i loro
livelli, i grigi o le trasformazioni; la chiave della zona riempita (`FillItem._layers_key`) contiene ordine e
geom_rev delle forme, la vista riempita e le impostazioni dei livelli che cambiano la zona.
Strade che lo cambiano: ogni modifica passa da canvas.sync → refresh di tutte le forme; i trascinamenti da
refresh_live.
Invarianti: una modifica che non cambia il disegno (velocità, potenza, passate) non rifà la zona; ogni modifica che lo
cambia la rifà, e la zona mostrata è sempre uguale a quella calcolata da capo.
Uso: python tests/test_v2319_riempimento_veloce.py [classica|banco]
"""
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QPainterPath, QPolygonF, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.core.document import PathShape, RectShape  # noqa: E402
from freelasercut.ui import canvas as cm  # noqa: E402
from freelasercut.ui import fill_preview  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []
TAG = os.environ["FLC_UI"]


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{TAG}] " + name, info if not cond else "", flush=True)


w = MainWindow()
w.resize(1400, 900)
w.show()
app.processEvents()
ed, cv = w.editor, w.canvas


def stella(cx, cy, r, n=16000):
    """Tracciato chiuso con molti punti, come il tracciato grande di «etichetta 10»."""
    pts = [QPointF(cx + r * (1 + 0.15 * math.sin(23 * 2 * math.pi * i / n)) * math.cos(2 * math.pi * i / n),
                   cy + r * (1 + 0.15 * math.sin(23 * 2 * math.pi * i / n)) * math.sin(2 * math.pi * i / n))
           for i in range(n)]
    p = QPainterPath()
    p.addPolygon(QPolygonF(pts))
    p.closeSubpath()
    return PathShape(p, layer=0)


conta = {"regioni": 0}
vere_regioni = fill_preview.regions


def regioni_contate(entries, layers):
    conta["regioni"] += 1
    return vere_regioni(entries, layers)


fill_preview.regions = regioni_contate
cs0 = ed.doc.layer(0)
cs0.mode = "fill"
grande = stella(120, 120, 60)
piccole = [RectShape(10, 10, 15, 15) for _ in range(30)]
for i, s in enumerate(piccole):
    s.apply(QTransform.fromTranslate(200 + (i % 6) * 22, 20 + (i // 6) * 22))
    s.layer = 0
ed.add([grande] + piccole, select=False)
piccole = [x for x in ed.doc.shapes if isinstance(x, RectShape)]  # quelle vere del documento (add può copiare)
grande = [x for x in ed.doc.shapes if isinstance(x, PathShape)][0]
cv.filled_view = True
app.processEvents()
cv.viewport().repaint()
app.processEvents()


def zona():
    """La zona riempita mostrata adesso: [(livello, percorso)] (i percorsi si confrontano con ==)."""
    cv.fill_item.ensure()
    return [(i, QPainterPath(p)) for i, p in cv.fill_item.regions]


def uguali(a, b):
    return len(a) == len(b) and all(i == j and p == q for (i, p), (j, q) in zip(a, b))


def punti(z):
    return sum(p.elementCount() for _i, p in z)


def zona_da_capo():
    cv.fill_item.forza()
    return zona()


cv.fill_item.ensure()
conta["regioni"] = 0
area0 = zona()


def cambia_velocita(v):
    def do():
        ed.doc.layer(0).speed = v  # il livello di adesso (annulla ricrea anche i livelli)
    ed.run("velocità", do)
    app.processEvents()
    cv.fill_item.ensure()


t0 = time.perf_counter()
for v in (1100.0, 1200.0, 1300.0, 1400.0, 1500.0):
    cambia_velocita(v)
dt = (time.perf_counter() - t0) / 5
check("V1 (rapporto 1B3F) cinque clic sulla velocità del livello a riempimento: la zona riempita non si rifà mai "
      "(prima ogni clic la rifaceva da capo)", conta["regioni"] == 0, conta)
check("V2 …e la zona mostrata resta identica a quella calcolata da capo", uguali(zona(), zona_da_capo())
      and uguali(zona(), area0), punti(zona()))
print(f"     (un clic della velocità: {dt * 1000:.0f} ms con 16 000 punti sul livello a riempimento)")
conta["regioni"] = 0
ed.transform(QTransform.fromTranslate(5.0, 0.0), shapes=[piccole[0]])
app.processEvents()
a_mossa = zona()
check("V3 una forma spostata: la zona si rifà, è cambiata ed è quella calcolata da capo", conta["regioni"] >= 1
      and not uguali(a_mossa, area0) and uguali(a_mossa, zona_da_capo()), conta)
conta["regioni"] = 0
ed.undo()
app.processEvents()
check("V4 annulla: si rifà e torna quella di prima", conta["regioni"] >= 1 and uguali(zona(), area0), conta)
conta["regioni"] = 0
def rett(i):  # annulla ricrea le forme: si prendono sempre quelle di adesso
    return [x for x in ed.doc.shapes if isinstance(x, RectShape)][i]


ed.run("livello", lambda: setattr(rett(1), "layer", 3))
app.processEvents()
check("V5 una forma cambia livello: la zona si rifà (senza quella forma)", conta["regioni"] >= 1
      and punti(zona()) < punti(area0) and uguali(zona(), zona_da_capo()), (conta, punti(zona()), punti(area0)))
ed.undo()
app.processEvents()
conta["regioni"] = 0
ed.run("modo", lambda: setattr(ed.doc.layer(0), "mode", "line"))
app.processEvents()
check("V6 il livello passa a linea: la zona si rifà (vuota)", conta["regioni"] >= 1 and punti(zona()) == 0,
      (conta, punti(zona())))
ed.undo()
app.processEvents()
check("V7 annulla: zona di nuovo quella di prima", uguali(zona(), area0), punti(zona()))
conta["regioni"] = 0
ed.run("nascondi", lambda: setattr(rett(2), "hidden", True))
app.processEvents()
check("V8 una forma nascosta: la zona si rifà", conta["regioni"] >= 1 and punti(zona()) < punti(area0),
      (conta, punti(zona())))
ed.undo()
app.processEvents()

# guasto: geom_rev che non cresce più (come una cache che non si accorge dei cambiamenti)
vero_refresh = cm.ShapeItem.refresh


def refresh_guasto(self):
    rev = self.geom_rev
    vero_refresh(self)
    self.geom_rev = rev


cm.ShapeItem.refresh = refresh_guasto
ed.transform(QTransform.fromTranslate(0.0, 40.0), shapes=[rett(3)])
app.processEvents()
stantia = zona()
cm.ShapeItem.refresh = vero_refresh
check("G1 guasto: se la revisione della forma non cresce, la zona mostrata non è più quella vera (la prova V3 se ne "
      "accorgerebbe)", not uguali(stantia, zona_da_capo()))

# guasto: come la 0.23.18, ogni modifica butta via la zona
vero_rebuild = cm.FillItem.rebuild
cm.FillItem.rebuild = cm.FillItem.forza
conta["regioni"] = 0
t0 = time.perf_counter()
for v in (1600.0, 1700.0, 1800.0):
    cambia_velocita(v)
dt_prima = (time.perf_counter() - t0) / 3
cm.FillItem.rebuild = vero_rebuild
check("G2 guasto: con la zona buttata via a ogni modifica (come prima) i clic della velocità la rifanno tutti",
      conta["regioni"] == 3, conta)
print(f"     (un clic della velocità come prima: {dt_prima * 1000:.0f} ms; ora {dt * 1000:.0f} ms)")

fill_preview.regions = vere_regioni
w.editor.dirty = False
w.qs.setValue("autosave_pending", False)
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
