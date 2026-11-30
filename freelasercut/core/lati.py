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
