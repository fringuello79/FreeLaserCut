# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Testo -> tracciati in mm (Y su).

Due famiglie di caratteri:
  - font di sistema (TrueType/OpenType): contorni chiusi, si riempiono o si tagliano;
  - font a linea singola (Hershey): tratti aperti, si incidono con una sola passata
    di linea, ideali per scritte piccole, numerazioni, targhette.

La dimensione è l'altezza delle MAIUSCOLE in mm: scrivi 10 e la "H" è alta 10 mm.
"""
import math
from functools import lru_cache

from PySide6.QtCore import QPointF
from PySide6.QtGui import QFont, QFontMetricsF, QPainterPath, QTransform

try:
    from HersheyFonts import HersheyFonts
except ImportError:  # pragma: no cover
    HersheyFonts = None

REF = 100.0  # dimensione di riferimento per costruire i contorni

# nome interno -> nome mostrato
SINGLE_LINE_FONTS = {
    "futural": "FLC Linea · Sans",
    "futuram": "FLC Linea · Sans doppio",
    "rowmans": "FLC Linea · Roman",
    "rowmand": "FLC Linea · Roman doppio",
    "rowmant": "FLC Linea · Roman triplo",
    "timesr": "FLC Linea · Times",
    "timesi": "FLC Linea · Times corsivo",
    "timesrb": "FLC Linea · Times grassetto",
    "scripts": "FLC Linea · Corsivo",
    "scriptc": "FLC Linea · Corsivo elegante",
    "cursive": "FLC Linea · Calligrafico",
    "gothiceng": "FLC Linea · Gotico",
    "gothicita": "FLC Linea · Gotico italiano",
    "greek": "FLC Linea · Greco",
    "cyrillic": "FLC Linea · Cirillico",
}
SINGLE_LINE_BY_LABEL = {v: k for k, v in SINGLE_LINE_FONTS.items()}
SINGLE_LINE_BY_LABEL.update({v.replace("FLC Linea", "Freeburn Linea"): k for k, v in SINGLE_LINE_FONTS.items()})


def is_single_line(family):
    return family in SINGLE_LINE_FONTS or family in SINGLE_LINE_BY_LABEL


def _hershey_key(family):
    return family if family in SINGLE_LINE_FONTS else SINGLE_LINE_BY_LABEL.get(family)


@lru_cache(maxsize=32)
def _hershey(key):
    h = HersheyFonts()
    h.load_default_font(key)
    h.normalize_rendering(10.0)
    segs = list(h.lines_for_text("H"))
    ys = [p[1] for s in segs for p in s]
    base, cap = min(ys), max(ys) - min(ys)
    return h, base, cap


def _hershey_segments(h, text, extra):
    """Tratti di una riga con `extra` (unità del carattere) in più fra una lettera e l'altra. Ogni lettera avanza
    della sua larghezza vera (quella che usa il carattere quando scrive la riga intera), più `extra`: con extra = 0
    il risultato è lo stesso della riga scritta tutta insieme, quindi cambiando la spaziatura il testo non salta."""
    if not extra:
        yield from h.lines_for_text(text)
        return
    glyphs = h.all_glyphs
    sx = float(h.render_options["scalex"])
    x = 0.0
    for ch in text:
        g = glyphs.get(ch)
        if g is None:  # lettera che il carattere non ha: saltata, come nella riga intera
            continue
        for (x1, y1), (x2, y2) in h.lines_for_text(ch):
            yield (x1 + x, y1), (x2 + x, y2)
        x += g.char_width * sx + extra


def _hershey_line(key, text, size, letter_mm=0.0):
    """Una riga di testo Hershey -> (QPainterPath aperto, larghezza) con baseline a y=0.
    letter_mm (0.20.3): mm in più fra le lettere."""
    h, base, cap = _hershey(key)
    k = size / cap
    path = QPainterPath()
    last = None
    max_x = 0.0
    for (x1, y1), (x2, y2) in _hershey_segments(h, text, letter_mm / k):
        a = (x1 * k, (y1 - base) * k)
        b = (x2 * k, (y2 - base) * k)
        if last is None or math.dist(last, a) > 1e-6:
            path.moveTo(*a)
        path.lineTo(*b)
        last = b
        max_x = max(max_x, a[0], b[0])
    # larghezza "tipografica": aggiungo l'avanzamento di uno spazio stimato
    return path, max_x


def _system_line(font, text, size, letter_mm, legacy=False):
    f = QFont(font)
    f.setPointSizeF(REF)
    probe = QPainterPath()
    probe.addText(QPointF(0, 0), f, "H")
    cap_ref = probe.boundingRect().height() or REF * 0.7
    k = size / cap_ref
    plain_w = plain_right = None
    if letter_mm and not legacy:
        # 0.20.3: larghezza della riga = quella senza spaziatura + di quanto si sposta davvero il bordo destro delle
        # lettere. Prima si prendeva la larghezza che dice Qt, che conta anche lo spazio dopo l'ultima lettera (il
        # testo centrato o a destra si spostava di mezza o di una spaziatura); e Qt non lo conta allo stesso modo su
        # tutti i sistemi (visto sui server Windows con una lettera sola), mentre il disegno delle lettere sì.
        p0 = QPainterPath()
        p0.addText(QPointF(0, 0), f, text)
        plain_w, plain_right = QFontMetricsF(f).horizontalAdvance(text), p0.boundingRect().right()
    if letter_mm:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letter_mm / k)
    p = QPainterPath()
    p.addText(QPointF(0, 0), f, text)
    if plain_w is not None:
        grow = (p.boundingRect().right() - plain_right) if not (p.isEmpty() or p0.isEmpty()) else 0.0
        width = (plain_w + grow) * k
    else:
        width = QFontMetricsF(f).horizontalAdvance(text) * k
    # Qt: Y verso il basso -> ribalto e scalo in mm
    t = QTransform.fromScale(k, -k)
    return t.map(p), width


def text_path(text, family="Arial", size=10.0, bold=False, italic=False, align="left",
              letter_spacing=0.0, line_spacing=1.0, upper=False, legacy_spacing=False):
    """Testo multilinea -> QPainterPath in mm. Baseline della prima riga a y=0.

    align: left | center | right   ·   letter_spacing: mm extra fra le lettere
    line_spacing: 1.0 = interlinea normale (1,5 × altezza maiuscole).
    legacy_spacing: la spaziatura delle lettere com'era fino alla 0.20.2 (solo per i testi salvati allora con una
    spaziatura diversa da zero, che così restano identici: vedi TextShape.spacing_legacy)."""
    if upper:
        text = text.upper()
    lines = text.split("\n") if text else [""]
    key = _hershey_key(family)
    font = None
    if key is None:
        font = QFont(family)
        font.setBold(bold)
        font.setItalic(italic)
    advance = size * 1.5 * line_spacing
    out = QPainterPath()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if key is not None and HersheyFonts is not None:
            if letter_spacing and legacy_spacing:
                p, w = _spaced_hershey(key, line, size, letter_spacing)
            else:
                p, w = _hershey_line(key, line, size, letter_spacing)
            if italic:
                p = QTransform(1, 0, 0.2, 1, 0, 0).map(p)  # obliquo
        else:
            p, w = _system_line(font, line, size, letter_spacing, legacy_spacing)
        dx = {"left": 0.0, "center": -w / 2.0, "right": -w}.get(align, 0.0)
        p.translate(dx, -i * advance)
        out.addPath(p)
    return out


def _spaced_hershey(key, line, size, spacing):
    """Spaziatura fino alla 0.20.2 (resta solo per i testi salvati allora): ogni lettera avanzava della larghezza del
    suo disegno più il 12% dell'altezza, così passando da 0 a un valore qualsiasi il testo saltava di qualche mm."""
    p = QPainterPath()
    x = 0.0
    for ch in line:
        g, w = _hershey_line(key, ch, size)
        if ch == " ":
            w = size * 0.5
        g.translate(x, 0)
        p.addPath(g)
        x += w + spacing + size * 0.12
    return p, x


def bend_path(path, arc_deg, gap=0.0):
    """Curva il testo su un arco di cerchio. arc_deg: ampiezza dell'arco occupato dal testo
    (positivo = a ponte, lettere sopra il cerchio; negativo = a sorriso, lettere sotto; 360 = cerchio intero).
    Il centro orizzontale del testo resta fermo, le lettere restano dritte rispetto al raggio."""
    if not arc_deg or path.isEmpty():
        return path
    from . import geom

    b = path.boundingRect()
    width = max(b.width(), 1e-6)
    theta = math.radians(arc_deg)
    R = (width + (gap if abs(arc_deg) > 300 else 0.0)) / theta  # raggio sulla linea di base (negativo = sorriso)
    cx = b.center().x()
    polys = geom.flatten(path, 0.01)
    out = []
    step = max(0.05, min(0.5, abs(R) * 0.01))
    for pl in polys:
        pts = list(pl.pts)
        if pl.closed and pts and pts[0] != pts[-1]:
            pts.append(pts[0])
        dense = []
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            n = max(1, int(math.dist((x1, y1), (x2, y2)) / step))
            for k in range(n):
                t = k / n
                dense.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
        if pts:
            dense.append(pts[-1])
        warped = []
        for x, y in dense:
            a = (x - cx) / R
            r = R + y
            warped.append((cx + r * math.sin(a), r * math.cos(a) - R))
        if pl.closed and len(warped) > 1:
            warped = warped[:-1]
        out.append(geom.Poly(warped, pl.closed))
    return geom.polys_to_path(out)


def bend_radius(path, arc_deg):
    """Raggio (mm, sulla linea di base) che corrisponde all'arco scelto."""
    if not arc_deg or path.isEmpty():
        return 0.0
    return path.boundingRect().width() / math.radians(arc_deg)


def system_families():
    from PySide6.QtGui import QFontDatabase

    fams = [f for f in QFontDatabase.families() if not QFontDatabase.isPrivateFamily(f)]
    return sorted(set(fams), key=str.lower)


def glyph_groups(polys):
    """0.23.11: raggruppa i contorni del testo per lettera, così ogni lettera si muove tutta insieme.

    Due contorni stanno nella stessa lettera se nel verso del testo (x) si sovrappongono per più di metà del più
    stretto: il buco della «O» o della «R» sta con il suo contorno, il puntino della «i» con la sua asta; due lettere
    vicine o con la crenatura («AV») restano separate. Ritorna [(x_min, x_max, [Poly, …]), …] in ordine di x."""
    items = []
    for pl in polys:
        if not pl.pts:
            continue
        xs = [p[0] for p in pl.pts]
        items.append([min(xs), max(xs), [pl]])
    items.sort(key=lambda it: it[0])
    groups = []
    for x0, x1, pls in items:
        for g in groups:
            ov = min(x1, g[1]) - max(x0, g[0])
            narrow = max(min(x1 - x0, g[1] - g[0]), 1e-9)
            if ov > 0.5 * narrow:
                g[0], g[1] = min(g[0], x0), max(g[1], x1)
                g[2].extend(pls)
                break
        else:
            groups.append([x0, x1, list(pls)])
    groups.sort(key=lambda g: (g[0] + g[1]) / 2.0)
    return [tuple(g) for g in groups]


def follow_path(path, curve, start=0.5, align="center", offset=0.0, reverse=False, info=None):
    """Fa seguire al testo (baseline y=0, da x=0) una curva qualsiasi.
    start: punto della curva (0…1 della lunghezza) a cui si aggancia il testo; align: left | center | right
    (quale punto del testo va lì); offset: distanza dalla curva in mm (+ verso sinistra rispetto al verso di
    percorrenza, cioè «sopra» se la curva va da sinistra a destra); reverse: percorre la curva al contrario.

    0.23.11 (segnalazione di Evoluzione2, 1/12/2026: «O», «R», «Q» seghettate e storte su un tracciato disegnato a
    mano): fino alla 0.23.10 ogni punto della lettera si spostava con la direzione del pezzetto di curva sotto di lui,
    così ogni piccolo spigolo della curva (una curva a mano spianata ha centinaia di pezzetti, ognuno un po' storto)
    finiva amplificato dentro le lettere, tanto più quanto più il punto è lontano dalla linea di base. Adesso ogni
    lettera è **rigida**: si sposta e si ruota tutta insieme, senza deformarsi. Il centro della lettera va sulla
    curva, e la rotazione è quella della corda fra i due punti della curva sotto il bordo sinistro e il bordo destro
    della lettera, quindi gli spigolini più corti di una lettera non la fanno ballare.

    0.23.13 (Ale, 6/12: «le lettere non collidano tra loro… si allontanino il minimo indispensabile»): lettere rigide
    sul lato interno di una curva stretta o a uno spigolo si chiudevano una sull'altra. La lettera che arriverebbe più
    vicina di un «filo» a una delle tre precedenti scorre in avanti lungo la curva del minimo che basta, e con lei
    tutte quelle dopo (vedi _separa). Dove non ci sono urti tutto resta identico, punto per punto. info (dict, se dato)
    riceve «spinta» (mm aggiunti in tutto lungo la curva) e «manca» (curva chiusa più corta del testo)."""
    from . import geom

    if path.isEmpty() or curve.isEmpty():
        return path
    cpolys = [p for p in geom.flatten(curve, 0.02) if len(p.pts) >= 2]
    if not cpolys:
        return path
    cp = max(cpolys, key=lambda p: p.length())
    pts = list(cp.pts)
    if cp.closed:
        pts.append(pts[0])
    if reverse:
        pts.reverse()
    cum = [0.0]
    for i in range(1, len(pts)):
        cum.append(cum[-1] + math.dist(pts[i - 1], pts[i]))
    total = cum[-1]
    if total <= 1e-9:
        return path
    b = path.boundingRect()
    width = max(b.right(), 0.0)
    s0 = start * total - {"left": 0.0, "center": width / 2.0, "right": width}.get(align, width / 2.0)
    import bisect

    def at(s):
        """Punto della curva alla lunghezza s; oltre le estremità di una curva aperta prosegue dritta."""
        if cp.closed:
            s %= total
        if s <= 0:
            i = 1
        elif s >= total:
            i = len(pts) - 1
        else:
            i = max(1, bisect.bisect_left(cum, s))
        (x1, y1), (x2, y2) = pts[i - 1], pts[i]
        seg = max(cum[i] - cum[i - 1], 1e-12)
        t = (s - cum[i - 1]) / seg
        return x1 + (x2 - x1) * t, y1 + (y2 - y1) * t

    import numpy as np

    h = max(b.height(), 1.0)
    groups = glyph_groups(geom.flatten(path, 0.01))
    # 0.23.14: i punti di ogni lettera in tabelle (u lungo il testo dal centro della lettera, d dalla linea di base),
    # così metterla sulla curva è un conto solo per tutti i suoi punti. Prima era un giro in Python punto per punto,
    # rifatto a ogni tentativo di spostamento: con la separazione della 0.23.13 un testo su una curva stretta costava
    # qualche decimo di secondo a ogni ricalcolo, anche solo trascinando la forma
    tabelle = {}
    for g in groups:
        xc = (g[0] + g[1]) / 2.0
        base_l = _lettera(g[2])
        tabelle[id(g)] = (base_l.xy[:, 0] - xc, base_l.xy[:, 1] + offset, base_l)

    def place(g, s):
        """La lettera g (rigida) con il centro alla lunghezza s della curva -> _Lettera."""
        x0, x1, _pls = g
        half = max((x1 - x0) / 2.0, 0.15 * h)  # anche per le lettere strette (i, l, 1) la corda non è un punto
        ax, ay = at(s - half)
        bx, by = at(s + half)
        tx, ty = bx - ax, by - ay
        n = math.hypot(tx, ty)
        if n < 1e-9:
            tx, ty = 1.0, 0.0
        else:
            tx, ty = tx / n, ty / n
        px, py = at(s)
        u, d, base_l = tabelle[id(g)]
        return base_l.con(np.column_stack((px + tx * u - ty * d, py + ty * u + tx * d)))

    centri = [(g[0] + g[1]) / 2.0 for g in groups]
    spinte = [0.0] * len(groups)
    frac = {"left": 0.0, "center": 0.5, "right": 1.0}.get(align, 0.5)
    base = s0
    if len(groups) > 1:
        dritte = _distanze_dritte(groups, oltre=_filo(h))
        # il punto d'aggancio resta dov'era: la partenza si sposta indietro della metà (o di tutta) la spinta; la
        # spinta può cambiare un poco con la partenza (curva non uniforme), quindi qualche giro di assestamento. Vale
        # l'ultima partenza provata, con le spinte calcolate proprio per quella
        prova = s0
        for _giro in range(6):
            spinte = _separa(groups, centri, prova, place, dritte, h)
            s0 = prova
            if not frac:
                break
            prova = base - frac * spinte[-1]
            if abs(prova - s0) < 1e-3:
                break
    out = []
    for g, xc, sp in zip(groups, centri, spinte):
        out.extend(_lettera(place(g, s0 + xc + sp)).polys())
    if info is not None:
        info["spinta"] = spinte[-1] if spinte else 0.0
        info["partenza"] = s0
        info["filo"] = _filo(h)
        lung = (groups[-1][1] - groups[0][0] + spinte[-1]) if groups else 0.0
        info["manca"] = bool(cp.closed and lung > total + 1e-6)
    return geom.polys_to_path(out)


FILO_FRAZ = 0.03  # 0.23.13: distanza minima fra due lettere sulla curva, frazione dell'altezza del testo…
FILO_MIN = 0.15  # …e mai meno di così (mm): due righe del laser più strette si fondono


class _Lettera:
    """Una lettera: tutti i punti dei suoi contorni in una tabella sola (xy, n × 2), con dove comincia e finisce ogni
    contorno (parti = [(da, a, chiuso)]) e gli indici dei due estremi di ogni lato (i0, i1). Lati e riquadro si
    calcolano una volta sola e solo se servono."""

    __slots__ = ("xy", "parti", "i0", "i1", "_segs", "_box")

    def __init__(self, xy, parti, i0, i1):
        self.xy, self.parti, self.i0, self.i1 = xy, parti, i0, i1
        self._segs = None
        self._box = None

    def con(self, xy):
        """La stessa lettera con i punti spostati (stessi contorni, stessi lati)."""
        return _Lettera(xy, self.parti, self.i0, self.i1)

    def segs(self):
        """Tutti i lati, una riga per lato: x1, y1, x2, y2."""
        if self._segs is None:
            import numpy as np

            self._segs = np.hstack([self.xy[self.i0], self.xy[self.i1]])
        return self._segs

    def box(self):
        if self._box is None:
            if not len(self.xy):
                self._box = (math.inf, math.inf, -math.inf, -math.inf)
            else:
                lo, hi = self.xy.min(0), self.xy.max(0)
                self._box = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
        return self._box

    def polys(self):
        from . import geom

        pts = self.xy.tolist()
        return [geom.Poly([(x, y) for x, y in pts[a:b]], closed) for a, b, closed in self.parti]


def _lettera(x):
    """Una _Lettera da una _Lettera o da un elenco di Poly (le lettere del testo dritto)."""
    if isinstance(x, _Lettera):
        return x
    import numpy as np

    arr, parti, i0, i1, k = [], [], [], [], 0
    for pl in x:
        n = len(pl.pts)
        if not n:
            continue
        arr.append(np.asarray(pl.pts, float).reshape(-1, 2))
        parti.append((k, k + n, pl.closed))
        if n >= 2:
            idx = np.arange(k, k + n)
            if pl.closed:
                i0.append(idx)
                i1.append(np.concatenate((idx[1:], idx[:1])))
            else:
                i0.append(idx[:-1])
                i1.append(idx[1:])
        k += n
    e = np.zeros(0, np.int64)
    return _Lettera(np.vstack(arr) if arr else np.zeros((0, 2)), parti,
                    np.concatenate(i0) if i0 else e, np.concatenate(i1) if i1 else e)


def _dentro(pt, a):
    """Il punto sta dentro il contorno chiuso a (punti n × 2)? Stessa regola di geom.point_in_poly."""
    import numpy as np

    x, y = pt
    xi, yi = a[:, 0], a[:, 1]
    xj, yj = np.concatenate((xi[-1:], xi[:-1])), np.concatenate((yi[-1:], yi[:-1]))
    cross = ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-300) + xi)
    return bool(np.count_nonzero(cross) & 1)


def _distanza(A, B, oltre=None):
    """Distanza minima fra due lettere (0 se si toccano, si incrociano o una sta dentro l'altra).
    oltre: basta sapere se la distanza supera questo valore. Se i riquadri sono più lontani di così si risponde con la
    distanza dei riquadri; se no si guardano solo i lati che stanno entro quel margine dal riquadro dell'altra lettera
    (due punti più vicini di «oltre» stanno per forza lì): il risultato è esatto quando non supera «oltre», altrimenti
    è un valore qualsiasi più grande. 0.23.14: prima si confrontavano sempre tutti i lati con tutti."""
    import numpy as np

    A, B = _lettera(A), _lettera(B)
    SA, SB = A.segs(), B.segs()
    if not len(SA) or not len(SB):
        return math.inf
    ax0, ay0, ax1, ay1 = A.box()
    bx0, by0, bx1, by1 = B.box()
    gap = math.hypot(max(0.0, bx0 - ax1, ax0 - bx1), max(0.0, by0 - ay1, ay0 - by1))
    if oltre is not None and gap > oltre:
        return gap
    # una dentro l'altra (contorni chiusi): si guarda prima di scartare i lati lontani. Il primo punto di un contorno
    # di X può stare dentro un contorno di Y solo se sta nel riquadro di Y
    for X, Y, (x0, y0, x1, y1) in ((A, B, (bx0, by0, bx1, by1)), (B, A, (ax0, ay0, ax1, ay1))):
        primi = [X.xy[a] for a, _b, _c in X.parti]
        primi = [q for q in primi if x0 <= q[0] <= x1 and y0 <= q[1] <= y1]
        if not primi:
            continue
        for a, b_, closed in Y.parti:
            if closed and b_ - a >= 3 and any(_dentro(q, Y.xy[a:b_]) for q in primi):
                return 0.0
    if oltre is not None:
        m = oltre + 1e-9

        def vicini(S, x0, y0, x1, y1):
            keep = ((np.minimum(S[:, 0], S[:, 2]) <= x1 + m) & (np.maximum(S[:, 0], S[:, 2]) >= x0 - m)
                    & (np.minimum(S[:, 1], S[:, 3]) <= y1 + m) & (np.maximum(S[:, 1], S[:, 3]) >= y0 - m))
            return S[keep]

        SA, SB = vicini(SA, bx0, by0, bx1, by1), vicini(SB, ax0, ay0, ax1, ay1)
        if not len(SA) or not len(SB):
            return math.inf
    # incroci fra i lati
    p, r = SA[:, None, 0:2], SA[:, None, 2:4] - SA[:, None, 0:2]
    q, sv = SB[None, :, 0:2], SB[None, :, 2:4] - SB[None, :, 0:2]
    rxs = r[..., 0] * sv[..., 1] - r[..., 1] * sv[..., 0]
    qp = q - p
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (qp[..., 0] * sv[..., 1] - qp[..., 1] * sv[..., 0]) / rxs
        u = (qp[..., 0] * r[..., 1] - qp[..., 1] * r[..., 0]) / rxs
    if np.any((np.abs(rxs) > 1e-15) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)):
        return 0.0

    def punti_lati(P, S):
        a, b = S[None, :, 0:2], S[None, :, 2:4]
        ab = b - a
        L2 = (ab ** 2).sum(-1)
        ap = P[:, None, :] - a
        with np.errstate(divide="ignore", invalid="ignore"):
            tt = np.where(L2 > 0, (ap * ab).sum(-1) / L2, 0.0)
        tt = np.clip(tt, 0.0, 1.0)
        d = ap - tt[..., None] * ab
        return float(np.sqrt((d ** 2).sum(-1)).min())

    # la distanza fra due spezzate che non si incrociano è sempre fra un estremo di un lato e un lato dell'altra
    PA = np.vstack([SA[:, 0:2], SA[:, 2:4]])
    PB = np.vstack([SB[:, 0:2], SB[:, 2:4]])
    return min(punti_lati(PA, SB), punti_lati(PB, SA))


def _filo(h):
    return max(FILO_FRAZ * h, FILO_MIN)


def _distanze_dritte(groups, oltre=None):
    """Per ogni lettera, la distanza dalle tre precedenti nel testo dritto (com'è scritto). oltre: come in
    _distanza (a chi chiama basta sapere se la distanza supera il filo)."""
    L = [_lettera(g[2]) for g in groups]
    out = []
    for k in range(len(L)):
        out.append([_distanza(L[j], L[k], oltre) for j in range(max(0, k - 3), k)])
    return out


def _separa(groups, centri, s0, place, dritte, h):
    """Le spinte (mm lungo la curva, crescenti) che tengono ogni lettera almeno a un filo dalle tre precedenti.
    Filo = 3 % dell'altezza del testo (almeno 0,15 mm), oppure la distanza che le due lettere hanno nel testo dritto se
    è già più piccola: le lettere che si toccano apposta (corsivi, spaziatura stretta, tratti di una lettera a linea
    singola) restano come sono. La spinta è la più piccola che basta: passi in avanti, poi bisezione al millesimo."""
    filo = _filo(h)
    spinta = 0.0
    spinte, messe = [], []
    passo = max(0.05 * h, 0.05)
    for k, g in enumerate(groups):
        vicine = [(messe[j], min(filo, dritte[k][j - max(0, k - 3)])) for j in range(max(0, k - 3), k)]
        vicine = [(m, f) for m, f in vicine if f > 1e-6]

        def libera(extra):
            pg = place(g, s0 + centri[k] + spinta + extra)
            return all(_distanza(m, pg, oltre=f) >= f - 1e-9 for m, f in vicine), pg

        ok, pg = libera(0.0)
        if not ok:
            lo, hi = 0.0, None
            for i in range(1, 400):  # fino a 20 volte l'altezza del testo
                ok, _pg = libera(passo * i)
                if ok:
                    hi = passo * i
                    break
                lo = passo * i
            if hi is None:
                hi = 0.0  # nessun posto libero entro 20 altezze: la lettera resta dov'era (la finestra lo dice)
            else:
                while hi - lo > 1e-3:
                    mid = (lo + hi) / 2.0
                    if libera(mid)[0]:
                        hi = mid
                    else:
                        lo = mid
            spinta += hi
            pg = place(g, s0 + centri[k] + spinta)
        spinte.append(spinta)
        messe.append(pg)
    return spinte
