# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione, seconda strada (0.23.19): ritrovare il disegno dalle righe che si vedono, quando il confronto
diretto fra le due foto non basta (luce diversa fra prima e dopo, bianco pieno, calibrazione di partenza molto lontana).

1. segni_locali: ogni punto si confronta con il fondo che ha attorno, non con un livello di grigio assoluto. Una riga
   incisa è più scura del legno che le sta vicino con qualunque esposizione; ciò che c'era già nella foto di prima si toglie.
2. aggancia: il disegno si cerca su quelle righe con scale diverse in X e in Y, rotazione e spostamento ampi (una
   calibrazione a mano può sbagliare del 25 %). Conta quanto disegno trova una riga e quante righe il disegno spiega:
   un pezzo non inciso, finito fuori dal materiale o coperto, non impedisce di riconoscere il resto.

Unità: mm del piano; W (3 × 3) porta il punto disegnato dove la calibrazione di adesso vede il segno. Solo conti.
"""
import math

import cv2
import numpy as np

FONDO_PX = 21  # lato (px, foto larga 1920) entro cui si cerca il fondo di una riga
CONTRASTO_MIN = 0.014  # una riga deve essere più scura del suo fondo almeno di questa parte…
RUMORE_VOLTE = 6.0  # …e di tante volte il rumore che c'è lì attorno
GROSSA_PX = 9  # più larga di così non è una riga: è un'ombra, un bordo, un cavo
BUIO = 25.0  # fondo più scuro di così: in quella foto lì non si può dire niente
FITTO = 0.16  # parte di punti contrastati attorno: oltre è una trama (nido d'ape), non un disegno
LUNGA_PX = 14  # le righe più corte sono rumore
SCALE = np.arange(0.70, 1.301, 0.06)
GIRI = np.radians((-5.0, -2.5, 0.0, 2.5, 5.0))
SPOSTA_MM = 90.0
# si accetta se il disegno trova le sue righe e quasi tutte le righe sono disegno (pezzi mancanti), oppure se il disegno
# le trova quasi tutte (sfondo sporco: trama del cartone); sempre molto più di quanto accadrebbe a caso
BENE = ((0.35, 0.85), (0.80, 0.60), (0.93, 0.40))
PIU_DEL_CASO = 0.25
UNICO = 0.88  # un secondo aggancio diverso con almeno questa parte del punteggio: ambiguo, non si usa


def _fondo(g, k):
    f = cv2.morphologyEx(g, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return cv2.GaussianBlur(f, (0, 0), k / 5.0)


def _contrasto(foto, k):
    g = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY) if foto.ndim == 3 else foto
    g = cv2.GaussianBlur(g.astype(np.float32), (0, 0), 0.8)
    f = _fondo(g, k)
    return np.clip(1.0 - g / np.maximum(f, 1.0), 0.0, 1.0), f


def segni_locali(prima, dopo):
    """Le righe comparse nella foto «dopo»: (maschera, forza 0…1, cieca). cieca: dove una riga non si può vedere (nido
    d'ape, buio)."""
    k = max(9, int(round(FONDO_PX * max(dopo.shape[:2]) / 1920.0))) | 1
    rb, fb = _contrasto(dopo, k)
    trama = cv2.blur((rb > 0.12).astype(np.float32), (3 * k, 3 * k)) > FITTO
    d = rb.copy()
    if prima is not None and prima.shape == dopo.shape:
        ra, fa = _contrasto(prima, k)
        ra = cv2.dilate(ra, np.ones((3, 3)))
        d = np.where(fa > BUIO, np.maximum(rb - 1.3 * ra, 0.0), rb)
    cieca = (fb < 2 * BUIO) | (cv2.dilate(trama.astype(np.uint8), np.ones((k, k), np.uint8)) > 0)
    d[cieca] = 0.0
    # rumore: la mediana dei riquadri (una riga ne occupa pochi punti e non la sposta)
    h, w = d.shape
    lato = 2 * k
    bl = d[:h // lato * lato, :w // lato * lato].reshape(h // lato, lato, -1, lato).transpose(0, 2, 1, 3)
    med = np.median(bl.reshape(h // lato, -1, lato * lato), axis=2).astype(np.float32)
    rumore = cv2.resize(cv2.blur(med, (3, 3)), (w, h), interpolation=cv2.INTER_LINEAR)
    s = np.maximum(CONTRASTO_MIN, RUMORE_VOLTE * rumore)
    m = (d > 0.5 * s).astype(np.uint8)  # anche i tratti deboli, se continuano una riga sicura (sotto)
    g_ = max(5, int(round(GROSSA_PX * max(d.shape) / 1920.0))) | 1
    grosso = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (g_, g_)))
    m[cv2.dilate(grosso, np.ones((g_, g_), np.uint8)) > 0] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    lungo = np.maximum(st[:, cv2.CC_STAT_WIDTH], st[:, cv2.CC_STAT_HEIGHT])
    sicuri = np.bincount(lab.ravel(), weights=(d > s).ravel(), minlength=n)
    tieni = (lungo >= LUNGA_PX) & (sicuri >= 0.3 * st[:, cv2.CC_STAT_AREA])
    tieni[0] = False
    m = tieni[lab].astype(np.uint8)
    return m, np.clip(d / (3.0 * s), 0.0, 1.0).astype(np.float32) * m, cieca.astype(np.uint8)


def _punti(tratti, passo=1.0):
    t = np.asarray(tratti, float).reshape(-1, 4)
    out = []
    for x0, y0, x1, y1 in t:
        n = max(1, int(round(math.hypot(x1 - x0, y1 - y0) / passo)))
        f = (np.arange(n) + 0.5) / n
        out.append(np.stack([x0 + (x1 - x0) * f, y0 + (y1 - y0) * f], axis=1))
    P = np.concatenate(out)
    _u, i = np.unique(np.round(P / passo).astype(int), axis=0, return_index=True)  # più passate contano una volta
    return P[np.sort(i)]


def _A(sx, sy, r, c):
    ca, sa = math.cos(r), math.sin(r)
    M = np.array([[ca * sx, -sa * sy], [sa * sx, ca * sy]])
    T = np.eye(3)
    T[:2, :2] = M
    T[:2, 2] = c - M @ c
    return T


def _app(T, P):
    return cv2.perspectiveTransform(np.asarray(P, float).reshape(-1, 1, 2), T).reshape(-1, 2)


def aggancia(m, modello, tratti, cieca=None, grossa=False, forza=None):
    """Dove cade il disegno sulle righe m (maschera della foto). grossa: la calibrazione di partenza è
    approssimata, quindi la forma giusta è quella di una telecamera vera (posa). -> (W, dati) oppure (None, dati)."""
    dati = {}
    P = _punti(tratti)
    if len(P) < 40:
        return None, dati
    c = (P.min(axis=0) + P.max(axis=0)) / 2
    lato = float(np.ptp(P, axis=0).max()) * 1.3 + 2 * SPOSTA_MM + 20
    n = 256
    while n < lato:
        n *= 2
    o = c - n / 2.0  # griglia da 1 mm per punto attorno al disegno
    ys, xs = np.nonzero(m)
    if len(xs) < 30:
        return None, dati
    Q = modello.img_to_bed(np.stack([xs, ys], axis=1).astype(float))
    ok = np.isfinite(Q).all(axis=1) & (Q > o + 1).all(axis=1) & (Q < o + n - 2).all(axis=1)
    Q = Q[ok]
    if len(Q) < 30:
        return None, dati
    vista = np.zeros((n, n), np.float32)
    q = np.round(Q - o).astype(int)
    vista[q[:, 1], q[:, 0]] = 1.0
    ij = np.argwhere(vista > 0)
    Q1 = ij[:, ::-1] + o  # una sola volta per millimetro: le righe larghe non pesano di più
    # ricerca larga su una griglia da 2 mm: tutte le posizioni insieme, per ogni scala e rotazione
    n2 = n // 2
    largo = cv2.GaussianBlur(cv2.resize(cv2.dilate(vista, np.ones((3, 3))), (n2, n2), interpolation=cv2.INTER_AREA), (0, 0), 1.8)
    F = np.fft.rfft2(np.minimum(largo * 4.0, 1.0))
    R = int(SPOSTA_MM / 2)
    cand = []
    Pr = P[::max(1, len(P) // 1500)]
    for r in GIRI:
        for sx in SCALE:
            for sy in SCALE:
                T = _A(sx, sy, r, c)
                p = np.round((_app(T, Pr) - o) / 2.0).astype(int)
                p = p[((p >= 0) & (p < n2)).all(axis=1)]
                if len(p) < 0.8 * len(Pr):
                    continue
                D = np.zeros((n2, n2), np.float32)
                D[p[:, 1], p[:, 0]] = 1.0
                C = np.fft.fftshift(np.fft.irfft2(F * np.conj(np.fft.rfft2(D)), (n2, n2))) / max(D.sum(), 1.0)
                h = n2 // 2
                C = C[h - R:h + R + 1, h - R:h + R + 1]
                y, x = np.unravel_index(int(C.argmax()), C.shape)
                S = np.eye(3)
                S[:2, 2] = (2.0 * (x - R), 2.0 * (y - R))
                cand.append((float(C[y, x]), S @ T))
    if not cand:
        return None, dati
    cand.sort(key=lambda z: -z[0])
    # per ogni millimetro del piano: quanto dista la riga vista più vicina, e dov'è
    dist, et = cv2.distanceTransformWithLabels((vista == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    dove = np.zeros((int(et.max()) + 1, 2))
    dove[et[vista > 0]] = Q1
    vicini = (dove[et], dist)
    cv2.setRNGSeed(7)  # stesse foto, stesso risultato
    dati["figure_ricerca"] = round(cand[0][0], 3)
    esiti = []
    for v, T in cand[:24]:
        T = _rifinisci(T, P, vicini, o, n)
        if T is not None and grossa:
            T = _posa(T, P, vicini, o, n, modello)
        if T is None:
            continue
        X = P
        if cieca is not None:  # il disegno finito dove non si può vedere non conta, né a favore né contro
            uv = np.round(modello.bed_to_img(_app(T, P)))
            h, w = cieca.shape
            ok = np.isfinite(uv).all(axis=1)
            uv = np.where(ok[:, None], uv, -1).astype(int)
            ok &= (uv[:, 0] >= 0) & (uv[:, 1] >= 0) & (uv[:, 0] < w) & (uv[:, 1] < h)
            ok[ok] = cieca[uv[ok, 1], uv[ok, 0]] == 0
            if ok.sum() < 0.25 * len(P):
                continue
            X = P[ok]
        a, s = _voto(T, X, Q1, dist, o, n, P)
        if not _verosimile(T, P):
            continue
        t = a * len(X) / len(P)  # per scegliere conta quanto disegno è ritrovato davvero, non solo la parte visibile
        esiti.append((t * s / max(t + s, 1e-6) * 2, a, s, T))
    if not esiti:
        return None, dati
    esiti.sort(key=lambda z: -z[0])
    v, a, s, T = esiti[0]
    # un altro aggancio conta come diverso se mette altrove le parti del disegno che si vedono
    E = _app(T, P)
    visti = _leggi(dist, E, o, n) <= 1.5
    altri = [z[0] for z in esiti[1:] if visti.any() and float(np.median(np.hypot(*(_app(z[3], P) - E)[visti].T))) > 6.0]
    dati.update(figure_trovate=round(a, 3), figure_spiegate=round(s, 3),
                figure_secondo=round(max(altri or [0]) / max(v, 1e-6), 3))
    b0, b1 = np.clip(np.floor(E.min(axis=0) - o).astype(int), 0, n), np.clip(np.ceil(E.max(axis=0) - o).astype(int) + 1, 0, n)
    caso = float((dist[b0[1]:b1[1], b0[0]:b1[0]] <= 1.5).mean())
    dati["figure_caso"] = round(caso, 3)
    if not any(a >= x and s >= y for x, y in BENE) or a < caso + PIU_DEL_CASO or dati["figure_secondo"] > UNICO:
        return None, dati
    if grossa and forza is not None:
        fine, dati["figure_resto_px"], dati["figure_piano_mm"] = _fine(T, tratti, forza, modello)
        if fine is None:
            return None, dati
        T = fine
    return T, dati


def _leggi(dist, X, o, n):
    u = (X - o).astype(np.float32)
    return cv2.remap(dist, u[:, 0].reshape(-1, 1), u[:, 1].reshape(-1, 1), cv2.INTER_LINEAR, borderValue=99.0).ravel()


def _vicino(vicini, X, o, n):
    """(riga vista più vicina a ogni punto, distanza) in mm."""
    dove, dist = vicini
    u = np.round(np.nan_to_num(X - o, nan=-9.0, posinf=-9.0, neginf=-9.0)).astype(int)
    dentro = ((u >= 0) & (u < n)).all(axis=1)
    u = np.clip(u, 0, n - 1)
    V = dove[u[:, 1], u[:, 0]]
    d = np.where(dentro, np.hypot(*(V - X).T), 999.0)
    return V, d


def _voto(T, V_, Q, dist, o, n, P, tol=1.5):
    """(parte del disegno che trova una riga, parte delle righe nel riquadro del disegno che il disegno spiega)."""
    X = _app(T, P)
    a = float((_leggi(dist, _app(T, V_), o, n) <= tol).mean())
    im = np.ones((n, n), np.uint8)
    p = np.round(X - o).astype(int)
    p = p[((p >= 0) & (p < n)).all(axis=1)]
    im[p[:, 1], p[:, 0]] = 0
    dd = cv2.distanceTransform(im, cv2.DIST_L2, 5)
    b0, b1 = X.min(axis=0) - 5, X.max(axis=0) + 5
    V = Q[((Q > b0) & (Q < b1)).all(axis=1)]
    if len(V) < 20:
        return a, 0.0
    return a, float((_leggi(dd, V, o, n) <= tol).mean())


def _rifinisci(T, P, vicini, o, n):
    """Punto più vicino, soglia che si stringe; prima affine, alla fine anche la prospettiva."""
    for soglia, giri, prosp in ((12.0, 4, False), (6.0, 5, False), (4.0, 5, True), (2.0, 6, True)):
        for _ in range(giri):
            X = _app(T, P)
            V, d = _vicino(vicini, X, o, n)
            ok = d <= soglia
            if ok.sum() < max(20, 0.15 * len(P)):
                return None
            M, _x = cv2.estimateAffine2D(P[ok].astype(np.float32), V[ok].astype(np.float32), method=cv2.LMEDS)
            if M is None:
                return None
            T = np.vstack([M, [0, 0, 1.0]])
            if prosp:
                Hh, _x = cv2.findHomography(P[ok], V[ok], cv2.RANSAC, soglia / 2, maxIters=400)
                # la prospettiva solo se è verosimile: fra un capo e l'altro del disegno la scala cambia al massimo del 25 %
                if Hh is not None and abs(np.ptp(np.c_[P, np.ones(len(P))] @ Hh[2])) <= 0.25:
                    T = Hh
            if prosp and T[2, 0]:
                continue
            sv = np.linalg.svd(T[:2, :2], compute_uv=False)
            if sv[1] < 0.6 or sv[0] > 1.5 or np.linalg.det(T[:2, :2]) <= 0:
                return None
    return T


def _posa(T, P, vicini, o, n, modello):
    """L'aggancio T rifatto con la forma di una telecamera vera: pixel quadrati, centro della foto, una focale, una
    posizione e un orientamento. Così la prospettiva è giusta anche dove il lavoro non ha lasciato segni, che con una
    trasformazione libera resterebbe inventata. None se nessuna telecamera vera vede così."""
    w, h = modello.frame_size
    P = P[::max(1, len(P) // 500)]
    v = _telecamera_da(T, P, modello)
    if v is None:
        return None
    for soglia in (14.0, 12.0, 10.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.5, 3.0, 2.5, 2.0, 2.0):
        uv = _proietta(v, P, w, h)
        X = modello.img_to_bed(uv)
        V, d = _vicino(vicini, X, o, n)
        ok = d <= soglia
        if ok.sum() < max(15, 0.15 * len(P)):
            return None
        y = modello.bed_to_img(V[ok]) - uv[ok]
        J = _derivate(v, P[ok], uv[ok], w, h)
        e = np.hypot(*y.T)
        peso = 1.0 / (1.0 + (e / (np.median(e) + 1.0)) ** 2)
        v = _passo(v, J.reshape(-1, 7), y.ravel(), np.repeat(peso, 2), w)
        if v is None:
            return None
    return _in_piano(v, modello)


PASSI = np.array([1e-4, 1e-5, 1e-5, 1e-5, 1e-2, 1e-2, 1e-6])  # per le derivate, uno per ognuno dei sette numeri


def _derivate(v, P, uv, w, h):
    return np.stack([(_proietta(v + np.eye(7)[i] * PASSI[i], P, w, h) - uv) / PASSI[i] for i in range(7)], axis=2)


def _passo(v, A, y, peso, w):
    """Un passo di minimi quadrati pesati sui sette numeri della telecamera. None se i conti non tornano."""
    sc = np.sqrt((A * A).mean(axis=0)) + 1e-12  # numeri di grandezza diversa: si portano alla stessa scala
    B = A / sc
    N = B.T @ (B * peso[:, None]) + np.eye(7) * 1e-6 * peso.sum()
    b = B.T @ (peso * y)
    # una telecamera quasi a piombo non dice se è vicina con un grandangolo o lontana con uno zoom (per il piano è lo
    # stesso): un richiamo leggero verso una webcam normale tiene ferma la focale, che da sola scapperebbe
    N[0, 0] += FOCALE_PESO / sc[0] ** 2
    b[0] += FOCALE_PESO * (math.log(0.8 * w) - v[0]) / sc[0]
    dv = np.linalg.solve(N, b) / sc
    dv[0] = min(max(dv[0], -0.2), 0.2)
    v = v + dv
    v[0] = min(max(v[0], math.log(0.35 * w)), math.log(3.0 * w))
    return v if np.isfinite(v).all() else None


def _telecamera_da(T, P, modello):
    """La telecamera vera che vede i punti P come li vede l'aggancio T."""
    w, h = modello.frame_size
    meta = modello.bed_to_img(_app(T, P))
    M, _x = cv2.findHomography(P, meta, 0)
    if M is None:
        return None
    v = _posa_da(M, w, h)
    for _ in range(8):
        uv = _proietta(v, P, w, h)
        v = _passo(v, _derivate(v, P, uv, w, h).reshape(-1, 7), (meta - uv).ravel(), np.ones(2 * len(P)), w)
        if v is None:
            return None
    return v


def _in_piano(v, modello):
    """La telecamera v scritta come trasformazione del piano (3 × 3) rispetto alla calibrazione di partenza."""
    G = np.stack(np.meshgrid(np.linspace(0, modello.bed[0], 7), np.linspace(0, modello.bed[1], 7)), -1).reshape(-1, 2)
    B = modello.img_to_bed(_proietta(v, G, *modello.frame_size))
    return cv2.findHomography(G, B, 0)[0] if np.isfinite(B).all() else None


def _verosimile(T, P):
    """La calibrazione di partenza può sbagliare, ma non più di così: in ogni angolo del disegno la scala locale resta
    fra 0,6 e 1,6, senza ribaltamenti."""
    a, b = P.min(axis=0), P.max(axis=0)
    for x, y in ((a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1])):
        q = _app(T, [[x, y], [x + 1, y], [x, y + 1]])
        J = (q[1:] - q[0]).T
        sv = np.linalg.svd(J, compute_uv=False)
        if np.linalg.det(J) <= 0 or sv[1] < 0.6 or sv[0] > 1.6:
            return False
    return True


def _proietta(v, P, w, h):
    """Punti del piano (mm) → foto per la telecamera v = (log focale, rotazione ×3, posizione X, posizione Y,
    distanza ÷ focale). Con la distanza scritta così, cambiare la focale cambia solo la prospettiva e non la grandezza."""
    f = math.exp(v[0])
    R, _j = cv2.Rodrigues(np.asarray(v[1:4], float))
    X = P[:, :1] * R[:, 0] + P[:, 1:] * R[:, 1] + [v[4], v[5], v[6] * f]
    return np.c_[f * X[:, 0] / X[:, 2] + w / 2.0, f * X[:, 1] / X[:, 2] + h / 2.0]


def _posa_da(H, w, h):
    """La telecamera vera (pixel quadrati, centro della foto) più vicina a una omografia piano → foto."""
    C = np.array([[1, 0, -w / 2.0], [0, 1, -h / 2.0], [0, 0, 1.0]]) @ (H / H[2, 2])
    a, b = C[:, 0], C[:, 1]
    # le due colonne sono perpendicolari e lunghe uguali: due modi di ricavare la focale
    n1, d1 = -(a[0] * b[0] + a[1] * b[1]), a[2] * b[2]
    n2, d2 = -(a[0] ** 2 + a[1] ** 2 - b[0] ** 2 - b[1] ** 2), a[2] ** 2 - b[2] ** 2
    f2 = (n1 * d1 + n2 * d2) / max(d1 * d1 + d2 * d2, 1e-30)
    f = math.sqrt(f2) if (0.4 * w) ** 2 < f2 < (2.5 * w) ** 2 else 0.9 * w
    B = np.diag([1 / f, 1 / f, 1.0]) @ C
    k = 2.0 / (np.linalg.norm(B[:, 0]) + np.linalg.norm(B[:, 1]))
    if B[2, 2] < 0:
        k = -k
    B = B * k
    U, _s, Vt = np.linalg.svd(np.c_[B[:, 0], B[:, 1], np.cross(B[:, 0], B[:, 1])])
    R = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt
    r, _j = cv2.Rodrigues(R)
    return np.r_[math.log(f), r.ravel(), B[0, 2], B[1, 2], B[2, 2] / f]


VICINI_UGUALI = 25.0  # punti vicini della stessa riga sbagliano insieme: contano come uno solo ogni tanti
FOCALE_PESO = 25.0  # px² per (raddoppio della focale)²: conta solo se i segni non dicono niente
FINESTRE = (14.0, 12.0, 10.0, 8.0, 6.5, 5.0, 4.0, 3.0, 2.5, 2.5, 2.5)  # px di traverso alla riga: si stringe a ogni giro


def _fine(T, tratti, forza, modello):
    """L'ultima rifinitura, sotto il pixel: per ogni punto del disegno si guarda di traverso alla riga dove sta il centro
    del segno, e si muove la telecamera (sette numeri) finché tutti tornano. -> (T, errore tipico in px, incertezza
    sul resto del piano in mm) o tutto None."""
    w, h = modello.frame_size
    t = np.asarray(tratti, float).reshape(-1, 4)
    lung = np.hypot(t[:, 2] - t[:, 0], t[:, 3] - t[:, 1])
    t, lung = t[lung > 1e-6], lung[lung > 1e-6]
    passo = max(0.8, float(lung.sum()) / 4000.0)
    n = np.maximum(1, np.round(lung / passo).astype(int))
    k = np.repeat(np.arange(len(t)), n)
    fr = (np.concatenate([np.arange(x) for x in n]) + 0.5) / n[k]
    P = t[k, :2] + (t[k, 2:] - t[k, :2]) * fr[:, None]
    D = (t[k, 2:] - t[k, :2]) / lung[k, None]
    v = _telecamera_da(T, P[::max(1, len(P) // 500)], modello)
    if v is None:
        return None, None, None
    resto = None
    for r in FINESTRE:
        uv = _proietta(v, P, w, h)
        nn = _proietta(v, P + 0.5 * D, w, h) - _proietta(v, P - 0.5 * D, w, h)
        nn = np.c_[-nn[:, 1], nn[:, 0]] / np.maximum(np.hypot(*nn.T), 1e-9)[:, None]
        q = np.arange(-r, r + 0.01, 0.5)
        S = uv[:, None, :] + nn[:, None, :] * q[None, :, None]
        val = cv2.remap(forza, S[..., 0].astype(np.float32), S[..., 1].astype(np.float32), cv2.INTER_LINEAR, borderValue=0)
        tot = val.sum(axis=1)
        y = (val * q).sum(axis=1) / np.maximum(tot, 1e-6)
        ok = tot > 0.6
        if r <= 5.0:  # solo dove il segno è tutto dentro la finestra
            ok &= (val[:, 0] < 0.3 * val.max(axis=1)) & (val[:, -1] < 0.3 * val.max(axis=1))
        if ok.sum() < max(40, 0.12 * len(P)):
            return None, None, None
        sg = 1.4826 * float(np.median(np.abs(y[ok] - np.median(y[ok])))) + 0.15
        peso = ok / (1.0 + (y / (2.0 * sg)) ** 2)
        resto = float(np.sqrt((peso * y * y).sum() / peso.sum()))
        A = (_derivate(v, P, uv, w, h) * nn[:, :, None]).sum(axis=1)
        v = _passo(v, A, y, peso, w)
        if v is None:
            return None, None, None
    T2 = _in_piano(v, modello)
    if T2 is None:
        return None, None, None
    # quanto può sbagliare lontano dal lavoro: l'incertezza dei sette numeri portata sugli angoli del piano. Un cerchio da
    # solo non dice come è girata la telecamera, un disegno minuscolo non dice la prospettiva
    sc = np.sqrt((A * A).mean(axis=0)) + 1e-12
    N = (A / sc).T @ ((A / sc) * peso[:, None])
    N[0, 0] += FOCALE_PESO / sc[0] ** 2
    cov = np.linalg.inv(N + np.eye(7) * 1e-9 * peso.sum()) * max(resto, 0.1) ** 2 * VICINI_UGUALI
    ang = np.array([[0, 0], [modello.bed[0], 0], list(modello.bed), [0, modello.bed[1]]], float)
    ua = _proietta(v, ang, w, h)
    Ja = _derivate(v, ang, ua, w, h) / sc
    px = np.sqrt(np.einsum("nik,kl,nil->n", Ja, cov, Ja))
    lato = np.hypot(*(ua[1] - ua[0])) / modello.bed[0]
    return T2, round(resto, 3), round(float(px.max() / max(lato, 1e-6)), 1)
