# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione della camera della testa con l'ultimo lavoro inciso (funzione in prova). Solo conti: niente Qt,
niente movimenti, niente file.

Il dato. La camera viaggia con la testa: un punto dell'immagine sta sempre alla stessa distanza dal laser. Il modello
(head_camera.HeadModel) dice quale: piano = laser + rel(pixel). Un errore di lente, inclinazione, campo visivo o
distanza dal laser è quindi lo stesso in tutto il piano, e basta una correzione sola.

La misura. Di un lavoro appena inciso si sa dove è ogni tratto acceso (mm del piano). La testa lo fotografa da più
posizioni, così lo stesso disegno cade al centro e ai bordi dell'immagine (posizioni()). Poi (misura()):
 1. il disegno si porta in ogni foto con il modello di adesso e passa per lo stesso filtro della foto (scuro rispetto a
    ciò che sta intorno), quindi si confrontano cose uguali;
 2. aggancio di insieme: spostamento, rotazione e scala, uguali per tutte le foto (camera urtata);
 3. riquadro per riquadro: di quanto il segno visto è lontano da dove lo si aspetta. Un tratto dritto dice qualcosa
    solo di traverso: la direzione che non dice niente non conta;
 4. modello nuovo: prima solo la posizione della camera (la lente è della camera e non cambia se la urti), poi anche la
    lente, tenuta vicina a quella di adesso dove il lavoro non dice niente;
 5. una parte dei riquadri non entra nel conto e serve a dire quanto si sbaglia davvero, prima e dopo.
Si propone un modello nuovo solo se su quei riquadri va meglio. Nel dubbio non si propone niente e si dice perché.

Unità: bed = mm del piano, img = pixel della foto intera, rel = mm dal punto del laser."""
import math
import time

import cv2
import numpy as np

from .. import head_camera as HC
from .. import head_grid as HG
from . import autocal_lavori as AL

POSTI = 0.62  # il disegno si porta al centro dell'immagine e a questa frazione verso i bordi (3 × 3 posizioni)
FOTO_MIN = 4  # con meno foto la lente non si distingue dalla posizione
PPM = 10.0  # pixel per mm del disegno sul piano
CERCA_MM = 15.0  # camera urtata: si cerca fino a questo spostamento
CERCA_GRADI = 6.0
RIQUADRO = 80  # lato dei riquadri di confronto (pixel della foto intera)
RAGGI = (22, 12, 7, 5)  # quanto si cerca attorno, a ogni giro (pixel della foto intera)
SOMIGLIA_MIN = 0.45  # un riquadro sotto questa somiglianza non conta
RIQUADRI_MIN = 14  # riquadri buoni in tutto, al minimo
BUONI_MIN = 0.5  # …e almeno questa parte di quelli dove il disegno dovrebbe vedersi
PICCO_MIN = 7.0  # quanto l'aggancio di insieme spicca sul resto (in scarti tipo)
DOPPIO_MAX = 0.93  # un secondo aggancio altrettanto buono: disegno ripetitivo, non si sa quale sia
GIA_BENE_PX = 2.0  # scarto (pixel, 95 %) sotto cui la calibrazione di adesso va già bene
GIA_BENE_MM = 0.15
RESTO_MAX_MM = 0.5  # dopo la correzione i riquadri di controllo devono stare entro questo (95 %)
MEGLIO = 0.75  # …e lo scarto deve scendere almeno a questa parte di prima
RUMORE_PX = 0.6  # incertezza di un riquadro buono
DENSITA_MAX = 20.0  # pixel per mm: oltre, le foto si rimpiccioliscono prima di misurare (vedi _alla_misura)
LENTE_ZONE = 7  # delle 9 zone dell'immagine (3 × 3), quante devono avere segni per toccare anche la lente
LENTE_MEGLIO = 0.8  # …e lo scarto sui riquadri di controllo deve scendere almeno a questa parte

MOTIVI = {
    "foto": "poche foto utili: il disegno è troppo vicino al bordo del piano o la telecamera ne copre una parte",
    "piccolo": "il disegno è troppo piccolo per misurare",
    "non_visto": "non ritrovo il disegno nelle foto: serve un materiale chiaro, con segni ben visibili, e il pezzo non "
                 "deve essersi mosso dopo il lavoro",
    "ripete": "il disegno si ripete uguale a se stesso: non posso sapere quale parte sto guardando",
    "pochi": "si vedono troppo pochi segni del lavoro per fidarsi",
    "mosso": "il pezzo si è mosso o girato dopo il lavoro: la telecamera va bene, è il disegno che non è più al suo posto",
    "non_meglio": "i conti non tornano abbastanza bene: la calibrazione resta com'è",
}


class Esito:
    """ok=True: modello è la calibrazione proposta. bene=True: quella di adesso va già bene. Se no, motivo."""

    def __init__(self):
        self.ok = self.bene = False
        self.motivo = ""
        self.modello = None
        self.prima_mm = self.dopo_mm = None  # scarto (95 %) sui riquadri di controllo, con il modello di adesso e nuovo
        self.spostata_mm = None  # di quanto si è spostato il centro della camera rispetto al laser
        self.girata_gradi = None
        self.n_foto = self.n_riquadri = 0
        self.dati = {}  # solo numeri, per il registro e il rapporto

    def no(self, chiave):
        self.motivo = MOTIVI[chiave]
        self.dati["motivo"] = chiave
        return self

    def per_registro(self):
        d = {"ok": self.ok, "bene": self.bene, "prima_mm": self.prima_mm, "dopo_mm": self.dopo_mm,
             "spostata_mm": self.spostata_mm, "girata_gradi": self.girata_gradi, "foto": self.n_foto,
             "riquadri": self.n_riquadri, **self.dati}
        return {k: ((round(v, 4) if math.isfinite(v) else None) if isinstance(v, float) else v) for k, v in d.items()}


# ------------------------------------------------------------------ dove fare le foto
def _campioni(tratti, passo=1.0, massimo=40000):
    """Punti lungo i tratti accesi, circa uno ogni passo mm."""
    t = np.asarray(tratti, float).reshape(-1, 4)
    lung = np.hypot(t[:, 2] - t[:, 0], t[:, 3] - t[:, 1])
    tot = float(lung.sum())
    if not len(t) or tot <= 0:
        return np.zeros((0, 2))
    n = int(min(massimo, max(8, tot / passo)))
    s = (np.arange(n) + 0.5) * tot / n
    fine = np.cumsum(lung)
    i = np.minimum(np.searchsorted(fine, s), len(t) - 1)
    f = ((s - (fine[i] - lung[i])) / np.maximum(lung[i], 1e-9)).clip(0, 1)[:, None]
    return t[i, :2] * (1 - f) + t[i, 2:] * f


def posizioni(modello, tratti, zona):
    """Posizioni del laser (mm del piano) da cui fotografare il lavoro. zona = (x0, y0, x1, y1) dove la testa può andare
    (safe_box). -> [(x, y)], nell'ordine che fa meno strada. Vuoto se il disegno non si riesce a inquadrare."""
    P = _campioni(tratti)
    if len(P) < 8:
        return []
    raggio = 0.22 * min(modello.view_mm())
    # il punto del disegno con più segni attorno; a parità, il più vicino al centro del disegno
    cand = P[np.linspace(0, len(P) - 1, min(len(P), 160)).astype(int)]
    rada = P[np.linspace(0, len(P) - 1, min(len(P), 3000)).astype(int)]
    quanti = (np.hypot(cand[:, None, 0] - rada[None, :, 0], cand[:, None, 1] - rada[None, :, 1]) < raggio).sum(1)
    centro = (P.min(0) + P.max(0)) / 2
    dist = np.hypot(*(cand - centro).T)
    k = int(np.argmax(quanti - 1e-3 * dist))
    vicini = rada[np.hypot(*(rada - cand[k]).T) < raggio]
    fulcro = (vicini.min(0) + vicini.max(0)) / 2
    w, h = modello.frame_size
    out = []
    for iy, riga in enumerate((-POSTI, 0.0, POSTI)):
        for ix in ((-POSTI, 0.0, POSTI) if iy % 2 == 0 else (POSTI, 0.0, -POSTI)):
            p = np.array([[w / 2 * (1 + ix), h / 2 * (1 + riga)]])
            if modello.is_occluded(p)[0]:
                continue
            rel = modello.img_to_bed(np.zeros(2), p)[0]
            if not np.all(np.isfinite(rel)):
                continue
            L = fulcro - rel
            L = np.array([min(max(L[0], zona[0]), zona[2]), min(max(L[1], zona[1]), zona[3])])
            # tagliata sulla zona sicura: vale se il disegno si vede ancora, e se non è un doppione
            q = modello.bed_to_img(L, vicini)
            dentro = np.isfinite(q).all(1) & (q[:, 0] > 0) & (q[:, 0] < w) & (q[:, 1] > 0) & (q[:, 1] < h)
            if dentro.mean() < 0.5 or any(np.hypot(*(L - o)) < 0.08 * min(modello.view_mm()) for o in out):
                continue
            out.append(L)
    return [(float(x), float(y)) for x, y in out]


# ------------------------------------------------------------------ foto e disegno, con lo stesso filtro
def _filtro(g, lato):
    """Quanto ogni punto è più scuro di ciò che gli sta intorno, in proporzione alla luce che c'è lì. Vale uguale con
    poca o tanta luce e con la luce non uniforme."""
    g = cv2.GaussianBlur(g.astype(np.float32), (0, 0), 1.0)
    fondo = cv2.blur(g, (lato, lato))
    return np.clip((fondo - g) / np.maximum(fondo, 12.0), -0.35, 0.7)


def _grigio(f):
    f = np.asarray(f)
    return cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f


class _Disegno:
    """Il lavoro sul piano, come immagine; dentro() lo porta in una foto."""

    def __init__(self, tratti, largo_mm=0.3):
        self.m, self.g = AL.maschera_attesa(tratti, largo_mm, 0.35, AL.Griglia.attorno(tratti, 3.0, PPM, 3200))
        self.m = 255 - (self.m.astype(np.float32) * 0.6).astype(np.uint8)  # materiale chiaro, segno scuro

    def dentro(self, X, forma):
        """X: (N, 2) punti del piano, uno per pixel della foto di quella forma."""
        j = ((X[:, 0] - self.g.x0) * self.g.ppm).reshape(forma).astype(np.float32)
        i = ((X[:, 1] - self.g.y0) * self.g.ppm).reshape(forma).astype(np.float32)
        j, i = np.nan_to_num(j, nan=-99.0), np.nan_to_num(i, nan=-99.0)
        return cv2.remap(self.m, j, i, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                         borderValue=255)


def _reti(size, k):
    """Centri dei pixel della foto ridotta di k, in pixel della foto intera."""
    w, h = size[0] // k, size[1] // k
    jj, ii = np.meshgrid((np.arange(w) + 0.5) * k - 0.5, (np.arange(h) + 0.5) * k - 0.5)
    return np.stack([jj.ravel(), ii.ravel()], 1), (h, w)


def _coperta(modello, foto, forma, k):
    """Dove l'immagine non mostra il piano: pezzi della macchina già noti e zone che non cambiano mai."""
    m = np.zeros(forma, np.uint8)
    zone = [tuple(z[:4]) for z in (modello.occluded or [])]
    try:
        zone += [tuple(z[:4]) for z in HG.find_occluded([f for _L, f in foto])]
    except Exception:  # noqa: BLE001 — in più rispetto a quelle già note
        pass
    for x0, y0, x1, y1 in zone:
        m[max(0, int(y0 // k) - 2):int(y1 // k) + 3, max(0, int(x0 // k) - 2):int(x1 // k) + 3] = 1
    return m


# ------------------------------------------------------------------ 2) aggancio di insieme
def _aggancio(dis, foto, modello, coperta4):
    """Spostamento, rotazione e scala di insieme (pixel della foto intera, attorno al centro). -> (dati, matrice 2 × 3
    che porta il pixel aspettato in quello visto) oppure (dati, None)."""
    k = 4
    size = modello.frame_size
    U, forma = _reti(size, k)
    c = np.array([size[0] / 2.0, size[1] / 2.0])
    lib = 1.0 - coperta4.astype(np.float32)
    lato = 15
    fin = cv2.createHanningWindow((forma[1], forma[0]), cv2.CV_32F) ** 0.25
    H, W = cv2.getOptimalDFTSize(forma[0] * 2), cv2.getOptimalDFTSize(forma[1] * 2)
    oss = []
    for _L, f in foto:
        g = cv2.resize(_grigio(f), (forma[1], forma[0]), interpolation=cv2.INTER_AREA)
        o = np.maximum(_filtro(g, lato), 0) * lib
        o = np.minimum(o, max(4 * float(o.std()), 1e-3)) * fin
        o -= o.mean()
        oss.append(np.fft.rfft2(o, (H, W)) / max(float(np.sqrt((o ** 2).sum())), 1e-6))
    R = int(math.ceil(CERCA_MM / max(modello.mm_per_px(), 1e-6) / k))
    R = min(R, forma[0] // 2)
    voti, meglio = [], None
    for sc in (0.97, 1.0, 1.03):
        for ang in np.arange(-CERCA_GRADI, CERCA_GRADI + 0.1, 1.0):
            a = math.radians(ang)
            Q = sc * np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            # il pixel visto p mostra ciò che il modello aspetta in Q⁻¹(p − c) + c
            rel = modello.img_to_bed(np.zeros(2), (U - c) @ np.linalg.inv(Q).T + c)
            somma = 0.0
            for (L, _f), O in zip(foto, oss):
                e = np.maximum(_filtro(dis.dentro(rel + L, forma), lato), 0) * lib * fin
                n = float(np.sqrt(((e - e.mean()) ** 2).sum()))
                if n < 0.5:
                    continue
                somma = somma + np.conj(np.fft.rfft2(e - e.mean(), (H, W))) / n * O
            if np.isscalar(somma):
                continue
            C = np.fft.fftshift(np.fft.irfft2(somma, (H, W)))
            C = C[H // 2 - R:H // 2 + R + 1, W // 2 - R:W // 2 + R + 1]
            i, j = np.unravel_index(int(np.argmax(C)), C.shape)
            voti.append(float(C[i, j]))
            if meglio is None or C[i, j] > meglio[0]:
                meglio = (float(C[i, j]), sc, ang, j - R, i - R, C, Q)
    if meglio is None:
        return {}, None
    v, sc, ang, dx, dy, C, Q = meglio
    med = float(np.median(C))
    picco = (v - med) / max(1.4826 * float(np.median(np.abs(C - med))), 1e-6)
    via = C.copy()
    cv2.circle(via, (dx + R, dy + R), max(5, int(round(1.6 / max(modello.mm_per_px() * k, 1e-6)))), -9.0, -1)
    secondo = max(0.0, float(via.max())) / max(v, 1e-9)
    dati = {"aggancio": v / len(foto), "picco": picco, "secondo": secondo, "gradi": float(ang), "scala": sc,
            "dx_px": float(dx * k), "dy_px": float(dy * k)}
    return dati, np.hstack([Q, (np.array([dx * k, dy * k]) + c - Q @ c)[:, None]])


# ------------------------------------------------------------------ 3) riquadro per riquadro
def _riquadri(dis, foto, filtrate, modello, coperta, raggio, k):
    """Dove il segno visto sta rispetto a dove lo mette il modello.
    -> dict di array: P (pixel visto), X (punto del piano), L, S (2 × 2: quanto conta ogni direzione, in pixel), voto, e
    quanti riquadri avrebbero dovuto vedere il disegno."""
    U, forma = _reti(modello.frame_size, k)
    rel = modello.img_to_bed(np.zeros(2), U)
    b = RIQUADRO // k
    r = max(2, int(math.ceil(raggio / k)))
    out = {n: [] for n in "PXLSvd"}
    attesi = 0
    for n_f, ((L, _f), O) in enumerate(zip(foto, filtrate)):
        E = _filtro(dis.dentro(rel + L, forma), O_LATO // k | 1)
        gx, gy = cv2.Sobel(E, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(E, cv2.CV_32F, 0, 1, ksize=3) / 8
        for y in range(r + 1, forma[0] - b - r, b // 2):
            for x in range(r + 1, forma[1] - b - r, b // 2):
                s = (slice(y, y + b), slice(x, x + b))
                T = E[s]
                if float((T > 0.08).mean()) < 0.02 or coperta[y - r:y + b + r, x - r:x + b + r].any():
                    continue
                attesi += 1
                zona = O[y - r:y + b + r, x - r:x + b + r]
                if float(zona.std()) < 1e-3:
                    continue
                M = cv2.matchTemplate(zona, T, cv2.TM_CCOEFF_NORMED)
                _mn, v, _a, (j, i) = cv2.minMaxLoc(M)
                if v < SOMIGLIA_MIN or j in (0, 2 * r) or i in (0, 2 * r):
                    continue
                du = j - r + _sub(M[i, j - 1], v, M[i, j + 1])
                dv = i - r + _sub(M[i - 1, j], v, M[i + 1, j])
                Jxx, Jxy, Jyy = float((gx[s] ** 2).sum()), float((gx[s] * gy[s]).sum()), float((gy[s] ** 2).sum())
                lam, V = np.linalg.eigh([[Jxx, Jxy], [Jxy, Jyy]])
                peso = np.sqrt(np.clip(lam / max(lam[1], 1e-12), 0, 1))
                peso[peso < 0.35] = 0.0  # lungo un tratto dritto non si vede scorrere niente
                pc = np.array([(x + b / 2) * k - 0.5, (y + b / 2) * k - 0.5])
                out["P"].append(pc + np.array([du, dv]) * k)
                out["X"].append(modello.img_to_bed(L, pc[None])[0])
                out["L"].append(L)
                out["S"].append((V * peso) @ V.T * min(1.0, (v - 0.25) / 0.4))
                out["v"].append(v)
                out["d"].append(n_f)
    return {n: np.array(v, float) for n, v in out.items()}, attesi


O_LATO = 60  # lato dello sfondo vicino (pixel della foto intera)


def _sub(a, b, c):
    d = a - 2 * b + c
    return 0.0 if abs(d) < 1e-9 else float(np.clip(0.5 * (a - c) / d, -0.5, 0.5))


# ------------------------------------------------------------------ 4) il modello nuovo
_NOMI = ("A", "t", "k1", "k2", "q", "g")
_PASSO = np.array([1e-3] * 4 + [1e-2] * 2 + [1e-4] * 2 + [1e-4] * 2 + [1e-4] * 2)


def _v(par):
    return np.concatenate([np.ravel(par[n]) for n in _NOMI]).astype(float)


def _par(v):
    return {"A": v[0:4].reshape(2, 2), "t": v[4:6], "k1": float(v[6]), "k2": float(v[7]), "q": v[8:10], "g": v[10:12]}


def _posa(v0, u):
    """Il modello v0 con la camera spostata nel supporto: rotazione u[2] (radianti) e scala 1 + u[3] attorno al laser,
    poi spostamento u[:2] (mm). La lente resta quella."""
    p = _par(v0)
    a, s = u[2], 1 + u[3]
    Q = s * np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    d = np.asarray(u[:2], float)
    return _v({**p, "A": Q @ p["A"] + np.outer(d, p["g"]), "t": Q @ p["t"] + d})


def _x(P, size):
    c = np.array([size[0] / 2.0, size[1] / 2.0])
    return (np.atleast_2d(P) - c) / (math.hypot(*size) / 2.0)


def _residui(v, D, size, mm_px, Jinv):
    """Scarti in pixel, già pesati per direzione: (N, 2)."""
    e = HG._rel(_par(v), _x(D["P"], size)) - (D["X"] - D["L"])
    return np.einsum("nij,nj->ni", D["S"], e @ Jinv.T)


def _minimi(f, u, passi, giri=12):
    """Gauss–Newton smorzato con pesi robusti. f(u) -> scarti (N, 2) già divisi per la loro incertezza."""
    lam = 1e-3

    def costo(r):
        n = np.hypot(r[:, 0], r[:, 1])
        return float(np.where(n < 2, n ** 2, 4 * n - 4).sum())

    r = f(u)
    c0 = costo(r)
    for _ in range(giri):
        n = np.maximum(np.hypot(r[:, 0], r[:, 1]), 1e-9)
        w = np.sqrt(np.minimum(1.0, 2.0 / n))[:, None]
        J = np.stack([((f(u + d) - r) * w).ravel() / s for s, d in zip(passi, np.diag(passi))], 1)
        A, b = J.T @ J, J.T @ (r * w).ravel()
        for _t in range(8):
            du = -np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-9), b)
            r2 = f(u + du)
            c2 = costo(r2) if np.all(np.isfinite(r2)) else np.inf
            if c2 < c0:
                break
            lam *= 8
        else:
            break
        fatto = c0 - c2 < 1e-6 * c0
        u, r, c0, lam = u + du, r2, c2, max(lam / 5, 1e-7)
        if fatto:
            break
    return u


def _incertezza(modello, X):
    """Quanto può sbagliare la calibrazione di adesso in un punto dell'immagine (mm); X normalizzate, 0 = centro."""
    rr = np.hypot(*X.T)
    q = modello.quality or {}
    if modello.method == "grid" and q.get("p95_mm"):
        return np.maximum(0.12, 0.8 * float(q["p95_mm"])) * (0.6 + 0.8 * rr)
    return 0.3 + 8.0 * rr ** 3  # calibrata col puntino: buona al centro, ai bordi anche 6 mm (misure del 7/12/2026)


def _calcola(v0, D, modello, mm_px, Jinv, lente=True):
    """Posizione della camera, poi (lente=True) tutto il modello tenuto vicino a quello di adesso dove non si misura."""
    size = modello.frame_size
    if not len(D["P"]):
        return v0
    posa = lambda u: _residui(_posa(v0, u), D, size, mm_px, Jinv) / RUMORE_PX  # noqa: E731
    u = _minimi(posa, np.zeros(4), np.array([1e-2, 1e-2, 1e-4, 1e-4]))
    v1 = _posa(v0, u)
    if not lente:
        return v1
    gx, gy = np.meshgrid(np.linspace(0.03, 0.97, 9) * size[0], np.linspace(0.03, 0.97, 6) * size[1])
    x = _x(np.stack([gx.ravel(), gy.ravel()], 1), size)
    atteso = HG._rel(_par(v1), x)
    # 54 punti ma solo 12 valori liberi: insieme non devono pesare più di quanto si sa davvero
    sigma = (_incertezza(modello, x) * math.sqrt(2 * len(x) / 12.0))[:, None]

    def tutto(z):
        v = v1 + z
        return np.vstack([_residui(v, D, size, mm_px, Jinv) / RUMORE_PX, (HG._rel(_par(v), x) - atteso) / sigma])

    v2 = v1 + _minimi(tutto, np.zeros(12), _PASSO)
    return v2 if np.all(np.isfinite(v2)) and HG.params_ok(_par(v2), size) else v1


def _pezzo_mosso(v0, D, size, mm_px, Jinv):
    """Lo scarto che resta (pixel, 95 %) se a spostarsi è stato il pezzo e non la camera: il disegno girato e spostato
    sul piano, camera com'era. Una camera urtata sbaglia allo stesso modo da ogni posizione della testa; un pezzo girato
    no, e questo li distingue. Un pezzo solo spostato, senza girare, è invece uguale a una camera spostata."""
    c = D["X"].mean(0)

    def scarti(u):
        a = u[2]
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        X = (D["X"] - c) @ R.T + c + u[:2]
        return _residui(v0, {**D, "X": X}, size, mm_px, Jinv) / RUMORE_PX

    return _p95(scarti(_minimi(scarti, np.zeros(3), np.array([1e-2, 1e-2, 1e-4])))) * RUMORE_PX


def _modello(v, vecchio):
    """Il modello con i valori v; tutto il resto (telecamera, modo di lettura, zone coperte…) è quello di prima."""
    p = _par(v)
    d = {**vecchio.to_dict(), "version": 2, "A": p["A"].tolist(), "t": p["t"].tolist(), "g": p["g"].tolist(),
         "k1": p["k1"], "k2": p["k2"], "q": p["q"].tolist()}
    m = HC.HeadModel.from_dict(d)
    m.thickness = vecchio.thickness
    m._refresh()
    return m


def _p95(r):
    return float(np.percentile(np.hypot(r[:, 0], r[:, 1]), 95)) if len(r) else float("nan")


# ------------------------------------------------------------------ telecamere molto diverse fra loro
def _alla_misura(modello):
    """(larghezza, altezza) a cui rimpicciolire le foto, o None. I riquadri, il filtro e le ricerche sono in pixel e
    tarati su 6–20 pixel per mm; una camera vicina o ad alta risoluzione ne ha anche 50–150: ogni riquadro vedrebbe
    meno di 2 mm, un pezzo di riga senza forma. Rimpicciolite, tutte le camere si misurano nelle stesse condizioni (e
    una da 8 megapixel ci mette un secondo invece di venti). Il modello è in coordinate normalizzate: non cambia."""
    w, h = modello.frame_size
    s = DENSITA_MAX * modello.mm_per_px()
    if not 0 < s < 1:
        return None
    n = max(160, int(w * s))
    for k in range(n, max(n - 40, 8), -1):  # la prima misura che tiene esatte le proporzioni
        if h * k % w == 0:
            return k, h * k // w
    return n, max(1, int(round(h * n / w)))


def _ridotto(modello, size):
    """Lo stesso modello per la foto rimpicciolita a size."""
    m = modello.copy()
    sx, sy = size[0] / modello.frame_size[0], size[1] / modello.frame_size[1]
    m.thickness = modello.thickness
    m.frame_size = (int(size[0]), int(size[1]))
    m.occluded = [[z[0] * sx, z[1] * sy, z[2] * sx, z[3] * sy, *z[4:]] for z in (modello.occluded or [])]
    if m._M is not None:
        m._M = m._M / sx
    m._refresh()
    return m


def misura(foto, tratti, modello):
    """foto: [((x, y) del laser sul piano, immagine BGR)]. tratti: (N, 4) tratti accesi, mm del piano. -> Esito."""
    size = _alla_misura(modello)
    if size is None:
        return _misura(foto, tratti, modello)
    w, h = modello.frame_size
    foto = [(L, cv2.resize(f, size, interpolation=cv2.INTER_AREA)) for L, f in foto
            if f is not None and (f.shape[1], f.shape[0]) == (w, h)]
    es = _misura(foto, tratti, _ridotto(modello, size))
    es.dati["misurata_a"] = list(size)
    if es.modello is not None:  # stessi valori, per la foto intera
        es.modello = _modello(_v(HG.model_params(es.modello)), modello)
    return es


def _misura(foto, tratti, modello):
    es = Esito()
    size = tuple(modello.frame_size)
    foto = [(np.asarray(L, float), f) for L, f in foto if f is not None and (f.shape[1], f.shape[0]) == size]
    es.n_foto = len(foto)
    if len(foto) < FOTO_MIN:
        return es.no("foto")
    P = _campioni(tratti)
    if len(P) < 8 or float(np.hypot(*np.ptp(P, axis=0))) < 8.0:
        return es.no("piccolo")
    # solo il disegno che le foto possono vedere: un lavoro grande non perde dettaglio
    t = np.asarray(tratti, float).reshape(-1, 4)
    Ls = np.array([L for L, _f in foto])
    w, h = size
    angoli = modello.img_to_bed(np.zeros(2), [[0, 0], [w, 0], [0, h], [w, h], [w / 2, 0], [w / 2, h], [0, h / 2], [w, h / 2]])
    lo, hi = Ls.min(0) + np.nanmin(angoli, 0) - 20, Ls.max(0) + np.nanmax(angoli, 0) + 20
    t = t[(np.maximum(t[:, 0], t[:, 2]) > lo[0]) & (np.minimum(t[:, 0], t[:, 2]) < hi[0])
          & (np.maximum(t[:, 1], t[:, 3]) > lo[1]) & (np.minimum(t[:, 1], t[:, 3]) < hi[1])]
    if not len(t):
        return es.no("piccolo")
    dis = _Disegno(t)
    mm_px = modello.mm_per_px()
    f = math.hypot(w, h) / 2.0
    _U, forma4 = _reti(size, 4)
    dati, W = _aggancio(dis, foto, modello, _coperta(modello, foto, forma4, 4))
    es.dati.update(dati)
    if W is None or dati["picco"] < PICCO_MIN:
        return es.no("non_visto")
    if dati["secondo"] > DOPPIO_MAX:
        return es.no("ripete")
    # il modello di partenza con l'aggancio: rel_nuovo(W p) = rel(p), cercato fra gli spostamenti della camera
    v0 = _v(HG.model_params(modello))
    gx, gy = np.meshgrid(np.linspace(0.1, 0.9, 7) * w, np.linspace(0.1, 0.9, 5) * h)
    G = np.stack([gx.ravel(), gy.ravel()], 1)
    D0 = {"P": G @ W[:, :2].T + W[:, 2], "X": modello.img_to_bed(np.zeros(2), G), "L": np.zeros((len(G), 2)),
          "S": np.repeat(np.eye(2)[None], len(G), 0)}
    Jinv = np.linalg.inv(modello.A / f)  # da mm a pixel, al centro: basta per pesare
    v = _calcola(v0, D0, modello, mm_px, Jinv, lente=False)
    k = 2
    _U2, forma2 = _reti(size, k)
    cop2 = _coperta(modello, foto, forma2, k)
    filtrate = [_filtro(cv2.resize(_grigio(g), (forma2[1], forma2[0]), interpolation=cv2.INTER_AREA), O_LATO // k | 1)
                for _L, g in foto]
    D, attesi = None, 0
    for giro, raggio in enumerate(RAGGI):
        D, attesi = _riquadri(dis, foto, filtrate, _modello(v, modello), cop2, raggio, k)
        es.n_riquadri = len(D["P"])
        if es.n_riquadri < RIQUADRI_MIN or es.n_riquadri < BUONI_MIN * attesi * (0.6 if giro == 0 else 1.0):
            es.dati["attesi"] = attesi
            return es.no("non_visto" if es.n_riquadri < 0.3 * attesi else "pochi")
        v = _calcola(v0, D, modello, mm_px, Jinv, lente=giro > 0)
    es.dati["attesi"], es.dati["somiglianza"] = attesi, float(np.median(D["v"]))
    if len(set(D["d"].astype(int))) < FOTO_MIN:
        return es.no("foto")
    # 5) controllo: a turno un quarto del disegno (celle di 12 mm del piano) resta fuori dal conto. Si prova prima il
    # modello più semplice (camera solo spostata nel supporto): misurato sui punti veri di una camera (rapporti EAB4 e
    # B02E), dove la lente era già giusta rifarla con un disegno piccolo peggiorava i bordi
    cella = np.floor(D["X"] / 12.0).astype(int)
    turno = (cella[:, 0] * 7 + cella[:, 1] * 3) % 4

    def controllo(lente):
        fuori = []
        for q in range(4):
            m = turno == q
            if m.any() and (~m).sum() >= 8:
                vq = _calcola(v0, {n: a[~m] for n, a in D.items()}, modello, mm_px, Jinv, lente)
                fuori.append(_residui(vq, {n: a[m] for n, a in D.items()}, size, mm_px, Jinv))
        return _p95(np.vstack(fuori)) * mm_px if fuori else float("nan")

    es.prima_mm = _p95(_residui(v0, D, size, mm_px, Jinv)) * mm_px
    zone = np.clip(np.floor(D["P"] / np.array([w / 3.0, h / 3.0])), 0, 2)
    n_zone = len({(int(a), int(b)) for a, b in zone})
    posa, tutto = controllo(False), controllo(True) if n_zone >= LENTE_ZONE else float("nan")
    lente = tutto <= LENTE_MEGLIO * posa and posa > max(GIA_BENE_PX * mm_px, GIA_BENE_MM)
    es.dati.update(zone=n_zone, solo_posa_mm=posa, con_lente_mm=tutto, lente=bool(lente))
    es.dopo_mm = tutto if lente else posa
    if not math.isfinite(es.dopo_mm):
        return es.no("pochi")
    v = _calcola(v0, D, modello, mm_px, Jinv, lente)
    nuovo = _modello(v, modello)
    es.spostata_mm = float(np.hypot(*(nuovo.center(np.zeros(2)) - modello.center(np.zeros(2)))))
    es.girata_gradi = float((nuovo.angle_deg() - modello.angle_deg() + 180) % 360 - 180)
    if es.prima_mm <= max(GIA_BENE_PX * mm_px, GIA_BENE_MM):
        es.bene = True
        return es
    pezzo = _pezzo_mosso(v0, D, size, mm_px, Jinv) * mm_px
    es.dati["se_il_pezzo_mm"] = pezzo
    if pezzo < MEGLIO * es.dopo_mm:
        return es.no("mosso")
    if es.dopo_mm > RESTO_MAX_MM or es.dopo_mm > MEGLIO * es.prima_mm:
        return es.no("non_meglio")
    nuovo.quality = {"model": "full" if lente else "posa", "p95_px": es.dopo_mm / mm_px, "p95_mm": es.dopo_mm, "n_fit": es.n_riquadri,
                     "da_lavoro": True}
    nuovo.created = time.strftime("%d/%m/%Y %H:%M")
    nuovo.rms_px, nuovo.rms_mm = es.dopo_mm / mm_px / 2, es.dopo_mm / 2
    es.modello, es.ok = nuovo, True
    return es
