# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (Evoluzione2, 28/11/2026, con video): «Immagine ritagliata con contorno di taglio. Se vado in
Prepara foto e modifico contrasto o gamma e faccio Applica, l'immagine cambia dimensioni».

Che cosa succedeva: «Applica» rifaceva le misure della foto da capo: la larghezza dal numero della finestra (arrotondato
al decimo di millimetro) e l'altezza dalle proporzioni dei pixel. Una foto stirata a mano, o arrivata stirata da un SVG
(quella del video: 901 × 717 pixel, sul piano 116,33 × 96,26 mm), tornava alle proporzioni dei pixel (116,3 × 92,55):
3,7 mm in meno, fuori dal suo contorno di taglio. Anche una foto proporzionata si spostava di qualche centesimo.

Prove: (A) la foto del video, sola: tocco il contrasto, le misure e il posto restano identici; (B) ritagliata con una
forma e con il contorno da tagliare: foto, sagoma e contorno fermi; (C) foto proporzionata: ferma al millesimo;
(D) foto girata di 90° sul piano e molto stirata; (E) larghezza scritta nella finestra: vale quella, lo stiramento
resta; (F) ritaglio nuovo: l'altezza segue i pixel con lo stesso stiramento; (G) rotazione nella finestra; (H) la
finestra dice le misure vere; (I) Annulla; (J) foto in linee e riempimenti: stesse misure; (K) guasto messo apposta.
Uso: python tests/test_v236_foto_misure.py [classica|banco]
"""
import math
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
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from freelasercut.core.document import ImageShape, PathShape  # noqa: E402
from freelasercut.ui import dialogs_photo  # noqa: E402
from freelasercut.ui.dialogs_photo import PhotoDialog  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


w = MainWindow()
w.resize(1400, 900)
w.show()
spin(0.4)
ed = w.editor
doc = ed.doc
PX = (901, 717)  # i pixel della foto del video
VIDEO_TF = QTransform(0.9859, -0.005, 0.005, 1.0251, 60.0, 50.0)  # stirata come quella del video: 116,33 × 96,26 mm


def foto(tf, w_mm=118.0, h_mm=93.9, px=PX):
    """Piano pulito con una foto sola (rumore: niente di nessuno), su un livello di foto."""
    ed.clear_selection()
    for s in list(doc.shapes):
        doc.shapes.remove(s)
    arr = (np.random.default_rng(7).random((px[1], px[0])) * 255).astype(np.uint8)
    doc.images["prova"] = Image.fromarray(arr, "L")
    im = ImageShape("prova", w_mm, h_mm, layer=2)
    im.set_transform(QTransform(tf))
    doc.add(im)
    doc.layer(2).mode = "image"
    ed.changed.emit()
    spin(0.05)
    return im


def angoli(im, g=None):
    t = im.tf * (g.tf if g is not None else QTransform())
    return [(t.map(QPointF(x, y)).x(), t.map(QPointF(x, y)).y()) for x, y in ((0, 0), (im.w, 0), (im.w, im.h), (0, im.h))]


def lati(im):
    a = angoli(im)
    return math.dist(a[0], a[1]), math.dist(a[1], a[2])


def scarto(a, b):
    return max(abs(p - q) for pa, pb in zip(a, b) for p, q in zip(pa, pb))


def riquadro(s):
    b = s.bounds()
    return b.x(), b.y(), b.width(), b.height()


def prepara(target, gesto=None, scheda=0):
    """Apre Prepara foto sul bersaglio, tocca il contrasto (più il gesto chiesto) e preme Applica.
    -> le scritte della finestra viste prima di chiudere."""
    visto = {}

    def ex(self):
        self.show()
        spin(0.05)
        self.con.setValue(self.con.value() + 10)
        self.gam.setValue(self.gam.value() + 7)
        if gesto:
            gesto(self)
        self.tabs.setCurrentIndex(scheda)
        self._timer.stop()
        self._refresh()
        visto["larghezza"] = self.width_mm.value()
        visto["altezza"] = self.size_lab.text()
        visto["info"] = self.info.text()
        self._accept()
        return QDialog.Accepted

    vero = PhotoDialog.exec
    PhotoDialog.exec = ex
    try:
        ed.select([target])
        w.photo_dialog()
        spin(0.05)
    finally:
        PhotoDialog.exec = vero
    return visto


def la_foto(s):
    if isinstance(s, ImageShape):
        return s, None
    return [c for c in s.children if isinstance(c, ImageShape)][0], s


# ------------------------------------------------------------------ A. la foto del video, sola
print("A. La foto del video: tocco il contrasto e premo Applica")
im = foto(VIDEO_TF)
l0, a0 = lati(im), angoli(im)
check("A0 la foto di prova è quella del video: 116,33 × 96,26 mm con 901 × 717 pixel (stirata del 4%)",
      abs(l0[0] - 116.33) < 0.02 and abs(l0[1] - 96.26) < 0.02, l0)
v = prepara(im)
check("A1 dopo Applica la foto è larga e alta come prima (prima perdeva 3,7 mm in altezza)",
      abs(lati(im)[0] - l0[0]) < 1e-6 and abs(lati(im)[1] - l0[1]) < 1e-6, (l0, lati(im)))
check("A2 …e sta nello stesso posto, angolo per angolo", scarto(angoli(im), a0) < 1e-6, scarto(angoli(im), a0))
check("A3 la modifica però è arrivata: contrasto e gamma nuovi, foto preparata",
      im.contrast == 10 and abs(im.gamma - 1.07) < 1e-6 and doc.images.get(im.image_id) is not None)
check("A4 una seconda e una terza volta: ancora ferma (niente scivolamento a ogni Applica)",
      [prepara(im), prepara(im)] and scarto(angoli(im), a0) < 1e-6, scarto(angoli(im), a0))

# ------------------------------------------------------------------ B. ritagliata con una forma + contorno da tagliare
print("B. Ritagliata con una forma, con il contorno da tagliare")
im = foto(VIDEO_TF)
p = QPainterPath()
p.addEllipse(75, 60, 85, 75)
forma = PathShape(p, layer=1)
doc.add(forma)
ed.select([im, forma])
ok = ed.clip_photo()
spin(0.05)
g = doc.shapes[0]
ed.select([g])
ed.cut_outline(1.5)
spin(0.05)
g = next(s for s in doc.shapes if hasattr(s, "children") and any(isinstance(c, ImageShape) for c in s.children))
im, _ = la_foto(g)
from freelasercut.core import ops  # noqa: E402


def taglio(grp):
    """Il contorno da tagliare dentro il gruppo, come sta sul piano: (x, y, larghezza, altezza)."""
    out = []
    for c in grp.children:
        if getattr(c, "role", None) == ops.CUT_OUTLINE:
            b = (c.tf * grp.tf).mapRect(c.local_path().boundingRect())
            out.append((b.x(), b.y(), b.width(), b.height()))
    return out


a0, r0 = angoli(im, g), riquadro(g)
clip0 = [[[tuple(q) for q in anello] for anello in pezzo] for pezzo in im.clip]
contorni0 = taglio(g)
piano0 = [(im.tf * g.tf).map(QPointF(*clip0[0][0][0])).x(), (im.tf * g.tf).map(QPointF(*clip0[0][0][0])).y()]
check("B0 la foto è ritagliata con la forma e ha il suo contorno da tagliare, 1,5 mm più largo dell'ovale",
      ok and im.clip and len(contorni0) == 1 and abs(contorni0[0][2] - 88.0) < 0.3 and abs(contorni0[0][3] - 78.0) < 0.3,
      (ok, contorni0))
prepara(g)
g2 = next(s for s in doc.shapes if hasattr(s, "children") and any(isinstance(c, ImageShape) for c in s.children))
im2, _ = la_foto(g2)
check("B1 dopo Applica il gruppo ha le stesse misure e lo stesso posto (nel video 116,35 × 96,63 → 116,32 × 92,93)",
      max(abs(x - y) for x, y in zip(riquadro(g2), r0)) < 1e-6, (r0, riquadro(g2)))
check("B2 la foto dentro il gruppo non si è mossa né ristretta", scarto(angoli(im2, g2), a0) < 1e-6)
piano1 = [(im2.tf * g2.tf).map(QPointF(*im2.clip[0][0][0])).x(), (im2.tf * g2.tf).map(QPointF(*im2.clip[0][0][0])).y()]
check("B3 la sagoma del ritaglio è rimasta dov'era sul piano", max(abs(x - y) for x, y in zip(piano0, piano1)) < 1e-6
      and len(im2.clip) == len(clip0))
check("B4 il contorno da tagliare è rimasto dov'era: foto e taglio combaciano ancora",
      len(taglio(g2)) == 1 and max(abs(x - y) for x, y in zip(taglio(g2)[0], contorni0[0])) < 1e-6, taglio(g2))

# ------------------------------------------------------------------ C. foto proporzionata
print("C. Foto proporzionata ai suoi pixel")
im = foto(QTransform.fromTranslate(40, 30), 116.32, 116.32 * PX[1] / PX[0])
a0 = angoli(im)
prepara(im)
check("C1 ferma al millesimo (prima la larghezza diventava 116,3: due centesimi in meno a ogni passaggio)",
      scarto(angoli(im), a0) < 1e-6, scarto(angoli(im), a0))

# ------------------------------------------------------------------ D. girata sul piano e molto stirata
print("D. Foto girata di 90° sul piano e molto stirata (come le altre del progetto di Evo)")
im = foto(QTransform(0.0, 0.3728, -2.7181, 0.0, 180.0, 60.0), 118.01, 43.11, px=(377, 1000))
a0, l0 = angoli(im), lati(im)
prepara(im)
check("D1 ferma: stesse misure (44,0 × 117,2 mm) e stesso posto", scarto(angoli(im), a0) < 1e-6
      and abs(l0[0] - 44.0) < 0.05 and abs(l0[1] - 117.18) < 0.05, (l0, scarto(angoli(im), a0)))
im = foto(QTransform().translate(100, 80).rotate(33).scale(1.3, 0.8), 60.0, 45.0, px=(400, 300))
a0 = angoli(im)
prepara(im)
check("D2 inclinata di 33° e stirata: ferma", scarto(angoli(im), a0) < 1e-6, scarto(angoli(im), a0))

# ------------------------------------------------------------------ E. larghezza scritta nella finestra
print("E. Larghezza scritta nella finestra")
im = foto(VIDEO_TF)
l0 = lati(im)
c0 = im.tf.map(QPointF(im.w / 2, im.h / 2))
prepara(im, lambda d: d.width_mm.setValue(80.0))
l1 = lati(im)
c1 = im.tf.map(QPointF(im.w / 2, im.h / 2))
check("E1 scrivo 80 mm: la foto diventa larga 80", abs(l1[0] - 80.0) < 1e-6, l1)
check("E2 …e resta stirata come prima (stesso rapporto fra altezza e larghezza), attorno allo stesso centro",
      abs(l1[1] / l1[0] - l0[1] / l0[0]) < 1e-9 and math.dist((c0.x(), c0.y()), (c1.x(), c1.y())) < 1e-6,
      (l1[1] / l1[0], l0[1] / l0[0]))
im = foto(QTransform.fromTranslate(40, 30), 100.0, 100.0 * PX[1] / PX[0])
prepara(im, lambda d: d.width_mm.setValue(60.0))
check("E3 foto proporzionata, larghezza scritta: altezza dalle proporzioni dei pixel, come sempre",
      abs(lati(im)[0] - 60.0) < 1e-6 and abs(lati(im)[1] - 60.0 * PX[1] / PX[0]) < 1e-6, lati(im))

# ------------------------------------------------------------------ F. ritaglio nuovo
print("F. Ritaglio nuovo nella finestra")
im = foto(VIDEO_TF)
l0 = lati(im)
k = (l0[1] / l0[0]) / (PX[1] / PX[0])
prepara(im, lambda d: d._set_crop((0.1, 0.0, 0.7, 1.0)))
px_w, px_h = round(0.7 * PX[0]) - round(0.1 * PX[0]), PX[1]
l1 = lati(im)
check("F1 ritaglio più stretto: la larghezza resta quella della foto, l'altezza segue i pixel rimasti",
      abs(l1[0] - l0[0]) < 1e-6 and abs(l1[1] - l0[0] * px_h / px_w * k) < 1e-3, (l1, l0[0] * px_h / px_w * k))
check("F2 …con lo stesso stiramento di prima (non torna alle proporzioni dei pixel)", abs(k - 1) > 0.03
      and abs((l1[1] / l1[0]) / (px_h / px_w) - k) < 1e-4, k)
im = foto(QTransform.fromTranslate(40, 30), 100.0, 100.0 * PX[1] / PX[0])
prepara(im, lambda d: d._set_crop((0.1, 0.0, 0.7, 1.0)))
check("F3 foto proporzionata ritagliata: come sempre (larga uguale, alta secondo i pixel rimasti)",
      abs(lati(im)[0] - 100.0) < 1e-6 and abs(lati(im)[1] - 100.0 * px_h / px_w) < 1e-3, lati(im))

# ------------------------------------------------------------------ G. rotazione nella finestra
print("G. Rotazione nella finestra")
im = foto(QTransform.fromTranslate(40, 30), 100.0, 100.0 * PX[1] / PX[0])
prepara(im, lambda d: d._rot(90))
check("G1 foto proporzionata girata di 90°: larga uguale, alta secondo i pixel girati (come sempre)",
      abs(lati(im)[0] - 100.0) < 1e-6 and abs(lati(im)[1] - 100.0 * PX[0] / PX[1]) < 1e-3, lati(im))
im = foto(VIDEO_TF)
l0 = lati(im)
k = (l0[1] / l0[0]) / (PX[1] / PX[0])
prepara(im, lambda d: d._rot(90))
l1 = lati(im)
check("G2 foto stirata girata di 90°: lo stiramento gira con lei (il soggetto resta deformato allo stesso modo)",
      abs(l1[0] - l0[0]) < 1e-6 and abs((l1[1] / l1[0]) / (PX[0] / PX[1]) - 1 / k) < 1e-4, (l1, k))
a1 = angoli(im)
prepara(im)
check("G3 riaperta dopo la rotazione e toccato solo il contrasto: ferma", scarto(angoli(im), a1) < 1e-6)

# ------------------------------------------------------------------ H. la finestra dice le misure vere
print("H. La finestra dice le misure vere")
im = foto(VIDEO_TF)
v = prepara(im)
check("H1 nella finestra larghezza 116,3 e altezza 96,3 mm: quelle che la foto ha sul piano (prima diceva 92,5)",
      abs(v["larghezza"] - 116.3) < 1e-6 and "96.3" in v["altezza"].replace(",", ".")
      and "96.3" in v["info"].replace(",", "."), v)

# ------------------------------------------------------------------ I. Annulla
print("I. Annulla")
im = foto(VIDEO_TF)
a0, id0 = angoli(im), im.image_id
prepara(im, lambda d: d.width_mm.setValue(70.0))
check("I0 con la larghezza scritta le misure cambiano davvero", abs(lati(im)[0] - 70.0) < 1e-6)
ed.undo()
spin(0.05)
im = next(s for s in doc.shapes if isinstance(s, ImageShape))
check("I1 Annulla riporta misure, posto e foto di prima", scarto(angoli(im), a0) < 1e-6 and im.image_id == id0
      and im.contrast == 0)

# ------------------------------------------------------------------ J. foto in linee e riempimenti
print("J. Foto in linee e riempimenti")
arr = np.full((300, 400), 255, np.uint8)
arr[60:240, 80:320] = 0
im = foto(QTransform(1.3, 0.0, 0.0, 0.8, 50.0, 40.0), 60.0, 45.0, px=(400, 300))
doc.images["prova"] = Image.fromarray(arr, "L")
im.invalidate()
box0 = riquadro(im)
prepara(im, lambda d: d.v_keep.setChecked(True), scheda=1)
nuovi = [s for s in doc.shapes if isinstance(s, PathShape)]
if nuovi:
    x0 = min(riquadro(s)[0] for s in nuovi)
    y0 = min(riquadro(s)[1] for s in nuovi)
    x1 = max(riquadro(s)[0] + riquadro(s)[2] for s in nuovi)
    y1 = max(riquadro(s)[1] + riquadro(s)[3] for s in nuovi)
    # il rettangolo nero occupa il 60% dei due lati della foto, al centro (il ricalco lo arrotonda di qualche mm).
    # Con il calcolo di prima le linee uscivano alte 35 mm su una foto alta 36: una volta e mezza il soggetto
    check("J1 le linee ricavate dalla foto stirata sono stirate come lei (stanno sopra il soggetto)",
          abs((x1 - x0) - 0.6 * box0[2]) < 4.0 and abs((y1 - y0) - 0.6 * box0[3]) < 3.0
          and abs((x0 + x1) / 2 - (box0[0] + box0[2] / 2)) < 1.0 and abs((y0 + y1) / 2 - (box0[1] + box0[3] / 2)) < 1.0,
          ((x1 - x0, y1 - y0), (0.6 * box0[2], 0.6 * box0[3])))
else:
    check("J1 la foto di prova diventa linee e riempimenti", False, "nessun tracciato creato")

# ------------------------------------------------------------------ K. guasto messo apposta
print("K. Guasto messo apposta")
vera = PhotoDialog.target_size


def vecchia(self, processed):  # com'era fino alla 0.23.5
    w_ = self.width_mm.value()
    return w_, w_ * processed.height / max(processed.width, 1)


PhotoDialog.target_size = vecchia
im = foto(VIDEO_TF)
l0, a0 = lati(im), angoli(im)
prepara(im)
check("K1 con il calcolo di prima la foto del video perde 3,7 mm in altezza: le prove A1 e B1 lo vedrebbero",
      3.5 < l0[1] - lati(im)[1] < 3.9 and scarto(angoli(im), a0) > 1.0, (l0, lati(im)))
PhotoDialog.target_size = vera
im = foto(VIDEO_TF)
a0 = angoli(im)
prepara(im)
check("K2 rimesso a posto: ferma", scarto(angoli(im), a0) < 1e-6)
check("K3 lo stiramento si misura su ritaglio e rotazione di partenza (foto intera, 0°: 1,0438 per quella del video)",
      abs(PhotoDialog._stretch_now(Image.new("L", PX), dialogs_photo.photo.PhotoSettings(), (116.33, 96.26))
          - (96.26 / 116.33) / (PX[1] / PX[0])) < 1e-9
      and PhotoDialog._stretch_now(Image.new("L", PX), dialogs_photo.photo.PhotoSettings(), (0.0, 5.0)) == 1.0)

ed.dirty = False
w.qs.setValue("autosave_pending", False)
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
