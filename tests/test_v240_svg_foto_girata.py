# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.24.0 (Evoluzione2): le foto girate negli SVG. Salvando un disegno in SVG una foto girata di 90° veniva
scritta dritta e stirata; aprendo un SVG con una foto girata la rotazione si perdeva.

La foto di prova ha quattro quarti di grigio diverso: si controlla dove finisce ogni quarto, non solo il riquadro.
A salvataggio, letto da un altro disegnatore di SVG (Qt); B apertura di SVG scritti da altri; C andata e ritorno;
D foto dritte: file identico a prima; E gruppi e ritaglio; X guasto voluto.
Uso: python tests/test_v240_svg_foto_girata.py
"""
import base64
import io
import math
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtCore import QPointF, QRectF  # noqa: E402
from PySide6.QtGui import QImage, QPainter, QTransform  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from PIL import Image  # noqa: E402

from freelasercut.core import io_formats  # noqa: E402
from freelasercut.core.document import Document, GroupShape, ImageShape  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, "" if cond else info, flush=True)


TMP = tempfile.mkdtemp()
GRIGI = {(0.25, 0.75): 20, (0.75, 0.75): 90, (0.25, 0.25): 160, (0.75, 0.25): 230}  # (x, y in su) -> grigio
foto = Image.new("L", (80, 40))
for (fx, fy), g in GRIGI.items():
    foto.paste(g, (int((fx - 0.25) * 80), int((0.75 - fy) * 40), int((fx + 0.25) * 80), int((1.25 - fy) * 40)))
W, H = 60.0, 30.0
CASI = {
    "0°": QTransform(), "90°": QTransform().rotate(90), "180°": QTransform().rotate(180),
    "270°": QTransform().rotate(270), "30°": QTransform().rotate(30),
    "specchio orizzontale": QTransform(-1, 0, 0, 1, 0, 0), "specchio verticale": QTransform(1, 0, 0, -1, 0, 0),
    "specchio e 90°": QTransform(-1, 0, 0, 1, 0, 0) * QTransform().rotate(90),
    "90° e stirata": QTransform().rotate(90) * QTransform.fromScale(1.5, 0.7),
    "inclinata": QTransform(1, 0, 0.4, 1, 0, 0),
}


def nuovo(tf, w=W, h=H):
    doc = Document()
    doc.images["f"] = foto.copy()
    s = ImageShape("f", w, h, layer=0)
    s.set_transform(tf * QTransform.fromTranslate(100, 80))
    doc.shapes.append(s)
    return doc, s


def quarti(doc, shapes, r=None):
    """Dove sta ogni quarto di grigio, in mm dall'angolo in basso a sinistra dell'ingombro: {grigio: (x, y)}."""
    s, tf = next(iter(shapes[0].leaves()))
    r = r or shapes[0].bounds()
    img = doc.images[s.image_id].convert("L")
    out = {}
    for fx in (0.25, 0.75):
        for fy in (0.25, 0.75):
            p = tf.map(QPointF(fx * s.w, fy * s.h))
            out[img.getpixel((int(fx * img.width), int((1 - fy) * img.height)))] = (p.x() - r.left(), p.y() - r.top())
    return out


def uguali(a, b, tol=0.02):
    return a.keys() == b.keys() and all(math.dist(a[g], b[g]) <= tol for g in a)


def disegna(path, r, ppm=8):
    ren = QSvgRenderer(path)
    im = QImage(round(r.width() * ppm), round(r.height() * ppm), QImage.Format.Format_RGB32)
    im.fill(0xFFFFFFFF)
    p = QPainter(im)
    ren.render(p, QRectF(0, 0, im.width(), im.height()))
    p.end()
    return im


def letto(im, r, posti):
    """I grigi trovati nel disegno nei posti attesi (mm, y in su)."""
    kx, ky = im.width() / r.width(), im.height() / r.height()
    return {g: im.pixelColor(int(x * kx), int((r.height() - y) * ky)).red() for g, (x, y) in posti.items()}


for nome, tf in CASI.items():
    doc, s = nuovo(tf)
    path = os.path.join(TMP, "a.svg")
    io_formats.export_svg(doc.shapes, doc, path)
    posti, r = quarti(doc, doc.shapes), s.bounds()
    v = letto(disegna(path, r), r, posti)
    check(f"A salvata {nome}: ogni quarto è al suo posto", all(abs(g - x) <= 3 for g, x in v.items()), v)
    d2 = Document()
    forme = io_formats.import_svg(path, d2)
    r2 = forme[0].bounds()
    check(f"C andata e ritorno {nome}: stessi quarti", uguali(quarti(d2, forme), posti), (quarti(d2, forme), posti))
    check(f"C andata e ritorno {nome}: stesso ingombro", abs(r2.width() - r.width()) < 0.02
          and abs(r2.height() - r.height()) < 0.02, (r2, r))
    leaf, tl = next(iter(forme[0].leaves()))
    check(f"C andata e ritorno {nome}: nessuno specchio nella trasformazione", tl.determinant() > 0)

b = io.BytesIO()
foto.save(b, "PNG")
DATI = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def altrui(corpo, box="0 0 200 200"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="200mm" '
            f'height="200mm" viewBox="{box}">{corpo}</svg>')


IMG = f'<image {{0}} width="60" height="30" preserveAspectRatio="none" xlink:href="{DATI}"/>'
ESTERNI = {
    "rotate(90)": IMG.format('x="50" y="-90" transform="rotate(90)"'),
    "rotate(-90)": IMG.format('x="-120" y="60" transform="rotate(-90)"'),
    "matrix(0,1,-1,0)": IMG.format('x="50" y="-90" transform="matrix(0,1,-1,0,3,4)"'),
    "gruppo girato": '<g transform="translate(20 10) rotate(90 60 60)">' + IMG.format('x="40" y="50"') + "</g>",
    "rotate(25)": IMG.format('x="70" y="20" transform="rotate(25)"'),
    "scale(-1,1)": IMG.format('x="-120" y="60" transform="scale(-1,1)"'),
    "dritta": IMG.format('x="70" y="20"'),
    "dritta, proporzioni della foto": f'<image x="20" y="20" width="60" height="60" xlink:href="{DATI}"/>',
    "90°, proporzioni della foto": f'<image x="20" y="-90" width="60" height="60" transform="rotate(90)" xlink:href="{DATI}"/>',
}
# il disegnatore di Qt non rispetta le proporzioni di partenza: per confronto si disegna il posto già calcolato
PARI = {"dritta, proporzioni della foto": IMG.format('x="20" y="35"'),
        "90°, proporzioni della foto": IMG.format('x="20" y="-75" transform="rotate(90)"')}
for nome, corpo in ESTERNI.items():
    path = os.path.join(TMP, "b.svg")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(altrui(corpo))
    d = Document()
    forme = io_formats.import_svg(path, d)
    pagina = QRectF(0, 0, 200, 200)
    if nome in PARI:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(altrui(PARI[nome]))
    im = disegna(path, pagina)
    # l'importazione porta il disegno nell'angolo: si ritrova il suo posto dal riquadro disegnato
    xs = [(x, y) for y in range(0, im.height(), 2) for x in range(0, im.width(), 2) if im.pixelColor(x, y).red() < 250]
    x0, y1 = min(x for x, _ in xs) / 8, 200 - max(y for _, y in xs) / 8
    posti = {g: (x + x0, y + y1) for g, (x, y) in quarti(d, forme).items()}
    v = letto(im, pagina, posti)
    check(f"B aperta «{nome}»: ogni quarto è al suo posto", len(v) == 4 and all(abs(g - x) <= 3 for g, x in v.items()), v)
    leaf, tl = next(iter(forme[0].leaves()))
    lx, ly = leaf.w * math.hypot(tl.m11(), tl.m12()), leaf.h * math.hypot(tl.m21(), tl.m22())
    check(f"B aperta «{nome}»: non deformata (60 × 30 mm)", abs(lx - 60) < 0.05 and abs(ly - 30) < 0.05, (lx, ly))

doc, s = nuovo(QTransform())
path = os.path.join(TMP, "d.svg")
io_formats.export_svg(doc.shapes, doc, path)
testo = open(path, encoding="utf-8").read()
check("D foto dritta: scritta come prima, senza trasformazione",
      '<image x="0.000" y="0.000" width="60.000" height="30.000" preserveAspectRatio="none" xlink:href=' in testo
      and "transform" not in testo)

doc, s = nuovo(QTransform())
g = GroupShape([s], layer=0)
g.apply(QTransform().rotate(90))
io_formats.export_svg([g], doc, path)
posti, r = quarti(doc, [g]), g.bounds()
v = letto(disegna(path, r), r, posti)
check("E foto in un gruppo girato di 90°", all(abs(a - x) <= 3 for a, x in v.items()), v)
doc, s = nuovo(QTransform().rotate(90))
s.clip = [[[[0, 0], [W / 2, 0], [W / 2, H], [0, H]]]]  # solo la metà sinistra della foto
io_formats.export_svg(doc.shapes, doc, path)
posti, r = quarti(doc, doc.shapes), s.bounds()
im = disegna(path, r)
v = letto(im, r, {a: p for a, p in posti.items() if a in (20, 160)})
check("E foto ritagliata e girata: la parte tenuta è al suo posto", all(abs(a - x) <= 3 for a, x in v.items()), v)

vero = io_formats._svg_image_shape
io_formats._svg_image_shape = lambda *a: None  # com'era prima: solo il riquadro
doc, s = nuovo(QTransform().rotate(90))
io_formats.export_svg(doc.shapes, doc, path)
d2 = Document()
forme = io_formats.import_svg(path, d2)
io_formats._svg_image_shape = vero
check("X guasto voluto: senza la correzione la foto torna dritta e stirata", not uguali(quarti(d2, forme), quarti(doc, doc.shapes)))

print(f"{sum(results)}/{len(results)} superati")
sys.exit(0 if all(results) else 1)
