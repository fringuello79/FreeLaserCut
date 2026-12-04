# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.20.9 (universalcinema-boop, GitHub, 19/11/2026): cambiare la larghezza delle fessure degli incastri (per
esempio da 3 a 4 mm quando si passa a un compensato più spesso) senza ridisegnare il pezzo.

Che cos'è una fessura qui: un tratto dritto B lungo quanto la misura di adesso (entro la tolleranza), fra due pareti
A e C dritte, perpendicolari a B e opposte fra loro (una entra, l'altra esce), con lo spazio fra le pareti VUOTO, cioè
fuori dal materiale. Il materiale si decide con la regola pari-dispari su tutti i contorni chiusi della selezione:
così vale sia per una tacca sul bordo del pezzo sia per un foro rettangolare (anche se il foro è una forma a sé).
Una linguetta (sporgenza della stessa misura) ha lo spazio fra le pareti PIENO e non si tocca.

Come si allarga: le due pareti si spostano di metà della differenza ciascuna, lungo B, in versi opposti: il centro
della fessura resta dov'è, la profondità non cambia. Una fessura che, allargata, mangerebbe il tratto accanto (due
fessure troppo vicine, una parete che finirebbe oltre l'altra) non si cambia e si conta fra quelle saltate.

Tutto in mm sul piano; niente Qt nel calcolo.
"""
import bisect
import math

ANGLE_TOL = 0.02  # |coseno| ammesso fra pareti e fondo (circa 1,1°)
MIN_WALL = 0.05  # mm: una parete più corta non è una parete
MIN_LEFT = 0.05  # mm: quanto deve restare del tratto accanto dopo lo spostamento


def _clean(pts):
    """Toglie i punti doppi e quelli in mezzo a un tratto dritto (chiuso)."""
    out = []
    for p in pts:
        if not out or math.dist(p, out[-1]) > 1e-6:
            out.append((float(p[0]), float(p[1])))
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-6:
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            la, lb = math.dist(a, b), math.dist(b, c)
            if abs(cr) <= 1e-9 * max(la * lb, 1e-12) and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0:
                del out[i]
                changed = True
                break
    return out


def _inside(pt, poly):
    x, y = pt
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                ins = not ins
    return ins


class _Material(list):
    """0.22.1: i contorni chiusi con il loro rettangolo d'ingombro, così il pari-dispari salta quelli lontani (sui
    disegni con centinaia di contorni la finestra degli incastri ci metteva decine di secondi ad aprirsi)."""

    def __init__(self, polys):
        super().__init__(polys)
        self.boxes = [_bbox(p) for p in self]


def in_material(pt, all_polys):
    """Pari-dispari su tutti i contorni chiusi."""
    boxes = getattr(all_polys, "boxes", None)
    if boxes is None:
        return sum(_inside(pt, p) for p in all_polys) % 2 == 1
    x, y = pt
    return sum(_inside(pt, p) for p, b in zip(all_polys, boxes) if b[0] <= x <= b[2] and b[1] <= y <= b[3]) % 2 == 1


def _unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    return (dx / L, dy / L, L) if L > 0 else (0.0, 0.0, 0.0)


def find(poly, all_polys, width, tol):
    """Le fessure di un contorno chiuso già pulito. -> [(i, ux, uy)]: il fondo è il tratto poly[i] → poly[i+1],
    (ux, uy) il suo verso."""
    n = len(poly)
    out = []
    if n < 4:
        return out
    for i in range(n):
        p_prev, p0, p1, p_next = poly[i - 1], poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        ux, uy, Lb = _unit(p0, p1)
        if abs(Lb - width) > tol:
            continue
        ax, ay, La = _unit(p_prev, p0)  # parete che entra
        cx, cy, Lc = _unit(p1, p_next)  # parete che esce
        if La < MIN_WALL or Lc < MIN_WALL:
            continue
        if abs(ax * ux + ay * uy) > ANGLE_TOL or abs(cx * ux + cy * uy) > ANGLE_TOL:
            continue
        if ax * cx + ay * cy > -1 + ANGLE_TOL:  # le pareti devono andare in versi opposti
            continue
        depth = min(La, Lc) * 0.5
        mid = ((p0[0] + p1[0]) / 2 - ax * depth, (p0[1] + p1[1]) / 2 - ay * depth)
        if in_material(mid, all_polys):
            continue  # è una linguetta, non una fessura
        out.append((i, ux, uy))
    return out


BOCCA_RUMORE = 0.02  # mm: un punto che sporge nella fessura meno di così sta sulla parete (numeri arrotondati del file)


def _bocca(pts, n, group, moved, trial, ux, uy, d, old, a_in, c_in, a_out, c_out, lati=None):
    """0.23.11 (Schivo, 1/12/2026): la bocca della fessura, aggiunta a trial. Se oltre la parete il contorno prosegue
    vicino alla parete (parete spezzata in due tratti quasi dritti, leggera svasatura, raccordo fitto con un petalo
    tondo), quei punti restavano dov'erano: la fessura si allargava in fondo ma all'imbocco restava larga come prima e
    il pezzo nuovo non entrava. Allargando (d > 0) i punti di fila che stanno nella fascia che la parete nuova occupa
    (meno di d dentro il materiale dalla retta della parete vecchia) vanno sulla retta della parete nuova; quelli che
    sporgono nella fessura (un dentino che tiene il pezzo) si spostano di d come la parete. Stringendo (d < 0) si
    spostano di d i punti sulla retta della parete o dentro la fessura. Ci si ferma dove il contorno esce dalla
    fascia: lì la bocca è già larga almeno quanto la misura nuova. -> i punti aggiunti. Se lati è una lista, ci
    finisce per ogni lato (punti spostati in fila con la loro distanza dalla parete, primo punto fuori dalla fascia,
    verso, fondo) per _senza_gradino."""
    added = set()
    for k0, step, sgn, ref in ((a_out, -1, -1.0, pts[a_in]), (c_out, 1, 1.0, pts[c_in])):
        k = k0
        fila, fuori = [(k0, 0.0)], None
        for _ in range(n - len(group)):
            k = (k + step) % n
            if k in group or k in moved or k in trial:
                break
            off = sgn * ((pts[k][0] - ref[0]) * ux + (pts[k][1] - ref[1]) * uy)  # dentro il materiale: > 0
            if off <= -float(old) / 2:
                break
            if d > 0:
                if off >= d - 1e-9:
                    fuori = k
                    break
                sh = d if off < -BOCCA_RUMORE else d - off
            else:
                if off > 1e-3:
                    break
                sh = d
            trial[k] = [pts[k][0] + sgn * ux * sh, pts[k][1] + sgn * uy * sh]
            added.add(k)
            fila.append((k, off))
        if lati is not None:
            lati.append((fila, fuori, sgn, ref))
    return added


def _senza_gradino(q, P, fila, fuori, sgn, ref, ux, uy, d, a_in_pt):
    """0.23.11: la parete nuova finisce dove incontra il contorno di prima. I punti messi sulla parete nuova oltre
    quell'incrocio (il contorno, uscendo dalla fascia, torna verso il fondo, come l'arco di un petalo) vanno
    sull'incrocio: altrimenti la parete sporgerebbe e lascerebbe un gradino nel petalo. q, P: punti nuovi e di prima;
    fila: [(indice, distanza dalla parete)] in fila dalla parete verso l'imbocco; fuori: il primo punto fuori."""
    if d <= 0 or not fila or fuori is None:
        return
    j1, off1 = fila[-1]
    off2 = sgn * ((P[fuori][0] - ref[0]) * ux + (P[fuori][1] - ref[1]) * uy)
    if off2 <= off1:
        return
    t = (d - off1) / (off2 - off1)
    X = (P[j1][0] + (P[fuori][0] - P[j1][0]) * t, P[j1][1] + (P[fuori][1] - P[j1][1]) * t)
    wx, wy = -uy, ux  # verso l'imbocco lungo la parete: da dove sta il fondo
    if (P[fila[0][0]][0] - a_in_pt[0]) * wx + (P[fila[0][0]][1] - a_in_pt[1]) * wy < 0:
        wx, wy = -wx, -wy
    lim = (X[0] - ref[0]) * wx + (X[1] - ref[1]) * wy
    for jj, _o in fila:
        if (q[jj][0] - ref[0]) * wx + (q[jj][1] - ref[1]) * wy > lim + 1e-12:
            q[jj] = [X[0], X[1]]


def resize_poly(poly, all_polys, old, new, tol):
    """-> (punti nuovi, fessure cambiate, fessure saltate)."""
    pts = [list(p) for p in poly]
    n = len(pts)
    d = (float(new) - float(old)) / 2.0
    moved = set()
    groups = []
    done = skipped = 0
    for i, ux, uy in find(poly, all_polys, old, tol):
        a_out, a_in, c_in, c_out = (i - 1) % n, i, (i + 1) % n, (i + 2) % n
        group = {a_out, a_in, c_in, c_out}
        if group in groups:
            continue  # il lato opposto della stessa fessura (foro rettangolare): è già fatta
        if group & moved:
            skipped += 1
            continue
        trial = {k: list(pts[k]) for k in group}
        for k in (a_out, a_in):
            trial[k] = [pts[k][0] - ux * d, pts[k][1] - uy * d]
        for k in (c_in, c_out):
            trial[k] = [pts[k][0] + ux * d, pts[k][1] + uy * d]
        lati = []
        bocca = _bocca(pts, n, group, moved, trial, ux, uy, d, old, a_in, c_in, a_out, c_out, lati)
        ok = math.dist(trial[a_in], trial[c_in]) > MIN_LEFT
        # i tratti accanto alle pareti (fuori dalla fessura) non devono sparire né rovesciarsi. 0.23.11: con la
        # bocca spostata, il tratto da guardare è quello dopo l'ultimo punto spostato
        for k_wall, step in ((a_out, -1), (c_out, 1)):
            while (k_wall + step) % n in bocca:
                k_wall = (k_wall + step) % n
            k_nb = (k_wall + step) % n
            if k_nb in group or k_nb in trial:
                continue
            ox, oy = pts[k_wall][0] - pts[k_nb][0], pts[k_wall][1] - pts[k_nb][1]
            nx, ny = trial[k_wall][0] - pts[k_nb][0], trial[k_wall][1] - pts[k_nb][1]
            corto = 1e-6 if bocca else MIN_LEFT
            if math.hypot(nx, ny) < corto or ox * nx + oy * ny <= 0:
                ok = False
        # i punti della bocca, fra loro, non si rovesciano
        for k in bocca:
            for j in ((k - 1) % n, (k + 1) % n):
                if j in trial:
                    o = (pts[k][0] - pts[j][0], pts[k][1] - pts[j][1])
                    m = (trial[k][0] - trial[j][0], trial[k][1] - trial[j][1])
                    if o[0] * m[0] + o[1] * m[1] <= 0 or math.hypot(*m) < 1e-6:
                        ok = False
        if not ok:
            skipped += 1
            continue
        prima = {k: tuple(pts[k]) for k in trial}
        for k, v in trial.items():
            pts[k] = v
        for fila, fuori, sgn, ref in lati:
            P0 = {**prima, fuori: tuple(pts[fuori])} if fuori is not None else prima
            _senza_gradino(pts, P0, fila, fuori, sgn, ref, ux, uy, d, prima[a_in])
        moved |= set(trial)
        groups.append(group)
        done += 1
    return [tuple(p) for p in pts], done, skipped


def resize(polys_by_shape, old, new, tol=0.1):
    """polys_by_shape: [[(punti, chiuso), …] per ogni forma]. -> (stessa struttura con i punti nuovi, cambiate,
    saltate, [indici delle forme cambiate]). ValueError se le misure non vanno."""
    old, new, tol = float(old), float(new), float(tol)
    if not (old > 0 and new > 0 and math.isfinite(old) and math.isfinite(new)):
        raise ValueError("misure")
    if not (0 <= tol < old / 2):
        raise ValueError("tolleranza")
    cleaned = [[(_clean(pts) if closed else [tuple(p) for p in pts], closed) for pts, closed in shape]
               for shape in polys_by_shape]
    material = [pts for shape in cleaned for pts, closed in shape if closed and len(pts) >= 3]
    out, total, skip, changed = [], 0, 0, []
    for si, shape in enumerate(cleaned):
        res, here = [], 0
        for pts, closed in shape:
            if closed and len(pts) >= 4:
                q, k, s = resize_poly(pts, material, old, new, tol)
                here += k
                skip += s
                res.append((q, True))
            else:
                res.append((pts, closed))
        out.append(res)
        total += here
        if here:
            changed.append(si)
    return out, total, skip, changed


def count(polys_by_shape, width, tol=0.1):
    """Quante fessure di quella misura ci sono."""
    cleaned = [[(_clean(pts), True) for pts, closed in shape if closed] for shape in polys_by_shape]
    material = [pts for shape in cleaned for pts, _ in shape if len(pts) >= 3]
    return sum(len(find(pts, material, float(width), float(tol))) for shape in cleaned for pts, _ in shape)


# ======================================================================= spessore del materiale (0.22.0)
# Stefano Modena ed Evoluzione2 (21/11/2026): passando da un compensato a un altro di spessore diverso non basta
# allargare le fessure. Lo spessore del materiale compare in tre modi:
#   - FESSURE e FORI: larghi quanto lo spessore (o poco meno, per farli entrare stretti) → si allargano al centro;
#   - TACCHE sul bordo (scatole a dita, incastri sul bordo): profonde quanto lo spessore → si scavano di più;
#   - LINGUETTE: lunghe quanto lo spessore → si allungano.
# Il gioco del disegno resta: un foro da 3,9 per un compensato da 4 diventa da 4,9 per uno da 5.
# Tacche e linguette contano solo se stanno su un bordo dritto (prima e dopo, il contorno continua sulla stessa riga):
# così il lato lungo di un foro rettangolare non viene preso per una tacca. Prima si scavano le tacche, poi si
# allungano le linguette che non si sono già allungate da sole: in un bordo a dita le punte restano dove sono e le
# misure esterne della scatola non cambiano.

EDGE_TOL = 0.02  # |seno| ammesso fra i tratti del bordo e il fondo della tacca
MAX_TAB = 12.0  # 0.23.1: tacche e linguette larghe al massimo 12 volte lo spessore (oltre è un lato del pezzo)


def _same_line(a, b, u, tol):
    """I tratti a=(p, q) e b=(p, q) vanno nel verso u e stanno sulla stessa retta (entro tol mm)."""
    ux, uy = u
    for p, q in (a, b):
        vx, vy, L = _unit(p, q)
        if L < MIN_WALL or vx * ux + vy * uy < 1 - EDGE_TOL:
            return False
    # distanza del secondo tratto dalla retta del primo
    nx, ny = -uy, ux
    return abs((b[0][0] - a[0][0]) * nx + (b[0][1] - a[0][1]) * ny) <= max(tol, 0.05)


def features(poly, all_polys, thick, tol):
    """Le parti di un contorno chiuso già pulito legate allo spessore thick. -> [(tipo, i, ux, uy, ax, ay, misura)]
    con tipo «fessura» (fondo lungo circa thick, spazio vuoto), «tacca» (pareti lunghe circa thick, vuoto, su un bordo
    dritto) o «linguetta» (pareti lunghe circa thick, pieno, su un bordo dritto). i = indice del fondo (o della punta)
    poly[i] → poly[i+1]; (ux, uy) il suo verso, (ax, ay) il verso della parete che entra."""
    n = len(poly)
    out = []
    if n < 4:
        return out
    for i in range(n):
        p_prev, p0, p1, p_next = poly[i - 1], poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        ux, uy, Lb = _unit(p0, p1)
        ax, ay, La = _unit(p_prev, p0)
        cx, cy, Lc = _unit(p1, p_next)
        if Lb < MIN_WALL or La < MIN_WALL or Lc < MIN_WALL:
            continue
        if abs(ax * ux + ay * uy) > ANGLE_TOL or abs(cx * ux + cy * uy) > ANGLE_TOL:
            continue
        if ax * cx + ay * cy > -1 + ANGLE_TOL:
            continue
        depth = min(La, Lc) * 0.5
        mid = ((p0[0] + p1[0]) / 2 - ax * depth, (p0[1] + p1[1]) / 2 - ay * depth)
        full = in_material(mid, all_polys)
        if not full and abs(Lb - thick) <= tol:
            out.append(("fessura", i, ux, uy, ax, ay, Lb))
            continue
        if abs(La - thick) > tol or abs(Lc - thick) > tol:
            continue
        if Lb > MAX_TAB * thick:  # 0.23.1: un lato lungo 30 volte lo spessore non è una linguetta (striscia di Boxes.py)
            continue
        edge_in = (poly[i - 2], p_prev)
        edge_out = (p_next, poly[(i + 3) % n])
        if not _same_line(edge_in, edge_out, (ux, uy), tol):
            continue
        out.append(("linguetta" if full else "tacca", i, ux, uy, ax, ay, (La + Lc) / 2))
    return out


# 0.23.1 (Stefano Modena, 25/11/2026, file «Console2» di Boxes.py con bruciatura 0,1): gli angoli non sono punti ma
# curvette da 0,1 mm, e negli angoli interni ci sono piccoli occhielli (perché le dita entrino fino in fondo). Spezzate,
# sono tanti tratti minuscoli: il bordo accanto a una tacca non risultava dritto e tacche e linguette non si trovavano
# (0 su tutto il file); scrivendo 6 a mano cambiavano solo le larghezze. Ora il calcolo guarda una copia semplificata
# del contorno, con al posto di ogni gruppetto di tratti minuscoli fra due tratti lunghi l'angolo vero (dove si
# incontrano i due tratti lunghi). Il pezzo che esce è quello di prima, spostato: ogni curvetta e ogni occhiello segue il
# suo angolo, i punti lungo un lato seguono il lato.
SHORT = 0.35  # mm: tratto minuscolo
STRAIGHT = 0.005  # mm: un punto così vicino alla retta dei due accanto sta sul lato
RUN_MAX = 0.6  # mm: un gruppetto più grande di così (un raccordo vero, un cerchio) non è un angolo e resta com'è


def _simplify(pts):
    """Contorno chiuso -> (punti originali senza doppi, angoli semplificati, legame). legame[j] per ogni punto originale:
    ("v", k, dx, dy) = segue l'angolo k; ("e", k, t, dx, dy) = sta sul lato k → k+1 alla frazione t."""
    P = []
    for p in pts:
        if not P or math.dist(p, P[-1]) > 1e-6:
            P.append((float(p[0]), float(p[1])))
    if len(P) > 1 and math.dist(P[0], P[-1]) <= 1e-6:
        P.pop()
    n = len(P)
    if n < 4:
        return P, list(P), [("v", j, 0.0, 0.0) for j in range(n)]
    seg = [math.dist(P[j], P[(j + 1) % n]) for j in range(n)]
    longs = [j for j in range(n) if seg[j] >= SHORT]
    # gruppi di punti consecutivi: ogni gruppo diventa un angolo. Si parte dalla fine di un tratto lungo, così nessun
    # gruppetto passa dall'ultimo punto al primo.
    start = (longs[-1] + 1) % n if longs else 0
    order = [(start + k) % n for k in range(n)]
    groups = [[order[0]]]
    for k in range(1, n):
        j = order[k]
        if longs and seg[order[k - 1]] < SHORT:
            groups[-1].append(j)  # il tratto che arriva qui è minuscolo: stesso gruppetto
        else:
            groups.append([j])
    verts = []
    for g in groups:
        if len(g) == 1:
            verts.append([P[g[0]], g])
            continue
        first, last = P[g[0]], P[g[-1]]
        xs, ys = [P[j][0] for j in g], [P[j][1] for j in g]
        if math.hypot(max(xs) - min(xs), max(ys) - min(ys)) > RUN_MAX:
            verts += [[P[j], [j]] for j in g]  # troppo grande: non è un angolo
            continue
        a, b = P[(g[0] - 1) % n], P[(g[-1] + 1) % n]
        ux, uy, _l1 = _unit(a, first)
        vx, vy, _l2 = _unit(last, b)
        den = ux * vy - uy * vx
        c = ((first[0] + last[0]) / 2, (first[1] + last[1]) / 2)
        if abs(den) >= 0.2:
            t = ((last[0] - first[0]) * vy - (last[1] - first[1]) * vx) / den
            x = (first[0] + ux * t, first[1] + uy * t)
            if math.dist(x, first) <= RUN_MAX and math.dist(x, last) <= RUN_MAX:
                c = x
        verts.append([c, g])
    # punti in mezzo a un lato dritto (entro 0,005 mm: i numeri arrotondati di un SVG ruotato non stanno mai proprio
    # sulla retta): tolti, i loro punti originali seguono il lato
    alive = [True] * len(verts)
    changed = True
    while changed and sum(alive) > 3:
        changed = False
        idx = [k for k in range(len(verts)) if alive[k]]
        for m, k in enumerate(idx):
            a, b, c = verts[idx[m - 1]][0], verts[k][0], verts[idx[(m + 1) % len(idx)]][0]
            cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            lac = math.dist(a, c)
            # solo fra due tratti lunghi: le curve spezzate fitte restano come sono
            if min(math.dist(a, b), math.dist(b, c)) >= SHORT and abs(cr) <= STRAIGHT * max(lac, 1e-12) and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0:
                alive[k] = False
                changed = True
                break
    pos = {}  # indice in verts -> indice nell'elenco semplificato
    S = []
    for k in range(len(verts)):
        if alive[k]:
            pos[k] = len(S)
            S.append(verts[k][0])
    link = [None] * n
    nv = len(verts)
    for k in range(nv):
        if alive[k]:
            sx, sy = verts[k][0]
            for j in verts[k][1]:
                link[j] = ("v", pos[k], P[j][0] - sx, P[j][1] - sy)
            continue
        k0 = next(pos[(k - d) % nv] for d in range(1, nv) if alive[(k - d) % nv])
        k1 = (k0 + 1) % len(S)
        a, b = S[k0], S[k1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy or 1.0
        for j in verts[k][1]:
            t = ((P[j][0] - a[0]) * dx + (P[j][1] - a[1]) * dy) / L2
            link[j] = ("e", k0, t, P[j][0] - (a[0] + dx * t), P[j][1] - (a[1] + dy * t))
    return P, S, link


def _rebuild(link, S2):
    """I punti originali spostati come gli angoli semplificati (S2 = angoli dopo il cambio)."""
    out = []
    m = len(S2)
    for e in link:
        if e[0] == "v":
            x, y = S2[e[1]]
            out.append((x + e[2], y + e[3]))
        else:
            a, b = S2[e[1]], S2[(e[1] + 1) % m]
            t = e[2]
            out.append((a[0] + (b[0] - a[0]) * t + e[3], a[1] + (b[1] - a[1]) * t + e[4]))
    return out


def _cleaned(polys_by_shape, links=None):
    """Contorni chiusi semplificati (0.23.1) per il calcolo; se links è una lista, ci finisce per ogni contorno chiuso
    (forma, indice) -> (punti originali, legame)."""
    cleaned = []
    for si, shape in enumerate(polys_by_shape):
        row = []
        for ci, (pts, closed) in enumerate(shape):
            if closed:
                P, S, link = _simplify(pts)
                if links is not None:
                    links[(si, ci)] = (P, link)
                row.append((S, closed))
            else:
                row.append(([tuple(p) for p in pts], closed))
        cleaned.append(row)
    material = _Material(pts for shape in cleaned for pts, closed in shape if closed and len(pts) >= 3)
    return cleaned, material


def detect(polys_by_shape, lo=0.8, hi=12.0, tol=0.3, progress=None):
    """Lo spessore per cui è disegnato il pezzo. -> [(spessore, {"fessura": n, "tacca": n, "linguetta": n})], il più
    probabile per primo. Lo spessore vero si legge da tacche e linguette (sono lunghe quanto il materiale); le
    fessure contano anche se un po' più strette."""
    cleaned, material = _cleaned(polys_by_shape)
    n_shapes = max(len(cleaned), 1)
    found = []  # (tipo, misura)
    for s_i, shape in enumerate(cleaned):
        if progress is not None:  # 0.22.1: metà del lavoro è la misura, l'altra metà il conto per gli spessori trovati
            progress(0.5 * s_i / n_shapes)
        for pts, closed in shape:
            if not closed or len(pts) < 4:
                continue
            n = len(pts)
            for i in range(n):
                p_prev, p0, p1, p_next = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
                ux, uy, Lb = _unit(p0, p1)
                ax, ay, La = _unit(p_prev, p0)
                cx, cy, Lc = _unit(p1, p_next)
                if min(Lb, La, Lc) < MIN_WALL or abs(ax * ux + ay * uy) > ANGLE_TOL \
                        or abs(cx * ux + cy * uy) > ANGLE_TOL or ax * cx + ay * cy > -1 + ANGLE_TOL:
                    continue
                if abs(La - Lc) <= tol and lo <= La <= hi and Lb <= MAX_TAB * La and _same_line((pts[i - 2], p_prev),
                                                                          (p_next, pts[(i + 3) % n]), (ux, uy), tol):
                    found.append(("bordo", (La + Lc) / 2))
                elif lo <= Lb <= hi:
                    depth = min(La, Lc) * 0.5
                    mid = ((p0[0] + p1[0]) / 2 - ax * depth, (p0[1] + p1[1]) / 2 - ay * depth)
                    if not in_material(mid, material) and min(La, Lc) > Lb:
                        found.append(("fessura", Lb))
    # gruppi di misure vicine, prima quelle del bordo (lo spessore vero)
    edge_vals = sorted(v for k, v in found if k == "bordo")
    vals = edge_vals or sorted(v for k, v in found)
    least = 1 if edge_vals else 2  # una linguetta basta a dire lo spessore; una fessura da sola no
    groups = []
    for v in vals:
        if groups and v - groups[-1][-1] <= tol / 2:
            groups[-1].append(v)
        else:
            groups.append([v])
    groups.sort(key=len, reverse=True)
    out = []
    top = groups[:3]
    for g_i, g in enumerate(top):
        t = round(sorted(g)[len(g) // 2], 2)
        if len(g) < least:
            continue
        cnt = {"fessura": 0, "tacca": 0, "linguetta": 0}
        for s_i, shape in enumerate(cleaned):
            if progress is not None:
                progress(0.5 + 0.5 * (g_i + s_i / n_shapes) / len(top))
            for pts, closed in shape:
                if closed and len(pts) >= 4:
                    _q, d, sk = change_poly(pts, material, t, t + 0.01, tol)
                    for k, v in d.items():
                        cnt[k] += v
                    for k, _p in sk:
                        cnt[k] += 1
        if sum(cnt.values()):
            out.append((t, cnt))
    if progress is not None:
        progress(1.0)
    return out


def _slide_base(pts, start, step, ax, ay, delta, moved):
    """Sposta di -a·delta il tratto dritto che parte da pts[start] e va (passo step) fino all'angolo del pezzo.
    -> {indice: punto nuovo} o None se non si può (angolo già spostato, lato parallelo alla base…)."""
    n = len(pts)
    idx, k = [start], start
    while True:
        k2 = (k + step) % n
        dx, dy, L = _unit(pts[k], pts[k2])
        if L > 0 and abs(dx * ax + dy * ay) <= ANGLE_TOL:  # ancora sulla linea della base
            idx.append(k2)
            k = k2
            if len(idx) > n - 3:
                return None
            continue
        break
    # l'angolo può essere già stato spostato dal bordo accanto (due bordi a dita che si incontrano): il lato
    # passa allora per i punti nuovi, e l'angolo finale è l'incrocio delle due basi spostate
    if len(idx) < 2 or any(j in moved for j in idx[:-1]):
        return None
    corner, side = idx[-1], (idx[-1] + step) % n
    bx, by, _Lb = _unit(pts[idx[0]], pts[idx[1]])
    sx, sy, Ls = _unit(pts[side], pts[corner])
    den = bx * sy - by * sx
    if Ls < MIN_WALL or abs(den) < 0.2:  # lato quasi parallelo alla base: l'angolo non si trova bene
        return None
    trial = {j: [pts[j][0] - ax * delta, pts[j][1] - ay * delta] for j in idx[:-1]}
    # intersezione della base spostata (punto q, verso b) con il lato (punto pts[side], verso s)
    q = trial[idx[0]]
    t = ((pts[side][0] - q[0]) * sy - (pts[side][1] - q[1]) * sx) / den
    c = [q[0] + bx * t, q[1] + by * t]
    # l'angolo nuovo deve restare sul lato, dalla parte giusta
    if (c[0] - pts[side][0]) * sx + (c[1] - pts[side][1]) * sy < MIN_LEFT:
        return None
    trial[corner] = c
    return trial


def change_poly(poly, all_polys, old, new, tol, bocche=None):
    """-> (punti nuovi, {tipo: cambiate}, [(tipo, punto) saltate]). 0.23.11: se bocche è una lista, per ogni fessura
    cambiata ci finisce (a_out, c_out, ux, uy, fondo lato a, fondo lato c, d) per rifare la bocca sul contorno vero."""
    pts = [list(p) for p in poly]
    n = len(pts)
    delta = float(new) - float(old)
    feats = features(poly, all_polys, old, tol)
    done = {"fessura": 0, "tacca": 0, "linguetta": 0}
    skipped = []
    moved = set()
    groups = []

    def walls_ok(trial, idx, bocca=()):
        # nessun tratto del contorno deve sparire o rovesciarsi. 0.23.11: i punti della bocca messi sulla parete
        # nuova possono finire vicinissimi fra loro (un arco fitto che parte dalla parete): basta che non si rovescino
        for k in idx:
            for j in ((k - 1) % n, (k + 1) % n):
                if j in idx:
                    a, b = (trial[k], trial[j])
                else:
                    a, b = (trial[k], pts[j])
                o = (pts[k][0] - pts[j][0], pts[k][1] - pts[j][1])
                m = (a[0] - b[0], a[1] - b[1])
                corto = 1e-6 if (k in bocca or j in bocca) else MIN_LEFT
                if math.hypot(*m) < corto or o[0] * m[0] + o[1] * m[1] <= 0:
                    return False
        return True

    # 1) fessure e fori: si allargano al centro (come resize_poly)
    for kind, i, ux, uy, ax, ay, _m in feats:
        if kind != "fessura":
            continue
        a_out, a_in, c_in, c_out = (i - 1) % n, i, (i + 1) % n, (i + 2) % n
        group = {a_out, a_in, c_in, c_out}
        if group in groups:
            continue
        mid = ((pts[a_in][0] + pts[c_in][0]) / 2, (pts[a_in][1] + pts[c_in][1]) / 2)
        if group & moved:
            skipped.append((kind, mid))
            continue
        d = delta / 2
        trial = {k: list(pts[k]) for k in group}
        for k in (a_out, a_in):
            trial[k] = [pts[k][0] - ux * d, pts[k][1] - uy * d]
        for k in (c_in, c_out):
            trial[k] = [pts[k][0] + ux * d, pts[k][1] + uy * d]
        _bocca(pts, n, group, moved, trial, ux, uy, d, old, a_in, c_in, a_out, c_out)
        bocca = set(trial) - group
        base_group, group = group, set(trial)
        if not walls_ok(trial, group, bocca | {a_out, c_out} if bocca else ()):
            skipped.append((kind, mid))
            continue
        if bocche is not None:
            bocche.append((a_out, c_out, ux, uy, tuple(pts[a_in]), tuple(pts[c_in]), d))
        for k, v in trial.items():
            pts[k] = v
        moved |= group
        groups.append(base_group)
        done[kind] += 1
    # 2) tacche: il fondo scende lungo le pareti
    for kind, i, ux, uy, ax, ay, _m in feats:
        if kind != "tacca":
            continue
        a_in, c_in = i, (i + 1) % n
        mid = ((pts[a_in][0] + pts[c_in][0]) / 2, (pts[a_in][1] + pts[c_in][1]) / 2)
        if a_in in moved or c_in in moved:
            skipped.append((kind, mid))
            continue
        trial = {a_in: [pts[a_in][0] + ax * delta, pts[a_in][1] + ay * delta],
                 c_in: [pts[c_in][0] + ax * delta, pts[c_in][1] + ay * delta]}
        if not walls_ok(trial, {a_in, c_in}):
            skipped.append((kind, mid))
            continue
        for k, v in trial.items():
            pts[k] = v
        moved |= {a_in, c_in}
        done[kind] += 1
    # 3) linguette. In un bordo a dita la linea delle punte resta dov'è (le misure esterne non cambiano) e scende
    # solo la linea dei fondi: una linguetta fra due tacche già scavate è già lunga giusta; una linguetta in fondo
    # alla fila (tacca da un lato, angolo del pezzo dall'altro) si allunga facendo scendere anche il tratto fino
    # all'angolo. Una linguetta da sola (incastro a tenone in un foro) si allunga spostando la punta.
    for kind, i, ux, uy, ax, ay, _m in feats:
        if kind != "linguetta":
            continue
        b_left, t_left, t_right, b_right = (i - 1) % n, i, (i + 1) % n, (i + 2) % n
        mid = ((pts[t_left][0] + pts[t_right][0]) / 2, (pts[t_left][1] + pts[t_right][1]) / 2)
        if t_left in moved or t_right in moved:
            skipped.append((kind, mid))
            continue
        lm, rm = b_left in moved, b_right in moved
        if lm and rm:
            done[kind] += 1  # già allungata dalle tacche accanto
            continue
        if not lm and not rm:
            trial = {t_left: [pts[t_left][0] + ax * delta, pts[t_left][1] + ay * delta],
                     t_right: [pts[t_right][0] + ax * delta, pts[t_right][1] + ay * delta]}
        else:
            # il tratto di base dal lato senza tacca scende fino all'angolo del pezzo; l'angolo nuovo è dove la
            # base spostata incontra il lato dopo l'angolo (anche se il lato è obliquo, come un tetto)
            trial = _slide_base(pts, b_right if lm else b_left, 1 if lm else -1, ax, ay, delta, moved)
            if trial is None:
                skipped.append((kind, mid))
                continue
        if not walls_ok(trial, set(trial)):
            skipped.append((kind, mid))
            continue
        for k, v in trial.items():
            pts[k] = v
        moved |= set(trial)
        done[kind] += 1
    return [tuple(p) for p in pts], done, skipped


def _bocca_vera(q, P, link, mouths, old):
    """0.23.11 (Schivo, file vero): la bocca rifatta sul contorno vero. Il calcolo lavora su una copia semplificata, dove
    i gruppetti di tratti minuscoli diventano un punto solo; ricostruendo, i punti di un gruppetto seguivano il punto
    unico: restavano dentro la fessura di qualche decimo (imbocco a 3,83 invece di 4) o, all'angolo fra parete e petalo,
    lasciavano un dentino nel petalo. Qui la regola di _bocca punto per punto sul contorno vero, partendo dal primo punto
    del gruppetto della parete: un punto che stava nella fascia della parete nuova va sulla parete nuova (o si sposta di
    d se sporgeva nella fessura), un punto del gruppetto fuori dalla fascia resta dov'era, e ci si ferma al primo punto
    dopo il gruppetto fuori dalla fascia. Infine la parete nuova finisce dove incontra il contorno di prima: i punti
    messi sulla parete oltre quell'incrocio vanno sull'incrocio, così non resta un gradino nel petalo."""
    n = len(P)
    q = [list(p) for p in q]
    for a_out, c_out, ux, uy, ref_a, ref_c, d in mouths:
        for vk, step, sgn, ref in ((a_out, -1, -1.0, ref_a), (c_out, 1, 1.0, ref_c)):
            idx = {j for j in range(n) if link[j][0] == "v" and link[j][1] == vk}
            if not idx or len(idx) == n:
                continue
            j = next(iter(idx))
            for _ in range(n):  # il primo punto del gruppetto, dalla parte del fondo
                j2 = (j - step) % n
                if j2 not in idx:
                    break
                j = j2
            dentro, fuori = [], None
            for _ in range(n):
                off = sgn * ((P[j][0] - ref[0]) * ux + (P[j][1] - ref[1]) * uy)
                if off <= -float(old) / 2 or (d > 0 and off >= d - 1e-9) or (d <= 0 and off > 1e-3):
                    if j in idx:
                        q[j] = list(P[j])  # del gruppetto ma fuori dalla fascia: resta dov'era
                    else:
                        fuori = j
                        break
                else:
                    sh = d if (d <= 0 or off < -BOCCA_RUMORE) else d - off
                    q[j] = [P[j][0] + sgn * ux * sh, P[j][1] + sgn * uy * sh]
                    dentro.append((j, off))
                j = (j + step) % n
            _senza_gradino(q, P, dentro, fuori, sgn, ref, ux, uy, d, ref)
    return [tuple(p) for p in q]


def change_thickness(polys_by_shape, old, new, tol=0.3):
    """Adatta fessure, tacche e linguette dallo spessore old allo spessore new. polys_by_shape come in resize().
    -> (stessa struttura con i punti nuovi, {tipo: cambiate}, [(tipo, punto) saltate], [indici delle forme
    cambiate]). ValueError se le misure non vanno."""
    old, new, tol = float(old), float(new), float(tol)
    if not (old > 0 and new > 0 and math.isfinite(old) and math.isfinite(new)):
        raise ValueError("misure")
    if not (0 <= tol < old / 2):
        raise ValueError("tolleranza")
    links = {}
    cleaned, material = _cleaned(polys_by_shape, links)
    # ogni contorno per conto suo, poi un controllo fra contorni: un contorno cambiato che ne tocca un altro (due fori
    # troppo vicini, un foro che arriva al bordo) torna com'era e i suoi incastri si contano fra quelli saltati
    items = []  # (forma, indice, punti di prima, punti nuovi, {tipo: n}, saltate)
    for si, shape in enumerate(cleaned):
        for ci, (pts, closed) in enumerate(shape):
            if closed and len(pts) >= 4:
                mouths = []
                q, d, s = change_poly(pts, material, old, new, tol, mouths)
                items.append([si, ci, pts, q, d, s, closed, mouths])
            else:
                items.append([si, ci, pts, pts, {}, [], closed, []])
    boxes = [_bbox(it[3]) for it in items]
    order = sorted(range(len(items)), key=lambda k: boxes[k][0])  # per x minima: si scorre solo chi può toccarsi
    xs = [boxes[k][0] for k in order]

    def near(a_i):
        b = boxes[a_i]
        for k in order[:bisect.bisect_right(xs, b[2])]:
            if k != a_i and boxes[k][2] >= b[0] and _boxes_meet(b, boxes[k]):
                yield k

    def revert(a_i):
        it = items[a_i]
        q0 = it[2]
        n = len(q0)
        lost = []
        for k, v in it[4].items():
            lost += [(k, (sum(p[0] for p in q0) / n, sum(p[1] for p in q0) / n))] * v
        it[3], it[4], it[5], it[7] = q0, {}, it[5] + lost, []
        old_box = boxes[a_i]
        boxes[a_i] = _bbox(q0)
        return old_box

    todo = [k for k, it in enumerate(items) if sum(it[4].values())]
    while todo:
        reverted = []
        for a_i in todo:
            it = items[a_i]
            if not sum(it[4].values()):
                continue
            if any(_cross(it[3], it[6], items[k][3], items[k][6]) for k in near(a_i)):
                reverted.append((a_i, revert(a_i)))
        # un contorno tornato com'era può toccare un vicino ancora cambiato: si ricontrollano solo quelli
        todo = []
        for a_i, old_box in reverted:
            area = (min(old_box[0], boxes[a_i][0]), min(old_box[1], boxes[a_i][1]),
                    max(old_box[2], boxes[a_i][2]), max(old_box[3], boxes[a_i][3]))
            todo += [k for k, it in enumerate(items) if k != a_i and sum(it[4].values()) and k not in todo
                     and _boxes_meet(area, boxes[k])]
        if reverted:
            xs_order = sorted(range(len(items)), key=lambda k: boxes[k][0])
            order[:] = xs_order
            xs[:] = [boxes[k][0] for k in order]
    out = [[None] * len(shape) for shape in cleaned]
    total = {"fessura": 0, "tacca": 0, "linguetta": 0}
    skipped, changed = [], []
    for si, ci, _p0, q, d, s, closed, mouths in items:
        if (si, ci) in links:  # 0.23.1: il contorno vero (curvette, occhielli) spostato come quello semplificato
            P, link = links[(si, ci)]
            q = _rebuild(link, q) if sum(d.values()) else P
            if mouths:
                q = _bocca_vera(q, P, link, mouths, old)
        out[si][ci] = (q, closed)
        for k, v in d.items():
            total[k] += v
        skipped += s
        if sum(d.values()) and si not in changed:
            changed.append(si)
    return out, total, skipped, sorted(changed)


def _bbox(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys)) if pts else (0, 0, -1, -1)


def _boxes_meet(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _cross(p, p_closed, q, q_closed):
    """I due contorni si toccano o si incrociano?"""
    def segs(pts, closed):
        n = len(pts)
        return [(pts[i], pts[(i + 1) % n]) for i in range(n if closed else n - 1)]

    pb, qbox = _bbox(p), _bbox(q)
    if not _boxes_meet(pb, qbox):
        return False
    # 0.22.1: solo i lati che stanno nella zona in comune dei due ingombri
    zone = (max(pb[0], qbox[0]), max(pb[1], qbox[1]), min(pb[2], qbox[2]), min(pb[3], qbox[3]))
    sq, qb = [], []
    for a, b in segs(q, q_closed):
        cb = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        if _boxes_meet(cb, zone):
            sq.append((a, b))
            qb.append(cb)
    if not sq:
        return False
    for a, b in segs(p, p_closed):
        ab = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        if not _boxes_meet(ab, zone):
            continue
        for (c, d), cb in zip(sq, qb):
            if _boxes_meet(ab, cb) and _seg_meet(a, b, c, d):
                return True
    return False


def _seg_meet(a, b, c, d):
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if o1 != o2 and o3 != o4:
        return True

    def on(p, q, r):
        return min(p[0], q[0]) - 1e-12 <= r[0] <= max(p[0], q[0]) + 1e-12 and \
            min(p[1], q[1]) - 1e-12 <= r[1] <= max(p[1], q[1]) + 1e-12

    return (o1 == 0 and on(a, b, c)) or (o2 == 0 and on(a, b, d)) or (o3 == 0 and on(c, d, a)) or \
        (o4 == 0 and on(c, d, b))
