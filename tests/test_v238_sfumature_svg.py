# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.8: riempimenti sfumati degli SVG (Evoluzione2, 29/11/2026: «se faccio un rettangolo con riempimento sfumato in
grigi con Inkscape, FreeLaserCut lo vede come un unico riempimento»). Una figura con la sfumatura diventa una foto
ritagliata sulla sua forma, su un livello Immagine in Scala di grigi (core/svg_gradient).

Il controllo principale è sul **G-code vero**: da ogni file si genera il lavoro, si ricostruisce la potenza punto per
punto e la si confronta con lo stesso file disegnato da un programma indipendente (la libreria SVG di Qt; anche
rsvg-convert, se c'è).

A  che cosa diventa che cosa: sfumatura → foto ritagliata; una tappa sola → colore pieno come prima; nessuna tappa,
   linee aperte, riempimento trasparente → nessun riempimento; motivi, maglie e riferimenti rotti → come prima;
   classi, gruppi, <use>; il contorno resta una linea; file senza sfumature letti una volta sola;
B  toni e posizione: lineare e radiale, unità del riquadro e dell'utente, gradientTransform, href, trasformazioni e
   specchio dell'elemento, pad/reflect/repeat, fuoco, tappe, trasparenze; bordo senza alone; niente fuori dalla figura;
C  chi sta sopra copre: grigi e bianchi sopra la sfumatura, sfumatura sopra i grigi (tagliati o tolti), sfumatura su
   sfumatura, sfumatura trasparente che lascia vedere sotto, grigio mezzo trasparente sopra una sfumatura; cornici
   senza riempimento e colori non coprono; C00 in un'altra modalità non si tocca;
D  livello: libero, Immagine, Scala di grigi, con velocità e potenze di C00 (stessa energia per lo stesso grigio);
E  interfaccia: importazione dalla finestra, avviso, Annulla/Ripeti, salvataggio, esportazione, K40;
I  un file intero come lo scrive Inkscape (livello traslato, sfumature a coppie, clone, campione di colore);
F  file rovinati o smisurati;
G  guasti messi apposta: il confronto li deve prendere;
T  traduzioni.
Uso: python tests/test_v238_sfumature_svg.py [classica|banco]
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
RECT = '<rect x="10" y="10" width="80" height="30" fill="url(#g)"/>'

# ============================================================== A  che cosa diventa che cosa
print("--- A  che cosa diventa che cosa")
doc, shapes, leaves = imp(page(LIN + RECT))
ph = photos(leaves)
check("A1 un rettangolo con la sfumatura diventa una foto sola, ritagliata sulla sua forma",
      len(leaves) == 1 and len(ph) == 1 and ph[0].clip and ph[0].image_id in doc.images, leaves)
b = ph[0].tf.map(ph[0].local_path()).boundingRect()
check("A1 l'ingombro della foto è quello del rettangolo (80 × 30 mm), la foto sotto è un po' più larga",
      abs(b.width() - 80) < 0.02 and abs(b.height() - 30) < 0.02 and ph[0].w > 81 and ph[0].h > 31
      and abs(b.left()) < 0.02 and abs(b.top()) < 0.02, (b, ph[0].w, ph[0].h))
check("A1 la foto è in toni di grigio, 10 punti per mm", doc.images[ph[0].image_id].mode == "L"
      and abs(doc.images[ph[0].image_id].size[0] / ph[0].w - 10) < 0.01, doc.images[ph[0].image_id].size)
check("A1 l'importazione lo dice (avviso con il livello)", "C01" in io_formats.LAST_NOTE and io_formats.LAST_NOTE,
      io_formats.LAST_NOTE)

SW = '<defs><linearGradient id="g"><stop offset="0" style="stop-color:{0};stop-opacity:{1}"/></linearGradient></defs>'
doc, shapes, leaves = imp(page(SW.format("#808080", 1) + RECT))
check("A2 una tappa sola (i campioni di Inkscape) è un colore pieno: grigio su C00 con il suo tono, nessuna foto",
      len(leaves) == 1 and isinstance(leaves[0], PathShape) and leaves[0].layer == 0 and leaves[0].gray == 128
      and doc.layer(0).gray_power and not io_formats.LAST_NOTE, [(l.layer, getattr(l, "gray", None)) for l in leaves])
doc, shapes, leaves = imp(page(SW.format("#ff0000", 1) + RECT))
doc0, shapes0, leaves0 = imp(page('<rect x="10" y="10" width="80" height="30" fill="#ff0000"/>'))
check("A2 una tappa sola rossa: sul livello del rosso, come un riempimento rosso",
      len(leaves) == 1 and leaves[0].layer == leaves0[0].layer != 0 and getattr(leaves[0], "gray", None) is None)
doc, shapes, leaves = imp(page(SW.format("#000000", 0.5) + RECT))
check("A3 una tappa sola nera mezza trasparente: grigio a metà", leaves[0].gray == 128, leaves[0].gray)
doc, shapes, leaves = imp(page('<defs><linearGradient id="g"><stop offset="0" stop-color="#000"/><stop offset="1" '
                               'stop-color="#000"/></linearGradient></defs>' + RECT))
check("A3 tappe tutte uguali: un colore pieno (nero su C00), nessuna foto",
      len(leaves) == 1 and not photos(leaves) and leaves[0].layer == 0)
doc, shapes, leaves = imp(page('<defs><linearGradient id="g"/></defs><rect x="10" y="10" width="80" height="30" '
                               'fill="url(#g)" stroke="#0000ff"/>'))
check("A4 sfumatura senza tappe: nessun riempimento, resta il contorno sul livello del suo colore",
      len(leaves) == 1 and not photos(leaves) and leaves[0].layer == io_formats.nearest_layer((0, 0, 255))
      and getattr(leaves[0], "gray", None) is None)
for label, defs in (("riferimento che non esiste", ""),
                    ("motivo", '<defs><pattern id="g" width="4" height="4" patternUnits="userSpaceOnUse">'
                               '<rect width="2" height="2"/></pattern></defs>'),
                    ("sfumatura a maglia", '<defs><meshgradient id="g"/><linearGradient id="altra">' + BW
                                           + '</linearGradient></defs>')):
    doc, shapes, leaves = imp(page(defs + RECT))
    check(f"A5 {label}: come prima (una forma su C00, nessuna foto, nessun avviso)",
          len(leaves) == 1 and isinstance(leaves[0], PathShape) and leaves[0].layer == 0 and not doc.images
          and not io_formats.LAST_NOTE)
doc, shapes, leaves = imp(page(LIN + '<path d="M10,10 L90,10 L90,40" fill="url(#g)" stroke="#000"/>'))
check("A6 linea aperta con la sfumatura: resta una linea sola su C00 come prima, nessuna foto",
      len(leaves) == 1 and not photos(leaves) and leaves[0].layer == 0 and not doc.images, sig(leaves))
doc, shapes, leaves = imp(page(LIN + '<rect x="10" y="10" width="80" height="30" fill="url(#g)" fill-opacity="0"/>'))
check("A7 riempimento del tutto trasparente: nessuna foto", not photos(leaves) and not doc.images)
doc, shapes, leaves = imp(page(LIN + '<rect x="10" y="10" width="80" height="30" fill="url(#g)" opacity="0"/>'))
check("A7 oggetto del tutto trasparente: nessuna foto", not photos(leaves) and not doc.images)

import svgelements as _se  # noqa: E402

calls = []
_parse = _se.SVG.parse


def _spy(*a, **k):
    calls.append(k.get("reify"))
    return _parse(*a, **k)


_se.SVG.parse = staticmethod(_spy)
try:
    plain = '<rect x="10" y="10" width="80" height="30" fill="#808080" stroke="#000"/><circle cx="50" cy="50" r="5"/>'
    d1, s1, l1 = imp(page(plain))
    n_plain = len(calls)
    d2, s2, l2 = imp(page(LIN + plain))
    n_unused = len(calls) - n_plain
    d3, s3, l3 = imp(page(LIN + RECT))
    n_used = len(calls) - n_plain - n_unused
finally:
    _se.SVG.parse = _parse


check("A8 un file senza sfumature si legge una volta sola, come prima", n_plain == 1, calls)
check("A8 sfumature definite ma non usate (Inkscape le lascia nel file): una lettura sola, stesse forme",
      n_unused == 1 and sig(l1) == sig(l2) and not d2.images, (n_unused, sig(l1), sig(l2)))
check("A8 con una sfumatura usata: la seconda lettura (senza applicare le trasformazioni)", n_used == 2, calls)

CSS = ('<style>.s{fill:url(#g);}</style>' + LIN + '<rect class="s" x="10" y="10" width="20" height="30"/>'
       '<g fill="url(#g)"><rect x="40" y="10" width="20" height="30"/></g>'
       '<defs><rect id="u" width="20" height="30" fill="url(#g)"/></defs><use xlink:href="#u" x="70" y="10"/>')
doc, shapes, leaves = imp(page(CSS))
check("A9 sfumatura data da una classe, ereditata da un gruppo e dentro un <use>: tre foto",
      len(photos(leaves)) == 3 and len(leaves) == 3, sig(leaves))
ok, v = same(page(CSS))
check("A9 …e tutte e tre incise come nel riferimento", ok, v)
doc, shapes, leaves = imp(page(LIN + '<rect x="10" y="10" width="80" height="30" fill="url(#g)" stroke="#000"/>'))
check("A10 sfumatura con il contorno nero: il contorno è una linea su C01, la foto sul livello delle sfumature",
      len(leaves) == 2 and isinstance(leaves[0], PathShape) and leaves[0].layer == 1 and photos(leaves) == [leaves[1]]
      and leaves[1].layer == 2 and doc.layer(1).mode == "line", sig(leaves))

# ============================================================== B  toni e posizione
print("--- B  toni e posizione")
tone, doc, leaves, job = burn(page(LIN + RECT))
mid = [at(tone, x, 25) for x in (10.05, 30.05, 50.05, 70.05, 89.95)]
check("B1 dal nero al bianco lungo il rettangolo: 0 – 64 – 128 – 191 – 255 (±2) nei cinque punti",
      all(abs(a - e) <= 2 for a, e in zip(mid, (0.2, 64, 127.7, 191.4, 254.8))), mid)
check("B1 le righe e le colonne sul bordo hanno lo stesso tono dell'interno (nessun alone chiaro)",
      all(abs(at(tone, x, y) - at(tone, x, 25)) <= 1 for x in (10.05, 30.05, 60.05) for y in (10.05, 39.95))
      and at(tone, 10.05, 10.05) < 2, [at(tone, 10.05, y) for y in (10.05, 25, 39.95)])
check("B1 fuori dal rettangolo non si incide niente",
      (tone[:int(9.9 * R)] == 255).all() and (tone[int(40.1 * R):] == 255).all()
      and (tone[:, :int(9.9 * R)] == 255).all() and (tone[:, int(90.1 * R):] == 255).all())
check("B1 il lavoro non ha avvisi e incide un solo livello Immagine", not job.warnings
      and [st.mode for st in job.layers] == ["image"], (job.warnings, [st.mode for st in job.layers]))

RAD = ('<defs><radialGradient id="g"><stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#808080"/>'
       '</radialGradient></defs><circle cx="50" cy="30" r="25" fill="url(#g)"/>')
tone, doc, leaves, job = burn(page(RAD))
yy, xx = np.mgrid[0:H * R, 0:W * R]
dist = np.hypot((xx + 0.5) / R - 50, (yy + 0.5) / R - 30)
check("B2 cerchio con la sfumatura radiale: niente inciso oltre il bordo, tutto inciso dentro",
      (tone[dist > 25.15] == 255).all() and (tone[dist < 24.85] < 140).all(),
      (int((tone[dist > 25.15] < 255).sum()), float(tone[dist < 24.85].max())))
check("B2 il tono segue il raggio: nero al centro, grigio a metà al bordo",
      at(tone, 50.05, 30.05) < 2 and abs(at(tone, 62.5, 30.05) - 64) <= 2 and abs(at(tone, 74.9, 30.05) - 128) <= 2,
      [at(tone, x, 30.05) for x in (50.05, 62.5, 74.9)])

CASES = {
    "lineare, unità del riquadro": LIN + RECT,
    "lineare inclinata, unità dell'utente": f'<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="10" y1="10" x2="90" y2="50">{BW}</linearGradient></defs><rect x="10" y="10" width="80" height="40" fill="url(#g)"/>',
    "come la salva Inkscape (href e gradientTransform)": f'<defs><linearGradient id="a">{BW}</linearGradient><linearGradient id="g" xlink:href="#a" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="60" y2="0" gradientTransform="matrix(0.8,0.6,-0.6,0.8,20,5)"/></defs><ellipse cx="50" cy="30" rx="40" ry="22" fill="url(#g)"/>',
    "radiale con il fuoco spostato": '<defs><radialGradient id="g" cx="0.5" cy="0.5" r="0.5" fx="0.3" fy="0.35"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient></defs><circle cx="50" cy="30" r="25" fill="url(#g)"/>',
    "radiale schiacciata (gradientTransform)": f'<defs><radialGradient id="g" gradientUnits="userSpaceOnUse" cx="50" cy="30" r="30" gradientTransform="translate(50,30) scale(1,0.5) translate(-50,-30)">{BW}</radialGradient></defs><rect x="10" y="5" width="80" height="50" fill="url(#g)"/>',
    "figura ruotata e stirata": LIN + '<g transform="translate(50,30) rotate(30) scale(1.2,0.8)"><rect x="-30" y="-15" width="60" height="30" fill="url(#g)"/></g>',
    "figura specchiata": f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">{BW}</linearGradient></defs><rect x="-90" y="10" width="80" height="40" transform="matrix(-1,0,0,1,0,0)" fill="url(#g)"/>',
    "a specchio (reflect)": f'<defs><linearGradient id="g" x1="0" x2="0.25" spreadMethod="reflect">{BW}</linearGradient></defs>' + RECT,
    "ripetuta (repeat)": f'<defs><linearGradient id="g" x1="0" x2="0.4" spreadMethod="repeat">{BW}</linearGradient></defs>' + RECT,
    "dal nero al trasparente (la sfumatura di partenza di Inkscape)": '<defs><linearGradient id="g"><stop offset="0" style="stop-color:#000000;stop-opacity:1"/><stop offset="1" style="stop-color:#000000;stop-opacity:0"/></linearGradient></defs>' + RECT,
    "tre tappe, riempimento e oggetto mezzi trasparenti": '<defs><linearGradient id="g"><stop offset="0" stop-color="#202020"/><stop offset="30%" stop-color="#e0e0e0"/><stop offset="1" stop-color="#606060"/></linearGradient></defs><rect x="10" y="10" width="80" height="30" fill="url(#g)" fill-opacity="0.8" opacity="0.9"/>',
    "sfumatura a colori (conta il chiaro-scuro)": '<defs><linearGradient id="g"><stop offset="0" stop-color="#800000"/><stop offset="1" stop-color="#ffff80"/></linearGradient></defs>' + RECT,
    "grigio sotto, sfumatura trasparente sopra": '<defs><linearGradient id="g"><stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient></defs><rect x="5" y="5" width="90" height="50" fill="#a0a0a0"/><rect x="15" y="15" width="70" height="30" fill="url(#g)"/>',
    "bianco e grigio sopra la sfumatura": LIN + '<rect x="5" y="5" width="90" height="50" fill="url(#g)"/><circle cx="30" cy="30" r="12" fill="#fff"/><rect x="55" y="18" width="30" height="24" fill="#404040"/>',
    "riflesso trasparente sopra un'altra sfumatura": LIN + '<defs><linearGradient id="h" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs><rect x="5" y="5" width="90" height="50" fill="url(#g)"/><ellipse cx="50" cy="25" rx="35" ry="15" fill="url(#h)"/>',
    "unità dell'utente in percentuale della pagina": f'<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="20%" y1="0%" x2="80%" y2="50%">{BW}</linearGradient></defs><rect x="5" y="5" width="90" height="50" fill="url(#g)"/>',
    "unità dell'utente senza coordinate (da 0 al 100% della pagina; radiale al centro)": f'<defs><linearGradient id="g" gradientUnits="userSpaceOnUse">{BW}</linearGradient><radialGradient id="r" gradientUnits="userSpaceOnUse">{BW}</radialGradient></defs><rect x="5" y="5" width="90" height="20" fill="url(#g)"/><rect x="5" y="30" width="90" height="25" fill="url(#r)"/>',
    "figura con un foro (pari-dispari)": LIN + '<path fill-rule="evenodd" d="M10,10 H90 V50 H10 Z M30,20 H70 V40 H30 Z" fill="url(#g)"/>',
}
for name, body in CASES.items():
    # le percentuali nelle unità dell'utente la libreria di Qt non le disegna: lì il conto a mano (sotto) e rsvg
    ok, v = same(page(body), qt="percentuale" not in name and "senza coordinate" not in name)
    check(f"B3 {name}: il lavoro inciso è lo stesso disegno del riferimento", ok, v)
tone = burn(page(CASES["unità dell'utente in percentuale della pagina"]))[0]
pts = [(10.05, 10.05), (30.05, 20.05), (50.05, 30.05), (70.05, 40.05), (90.05, 50.05), (60.05, 10.05)]
want = [255.0 * min(1.0, max(0.0, ((x - 20) * 60 + y * 30) / 4500.0)) for x, y in pts]
check("B3 percentuali della pagina: dal 20% in alto all'80% a metà altezza, conto a mano in sei punti",
      all(abs(at(tone, x, y) - e) <= 1.5 for (x, y), e in zip(pts, want)), ([at(tone, x, y) for x, y in pts], want))
tone = burn(page(CASES["unità dell'utente senza coordinate (da 0 al 100% della pagina; radiale al centro)"]))[0]
rr = 0.5 * math.sqrt((100 ** 2 + 60 ** 2) / 2.0)
pts = [(10.05, 15.05), (50.05, 15.05), (90.05, 15.05)]
pts2 = [(50.05, 30.05), (50.05, 50.05), (20.05, 40.05), (90.05, 54.95)]
check("B3 senza coordinate: lineare da un bordo all'altro della pagina, radiale dal centro con raggio metà diagonale",
      all(abs(at(tone, x, y) - 2.55 * x) <= 1.5 for x, y in pts)
      and all(abs(at(tone, x, y) - 255.0 * min(1.0, math.hypot(x - 50, y - 30) / rr)) <= 1.5 for x, y in pts2),
      [at(tone, x, y) for x, y in pts + pts2])
ok, v = same(page(f'<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="50" y1="0" x2="450" y2="0">{BW}'
                  '</linearGradient></defs><rect x="50" y="50" width="400" height="200" fill="url(#g)"/>',
                  vb="0 0 500 300"))
check("B3 pagina in mm con il disegno in altre unità (viewBox): stesse misure e stessi toni", ok, v)

PX = ('<svg xmlns="http://www.w3.org/2000/svg" width="480" height="288">' + LIN.replace('id="g"', 'id="g" x2="0.5" '
      'spreadMethod="reflect"') + '<rect x="48" y="48" width="384" height="144" fill="url(#g)"/></svg>').encode()
ok, v = same(PX, 127, 76.2, rsvg=False)  # rsvg, ingrandendo una pagina senza viewBox, sposta di un tono: conto a mano
check("B3 file in px senza unità di misura (96 punti per pollice): stesse misure e stessi toni", ok, v)
tone = burn(PX, 127, 76.2)[0]
tt = [(x, abs(((x - 12.7) / 50.8) - 2 * math.floor(((x - 12.7) / 50.8 + 1) / 2))) for x in (13.05, 30.05, 63.45, 80.05, 114.05)]
check("B3 …conto a mano in cinque punti (sfumatura a specchio su 384 px)",
      all(abs(at(tone, x, 40) - 255 * t) <= 1.5 for x, t in tt), [(at(tone, x, 40), 255 * t) for x, t in tt])
doc, shapes, leaves = imp(PX)
bb = photos(leaves)[0].bounds()
check("B3 …il rettangolo di 384 × 144 px misura 101,6 × 38,1 mm", abs(bb.width() - 101.6) < 0.02
      and abs(bb.height() - 38.1) < 0.02, bb)

tone = burn(page('<defs><linearGradient id="g"><stop offset="0" stop-color="#404040"/><stop offset="0.5" '
                 'stop-color="#404040"/><stop offset="0.5" stop-color="#c0c0c0"/><stop offset="1" stop-color="#c0c0c0"/>'
                 '</linearGradient></defs>' + RECT))[0]
check("B4 due tappe nello stesso punto: stacco netto a metà (64 a sinistra, 192 a destra)",
      abs(at(tone, 49.8, 25) - 64) <= 1 and abs(at(tone, 50.25, 25) - 192) <= 1 and abs(at(tone, 12, 25) - 64) <= 1,
      [at(tone, x, 25) for x in (12, 49.8, 50.25, 88)])
tone = burn(page('<defs><linearGradient id="g"><stop offset="0.5" stop-color="#000"/><stop offset="0.2" '
                 'stop-color="#fff"/><stop offset="150%" stop-color="#808080"/></linearGradient></defs>' + RECT))[0]
check("B5 tappe in disordine o oltre il 100%: la posizione non torna indietro e si ferma a 1; prima della prima "
      "tappa vale la prima", at(tone, 20, 25) < 2 and at(tone, 49.8, 25) < 2 and abs(at(tone, 50.3, 25) - 255) <= 3
      and abs(at(tone, 70, 25) - 191.5) <= 2 and abs(at(tone, 89.9, 25) - 128) <= 2,
      [at(tone, x, 25) for x in (20, 49.8, 50.3, 70, 89.9)])
ok, v = same(page('<defs><linearGradient id="g"><stop offset="0.5" stop-color="#000"/><stop offset="0.2" '
                  'stop-color="#fff"/><stop offset="150%" stop-color="#808080"/></linearGradient></defs>' + RECT))
check("B5 …come nel riferimento", ok, v)
for label, defs in (("linea di lunghezza zero", f'<linearGradient id="g" x1="0.3" x2="0.3">{BW}</linearGradient>'),
                    ("raggio zero", f'<radialGradient id="g" r="0">{BW}</radialGradient>')):
    tone, doc, leaves, job = burn(page(f"<defs>{defs}</defs>"
                                       '<rect x="10" y="10" width="80" height="30" fill="url(#g)" stroke="#00f"/>'))
    check(f"B6 {label}: vale l'ultima tappa (qui il bianco: non si incide niente), senza errori",
          (tone == 255).all() or len(photos(leaves)) == 1, float(tone.min()))
tone, doc, leaves, job = burn(page(f'<defs><radialGradient id="g" fx="3" fy="0.5">{BW}</radialGradient></defs>' + RECT))
check("B7 fuoco fuori dal cerchio: portato sul bordo, toni validi", len(photos(leaves)) == 1
      and np.isfinite(tone).all() and tone.min() < 40, float(tone.min()))

# ============================================================== C  chi sta sopra copre
print("--- C  chi sta sopra copre")
tone, doc, leaves, job = burn(page(CASES["bianco e grigio sopra la sfumatura"]))
ph = photos(leaves)
check("C1 bianco e grigio sopra la sfumatura: una foto con due buchi, i due riempimenti su C00",
      len(ph) == 1 and len(ph[0].clip[0]) == 3 and [l.gray for l in leaves if isinstance(l, PathShape)] == [255, 64],
      (len(ph[0].clip[0]) if ph else None, sig(leaves)))
check("C1 nel cerchio bianco non si incide, nel rettangolo scuro il suo grigio (64), attorno la sfumatura",
      at(tone, 30, 30) == 255 and abs(at(tone, 70, 30) - 64) <= 1 and abs(at(tone, 50, 30) - 127.5) <= 2
      and abs(at(tone, 30, 10) - 71) <= 2, [at(tone, x, y) for x, y in ((30, 30), (70, 30), (50, 30), (30, 10))])
check("C1 la parte che si vede della foto: 90×50 meno il cerchio e il rettangolo (entro lo 0,5%)",
      abs(area_of(ph[0]) - (4500 - math.pi * 144 - 720)) < 0.005 * 4500, area_of(ph[0]))

GRAD_OVER = LIN + '<rect x="5" y="5" width="90" height="50" fill="#a0a0a0"/><rect x="20" y="15" width="60" height="30" fill="url(#g)"/>'
tone, doc, leaves, job = burn(page(GRAD_OVER))
gr = [l for l in leaves if isinstance(l, PathShape)]
check("C2 sfumatura sopra un grigio: al grigio viene tolta la parte coperta (4500 − 1800 mm²), resta il suo tono",
      len(gr) == 1 and gr[0].gray == 160 and abs(area_of(gr[0]) - 2700) < 2 and len(photos(leaves)) == 1,
      (len(gr), area_of(gr[0]) if gr else None))
check("C2 sotto la sfumatura si incide solo la sfumatura; attorno il grigio",
      abs(at(tone, 50, 30) - 127.5) <= 2 and abs(at(tone, 22, 30) - 8) <= 3 and abs(at(tone, 10, 30) - 160) <= 1,
      [at(tone, x, 30) for x in (10, 22, 50, 78)])
ok, v = same(page(GRAD_OVER))
check("C2 …come nel riferimento", ok, v)
doc, shapes, leaves = imp(page(LIN + '<rect x="30" y="20" width="20" height="10" fill="#808080"/>'
                               '<rect x="10" y="10" width="80" height="30" fill="url(#g)"/>'))
check("C3 un grigio tutto coperto da una sfumatura sparisce (nel file non si vede)",
      len(leaves) == 1 and len(photos(leaves)) == 1, sig(leaves))
doc, shapes, leaves = imp(page(LIN + '<rect x="30" y="20" width="20" height="10" fill="url(#g)"/>'
                               '<rect x="10" y="10" width="80" height="30" fill="#000"/>'))
check("C4 una sfumatura tutta coperta da un nero pieno non diventa una foto",
      not photos(leaves) and not doc.images and len(leaves) == 1 and not io_formats.LAST_NOTE, sig(leaves))
tone = burn(page(CASES["grigio sotto, sfumatura trasparente sopra"]))[0]
check("C5 sfumatura dal nero al trasparente sopra un grigio: in fondo si vede il grigio di sotto (160), non il bianco",
      abs(at(tone, 84.9, 30) - 160) <= 2 and at(tone, 15.1, 30) < 3 and abs(at(tone, 50, 30) - 80) <= 2,
      [at(tone, x, 30) for x in (15.1, 50, 84.9)])
doc, shapes, leaves = imp(page(LIN + '<rect x="5" y="5" width="90" height="50" fill="url(#g)"/>'
                               '<rect x="30" y="20" width="40" height="20" fill="url(#g)"/>'))
ph = photos(leaves)
check("C6 sfumatura su sfumatura: quella sotto ha il buco di quella sopra",
      len(ph) == 2 and abs(area_of(ph[0]) - (4500 - 800)) < 2 and abs(area_of(ph[1]) - 800) < 1,
      [area_of(p) for p in ph])
d = Document()
d.layer(0).mode = "line"
doc, shapes, leaves = imp(page(CASES["bianco e grigio sopra la sfumatura"] + '<rect x="2" y="2" width="20" height="20" fill="#909090"/>'
                               ), d)
ph = photos(leaves)
check("C7 C00 messo in Linea dall'utente: le sue forme non coprono e non vengono tagliate, C00 resta in Linea",
      len(ph) == 1 and len(ph[0].clip[0]) == 1 and abs(area_of(ph[0]) - 4500) < 1 and doc.layer(0).mode == "line"
      and not doc.layer(0).gray_power, (len(ph[0].clip[0]) if ph else None, doc.layer(0).mode))
doc, shapes, leaves = imp(page(LIN + '<rect x="5" y="5" width="90" height="50" fill="url(#g)"/>'
                               '<rect x="20" y="15" width="60" height="30" fill="none" stroke="#000"/>'
                               '<rect x="30" y="20" width="10" height="10" fill="#ff0000"/>'))
ph = photos(leaves)
check("C8 una cornice senza riempimento e un riempimento a colori sopra la sfumatura non la bucano",
      len(ph) == 1 and len(ph[0].clip[0]) == 1 and abs(area_of(ph[0]) - 4500) < 1 and len(leaves) == 3, sig(leaves))
doc, shapes, leaves = imp(page(LIN + '<rect x="5" y="5" width="60" height="50" fill="#808080"/>'
                               '<rect x="40" y="5" width="55" height="50" fill="#404040"/>'
                               '<circle cx="80" cy="55" r="3" fill="url(#g)"/>'))
gr = [l for l in leaves if isinstance(l, PathShape)]
check("C9 i grigi che si coprono fra loro restano interi come nella 0.20.7 (ci pensa il lavoro); la sfumatura taglia "
      "solo chi tocca", len(gr) == 2 and abs(area_of(gr[0]) - 3000) < 0.5 and area_of(gr[1]) < 2750 - 5,
      [area_of(g) for g in gr])

tone, doc, leaves, job = burn(page(LIN + '<rect x="5" y="5" width="90" height="50" fill="url(#g)"/>'
                                   '<rect x="30" y="20" width="40" height="20" fill="#000" stroke="#000"/>'))
ph = photos(leaves)
check("C10 un nero pieno con il contorno nero (una forma sola su C00, come nei loghi neri) buca la sfumatura sotto: "
      "niente doppia incisione", len(leaves) == 2 and len(ph) == 1 and abs(area_of(ph[0]) - 3700) < 2
      and at(tone, 50, 30) < 1 and abs(at(tone, 50, 12) - 127.5) <= 2, (sig(leaves), at(tone, 50, 30)))
SOFT = (LIN + '<rect x="5" y="5" width="90" height="50" fill="url(#g)"/>'
        '<rect x="30" y="20" width="40" height="20" fill="#808080" fill-opacity="0.5"/>'
        '<rect x="96" y="20" width="3" height="20" fill="#808080" fill-opacity="0.5"/>')
tone, doc, leaves, job = burn(page(SOFT, w=104))
ph = photos(leaves)
check("C11 un grigio mezzo trasparente sopra la sfumatura la lascia vedere: diventa una foto anche lui, e sotto la "
      "sfumatura ha il suo buco (niente doppia incisione)", len(ph) == 2 and abs(area_of(ph[0]) - 3700) < 2
      and abs(area_of(ph[1]) - 800) < 1, sig(leaves))
want = [0.5 * 128 + 0.5 * 255.0 * (x - 5) / 90.0 for x in (32.05, 50.05, 67.95)]
check("C11 il tono è metà grigio e metà sfumatura di sotto, punto per punto (conto a mano)",
      all(abs(at(tone, x, 30) - e) <= 1.5 for x, e in zip((32.05, 50.05, 67.95), want)),
      ([at(tone, x, 30) for x in (32.05, 50.05, 67.95)], want))
ok, v = same(page(SOFT, w=104), w=104)
check("C11 …come nel riferimento", ok, v)
check("C12 lo stesso grigio mezzo trasparente dove sotto non c'è una sfumatura resta com'era nella 0.20.7: un grigio "
      "pieno schiarito (191) su C00", [l.gray for l in leaves if isinstance(l, PathShape)] == [191]
      and abs(at(tone, 97.5, 30) - 191) <= 1, sig(leaves))

# ============================================================== D  livello
print("--- D  livello")
doc, shapes, leaves = imp(page(LIN + RECT))
cs, c0 = doc.layer(photos(leaves)[0].layer), doc.layer(0)
check("D1 progetto nuovo: le sfumature vanno sul primo livello libero (C01), Immagine, Scala di grigi",
      cs.index == 1 and cs.mode == "image" and cs.dither == "grayscale" and not cs.negative, (cs.index, cs.mode, cs.dither))
check("D1 velocità, potenze, passate e aria sono quelle del livello dei riempimenti; 254 dpi per 0,1 mm di interlinea",
      (cs.speed, cs.power_max, cs.power_min, cs.passes, cs.air, cs.dpi)
      == (c0.speed, c0.power_max, c0.power_min, c0.passes, c0.air, 254.0), (cs.speed, cs.power_max, cs.dpi))
check("D1 solo sfumature: «Potenza dal grigio» di C00 resta spenta", not c0.gray_power)
d = Document()
c0 = d.layer(0)
c0.speed, c0.power_max, c0.power_min, c0.passes, c0.interval, c0.air = 2000.0, 40.0, 5.0, 2, 0.05, False
d.add(RectShape(10, 10, layer=1))
d.add(RectShape(10, 10, layer=2))
doc, shapes, leaves = imp(page(LIN + RECT + '<rect x="10" y="45" width="20" height="10" fill="#808080"/>'), d)
cs = doc.layer(photos(leaves)[0].layer)
check("D2 livelli 1 e 2 già usati nel progetto: si prende il 3; i valori scelti dall'utente su C00 passano di là",
      cs.index == 3 and (cs.speed, cs.power_max, cs.power_min, cs.passes, cs.air, cs.dpi)
      == (2000.0, 40.0, 5.0, 2, False, 508.0), (cs.index, cs.speed, cs.power_max, cs.power_min, cs.passes, cs.dpi))
check("D2 con un grigio pieno nel file «Potenza dal grigio» di C00 si accende, come nella 0.20.7", doc.layer(0).gray_power)
d = Document()
d.layer(0).mode = "line"
doc, shapes, leaves = imp(page(LIN + RECT), d)
cs = doc.layer(photos(leaves)[0].layer)
check("D3 C00 non è in Riempimento: il livello delle sfumature parte dai valori di fabbrica delle foto",
      cs.mode == "image" and (cs.speed, cs.power_max) == (1500.0, 30.0), (cs.speed, cs.power_max))
d = Document()
for i in range(1, 30):
    d.add(RectShape(5, 5, layer=i))
doc, shapes, leaves = imp(page(LIN + RECT), d)
check("D4 nessun livello libero: la foto resta su C00 (la separa poi il programma), senza errori",
      photos(leaves)[0].layer == 0 and len(photos(leaves)) == 1)

SAME = (LIN + '<rect x="10" y="5" width="80" height="20" fill="url(#g)"/>'
        '<rect x="10" y="35" width="80" height="20" fill="#808080"/>')
tone, doc, leaves, job = burn(page(SAME), force=False, levels=64)
solid = at(tone, 50, 45)
x128 = 10 + 80 * 128 / 255.0
grad = at(tone, x128, 15)
prof = MachineProfile()
want = 255.0 * (1.0 - doc.layer(0).power_max / 100.0 * (1 - 128 / 255.0))
check("D5 stessa energia: il grigio a metà pieno e lo stesso grigio dentro la sfumatura escono con la stessa potenza "
      "(impostazioni di partenza, 64 livelli)", abs(solid - want) < 0.3 and abs(grad - solid) <= 255 * 0.25 / 63 + 0.3,
      (solid, grad, want))
st = {s.mode: s for s in job.layers}
check("D5 …e alla stessa velocità", st["image"].speed == st["fill"].speed == 3000.0, [(s.mode, s.speed) for s in job.layers])

# ============================================================== E  interfaccia
print("--- E  interfaccia")
from freelasercut.ui.main_window import MainWindow  # noqa: E402

LOGO = page('<defs><linearGradient id="a"><stop style="stop-color:#000000;stop-opacity:1" offset="0"/>'
            '<stop style="stop-color:#ffffff;stop-opacity:1" offset="1"/></linearGradient>'
            '<linearGradient xlink:href="#a" id="g" x1="5" y1="30" x2="95" y2="30" gradientUnits="userSpaceOnUse"/>'
            '<radialGradient id="r" cx="50" cy="30" r="18" fx="44" fy="24" gradientUnits="userSpaceOnUse">'
            '<stop offset="0" style="stop-color:#ffffff"/><stop offset="1" style="stop-color:#303030"/></radialGradient></defs>'
            '<rect style="fill:url(#g);stroke:#000000;stroke-width:0.5" x="5" y="5" width="90" height="50" rx="6"/>'
            '<circle cx="50" cy="30" r="18" style="fill:url(#r)"/>'
            '<rect x="10" y="42" width="22" height="8" style="fill:#808080"/>'
            '<rect x="68" y="42" width="22" height="8" style="fill:#ffffff"/>'
            '<path d="M44,38 L50,26 L56,38 Z" style="fill:#000000"/>')
logo_path = os.path.join(TMP, "logo sfumato.svg")
with open(logo_path, "wb") as fh:
    fh.write(LOGO)
w = MainWindow()
w.resize(1300, 850)
w.show()
app.processEvents()
w.import_files([logo_path])
app.processEvents()
doc = w.editor.doc
leaves = [l for s in doc.shapes for l, _ in s.leaves()]
ph = photos(leaves)
lay = {l.layer for l in ph}
check("E1 importato dalla finestra: due foto sullo stesso livello Immagine in Scala di grigi, senza disegni insieme",
      len(ph) == 2 and len(lay) == 1 and doc.layer(ph[0].layer).mode == "image"
      and doc.layer(ph[0].layer).dither == "grayscale"
      and not [l for l in leaves if l.layer in lay and not isinstance(l, ImageShape)], sig(leaves))
check("E1 i grigi pieni su C00 con «Potenza dal grigio», il contorno nero su C01 in Linea",
      sorted(l.gray for l in leaves if getattr(l, "gray", None) is not None) == [0, 128, 255] and doc.layer(0).gray_power
      and doc.layer(0).mode == "fill" and doc.layer(1).mode == "line", sig(leaves))
check("E1 la barra di stato lo dice", "C02" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
check("E1 il progetto prende il nome del file", doc.name == "logo sfumato", doc.name)
shot = w.grab()
check("E2 il piano si disegna (foto ritagliate comprese)", not shot.isNull() and shot.width() > 500)
job = gcode.generate(doc, w.profile)
check("E3 il lavoro si prepara senza avvisi: Immagine, Riempimento e Linea", not job.warnings
      and sorted(s.mode for s in job.layers) == ["fill", "image", "line"], (job.warnings, [s.mode for s in job.layers]))
n_shapes = len(doc.shapes)
w.editor.undo()
app.processEvents()
gone = len(w.editor.doc.shapes)
w.editor.redo()
app.processEvents()
back = [l for s in w.editor.doc.shapes for l, _ in s.leaves()]
check("E4 Annulla toglie tutto, Ripeti lo rimette con le foto sul livello Immagine",
      gone == 0 and len(w.editor.doc.shapes) == n_shapes and len(photos(back)) == 2
      and w.editor.doc.layer(photos(back)[0].layer).mode == "image", (gone, len(w.editor.doc.shapes)))
proj = os.path.join(TMP, "logo.flcut")
doc.save(proj)
d2 = Document.load(proj)
l2 = [l for s in d2.shapes for l, _ in s.leaves()]
p2 = photos(l2)
check("E5 salvato e riaperto: stesse foto, stessa sagoma, stesso livello",
      len(p2) == 2 and all(a.clip == b.clip and a.layer == b.layer and abs(a.w - b.w) < 1e-6
                           and np.array_equal(np.asarray(doc.images[a.image_id]), np.asarray(d2.images[b.image_id]))
                           for a, b in zip(ph, p2)) and d2.layer(p2[0].layer).mode == "image")
j1 = [l for l in gcode.generate(doc, w.profile).lines if not l.startswith(";")]
j2 = [l for l in gcode.generate(d2, w.profile).lines if not l.startswith(";")]
check("E5 …e lo stesso G-code di prima del salvataggio", j1 == j2 and len(j1) > 1000, (len(j1), len(j2)))
out = os.path.join(TMP, "fuori.svg")
io_formats.export_svg(doc.shapes, doc, out)
check("E6 Esporta SVG funziona con le foto ritagliate", os.path.getsize(out) > 1000)
k40 = MachineProfile()
k40.power_knob = True
tone, d3, l3, job = burn(LOGO, profile=k40)
check("E7 su una macchina con la potenza a manopola (K40) la scala di grigi diventa un retino, con l'avviso; "
      "si incide solo dentro le figure", len(job.warnings) >= 2
      and set(np.unique(tone[int(6 * R):int(40 * R)])) <= {0.0, 255.0}  # le due sfumature (sotto ci sono i grigi pieni)
      and 0.25 < (tone[int(10 * R):int(40 * R), int(10 * R):int(40 * R)] == 0).mean() < 0.95
      and (tone[:int(4.5 * R)] == 255).all(), (job.warnings, np.unique(tone[int(6 * R):int(40 * R)])[:4]))
w.hide()

# ============================================================== I  un file intero come lo scrive Inkscape
print("--- I  un file intero come lo scrive Inkscape")
# Targa di 140 × 90 mm scritta come la salva Inkscape 1.3: livello traslato, sfumature a coppie (le tappe in una, la
# posizione nell'altra con href), gradientTransform, radiale ellittica con il fuoco, riflesso bianco che sfuma nel
# trasparente, scritta in tracciati con la sfumatura a specchio, quadrato ruotato, campione di colore, clone mezzo
# trasparente sopra lo sfondo sfumato, grigi pieni, contorno nero.
TARGA = ('<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
         '<!-- Created with Inkscape (http://www.inkscape.org/) -->'
         '<svg width="140mm" height="90mm" viewBox="0 0 140 90" version="1.1" id="svg1" inkscape:version="1.3.2 (091e20e, 2023-11-25)" sodipodi:docname="targa.svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns="http://www.w3.org/2000/svg" xmlns:svg="http://www.w3.org/2000/svg">'
         '<sodipodi:namedview id="namedview1" pagecolor="#ffffff" bordercolor="#000000" borderopacity="0.25" inkscape:document-units="mm" inkscape:zoom="1.4" inkscape:current-layer="layer1" />'
         '<defs id="defs1"><linearGradient id="linearGradient9" inkscape:collect="always">'
         '<stop style="stop-color:#ffffff;stop-opacity:0.85;" offset="0" id="stop9" />'
         '<stop style="stop-color:#ffffff;stop-opacity:0;" offset="1" id="stop10" /></linearGradient>'
         '<linearGradient id="linearGradient5" inkscape:collect="always">'
         '<stop style="stop-color:#f2f2f2;stop-opacity:1;" offset="0" id="stop5" />'
         '<stop style="stop-color:#4d4d4d;stop-opacity:1;" offset="0.62" id="stop7" />'
         '<stop style="stop-color:#1a1a1a;stop-opacity:1;" offset="1" id="stop6" /></linearGradient>'
         '<linearGradient id="linearGradient1" inkscape:collect="always">'
         '<stop style="stop-color:#000000;stop-opacity:1;" offset="0" id="stop1" />'
         '<stop style="stop-color:#000000;stop-opacity:0;" offset="1" id="stop2" /></linearGradient>'
         '<linearGradient id="swatch3" inkscape:swatch="solid">'
         '<stop style="stop-color:#999999;stop-opacity:1;" offset="0" id="stop3" /></linearGradient>'
         '<linearGradient inkscape:collect="always" xlink:href="#linearGradient1" id="linearGradient2" x1="27" y1="75" x2="153" y2="75" gradientUnits="userSpaceOnUse" />'
         '<radialGradient inkscape:collect="always" xlink:href="#linearGradient5" id="radialGradient6" cx="62.5" cy="70" fx="55.2" fy="62.1" r="24" gradientUnits="userSpaceOnUse" gradientTransform="matrix(1,0,0,1.0833333,0,-5.8333333)" />'
         '<linearGradient inkscape:collect="always" xlink:href="#linearGradient9" id="linearGradient10" x1="62" y1="48" x2="62" y2="63" gradientUnits="userSpaceOnUse" />'
         '<linearGradient inkscape:collect="always" xlink:href="#linearGradient5" id="linearGradient11" x1="-12" y1="0" x2="12" y2="0" gradientUnits="userSpaceOnUse" gradientTransform="rotate(90)" />'
         '<linearGradient inkscape:collect="always" xlink:href="#linearGradient5" id="linearGradient12" gradientUnits="userSpaceOnUse" x1="96" y1="52" x2="146" y2="52" spreadMethod="reflect" gradientTransform="matrix(0.5,0,0,1,48,0)" />'
         '</defs>'
         '<g inkscape:label="Livello 1" inkscape:groupmode="layer" id="layer1" transform="translate(-20,-30)">'
         '<rect style="fill:url(#linearGradient2);fill-opacity:1;stroke:#000000;stroke-width:0.6;stroke-linejoin:round" id="rect1" width="126" height="76" x="27" y="37" ry="9" />'
         '<ellipse style="fill:url(#radialGradient6);fill-opacity:1;stroke:none" id="path3" cx="62.5" cy="70" rx="24" ry="26" />'
         '<path style="fill:url(#linearGradient10);fill-opacity:1;stroke:none" d="m 44,60 c 4,-14 32,-14 37,0 -8,-7 -29,-7 -37,0 z" id="path4" />'
         '<path id="text1" style="fill:url(#linearGradient12);stroke:none" d="m 96,44 h 14 v 4 h -9 v 4 h 8 v 4 h -8 v 8 h -5 z m 18,0 h 5 v 16 h 9 v 4 h -14 z m 31,5 c -2,-1 -4,-1.6 -6,-1.6 -4,0 -6,2.6 -6,6.6 0,4 2,6.6 6,6.6 2,0 4,-0.6 6,-1.6 v 4.4 c -2,1 -4.4,1.4 -7,1.4 -7,0 -10.4,-4.4 -10.4,-10.8 0,-6.4 3.4,-10.8 10.4,-10.8 2.6,0 5,0.4 7,1.4 z" aria-label="FLC" />'
         '<rect style="fill:url(#linearGradient11);stroke:none" id="rect5" width="24" height="24" x="-12" y="-12" transform="matrix(0.8660254,0.5,-0.5,0.8660254,122,88)" />'
         '<rect style="fill:url(#swatch3);fill-opacity:1;stroke:none" id="rect6" width="30" height="7" x="96" y="70" />'
         '<circle style="fill:#ffffff;stroke:none" id="path7" cx="122" cy="88" r="4" />'
         '<path style="fill:#000000;stroke:none" d="m 56.5,82 6,-13 6,13 z" id="path8" />'
         '<use x="0" y="0" xlink:href="#rect6" id="use1" transform="translate(0,28)" style="opacity:0.5" />'
         '</g></svg>').encode()
doc, shapes, leaves = imp(TARGA)
ph = photos(leaves)
check("I1 sei foto sul livello delle sfumature (cinque sfumature e il clone mezzo trasparente), il campione grigio, "
      "il bianco e il nero su C00, il contorno su C01", len(ph) == 6 and len({l.layer for l in ph}) == 1
      and [l.gray for l in leaves if getattr(l, "gray", None) is not None] == [153, 255, 0]
      and [l.layer for l in leaves if isinstance(l, PathShape)] == [1, 0, 0, 0], sig(leaves))
bb = geom.rect_union(l.bounds() for l in leaves)
check("I1 la targa misura 126 × 76 mm (più il mezzo spessore del contorno non conta)",
      abs(bb.width() - 126) < 0.05 and abs(bb.height() - 76) < 0.05, bb)
NOS = TARGA.replace(b"stroke:#000000;stroke-width:0.6;stroke-linejoin:round", b"stroke:none")
ok, v = same(NOS, 140, 90)
check("I2 tolto il contorno (il laser lo traccia come linea, il riferimento lo disegna spesso 0,6 mm): il lavoro "
      "inciso è lo stesso disegno del riferimento", NOS != TARGA and ok, v)
tone, doc, leaves, job = burn(TARGA, 140, 90)
line = [l for l in leaves if l.layer == 1]
length = sum(p.length() for p in geom.flatten(line[0].tf.map(line[0].local_path()), 0.01))
check("I3 con il contorno: una linea di 388,5 mm (rettangolo con gli angoli raccordati), lavoro senza avvisi con "
      "Immagine, Riempimento e Linea", len(line) == 1 and abs(length - 388.5) < 0.5 and not job.warnings
      and sorted(s.mode for s in job.layers) == ["fill", "image", "line"], (length, job.warnings))
check("I3 nel cerchio bianco non si incide, nel triangolo nero potenza piena, il campione grigio al suo tono",
      at(tone, 102, 58) == 255 and at(tone, 42.5, 48) < 1 and abs(at(tone, 90, 43.5) - 153) <= 1,
      [at(tone, x, y) for x, y in ((102, 58), (42.5, 48), (90, 43.5))])

# ============================================================== F  file rovinati o smisurati
print("--- F  file rovinati o smisurati")
BAD = ('<defs><linearGradient id="g" x1="abc" y1="NaN" x2="1e999" gradientTransform="pippo(3)" spreadMethod="boh" '
       'gradientUnits="strano"><stop offset="x" stop-color="nonuncolore"/><stop offset="-3" stop-color="#fff" '
       'stop-opacity="tanto"/><stop/></linearGradient>'
       '<radialGradient id="r" r="-5" fx="inf"><stop offset="0"/><stop offset="1" stop-color="#fff"/></radialGradient>'
       '<linearGradient id="c1" xlink:href="#c2"/><linearGradient id="c2" xlink:href="#c1"/>'
       '<linearGradient id="z" gradientTransform="matrix(0,0,0,0,0,0)">' + BW + '</linearGradient></defs>'
       '<rect x="10" y="10" width="30" height="30" fill="url(#g)"/><rect x="50" y="10" width="30" height="30" fill="url(#r)"/>'
       '<rect x="10" y="45" width="30" height="10" fill="url(#c1)"/><rect x="50" y="45" width="30" height="10" fill="url(#z)"/>'
       '<rect x="85" y="45" width="0" height="10" fill="url(#g)"/><line x1="0" y1="0" x2="5" y2="0" fill="url(#g)" stroke="#000"/>')
try:
    tone, doc, leaves, job = burn(page(BAD))
    err = ""
except Exception as exc:  # noqa: BLE001
    err = repr(exc)
check("F1 numeri, colori e trasformazioni senza senso, sfumature che si richiamano a vicenda, figure senza area: "
      "nessun errore, toni validi", not err and np.isfinite(tone).all() and len(leaves) >= 4, err)
big = page(LIN + '<rect x="0" y="0" width="1900" height="1400" fill="url(#g)"/>', w=1900, h=1400)
doc, shapes, leaves = imp(big)
im = doc.images[photos(leaves)[0].image_id]
check("F2 figura smisurata (1,9 × 1,4 m): la foto resta entro 4 milioni di punti e copre la figura",
      im.size[0] * im.size[1] <= svg_gradient.MAX_PIXELS * 1.01 and photos(leaves)[0].w >= 1902, im.size)
doc, shapes, leaves = imp(page(LIN + '<rect x="10" y="10" width="0.3" height="0.3" fill="url(#g)"/>'))
check("F2 figura minuscola (0,3 mm): una foto piccola ma valida", len(photos(leaves)) == 1
      and min(doc.images[photos(leaves)[0].image_id].size) >= 2)
many = LIN + "".join(f'<rect x="{2 + (i % 20) * 4.8}" y="{2 + (i // 20) * 5.6}" width="4" height="4.6" fill="url(#g)"/>'
                     f'<circle cx="{4 + (i % 20) * 4.8}" cy="{4 + (i // 20) * 5.6}" r="1" fill="#404040"/>'
                     for i in range(200))
t0 = time.time()
doc, shapes, leaves = imp(page(many))
dt = time.time() - t0
check("F3 duecento figure sfumate con duecento grigi sopra: importate in tempi ragionevoli, ognuna con il suo buco",
      len(photos(leaves)) == 200 and all(len(p.clip[0]) == 2 for p in photos(leaves)) and dt < 60, (len(photos(leaves)), dt))
star = "M" + " L".join(f"{50 + (24 if i % 2 else 10) * math.cos(i * math.pi / 400):.3f},"
                       f"{30 + (24 if i % 2 else 10) * math.sin(i * math.pi / 400):.3f}" for i in range(800)) + " Z"
doc, shapes, leaves = imp(page(LIN + f'<path d="{star}" fill="url(#g)"/>'))
check("F4 sagoma con 800 punte: la foto si fa e la sagoma resta leggera",
      len(photos(leaves)) == 1 and sum(len(r) for r in photos(leaves)[0].clip[0]) <= photo_clip.MAX_POINTS)
try:
    got = io_formats.import_svg(page(LIN + RECT), None)
    leaves = [l for s in got for l, _ in s.leaves()]
    okn = len(leaves) == 1 and isinstance(leaves[0], PathShape)
except Exception as exc:  # noqa: BLE001
    okn = False
    leaves = repr(exc)
check("F5 senza un documento dove mettere le foto: come prima (una forma), nessun errore", okn, leaves)
import gzip  # noqa: E402

zpath = os.path.join(TMP, "sfumato.svgz")
with open(zpath, "wb") as fh:
    fh.write(gzip.compress(page(LIN + RECT)))
d = Document()
got = io_formats.import_svg(zpath, d)
check("F6 da un file .svgz", len(photos([l for s in got for l, _ in s.leaves()])) == 1)

# ============================================================== G  guasti messi apposta
print("--- G  guasti messi apposta")
keep_render, keep_tones, keep_stack, keep_margin = (svg_gradient._render, svg_gradient.tones, svg_gradient._stack,
                                                    svg_gradient.MARGIN_MM)
try:
    svg_gradient._render = lambda *a, **k: keep_render(*a, **k)[::-1]
    ok, v = same(page(CASES["lineare inclinata, unità dell'utente"]))
    check("G1 foto capovolta: il confronto con il riferimento se ne accorge", not ok, v)
    svg_gradient._render = keep_render
    svg_gradient.tones = lambda f, x, y: (keep_tones(f, x, y)[0], np.ones(np.shape(x)))
    ok, v = same(page(CASES["dal nero al trasparente (la sfumatura di partenza di Inkscape)"]))
    check("G2 trasparenza delle tappe ignorata: preso", not ok, v)
    svg_gradient.tones = keep_tones

    def no_holes(shapes, filled, tol):
        regions, solids, bounds, visible, cuts = keep_stack(shapes, filled, tol)
        return regions, solids, bounds, {i: regions[i] for i in visible}, {}

    svg_gradient._stack = no_holes
    ok, v = same(page(CASES["bianco e grigio sopra la sfumatura"]))
    check("G3 chi sta sopra non copre più: preso (si brucia nel bianco)", not ok and v[2] > 1000, v)
    ok, v = same(page(GRAD_OVER))
    check("G4 il grigio sotto la sfumatura non viene tagliato: preso (doppia incisione)", not ok, v)
    svg_gradient._stack = keep_stack
    keep_soften = svg_gradient._soften
    svg_gradient._soften = lambda shapes, soft: shapes
    try:
        ok, v = same(page(SOFT, w=104), w=104)
    finally:
        svg_gradient._soften = keep_soften
    check("G4 il grigio mezzo trasparente sopra la sfumatura trattato come pieno: preso", not ok, v)

    def edges():
        """Quanto cambia il tono sull'ultima riga o colonna dentro la figura rispetto all'interno, sui quattro lati:
        due rettangoli messi 0,03 mm fuori dalla griglia del laser (lì un bordo letto male si vede subito)."""
        out = []
        for x0, y0, x1, x2 in ((10.03, 10.03, 0, 1), (9.97, 9.97, 1, 0)):  # il secondo: nero a destra
            g = f'<defs><linearGradient id="g" x1="{x1}" x2="{x2}">{BW}</linearGradient></defs>'
            t = burn(page(g + f'<rect x="{x0}" y="{y0}" width="80" height="30" fill="url(#g)"/>'))[0]
            row = 10.05 if y0 > 10 else 39.95  # sopra per il primo, sotto per il secondo
            col = 10.05 if x0 > 10 else 89.95  # il lato nero: a sinistra per il primo, a destra per il secondo
            out += [abs(at(t, x, row) - at(t, x, 25)) for x in (30.05, 60.05)] + [at(t, col, 25)]
        return max(out)

    svg_gradient.MARGIN_MM = 0.0
    edge = edges()
    check("G5 foto senza margine: sul bordo compare l'alone chiaro che il margine evita", edge > 3, edge)
    svg_gradient.MARGIN_MM = keep_margin
    edge = edges()
    check("G5 …e con il margine no, su nessuno dei quattro lati", edge <= 1, edge)
finally:
    svg_gradient._render, svg_gradient.tones, svg_gradient._stack, svg_gradient.MARGIN_MM = (
        keep_render, keep_tones, keep_stack, keep_margin)

# ============================================================== T  traduzioni
print("--- T  traduzioni")
KEY = "Sfumature dell'SVG importate come foto ritagliate sulla loro forma: livello {0}, in scala di grigi"
for lang in ("en", "es", "pt", "fr", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8") as fh:
        cat = json.load(fh)
    check(f"T l'avviso nuovo è tradotto in {lang}, con il posto per il livello",
          KEY in cat and "{0}" in cat[KEY] and cat[KEY] != KEY, cat.get(KEY))

print(f"\n{sum(results)}/{len(results)} OK" + ("" if RSVG else "  (rsvg-convert non c'è: confronto solo con Qt)"))
sys.exit(0 if all(results) else 1)
