# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Ale, 30/11 18:38: «la zona vietata, una volta realizzata sul piatto, deve essere spostabile sullo
stesso tramite mouse»; 18:45: maniglie per allargarla, niente calamita). Con il mouse sul piano:
- da dentro si sposta, dalle maniglie agli angoli si allarga o stringe (il cerchio resta un cerchio);
- la zona della macchina va nel profilo (salvato), quella del progetto nel progetto (da salvare);
- «Annulla» la rimette com'era; una forma del disegno sopra la zona vince il clic;
- niente spostamenti durante un lavoro; solo con lo strumento Selezione; piano ruotato e assi invertiti.
Uso: python tests/test_v2310_zone_mouse.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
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


from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut.core import zona as Z  # noqa: E402
from freelasercut.ui import zone_ui  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = MainWindow()
w.resize(1300, 850)
w.show()
spin(0.4)
cv, p = w.canvas, w.profile
vp = cv.viewport()
salvati = []
p.save = lambda *a, **k: salvati.append([dict(z) for z in p.zones])


def view(x, y):
    v = cv.bed_to_view_tf().map(QPointF(x, y))
    return v.toPoint()


def trascina(a, b, passi=6):
    """Trascina con il tasto sinistro dal punto a al punto b (mm sul piano), come la mano."""
    spin(0.15)  # la vista si sistema (banner che compare o sparisce, piano ruotato)
    va, vb = view(*a), view(*b)
    QTest.mouseMove(vp, va)
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, va)
    for i in range(1, passi + 1):
        pt = va + (vb - va) * i / passi
        QTest.mouseMove(vp, pt)
        spin(0.01)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, vb)
    spin(0.05)


def box(z):
    return zone_ui._riquadro_piano(p, z)


def vicino(a, b, tol=None):
    """Uguali a meno dell'arrotondamento al pixel del mouse (due punti: partenza e arrivo)."""
    tol = max(0.3, cv.px(1.5)) if tol is None else tol
    return all(abs(u - v) <= tol for u, v in zip(a, b))


def zone():
    return zone_ui.zone_attive(w)


w._zg_cache = None
p.zones = [{"forma": "rett", "x": 100, "y": 100, "w": 40, "h": 30, "nome": "morsetto"}]
w.editor.doc.zones = [{"forma": "cerchio", "x": 250, "y": 150, "w": 30, "h": 30, "nome": "vite"}]
cv.set_tool("select")
cv.viewport().update()
spin(0.2)
check("A0 il piano ha chi sposta le zone", isinstance(cv.zone_editor, zone_ui.Trascina))

# ------------------------------------------------------------------ spostare
r0 = box(zone()[0][0])
trascina((120, 115), (150, 135))
r1 = box(zone()[0][0])
check("A1 trascinata da dentro: la zona della macchina si sposta di quanto si sposta il mouse (+30, +20)",
      vicino(r1, (r0[0] + 30, r0[1] + 20, r0[2] + 30, r0[3] + 20)), (r0, r1))
check("A2 stessa misura, nome tenuto", abs((r1[2] - r1[0]) - 40) < 0.01 and zone()[0][0]["nome"] == "morsetto")
check("A3 salvata nel profilo (una volta sola, al rilascio)", len(salvati) == 1 and vicino(
      box(Z.pulisci(salvati[0])[0]), r1), salvati)
check("A4 sul piano compare «Annulla»", any("Annulla" in w.banner_buttons.itemAt(i).widget().text()
                                            for i in range(w.banner_buttons.count())))
w._zone_trascina.annulla_ultima()
check("A5 «Annulla» la rimette com'era (e la salva così)", vicino(box(zone()[0][0]), r0) and len(salvati) == 2)

# ------------------------------------------------------------------ allargare
x0, y0, x1, y1 = box(zone()[0][0])
trascina((x1, y1), (x1 + 20, y1 + 10))
r2 = box(zone()[0][0])
check("B1 dalla maniglia in alto a destra: si allarga, l'angolo opposto resta fermo",
      vicino(r2, (x0, y0, x1 + 20, y1 + 10)), r2)
trascina((r2[0], r2[1]), (r2[2] + 30, r2[1] + 5))
r3 = box(zone()[0][0])
check("B2 maniglia portata oltre l'angolo opposto: la zona si gira, mai rovesciata o vuota",
      r3[2] > r3[0] and r3[3] > r3[1] and vicino((r3[0], r3[3]), (r2[2], r2[3])), r3)
trascina((r3[2], r3[3]), (r3[0] + 0.01, r3[1] + 0.01))
r4 = box(zone()[0][0])
check("B3 stretta fino a niente: resta della misura minima", r4[2] - r4[0] >= Z.MIN_MM - 1e-6
      and r4[3] - r4[1] >= Z.MIN_MM - 1e-6, r4)
check("B4 il profilo ha sempre una zona valida (pulisci la tiene)", len(Z.pulisci(p.zones)) == 1)

# ------------------------------------------------------------------ cerchio del progetto
c0 = box(zone()[1][0])
w.editor.dirty = False
trascina(((c0[0] + c0[2]) / 2, (c0[1] + c0[3]) / 2), ((c0[0] + c0[2]) / 2 - 50, (c0[1] + c0[3]) / 2))
c1 = box(zone()[1][0])
check("C1 cerchio del progetto spostato: nel progetto (da salvare), non nel profilo",
      vicino(c1, (c0[0] - 50, c0[1], c0[2] - 50, c0[3])) and w.editor.dirty and len(p.zones) == 1
      and w.editor.doc.zones[0]["forma"] == "cerchio", (c0, c1, w.editor.dirty, len(p.zones)))
trascina((c1[2], c1[3]), (c1[2] + 20, c1[3] + 5))
zc = zone()[1][0]
check("C2 cerchio allargato: resta un cerchio (lato più lungo, 50 mm)", zc["forma"] == "cerchio"
      and abs(zc["w"] - 50) < 0.6 and zc["w"] == zc["h"], zc)

# ------------------------------------------------------------------ forma sopra, strumento, lavoro
from freelasercut.core.document import RectShape  # noqa: E402

p.zones = [{"forma": "rett", "x": 100, "y": 100, "w": 40, "h": 30, "nome": "morsetto"}]
zr = box(zone()[0][0])
mid = ((zr[0] + zr[2]) / 2, (zr[1] + zr[3]) / 2)
s = RectShape(6, 6)
s.tf.translate(mid[0] - 3, mid[1] - 3)
w.editor.add([s])
cv.sync()
spin(0.2)
prima = box(zone()[0][0])
hit = cv.hit_shape(QPointF(*mid)) is not None
trascina(mid, (mid[0] + 40, mid[1]))
check("D1 una forma del disegno sopra la zona: il clic è della forma, la zona non si muove",
      hit and vicino(box(zone()[0][0]), prima), (hit, prima, box(zone()[0][0])))
w.editor.doc.shapes.clear()
cv.sync()
spin(0.2)
zr = box(zone()[0][0])
mid = ((zr[0] + zr[2]) / 2, (zr[1] + zr[3]) / 2)
w.ctl._job_active = True
trascina(mid, (mid[0] + 40, mid[1]))
check("D2 durante un lavoro non si sposta (e lo dice)", vicino(box(zone()[0][0]), zr)
      and "non si spostano" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
w.ctl._job_active = False
cv.set_tool(next(k for k in cv.tools if "measure" in k or "misura" in k))
n_forme = len(w.editor.doc.shapes)
trascina(mid, (mid[0] + 40, mid[1]))
check("D3 con un altro strumento il trascinamento non prende la zona", vicino(box(zone()[0][0]), zr))
w.editor.doc.shapes[n_forme:] = []
cv.set_tool("select")
cv.sync()
spin(0.1)

# ------------------------------------------------------------------ piano ruotato e assi invertiti
for rot, ix in ((1, False), (2, True), (3, False)):
    p.view_rot = rot
    p.invert_x = ix
    w._zg_cache = None
    cv.viewport().update()
    spin(0.1)
    rr = box(zone()[0][0])
    mid = ((rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2)
    trascina(mid, (mid[0] + 15, mid[1] - 10))
    r5 = box(zone()[0][0])
    check(f"E{rot} piano ruotato di {rot * 90}°{' e X invertito' if ix else ''}: la zona segue il mouse",
          vicino(r5, (rr[0] + 15, rr[1] - 10, rr[2] + 15, rr[3] - 10)), (rr, r5))
p.view_rot, p.invert_x = 0, False
w._zg_cache = None

# ------------------------------------------------------------------ guasti voluti
vero = zone_ui._da_piano
zone_ui._da_piano = lambda pp, z, r: dict(z)  # guasto: il nuovo riquadro non arriva alla zona
rr = box(zone()[0][0])
mid = ((rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2)
trascina(mid, (mid[0] + 25, mid[1]))
check("F1 guasto voluto «la zona non cambia»: A1 se ne accorgerebbe", vicino(box(zone()[0][0]), rr))
zone_ui._da_piano = vero
cv.zone_editor = None
trascina(mid, (mid[0] + 25, mid[1]))
check("F2 guasto voluto «piano non collegato»: A1 se ne accorgerebbe", vicino(box(zone()[0][0]), rr))
cv.zone_editor = w._zone_trascina

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
