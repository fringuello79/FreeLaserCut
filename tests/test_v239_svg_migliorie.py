# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9: tre migliorie delle sfumature SVG lasciate aperte nella 0.23.8 (Ale: «implementiamo, controllo insieme a
Evo»). Misurate prima di toccare il codice, contro rsvg-convert (differenza media su 255 toni):
- regola di riempimento «nonzero» (quella di partenza dell'SVG): sottopercorsi nello stesso verso o figure che si
  intrecciano uscivano con il foro vuoto (32 toni di media, 83 la stella); ora 0,01;
- contorno con la sfumatura: la lettura lo dava per nero, la figura finiva su C00 e veniva **riempita tutta di nero**
  (137 toni, 151 468 punti bruciati dove il disegno è bianco); ora è la sua fascia sfumata (0,26, nessun punto
  bruciato sul bianco);
- grigio mezzo trasparente sopra un grigio pieno: schiariva verso il bianco anche dove sotto c'era il grigio (24 toni);
  ora si mescola con il grigio sotto (0,01).

A  nonzero: casi che cambiano, casi che non devono cambiare (verso opposto come Inkscape, evenodd scritto nel file,
   in CSS, nel gruppo), logo nero con contorno nero; B  contorni sfumati: larghi, tratteggiati, angoli, scala diversa in
   X e Y, linee aperte, trasparenza, sopra un riempimento sfumato, campione di colore, troppo sottili (linea su C01 e
   avviso); C  grigi trasparenti sopra grigi: uno, due in fila, su grigio e sfumatura insieme, senza niente sotto;
D  file senza queste cose: forme identiche a prima; G  guasti messi apposta; T  traduzioni.
Uso: python tests/test_v239_svg_migliorie.py [classica|banco]
"""
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtCore import QByteArray, QRectF  # noqa: E402
from PySide6.QtGui import QImage, QPainter, QTransform  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.core import gcode, geom, io_formats, ops, photo_clip, svg_gradient  # noqa: E402
from freelasercut.core.document import Document, ImageShape, PathShape, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

UI = os.environ["FLC_UI"]
RSVG = shutil.which("rsvg-convert")
R = 10  # punti per mm del confronto
W, H = 100, 60  # pagina di prova, mm
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "")


def page(body, w=W, h=H, vb=None):
    vb = vb or f"0 0 {w} {h}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}mm" '
            f'height="{h}mm" viewBox="{vb}">{body}</svg>').encode()


def imp(svg, doc=None, normalize=True):
    """-> (documento, forme, foglie). normalize=False: le forme restano dove sono nella pagina (x = X, y = −Y)."""
    doc = doc or Document()
    keep = io_formats._normalize
    if not normalize:
        io_formats._normalize = lambda s: s
    try:
        io_formats.LAST_NOTE = ""
        shapes = io_formats.import_svg(svg, doc)
    finally:
        io_formats._normalize = keep
    return doc, shapes, [l for s in shapes for l, _ in s.leaves()]


def photos(leaves):
    return [l for l in leaves if isinstance(l, ImageShape)]


def sig(leaves):
    return [(type(l).__name__, l.layer, getattr(l, "gray", None),
             [round(v, 3) for v in l.bounds().getRect()]) for l in leaves]


def ref_qt(svg, w=W, h=H):
    r = QSvgRenderer(QByteArray(svg))
    img = QImage(int(w * R), int(h * R), QImage.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)
    r.render(p, QRectF(0, 0, img.width(), img.height()))
    p.end()
    a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width()]
    a = a.astype(np.float32)  # byte B, G, R, A: il chiaro-scuro con gli stessi pesi usati per le foto
    return np.round(0.114 * a[..., 0] + 0.587 * a[..., 1] + 0.299 * a[..., 2])


def ref_rsvg(svg, w=W, h=H):
    path = os.path.join(TMP, "rif.svg")
    with open(path, "wb") as fh:
        fh.write(svg)
    out = subprocess.run([RSVG, "-w", str(int(w * R)), "-h", str(int(h * R)), "-b", "white", path],
                         capture_output=True, check=True).stdout
    return np.asarray(Image.open(io.BytesIO(out)).convert("L")).astype(np.float32)


def burn(svg, w=W, h=H, doc=None, force=True, profile=None, levels=256):
    """Importa, mette la pagina sul piano e genera il G-code. -> (chiarezza incisa 0..255 punto per punto, 255 = non
    inciso; documento; foglie; lavoro). force: potenze 0–100 % su tutti i livelli, così chiarezza = 255·(1 − S/Smax)."""
    doc, shapes, leaves = imp(svg, doc, normalize=False)
    ops.transform_all(shapes, QTransform.fromTranslate(0, h))  # in alto a sinistra della pagina = (0, h) sul piano
    for s in shapes:
        doc.add(s)
    for leaf in leaves:
        if isinstance(leaf, ImageShape):
            doc.layer(leaf.layer).mode = "image"  # come fa la finestra dopo l'importazione
        if force:
            cs = doc.layer(leaf.layer)
            cs.power_min, cs.power_max, cs.speed = 0.0, 100.0, 3000.0
    prof = profile or MachineProfile()
    prof.bed_x, prof.bed_y = max(prof.bed_x, w + 20), max(prof.bed_y, h + 20)
    opts = gcode.JobOptions()
    opts.gray_levels = levels
    job = gcode.generate(doc, prof, opts)
    S = np.zeros((int(h * R), int(w * R)), np.float32)
    x = y = s = 0.0
    g = 0
    for line in job.lines:
        if line.startswith(";"):
            continue
        m = re.match(r"G([01])\b", line)
        if m:
            g = int(m.group(1))
        mx, my, ms = re.search(r"X(-?[\d.]+)", line), re.search(r"Y(-?[\d.]+)", line), re.search(r"S(-?[\d.]+)", line)
        nx, ny = (float(mx.group(1)) if mx else x), (float(my.group(1)) if my else y)
        if ms:
            s = float(ms.group(1))
        if g == 1 and s > 0 and (mx or my) and abs(ny - y) < 1e-6:
            row = int(math.floor((h - y) * R))
            ja, jb = sorted((int(round(x * R)), int(round(nx * R))))
            if 0 <= row < S.shape[0]:
                S[row, max(0, ja):max(0, jb)] = np.maximum(S[row, max(0, ja):max(0, jb)], s)
        x, y = nx, ny
    return 255.0 * (1.0 - S / prof.s_max), doc, leaves, job


def smooth(ref, lim=10):
    """Punti lontani dai bordi (dove due programmi arrotondano in modo diverso): nei 5×5 attorno il tono cambia poco."""
    k = np.ones((5, 5), np.uint8)
    return (cv2.dilate(ref, k) - cv2.erode(ref, k)) <= lim


def versus(a, b):
    """Laser (b) contro riferimento (a). -> [media e 99,5° percentile della differenza nei punti lisci incisi, punti
    bruciati dove il riferimento è bianco, quota di punti incisi confrontati]."""
    m = smooth(a)
    ink = m & (a < 252)
    d = np.abs(a - b)[ink]
    white = m & (a > 254)
    return [float(d.mean()) if d.size else 0.0, float(np.percentile(d, 99.5)) if d.size else 0.0,
            int((b[white] < 250).sum()), float(ink.mean())]


def same(svg, w=W, h=H, qt=True, rsvg=True):
    """Vero se il lavoro inciso è lo stesso disegno del riferimento: la libreria SVG di Qt e, se c'è, rsvg-convert.
    qt=False / rsvg=False: quel programma questo file non lo sa disegnare (detto dove si usa)."""
    b = burn(svg, w, h)[0]
    ok, out = True, []
    if qt:
        v = versus(ref_qt(svg, w, h), b)
        ok = ok and v[0] <= 1.5 and v[1] <= 5.0 and v[2] == 0 and v[3] > 0.05
        out += v
    if rsvg and RSVG:
        v = versus(ref_rsvg(svg, w, h), b)
        ok = ok and v[0] <= 0.8 and v[1] <= 3.0 and v[2] == 0 and v[3] > 0.05
        out += v
    return ok, [round(x, 2) for x in out]


def at(tone, x, y):
    """Chiarezza incisa nel punto (x, y) mm della pagina."""
    return float(tone[int(y * R), int(x * R)])


def area_of(leaf):
    return abs(sum(p.area() for p in geom.union_evenodd(geom.flatten(leaf.tf.map(leaf.local_path()), 0.01))))


BW = '<stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#fff"/>'
LIN = f'<defs><linearGradient id="g">{BW}</linearGradient></defs>'


def foglie(svg):
    return [(type(l).__name__, l.layer, getattr(l, "gray", None)) for l in imp(svg)[2]]


# ============================================================== A  regola di riempimento
print("--- A  regola di riempimento")
STESSO = "M10,10 H50 V50 H10 Z M20,20 H40 V40 H20 Z"
OPPOSTO = "M10,10 H50 V50 H10 Z M20,20 V40 H40 V20 Z"
casi = {
    "A1 quadrati concentrici nello stesso verso, regola di partenza (nonzero): pieno come in Inkscape":
        f'<path d="{STESSO}" fill="#808080"/>',
    "A2 la stessa regola scritta nello style": f'<path d="{STESSO}" style="fill:#808080;fill-rule:nonzero"/>',
    "A3 due quadrati che si sovrappongono nello stesso verso: la parte in comune è piena":
        '<path d="M10,10 H50 V50 H10 Z M30,30 H70 V55 H30 Z" fill="#808080"/>',
    "A4 stella che si intreccia, nera: piena": '<path d="M30,5 L45,55 L5,20 L55,20 L15,55 Z" fill="#000"/>',
    "A5 nonzero ereditato dal gruppo": f'<g fill-rule="nonzero"><path d="{STESSO}" fill="#000"/></g>',
}
for nome, body in casi.items():
    ok, info = same(page(body))
    check(nome, ok, info)
uguali = {
    "A6 evenodd scritto nel file: il foro resta (come prima)": f'<path d="{STESSO}" fill="#808080" fill-rule="evenodd"/>',
    "A7 evenodd in un foglio di stile": f'<style>.a{{fill-rule:evenodd}}</style><path class="a" d="{STESSO}" '
                                        'fill="#808080"/>',
    "A8 evenodd nel gruppo": f'<g fill-rule="evenodd"><path d="{STESSO}" fill="#808080"/></g>',
    "A9 foro nel verso opposto (come lo fa Inkscape): foro vuoto con tutte e due le regole":
        f'<path d="{OPPOSTO}" fill="#808080"/>',
}
for nome, body in uguali.items():
    ok, info = same(page(body))
    check(nome, ok, info)
d0, s0, l0 = imp(page(f'<path d="{OPPOSTO}" fill="#808080"/>'))
d1, s1, l1 = imp(page(f'<path d="{OPPOSTO}" fill="#808080" fill-rule="evenodd"/>'))
check("A10 quando le due regole danno la stessa zona il contorno non viene toccato (stessi punti, curve comprese)",
      l0[0].local_path() == l1[0].local_path(), (l0[0].local_path().elementCount(), l1[0].local_path().elementCount()))
d2, s2, l2 = imp(page('<circle cx="30" cy="30" r="20" fill="#808080"/>'))
pc = l2[0].local_path()
check("A11 un cerchio resta un cerchio di curve (non diventa un poligono)",
      any(pc.elementAt(i).type == pc.elementAt(i).type.CurveToElement for i in range(pc.elementCount())))
lv = foglie(page(f'<path d="{STESSO}" fill="#000" stroke="#000"/>'))
check("A12 logo nero con contorno nero e foro nello stesso verso: prima una forma sola su C00 (riempita con il foro "
      "vuoto); ora il contorno è una linea su C01 e il riempimento, pieno, su C00",
      lv == [("PathShape", 1, None), ("PathShape", 0, 0)], lv)
lv = foglie(page(f'<path d="{OPPOSTO}" fill="#000" stroke="#000"/>'))
check("A13 lo stesso logo con il foro nel verso opposto: una forma sola su C00, come prima", lv == [("PathShape", 0, None)],
      lv)
ok, info = same(page(LIN + f'<path d="{STESSO}" fill="url(#g)"/>'))
check("A14 anche un riempimento sfumato segue la regola nonzero", ok, info)
ok, info = same(page(LIN + f'<path d="{STESSO}" fill="url(#g)" fill-rule="evenodd"/>'))
check("A15 …ed evenodd, se il file lo dice", ok, info)

# ============================================================== B  contorni sfumati
print("--- B  contorni sfumati")
b, doc, leaves, job = burn(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" '
                                       'stroke-width="6"/>'))
v = versus(ref_rsvg(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" '
                                'stroke-width="6"/>')) if RSVG else ref_qt(page(LIN + '<rect x="15" y="15" width="70" '
                                'height="30" fill="none" stroke="url(#g)" stroke-width="6"/>')), b)
check("B1 rettangolo con il contorno sfumato largo 6 mm: diventa la sua fascia sfumata (una foto), non più un "
      "rettangolo riempito di nero; dentro il rettangolo non si incide niente",
      [type(l).__name__ for l in leaves] == ["ImageShape"] and at(b, 50, 30) > 254 and v[0] < 0.8 and v[2] == 0, v)
contorni = {
    "B2 contorno con gli angoli tondi": 'stroke-linejoin="round"',
    "B3 angoli smussati": 'stroke-linejoin="bevel"',
    "B4 tratteggiato, con lo scostamento": 'stroke-dasharray="8,4" stroke-dashoffset="3"',
    "B5 mezzo trasparente": 'stroke-opacity="0.5"',
}
for nome, extra in contorni.items():
    ok, info = same(page(LIN + f'<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" '
                               f'stroke-width="6" {extra}/>'))
    check(nome, ok, info)
# qui la libreria di Qt sbaglia la sfumatura vicino al bianco (dà 255 dove rsvg-convert e il laser danno 246): si
# confronta con rsvg-convert; dove non c'è (Windows), con Qt guardando solo la media
SCALA = page(LIN + '<g transform="scale(1.5,0.8)"><circle cx="30" cy="35" r="20" fill="none" stroke="url(#g)" '
                   'stroke-width="5"/></g>')
if RSVG:
    ok, info = same(SCALA, qt=False)
else:
    info = versus(ref_qt(SCALA), burn(SCALA)[0])
    ok = info[0] <= 1.5 and info[3] > 0.05
check("B6 cerchio in un gruppo con una scala diversa in X e in Y: il contorno si allarga come nel file", ok, info)
ok, info = same(page(LIN + '<path d="M10,50 L30,10 L50,50 L70,10 L90,50" fill="none" stroke="url(#g)" stroke-width="4" '
                           'stroke-linecap="round"/>'))
check("B7 linea aperta a zig-zag con le punte tonde", ok, info)
ok, info = same(page(LIN + '<path d="M10,50 L30,10 L50,50 L70,10 L90,50" fill="none" stroke="url(#g)" stroke-width="4" '
                           'stroke-linecap="square" stroke-miterlimit="2"/>'))
check("B8 punte quadrate e limite degli spigoli", ok, info)
RG = ('<defs><linearGradient id="g">' + BW + '</linearGradient><radialGradient id="r"><stop offset="0" '
      'stop-color="#fff"/><stop offset="1" stop-color="#444"/></radialGradient></defs>')
ok, info = same(page(RG + '<rect x="15" y="15" width="70" height="30" fill="url(#r)" stroke="url(#g)" stroke-width="5"/>'))
check("B9 riempimento sfumato e contorno sfumato insieme: il contorno sta sopra", ok, info)
ok, info = same(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="#c0c0c0" stroke="url(#g)" '
                           'stroke-width="6"/>'))
check("B10 riempimento grigio pieno con il contorno sfumato sopra", ok, info)
lv = foglie(page('<defs><linearGradient id="s"><stop offset="0" stop-color="#ff0000"/></linearGradient></defs>'
                 '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#s)"/>'))
lr = foglie(page('<rect x="15" y="15" width="70" height="30" fill="none" stroke="#ff0000"/>'))
check("B11 contorno con un campione di colore (una tappa sola): è quel colore, sul suo livello come un contorno rosso",
      lv == lr and lv[0][1] != 0, (lv, lr))
io_formats.LAST_NOTE = ""
sottile = page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" stroke-width="0.2"/>')
b, doc, leaves, job = burn(sottile)
check("B12 contorno sfumato troppo sottile per una foto (0,2 mm): una linea su C01, e il rettangolo NON viene più "
      "riempito di nero", [(type(l).__name__, l.layer) for l in leaves] == [("PathShape", 1)]
      and doc.layer(1).mode == "line" and at(b, 50, 30) > 254, [(type(l).__name__, l.layer) for l in leaves])
check("B13 …e l'importazione lo dice", "troppo sottili" in io_formats.LAST_NOTE and "C01" in io_formats.LAST_NOTE,
      io_formats.LAST_NOTE)
lv = foglie(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="#808080" stroke="url(#g)" '
                       'stroke-width="0.2"/>'))
check("B14 sottile con un riempimento grigio: linea su C01 e riempimento su C00", lv == [("PathShape", 1, None),
                                                                                     ("PathShape", 0, 128)], lv)
lv = foglie(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" stroke-width="6" '
                       'stroke-opacity="0"/>'))
check("B15 contorno sfumato del tutto trasparente: nessuna fascia", not any(t == "ImageShape" for t, _l, _g in lv), lv)

# ============================================================== C  grigi trasparenti sopra grigi
print("--- C  grigi trasparenti sopra grigi")
GRIGI = ('<rect x="10" y="10" width="50" height="40" fill="#404040"/>'
         '<rect x="30" y="20" width="50" height="20" fill="#000" fill-opacity="0.5"/>')
ok, info = same(page(GRIGI))
lv = foglie(page(GRIGI))
# l'opacità 0,5 arriva dalla lettura come 128/255: sul bianco 127 (come prima), sul grigio 64 → 32
check("C1 nero al 50 % sopra un grigio 64: dove si sovrappongono 32 (mescolato), fuori 127 (sul bianco, come prima)", ok
      and lv == [("PathShape", 0, 64), ("PathShape", 0, 127), ("PathShape", 0, 32)], (info, lv))
ok, info = same(page('<rect x="10" y="10" width="50" height="40" fill="#c0c0c0"/>'
                     '<rect x="30" y="15" width="50" height="30" fill="#000" opacity="0.4"/>'
                     '<rect x="20" y="25" width="40" height="25" fill="#ffffff" fill-opacity="0.3"/>'))
check("C2 due trasparenti uno sopra l'altro sopra un grigio pieno (anche un bianco trasparente)", ok, info)
ok, info = same(page(LIN + '<rect x="10" y="10" width="40" height="40" fill="url(#g)"/>'
                     '<rect x="50" y="10" width="40" height="40" fill="#606060"/>'
                     '<rect x="30" y="20" width="40" height="20" fill="#000" fill-opacity="0.5"/>'))
check("C3 trasparente sopra una sfumatura e un grigio pieno insieme", ok, info)
lv = foglie(page('<rect x="10" y="10" width="30" height="40" fill="#404040"/>'
                 '<rect x="50" y="20" width="30" height="20" fill="#000" fill-opacity="0.5"/>'))
check("C4 trasparente che non tocca niente: nessun pezzo in più (127 sul bianco, come prima)",
      lv == [("PathShape", 0, 64), ("PathShape", 0, 127)], lv)
ok, info = same(page('<rect x="10" y="10" width="60" height="40" fill="#404040"/>'
                     '<rect x="25" y="20" width="30" height="20" fill="#000" fill-opacity="0.5"/>'
                     '<rect x="35" y="15" width="10" height="30" fill="#e0e0e0"/>'))
check("C5 un grigio pieno messo sopra copre anche i pezzi mescolati", ok, info)

# ============================================================== D  file senza queste cose
print("--- D  file senza queste cose")


def impronta(svg):
    """Forme, livelli, grigi e contorni (punti compresi) di un'importazione."""
    out = []
    for l in imp(svg)[2]:
        path = l.local_path()
        pts = tuple((round(path.elementAt(i).x, 4), round(path.elementAt(i).y, 4)) for i in range(path.elementCount()))
        out.append((type(l).__name__, l.layer, getattr(l, "gray", None), pts))
    return out


veri = (io_formats._svg_fill_path, io_formats._svg_over_solids, io_formats._svg_gradient_stroke)


def come_prima(fn):
    """L'importazione con le tre migliorie spente (com'era la 0.23.8)."""
    io_formats._svg_fill_path = lambda qp, el: (qp, False)
    io_formats._svg_over_solids = lambda shapes, filled, see, grays: shapes
    io_formats._svg_gradient_stroke = lambda *a, **k: None
    try:
        return fn()
    finally:
        io_formats._svg_fill_path, io_formats._svg_over_solids, io_formats._svg_gradient_stroke = veri


NORMALI = {
    "grigio con contorno rosso, logo con il foro nel verso opposto, cerchio blu, linea":
        ('<rect x="10" y="10" width="30" height="20" fill="#808080" stroke="#ff0000"/>'
         f'<path d="{OPPOSTO}" fill="#000"/><circle cx="70" cy="30" r="12" fill="none" stroke="#0000ff"/>'
         '<path d="M5,55 L95,55" stroke="#000"/>'),
    "grigi pieni che si sovrappongono, testo in tracciati con i fori nel verso opposto":
        ('<rect x="10" y="10" width="40" height="30" fill="#404040"/><rect x="30" y="20" width="40" height="30" '
         f'fill="#a0a0a0"/><path d="{OPPOSTO}" transform="translate(40,5)" fill="#202020"/>'),
    "sfumatura come nella 0.23.8 (riempimento, contorno nero sottile)":
        LIN + '<rect x="10" y="10" width="80" height="30" fill="url(#g)" stroke="#000" stroke-width="0.3"/>',
    "nero al 50 % sopra il bianco soltanto": '<rect x="10" y="10" width="40" height="30" fill="#000" opacity="0.5"/>',
}
for nome, body in NORMALI.items():
    a, b = impronta(page(body)), come_prima(lambda: impronta(page(body)))
    check(f"D1 file senza le cose nuove ({nome}): forme identiche a prima, punto per punto", a == b and len(a) > 0,
          (len(a), len(b)))

# ============================================================== G  guasti messi apposta
print("--- G  guasti messi apposta")
ok_a1 = come_prima(lambda: same(page(f'<path d="{STESSO}" fill="#808080"/>'))[0])
check("G1 senza la regola nonzero A1 fallirebbe (com'era: foro vuoto)", not ok_a1)
ok_b1 = come_prima(lambda: same(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" '
                                           'stroke-width="6"/>'))[0])
check("G2 senza la fascia del contorno B1 fallirebbe (com'era: rettangolo riempito di nero)", not ok_b1)
ok_c1 = come_prima(lambda: same(page(GRIGI))[0])
check("G3 senza il mescolamento C1 fallirebbe (com'era: schiarito verso il bianco)", not ok_c1)
vero_fill = io_formats._svg_gradient_stroke


def senza_trasformazione(el, plain_el, gradient, viewport, k):
    """Guasto: la fascia larga come nel file ma senza la scala del gruppo."""
    import svgelements as se

    class Piatto:
        def __init__(self, e):
            self._e = e
            self.values = e.values
            self.transform = se.Matrix("scale(%g)" % (1 / 0.2645833333))  # solo mm → px, senza il gruppo

        def __getattr__(self, n):
            return getattr(self._e, n)
    return vero_fill(el, Piatto(plain_el), gradient, viewport, k)


io_formats._svg_gradient_stroke = senza_trasformazione
ok_b6 = same(SCALA, qt=False)[0] if RSVG else versus(ref_qt(SCALA), burn(SCALA)[0])[0] <= 1.5
io_formats._svg_gradient_stroke = vero_fill
check("G4 se la fascia ignorasse la trasformazione del gruppo, B6 fallirebbe", not ok_b6)
vero_dash = io_formats._svg_dashes
io_formats._svg_dashes = lambda el, w: (None, 0.0)
ok_b4 = same(page(LIN + '<rect x="15" y="15" width="70" height="30" fill="none" stroke="url(#g)" stroke-width="6" '
                        'stroke-dasharray="8,4" stroke-dashoffset="3"/>'))[0]
io_formats._svg_dashes = vero_dash
check("G5 senza il tratteggio B4 fallirebbe", not ok_b4)
check("G6 rimesso tutto a posto: A1, B1, C1 di nuovo giusti", same(page(f'<path d="{STESSO}" fill="#808080"/>'))[0]
      and same(page(GRIGI))[0])

# ============================================================== T  traduzioni
print("--- T  traduzioni")
frase = "{0} contorni sfumati troppo sottili per inciderli come foto: diventano linee sul livello {1}"
cat = {l: json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{l}.json"), encoding="utf-8"))
       for l in ("en", "es", "fr", "pt", "de")}
check("T1 l'avviso dei contorni sottili è tradotto in tutte le lingue, con i due numeri",
      all(frase in c and "{0}" in c[frase] and "{1}" in c[frase] for c in cat.values()))

ok = sum(results)
print(f"\n{ok}/{len(results)} OK")
sys.exit(0 if ok == len(results) else 1)
