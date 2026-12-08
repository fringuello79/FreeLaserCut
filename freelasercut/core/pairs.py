# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Coppie di riquadri che si toccano, senza confrontarli tutti con tutti (0.23.14).

Nasce dal rapporto FLC-20261207-1521-73A8: le Forbici su un disegno vettorizzato (migliaia di curve) confrontavano
ogni segmento con ogni altro in Python, e la finestra restava ferma da 6 a 8 secondi a ogni passaggio del mouse.

Dato:   due elenchi di riquadri allineati agli assi, A (n × 4) e B (m × 4), ognuno come (x0, y0, x1, y1) in mm, con
        x0 <= x1 e y0 <= y1 (un punto è un riquadro senza area), e un margine m (di norma >= 0).
Esito:  tutte e sole le coppie (i, j) per cui
            A[i].x0 <= B[j].x1 + m  e  B[j].x0 <= A[i].x1 + m  e  A[i].y0 <= B[j].y1 + m  e  B[j].y0 <= A[i].y1 + m
        cioè lo stesso controllo di trim._overlap, ognuna una volta sola. L'ordine delle coppie non è garantito.
Metodo: griglia uniforme. Ogni riquadro (allargato di mezzo margine) finisce nelle celle che copre; una coppia si
        prova solo se i due riquadri hanno una cella in comune, e si tiene solo nella cella che contiene l'angolo in
        basso a sinistra della loro parte comune (così non esce due volte). I riquadri che coprono troppe celle (linee
        lunghe) si confrontano a parte con tutti gli altri, a blocchi. Il controllo finale è sempre quello esatto qui
        sopra: la griglia serve solo a scartare, non decide.
Limiti: valori non finiti (NaN, infinito) non sono ammessi: quei riquadri non toccano niente.
"""
import numpy as np

MAX_CELLS = 64  # un riquadro che copre più celle di così è «grande»: confronto diretto, a blocchi
BLOCK = 2_000_000  # confronti per blocco (memoria limitata anche con centinaia di migliaia di riquadri)


def _exact(A, B, ia, ib, m):
    a, b = A[ia], B[ib]
    ok = (a[:, 0] <= b[:, 2] + m) & (b[:, 0] <= a[:, 2] + m) & (a[:, 1] <= b[:, 3] + m) & (b[:, 1] <= a[:, 3] + m)
    return ia[ok], ib[ok]


def _brute(A, B, ia, ib, m):
    """Tutte le coppie fra i riquadri A[ia] e B[ib] (indici), a blocchi."""
    out_a, out_b = [], []
    if len(ia) == 0 or len(ib) == 0:
        return out_a, out_b
    step = max(1, BLOCK // len(ib))
    bx0, by0, bx1, by1 = (B[ib, k][None, :] for k in range(4))
    for s in range(0, len(ia), step):
        rows = ia[s:s + step]
        a = A[rows]
        ok = ((a[:, 0][:, None] <= bx1 + m) & (bx0 <= a[:, 2][:, None] + m)
              & (a[:, 1][:, None] <= by1 + m) & (by0 <= a[:, 3][:, None] + m))
        r, c = np.nonzero(ok)
        out_a.append(rows[r])
        out_b.append(ib[c])
    return out_a, out_b


def _ranges(lo, cnt):
    """Per ogni riga k gli interi lo[k], lo[k]+1, … (cnt[k] valori), tutti in fila; con loro, l'indice della riga."""
    tot = int(cnt.sum())
    if tot == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    row = np.repeat(np.arange(len(cnt)), cnt)
    start = np.cumsum(cnt) - cnt
    return row, np.arange(tot) - np.repeat(start, cnt) + np.repeat(lo, cnt)


def _cells(box, ids, x0, y0, c, nx, half):
    """Celle coperte dai riquadri (allargati di half). -> (indice del riquadro, numero della cella), una riga per
    cella coperta."""
    cx0 = np.floor((box[:, 0] - half - x0) / c).astype(np.int64)
    cx1 = np.floor((box[:, 2] + half - x0) / c).astype(np.int64)
    cy0 = np.floor((box[:, 1] - half - y0) / c).astype(np.int64)
    cy1 = np.floor((box[:, 3] + half - y0) / c).astype(np.int64)
    w, h = cx1 - cx0 + 1, cy1 - cy0 + 1
    row, k = _ranges(np.zeros(len(ids), np.int64), w * h)
    gx = cx0[row] + k % w[row]
    gy = cy0[row] + k // w[row]
    return ids[row], gy * nx + gx


def box_pairs(A, B, m=0.0):
    """Indici (ia, ib) di tutte le coppie di riquadri A[ia], B[ib] che si toccano entro il margine m."""
    A = np.asarray(A, float).reshape(-1, 4)
    B = np.asarray(B, float).reshape(-1, 4)
    e = np.zeros(0, np.int64)
    if len(A) == 0 or len(B) == 0:
        return e, e
    fa, fb = np.isfinite(A).all(1), np.isfinite(B).all(1)
    ida, idb = np.nonzero(fa)[0], np.nonzero(fb)[0]
    if len(ida) == 0 or len(idb) == 0:
        return e, e
    if len(ida) * len(idb) <= 4096:  # pochi: il confronto diretto costa meno della griglia
        oa, ob = _brute(A, B, ida, idb, m)
        return np.concatenate(oa), np.concatenate(ob)
    half = max(m, 0.0) / 2.0 + 1e-12  # con un margine negativo il controllo finale è più stretto: la griglia resta valida
    allb = np.vstack([A[ida], B[idb]])
    x0, y0 = allb[:, 0].min() - half, allb[:, 1].min() - half
    side = np.maximum(allb[:, 2] - allb[:, 0], allb[:, 3] - allb[:, 1]) + 2 * half
    span = max(allb[:, 2].max() - x0, allb[:, 3].max() - y0) + 2 * half
    # lato della cella: due volte il riquadro tipico, e mai così piccolo da fare più di ~4 milioni di celle per lato
    c = max(2.0 * float(np.median(side)), span / 2048.0, 1e-9)
    nx = int(np.floor(span / c)) + 3

    def cover(box):
        w = np.floor((box[:, 2] + half - x0) / c) - np.floor((box[:, 0] - half - x0) / c) + 1
        h = np.floor((box[:, 3] + half - y0) / c) - np.floor((box[:, 1] - half - y0) / c) + 1
        return w * h

    big_a, big_b = cover(A[ida]) > MAX_CELLS, cover(B[idb]) > MAX_CELLS
    sa, sb = ida[~big_a], idb[~big_b]
    out_a, out_b = [], []
    # i grandi di A con tutti i B; i piccoli di A con i grandi di B
    for xa, xb in ((ida[big_a], idb), (sa, idb[big_b])):
        pa, pb = _brute(A, B, xa, xb, m)
        out_a += pa
        out_b += pb
    if len(sa) and len(sb):
        ea, ca = _cells(A[sa], sa, x0, y0, c, nx, half)
        eb, cb = _cells(B[sb], sb, x0, y0, c, nx, half)
        order = np.argsort(cb, kind="stable")
        cb, eb = cb[order], eb[order]
        lo = np.searchsorted(cb, ca, "left")
        cnt = np.searchsorted(cb, ca, "right") - lo
        # a blocchi di circa BLOCK coppie da provare (una riga sola può superarlo: celle molto affollate)
        tot = np.cumsum(cnt)
        cuts = np.searchsorted(tot, np.arange(BLOCK, int(tot[-1]) + BLOCK, BLOCK), "left") + 1 if len(tot) else []
        s = 0
        for t in list(np.unique(np.minimum(cuts, len(ca)))) + [len(ca)]:
            t = int(t)
            if t <= s:
                continue
            row, k = _ranges(lo[s:t], cnt[s:t])
            sl = slice(s, t)
            s = t
            if len(row) == 0:
                continue
            ia, ib = ea[sl][row], eb[k]
            cell = ca[sl][row]
            # una volta sola: nella cella dell'angolo in basso a sinistra della parte comune (allargata come sopra)
            ix = np.maximum(A[ia, 0], B[ib, 0]) - half
            iy = np.maximum(A[ia, 1], B[ib, 1]) - half
            home = np.floor((iy - y0) / c).astype(np.int64) * nx + np.floor((ix - x0) / c).astype(np.int64)
            keep = home == cell
            ia, ib = _exact(A, B, ia[keep], ib[keep], m)
            out_a.append(ia)
            out_b.append(ib)
    if not out_a:
        return e, e
    return np.concatenate(out_a).astype(np.int64), np.concatenate(out_b).astype(np.int64)
