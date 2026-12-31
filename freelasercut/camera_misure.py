# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: quale risoluzione usare con una telecamera USB (rapporti 2CDA, 41F1, EA2A).

La stessa telecamera a una risoluzione più alta può inquadrare di meno: quella del Falcon A1 a 640 × 480 vede tutto il
piano, a 1920 × 1080 taglia una fascia sopra e una sotto. Contare i punti quindi non basta: qui si confrontano le foto.
Niente finestre in questo file: la scelta con le foto è in ui/risoluzione_ui.py.
"""
import cv2
import numpy as np

# le misure da provare. Prima quelle che più spesso servono, così chi si ferma presto ha già le più utili; oltre 5 Mpx
# il video diventa lento e i conti della calibrazione anche
MISURE = ((1920, 1080), (1600, 1200), (1280, 960), (640, 480), (1280, 720), (2592, 1944), (2048, 1536), (800, 600))
# se la più grande taglia il piano, la ricerca automatica prova queste: stessa forma del sensore (4:3), molti punti
QUATTRO_TERZI = ((1600, 1200), (1280, 960), (2048, 1536), (2592, 1944))
TUTTO = 0.95  # vede «tutto» chi inquadra almeno il 95% di quello che inquadra la foto più larga
LATO = 640  # larghezza delle foto rimpicciolite per il confronto
MIN_PUNTI = 18  # punti uguali nelle due foto per fidarsi del confronto


def _piccola(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    k = LATO / float(g.shape[1])
    g = cv2.resize(g, (LATO, max(int(round(g.shape[0] * k)), 8)), interpolation=cv2.INTER_AREA)
    return cv2.createCLAHE(2.0, (8, 8)).apply(g)


def rettangolo_in(a, b):
    """Dove cade la foto `a` dentro la foto `b` della stessa telecamera ferma: (x0, y0, x1, y1) in frazioni di `b`
    (0–1 = dentro; fuori da 0–1 = `a` vede di più). None se le due foto non si lasciano confrontare."""
    if a is None or b is None or min(a.shape[:2]) < 60 or min(b.shape[:2]) < 60:
        return None
    ga, gb = _piccola(a), _piccola(b)
    orb = cv2.ORB_create(1500, 1.2, 8, fastThreshold=10)
    ka, da = orb.detectAndCompute(ga, None)
    kb, db = orb.detectAndCompute(gb, None)
    if da is None or db is None or len(ka) < MIN_PUNTI or len(kb) < MIN_PUNTI:
        return None
    buoni = [m[0] for m in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
             if len(m) == 2 and m[0].distance < 0.8 * m[1].distance]
    if len(buoni) < MIN_PUNTI:
        return None
    pa = np.float64([ka[m.queryIdx].pt for m in buoni])
    pb = np.float64([kb[m.trainIdx].pt for m in buoni])
    M, ok = cv2.estimateAffine2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=4.0, maxIters=4000)
    if M is None or ok is None:
        return None
    ok = ok.ravel().astype(bool)
    if ok.sum() < MIN_PUNTI or ok.mean() < 0.4:
        return None
    sx, sy = M[0, 0], M[1, 1]
    # la telecamera non si è mossa: cambiano solo scala e ritaglio, mai una rotazione. I punti usati devono stare sparsi
    if not (0.3 < sx < 3.3 and 0.3 < sy < 3.3) or max(abs(M[0, 1]), abs(M[1, 0])) > 0.04 * max(sx, sy):
        return None
    largo = np.ptp(pa[ok], axis=0) / (ga.shape[1], ga.shape[0])
    if min(largo) < 0.3:
        return None
    x0, y0 = M[0, 2], M[1, 2]
    return (x0 / gb.shape[1], y0 / gb.shape[0], (x0 + sx * ga.shape[1]) / gb.shape[1],
            (y0 + sy * ga.shape[0]) / gb.shape[0])


def quanto_vede(piccola, grande):
    """Quanta parte (0–1) di quello che inquadra `piccola` si vede anche in `grande`. None = non si sa."""
    r = rettangolo_in(piccola, grande)
    if r is None:
        return None
    x0, y0, x1, y1 = r
    area = (x1 - x0) * (y1 - y0)
    dentro = max(min(x1, 1.0) - max(x0, 0.0), 0.0) * max(min(y1, 1.0) - max(y0, 0.0), 0.0)
    return min(dentro / area, 1.0) if area > 0 else None


def piu_alta(a, b):
    """La foto `a` (larghezza, altezza) ha una forma più alta di `b`? (4:3 contro 16:9: può vedere di più)"""
    return a[1] * b[0] > 1.05 * b[1] * a[0]


def confronta(foto):
    """foto: [immagine, …] della stessa telecamera ferma. -> [parte vista 0–1 oppure None, …]: 1 = vede quanto la più
    larga di tutte. None per quelle che non si lasciano confrontare."""
    if not foto:
        return []
    migliori = []
    for i, base in enumerate(foto):  # la base con cui si confrontano più foto; a parità la prima
        rett = [(0.0, 0.0, 1.0, 1.0) if j == i else rettangolo_in(f, base) for j, f in enumerate(foto)]
        n = sum(r is not None for r in rett)
        if not migliori or n > migliori[0]:
            migliori = [n, rett]
        if n == len(foto):
            break
    rett = migliori[1]
    if migliori[0] < 2:
        return [None] * len(foto)
    aree = [None if r is None else (r[2] - r[0]) * (r[3] - r[1]) for r in rett]
    top = max(a for a in aree if a is not None)
    return [None if a is None else min(a / top, 1.0) for a in aree]


def consigliata(voci, testa=False):
    """voci: [(misura, parte vista o None), …]. -> posto della migliore: fra quelle che vedono tutto, la più nitida.
    None se non si sa quale vede di più. testa=True: guarda da vicino, conta la nitidezza; non oltre 1920 × 1080, perché
    spesso c'è anche la telecamera del piano sulla stessa USB."""
    if testa:
        bene = [(m[0] * m[1], -i) for i, (m, _v) in enumerate(voci) if m[0] * m[1] <= 1920 * 1080]
        return -max(bene)[1] if bene else None
    piene = [(m[0] * m[1], i) for i, (m, v) in enumerate(voci) if v is not None and v >= TUTTO]
    return max(piene, key=lambda p: (p[0], -p[1]))[1] if piene else None
