# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Importazione ed esportazione: SVG, DXF, immagini raster; esportazione SVG e DXF (0.23.5).

Le forme importate tornano con l'ingombro che parte da (0,0): l'editor le posiziona
(centro della vista o posizione originale). I colori di linea/riempimento scelgono il
livello con il colore della tavolozza più vicino.
"""
import base64
import io
import math
import os
import re
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QTransform

from . import geom, svg_gradient
from .document import LAYER_COLORS, GroupShape, ImageShape, PathShape, bake_mirror, default_layer
from freelasercut.i18n import tr  # noqa: E402

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp")
VECTOR_EXT = (".svg", ".dxf")


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def nearest_layer(rgb):
    if rgb is None:
        return 0
    best, bd = 0, math.inf
    for i, h in enumerate(LAYER_COLORS):
        c = _hex_to_rgb(h)
        d = sum((a - b) ** 2 for a, b in zip(rgb, c))
        if d < bd:
            best, bd = i, d
    return best


def _normalize(shapes):
    """Sposta le forme in modo che l'ingombro complessivo parta da (0,0)."""
    r = geom.rect_union(s.bounds() for s in shapes)  # 0.20.2: anche linee piatte e punti
    if r.isNull():
        return shapes
    t = QTransform.fromTranslate(-r.left(), -r.top())
    for s in shapes:
        s.apply(t)
    return shapes


# ======================================================================= SVG
# 0.20.7: alcuni programmi scrivono tracciati senza disegno, `<path/>` senza l'attributo «d» (visto in un file
# vero, «Albero Kinder.svg»). La libreria che legge gli SVG si ferma su quell'elemento con «object of type
# 'NoneType' has no len()» e non si importa niente del file. Prima di leggere si dà a quei tracciati un disegno
# vuoto (d=""), che poi viene saltato come tutti i tracciati vuoti; un SVG sano non viene toccato.
_PATH_TAG = re.compile(rb"<(?:[A-Za-z_][\w.-]*:)?path\b(?:\s[^<>]*?)?/?>", re.S)
_HAS_D = re.compile(rb"\sd\s*=")
_WHOLE_TAG = re.compile(rb"<(?:[A-Za-z_][\w.-]*:)?path(?:\s+[\w:.-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'))*\s*/?>")


def clean_svg_bytes(data):
    """Rende (byte, quanti tracciati senza disegno sono stati sistemati)."""
    fixed = 0

    def fix(m):
        nonlocal fixed
        tag = m.group(0)
        # si tocca solo un elemento intero e ben scritto (un «>» dentro un attributo lo taglierebbe a metà)
        if _HAS_D.search(tag) or not _WHOLE_TAG.fullmatch(tag):
            return tag
        fixed += 1
        end = 2 if tag.endswith(b"/>") else 1
        return tag[:-end].rstrip() + b' d=""' + tag[-end:]

    out = _PATH_TAG.sub(fix, data)
    return (out, fixed) if fixed else (data, 0)


SVG_PPI = 0  # 0.22.1: punti per pollice degli SVG senza unità di misura; 0 = li capisce da solo (preferenze)
_ABS_UNIT = re.compile(r"^\s*[-+0-9.eE]+\s*(mm|cm|in|pt|pc|q)\s*$", re.I)


def svg_ppi(data, chosen=None):
    """0.22.1: quanti punti per pollice valgono i «px» (e i numeri senza unità) di questo SVG. -> (ppi, nota).
    Se larghezza e altezza del disegno sono scritte in mm, cm, pollici o punti la misura è già certa e il valore
    non conta. Altrimenti: quello scelto nelle preferenze; se è «da solo», Illustrator scrive a 72, il vecchio
    Inkscape (fino alla 0.48) a 90, tutti gli altri a 96 (lo standard)."""
    chosen = SVG_PPI if chosen is None else chosen
    head = data[:20000].decode("utf-8", "replace")
    m = re.search(r"<svg\b[^>]*>", head, re.S | re.I)
    tag = m.group(0) if m else ""

    def attr(name):
        mm = re.search(r"\s" + name + r"\s*=\s*[\"']([^\"']*)[\"']", tag)
        return mm.group(1) if mm else ""
    if _ABS_UNIT.match(attr("width")) and _ABS_UNIT.match(attr("height")):
        return 96.0, ""
    if chosen in (72, 90, 96):
        return float(chosen), ""
    if "Adobe Illustrator" in head or re.search(r"\bi:pgf|xmlns:i\s*=\s*[\"']&ns_ai", head):
        return 72.0, tr("SVG di Illustrator senza unità di misura: letto a 72 dpi, come lo scrive Illustrator "
                        "(si cambia nelle preferenze)")
    mv = re.search(r"inkscape:version\s*=\s*[\"']0\.(\d+)", head)
    if mv and int(mv.group(1)) < 91:
        return 90.0, tr("SVG di una versione vecchia di Inkscape: letto a 90 dpi, come la scriveva Inkscape "
                        "(si cambia nelle preferenze)")
    return 96.0, ""


def _svg_image_shape(el, img, k):
    """0.25.0 (Evoluzione2): la foto di un SVG con la sua rotazione, il suo specchio e la sua inclinazione.

    Prima si teneva solo il riquadro che la conteneva: una foto girata di 90° tornava dritta e stirata.
    el.transform porta i pixel (colonna, riga verso il basso) nei px della pagina; sul piano sono mm con la Y in su.
    -> ImageShape senza immagine assegnata, o None se la trasformazione non è utilizzabile."""
    try:
        W, H = float(img.width), float(img.height)
        m = el.transform
        a, b, c, d, e, f = (float(v) for v in (m.a, m.b, m.c, m.d, m.e, m.f))
    except (AttributeError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (a, b, c, d, e, f)):
        return None
    w, h = W * math.hypot(a, b) * k, H * math.hypot(c, d) * k
    if w <= 0 or h <= 0 or abs(a * d - b * c) < 1e-12:
        return None
    u, v = k * W / w, k * H / h
    s = ImageShape(None, w, h, layer=0)
    s.set_transform(QTransform(a * u, -b * u, -c * v, d * v, (c * H + e) * k, -(d * H + f) * k))
    return s


def _svg_image_place(leaf, tf, X, Y):
    """Gli attributi di posto di una foto nell'SVG. Dritta: x, y e misure; girata, specchiata o inclinata: le sue
    misure e la matrice (prima si scriveva il riquadro che la conteneva, con i pixel non girati)."""
    if abs(tf.m12()) < 1e-9 and abs(tf.m21()) < 1e-9 and tf.m11() > 0 and tf.m22() > 0:
        r = tf.mapRect(QRectF(0, 0, leaf.w, leaf.h))
        return f'x="{X(r.left()):.3f}" y="{Y(r.bottom()):.3f}" width="{r.width():.3f}" height="{r.height():.3f}"'
    o = tf.map(QPointF(0, leaf.h))  # l'angolo in alto a sinistra dei pixel
    m = (tf.m11(), -tf.m12(), -tf.m21(), tf.m22(), X(o.x()), Y(o.y()))
    return (f'x="0" y="0" width="{leaf.w:.4f}" height="{leaf.h:.4f}" '
            f'transform="matrix({" ".join(f"{v:.7f}" for v in m)})"')


def import_svg(path_or_bytes, doc):
    global LAST_NOTE
    import svgelements as se

    if isinstance(path_or_bytes, str):
        with open(path_or_bytes, "rb") as fh:
            data = fh.read()
    else:
        data = bytes(path_or_bytes)
    if data[:2] == b"\x1f\x8b":  # .svgz
        import gzip
        data = gzip.decompress(data)
    data, _ = clean_svg_bytes(data)
    ppi, note = svg_ppi(data)
    if note:
        LAST_NOTE = note
    svg = se.SVG.parse(io.BytesIO(data), ppi=ppi, reify=True)
    k = 25.4 / ppi  # px -> mm
    shapes = []
    grays = set()
    elements = list(svg.elements())
    # 0.23.8: riempimenti sfumati (core/svg_gradient). Solo se il file ha sfumature: senza, niente cambia
    defs, plain, viewport = _svg_gradients(data, ppi, elements, doc)
    filled = set()  # forme con un riempimento vero grigio o nero: coprono le sfumature e ne sono coperte
    soft = {}  # fra quelle, i grigi mezzi trasparenti: sopra una sfumatura la lasciano vedere (svg_gradient._soften)
    see_through = {}  # 0.23.9: tutti i grigi mezzi trasparenti (anche senza sfumature nel file): {id: (chiaro, opacità)}
    n_thin = 0  # 0.23.9: contorni sfumati troppo sottili per una foto (restano linee)
    for n_el, el in enumerate(elements):
        if isinstance(el, se.Image):
            try:
                el.load(os.path.dirname(path_or_bytes) if isinstance(path_or_bytes, str) else None)
                img = el.image
            except Exception:  # noqa: BLE001
                img = None
            if img is None:
                continue
            iid = uuid.uuid4().hex[:12]
            doc.images[iid] = img.copy()
            s = _svg_image_shape(el, img, k)
            if s is None:  # foto senza una trasformazione leggibile: il suo riquadro
                try:
                    x0, y0, x1, y1 = el.bbox()  # px, trasformazioni già applicate
                except Exception:  # noqa: BLE001
                    x0, y0 = float(el.x or 0), float(el.y or 0)
                    x1, y1 = x0 + float(el.width or img.width), y0 + float(el.height or img.height)
                s = ImageShape(iid, (x1 - x0) * k, (y1 - y0) * k, layer=0)
                s.set_transform(QTransform.fromTranslate(x0 * k, -y1 * k))
            else:
                # una foto specchiata: lo specchio va nei pixel, come quando si specchia sul piano
                doc.images[iid], tf = bake_mirror(doc.images[iid], s.w, s.h, s.tf)
                s.image_id = iid
                s.set_transform(tf)
            shapes.append(s)
            continue
        if not isinstance(el, se.Shape):
            continue
        if isinstance(el, se.Shape) and el.values.get("visibility") == "hidden":
            continue
        try:
            p = se.Path(el)
            # 0.20.7: rettangoli, cerchi ed ellissi con una trasformazione speculare o inclinata (es. «matrix(-1,0,0,1,…)»,
            # file scritti da altri programmi) non vengono «assorbiti» dalla lettura: la trasformazione resta a parte e i
            # punti restano dove sono scritti. Prima finivano nel posto e nella misura sbagliati (cerchio di 175 mm
            # diventato di 46 mm, nell'angolo); ora si applica sempre ai punti.
            if not p.transform.is_identity():
                p = abs(p)
        except Exception:  # noqa: BLE001
            continue
        if len(p) == 0:
            continue
        qp = _svgpath_to_qpath(p, k)
        if qp.isEmpty():
            continue
        stroke, fill = _svg_color(el, "stroke"), _svg_color(el, "fill")
        stop_alpha = 1.0
        # 0.23.9: contorno con una sfumatura. La lettura lo dava per nero: la figura finiva su C00 e veniva riempita
        # tutta di nero. Ora un contorno abbastanza largo diventa la sua fascia sfumata (una foto, come i riempimenti
        # sfumati); uno troppo sottile per una foto resta una linea su C01
        band = None
        thin = False
        spaint = svg_gradient.paint_of(el.values.get("stroke"), defs) if defs else None
        if spaint is not None:
            if spaint[0] == "gradient":
                band = _svg_gradient_stroke(el, plain[n_el] if plain else None, spaint[1], viewport, k)
                thin = band is None and _svg_stroke_visible(el)
                n_thin += thin
                stroke = None
            elif spaint[0] == "solid" and spaint[2] > 0:
                stroke = spaint[1]
            else:
                stroke = None
        # 0.23.9: la regola di riempimento del file. FreeLaserCut riempie pari-dispari; la regola di partenza dell'SVG
        # è «nonzero»: cambia qualcosa solo con sottopercorsi nello stesso verso o figure che si intrecciano
        fq, rule_changed = _svg_fill_path(qp, el)
        paint = svg_gradient.paint_of(el.values.get("fill"), defs) if defs else None
        if paint is not None:  # 0.23.8: il riempimento è una sfumatura del file (la lettura la dava per nera)
            pending = None
            if paint[0] == "gradient":
                pending = _svg_gradient_fill(el, plain[n_el], fq, paint[1], viewport)
                fill = None
            elif paint[0] == "solid" and paint[2] > 0:  # una tappa sola (i campioni di Inkscape): un colore pieno
                fill, stop_alpha = paint[1], paint[2]
            else:
                fill = None
            if pending is not None:
                if stroke is not None:  # il contorno resta una linea, come per i riempimenti grigi
                    line_layer = nearest_layer(stroke)
                    shapes.append(PathShape(qp, layer=LINE_LAYER_FOR_BLACK if line_layer == FILL_LAYER else line_layer))
                elif thin:
                    shapes.append(PathShape(qp, layer=LINE_LAYER_FOR_BLACK))
                shapes.append(pending)
                if band is not None:
                    shapes.append(band)  # il contorno si disegna sopra il riempimento
                continue
        gray = _svg_fill_gray(el, fill, qp, stop_alpha)
        real_fill = gray is not None
        color = stroke or fill
        if gray is not None and gray == 0 and stroke is not None and nearest_layer(stroke) == FILL_LAYER \
                and not rule_changed:
            gray = None  # nero pieno con il contorno nero (un logo tutto nero): una forma sola su C00, come prima
        if gray is None:  # come prima: un colore solo (il contorno se c'è, se no il riempimento)
            if thin and fill is None:
                shapes.append(PathShape(qp, layer=LINE_LAYER_FOR_BLACK))
            elif color is not None or band is None:
                shapes.append(PathShape(qp, layer=nearest_layer(color)))
                if real_fill:
                    filled.add(id(shapes[-1]))
            if band is not None:
                shapes.append(band)
            continue
        # 0.20.7: riempimento grigio (o nero) di una figura chiusa: il riempimento va sul livello
        # C00 (Riempimento) con il suo grigio, il contorno (se c'è) resta una linea sul livello del suo colore
        if stroke is not None or thin:
            line_layer = nearest_layer(stroke) if stroke is not None else FILL_LAYER
            if line_layer == FILL_LAYER:  # contorno nero: non può stare sul livello del riempimento
                line_layer = LINE_LAYER_FOR_BLACK
            shapes.append(PathShape(qp, layer=line_layer))
        f = PathShape(fq, layer=FILL_LAYER)
        f.gray = gray
        shapes.append(f)
        filled.add(id(f))
        if fill is not None and 0 < _svg_fill_opacity(el) * stop_alpha < 0.999:
            see_through[id(f)] = (0.299 * fill[0] + 0.587 * fill[1] + 0.114 * fill[2], _svg_fill_opacity(el) * stop_alpha)
            if defs:
                soft[id(f)] = see_through[id(f)]
        grays.add(gray)
        if band is not None:
            shapes.append(band)
    if see_through:  # 0.23.9: un grigio mezzo trasparente sopra un altro grigio pieno si mescola con lui
        shapes = _svg_over_solids(shapes, filled, see_through, grays)
    if any(isinstance(s, svg_gradient.Fill) for s in shapes):
        layer = _gradient_layer(doc, shapes)
        # se C00 non è in Riempimento (scelta dell'utente) le sue forme non sono riempimenti: non coprono e non
        # vengono coperte
        shapes, made = svg_gradient.resolve(shapes, doc, k, layer,
                                            filled if doc.layer(FILL_LAYER).mode == "fill" else (), soft)
        if made:
            said = tr("Sfumature dell'SVG importate come foto ritagliate sulla loro forma: livello {0}, in scala "
                      "di grigi", doc.layer(layer).label())
            LAST_NOTE = (LAST_NOTE + " · " + said) if note else said
            note = LAST_NOTE
    if n_thin:
        said = tr("{0} contorni sfumati troppo sottili per inciderli come foto: diventano linee sul livello {1}",
                  n_thin, doc.layer(LINE_LAYER_FOR_BLACK).label())
        LAST_NOTE = (LAST_NOTE + " · " + said) if note else said
    _gray_layer_setup(doc, grays)
    shapes = _normalize(shapes)
    return [GroupShape(shapes)] if len(shapes) > 1 else shapes


FILL_LAYER = 0  # 0.20.7: dove vanno i riempimenti grigi degli SVG (C00, Riempimento di partenza)
LINE_LAYER_FOR_BLACK = 1  # e il contorno nero di una figura con riempimento grigio (C01, Linea di partenza)
GRAY_SPREAD = 16  # differenza massima fra rosso, verde e blu perché un colore conti come grigio


def _svg_color(el, attr):
    """Colore (r, g, b) del contorno o del riempimento, None se manca o è trasparente."""
    c = getattr(el, attr, None)
    if c is not None and c.value is not None and getattr(c, "alpha", 255) > 0:
        return (c.red, c.green, c.blue)
    return None


def _svg_fill_gray(el, fill, qp, stop_alpha=1.0):
    """0.20.7: grigio (0 nero … 255 bianco) del riempimento di una figura chiusa, se il riempimento è grigio o nero.
    Trasparenza del riempimento e dell'oggetto schiariscono il grigio (come su un foglio bianco).
    stop_alpha (0.23.8): opacità della tappa, quando il colore viene da una sfumatura con un colore solo.
    None = nessun riempimento da incidere a parte: figura aperta, riempimento colorato, o colore uguale a quello di
    un livello (un SVG esportato da FreeLaserCut o da un altro programma laser rientra come prima)."""
    if fill is None:
        return None
    r, g, b = fill
    if max(fill) - min(fill) > GRAY_SPREAD:
        return None
    hexc = "#{:02X}{:02X}{:02X}".format(r, g, b)
    if hexc in LAYER_COLORS[1:]:
        return None
    if not any(p.closed for p in geom.flatten(qp, 0.1)):
        return None  # una linea aperta ha il riempimento nero di partenza dell'SVG: non è un riempimento vero
    a = _svg_fill_opacity(el) * stop_alpha
    if a <= 0:
        return None
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return int(round(255.0 - (255.0 - lum) * a))


def _svg_fill_opacity(el):
    """Opacità del riempimento per quella dell'oggetto, 0..1."""
    a = getattr(el.fill, "alpha", 255) / 255.0
    try:
        op = float(el.values.get("opacity", 1.0))
    except (TypeError, ValueError):
        op = 1.0
    if not math.isfinite(op):
        op = 1.0
    return a * min(1.0, max(0.0, op))


# ---- 0.23.8: riempimenti sfumati (Evoluzione2, 29/11/2026). I conti stanno in core/svg_gradient
_TOOL_LAYER = 30  # il livello degli strumenti: i livelli di lavoro sono quelli prima


def _svg_gradients(data, ppi, elements, doc):
    """Le sfumature del file e, per ogni elemento, lo stesso elemento letto senza applicare le trasformazioni: serve
    la sua trasformazione intera (le sfumature sono scritte nelle unità dell'elemento) e il suo riquadro di partenza.
    -> (sfumature, elementi «lisci», (larghezza, altezza) della pagina nelle unità dell'utente); ({}, [], …) se il
    file non ha sfumature o qualcosa non torna: allora tutto resta come prima."""
    import svgelements as se

    nothing = ({}, [], (0.0, 0.0))
    if doc is None or not svg_gradient.may_have(data):
        return nothing
    defs = svg_gradient.read_defs(data)
    if not defs:
        return nothing
    viewport = (0.0, 0.0)
    if not any(isinstance(el, se.Shape) and "gradient" in ((svg_gradient.paint_of(el.values.get("fill"), defs) or ("",))[0],
                                                          (svg_gradient.paint_of(el.values.get("stroke"), defs) or ("",))[0])
               for el in elements):
        return defs, [], viewport  # sfumature definite ma non usate come tali (o solo colori pieni): basta così
    try:
        plain_svg = se.SVG.parse(io.BytesIO(data), ppi=ppi, reify=False)
        plain = list(plain_svg.elements())
    except Exception:  # noqa: BLE001
        return nothing
    if len(plain) != len(elements) or any(type(a) is not type(b) for a, b in zip(plain, elements)):
        return nothing  # le due letture devono dare gli stessi elementi nello stesso ordine
    vb = getattr(plain_svg, "viewbox", None)
    try:
        viewport = (float(vb.width), float(vb.height))
    except (AttributeError, TypeError, ValueError):
        try:
            viewport = (float(plain_svg.width), float(plain_svg.height))
        except (AttributeError, TypeError, ValueError):
            viewport = (0.0, 0.0)
    return defs, plain, viewport


def _svg_gradient_fill(el, plain_el, qp, gradient, viewport):
    """Una figura chiusa con il riempimento sfumato → svg_gradient.Fill; None se non c'è niente da riempire (linea
    aperta, riempimento trasparente, sfumatura che non disegna)."""
    opacity = _svg_fill_opacity(el)
    if opacity <= 0 or not any(p.closed for p in geom.flatten(qp, 0.1)):
        return None
    try:
        m = plain_el.transform
        ctm = [[m.a, m.c, m.e], [m.b, m.d, m.f], [0.0, 0.0, 1.0]]
        bbox = plain_el.bbox(transformed=False)
    except Exception:  # noqa: BLE001
        return None
    if bbox is None:
        return None
    return svg_gradient.make_fill(qp, gradient, ctm, bbox, viewport, opacity)


# ---- 0.23.9: regola di riempimento, contorni sfumati, grigi mezzi trasparenti sopra altri grigi
BAND_MIN_MM = 0.3  # un contorno sfumato più sottile di così non si incide come foto: resta una linea (C01)
_AREA_EPS = 1e-4  # mm²


def _area(polys):
    return abs(sum(p.area() for p in polys))


def _svg_fill_rule(el):
    r = str(el.values.get("fill-rule") or "nonzero").strip().lower()
    return "evenodd" if r == "evenodd" else "nonzero"


def _svg_fill_path(qp, el):
    """La zona del riempimento con la regola scritta nel file. FreeLaserCut riempie sempre pari-dispari; la regola di
    partenza dell'SVG è «nonzero» (quella di Inkscape). Le due danno la stessa zona salvo che con sottopercorsi nello
    stesso verso (il foro diventa pieno) o figure che si intrecciano (la stella a cinque punte è piena): solo allora il
    contorno del riempimento diventa quello della zona nonzero. -> (percorso, cambiato?)"""
    if _svg_fill_rule(el) == "evenodd":
        return qp, False
    closed = [p for p in geom.flatten(qp, geom.FLATTEN_TOL) if p.closed and len(p.pts) >= 3]
    if not closed:
        return qp, False
    nz = geom.union_all(closed)
    if abs(_area(nz) - _area(geom.union_evenodd(closed))) <= max(_AREA_EPS, 1e-6 * _area(nz)):
        return qp, False
    return geom.polys_to_path(nz), True


def _svg_stroke_opacity(el):
    """Opacità del contorno per quella dell'oggetto, 0..1."""
    out = 1.0
    for name in ("stroke-opacity", "opacity"):
        try:
            v = float(el.values.get(name, 1.0))
        except (TypeError, ValueError):
            v = 1.0
        out *= min(1.0, max(0.0, v)) if math.isfinite(v) else 1.0
    return out


def _svg_stroke_visible(el):
    try:
        return float(el.values.get("stroke-width", 1.0)) > 0 and _svg_stroke_opacity(el) > 0
    except (TypeError, ValueError):
        return _svg_stroke_opacity(el) > 0


def _svg_dashes(el, width):
    """Il tratteggio del contorno nelle unità di Qt (multipli della larghezza) e lo scostamento, o (None, 0)."""
    raw = str(el.values.get("stroke-dasharray") or "").strip().lower()
    if not raw or raw == "none" or not width > 0:
        return None, 0.0
    try:
        vals = [float(v) for v in raw.replace(",", " ").split()]
    except ValueError:
        return None, 0.0
    if not vals or any(v < 0 or not math.isfinite(v) for v in vals) or sum(vals) <= 0:
        return None, 0.0
    if len(vals) % 2:
        vals = vals * 2
    try:
        off = float(el.values.get("stroke-dashoffset") or 0.0)
    except (TypeError, ValueError):
        off = 0.0
    return [max(v / width, 1e-6) for v in vals], (off / width if math.isfinite(off) else 0.0)


def _svg_gradient_stroke(el, plain_el, gradient, viewport, k):
    """0.23.9: un contorno con la sfumatura → svg_gradient.Fill della sua fascia (larghezza, punte, angoli e tratteggio
    del file), oppure None se il contorno è troppo sottile per una foto (sotto BAND_MIN_MM) o non disegna niente.
    La fascia si costruisce nelle unità dell'elemento e poi si porta sulla pagina con la sua trasformazione intera,
    così una scala diversa in X e in Y allarga il contorno come nel file. La sfumatura si stende sul riquadro della
    figura senza contorno, come vuole l'SVG."""
    import svgelements as se
    from PySide6.QtGui import QPainterPathStroker

    if plain_el is None:
        return None
    opacity = _svg_stroke_opacity(el)
    try:
        w = float(plain_el.values.get("stroke-width", 1.0))
        m = plain_el.transform
        scale = math.sqrt(abs(m.a * m.d - m.b * m.c))
    except (AttributeError, TypeError, ValueError):
        return None
    if not (opacity > 0 and math.isfinite(w) and w > 0 and w * scale * k >= BAND_MIN_MM):
        return None
    try:
        local = se.Path(plain_el)
        local.transform = se.Matrix()  # i punti come sono scritti: la trasformazione si applica dopo la fascia
        user = _svgpath_to_qpath(local, 1.0)
    except Exception:  # noqa: BLE001
        return None
    user = QTransform.fromScale(1.0, -1.0).map(user)  # _svgpath_to_qpath ribalta la Y: qui serve com'è nel file
    st = QPainterPathStroker()
    st.setWidth(w)
    cap = str(el.values.get("stroke-linecap") or "butt").strip().lower()
    st.setCapStyle({"round": Qt.RoundCap, "square": Qt.SquareCap}.get(cap, Qt.FlatCap))
    join = str(el.values.get("stroke-linejoin") or "miter").strip().lower()
    st.setJoinStyle({"round": Qt.RoundJoin, "bevel": Qt.BevelJoin}.get(join, Qt.SvgMiterJoin))
    try:
        ml = float(el.values.get("stroke-miterlimit") or 4.0)
    except (TypeError, ValueError):
        ml = 4.0
    st.setMiterLimit(ml if math.isfinite(ml) and ml >= 1 else 4.0)
    dashes, off = _svg_dashes(el, w)
    if dashes:
        st.setDashPattern(dashes)
        st.setDashOffset(off)
    outline = st.createStroke(user)
    page = QTransform(m.a, m.b, m.c, m.d, m.e, m.f) * QTransform.fromScale(k, -k)
    region = geom.union_all([p for p in geom.flatten(page.map(outline), geom.FLATTEN_TOL)
                             if p.closed and len(p.pts) >= 3])
    if _area(region) <= _AREA_EPS:
        return None
    try:
        ctm = [[m.a, m.c, m.e], [m.b, m.d, m.f], [0.0, 0.0, 1.0]]
        bbox = plain_el.bbox(transformed=False)
    except Exception:  # noqa: BLE001
        return None
    if bbox is None:
        return None
    return svg_gradient.make_fill(geom.polys_to_path(region), gradient, ctm, bbox, viewport, opacity)


def _svg_over_solids(shapes, filled, see_through, grays):
    """0.23.9: un grigio mezzo trasparente (see_through: {id: (chiaro del colore, opacità)}) sopra altri grigi pieni.
    Fino alla 0.23.8 schiariva verso il bianco anche dove sotto c'era un grigio. Ora, dove sotto (la cosa più in alto
    fra quelle disegnate prima) c'è un riempimento grigio o nero, nasce un pezzo in più con il tono mescolato come
    nell'SVG: opacità × colore + (1 − opacità) × grigio sotto. Il pezzo sta subito sopra la forma trasparente (nel
    lavoro chi sta sopra vince). Dove sotto c'è una sfumatura non si tocca niente: ci pensa svg_gradient.
    -> forme (i pezzi nuovi sono aggiunti anche a filled e grays)."""
    canvas = []  # (zona, riquadro, grigio visto; None = una sfumatura)
    out = []

    def bbox(polys):
        xs = [x for p in polys for x, _ in p.pts]
        ys = [y for p in polys for _, y in p.pts]
        return min(xs), min(ys), max(xs), max(ys)

    def meet(a, b):
        return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

    for s in shapes:
        out.append(s)
        if isinstance(s, svg_gradient.Fill):
            region = svg_gradient._region(s.qpath, svg_gradient.CLIP_TOL)
            if region:
                canvas.append((region, bbox(region), None))
            continue
        if id(s) not in filled:
            continue
        region = geom.union_evenodd([p for p in geom.flatten(s.path(), geom.FLATTEN_TOL)
                                     if p.closed and len(p.pts) >= 3])
        if not region:
            continue
        rb = bbox(region)
        gray = getattr(s, "gray", None)
        tone = see_through.get(id(s))
        if tone is None:
            canvas.append((region, rb, 0.0 if gray is None else float(gray)))
            continue
        lum, a = tone
        canvas_new = [(region, rb, a * lum + (1.0 - a) * 255.0)]
        rest = region
        for under, ub, ug in reversed(canvas):
            if not meet(rb, ub):
                continue
            both = geom.boolean(rest, under, "intersection")
            if _area(both) > _AREA_EPS:
                if ug is None:
                    canvas_new.append((both, bbox(both), None))
                else:
                    g = int(round(a * lum + (1.0 - a) * ug))
                    piece = PathShape(geom.polys_to_path(both), layer=FILL_LAYER)
                    piece.gray = g
                    out.append(piece)
                    filled.add(id(piece))
                    grays.add(g)
                    canvas_new.append((both, bbox(both), a * lum + (1.0 - a) * ug))
                rest = geom.boolean(rest, under, "difference")
                if _area(rest) <= _AREA_EPS:
                    break
        canvas.extend(canvas_new)
    return out


def _gradient_layer(doc, shapes):
    """Il livello delle sfumature: un livello libero, in Immagine e Scala di grigi. Velocità, potenze, passate, aria e
    finezza sono quelle del livello dei riempimenti (C00), così un grigio pieno e lo stesso grigio dentro una
    sfumatura ricevono la stessa energia. Come per le foto spostate su un livello libero (`keep_photos_apart`), il
    livello parte dai valori di fabbrica. Se non c'è un livello libero: C00, e ci pensa `keep_photos_apart`."""
    used = set(doc.used_layer_indices()) | {s.layer for s in shapes if not isinstance(s, svg_gradient.Fill)}
    index = next((i for i in range(1, _TOOL_LAYER) if i not in used), None)
    if index is None:
        return FILL_LAYER
    cs = default_layer(index)
    cs.mode, cs.dither = "image", "grayscale"
    src = doc.layer(FILL_LAYER)
    if src.mode == "fill":
        cs.speed, cs.power_max, cs.power_min, cs.passes, cs.air = \
            src.speed, src.power_max, src.power_min, src.passes, src.air
        if src.interval > 0:
            cs.dpi = min(1000.0, max(50.0, round(25.4 / src.interval, 1)))
    doc.layers[index] = cs
    return index


def _gray_layer_setup(doc, grays):
    """0.20.7: se il file ha riempimenti con grigi diversi dal nero, sul livello dei riempimenti si accende
    «Potenza dal grigio» (solo se il livello è in Riempimento: una scelta diversa dell'utente non si tocca).
    Senza, un riempimento bianco verrebbe inciso alla potenza massima."""
    if doc is None or not any(g > 0 for g in grays):
        return
    cs = doc.layer(FILL_LAYER)
    if cs.mode == "fill":
        cs.gray_power = True


def _svgpath_to_qpath(p, k):
    import svgelements as se

    qp = QPainterPath()

    def P(pt):
        return pt.x * k, -pt.y * k

    for seg in p:
        if isinstance(seg, se.Move):
            qp.moveTo(*P(seg.end))
        elif isinstance(seg, se.Close):
            qp.closeSubpath()
        elif isinstance(seg, se.Line):
            qp.lineTo(*P(seg.end))
        elif isinstance(seg, se.CubicBezier):
            qp.cubicTo(*P(seg.control1), *P(seg.control2), *P(seg.end))
        elif isinstance(seg, se.QuadraticBezier):
            qp.quadTo(*P(seg.control), *P(seg.end))
        elif isinstance(seg, se.Arc):
            for cub in seg.as_cubic_curves():
                qp.cubicTo(*P(cub.control1), *P(cub.control2), *P(cub.end))
        else:
            try:
                qp.lineTo(*P(seg.end))
            except Exception:  # noqa: BLE001
                pass
    return qp


# ======================================================================= DXF
_DXF_UNITS = {0: 1.0, 1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0, 8: 0.0000254, 9: 0.0254, 10: 914.4}


# 0.19.6: DXF scritti male da alcuni programmi, con valori numerici vuoti (es. «62» = colore senza numero: visto in
# un file vero, «Invalid tag (code=62, value="")»). ezdxf li rifiuta, anche nel suo modo «recupera». Prima di leggere
# si sistemano i valori numerici vuoti (clean_dxf_bytes); un DXF sano non viene toccato.
LAST_NOTE = ""  # avviso dell'ultima importazione (lo mostra la finestra), vuoto se non c'è niente da dire


def _dxf_numeric_code(c):
    return (10 <= c <= 59 or 60 <= c <= 99 or 110 <= c <= 149 or 160 <= c <= 179 or 210 <= c <= 239
            or 270 <= c <= 289 or 370 <= c <= 389 or 400 <= c <= 409 or 420 <= c <= 429 or 440 <= c <= 459
            or 460 <= c <= 469 or 1010 <= c <= 1071)


def clean_dxf_bytes(data, zero_everywhere=False):
    """Valori numerici vuoti. Nell'intestazione (HEADER) ogni variabile deve avere il suo valore: lì il vuoto diventa
    0; altrove la coppia si toglie (l'attributo prende il valore di partenza), oppure diventa 0 anche lì con
    zero_everywhere. -> (byte puliti, quanti valori vuoti)."""
    lines = data.splitlines(keepends=True)
    out, fixed, i = [], 0, 0
    in_header, after_section = False, False
    while i + 1 < len(lines):
        code, val = lines[i].strip(), lines[i + 1].strip()
        if code == b"2" and after_section:
            in_header = val == b"HEADER"
        after_section = code == b"0" and val == b"SECTION"
        if code == b"0" and val == b"ENDSEC":
            in_header = False
        if code.lstrip(b"-").isdigit() and _dxf_numeric_code(int(code)) and val == b"":
            fixed += 1
            if in_header or zero_everywhere:
                eol = lines[i + 1][len(lines[i + 1].rstrip(b"\r\n")):] or b"\n"
                out += [lines[i], b"0" + eol]
            i += 2
            continue
        out += [lines[i], lines[i + 1]]
        i += 2
    out += lines[i:]
    return b"".join(out), fixed


def read_dxf(path):
    """ezdxf.readfile; se il file ha valori vuoti li sistema (clean_dxf_bytes) e riprova, poi con gli zeri dappertutto,
    poi il modo «recupera» di ezdxf. -> (disegno, valori vuoti sistemati)."""
    import tempfile

    import ezdxf
    from ezdxf import recover

    try:
        return ezdxf.readfile(path), 0
    except ezdxf.DXFStructureError as first:
        with open(path, "rb") as fh:
            raw = fh.read()
        for zero in (False, True):
            data, fixed = clean_dxf_bytes(raw, zero_everywhere=zero)
            if not fixed:
                break
            fd, tmp = tempfile.mkstemp(suffix=".dxf")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                try:
                    return ezdxf.readfile(tmp), fixed
                except Exception:  # noqa: BLE001
                    try:
                        return recover.readfile(tmp)[0], fixed
                    except Exception:  # noqa: BLE001
                        pass
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        try:
            return recover.readfile(path)[0], 0
        except Exception:  # noqa: BLE001
            raise first from None


def _dxf_color(dwg, ent, insert=None):
    """0.22.1: il colore vero di una linea DXF. Prima si leggeva solo il colore RGB scritto sulla linea; quasi tutti
    i programmi invece usano i colori numerati di AutoCAD (1 rosso, 5 blu…) o il colore del layer DXF («DaLayer»),
    e così tutto finiva nel primo livello (il taglio rosso si perdeva). -> (r, g, b) o None."""
    from ezdxf.colors import aci2rgb

    def from_layer(name):
        try:
            lay = dwg.layers.get(name)
        except Exception:  # noqa: BLE001  layer non dichiarato
            return None
        if lay.dxf.hasattr("true_color"):
            tc = lay.dxf.true_color
            return ((tc >> 16) & 255, (tc >> 8) & 255, tc & 255)
        return _aci(abs(lay.dxf.get("color", 7)))

    def _aci(n):
        if n == 7 or not 1 <= n <= 255:
            return (0, 0, 0)  # 7 = bianco su fondo nero, nero su fondo bianco: è il «nero» del disegno
        r, g, b = aci2rgb(n)
        return (r, g, b)

    if ent.dxf.hasattr("true_color"):
        tc = ent.dxf.true_color
        return ((tc >> 16) & 255, (tc >> 8) & 255, tc & 255)
    aci = ent.dxf.get("color", 256)
    if aci == 0 and insert is not None:  # «DaBlocco»: il colore del blocco inserito
        return _dxf_color(dwg, insert)
    if aci in (0, 256):  # «DaLayer» (e «DaBlocco» fuori da un blocco)
        return from_layer(ent.dxf.get("layer", "0"))
    return _aci(aci)


def import_dxf(path, doc):
    global LAST_NOTE
    from ezdxf import path as dxfpath
    from ezdxf.path import Command

    dwg, removed = read_dxf(path)
    LAST_NOTE = tr("Il file DXF era scritto male ({0} valori vuoti): sistemato e importato", removed) if removed else ""
    k = _DXF_UNITS.get(dwg.header.get("$INSUNITS", 4), 1.0) or 1.0
    shapes = []
    msp = dwg.modelspace()
    for e in msp:
        try:
            if e.dxftype() in ("INSERT",):
                ents = list(e.virtual_entities())
            else:
                ents = [e]
            for ent in ents:
                try:
                    p = dxfpath.make_path(ent)
                except (TypeError, ValueError, AttributeError):
                    continue
                qp = QPainterPath()
                qp.moveTo(p.start.x * k, p.start.y * k)
                for cmd in p.commands():
                    if cmd.type == Command.MOVE_TO:
                        qp.moveTo(cmd.end.x * k, cmd.end.y * k)
                    elif cmd.type == Command.LINE_TO:
                        qp.lineTo(cmd.end.x * k, cmd.end.y * k)
                    elif cmd.type == Command.CURVE3_TO:
                        qp.quadTo(cmd.ctrl.x * k, cmd.ctrl.y * k, cmd.end.x * k, cmd.end.y * k)
                    elif cmd.type == Command.CURVE4_TO:
                        qp.cubicTo(cmd.ctrl1.x * k, cmd.ctrl1.y * k, cmd.ctrl2.x * k, cmd.ctrl2.y * k,
                                   cmd.end.x * k, cmd.end.y * k)
                if p.is_closed:
                    qp.closeSubpath()
                if qp.elementCount() > 1:
                    color = None
                    try:
                        color = _dxf_color(dwg, ent, e if ent is not e else None)
                    except Exception:  # noqa: BLE001
                        from .. import diag as _diag

                        _diag.ignored("DXF: colore")
                    shapes.append(PathShape(qp, layer=nearest_layer(color) if color else 0))
        except Exception:  # noqa: BLE001
            continue
    shapes = _normalize(shapes)
    return [GroupShape(shapes)] if len(shapes) > 1 else shapes


# ======================================================================= immagini
PHOTO_MM = 100.0  # lato lungo delle foto importate senza una risoluzione vera (si ridimensionano dopo)


def _upright_8bit(img):
    """Foto dei telefoni: la rotazione sta nei dati EXIF (senza, una foto in verticale arrivava coricata).
    Immagini a 16 bit o in virgola (scanner, programmi di grafica): portate a 0–255 in proporzione, invece di
    tagliarle a 255 (prima un grigio medio a 16 bit diventava bianco e non si incideva)."""
    from PIL import Image, ImageOps

    try:
        info = dict(img.info)
        img = ImageOps.exif_transpose(img) or img
        img.info.update({k: v for k, v in info.items() if k not in img.info})
    except Exception:  # noqa: BLE001  EXIF rovinato: la lascio com'è
        from .. import diag as _diag

        _diag.ignored("immagine: EXIF")
    if img.mode in ("I;16", "I;16B", "I;16L", "I;16N", "I", "F"):
        import numpy as np

        a = np.asarray(img, dtype=np.float64)
        top = float(a.max()) if a.size else 0.0
        if img.mode.startswith("I;16") or 255 < top <= 65535:
            a = a / 257.0
        elif img.mode == "F" and top <= 1.0:
            a = a * 255.0
        elif top > 65535:
            lo = float(a.min())
            a = (a - lo) / max(top - lo, 1e-9) * 255.0
        info = dict(img.info)
        img = Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8), "L")
        img.info.update(info)
    return img


def import_image(path_or_pil, doc, max_size=None, photo_mm=None):
    """photo_mm: le foto grandi senza risoluzione vera (fotocamere e telefoni dichiarano 72-96 dpi o nulla)
    arrivano con questo lato lungo invece che grandi quanto il piano: a 10 punti/mm una foto da 36 cm sono
    quasi 10 milioni di punti, ore di incisione e minuti solo per preparare il lavoro."""
    from PIL import Image

    img = Image.open(path_or_pil) if isinstance(path_or_pil, str) else path_or_pil
    img.load()
    dpi = img.info.get("dpi", (0, 0))[0] or 0
    img = _upright_8bit(img)
    no_dpi = not dpi or dpi <= 96
    if not dpi or dpi < 30:
        dpi = 254.0  # 10 pixel/mm se l'immagine non dichiara la risoluzione
    w = img.width / dpi * 25.4
    h = img.height / dpi * 25.4
    if photo_mm and no_dpi and max(img.width, img.height) >= 1200 and max(w, h) > photo_mm:
        f = photo_mm / max(w, h)
        w, h = w * f, h * f
    if max_size:
        mw, mh = max_size
        f = min(1.0, mw / w, mh / h)
        w, h = w * f, h * f
    alpha = img.mode in ("RGBA", "LA", "P", "PA", "RGBa", "La") or "transparency" in img.info
    keep = img.convert("RGBA") if alpha else img.convert("L")
    iid = uuid.uuid4().hex[:12]
    doc.images[iid] = keep
    return [ImageShape(iid, w, h, layer=0)]


def import_file(path, doc, max_size=None, photo_mm=None):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".svg":
        return import_svg(path, doc)
    if ext == ".dxf":
        return import_dxf(path, doc)
    if ext in IMAGE_EXT:
        return import_image(path, doc, max_size, photo_mm)
    if is_gerber(path):
        return import_gerber([path], doc)[0]
    raise ValueError(tr("formato non supportato: {0}", ext))


# ======================================================================= Gerber ed Excellon (circuiti stampati)
_NOT_GERBER = VECTOR_EXT + IMAGE_EXT + (".lbrn2", ".lbrn", ".flcut", ".fbrn", ".gcode", ".nc", ".gc", ".ngc")
_GERBER_LAYERS = {"copper": (0, "fill"), "drill": (0, "fill"), "other": (1, "fill"), "profile": (2, "line")}


def gerber_globs():
    """Le estensioni dei file dei circuiti stampati, per la finestra «Importa»."""
    from . import gerber

    return " ".join("*" + e for e in gerber.GERBER_EXT + gerber.DRILL_EXT)


def is_gerber(path):
    """Vero se il file è un Gerber o un file di fori Excellon. Decide il contenuto, non l'estensione
    (i programmi per circuiti usano decine di estensioni diverse, e anche .txt)."""
    from . import gerber

    if os.path.splitext(path)[1].lower() in _NOT_GERBER or not os.path.isfile(path):
        return False
    return gerber.sniff(path) is not None


def load_gerber(paths):
    """Legge i file di una basetta. Ritorna (file letti, [(nome, errore)])."""
    from . import gerber

    files, errors = [], []
    for p in paths:
        try:
            files.append(gerber.load(p))
        except (gerber.GerberError, OSError) as exc:
            errors.append((os.path.basename(p), str(exc)))
        except Exception as exc:  # noqa: BLE001  file di terzi rovinato: mai un errore non gestito
            errors.append((os.path.basename(p), tr("file non leggibile ({0})", type(exc).__name__)))
    return files, errors


def gerber_shapes(board, doc, side=None):
    """La basetta calcolata -> forme del progetto, con l'ingombro che parte da (0,0) come gli altri import.

    Ogni pezzo va su un livello **non usato da nessuna forma del progetto** (così cambiare il modo del livello,
    Riempimento per le aree e Linea per il contorno, non tocca il lavoro già fatto); tutta la basetta è un gruppo
    solo, perché rame, contorno e fori restino a registro.

    Due facce (board.two_sided): side = "top" (predefinito) o "bottom". Le due facce usano gli **stessi livelli**
    (stesse impostazioni di incisione) e la **stessa origine**, quella dell'ingombro comune: messe nella stessa
    posizione su due piani di lavoro, combaciano."""
    if board.two_sided and side is None:
        side = "top"
    chosen = getattr(board, "_flc_layers", None)
    if chosen is None:
        chosen = board._flc_layers = {}
    used = {leaf.layer for s in doc.all_shapes() for leaf, _ in s.leaves()} | set(chosen.values())
    parts = []
    count = {}
    for ly in board.side_layers(side):
        prefer, mode = _GERBER_LAYERS[ly.role]
        if ly.kind == "line":
            mode = "line"
        key = (ly.role, ly.kind, count.get((ly.role, ly.kind), 0))  # lo stesso pezzo dell'altra faccia: stesso livello
        count[(ly.role, ly.kind)] = key[2] + 1
        if key in chosen:
            idx = chosen[key]
        else:
            free = [i for i in list(range(prefer, 30)) + list(range(prefer)) if i not in used]
            idx = free[0] if free else prefer
            if free:
                doc.layer(idx).mode = mode
            chosen[key] = idx
            used.add(idx)
        qp = QPainterPath()
        contours = [c for isl in ly.data for c in isl] if ly.kind == "area" else ly.data
        for c in contours:
            pts, closed = (c, True) if ly.kind == "area" else c
            if len(pts) < 2:
                continue
            qp.moveTo(pts[0][0], pts[0][1])
            for x, y in pts[1:]:
                qp.lineTo(x, y)
            if closed:
                qp.closeSubpath()
        if qp.elementCount() > 1:
            parts.append(PathShape(qp, layer=idx))
    if not parts:
        raise ValueError(tr("i file non contengono nessun disegno"))
    shapes = [GroupShape(parts, layer=parts[0].layer)] if len(parts) > 1 else parts
    t = QTransform.fromTranslate(-board.bounds[0], -board.bounds[1])  # l'ingombro di tutta la basetta, non del pezzo
    for s_ in shapes:
        s_.apply(t)
    return shapes


def import_gerber(paths, doc, opts=None):
    """File Gerber/Excellon di una basetta -> (forme, basetta, errori di lettura). opts: gerber.Options o None."""
    from . import gerber

    files, errors = load_gerber(paths)
    if not files:
        raise ValueError("; ".join(f"{n}: {e}" for n, e in errors) or tr("nessun file"))
    board = gerber.build(files, opts)
    return gerber_shapes(board, doc), board, errors


# ======================================================================= esportazione SVG
def export_svg(shapes, doc, path, bed=None):
    from .geom import flatten

    r = geom.rect_union(s.bounds() for s in shapes)  # 0.20.2: anche linee piatte e punti
    if bed is not None:
        r = QRectF(0, 0, bed[0], bed[1])
    W, H = r.width(), r.height()
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
           f'width="{W:.3f}mm" height="{H:.3f}mm" viewBox="0 0 {W:.3f} {H:.3f}">']

    def X(x):
        return x - r.left()

    def Y(y):
        return r.bottom() - y

    for s in shapes:
        for leaf, tf in s.leaves():
            color = LAYER_COLORS[leaf.layer % len(LAYER_COLORS)]
            if isinstance(leaf, ImageShape):
                img = doc.images.get(leaf.image_id)
                if img is None:
                    continue
                from . import photo_clip

                img = photo_clip.clipped_image(img, leaf)  # 0.20.3: fuori dalla sagoma trasparente
                buf = io.BytesIO()
                img.save(buf, "PNG")
                b64 = base64.b64encode(buf.getvalue()).decode()
                place = _svg_image_place(leaf, tf, X, Y)  # 0.20.6: i pixel interi (fuori trasparenti)
                out.append(f'<image {place} preserveAspectRatio="none" xlink:href="data:image/png;base64,{b64}"/>')
                continue
            qp = tf.map(leaf.local_path())
            d = []
            i = 0
            n = qp.elementCount()
            while i < n:
                e = qp.elementAt(i)
                t = e.type
                if t == QPainterPath.ElementType.MoveToElement:
                    d.append(f"M{X(e.x):.3f} {Y(e.y):.3f}")
                    i += 1
                elif t == QPainterPath.ElementType.LineToElement:
                    d.append(f"L{X(e.x):.3f} {Y(e.y):.3f}")
                    i += 1
                elif t == QPainterPath.ElementType.CurveToElement:
                    e2, e3 = qp.elementAt(i + 1), qp.elementAt(i + 2)
                    d.append(f"C{X(e.x):.3f} {Y(e.y):.3f} {X(e2.x):.3f} {Y(e2.y):.3f} {X(e3.x):.3f} {Y(e3.y):.3f}")
                    i += 3
                else:
                    i += 1
            out.append("<path d=\"{0}\" fill=\"none\" stroke=\"{1}\" stroke-width=\"0.1\"/>".format(" ".join(d), color))
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))


# ======================================================================= esportazione DXF
# 0.23.5 (Modesto): i disegni si salvano anche in DXF, da aprire nei programmi CAD. Millimetri, coordinate del piano
# (l'asse Y verso l'alto, come nel DXF), un layer DXF per ogni livello con il suo colore vero (più il colore numerato
# più vicino, per i programmi vecchi). Ogni tratto diventa una polilinea se ha solo segmenti dritti, una spline se ha
# curve (le curve restano esatte, non spezzettate). Le foto non hanno un equivalente nel DXF: si saltano e si contano.
_DXF_BAD = re.compile(r'[<>/\\":;?*|=`]')


def _dxf_layer_name(doc, idx):
    base = f"C{idx:02d}"
    cs = getattr(doc, "layers", {}).get(idx) if doc is not None else None
    name = (getattr(cs, "name", "") or "").strip()
    if name and name != base:
        base += " " + name
    return _DXF_BAD.sub("_", base)[:200]


def _nearest_aci(rgb):
    from ezdxf.colors import aci2rgb

    best, bd = 1, math.inf
    for n in range(1, 256):
        if n == 7:
            continue
        c = aci2rgb(n)
        d = sum((a - b) ** 2 for a, b in zip(rgb, c))
        if d < bd:
            best, bd = n, d
    return best


def _qpath_subpaths(qp):
    """QPainterPath -> lista di tratti; ogni tratto è (punto iniziale, [("L", p) | ("C", c1, c2, p)])."""
    out = []
    cur = None
    i, n = 0, qp.elementCount()
    while i < n:
        e = qp.elementAt(i)
        t = e.type
        if t == QPainterPath.ElementType.MoveToElement:
            cur = ((e.x, e.y), [])
            out.append(cur)
            i += 1
        elif t == QPainterPath.ElementType.LineToElement:
            if cur is None:
                cur = ((e.x, e.y), [])
                out.append(cur)
            else:
                cur[1].append(("L", (e.x, e.y)))
            i += 1
        elif t == QPainterPath.ElementType.CurveToElement and i + 2 < n:
            e2, e3 = qp.elementAt(i + 1), qp.elementAt(i + 2)
            if cur is None:
                cur = ((e.x, e.y), [])
                out.append(cur)
            cur[1].append(("C", (e.x, e.y), (e2.x, e2.y), (e3.x, e3.y)))
            i += 3
        else:
            i += 1
    return out


def export_dxf(shapes, doc, path):
    """Scrive le forme in un file DXF (R2010, millimetri). -> (tratti scritti, foto saltate)."""
    import ezdxf
    from ezdxf.math import Bezier4P, Vec3, bezier_to_bspline

    dwg = ezdxf.new("R2010", setup=False)
    dwg.header["$INSUNITS"] = 4  # millimetri
    dwg.header["$MEASUREMENT"] = 1
    msp = dwg.modelspace()
    made = {}

    def layer_for(idx):
        if idx not in made:
            name = _dxf_layer_name(doc, idx)
            rgb = _hex_to_rgb(LAYER_COLORS[idx % len(LAYER_COLORS)])
            if name in dwg.layers:
                name = f"{name} {idx}"
            lay = dwg.layers.add(name)
            lay.color = _nearest_aci(rgb)
            lay.rgb = rgb
            made[idx] = name
        return made[idx]

    n_ent = n_img = 0
    eps = 1e-6
    for s in shapes:
        for leaf, tf in s.leaves():
            if isinstance(leaf, ImageShape):
                n_img += 1
                continue
            qp = tf.map(leaf.local_path())
            attrs = {"layer": layer_for(leaf.layer)}
            for start, segs in _qpath_subpaths(qp):
                if not segs:
                    continue
                if not any(sg[0] == "C" for sg in segs):
                    pts = [start] + [sg[1] for sg in segs]
                    closed = len(pts) > 2 and math.dist(pts[0], pts[-1]) < eps
                    if closed:
                        pts = pts[:-1]
                    if len(pts) < 2:
                        continue
                    msp.add_lwpolyline(pts, format="xy", close=closed, dxfattribs=attrs)
                    n_ent += 1
                    continue
                curves = []
                p0 = start
                for sg in segs:
                    if sg[0] == "L":
                        p1 = sg[1]
                        if math.dist(p0, p1) < eps:
                            continue
                        dx, dy = (p1[0] - p0[0]) / 3.0, (p1[1] - p0[1]) / 3.0
                        cps = (p0, (p0[0] + dx, p0[1] + dy), (p1[0] - dx, p1[1] - dy), p1)
                    else:
                        p1 = sg[3]
                        cps = (p0, sg[1], sg[2], p1)
                    curves.append(Bezier4P([Vec3(x, y, 0) for x, y in cps]))
                    p0 = p1
                if not curves:
                    continue
                sp = msp.add_spline(dxfattribs=attrs)
                sp.apply_construction_tool(bezier_to_bspline(curves))
                n_ent += 1
    dwg.saveas(path)
    return n_ent, n_img
