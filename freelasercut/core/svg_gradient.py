# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.8: riempimenti sfumati degli SVG (sfumature lineari e radiali, come le salva Inkscape).

Prima una figura con il riempimento sfumato arrivava come nero pieno: la lettura dell'SVG non conosce le sfumature e
le dà per nere (Evoluzione2, 29/11/2026). Ora la figura diventa una **foto ritagliata sulla sua forma**
(`ImageShape.clip`, core/photo_clip): i pixel sono il chiaro-scuro della sfumatura, il bordo resta quello vettoriale
della figura. Va su un livello Immagine in Scala di grigi, quindi il laser cambia potenza punto per punto.

Il modello del dato, un punto solo per ogni conversione:
- **Spazio della sfumatura → pagina.** Un punto della pagina (px dell'SVG, trasformazioni comprese) torna nello spazio
  della sfumatura con `Fill.inv`, l'inversa di: trasformazione dell'elemento · riquadro dell'elemento (solo con
  `objectBoundingBox`) · `gradientTransform`. Lì il tono è una funzione di una sola variabile t (`_t_of`).
- **Pagina → piano.** x = X·k, y = −Y·k (mm, Y in su), come per tutte le forme importate (`io_formats`).
- **Tono.** Chiarezza 0 nero … 255 bianco; la trasparenza (delle tappe, del riempimento, dell'oggetto) lascia vedere
  quello che c'è sotto nel file: bianco se non c'è niente, altrimenti i riempimenti grigi e le sfumature sotto.
- **Grigi trasparenti sopra una sfumatura.** Un riempimento grigio mezzo trasparente che sta sopra una sfumatura non
  è più un tono solo (sotto si vede la sfumatura): diventa anche lui una foto ritagliata (`_soften`). Dove sotto non
  c'è una sfumatura resta com'era nella 0.20.7: un grigio pieno, schiarito come su un foglio bianco.
- **Chi sta sopra copre.** Come nel file: i riempimenti di C00 e le sfumature disegnati dopo bucano la sagoma delle
  sfumature sotto; una sfumatura toglie la parte coperta ai riempimenti di C00 sotto di lei. È fatto una volta,
  all'importazione (le forme poi si muovono ognuna per conto suo, come dopo un'operazione booleana).

Quello che non è una sfumatura lineare o radiale (motivi, sfumature a maglia, riferimenti che non esistono) resta
com'era: nero pieno.
"""
import math
import re
import uuid
import xml.etree.ElementTree as ET

import numpy as np
from PySide6.QtGui import QTransform

from . import geom

PX_PER_MM = 10.0  # pixel della foto per mm (254 dpi, la finezza di partenza dei livelli Immagine)
MAX_PIXELS = 4_000_000  # per ogni sfumatura: oltre, la foto è meno fitta (una sfumatura è liscia: non si vede)
MARGIN_MM = 1.0  # la foto è più larga della figura: sul bordo si legge sempre un pixel vero, mai il vuoto attorno
CLIP_TOL = 0.02  # mm, come photo_clip.pieces_from
MAX_POINTS = 20000  # punti della sagoma, come photo_clip
MIN_SIDE_MM = 0.02  # una figura più piccola di così non ha un riempimento da incidere
_UNITS = {"": 1.0, "px": 1.0, "pt": 96.0 / 72.0, "pc": 16.0, "mm": 96.0 / 25.4, "cm": 960.0 / 25.4, "in": 96.0,
          "q": 96.0 / 101.6}
_NUM = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(%|[a-zA-Z]*)\s*$")
_URL = re.compile(r"^\s*url\(\s*[\"']?\s*#([^\"')\s]+)\s*[\"']?\s*\)\s*(.*)$", re.S)
_XLINK = "{http://www.w3.org/1999/xlink}href"


def may_have(data):
    """Vero se nel file può esserci una sfumatura (controllo rapido sui byte: senza, niente cambia)."""
    return b"Gradient" in data


class Gradient:
    """Una sfumatura come è scritta nel file, con quello che eredita già risolto."""

    __slots__ = ("kind", "bbox_units", "geo", "transform", "spread", "stops")

    def __init__(self, kind, bbox_units, geo, transform, spread, stops):
        self.kind = kind  # "linear" | "radial"
        self.bbox_units = bbox_units  # True = frazioni del riquadro dell'elemento, False = unità dell'utente
        self.geo = geo  # {nome: testo dell'attributo} solo quelli scritti
        self.transform = transform  # 3×3
        self.spread = spread  # "pad" | "reflect" | "repeat"
        self.stops = stops  # [(posizione 0..1, chiarezza 0..255, opacità 0..1)]

    def solid(self):
        """(chiarezza, opacità, (r, g, b)) se la sfumatura è un colore solo (i campioni di Inkscape), se no None."""
        first = self.stops[0]
        if all(s[1:] == first[1:] for s in self.stops):
            return first[1], first[2], first[3]
        return None


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _style(el):
    out = {}
    for part in (el.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def _number(text, default=None):
    try:
        v = float(text)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def _fraction(text, default):
    """«0.5» o «50%» → 0,5."""
    m = _NUM.match(text or "")
    if not m:
        return default
    v = _number(m.group(1))
    if v is None:
        return default
    return v / 100.0 if m.group(2) == "%" else v


def _length(text, default, relative, bbox_units):
    """Una coordinata della sfumatura: frazione del riquadro, oppure una misura nelle unità dell'utente."""
    m = _NUM.match(text or "")
    if not m:
        return default
    v = _number(m.group(1))
    if v is None:
        return default
    unit = m.group(2).lower()
    if unit == "%":
        return v / 100.0 * (1.0 if bbox_units else relative)
    if bbox_units:
        return v
    return v * _UNITS.get(unit, 1.0)


def _stop(el):
    """Una tappa → (posizione, chiarezza, opacità, (r, g, b)) oppure None."""
    import svgelements as se

    st = _style(el)
    off = _fraction(el.get("offset"), 0.0)
    color = st.get("stop-color", el.get("stop-color") or "black")
    op = _fraction(st.get("stop-opacity", el.get("stop-opacity")), 1.0)
    try:
        c = se.Color(color)
        if c.value is None:
            raise ValueError(color)
        rgb, alpha = (int(c.red), int(c.green), int(c.blue)), c.alpha / 255.0
    except Exception:  # noqa: BLE001 — colore non capito: nero, come fa l'SVG
        rgb, alpha = (0, 0, 0), 1.0
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (min(1.0, max(0.0, off)), round(lum, 3), round(min(1.0, max(0.0, op * alpha)), 4), rgb)


def _matrix(text):
    """«gradientTransform» → 3×3 (identità se manca o non si capisce)."""
    import svgelements as se

    if not text or not text.strip():
        return np.eye(3)
    try:
        m = se.Matrix(text)
        out = np.array([[m.a, m.c, m.e], [m.b, m.d, m.f], [0.0, 0.0, 1.0]], float)
    except Exception:  # noqa: BLE001
        return np.eye(3)
    return out if np.isfinite(out).all() else np.eye(3)


def read_defs(data):
    """Le sfumature lineari e radiali del file: {id: Gradient}. Un file che non si legge → {} (tutto come prima)."""
    try:
        root = ET.fromstring(data)
    except Exception:  # noqa: BLE001
        return {}
    raw = {}
    for el in root.iter():
        name = _local(el.tag)
        if name in ("linearGradient", "radialGradient") and el.get("id"):
            raw.setdefault(el.get("id"), el)
    out = {}
    geo_names = {"linear": ("x1", "y1", "x2", "y2"), "radial": ("cx", "cy", "r", "fx", "fy")}
    for gid, el in raw.items():
        kind = "linear" if _local(el.tag) == "linearGradient" else "radial"
        chain, seen, cur = [], set(), el  # la sfumatura e quelle da cui eredita (href), senza giri
        while cur is not None and id(cur) not in seen and len(chain) < 20:
            chain.append(cur)
            seen.add(id(cur))
            ref = (cur.get(_XLINK) or cur.get("href") or "").strip()
            cur = raw.get(ref[1:]) if ref.startswith("#") else None

        def inherited(attr, same_kind=False):
            for c in chain:
                if same_kind and _local(c.tag) != _local(el.tag):
                    continue
                if c.get(attr) is not None:
                    return c.get(attr)
            return None

        stops = []
        for c in chain:
            found = [s for s in (_stop(ch) for ch in c if _local(ch.tag) == "stop") if s is not None]
            if found:
                stops = found
                break
        last = 0.0
        fixed = []
        for off, lum, alpha, rgb in stops:  # le posizioni non tornano mai indietro
            last = max(last, off)
            fixed.append((last, lum, alpha, rgb))
        geo = {n: inherited(n, same_kind=True) for n in geo_names[kind]}
        spread = (inherited("spreadMethod") or "pad").strip().lower()
        out[gid] = Gradient(kind, (inherited("gradientUnits") or "objectBoundingBox").strip() != "userSpaceOnUse",
                            {n: v for n, v in geo.items() if v is not None}, _matrix(inherited("gradientTransform")),
                            spread if spread in ("reflect", "repeat") else "pad", fixed)
    return out


def paint_of(fill_text, defs):
    """Il riempimento scritto nell'elemento («url(#…)») → che cosa farne:
    None = non è una nostra sfumatura (resta com'era); ("none",) = niente riempimento;
    ("solid", (r, g, b), opacità) = un colore solo; ("gradient", Gradient)."""
    m = _URL.match(fill_text or "") if isinstance(fill_text, str) else None
    if not m:
        return None
    g = defs.get(m.group(1))
    if g is None:
        return None
    if not g.stops:
        return ("none",)
    one = g.solid()
    if one is not None:
        return ("solid", one[2], one[1])
    return ("gradient", g)


class Fill:
    """Una figura chiusa con il riempimento sfumato, in attesa di diventare una foto (`resolve`)."""

    def __init__(self, qpath, gradient, inv, geo, opacity):
        self.qpath = qpath  # contorno sul piano (mm, Y in su), prima dello spostamento finale
        self.gradient = gradient
        self.inv = inv  # 3×3: px della pagina → spazio della sfumatura
        self.geo = geo  # numeri nello spazio della sfumatura
        self.opacity = opacity  # riempimento × oggetto, 0..1
        self.layer = 0  # compatibile con le forme durante l'importazione

    def translucent(self):
        return self.opacity < 0.999 or any(s[2] < 0.999 for s in self.gradient.stops)


def make_fill(qpath, gradient, ctm, user_bbox, viewport, opacity):
    """-> Fill, oppure None se la sfumatura non disegna niente (riquadro vuoto, trasformazione che non si inverte).
    ctm: 3×3 unità dell'utente → px della pagina; user_bbox: (x0, y0, x1, y1) dell'elemento nelle sue unità;
    viewport: (larghezza, altezza) per le percentuali nelle unità dell'utente."""
    g = gradient
    m = np.array(ctm, float)
    rel_x, rel_y = float(viewport[0] or 0.0), float(viewport[1] or 0.0)
    if g.bbox_units:
        x0, y0, x1, y1 = (float(v) for v in user_bbox)
        bw, bh = x1 - x0, y1 - y0
        if not (bw > 0 and bh > 0):
            return None
        m = m @ np.array([[bw, 0.0, x0], [0.0, bh, y0], [0.0, 0.0, 1.0]])
    m = m @ g.transform
    if not np.isfinite(m).all() or abs(np.linalg.det(m)) < 1e-12:
        return None
    inv = np.linalg.inv(m)
    if not np.isfinite(inv).all():
        return None
    half = 0.5 if g.bbox_units else None
    if g.kind == "linear":
        geo = {"x1": _length(g.geo.get("x1"), 0.0, rel_x, g.bbox_units),
               "y1": _length(g.geo.get("y1"), 0.0, rel_y, g.bbox_units),
               "x2": _length(g.geo.get("x2"), 1.0 if g.bbox_units else rel_x, rel_x, g.bbox_units),
               "y2": _length(g.geo.get("y2"), 0.0, rel_y, g.bbox_units)}
    else:
        rel_r = math.sqrt((rel_x * rel_x + rel_y * rel_y) / 2.0)
        cx = _length(g.geo.get("cx"), half if half is not None else rel_x / 2.0, rel_x, g.bbox_units)
        cy = _length(g.geo.get("cy"), half if half is not None else rel_y / 2.0, rel_y, g.bbox_units)
        geo = {"cx": cx, "cy": cy,
               "r": _length(g.geo.get("r"), half if half is not None else rel_r / 2.0, rel_r, g.bbox_units),
               "fx": _length(g.geo.get("fx"), cx, rel_x, g.bbox_units),
               "fy": _length(g.geo.get("fy"), cy, rel_y, g.bbox_units)}
    return Fill(qpath, g, inv, geo, min(1.0, max(0.0, float(opacity))))


def _t_of(fill, px, py):
    """Posizione lungo la sfumatura (prima dell'estensione) dei punti della pagina (px, py)."""
    inv, geo = fill.inv, fill.geo
    gx = inv[0, 0] * px + inv[0, 1] * py + inv[0, 2]
    gy = inv[1, 0] * px + inv[1, 1] * py + inv[1, 2]
    big = np.float64(1e9)  # «oltre l'ultima tappa»
    if fill.gradient.kind == "linear":
        dx, dy = geo["x2"] - geo["x1"], geo["y2"] - geo["y1"]
        d2 = dx * dx + dy * dy
        if d2 <= 0:
            return np.full(np.shape(gx), big)
        return ((gx - geo["x1"]) * dx + (gy - geo["y1"]) * dy) / d2
    r = geo["r"]
    if not r > 0:
        return np.full(np.shape(gx), big)
    fdx, fdy = geo["fx"] - geo["cx"], geo["fy"] - geo["cy"]
    fd = math.hypot(fdx, fdy)
    if fd > 0.999 * r:  # fuoco fuori dal cerchio: sul bordo, appena dentro (come fa l'SVG)
        fdx, fdy = fdx * 0.999 * r / fd, fdy * 0.999 * r / fd
    pdx, pdy = gx - (geo["cx"] + fdx), gy - (geo["cy"] + fdy)
    a = pdx * pdx + pdy * pdy
    b = 2.0 * (fdx * pdx + fdy * pdy)
    c = fdx * fdx + fdy * fdy - r * r  # < 0: il fuoco è dentro
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (-b + np.sqrt(np.maximum(b * b - 4.0 * a * c, 0.0))) / (2.0 * a)  # il raggio dal fuoco esce dal cerchio a s
        t = np.where(a > 0, 1.0 / s, 0.0)
    return np.nan_to_num(t, nan=0.0, posinf=big, neginf=big)


def tones(fill, px, py):
    """Chiarezza (0..255) e opacità (0..1) della sfumatura nei punti della pagina (px, py), prima di quello che sta
    sotto. Tra due tappe si va in linea retta; due tappe nello stesso punto fanno uno stacco netto (vale la seconda)."""
    g = fill.gradient
    t = _t_of(fill, np.asarray(px, np.float64), np.asarray(py, np.float64))
    if g.spread == "repeat":
        t = t - np.floor(t)
    elif g.spread == "reflect":
        t = np.abs(t - 2.0 * np.floor((t + 1.0) / 2.0))
    offs = np.array([s[0] for s in g.stops], np.float64)
    lum = np.array([s[1] for s in g.stops], np.float64)
    alpha = np.array([s[2] for s in g.stops], np.float64)
    n = len(offs)
    i = np.clip(np.searchsorted(offs, t, side="right") - 1, 0, n - 2)
    span = offs[i + 1] - offs[i]
    with np.errstate(divide="ignore", invalid="ignore"):
        f = np.where(span > 0, (t - offs[i]) / span, 1.0)
    f = np.clip(f, 0.0, 1.0)
    out_l = lum[i] + (lum[i + 1] - lum[i]) * f
    out_a = alpha[i] + (alpha[i + 1] - alpha[i]) * f
    before, after = t < offs[0], t >= offs[-1]  # prima della prima tappa vale la prima, dall'ultima in poi l'ultima
    out_l = np.where(before, lum[0], np.where(after, lum[-1], out_l))
    out_a = np.where(before, alpha[0], np.where(after, alpha[-1], out_a))
    return out_l, out_a * fill.opacity


# ------------------------------------------------------------------ dalla figura alla foto
def _region(qpath, tol):
    """La zona riempita di un contorno (pari-dispari, solo i sottopercorsi chiusi), come contorni puliti."""
    return geom.union_evenodd([p for p in geom.flatten(qpath, tol) if p.closed and len(p.pts) >= 3])


def _bounds(polys):
    xs = [x for p in polys for x, _ in p.pts]
    ys = [y for p in polys for _, y in p.pts]
    return min(xs), min(ys), max(xs), max(ys)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _area(polys):
    return abs(sum(p.area() for p in polys))


class _Raster:
    """La griglia dei pixel di una foto: riquadro sul piano (mm, Y in su), pixel per mm, riga 0 in alto."""

    def __init__(self, bounds):
        x0, y0, x1, y1 = bounds
        w, h = x1 - x0, y1 - y0
        r = PX_PER_MM
        m = MARGIN_MM
        full = (w + 2 * m) * (h + 2 * m) * r * r
        if full > MAX_PIXELS:
            r *= math.sqrt(MAX_PIXELS / full)
            m = max(MARGIN_MM, 3.0 / r)
            r = min(r, math.sqrt(MAX_PIXELS / ((w + 2 * m) * (h + 2 * m))))
        self.r = r
        self.W = max(2, int(math.ceil((w + 2 * m) * r)))
        self.H = max(2, int(math.ceil((h + 2 * m) * r)))
        self.w, self.h = self.W / r, self.H / r  # mm: pixel quadrati, la foto sporge un po' oltre il margine
        self.x0 = x0 - (self.w - w) / 2.0
        self.y0 = y0 - (self.h - h) / 2.0  # il lato in basso

    def centers(self, rows):
        """Centri dei pixel delle righe `rows` (slice) sul piano: x (W), y (n righe)."""
        xs = self.x0 + (np.arange(self.W, dtype=np.float64) + 0.5) / self.r
        ys = self.y0 + self.h - (np.arange(rows.start, rows.stop, dtype=np.float64) + 0.5) / self.r
        return xs, ys

    def local(self, polys):
        """Contorni del piano → anelli nelle coordinate locali della foto (mm, Y in su)."""
        return [[[round(x - self.x0, 4), round(y - self.y0, 4)] for x, y in p.pts] for p in polys if len(p.pts) >= 3]

    def mask(self, polys):
        from . import photo_clip

        rings = self.local(polys)
        if not rings:
            return np.zeros((self.H, self.W), bool)
        return photo_clip.pixel_mask([rings], self.w, self.h, self.W, self.H)


def _render(fill, raster, k, below):
    """La foto di una sfumatura (uint8, riga 0 in alto). below: quello che sta sotto nel file, dal basso:
    [(contorni, grigio 0..255)] oppure [(contorni, (raster, pixel))] per una sfumatura già fatta."""
    out = np.empty((raster.H, raster.W), np.float32)
    alpha_min = 1.0
    alphas = np.empty((raster.H, raster.W), np.float32) if below else None
    for a in range(0, raster.H, 256):  # a fasce: la memoria resta piccola anche con le foto grandi
        rows = slice(a, min(raster.H, a + 256))
        xs, ys = raster.centers(rows)
        gx, gy = np.meshgrid(xs / k, -ys / k)
        lum, alpha = tones(fill, gx, gy)
        alpha_min = min(alpha_min, float(alpha.min()))
        if alphas is None:
            out[rows] = lum * alpha + 255.0 * (1.0 - alpha)  # sotto non c'è niente: il bianco del foglio
        else:
            out[rows] = lum
            alphas[rows] = alpha
    if alphas is not None:  # sotto c'è qualcosa: dove la sfumatura è trasparente si vede quello
        back = _backdrop(raster, below) if alpha_min < 0.999 else 255.0
        out = out * alphas + back * (1.0 - alphas)
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def _backdrop(raster, below):
    """Che cosa si vede sotto una sfumatura trasparente, sui suoi pixel: bianco, poi i riempimenti dal basso."""
    import cv2

    back = np.full((raster.H, raster.W), 255.0, np.float32)
    for polys, what in below:
        mask = raster.mask(polys)
        if not mask.any():
            continue
        if isinstance(what, tuple):  # una sfumatura sotto: i suoi pixel, letti sulla nostra griglia
            other, pixels = what
            xs, ys = raster.centers(slice(0, raster.H))
            mx = ((xs - other.x0) * other.r - 0.5).astype(np.float32)
            my = ((other.y0 + other.h - ys) * other.r - 0.5).astype(np.float32)
            got = cv2.remap(pixels.astype(np.float32), np.tile(mx, (raster.H, 1)),
                            np.repeat(my[:, None], raster.W, 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            back[mask] = got[mask]
        else:
            back[mask] = float(what)
    return back


def _soften(shapes, soft):
    """I riempimenti grigi trasparenti (soft: {id della forma: (chiarezza, opacità)}) che stanno sopra una sfumatura
    diventano figure in attesa di foto, con un tono solo: sotto si vedrà la sfumatura. Gli altri restano com'erano."""
    out, below = [], []  # below: zone e ingombri delle sfumature (e di chi lo è diventato) disegnate prima
    for s in shapes:
        tone = soft.get(id(s))
        if isinstance(s, Fill) or tone is not None:
            region = _region(s.qpath, CLIP_TOL)
            if region:
                b = _bounds(region)
                over = tone is not None and any(_overlap(b, ob) and _area(geom.boolean(region, other, "intersection"))
                                                > 1e-6 for other, ob in below)
                if over:
                    stop = (tone[0], tone[1], None)
                    flat = Gradient("linear", True, {}, np.eye(3), "pad", [(0.0,) + stop, (1.0,) + stop])
                    s = Fill(s.qpath, flat, np.eye(3), {"x1": 0.0, "y1": 0.0, "x2": 1.0, "y2": 0.0}, 1.0)
                if isinstance(s, Fill):
                    below.append((region, b))
        out.append(s)
    return out


def _stack(shapes, filled, tol):
    """Solo geometria, senza toccare niente: zone delle sfumature e dei riempimenti veri di C00, e chi copre chi.
    -> (zone delle sfumature, zone dei riempimenti, ingombri, parte visibile di ogni sfumatura,
        {riempimento coperto in parte: quello che ne resta ([] = coperto tutto)})."""
    regions = {id(s): _region(s.qpath, tol) for s in shapes if isinstance(s, Fill)}
    solids = {id(s): _region(s.qpath, tol) for s in shapes if id(s) in filled}
    bounds = {i: _bounds(r) for i, r in list(regions.items()) + list(solids.items()) if r}
    for i, r in regions.items():
        if r and (bounds[i][2] - bounds[i][0] < MIN_SIDE_MM or bounds[i][3] - bounds[i][1] < MIN_SIDE_MM):
            regions[i] = []
    above_all, above_grad, grad_bounds = [], [], []
    visible, cuts = {}, {}
    for s in reversed(shapes):  # dall'alto: chi sta sopra copre
        i = id(s)
        if isinstance(s, Fill):
            region = regions.get(i)
            if not region:
                continue
            seen = geom.boolean(region, above_all, "difference") if above_all else region
            visible[i] = [p for p in seen if len(p.pts) >= 3]
            above_all = geom.boolean(above_all + region, [], "union")
            above_grad = geom.boolean(above_grad + region, [], "union")
            grad_bounds.append(bounds[i])
        elif solids.get(i):
            region = solids[i]
            if above_grad and any(_overlap(b, bounds[i]) for b in grad_bounds):
                if _area(geom.boolean(region, above_grad, "intersection")) > 1e-6:
                    left = [p for p in geom.boolean(region, above_grad, "difference") if len(p.pts) >= 3]
                    cuts[i] = left if _area(left) > 1e-6 else []
            above_all = geom.boolean(above_all + region, [], "union")
    return regions, solids, bounds, visible, cuts


def resolve(shapes, doc, k, image_layer, filled=(), soft=None):
    """Le figure sfumate in attesa (`Fill`) diventano foto ritagliate sulla loro forma; chi sta sopra copre chi sta
    sotto (vedi in cima). shapes: le forme dell'importazione in ordine di disegno, dal basso. filled: id() delle forme
    che nel file hanno un riempimento vero grigio o nero (i riempimenti di C00): coprono le sfumature sotto e
    perdono la parte coperta dalle sfumature sopra. Le altre forme (contorni, colori) non c'entrano.
    soft: fra quelle, i grigi mezzi trasparenti {id: (chiarezza del colore, opacità)}, vedi `_soften`.
    -> (forme, quante foto sono state fatte)."""
    from PIL import Image

    from .document import ImageShape

    filled = set(filled)
    if soft:
        shapes = _soften(shapes, {i: v for i, v in soft.items() if i in filled})
    tol = CLIP_TOL
    for attempt in range(3):  # una sagoma con troppi punti si rifà più larga (resta leggera da salvare)
        regions, solids, bounds, visible, cuts = _stack(shapes, filled, tol)
        if attempt == 2 or max([sum(len(p.pts) for p in v) for v in visible.values()] or [0]) <= MAX_POINTS:
            break
        tol *= 2.5
    # i pixel, dal basso: una sfumatura trasparente lascia vedere quello che ha sotto
    rasters, pixels, below = {}, {}, []
    for s in shapes:
        i = id(s)
        if isinstance(s, Fill):
            if not regions.get(i):
                continue
            raster = _Raster(bounds[i])
            under = [(r, w) for r, w, b in below if _overlap(b, bounds[i])] if s.translucent() else []
            rasters[i] = raster
            pixels[i] = _render(s, raster, k, under)
            below.append((regions[i], (raster, pixels[i]), bounds[i]))
        elif solids.get(i):
            gray = getattr(s, "gray", None)
            below.append((solids[i], 0 if gray is None else gray, bounds[i]))
    out, n = [], 0
    for s in shapes:
        i = id(s)
        if not isinstance(s, Fill):
            if i in cuts:
                if not cuts[i]:
                    continue  # tutto coperto da una sfumatura: nel file non si vede
                s.set_path(geom.polys_to_path(cuts[i]))
            out.append(s)
            continue
        raster = rasters.get(i)
        rings = raster.local(visible.get(i) or []) if raster is not None else []
        if not rings:
            continue  # niente da incidere (figura senza area, o tutta coperta)
        iid = uuid.uuid4().hex[:12]
        doc.images[iid] = Image.fromarray(pixels[i], "L")
        img = ImageShape(iid, raster.w, raster.h, layer=image_layer)
        img.clip = [rings]
        img.set_transform(QTransform.fromTranslate(raster.x0, raster.y0))
        out.append(img)
        n += 1
    return out, n
