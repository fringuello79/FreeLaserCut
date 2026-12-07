# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Ale, 30/11/2026): «zona vietata alla testa». Un'area del piano dove la testa non deve passare (per esempio
un perno alto che tiene il pezzo): gli spostamenti a laser spento le girano intorno, un tratto a laser acceso che ci
entra ferma il lavoro prima che parta.

Niente Qt qui: numeri e righe di G-code, si prova da solo.

Tre sistemi di coordinate (come in profile.py): le zone sono salvate nel TELAIO della macchina vista di fronte
(x da sinistra 0..corsa X, y dal davanti 0..corsa Y). È il posto fisico del perno: non cambia se il piano si mostra
ruotato né dopo l'homing. La finestra principale porta i poligoni nelle coordinate MACCHINA (quelle del G-code e di
MPos) e li dà a una Guardia; il controllo della scheda (grbl.py) chiede alla Guardia prima di muovere la testa.

L'ingombro della testa (quanto sporge a sinistra, a destra, davanti e dietro rispetto al punto del laser) allarga la
zona: è il punto del laser che non deve entrare nella zona allargata. Le zone e la testa sono convesse (rettangoli e
cerchi), quindi lo è anche la zona allargata (somma di Minkowski = involucro convesso delle somme dei vertici).

Alzata con la Z (solo macchine con la Z motorizzata, e solo dopo la «prova dell'alzata» confermata dalla persona): una
zona segnata «sopra» si può attraversare a laser spento con la testa alzata. La sequenza è chiusa in sé: su di N mm
fuori dalla zona, traversata, giù di N mm fuori dalla zona; mai un tratto acceso con la testa alzata. Le zone non
segnate restano muri: la traversata alzata gira comunque intorno a quelle.
"""
import heapq
import math
import re

RETT, CERCHIO = "rett", "cerchio"
FORME = (RETT, CERCHIO)
MAX_ZONE = 20
MIN_MM = 0.5  # una zona più piccola di così è un clic sbagliato
MAX_MM = 5000.0
MAX_INGOMBRO = 300.0  # mm per lato
MIN_ALZATA, MAX_ALZATA = 1.0, 60.0  # mm: quanto si può alzare la testa per passare sopra una zona
GIRO_MM = 2.0  # quando la testa gira intorno, resta a tanto dal bordo della zona allargata
LATI_CERCHIO = 24  # il cerchio diventa un poligono che lo contiene (lati tangenti)
ARCO_PASSO_GRADI = 5.0
# Una corsa di lancio (overscan) è un tratto a laser spento allineato alla riga incisa, alla sua stessa velocità e
# corto: nel programma l'overscan arriva a 30 mm. Più lungo, o a un'altra velocità, è uno spostamento.
LANCIO_MAX_MM = 30.5
EPS = 1e-6


# ------------------------------------------------------------------------------------------------ zone salvate
def pulisci(zone):
    """Lista pulita di zone {"forma", "x", "y", "w", "h", "nome", "sopra"} nel telaio della macchina (mm).
    Rettangolo: x, y = angolo davanti a sinistra, w × h. Cerchio: x, y = centro, w = h = diametro. sopra = la testa
    può passarci sopra alzandosi (vale solo True scritto proprio così: un valore rovinato è «no»). Voci rovinate
    saltate."""
    out = []
    for z in zone or ():
        try:
            forma = str(z.get("forma", RETT))
            x, y, w = float(z.get("x")), float(z.get("y")), float(z.get("w"))
            h = float(z.get("h", w))
        except (TypeError, ValueError, AttributeError):
            continue
        if forma not in FORME:
            continue
        if forma == CERCHIO:
            h = w
        if not all(math.isfinite(v) for v in (x, y, w, h)):
            continue
        if not (MIN_MM <= w <= MAX_MM and MIN_MM <= h <= MAX_MM) or abs(x) > MAX_MM or abs(y) > MAX_MM:
            continue
        nome = str(z.get("nome") or "")[:60]
        out.append({"forma": forma, "x": round(x, 3) + 0.0, "y": round(y, 3) + 0.0, "w": round(w, 3) + 0.0,
                    "h": round(h, 3) + 0.0, "nome": nome, "sopra": z.get("sopra") is True})
        if z.get("spenta") is True:  # 0.23.10: zona tenuta ma che non conta (solo True la spegne)
            out[-1]["spenta"] = True
        if len(out) >= MAX_ZONE:
            break
    return out


def pulisci_ingombro(v):
    """(sinistra, destra, davanti, dietro) in mm, ognuno fra 0 e MAX_INGOMBRO. Valori rovinati = 0."""
    out = []
    for k in range(4):
        try:
            n = float((v or ())[k])
        except (TypeError, ValueError, IndexError):
            n = 0.0
        if not math.isfinite(n):
            n = 0.0
        out.append(round(min(MAX_INGOMBRO, max(0.0, n)), 2) + 0.0)
    return tuple(out)


def pulisci_alzata(v):
    """mm di alzata: 0 = spenta, altrimenti fra MIN_ALZATA e MAX_ALZATA. Valori rovinati o negativi = 0."""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(n) or n < MIN_ALZATA:
        return 0.0
    return round(min(MAX_ALZATA, n), 2) + 0.0


def centro(z):
    if z["forma"] == CERCHIO:
        return z["x"], z["y"]
    return z["x"] + z["w"] / 2.0, z["y"] + z["h"] / 2.0


def riquadro(z):
    """(x0, y0, x1, y1) della zona nel telaio."""
    if z["forma"] == CERCHIO:
        r = z["w"] / 2.0
        return z["x"] - r, z["y"] - r, z["x"] + r, z["y"] + r
    return z["x"], z["y"], z["x"] + z["w"], z["y"] + z["h"]


# ------------------------------------------------------------------------------------------------ geometria
def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def involucro(punti):
    """Involucro convesso in senso antiorario (catena monotona), senza punti allineati."""
    pts = sorted(set((round(p[0], 9), round(p[1], 9)) for p in punti))
    if len(pts) <= 2:
        return pts
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and _cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and _cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def poligono(z):
    """La zona come poligono convesso antiorario nel telaio. Il cerchio è un poligono che lo contiene."""
    if z["forma"] == CERCHIO:
        cx, cy = z["x"], z["y"]
        r = z["w"] / 2.0 / math.cos(math.pi / LATI_CERCHIO)
        return [(cx + r * math.cos(2 * math.pi * (k + 0.5) / LATI_CERCHIO),
                 cy + r * math.sin(2 * math.pi * (k + 0.5) / LATI_CERCHIO)) for k in range(LATI_CERCHIO)]
    x0, y0, x1, y1 = riquadro(z)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def allarga(poly, sx, dx, sotto, sopra):
    """Somma di Minkowski del poligono con il rettangolo [-sx, dx] × [-sotto, sopra] (convesso)."""
    if not (sx or dx or sotto or sopra):
        return involucro(poly)
    return involucro([(x + ox, y + oy) for x, y in poly for ox in (-sx, dx) for oy in (-sotto, sopra)])


def vietata_nel_telaio(z, ingombro=(0.0, 0.0, 0.0, 0.0)):
    """Dove il PUNTO DEL LASER non deve entrare perché la testa non tocchi la zona. ingombro = quanto la testa sporge
    (sinistra, destra, davanti, dietro) dal punto del laser. La testa occupa [px - sin, px + des] × [py - dav, py + die]:
    tocca la zona se il punto è nella zona allargata di «des» a sinistra, «sin» a destra, «die» davanti e «dav» dietro."""
    sin, des, dav, die = pulisci_ingombro(ingombro)
    return allarga(poligono(z), des, sin, die, dav)


def dentro(poly, p, tol=EPS):
    """True se p è dentro il poligono (antiorario), non sul bordo."""
    n = len(poly)
    if n < 3:
        return False
    for i in range(n):
        if _cross(poly[i], poly[(i + 1) % n], p) <= tol:
            return False
    return True


def taglia(poly, a, b, tol=EPS):
    """Il segmento a→b passa DENTRO il poligono convesso (antiorario)? Toccare il bordo o correrci sopra non conta.
    -> (t0, t1) del pezzo dentro, oppure None."""
    t0, t1 = 0.0, 1.0
    n = len(poly)
    if n < 3:
        return None
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        d = _cross(p, q, a) - tol
        e = _cross(p, q, b) - tol
        if d <= 0 and e <= 0:
            return None
        if d < 0 or e < 0:
            t = d / (d - e)
            if d < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t1 - t0 <= 0:
                return None
    if (t1 - t0) * math.hypot(b[0] - a[0], b[1] - a[1]) <= 1e-6:
        return None
    return t0, t1


def _bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


class Guardia:
    """Le zone vietate nelle coordinate macchina, pronte per i controlli.

    vietate: poligoni convessi (qualsiasi verso: si rifà l'involucro) dove il punto del laser non deve entrare.
    limiti: (x0, y0, x1, y1) in coordinate macchina dove la testa può andare (le strade intorno non escono); None =
    senza limiti. nomi: un nome per ogni zona (per i messaggi).
    sopra: per ogni zona, True se la testa può passarci sopra alzandosi. alzata: di quanto si alza, in mm CON IL
    SEGNO della Z che sale su questa macchina (+5 = «G0 Z5» in relativo alza la testa di 5 mm); 0 = niente alzata,
    ogni zona è un muro. Con alzata 0 il valore di «sopra» non conta."""

    def __init__(self, vietate, limiti=None, nomi=None, giro=GIRO_MM, sopra=None, alzata=0.0):
        tutte = [(involucro(p), k) for k, p in enumerate(vietate) if len(p) >= 3]
        self.vietate = [p for p, _k in tutte]
        nomi, sopra = list(nomi or []), list(sopra or [])
        self.nomi = [nomi[k] if k < len(nomi) else "" for _p, k in tutte]
        try:
            alzata = float(alzata)
        except (TypeError, ValueError):
            alzata = 0.0
        self.alzata = alzata if math.isfinite(alzata) and MIN_ALZATA <= abs(alzata) <= MAX_ALZATA else 0.0
        self.sopra = [bool(self.alzata) and k < len(sopra) and sopra[k] is True for _p, k in tutte]
        # le zone che restano muri anche con la testa alzata (None = nessuna alzata possibile: non serve)
        self.dure = None
        if self.alzata and any(self.sopra):
            self.dure = Guardia([p for p, su in zip(self.vietate, self.sopra) if not su], limiti, giro=giro)
        self.limiti = limiti
        self._bb = [_bbox(p) for p in self.vietate]
        # il riquadro che le contiene tutte: un tratto tutto da una parte di questo è lontano da ogni zona
        self.bb = ((min(b[0] for b in self._bb), min(b[1] for b in self._bb), max(b[2] for b in self._bb),
                    max(b[3] for b in self._bb)) if self._bb else (0.0, 0.0, 0.0, 0.0))
        # i vertici delle strade: ogni zona allargata ancora un poco (la testa non striscia sul bordo)
        self._nodi = []
        for k, p in enumerate(self.vietate):
            g = allarga(p, giro, giro, giro, giro)
            for v in g:
                if self._nei_limiti(v):
                    self._nodi.append(v)
        self._vis = None  # visibilità fra i nodi, calcolata alla prima strada

    def __bool__(self):
        return bool(self.vietate)

    def nome(self, k):
        if 0 <= k < len(self.nomi) and self.nomi[k]:
            return self.nomi[k]
        return str(k + 1)

    def _nei_limiti(self, p):
        if self.limiti is None:
            return True
        x0, y0, x1, y1 = self.limiti
        return x0 - EPS <= p[0] <= x1 + EPS and y0 - EPS <= p[1] <= y1 + EPS

    def zona_di(self, p):
        """Indice della zona che contiene il punto, o None."""
        for k, poly in enumerate(self.vietate):
            x0, y0, x1, y1 = self._bb[k]
            if x0 < p[0] < x1 and y0 < p[1] < y1 and dentro(poly, p):
                return k
        return None

    def taglia(self, a, b):
        """Indice della prima zona che il segmento a→b attraversa (dentro, non sul bordo), o None."""
        lo_x, hi_x = (a[0], b[0]) if a[0] <= b[0] else (b[0], a[0])
        lo_y, hi_y = (a[1], b[1]) if a[1] <= b[1] else (b[1], a[1])
        for k, poly in enumerate(self.vietate):
            x0, y0, x1, y1 = self._bb[k]
            if hi_x <= x0 or lo_x >= x1 or hi_y <= y0 or lo_y >= y1:
                continue
            if taglia(poly, a, b) is not None:
                return k
        return None

    def tagliate(self, a, b):
        """Tutte le zone che il segmento a→b attraversa (indici)."""
        return [k for k, poly in enumerate(self.vietate) if taglia(poly, a, b) is not None]

    def _libero(self, a, b):
        return self.taglia(a, b) is None

    def strada(self, a, b):
        """La strada più corta da a a b che non entra in nessuna zona: [punti intermedi..., b] (b compreso, a no).
        [b] se il segmento dritto va già bene; None se non c'è strada (zona contro il bordo del piano, o b in una
        zona)."""
        a, b = (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))
        if self._libero(a, b):
            return [b]
        if self.zona_di(b) is not None:
            return None
        nodi = self._nodi
        n = len(nodi)
        if self._vis is None:
            self._vis = [[j for j in range(n) if j != i and self._libero(nodi[i], nodi[j])] for i in range(n)]
        # nodi: 0..n-1 i vertici, n = a, n + 1 = b
        da_a = [j for j in range(n) if self._libero(a, nodi[j])]
        a_b = set(j for j in range(n) if self._libero(nodi[j], b))
        dist = {n: 0.0}
        prima = {}
        coda = [(0.0, n)]
        fatto = set()
        while coda:
            d, u = heapq.heappop(coda)
            if u in fatto:
                continue
            fatto.add(u)
            if u == n + 1:
                break
            pu = a if u == n else nodi[u]
            vicini = da_a if u == n else self._vis[u]
            for v in vicini:
                nd = d + math.hypot(nodi[v][0] - pu[0], nodi[v][1] - pu[1])
                if nd < dist.get(v, math.inf) - 1e-12:
                    dist[v], prima[v] = nd, u
                    heapq.heappush(coda, (nd, v))
            if u != n and u in a_b:
                nd = d + math.hypot(b[0] - pu[0], b[1] - pu[1])
                if nd < dist.get(n + 1, math.inf) - 1e-12:
                    dist[n + 1], prima[n + 1] = nd, u
                    heapq.heappush(coda, (nd, n + 1))
        if n + 1 not in prima:
            return None
        out = [b]
        u = prima[n + 1]
        while u != n:
            out.append(nodi[u])
            u = prima[u]
        return out[::-1]


# ------------------------------------------------------------------------------------------------ G-code
_WORD = re.compile(r"([A-Z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")
# le righe semplici dei lavori: [G0|G1] [X] [Y] [S] [F], in quest'ordine e in maiuscolo (come le scrive FreeLaserCut)
_VELOCE = re.compile(r"(G[01])? ?(?:X(-?\d+\.?\d*))? ?(?:Y(-?\d+\.?\d*))? ?(?:S(\d+\.?\d*))? ?(?:F(\d+\.?\d*))?$").match


def _parole(line):
    """Riga di G-code → (lista di (lettera, valore), testo pulito in maiuscolo)."""
    s = line.split(";")[0]
    if "(" in s:
        s = re.sub(r"\(.*?\)", "", s)
    s = s.strip().upper()
    return [(m.group(1), float(m.group(2))) for m in _WORD.finditer(s)], s


class Tratto:
    """Un pezzo di movimento della testa, in coordinate macchina."""
    __slots__ = ("riga", "a", "b", "acceso", "rapido", "jog", "arco", "relativo", "z", "con_z", "f")

    def __init__(self, riga, a, b, acceso, rapido, jog, arco=False, relativo=False, z=0.0, con_z=False, f=None):
        self.f = f  # velocità in vigore (F) per questo tratto; None = non detta
        self.riga, self.a, self.b = riga, a, b
        self.acceso, self.rapido, self.jog, self.arco = acceso, rapido, jog, arco
        self.relativo = relativo
        self.z = z  # di quanto la Z è spostata rispetto all'inizio mentre si fa questo tratto (None = non si sa)
        self.con_z = con_z  # la riga muove anche la Z insieme a X e Y

    def __repr__(self):
        return f"Tratto({self.riga}, {self.a}, {self.b}, acceso={self.acceso})"


class Ignoto(Exception):
    """Una riga di cui non si sa dove porta la testa (G28, G30, sistemi G56…G59 mai impostati)."""


class Lettore:
    """Segue la testa lungo il G-code come farebbe GRBL: unità, assoluto/relativo, G53, G54/G55, G92, G10, archi,
    (controllato sul sorgente di GRBL 1.1h, gnea/grbl, gcode.c e system.c: G53 vale in coordinate macchina anche in
    G91; un jog «$J=» senza G90/G91 usa il modo in vigore, e i suoi G90/G91/G20/G21 non restano; «G1» o «G0» da soli
    sono righe valide; in modalità laser ogni movimento che non è G1/G2/G3 è a laser spento)
    laser acceso (M3/M4 con S > 0 e movimento G1/G2/G3; G0 è spento in modalità laser, $32=1. Con laser_mode False,
    scheda in modalità mandrino, anche G0 con M3/M4 e S > 0 è acceso: lì il laser non si spegne da solo).

    z: di quanto la Z si è spostata dall'inizio (somma dei movimenti relativi; None dopo un movimento assoluto della
    Z, di cui non si conosce la partenza). ha_z: il G-code muove la Z.

    pos: posizione macchina (x, y). g54: offset del sistema G54 (WCO all'inizio, con G92 a zero). Il sistema «assoluto»
    di FreeLaserCut è G55 con offset zero: è quello che si suppone finché il G-code non lo imposta."""

    def __init__(self, pos=(0.0, 0.0), g54=(0.0, 0.0), laser_mode=True):
        self.laser_mode = bool(laser_mode)
        self.f = None  # velocità in vigore (F)
        self.z = 0.0
        self.ha_z = False
        self.pos = (float(pos[0]), float(pos[1]))
        self.offs = {54: (float(g54[0]), float(g54[1])), 55: (0.0, 0.0)}
        self.sistema = 54
        self.g92 = (0.0, 0.0)
        self.mm = 1.0  # 25.4 con G20
        self.relativo = False
        self.moto = 0  # 0, 1, 2, 3 (G0 …)
        self.laser = False  # M3/M4 attivo
        self.s = 0.0
        self.homing = 0  # $H incontrati

    def continua(self, pos, wco, laser_mode=True):
        """Un lettore nuovo che parte dallo stato in vigore di questo (assoluto/relativo, unità, sistema, laser, S, F):
        serve per il lavoro che parte dopo comandi mandati a mano. wco = offset di lavoro che la scheda dice adesso
        (vale per il sistema in vigore, G92 compreso)."""
        n = Lettore(pos, (0.0, 0.0), laser_mode)
        n.offs = dict(self.offs)
        n.sistema, n.g92, n.mm, n.relativo = self.sistema, self.g92, self.mm, self.relativo
        n.moto, n.laser, n.s, n.f = self.moto, self.laser, self.s, self.f
        n.offs[n.sistema] = (float(wco[0]) - n.g92[0], float(wco[1]) - n.g92[1])
        return n

    def offset(self):
        o = self.offs.get(self.sistema)
        if o is None:
            raise Ignoto(f"G{self.sistema}")
        return o[0] + self.g92[0], o[1] + self.g92[1]

    def lavoro(self):
        """Posizione attuale nel sistema di lavoro attivo."""
        ox, oy = self.offset()
        return self.pos[0] - ox, self.pos[1] - oy

    def veloce(self, line):
        """La via breve per le righe più comuni di un lavoro («X12.5 S300», «G1 X.. Y.. S.. F..», «G0 X.. Y..»), in
        assoluto: milioni nelle foto. -> None se la riga non è di queste (allora vale passo(), e lo stato non è
        cambiato); False se non muove la testa; altrimenti (ax, ay, bx, by, acceso, rapido, F) in coordinate macchina.
        Stesso risultato di passo() per queste righe (lo controlla la prova B9)."""
        if self.relativo:
            return None
        m = _VELOCE(line)
        if m is None:
            return None
        g, x, y, sv, fv = m.groups()
        if g is not None:
            self.moto = 0 if g == "G0" else 1
        elif self.moto > 1:
            return None
        if sv is not None:
            self.s = float(sv)
        if fv is not None:
            self.f = float(fv)
        if x is None and y is None:
            return False
        o = self.offs[self.sistema]
        a = self.pos
        mm = self.mm
        b = (float(x) * mm + o[0] + self.g92[0] if x is not None else a[0],
             float(y) * mm + o[1] + self.g92[1] if y is not None else a[1])
        self.pos = b
        moto = self.moto
        return (a[0], a[1], b[0], b[1], self.laser and self.s > 0 and (moto == 1 or not self.laser_mode), moto == 0,
                self.f)

    def passo(self, line, riga=0):
        """Legge una riga, aggiorna lo stato -> lista di Tratto (vuota se la testa non si muove sul piano)."""
        raw = str(line).strip()
        up = raw.upper().replace(" ", "")
        if up.startswith("$H"):
            self.homing += 1
            return []
        if up.startswith("$J="):
            return self._jog(raw.split("=", 1)[1], riga)
        if up.startswith("$") or not up:
            return []
        parole, _ = _parole(raw)
        if not parole:
            return []
        g = [v for l, v in parole if l == "G"]
        m = [v for l, v in parole if l == "M"]
        val = {}
        for l, v in parole:
            if l not in ("G", "M"):
                val[l] = v
        g53 = False
        g10 = g92 = None
        for code in g:
            c = round(code, 1)
            if c in (0, 1, 2, 3):
                self.moto = int(c)
            elif c == 20:
                self.mm = 25.4
            elif c == 21:
                self.mm = 1.0
            elif c == 90:
                self.relativo = False
            elif c == 91:
                self.relativo = True
            elif c == 53:
                g53 = True
            elif c in (54, 55, 56, 57, 58, 59):
                self.sistema = int(c)
                self.offset()  # un sistema mai impostato: non si sa dove porta
            elif c in (28, 30, 28.1, 30.1):
                if c in (28, 30):
                    raise Ignoto(f"G{int(c)}")
                return []
            elif c == 10:
                g10 = True
            elif c == 92:
                g92 = "set"
            elif c in (92.1, 92.2):
                self.g92 = (0.0, 0.0)
                return []
        for code in m:
            if code in (3, 4):
                self.laser = True
            elif code in (5, 2, 30):
                self.laser = False
        if "S" in val:
            self.s = val["S"]
        if "F" in val:
            self.f = val["F"]
        if g10:
            p, l = int(val.get("P", 1) or 1), int(val.get("L", 2))
            sist = 53 + p if p > 0 else self.sistema
            vecchio = self.offs.get(sist, (0.0, 0.0))
            x, y = vecchio
            if l == 2:
                x = val["X"] * self.mm if "X" in val else x
                y = val["Y"] * self.mm if "Y" in val else y
            elif l == 20:
                if "X" in val:
                    x = self.pos[0] - self.g92[0] - val["X"] * self.mm
                if "Y" in val:
                    y = self.pos[1] - self.g92[1] - val["Y"] * self.mm
            self.offs[sist] = (x, y)
            return []
        if g92:
            o = self.offs.get(self.sistema, (0.0, 0.0))
            gx, gy = self.g92
            if "X" in val:
                gx = self.pos[0] - o[0] - val["X"] * self.mm
            if "Y" in val:
                gy = self.pos[1] - o[1] - val["Y"] * self.mm
            self.g92 = (gx, gy)
            return []
        z_prima = self.z
        con_z = "Z" in val
        if con_z:
            self.ha_z = True
            if self.relativo and not g53 and self.z is not None:
                self.z += val["Z"] * self.mm
            else:
                self.z = None
        if "X" not in val and "Y" not in val:
            return []
        a = self.pos
        if g53:
            b = (val["X"] * self.mm if "X" in val else a[0], val["Y"] * self.mm if "Y" in val else a[1])
        elif self.relativo:
            b = (a[0] + val.get("X", 0.0) * self.mm, a[1] + val.get("Y", 0.0) * self.mm)
        else:
            ox, oy = self.offset()
            b = (val["X"] * self.mm + ox if "X" in val else a[0], val["Y"] * self.mm + oy if "Y" in val else a[1])
        acceso = self.laser and self.s > 0 and (self.moto in (1, 2, 3) or not self.laser_mode)
        self.pos = b
        if self.moto in (2, 3) and not g53:
            return self._arco(a, b, val, acceso, riga)
        return [Tratto(riga, a, b, acceso, self.moto == 0, False, relativo=self.relativo and not g53,
                       z=None if con_z else z_prima, con_z=con_z, f=self.f)]

    def _arco(self, a, b, val, acceso, riga):
        cw = self.moto == 2
        if "I" in val or "J" in val:
            cx, cy = a[0] + val.get("I", 0.0) * self.mm, a[1] + val.get("J", 0.0) * self.mm
        elif "R" in val:
            r = val["R"] * self.mm
            dx, dy = b[0] - a[0], b[1] - a[1]
            d = math.hypot(dx, dy)
            if d < 1e-9 or abs(r) < d / 2 - 1e-6:
                return [Tratto(riga, a, b, acceso, False, False, True)]
            h = math.sqrt(max(0.0, r * r - d * d / 4))
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            # GRBL: R > 0 arco minore, R < 0 maggiore; il lato del centro dipende dal verso
            s = 1.0 if (cw ^ (r < 0)) else -1.0
            cx, cy = mx + s * h * dy / d, my - s * h * dx / d
        else:
            return [Tratto(riga, a, b, acceso, False, False, True)]
        r = math.hypot(a[0] - cx, a[1] - cy)
        t0 = math.atan2(a[1] - cy, a[0] - cx)
        t1 = math.atan2(b[1] - cy, b[0] - cx)
        sweep = t1 - t0
        if cw:
            while sweep >= -1e-12:
                sweep -= 2 * math.pi
        else:
            while sweep <= 1e-12:
                sweep += 2 * math.pi
        n = max(2, int(abs(math.degrees(sweep)) / ARCO_PASSO_GRADI) + 1)
        # i punti dell'arco di un poligono «interno» starebbero dentro la curva: si allarga il raggio perché la
        # spezzata contenga l'arco vero (i lati del poligono restano fuori dal cerchio)
        rr = r / math.cos(sweep / n / 2)
        pts = [a] + [(cx + rr * math.cos(t0 + sweep * (k + 0.5) / n), cy + rr * math.sin(t0 + sweep * (k + 0.5) / n))
                     for k in range(n)] + [b]
        return [Tratto(riga, pts[k], pts[k + 1], acceso, False, False, True, z=self.z, con_z="Z" in val, f=self.f)
                for k in range(len(pts) - 1)]

    def _jog(self, testo, riga):
        """$J=…: i suoi G90/G91/G53/G20/G21 valgono solo per lui (GRBL non li tiene); senza G90/G91 vale il modo in
        vigore. Sempre a laser spento."""
        parole, _ = _parole(testo)
        mm, rel, g53 = self.mm, self.relativo, False
        val = {}
        for l, v in parole:
            if l == "G":
                c = round(v, 1)
                if c == 20:
                    mm = 25.4
                elif c == 21:
                    mm = 1.0
                elif c == 91:
                    rel = True
                elif c == 90:
                    rel = False
                elif c == 53:
                    g53 = True
            else:
                val[l] = v
        if "Z" in val:
            self.ha_z = True
            self.z = self.z + val["Z"] * mm if rel and not g53 and self.z is not None else None
        if "X" not in val and "Y" not in val:
            return []
        a = self.pos
        if g53:
            b = (val["X"] * mm if "X" in val else a[0], val["Y"] * mm if "Y" in val else a[1])
        elif rel:
            b = (a[0] + val.get("X", 0.0) * mm, a[1] + val.get("Y", 0.0) * mm)
        else:
            ox, oy = self.offset()
            b = (val["X"] * mm + ox if "X" in val else a[0], val["Y"] * mm + oy if "Y" in val else a[1])
        self.pos = b
        return [Tratto(riga, a, b, False, False, True, relativo=rel)]


# ------------------------------------------------------------------------------------------------ controllo
def _num(v, dec=3):
    t = f"{v:.{dec}f}".rstrip("0").rstrip(".")
    return "0" if t in ("-0", "") else t


def _altre_parole(line):
    """Le parole della riga che non sono coordinate (G, M, S, F …), per rimetterle prima della strada intorno."""
    parole, _ = _parole(line)
    out = []
    for l, v in parole:
        if l in ("X", "Y", "Z", "I", "J", "K", "R", "P", "L", "N"):
            continue
        if l == "G" and round(v, 1) == 53:
            continue
        out.append(f"{l}{_num(v) if l not in ('G', 'M') else (int(v) if v == int(v) else v)}")
    return " ".join(out)


def _feed(line, default=3000.0):
    parole, _ = _parole(line.split("=", 1)[-1])
    f = [v for l, v in parole if l == "F"]
    return f[-1] if f else default


def riscrivi(line, t, strada, mm=1.0):
    """La riga `line` (un solo tratto t a laser spento) che, invece di andare dritta, passa per i punti di `strada`
    ([..., t.b], coordinate macchina) -> righe nuove. Le righe intermedie sono in G53 (coordinate macchina): non
    dipendono dal sistema di lavoro; l'ultima è la riga com'era se portava già lì da sola (assoluta), altrimenti un G53
    fino allo stesso punto."""
    pezzi = strada[:-1]
    if t.jog:
        f = _feed(line)
        out = [f"$J=G53 G90 G21 X{_num(x)} Y{_num(y)} F{_num(f)}" for x, y in pezzi]
        if t.relativo or not _xy_tutti(line):
            # 0.23.13: un jog assoluto senza X o senza Y lascerebbe l'altro asse dove è finita la strada intorno
            out.append(f"$J=G53 G90 G21 X{_num(t.b[0])} Y{_num(t.b[1])} F{_num(f)}")
        if not t.relativo:
            out.append(line)
        return out
    modo = "G0" if t.rapido else "G1"
    out = []
    pre = _altre_parole(line)
    if pre:
        out.append(pre)  # S0, F, M5 … della riga valgono già lungo la strada intorno
    dec = 3 if mm == 1.0 else 5
    if t.relativo:
        # GRBL legge G53 in coordinate macchina anche in G91, ma non tutte le schede sono GRBL: la strada si fa in
        # assoluto dichiarato (G90) e poi si rimette G91, così non dipende da come la scheda tratta G53 in relativo
        out.append("G90")
    out += [f"G53 {modo} X{_num(x / mm, dec)} Y{_num(y / mm, dec)}" for x, y in pezzi]
    if t.relativo:
        out.append(f"G53 {modo} X{_num(t.b[0] / mm, dec)} Y{_num(t.b[1] / mm, dec)}")
        out.append("G91")
        parole, _ = _parole(line)
        z = [v for l, v in parole if l == "Z"]
        if z:
            out.append(f"Z{_num(z[-1])}")  # di nuovo in G91: lo Z si muove di quanto chiedeva la riga
    else:
        if not _xy_tutti(line):
            # 0.23.13: la riga com'era non scrive l'asse che non cambia («G0 X295»): per GRBL l'asse non scritto resta
            # dove si trova, cioè all'ultimo punto della strada intorno, e il disegno dopo verrebbe spostato. Prima si
            # arriva in G53 con tutti e due gli assi; la riga com'era resta dopo (modo G0/G1, Z) e non sposta più X e Y
            out.append(f"G53 {modo} X{_num(t.b[0] / mm, dec)} Y{_num(t.b[1] / mm, dec)}")
        out.append(line)
    return out


def _xy_tutti(line):
    """La riga (anche un jog «$J=») scrive sia X sia Y?"""
    parole, _ = _parole(line.split("=", 1)[-1] if line.lstrip().upper().startswith("$J=") else line)
    lettere = {l for l, _v in parole}
    return "X" in lettere and "Y" in lettere


def riscrivi_alzata(line, t, strada, alzata, mm=1.0):
    """La riga `line` (un solo tratto t a laser spento, in assoluto, senza Z) fatta con la testa alzata: su di
    `alzata` (mm con il segno della Z che sale), traversata per i punti di `strada` in coordinate macchina (G53), giù
    della stessa quantità. La Z si muove sempre con G0 (in modalità laser il laser è spento di sicuro) e in relativo
    (G91), poi si torna in assoluto (G90). Se la riga era un G1 (spostamento lento a laser spento) alla fine si rimette
    in vigore G1: le righe dopo possono essere scritte senza G e dopo «G0 Z» sarebbero diventate spostamenti veloci."""
    modo = "G0" if t.rapido else "G1"
    out = []
    pre = _altre_parole(line)
    if pre:
        out.append(pre)
    z = alzata / mm
    out += ["G91", f"G0 Z{_num(z)}", "G90"]
    dec = 3 if mm == 1.0 else 5  # in pollici servono più cifre (GRBL ne legge quante se ne scrivono)
    out += [f"G53 {modo} X{_num(x / mm, dec)} Y{_num(y / mm, dec)}" for x, y in strada]
    out += ["G91", f"G0 Z{_num(-z)}", "G90"]
    if not t.rapido:
        out.append("G1")
    return out


def _allineati(t, u):
    """t e u si toccano (fine di uno = inizio dell'altro) e vanno nella stessa direzione: una passata «lanciata»
    (overscan) prima o dopo un tratto inciso."""
    if math.hypot(t.b[0] - u.a[0], t.b[1] - u.a[1]) > 1e-3:
        return False
    v1 = (t.b[0] - t.a[0], t.b[1] - t.a[1])
    v2 = (u.b[0] - u.a[0], u.b[1] - u.a[1])
    l1, l2 = math.hypot(*v1), math.hypot(*v2)
    if l1 < 1e-9 or l2 < 1e-9:
        return False
    return (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2) > 0.9998 and abs(v1[0] * v2[1] - v1[1] * v2[0]) / (l1 * l2) < 0.02


def _lancio(prima, t, dopo):
    """t (a laser spento) è la corsa di lancio prima o dopo un tratto inciso?"""
    if t.rapido or math.hypot(t.b[0] - t.a[0], t.b[1] - t.a[1]) > LANCIO_MAX_MM:
        return False
    return ((prima is not None and prima.acceso and prima.f == t.f and _allineati(prima, t))
            or (dopo is not None and dopo.acceso and dopo.f == t.f and _allineati(t, dopo)))


class Esito:
    """Risultato del controllo di un lavoro. rifiuto = None oppure {"msg", "riga", "zona", "punto"}."""

    def __init__(self):
        self.righe = []
        self.origine = []  # per ogni riga nuova, l'indice della riga ricevuta da cui viene
        self.giri = 0  # spostamenti fatti girare intorno a una zona
        self.alzate = 0  # spostamenti fatti passare sopra una zona con la testa alzata
        self.ha_z = False  # il lavoro com'era muove già la Z per conto suo
        self.rifiuto = None
        self.homing = 0
        self.pos = None  # posizione alla fine
        self.dentro = None  # zona in cui la testa si trova già all'inizio, o None
        self.lettore = None  # lo stato del G-code alla fine del lavoro (per i comandi mandati dopo)
        # 0.23.10 (Ale: «l'anteprima deve mostrare il percorso vero»): le strade nuove, in coordinate macchina:
        # [("giro" | "alzata", [punto di partenza, …, arrivo], indice della riga ricevuta che la strada sostituisce)]
        self.strade = []

    def __bool__(self):
        return self.rifiuto is None


def _rifiuta(es, msg, riga, zona, punto):
    es.rifiuto = {"msg": msg, "riga": riga, "zona": zona, "punto": punto}
    return es


def _tr():
    try:
        from freelasercut.i18n import tr
    except ImportError:  # pragma: no cover
        def tr(s, *a):
            return s.format(*a)
    return tr


def _strada_alzata(guardia, t):
    """La traversata con la testa alzata del tratto t: strada (punti in coordinate macchina, t.b compreso) che non
    entra in nessuna zona «dura» e passa sopra almeno una zona «sopra»; None se l'alzata non serve o non si può."""
    dure = guardia.dure
    if dure is None:
        return None
    strada = dure.strada(t.a, t.b) if dure else [t.b]
    if strada is None:
        return None
    pts = [t.a] + list(strada)
    sopra_qualcosa = False
    for p, q in zip(pts, pts[1:]):
        for k in guardia.tagliate(p, q):
            if not guardia.sopra[k]:
                return None  # non deve succedere (la strada evita le dure): nel dubbio niente alzata
            sopra_qualcosa = True
    return list(strada) if sopra_qualcosa else None


def controlla(lines, guardia, pos, g54=(0.0, 0.0), lettore=None, alza=True, laser_mode=True):
    """Controlla e sistema un lavoro intero prima di mandarlo. pos = posizione macchina della testa adesso,
    g54 = offset G54 (WCO). -> Esito: righe da mandare (gli spostamenti a laser spento che attraversavano una zona
    girano intorno, o passano sopra con la testa alzata dove la Guardia lo permette e alza è True) oppure rifiuto (un
    tratto a laser acceso, una passata lanciata o un arrivo dentro una zona; una riga che porta la testa non si sa
    dove; nessuna strada possibile).

    Un lavoro può avere un milione di righe (le foto): si legge una volta sola, le righe semplici per la via breve
    (Lettore.veloce) e i tratti lontani da tutte le zone si scartano con un confronto fra riquadri."""
    tr = _tr()
    es = Esito()
    if not isinstance(lines, list):
        lines = list(lines)
    if not guardia:
        es.righe = lines
        es.origine = range(len(lines))
        return es
    let = lettore or Lettore(pos, g54, laser_mode)
    es.dentro = guardia.zona_di(let.pos)
    stato = {"fuori": es.dentro is None}
    rimpiazzi = {}
    zx0, zy0, zx1, zy1 = guardia.bb

    def come_tratto(p):
        if p is None or isinstance(p, Tratto):
            return p
        return Tratto(-1, (p[0], p[1]), (p[2], p[3]), p[4], p[5], False, f=p[6])

    def decidi(att, dopo):
        """Un tratto a laser spento che attraversa una zona, ora che si conosce anche il tratto dopo.
        -> None (sistemato o lasciato com'è) oppure l'Esito con il rifiuto."""
        t, prima, k, mm, fuori = att
        prima = come_tratto(prima)
        nome = guardia.nome(k)
        # la corsa di lancio è un G1 a laser spento (S0) allineato alla riga incisa, alla stessa velocità e corto. Un
        # G0, un tratto lungo o a un'altra velocità è uno spostamento (anche se per caso è allineato): quello gira
        # intorno o passa sopra. È una scelta di qualità dell'incisione, non di sicurezza: in tutti e due i casi la
        # testa non entra nella zona
        if _lancio(prima, t, dopo):
            return _rifiuta(es, tr("Riga {0}: la corsa di lancio prima o dopo un tratto inciso (overscan) passa "
                                   "nella zona vietata {1}: il lavoro non parte. Sposta il disegno o la zona",
                                   t.riga + 1, nome), t.riga, k, t.a)
        if not fuori and guardia.zona_di(t.a) is not None:
            return None  # la testa è già dentro la zona: la si lascia uscire
        if guardia.zona_di(t.b) is not None:
            return _rifiuta(es, tr("Riga {0}: la testa andrebbe dentro la zona vietata {1}: il lavoro non parte",
                                   t.riga + 1, nome), t.riga, k, t.b)
        if t.arco:
            return _rifiuta(es, tr("Riga {0}: un arco a laser spento attraversa la zona vietata {1}: il lavoro non "
                                   "parte", t.riga + 1, nome), t.riga, k, t.a)
        if alza and guardia.alzata and not t.relativo and not t.con_z and t.z is not None:
            # passare sopra con la testa alzata (solo in assoluto, senza Z nella riga e con la Z a un'altezza nota)
            su = _strada_alzata(guardia, t)
            if su is not None:
                rimpiazzi[t.riga] = riscrivi_alzata(lines[t.riga], t, su, guardia.alzata, mm)
                es.alzate += 1
                es.strade.append(("alzata", [t.a] + list(su), t.riga))
                return None
        strada = guardia.strada(t.a, t.b)
        if strada is None:
            return _rifiuta(es, tr("Riga {0}: non c'è una strada intorno alla zona vietata {1} (è contro il bordo "
                                   "del piano?): il lavoro non parte", t.riga + 1, nome), t.riga, k, t.a)
        rimpiazzi[t.riga] = riscrivi(lines[t.riga], t, strada, mm)
        es.giri += 1
        es.strade.append(("giro", [t.a] + list(strada), t.riga))
        return None

    prima = None  # l'ultimo tratto (Tratto, o la tupla della via breve)
    attesa = None  # tratto spento che attraversa una zona: si decide quando si conosce il tratto dopo
    veloce, passo, taglia_g, zona_di = let.veloce, let.passo, guardia.taglia, guardia.zona_di
    for i, line in enumerate(lines):
        v = veloce(line)
        if v is False:
            continue
        if v is None:
            try:
                tt = passo(line, i)
            except Ignoto as e:
                return _rifiuta(es, tr("Riga {0}: «{1}» porta la testa dove non so: con una zona vietata il lavoro "
                                       "non parte (togli {2} dal G-code)", i + 1, str(line).strip()[:40], str(e)), i,
                                None, let.pos)
            if not tt:
                continue
        else:
            ax, ay, bx, by = v[0], v[1], v[2], v[3]
            if attesa is None and ((ax < zx0 and bx < zx0) or (ax > zx1 and bx > zx1)
                                   or (ay < zy0 and by < zy0) or (ay > zy1 and by > zy1)):
                stato["fuori"] = True  # tutto da una parte del riquadro delle zone: lontano da tutte
                prima = v
                continue
            tt = (Tratto(i, (ax, ay), (bx, by), v[4], v[5], False, z=let.z, f=v[6]),)
        for t in tt:
            if attesa is not None:
                att, attesa = attesa, None
                if decidi(att, t) is not None:
                    return es
            k = taglia_g(t.a, t.b)
            if k is None and t.acceso:
                k = zona_di(t.a)
            if k is None:
                if zona_di(t.a) is None:
                    stato["fuori"] = True
                prima = t
                continue
            if t.acceso:
                return _rifiuta(es, tr("Riga {0}: il laser acceso passa nella zona vietata {1}: il lavoro non parte. "
                                       "Sposta il disegno o la zona", t.riga + 1, guardia.nome(k)), t.riga, k, t.a)
            attesa = (t, prima, k, let.mm, stato["fuori"])
            prima = t
    if attesa is not None and decidi(attesa, None) is not None:
        return es
    es.homing = let.homing
    es.pos = let.pos
    es.ha_z = let.ha_z
    es.lettore = let
    if not rimpiazzi:
        es.righe = lines
        es.origine = range(len(lines))
        return es
    righe, origine = [], []
    for i, line in enumerate(lines):
        new = rimpiazzi.get(i)
        if new is None:
            righe.append(line)
            origine.append(i)
        else:
            righe.extend(new)
            origine.extend([i] * len(new))
    es.righe, es.origine = righe, origine
    return es


def una_riga(lettore, line, guardia, pos):
    """Una riga mandata da sola (frecce, «Vai a», Contorno, console) partendo da pos (coordinate macchina).
    -> (righe da mandare, None) oppure (None, rifiuto). Le frecce (jog relativi) verso una zona si fermano: non
    girano intorno, perché chi le preme vuole andare proprio lì."""
    tr = _tr()
    lettore.pos = (float(pos[0]), float(pos[1]))
    prima = dict(lettore.__dict__, offs=dict(lettore.offs))
    res, rif = _una_riga(lettore, line, guardia, tr)
    if rif is not None:
        lettore.__dict__.update(prima)  # la riga non parte: lo stato resta quello di prima
    return res, rif


def _una_riga(lettore, line, guardia, tr):
    try:
        tt = lettore.passo(line)
    except Ignoto as e:
        return None, {"msg": tr("«{0}» porta la testa dove non so: con una zona vietata non lo mando ({1})",
                                line.strip()[:40], str(e)), "riga": 0, "zona": None, "punto": lettore.pos}
    if not tt or not guardia:
        return [line], None
    for t in tt:
        k = guardia.taglia(t.a, t.b)
        if k is None and t.acceso:
            k = guardia.zona_di(t.a)
        if k is None:
            continue
        nome = guardia.nome(k)
        rif = {"riga": 0, "zona": k, "punto": t.a}
        if t.acceso:
            rif["msg"] = tr("Il laser acceso passerebbe nella zona vietata {0}: non lo mando", nome)
            return None, rif
        if guardia.zona_di(t.a) is not None:
            continue  # già dentro: uscire si può
        if guardia.zona_di(t.b) is not None:
            rif["msg"] = tr("Lì c'è la zona vietata {0}: la testa non ci va", nome)
            rif["punto"] = t.b
            return None, rif
        if t.jog and t.relativo:
            rif["msg"] = tr("Davanti alla testa c'è la zona vietata {0}: le frecce si fermano. Girale intorno",
                            nome)
            return None, rif
        if t.arco or len(tt) != 1:
            rif["msg"] = tr("L'arco attraversa la zona vietata {0}: non lo mando", nome)
            return None, rif
        strada = guardia.strada(t.a, t.b)
        if strada is None:
            rif["msg"] = tr("Non c'è una strada intorno alla zona vietata {0}: la testa non ci va", nome)
            return None, rif
        return riscrivi(line, t, strada, lettore.mm), None
    return [line], None


def converti(z, fn):
    """La zona portata in un altro sistema con fn(x, y) -> (x', y') affine fatta di rotazioni di 90°, specchi e
    traslazioni (piano come si vede ↔ telaio della macchina)."""
    z = dict(z)
    if z["forma"] == CERCHIO:
        z["x"], z["y"] = (float(v) for v in fn(z["x"], z["y"]))
        return z
    x0, y0, x1, y1 = riquadro(z)
    a, b = fn(x0, y0), fn(x1, y1)
    z["x"], z["y"] = min(a[0], b[0]) + 0.0, min(a[1], b[1]) + 0.0
    z["w"], z["h"] = abs(b[0] - a[0]) + 0.0, abs(b[1] - a[1]) + 0.0
    return z
