# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.10 (richiesta di un utente via Ale, 30/11/2026): con lo strumento Misura, passando con il mouse sopra un lato
di una forma (per esempio il lato di una linguetta di un incastro) si legge subito la lunghezza di quel lato.

Un «lato» è il tratto del contorno fra due spigoli: un segmento dritto (anche se nel file è spezzato in più segmenti
in fila sulla stessa retta) oppure una curva continua (un arco, l'intera circonferenza di un cerchio). Gli spigoli sono
i punti dove la direzione cambia di più di ANGOLO gradi, e i punti dove un segmento diventa una curva (così nel
rettangolo con gli angoli arrotondati il lato dritto e l'arco dell'angolo sono due lati). Nessuna parte di questo modulo usa le finestre di Qt.
"""
import math

from PySide6.QtGui import QPainterPath

from . import geom

ANGOLO = 8.0  # gradi: sotto questo cambio di direzione due tratti fanno parte dello stesso lato
TOL = 0.01  # mm: precisione con cui si appiattiscono le curve


class Lato:
    __slots__ = ("pts", "dritto", "chiuso")

    def __init__(self, pts, dritto, chiuso=False):
        self.pts = pts  # [(x, y)] in mm sul piano
        self.dritto = dritto
        self.chiuso = chiuso  # tutto il contorno senza spigoli (cerchio, ellisse)

    def lunghezza(self):
        n = sum(math.dist(self.pts[i], self.pts[i + 1]) for i in range(len(self.pts) - 1))
        if self.chiuso and len(self.pts) > 2:
            n += math.dist(self.pts[-1], self.pts[0])
        return n

    def distanza(self, x, y):
        pts = self.pts + ([self.pts[0]] if self.chiuso else [])
        return min(_dist_seg(x, y, pts[i], pts[i + 1]) for i in range(len(pts) - 1)) if len(pts) > 1 else math.inf


def _dist_seg(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 <= 1e-18:
        return math.hypot(x - a[0], y - a[1])
    t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2))
    return math.hypot(x - (a[0] + t * dx), y - (a[1] + t * dy))


def _dir(a, b):
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _svolta(d1, d2):
    d = abs(d2 - d1) % (2 * math.pi)
    return math.degrees(min(d, 2 * math.pi - d))


def _tratti(path: QPainterPath):
    """I tratti del percorso, sottopercorso per sottopercorso: [(punti, dritto)] con punti appiattiti."""
    out, cur, start = [], [], None
    n = path.elementCount()
    i = 0
    while i < n:
        e = path.elementAt(i)
        t = e.type
        if t == QPainterPath.ElementType.MoveToElement:
            if cur:
                out.append(cur)
            cur, start = [], (e.x, e.y)
            last = start
            i += 1
        elif t == QPainterPath.ElementType.LineToElement:
            p = (e.x, e.y)
            if math.dist(p, last) > 1e-7:
                cur.append(([last, p], True))
                last = p
            i += 1
        elif t == QPainterPath.ElementType.CurveToElement:
            c1, e2, e3 = (e.x, e.y), path.elementAt(i + 1), path.elementAt(i + 2)
            pts = [last]
            geom._flatten_cubic(last, c1, (e2.x, e2.y), (e3.x, e3.y), TOL, pts)
            pts = [p for k, p in enumerate(pts) if k == 0 or math.dist(p, pts[k - 1]) > 1e-7]
            if len(pts) > 1:
                cur.append((pts, False))
                last = pts[-1]
            i += 3
        else:
            i += 1
    if cur:
        out.append(cur)
    return out


def lati(path: QPainterPath):
    """Tutti i lati di un percorso (in coordinate del piano)."""
    res = []
    for sub in _tratti(path):
        chiuso = math.dist(sub[0][0][0], sub[-1][0][-1]) < 1e-4
        m = len(sub)

        def spigolo(k):  # fra il tratto k-1 e il tratto k (k = 0: fra l'ultimo e il primo, solo se chiuso)
            a, b = sub[k - 1][0], sub[k][0]
            if sub[k - 1][1] != sub[k][1]:
                return True  # da un segmento a una curva: nel rettangolo arrotondato il lato dritto resta a sé
            return _svolta(_dir(a[-2], a[-1]), _dir(b[0], b[1])) > ANGOLO

        tagli = [k for k in range(m) if (k > 0 or chiuso) and spigolo(k)]
        if chiuso and not tagli:  # nessuno spigolo: tutto il contorno è un lato (cerchio, ellisse)
            res.append(Lato([p for t_, _d in sub for p in t_[:-1]], False, chiuso=True))
            continue
        if chiuso:  # si parte dal primo spigolo, così il lato che passa dal punto d'inizio resta intero
            r = tagli[0]
            sub = sub[r:] + sub[:r]
            tagli = [k - r for k in tagli]
        else:
            tagli = [0] + tagli
        tagli.append(m)
        for a, b in zip(tagli, tagli[1:]):
            pezzi = sub[a:b]
            pts = [pezzi[0][0][0]]
            for t_, _d in pezzi:
                pts += t_[1:]
            # dritto: tutti i punti sulla retta fra i due capi (un arco fatto di tanti segmenti, come nei DXF, no)
            L = math.dist(pts[0], pts[-1])
            dritto = L > 0 and max(_dist_seg(x, y, pts[0], pts[-1]) for x, y in pts) < TOL * 2
            res.append(Lato(pts, dritto))
    return res


def lato_vicino(paths, x, y, tol):
    """Il lato più vicino al punto (x, y), entro tol mm, fra i percorsi dati. None se nessuno."""
    best, bd = None, tol
    for path in paths:
        r = path.boundingRect().adjusted(-tol, -tol, tol, tol)
        if not r.contains(x, y):
            continue
        for lt in lati(path):
            d = lt.distanza(x, y)
            if d <= bd:
                best, bd = lt, d
    return best


# ---------------------------------------------------------------- 0.23.11: aggancio della Misura sul bordo e a squadra
# Richiesta di un utente via Ale (1/12/2026): con lo strumento Misura il punto si attaccava solo ai nodi, agli angoli e
# ai centri. Ora, se nessuno di quelli è vicino, si attacca anche a un punto qualsiasi del contorno («sul bordo») e,
# mentre si trascina, al punto del contorno dove la misura arriva ad angolo retto («a squadra»): la distanza più corta
# fra il punto di partenza e quel lato, per esempio lo spessore di una parete o la distanza di un foro da un bordo.

def _segmenti(paths, x, y, tol):
    """I segmenti dei contorni (curve appiattite entro TOL) che passano entro tol dal punto: [(a, b)]."""
    out = []
    for path in paths:
        r = path.boundingRect().adjusted(-tol, -tol, tol, tol)
        if not r.contains(x, y):
            continue
        for sub in _tratti(path):
            for pts, _dritto in sub:
                for i in range(len(pts) - 1):
                    a, b = pts[i], pts[i + 1]
                    if min(a[0], b[0]) - tol <= x <= max(a[0], b[0]) + tol and \
                            min(a[1], b[1]) - tol <= y <= max(a[1], b[1]) + tol:
                        out.append((a, b))
    return out


def _proietta(px, py, a, b):
    """(t non limitato, punto sulla retta ab) della proiezione di (px, py)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 <= 1e-18:
        return 0.0, a
    t = ((px - a[0]) * dx + (py - a[1]) * dy) / L2
    return t, (a[0] + t * dx, a[1] + t * dy)


def punto_sul_bordo(paths, x, y, tol):
    """Il punto del contorno più vicino a (x, y), entro tol mm. None se nessun contorno è così vicino. Sulle curve il
    punto è sulla curva appiattita: al massimo TOL (un centesimo di mm) dalla curva vera."""
    best, bd = None, tol
    for a, b in _segmenti(paths, x, y, tol):
        t, f = _proietta(x, y, a, b)
        if t <= 0.0:
            f = a
        elif t >= 1.0:
            f = b
        d = math.hypot(f[0] - x, f[1] - y)
        if d <= bd:
            best, bd = f, d
    return best


def incrocio_con_retta(paths, ax, ay, ux, uy, x, y, tol):
    """0.23.15: il punto dove la retta che passa da (ax, ay) con direzione (ux, uy) incontra un contorno, il più vicino
    a (x, y) entro tol mm. None se vicino al punto la retta non incontra niente. Serve allo strumento Linea quando
    Maiusc tiene la direzione: la linea si ferma esatta sul bordo senza perdere l'angolo. Sulle curve il punto è sulla
    curva appiattita (al massimo TOL dalla curva vera). I segmenti paralleli alla retta non danno un punto solo."""
    n = math.hypot(ux, uy)
    if n <= 1e-12:
        return None
    ux, uy = ux / n, uy / n
    best, bd = None, tol
    for a, b in _segmenti(paths, x, y, tol):
        dx, dy = b[0] - a[0], b[1] - a[1]
        den = ux * dy - uy * dx
        if abs(den) <= 1e-9 * max(1.0, math.hypot(dx, dy)):
            continue  # parallelo alla guida
        s = (ux * (a[1] - ay) - uy * (a[0] - ax)) / -den  # posizione lungo il segmento (0 = a, 1 = b)
        if s < -1e-9 or s > 1.0 + 1e-9:
            continue
        s = min(1.0, max(0.0, s))
        f = (a[0] + s * dx, a[1] + s * dy)
        d = math.hypot(f[0] - x, f[1] - y)
        if d <= bd and math.hypot(f[0] - ax, f[1] - ay) > 1e-6:
            best, bd = f, d
    return best


def _bezier(p0, c1, c2, p3, t):
    u = 1.0 - t
    x = u * u * u * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * p3[0]
    y = u * u * u * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * p3[1]
    dx = 3 * u * u * (c1[0] - p0[0]) + 6 * u * t * (c2[0] - c1[0]) + 3 * t * t * (p3[0] - c2[0])
    dy = 3 * u * u * (c1[1] - p0[1]) + 6 * u * t * (c2[1] - c1[1]) + 3 * t * t * (p3[1] - c2[1])
    return (x, y), (dx, dy)


def _piedi_curva(p0, c1, c2, p3, ax, ay):
    """I punti della curva di Bézier dove la linea da (ax, ay) arriva ad angolo retto, sulla curva vera (non su
    quella appiattita, dove l'angolo retto cadrebbe fuori di qualche decimo vicino ai cerchi grandi): gli zeri di
    (B(t) − A) · B'(t), cercati a passi e poi stretti per bisezione."""
    def g(t):
        (x, y), (dx, dy) = _bezier(p0, c1, c2, p3, t)
        return (x - ax) * dx + (y - ay) * dy

    n = 48
    ts = [k / n for k in range(n + 1)]
    gs = [g(t) for t in ts]
    out = []
    for k in range(n):
        g0, g1 = gs[k], gs[k + 1]
        if g0 == 0.0:
            out.append(_bezier(p0, c1, c2, p3, ts[k])[0])
            continue
        if (g0 < 0.0) == (g1 < 0.0):
            continue
        lo, hi, glo = ts[k], ts[k + 1], g0
        for _ in range(40):
            mid = (lo + hi) / 2
            gm = g(mid)
            if (gm < 0.0) == (glo < 0.0):
                lo, glo = mid, gm
            else:
                hi = mid
        out.append(_bezier(p0, c1, c2, p3, (lo + hi) / 2)[0])
    if gs[-1] == 0.0:
        out.append(p3)
    return out


def piede_a_squadra(paths, ax, ay, x, y, tol):
    """Il punto del contorno dove la linea che parte da (ax, ay) arriva ad angolo retto, il più vicino a (x, y) entro
    tol mm. None se vicino al mouse non c'è. Sui segmenti dritti il piede deve cadere dentro il segmento (oltre la
    fine c'è uno spigolo, che ha già il suo aggancio); sulle curve si cerca sulla curva vera."""
    best, bd = None, tol
    E = QPainterPath.ElementType

    def prendi(f):
        nonlocal best, bd
        d = math.hypot(f[0] - x, f[1] - y)
        if d <= bd and math.hypot(f[0] - ax, f[1] - ay) > 1e-6:
            best, bd = f, d

    for path in paths:
        r = path.boundingRect().adjusted(-tol, -tol, tol, tol)
        if not r.contains(x, y):
            continue
        n = path.elementCount()
        last = None
        i = 0
        while i < n:
            e = path.elementAt(i)
            if e.type == E.MoveToElement:
                last = (e.x, e.y)
                i += 1
            elif e.type == E.LineToElement:
                b = (e.x, e.y)
                if last is not None and min(last[0], b[0]) - tol <= x <= max(last[0], b[0]) + tol and \
                        min(last[1], b[1]) - tol <= y <= max(last[1], b[1]) + tol:
                    t, f = _proietta(ax, ay, last, b)
                    if 0.0 <= t <= 1.0:
                        prendi(f)
                last = b
                i += 1
            elif e.type == E.CurveToElement and i + 2 < n:
                c1, e2, e3 = (e.x, e.y), path.elementAt(i + 1), path.elementAt(i + 2)
                c2, p3 = (e2.x, e2.y), (e3.x, e3.y)
                if last is not None:
                    xs = (last[0], c1[0], c2[0], p3[0])
                    ys = (last[1], c1[1], c2[1], p3[1])
                    if min(xs) - tol <= x <= max(xs) + tol and min(ys) - tol <= y <= max(ys) + tol:
                        for f in _piedi_curva(last, c1, c2, p3, ax, ay):
                            prendi(f)
                last = p3
                i += 3
            else:
                i += 1
    return best
