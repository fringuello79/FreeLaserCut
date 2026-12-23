# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Calibrazione della camera del piano dai lavori fatti (funzione in prova).

A lavoro finito la camera ha fotografato il piano prima e dopo. Quello che è diventato più scuro è ciò che il laser
ha bruciato; FreeLaserCut sa esattamente dove l'ha comandato (i tratti accesi del lavoro, in mm del piano). Si
sovrappone il disegno a ciò che vede la camera, si misura lo scarto e si prepara una calibrazione nuova.

Come si sovrappone: si confrontano le zone bruciate (non punti), sulla foto raddrizzata in una griglia del piano.
1) spostamento di insieme con una correlazione dei bordi (regge le parti che mancano e una camera urtata di molto);
2) celle di 25 mm: ognuna misura da sola, con un allineamento locale, quanto resta da correggere; la correzione si
   stima dando a ogni cella lo stesso peso e lasciando fuori le celle che non tornano;
3) rifinitura d'insieme (prospettiva compresa), tenuta solo se le celle dicono che va meglio.
Il segno visto è di solito più largo del disegno (bruciatura, sfocatura): l'allargamento si misura e si mette nel
disegno, così non sposta la sovrapposizione.

Foto vere (vedi cambiato): la camera cambia da sola l'esposizione quando il braccio si sposta, e si compensa
misurandola sui riquadri rimasti uguali; il rumore si prende dai riquadri tranquilli; una riga incisa su legno
chiaro scurisce di pochi livelli e si vede a tratti, quindi si cerca anche ciò che si scurisce poco ma in modo
sottile rispetto allo sfondo vicino. Dove di una riga si vede solo un pezzo dritto, la cella misura lo spostamento
solo di traverso alla riga (vedi _celle, _stima_pesata).

Sfondo che cambia da solo (vedi cambiato, TRAMA): su un nido d'ape o una lamiera lucida i riflessi cambiano appena
si sposta il braccio. Dove già la foto di prima ha una trama fitta e contrastata, ciò che cambia senza essere disegno
non conta contro la misura e non entra nel primo aggancio.

Testa, braccio e ombre (vedi _coperto): in una delle due foto possono coprire parte del disegno. Ciò che si è
schiarito non è mai una bruciatura (lì c'era la testa o il braccio); una fascia scura larga da parte a parte, o una
macchia scura larga che non cade sulle parti larghe del disegno, è la testa, il braccio o la loro ombra. Quelle zone
non si confrontano; si dice quanta parte del disegno coprivano e oltre il 60 % non si propone niente.

Due modi:
- «posizione»: c'è già una calibrazione di questa camera. Lente e correzione restano quelle (sono della camera e
  non cambiano se la camera si sposta); si ritrova solo dove guarda la camera. Un lavoro piccolo basta a rimettere
  a posto una camera urtata.
- «da zero»: nessuna calibrazione. Il primo aggancio si cerca fra le 8 posizioni possibili (4 rotazioni, specchiato
  o no) del riquadro del lavoro; se due posizioni coincidono quasi allo stesso modo (disegno simmetrico) non si
  propone niente. Solo prospettiva (la lente da un lavoro solo non si impara): buona nella zona del lavoro.

Unità: bed = mm del piano (come la tela e l'anteprima), img = pixel della foto, ideale = pixel senza lente.
Qui non si scrive niente e non si muove niente: si restituisce solo un esito (vedi Esito). La calibrazione salvata
la sostituisce solo la persona, con «Usa questa» (vedi sostituisci/riprendi).
"""
import json
import math
import os
import time

import cv2
import numpy as np

from .. import camera_calib as CC

# soglie (pixel della foto, salvo dove detto)
MIN_SCURO_PX = 60  # pixel scuriti: sotto, non c'è abbastanza da misurare
SOGLIA_FINE_MIN = 3.5  # livelli di grigio (su 255): sotto, una riga sottile non si distingue dal fondo
LUCE_MAX = 0.25  # luminosità di insieme cambiata di più del 25 %: foto non confrontabili
MOSSA_PX = 1.5  # spostamento di insieme fra prima e dopo: camera o pezzo mossi
TESTA_MM = 30.0  # raggio della zona tolta comunque intorno al punto del laser, nelle due foto (il resto della
# testa, il braccio e le ombre si riconoscono dalla foto: vedi _coperto)
SPESSO_MM = 4.0  # una macchia scura più larga di così che non corrisponde al disegno è testa, braccio o ombra
SPESSO_PX_FOTO = 8.0  # …e mai più sottile di questi pixel della foto (telecamere con pochi pixel per millimetro)
SPESSO_CHIARO_MM = 3.0  # una zona schiarita più larga di così: lì prima c'era la testa o il braccio
ATTORNO_MM = 6.0  # margine intorno a ciò che copre (ombra, bordo sfocato)
POCO_VISIBILE = 0.35  # del disegno si deve vedere almeno questa parte, anche con le zone tutte d'accordo
COPERTO_MAX = 0.6  # disegno coperto per più di così: non si misura
CELLA_MM = 25.0  # scarto per zona: celle di questo lato
TRAMA = 15.0  # sfondo «mosso»: nella foto di prima i grigi variano più di così (scarto tipo) nel giro di 4–5 mm
SCARTO_MIN_MM = 0.3  # se la calibrazione di adesso sposta i segni meno di così (dappertutto), niente da cambiare
GRANDE_MM = 5.0  # oltre: avviso (un pezzo spostato dopo il lavoro sembra una camera urtata)
SPOSTA_MAX_MM = 40.0  # camera urtata: si cerca uno spostamento di insieme fino a questi mm
# calibrazione di partenza «grossolana» (fatta guardando la testa, vedi autocal_testa): il segno può stare lontano
# anche 8 cm da dove lo mette la calibrazione, e il disegno appare più grande o più piccolo di qualche punto su cento
SPOSTA_GROSSA_MM = 80.0
MARGINE_GROSSA_MM = 90.0
PASSO_SCALA = 0.02
# 0.23.19 (B1, 21/12): partendo da una calibrazione approssimata lontana dal vero il disegno non si ritrova dove lo si
# aspetta, e ciò che si è scurito altrove sembra «testa»: il motivo vero è la calibrazione di partenza, non la testa
MOTIVO_GROSSA = ("non ritrovo il disegno nella foto: la calibrazione approssimata di partenza è troppo lontana dal "
                 "vero. Rifai la calibrazione (meglio con un fondo uniforme sul piano e buona luce) oppure usa uno "
                 "degli altri modi di calibrare")
MOTIVO_COPERTO = ("la testa o il braccio coprono gran parte del disegno: per misurare, a fine lavoro la testa deve "
                  "andare fuori dall'inquadratura (per esempio al parcheggio)")
PARI = 0.9  # da zero: un secondo aggancio diverso con almeno il 90 % della somiglianza del primo = ambiguo


class Esito:
    """Risultato della misura. ok=False: nessuna proposta, motivo dice perché (frase per la persona)."""

    def __init__(self):
        self.ok = False
        self.motivo = ""
        self.modo = ""  # "posizione" | "da zero"
        self.proposta = None  # CameraModel | None
        self.fiducia = ""  # "alta" | "media" | "bassa"
        self.n_punti = 0  # punti del bordo del disegno usati
        self.agganciati = 0.0  # frazione del disegno che trova il segno nella foto
        self.spiegati = 0.0  # frazione di ciò che è cambiato nella foto spiegata dal disegno
        self.prima_mm = None  # errore della calibrazione di adesso su questo lavoro (rms, mm); None in «da zero»
        self.dopo_mm = None  # errore della proposta (rms, mm)
        self.scarto = None  # (dx, dy) medio in mm: dove la calibrazione di adesso mette i segni rispetto al disegno
        self.scarto_max = None  # mm
        self.zone = []  # [(x, y, dx, dy)]: centro della cella e scarto misurato lì con la calibrazione di adesso, mm
        self.zona = None  # (x, y, w, h) mm: dove si è misurato (lì la proposta è affidabile)
        self.ppm = None  # pixel della foto per mm, nella zona del lavoro
        self.avvisi = []  # frasi in più (non bloccanti): (testo con {0}…, valori…), da tradurre con tr(testo, *valori)
        self.punti = None  # bordo del disegno in mm del piano (per mostrarlo sulla foto; non va nel registro)
        self.dati = {}  # numeri per il registro (niente foto, niente disegni)

    def frasi(self):
        """Gli avvisi in italiano (le finestre li traducono con tr)."""
        return [t[0].format(*t[1:]) for t in self.avvisi]

    def per_registro(self):
        d = {"ok": self.ok, "modo": self.modo, "fiducia": self.fiducia, "n_punti": self.n_punti,
             "agganciati": round(self.agganciati, 3), "spiegati": round(self.spiegati, 3),
             "prima_mm": _r(self.prima_mm), "dopo_mm": _r(self.dopo_mm),
             "scarto": None if self.scarto is None else [_r(v) for v in self.scarto], "scarto_max": _r(self.scarto_max),
             "zona": None if self.zona is None else [_r(v) for v in self.zona], "ppm": _r(self.ppm),
             "motivo": self.motivo if not self.ok else ""}
        d.update(self.dati)
        return d


def _r(v, n=3):
    return None if v is None else round(float(v), n)


# ------------------------------------------------------------------ il disegno: tratti accesi, in mm del piano
def tratti_accesi(segs, dx=0.0, dy=0.0):
    """Dai movimenti dell'anteprima (x0, y0, x1, y1, S, brucia, feed) i tratti col laser acceso, spostati sul piano."""
    s = np.asarray(segs, float).reshape(-1, 7) if segs is not None and len(segs) else np.zeros((0, 7))
    b = s[s[:, 5] > 0][:, 0:4].copy() if len(s) else np.zeros((0, 4))
    b[:, [0, 2]] += dx
    b[:, [1, 3]] += dy
    return b[np.all(np.isfinite(b), axis=1)]


class Griglia:
    """Raster del piano: pixel (colonna j, riga i) ↔ mm (x0 + j / ppm, y0 + i / ppm). Righe verso Y crescente."""

    def __init__(self, x0, y0, ppm, w, h):
        self.x0, self.y0, self.ppm, self.w, self.h = float(x0), float(y0), float(ppm), int(w), int(h)
        self.mosso = None  # maschera in pixel della foto: sfondo che cambia da solo (vedi cambiato), se si conosce

    @classmethod
    def attorno(cls, tratti, margine_mm=8.0, ppm=8.0, max_lato=1600):
        t = np.asarray(tratti, float).reshape(-1, 4)
        xs, ys = np.concatenate([t[:, 0], t[:, 2]]), np.concatenate([t[:, 1], t[:, 3]])
        x0, y0 = xs.min() - margine_mm, ys.min() - margine_mm
        w, h = xs.max() + margine_mm - x0, ys.max() + margine_mm - y0
        ppm = min(float(ppm), max_lato / max(w, h, 1.0))
        return cls(x0, y0, ppm, int(math.ceil(w * ppm)) + 1, int(math.ceil(h * ppm)) + 1)

    def S(self):
        """Matrice 3 × 3 da pixel della griglia a mm del piano."""
        return np.array([[1 / self.ppm, 0, self.x0], [0, 1 / self.ppm, self.y0], [0, 0, 1]], float)

    def punti(self):
        jj, ii = np.meshgrid(np.arange(self.w, dtype=float), np.arange(self.h, dtype=float))
        return np.stack([self.x0 + jj.ravel() / self.ppm, self.y0 + ii.ravel() / self.ppm], axis=1)


def maschera_attesa(tratti, larghezza_mm=0.3, chiudi_mm=0.6, griglia=None):
    """Raster del disegno bruciato nel sistema del piano: (maschera uint8 0/255, Griglia).
    Le righe fitte di un riempimento si chiudono in una zona piena (come la vede la camera)."""
    t = np.asarray(tratti, float).reshape(-1, 4)
    if not len(t):
        return None, None
    g = griglia or Griglia.attorno(t)
    m = np.zeros((g.h, g.w), np.uint8)
    k = g.ppm * 16.0  # coordinate a 1/16 di pixel; il centro del pixel sta sulla coordinata intera
    p = np.round(np.stack([(t[:, 0] - g.x0) * k, (t[:, 1] - g.y0) * k, (t[:, 2] - g.x0) * k, (t[:, 3] - g.y0) * k],
                          axis=1)).astype(np.int64)
    sp = max(1, int(round(larghezza_mm * g.ppm)))
    for a, b, c, d in p:
        cv2.line(m, (int(a), int(b)), (int(c), int(d)), 255, sp, cv2.LINE_8, 4)
    kc = int(round(chiudi_mm * g.ppm))
    if kc >= 2:
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kc | 1, kc | 1)))
    return m, g


def _distanza_firmata(mask):
    """Distanza (pixel) dal bordo: positiva dentro il segno, negativa fuori."""
    dentro = cv2.distanceTransform((mask > 0).astype(np.uint8), cv2.DIST_L2, 5)
    fuori = cv2.distanceTransform((mask == 0).astype(np.uint8), cv2.DIST_L2, 5)
    return dentro - fuori


def _modello(sdf, largo_px):
    """Il disegno come la camera vede il segno: bordo morbido, allargato di largo_px per parte."""
    return np.clip(sdf + largo_px + 0.5, 0.0, 1.0).astype(np.float32)


def _tipo_per(mask, g):
    """Quanti gradi di libertà regge un lavoro: dipende da quanto è largo nelle due direzioni principali (mm) e da
    quanto riempie il suo riquadro (due gruppi di segni lontani non reggono una prospettiva)."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 8:
        return "sposta"
    P = np.stack([xs / g.ppm, ys / g.ppm], axis=1)
    c = P - P.mean(axis=0)
    _, vec = np.linalg.eigh(np.cov(c.T))
    proi = c @ vec
    corto, lungo = sorted(float(v) for v in (np.ptp(proi[:, 0]), np.ptp(proi[:, 1])))
    if lungo < 20.0:
        return "sposta"
    if corto < 20.0 or lungo < 60.0:
        return "simile"
    # riquadro del piano diviso in 3 × 3: quante parti hanno segni
    q = np.floor((P - P.min(axis=0)) / (np.ptp(P, axis=0) + 1e-9) * 2.999).astype(int)
    piene = len(set(map(tuple, q)))
    if corto < 80.0 or piene < 7:
        return "affine" if piene >= 4 else "simile"
    return "prospettiva"


_MOTO = {"sposta": cv2.MOTION_TRANSLATION, "simile": cv2.MOTION_EUCLIDEAN, "affine": cv2.MOTION_AFFINE,
         "prospettiva": cv2.MOTION_HOMOGRAPHY}


# ------------------------------------------------------------------ la foto: che cosa è cambiato
def _grigio(f):
    f = np.asarray(f)
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
    return cv2.GaussianBlur(g.astype(np.float32), (0, 0), 1.0)


def cambiato(prima, dopo):
    """(maschera di ciò che si è scurito, info) oppure (None, motivo). info["scuro"]: quanto si è scurito ogni pixel
    (0…1), info["chiaro"]: maschera di ciò che si è schiarito. La luce generale si pareggia; uno spostamento di tutta la foto (camera o pezzo mossi) ferma la misura."""
    if prima is None or dopo is None:
        return None, "manca la foto di prima o di dopo"
    if np.asarray(prima).shape != np.asarray(dopo).shape:
        return None, "le due foto hanno misure diverse"
    a, b = _grigio(prima), _grigio(dopo)
    if float(np.median(a)) < 8 or float(np.median(b)) < 8:
        return None, "foto troppo scura"
    # la camera regola da sola l'esposizione: quando il braccio si sposta, tutta la foto può scurirsi o schiarirsi
    pend, quota, n_buoni = _luce(a, b)
    gain = (pend * 128.0 + quota) / 128.0  # come cambia un grigio medio
    if abs(gain - 1.0) > LUCE_MAX:
        return None, "la luce è cambiata troppo fra prima e dopo"
    # si riporta «dopo» alla luce di «prima»; dove la foto è bruciata dalla luce (bianco pieno) l'esposizione non
    # si vede e la correzione non si applica
    peso = np.clip((np.maximum(a, b) - 230.0) / 20.0, 0.0, 1.0)
    b = (1.0 - peso) * ((b - quota) / pend) + peso * b
    # spostamento di insieme: correlazione di fase su una copia ridotta (il fondo pesa molto più dei segni)
    sc = min(1.0, 640.0 / max(a.shape))
    a_s = cv2.resize(a, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if sc < 1.0 else a
    b_s = cv2.resize(b, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA) if sc < 1.0 else b
    win = cv2.createHanningWindow(a_s.shape[::-1], cv2.CV_32F)
    (sx, sy), resp = cv2.phaseCorrelate(a_s, b_s, win)
    mossa = math.hypot(sx, sy) / sc
    if resp > 0.15 and mossa > MOSSA_PX:
        return None, "la camera o il pezzo si sono mossi fra prima e dopo"
    d = a - b
    # Due modi di «scurirsi», con due soglie:
    # - netto e largo (riempimenti, ma anche testa, braccio, ombre): differenza assoluta, con il rumore preso dai
    #   riquadri tranquilli della foto (un braccio che si sposta cambia un terzo dell'immagine: non è rumore);
    # - sottile e debole (una riga incisa su legno chiaro scurisce anche solo di pochi livelli): differenza tolto lo
    #   sfondo che cambia lentamente (luce, esposizione, ombre larghe), con il rumore misurato lì vicino.
    rum_blocchi = _rumore_a_blocchi(d)
    rum = float(np.percentile(rum_blocchi, 25)) + 1e-3
    soglia = max(10.0, 5.0 * rum)
    k = max(15, int(round(0.013 * max(d.shape)))) | 1
    sfondo = cv2.medianBlur(np.clip(d + 128.0, 0, 255).astype(np.uint8), k).astype(np.float32) - 128.0
    fine_ = d - sfondo
    rum_loc = cv2.resize(_rumore_a_blocchi(fine_), (d.shape[1], d.shape[0]), interpolation=cv2.INTER_LINEAR)
    soglia_fine = np.maximum(SOGLIA_FINE_MIN, 5.0 * cv2.GaussianBlur(rum_loc, (0, 0), 8.0))
    m = ((d > soglia) | (fine_ > soglia_fine)).astype(np.uint8)
    # il rumore dà pixel isolati: si tolgono i gruppetti piccoli. Niente «apertura»: una riga sottile vista dalla
    # camera è larga anche un pixel solo e sparirebbe a tratti
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros(n, np.uint8)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 4
    m = keep[lab]
    scuro = np.clip((np.maximum(d / soglia, fine_ / soglia_fine) - 0.5) / 4.0, 0.0, 1.0).astype(np.float32)
    # ciò che si è schiarito non è mai una bruciatura: è dove testa o braccio stavano in una delle due foto
    chiaro = cv2.morphologyEx((-d > soglia).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    # Sfondo «mosso»: dove già nella foto di prima c'è una trama fitta e contrastata (nido d'ape, griglie, lamiere
    # lucide) i riflessi cambiano da soli appena si sposta il braccio o cambia l'esposizione. Lì un cambiamento che
    # non è disegno non dice niente sul lavoro, e non deve togliere fiducia alla misura.
    kt = max(5, int(round(0.006 * max(a.shape)))) | 1  # circa 4–5 mm con una camera che guarda tutto il piano
    media = cv2.blur(a, (kt, kt))
    mosso = (cv2.blur(a * a, (kt, kt)) - media * media > TRAMA * TRAMA).astype(np.uint8)
    return m, {"soglia": soglia, "rumore": rum, "soglia_fine": float(np.median(soglia_fine)), "luce": gain,
               "mossa_px": mossa, "scuro_px": int(m.sum()), "chiaro_px": int(chiaro.sum()),
               "scuro_su_mosso_px": int((m & mosso).sum()), "scuro": scuro, "chiaro": chiaro, "mosso": mosso}


def _blocchi(x, lato=32):
    h, w = x.shape
    hb, wb = max(1, h // lato), max(1, w // lato)
    bl = x[:hb * lato, :wb * lato] if h >= lato and w >= lato else cv2.resize(x, (wb * lato, hb * lato))
    return bl.reshape(hb, lato, wb, lato).transpose(0, 2, 1, 3).reshape(hb, wb, lato * lato)


def _luce(a, b):
    """Come è cambiata la luce fra le due foto: dopo ≈ pendenza × prima + quota, misurato sui riquadri che mostrano
    la stessa cosa (stesso disegno dentro il riquadro, oppure tutti e due lisci) e non sono bruciati dalla luce.
    Ritorna (pendenza, quota, riquadri usati); senza abbastanza riquadri: rapporto delle mediane."""
    A, B = _blocchi(a), _blocchi(b)
    ma, mb = A.mean(axis=2), B.mean(axis=2)
    Ac, Bc = A - ma[..., None], B - mb[..., None]
    va, vb = (Ac ** 2).mean(axis=2), (Bc ** 2).mean(axis=2)
    cor = (Ac * Bc).mean(axis=2) / np.sqrt(va * vb + 1e-6)
    buoni = (ma > 25) & (ma < 225) & (mb > 25) & (mb < 225) & ((cor > 0.9) | ((va < 16) & (vb < 16)))
    x, y = ma[buoni].astype(float), mb[buoni].astype(float)
    if len(x) < 30 or float(np.ptp(x)) < 30:
        g = float(np.median(b)) / max(float(np.median(a)), 1.0)
        return g, 0.0, int(len(x))
    tieni = np.ones(len(x), bool)
    pend, quota = 1.0, 0.0
    for _ in range(4):  # retta ai minimi quadrati, scartando i riquadri che non le stanno vicino (parti coperte)
        pend, quota = np.polyfit(x[tieni], y[tieni], 1)
        res = y - (pend * x + quota)
        lim = max(3.0, 2.5 * 1.4826 * float(np.median(np.abs(res[tieni] - np.median(res[tieni])))))
        nuovi = np.abs(res) <= lim
        if nuovi.sum() < 20 or np.array_equal(nuovi, tieni):
            break
        tieni = nuovi
    if not 0.5 <= pend <= 2.0:
        return float(np.median(b)) / max(float(np.median(a)), 1.0), 0.0, int(tieni.sum())
    return float(pend), float(quota), int(tieni.sum())


def _rumore_a_blocchi(x, lato=32):
    """Rumore (deviazione robusta) in ogni riquadro di lato × lato pixel: matrice piccola, una cella per riquadro."""
    bl = _blocchi(x, lato)
    med = np.median(bl, axis=2, keepdims=True)
    return (1.4826 * np.median(np.abs(bl - med), axis=2)).astype(np.float32)


# ------------------------------------------------------------------ trasformazioni
def _stima(A, B, tipo):
    """Trasformazione 3 × 3 da A a B (N × 2), ai minimi quadrati: "sposta", "simile", "affine", "prospettiva".
    Con pochi punti si scende a una trasformazione più semplice."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    T = np.eye(3)
    if tipo == "sposta" or len(A) < 2:
        T[:2, 2] = (B - A).mean(axis=0)
        return T
    if tipo == "simile" or len(A) < 3:
        ma, mb = A.mean(axis=0), B.mean(axis=0)
        za, zb = (A - ma) @ [1, 1j], (B - mb) @ [1, 1j]
        den = float((np.abs(za) ** 2).sum())
        c = complex((np.conj(za) * zb).sum() / den) if den > 1e-9 else 1.0
        if tipo != "simile":
            c = c / abs(c) if abs(c) > 1e-9 else 1.0  # con 2 punti: solo rotazione e spostamento
        T[:2, :2] = [[c.real, -c.imag], [c.imag, c.real]]
        T[:2, 2] = mb - T[:2, :2] @ ma
        return T
    if tipo == "affine" or len(A) < 5:
        X = np.hstack([A, np.ones((len(A), 1))])
        sol, *_ = np.linalg.lstsq(X, B, rcond=None)
        T[:2, :] = sol.T
        return T
    Hm, _ = cv2.findHomography(A.astype(np.float64), B.astype(np.float64), 0)
    return Hm if Hm is not None and np.all(np.isfinite(Hm)) else _stima(A, B, "affine")


def _applica(T, P):
    P = np.asarray(P, float)
    if not len(P):
        return P.reshape(0, 2)
    return cv2.perspectiveTransform(P.reshape(-1, 1, 2), np.asarray(T, float)).reshape(-1, 2)


def _ecc(modello, foto, W0, tipo, maschera=None, livelli=(2.0, 1.0)):
    """Allinea il disegno (modello, nella griglia) alla foto: W con foto(W x) ≈ modello(x). Ritorna (cc, W) o
    (0, None) se non converge. Prima a risoluzione ridotta e sfocata (arriva da più lontano), poi piena (precisione).
    Un livello che non converge si salta e si riparte da dove si era."""
    W = _a3(np.asarray(W0, float))
    moto = _MOTO[tipo]
    cc, riusciti = 0.0, 0
    for liv in livelli:
        S = np.diag([1 / liv, 1 / liv, 1.0])
        if liv > 1.0:
            mo = cv2.GaussianBlur(cv2.resize(modello, None, fx=1 / liv, fy=1 / liv, interpolation=cv2.INTER_AREA),
                                  (0, 0), 1.5)
            fo = cv2.GaussianBlur(cv2.resize(foto, None, fx=1 / liv, fy=1 / liv, interpolation=cv2.INTER_AREA),
                                  (0, 0), 1.5)
            ma = None if maschera is None else cv2.resize(maschera, (mo.shape[1], mo.shape[0]),
                                                          interpolation=cv2.INTER_NEAREST)
        else:
            mo, fo, ma = modello, foto, maschera
        Wl = S @ W @ np.linalg.inv(S)
        Wl = Wl.astype(np.float32) if moto == cv2.MOTION_HOMOGRAPHY else Wl[:2].astype(np.float32).copy()
        try:
            c, Wl = cv2.findTransformECC(mo, fo, Wl, moto,
                                         (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), ma, 5)
        except cv2.error:
            continue
        cc, riusciti = float(c), riusciti + 1
        W = np.linalg.inv(S) @ _a3(Wl) @ S
    if not riusciti or livelli[-1] == 1.0 and riusciti and cc <= 0.0:
        return 0.0, None
    return cc, W


def _a3(W):
    W = np.asarray(W, float)
    if W.shape == (2, 3):
        W = np.vstack([W, [0, 0, 1]])
    return W


# ------------------------------------------------------------------ la misura
def misura(prima, dopo, tratti, bed, modello=None, teste=(), spessore_mm=None, grossolana=None):
    """Come _misura; se il confronto diretto fra le due foto non basta (luce diversa, bianco pieno, partenza molto
    lontana, pezzi del disegno non incisi o coperti) si riprova con le righe che si vedono (core/autocal_figure.py)."""
    es = _misura(prima, dopo, tratti, bed, modello, teste, spessore_mm, grossolana)
    bene = es.scarto_max is not None and es.scarto_max < SCARTO_MIN_MM
    if "mossi" in es.motivo or es.ok or bene or modello is None or dopo is None or not len(tratti):
        return es
    if tuple(modello.frame_size) != (dopo.shape[1], dopo.shape[0]) or prima is None or prima.shape != dopo.shape:
        return es
    try:
        e2 = _con_le_righe(prima, dopo, tratti, bed, modello, teste, spessore_mm, grossolana)
    except (cv2.error, ValueError, np.linalg.LinAlgError, IndexError) as exc:
        es.dati["righe"] = "errore: " + str(exc)[:80]
        return es
    if e2.ok or (e2.scarto_max is not None and e2.scarto_max < SCARTO_MIN_MM):
        e2.dati["prima_strada"] = es.motivo
        return e2
    es.dati.update({k: v for k, v in e2.dati.items() if k.startswith("figure_")})
    return es


def _con_le_righe(prima, dopo, tratti, bed, modello, teste, spessore_mm, grossolana):
    from . import autocal_figure as AF

    m, forza, cieca = AF.segni_locali(prima, dopo)
    W, dati = AF.aggancia(m, modello, tratti, cieca, bool(grossolana), forza)
    if W is None:
        es = Esito()
        es.motivo = "nella foto non si vedono abbastanza segni del lavoro"
        es.dati.update(dati)
        return es
    if (dati.get("figure_piano_mm") or 0.0) > PIANO_INCERTO_MM:
        es = Esito()
        es.motivo = "il disegno è troppo piccolo per misurare"
        es.dati.update(dati)
        return es
    info = {"soglia": 0.0, "rumore": 0.0, "scuro_px": int(m.sum()), "scuro": forza, "chiaro": np.zeros_like(m), "mosso": cieca}
    es = _misura(prima, dopo, tratti, bed, modello, teste, spessore_mm, grossolana, (m, info), W)
    es.dati.update(dati)
    es.dati["righe"] = True
    return es


PIANO_INCERTO_MM = 12.0  # calibrazione approssimata: se il lavoro lascia più dubbi di così sugli angoli del piano, non si usa
RIGHE_ATTORNO_MM = 12.0  # con le righe già riconosciute si guarda solo vicino al disegno


def _misura(prima, dopo, tratti, bed, modello=None, teste=(), spessore_mm=None, grossolana=None, segni=None, seme=None):
    """prima, dopo: foto BGR della camera del piano (stessa camera, stessa posizione).
    tratti: (N, 4) tratti accesi in mm del piano (tratti_accesi). bed: (larghezza, profondità) mm.
    modello: calibrazione di adesso (CameraModel) o None. teste: posizioni della testa sul piano (mm) nelle due foto.
    grossolana: None, oppure {"nadir": (x, y), "scala_max": …, "scala_min": … (se manca 0)} se la calibrazione di adesso è quella grossolana
    fatta guardando la testa: allora il primo aggancio cerca più lontano e cerca anche la scala attorno al nadir.
    segni: (maschera, info) al posto del confronto fra le due foto; seme: dove cade il disegno, se si sa già.
    Non scrive niente: ritorna un Esito."""
    es = Esito()
    es.dati = {"spessore_mm": _r(spessore_mm, 2), "risoluzione": None, "data": time.strftime("%Y-%m-%d %H:%M")}
    m, info = cambiato(prima, dopo) if segni is None else segni
    if m is None:
        es.motivo = info
        return es
    h, w = m.shape
    es.dati["risoluzione"] = [w, h]
    scuro, chiaro, mosso = info.pop("scuro"), info.pop("chiaro"), info.pop("mosso")
    es.dati["foto"] = {k: _r(v) for k, v in info.items()}
    t = np.asarray(tratti, float).reshape(-1, 4)
    if not len(t):
        es.motivo = "nel lavoro non ci sono tratti col laser acceso"
        return es
    if int(m.sum()) < MIN_SCURO_PX:
        es.motivo = "nella foto non si vedono abbastanza segni del lavoro"
        return es
    if modello is None:
        grossolana = None
    att, g = maschera_attesa(t, griglia=Griglia.attorno(t, margine_mm=MARGINE_GROSSA_MM) if grossolana else None)
    g.mosso = mosso if modello is not None else None  # «da zero» lavora su una foto già raddrizzata: lì non vale
    ys, xs = np.nonzero(att)
    if len(xs) < 20:
        es.motivo = "il disegno è troppo piccolo per misurare"
        return es
    es.zona = (g.x0 + xs.min() / g.ppm, g.y0 + ys.min() / g.ppm, (xs.max() - xs.min()) / g.ppm,
               (ys.max() - ys.min()) / g.ppm)
    tipo = _tipo_per(att, g)
    es.dati["correzione"] = tipo
    es.punti = _bordo_bed(att, g)
    if modello is not None and tuple(modello.frame_size) != (w, h):
        es.avvisi.append(("la calibrazione di adesso è di un'altra risoluzione: rifaccio da zero",))
        modello = None
    # la testa non conta: zona coperta intorno a dove si trovava, nelle due foto
    libera = np.full((g.h, g.w), 255, np.uint8)
    for hx, hy in (teste or ()):
        cv2.circle(libera, (int(round((hx - g.x0) * g.ppm)), int(round((hy - g.y0) * g.ppm))),
                   int(round(TESTA_MM * g.ppm)), 0, -1)
    sdf = _distanza_firmata(att)
    if modello is not None:
        _posizione(es, m, scuro, chiaro, att, sdf, g, tipo, modello, libera, grossolana, seme)
    else:
        _da_zero(es, m, scuro, chiaro, att, sdf, g, tipo, tuple(bed), (w, h), libera)
    return es


def _disco(mm, g):
    d = max(3, int(round(mm * g.ppm))) | 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d))


def _coperto(libera0, scuro_r, chiaro_r, g, att_largo=None):
    """Dove testa, braccio o la loro ombra coprono il piano in una delle due foto: lì non si confronta.
    libera0: maschera di partenza sulla griglia (255 = si può confrontare; già senza i cerchi della testa).
    scuro_r, chiaro_r: ciò che si è scurito / schiarito, raddrizzato sulla griglia (0/1).
    att_largo: il disegno come lo vede la camera, sulla stessa griglia (None finché non si sa dove cade).
    Regole: (1) una zona schiarita larga non è una bruciatura; (2) una fascia scura larga che attraversa tutta la
    griglia non è il lavoro (il lavoro sta dentro, con il margine); (3) una macchia scura larga che per più di metà
    non cade sulle parti larghe del disegno non è il lavoro. Ritorna la maschera nuova (255 = si può confrontare)."""
    occ = cv2.morphologyEx((chiaro_r > 0).astype(np.uint8), cv2.MORPH_OPEN, _disco(SPESSO_CHIARO_MM, g))
    # 0.23.19 (21/12): «largo» va misurato con il metro della telecamera. Con pochi pixel per millimetro anche una
    # riga sottile appare larga 5–6 pixel della foto (3–4 mm a 1,6 px/mm) e veniva presa per testa o braccio: la
    # soglia non scende mai sotto 8 pixel della foto. Sopra 2 px/mm (il B1 vero: 2,4–2,7) resta 4 mm come prima.
    ppm_foto = float(getattr(g, "ppm_foto", 0.0) or 0.0)
    spesso = max(SPESSO_MM, SPESSO_PX_FOTO / ppm_foto) if ppm_foto > 0 else SPESSO_MM
    sp = cv2.morphologyEx((scuro_r > 0).astype(np.uint8), cv2.MORPH_OPEN, _disco(spesso, g))
    n, lab, st, _ = cv2.connectedComponentsWithStats(sp, 8)
    att_sp = None
    if att_largo is not None:
        att_sp = cv2.dilate(cv2.morphologyEx((att_largo > 0).astype(np.uint8), cv2.MORPH_OPEN,
                                             _disco(0.75 * SPESSO_MM, g)), _disco(2 * ATTORNO_MM, g))
    for k in range(1, n):
        x, y, w, h = (int(v) for v in st[k, :4])
        fascia = (x <= 1 and x + w >= g.w - 1) or (y <= 1 and y + h >= g.h - 1)
        if not fascia and att_sp is None:
            continue
        comp = lab == k
        if fascia or float(att_sp[comp].mean()) < 0.5:
            occ[comp] = 1
    if occ.any():
        occ = cv2.dilate(occ, _disco(2 * ATTORNO_MM, g))
    lib = libera0.copy()
    lib[occ > 0] = 0
    return lib


def _quanto_coperto(att, libera):
    tot = int((att > 0).sum())
    return 1.0 - float(((att > 0) & (libera > 0)).sum()) / tot if tot else 0.0


def _rettifica(img, model_bed_to_img, g, interp=cv2.INTER_LINEAR, passo=4):
    """La foto vista dall'alto sulla griglia, secondo un modello (funzione mm → pixel). La mappa si calcola ogni
    passo pixel e si interpola (la corrispondenza è liscia: l'errore resta sotto il centesimo di pixel)."""
    hc, wc = (g.h - 1) // passo + 2, (g.w - 1) // passo + 2
    jj, ii = np.meshgrid(np.arange(wc, dtype=float) * passo, np.arange(hc, dtype=float) * passo)
    P = model_bed_to_img(np.stack([g.x0 + jj.ravel() / g.ppm, g.y0 + ii.ravel() / g.ppm], axis=1))
    # da griglia rada a piena: il punto rado k sta sul pixel pieno k × passo
    xs = (np.arange(g.w, dtype=np.float32) / passo).astype(np.float32)
    ys = (np.arange(g.h, dtype=np.float32) / passo).astype(np.float32)
    gx, gy = np.meshgrid(xs, ys)
    mx = cv2.remap(P[:, 0].reshape(hc, wc).astype(np.float32), gx, gy, cv2.INTER_LINEAR)
    my = cv2.remap(P[:, 1].reshape(hc, wc).astype(np.float32), gx, gy, cv2.INTER_LINEAR)
    return cv2.remap(img, mx, my, interp, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def _largo(m_rett, att, libera, g):
    """Di quanto (mm per parte) il segno visto è più largo del disegno: area in più ÷ lunghezza del bordo."""
    fascia = cv2.dilate(att, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(6 * g.ppm) | 1,) * 2)) > 0
    sel = fascia & (libera > 0)
    a_vista = float((m_rett[sel] > 0).sum())
    a_att = float((att[sel] > 0).sum())
    bordo = float(((att - cv2.erode(att, np.ones((3, 3), np.uint8))) > 0)[sel].sum())
    if bordo < 10:
        return 0.0
    return float(np.clip((a_vista - a_att) / bordo / g.ppm, -0.5, 1.5))


def _misure(scuro, m, att, sdf, g, libera, bed_to_img, largo_mm):
    """Il disegno messo sulla foto con un modello: (agganciati, spiegati, celle).
    celle: [(x, y, dx, dy)] mm, spostamento che resta in ogni cella di CELLA_MM dove il disegno ha segni in tutte e
    due le direzioni (misurato con un allineamento locale: è quanto il segno vero sta lontano dal disegno lì)."""
    m_r = _rettifica(m * 255, bed_to_img, g, cv2.INTER_NEAREST) > 0
    att_l = (sdf + largo_mm * g.ppm) > 0
    tol = max(1, int(round(0.4 * g.ppm)))
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tol + 1,) * 2)
    lib = libera > 0
    vicino_vista = cv2.dilate(m_r.astype(np.uint8), ker) > 0
    vicino_att = cv2.dilate(att_l.astype(np.uint8), ker) > 0
    n_att = int((att_l & lib).sum())
    # ciò che cambia senza essere disegno conta contro, ma non dove lo sfondo cambia da solo (vedi cambiato)
    vista = m_r & lib
    if g.mosso is not None:
        vista &= vicino_att | ~(_rettifica(g.mosso * 255, bed_to_img, g, cv2.INTER_NEAREST) > 0)
    n_vista = int(vista.sum())
    agg = float((att_l & lib & vicino_vista).sum()) / n_att if n_att else 0.0
    spi = float((m_r & lib & vicino_att).sum()) / n_vista if n_vista else 0.0
    return agg, spi, _celle(_rettifica(scuro, bed_to_img, g), _modello(sdf, largo_mm * g.ppm), g, libera)


def _celle(r_scuro, mo, g, libera, lato_mm=CELLA_MM):
    """Ogni cella: (x, y, dx, dy, M). (dx, dy) mm è lo spostamento trovato lì; M (2 × 2) dice in che direzioni vale:
    dove del disegno si vede solo un pezzetto dritto, lo spostamento si misura di traverso alla riga e non lungo
    la riga (lì M pesa zero). M viene dalle pendenze del disegno nei punti dove la foto mostra davvero un segno."""
    lato = int(round(lato_mm * g.ppm))
    bordo = int(round(4.0 * g.ppm))  # un po' di margine intorno alla cella: il segno può essere spostato
    gx, gy = cv2.Sobel(mo, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(mo, cv2.CV_32F, 0, 1, ksize=3)
    vicino = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(round(1.2 * g.ppm)) | 1,) * 2)
    out = []
    for i0 in range(0, g.h, lato):
        for j0 in range(0, g.w, lato):
            a0, a1 = max(0, i0 - bordo), min(g.h, i0 + lato + bordo)
            b0, b1 = max(0, j0 - bordo), min(g.w, j0 + lato + bordo)
            lib = libera[a0:a1, b0:b1]
            if (lib == 0).mean() > 0.3:
                continue
            sx, sy = gx[a0:a1, b0:b1] * (lib > 0), gy[a0:a1, b0:b1] * (lib > 0)
            if float((sx * sx).sum() + (sy * sy).sum()) < 8.0 * lato:  # in questa cella il disegno ha poco o niente
                continue
            cx, cy = g.x0 + (j0 + lato / 2) / g.ppm, g.y0 + (i0 + lato / 2) / g.ppm
            W0 = np.eye(2, 3, dtype=np.float32)
            vista = r_scuro[a0:a1, b0:b1]
            try:
                ccc, Wc = cv2.findTransformECC(mo[a0:a1, b0:b1], vista, W0, cv2.MOTION_TRANSLATION,
                                               (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5), lib, 5)
            except cv2.error:
                continue
            if ccc < 0.3:
                continue  # in questa cella il disegno e la foto non si somigliano: niente misura
            # dove la foto mostra un segno, riportato sul disegno con lo spostamento trovato
            qui = cv2.warpAffine(vista, Wc, (vista.shape[1], vista.shape[0]),
                                 flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            peso = (cv2.dilate((qui > 0.08).astype(np.uint8), vicino) > 0) & (lib > 0)
            if int(peso.sum()) < 6.0 * g.ppm:
                continue  # meno di qualche millimetro di riga visibile
            J = np.array([[float((sx * sx)[peso].sum()), float((sx * sy)[peso].sum())],
                          [float((sx * sy)[peso].sum()), float((sy * sy)[peso].sum())]])
            ev, vec = np.linalg.eigh(J)
            if ev[1] <= 0:
                continue
            pesi = np.where(ev / ev[1] < 0.05, 0.0, ev / ev[1])  # la direzione lungo la riga non conta
            M = (vec * pesi) @ vec.T
            dx, dy = float(Wc[0, 2]) / g.ppm, float(Wc[1, 2]) / g.ppm
            if _lungo(M, dx, dy) > 0.9 * bordo / g.ppm:
                continue  # è scappato lontano da dove doveva essere: non è una misura
            out.append((cx, cy, dx, dy, M))
    return out


def _lungo(M, dx, dy):
    """Lunghezza dello spostamento contata solo nelle direzioni in cui la cella lo misura davvero (mm)."""
    v = np.array([dx, dy], float)
    return float(math.sqrt(max(0.0, v @ M @ v)))


def _rms(celle):
    return float(np.sqrt(np.mean([_lungo(c[4], c[2], c[3]) ** 2 for c in celle]))) if celle else None


def _stima_pesata(C, D, Ms, tipo):
    """Trasformazione 3 × 3 che porta i centri C in C + D, contando di ogni cella solo le direzioni in cui misura
    (Ms). "sposta", "simile" o "affine"; se le celle non bastano a fissarla si scende a una più semplice."""
    C, D = np.asarray(C, float), np.asarray(D, float)
    m0 = C.mean(axis=0)
    Cn, Yn = (C - m0) / 50.0, (C + D - m0) / 50.0  # numeri vicini a 1, per conti stabili
    ordine = ["sposta", "simile", "affine"]
    for t in ordine[ordine.index(tipo) if tipo in ordine else 2::-1]:
        if t == "sposta":
            A = sum(Ms)
            v = sum(M @ (y - c) for M, c, y in zip(Ms, Cn, Yn))
            sp = np.linalg.pinv(A, rcond=1e-3) @ v
            Tn = np.array([[1, 0, sp[0]], [0, 1, sp[1]], [0, 0, 1.0]])
            break
        N = np.zeros((4, 4) if t == "simile" else (6, 6))
        gv = np.zeros(len(N))
        for M, (x, y), yy in zip(Ms, Cn, Yn):
            X = np.array([[x, -y, 1, 0], [y, x, 0, 1.0]]) if t == "simile" else \
                np.array([[x, y, 1, 0, 0, 0], [0, 0, 0, x, y, 1.0]])
            N += X.T @ M @ X
            gv += X.T @ M @ yy
        ev = np.linalg.eigvalsh(N)
        if ev[0] < 2e-3 * ev[-1]:
            continue  # le celle non fissano questa trasformazione: una più semplice
        q = np.linalg.solve(N, gv)
        Tn = np.array([[q[0], -q[1], q[2]], [q[1], q[0], q[3]], [0, 0, 1.0]]) if t == "simile" else \
            np.array([[q[0], q[1], q[2]], [q[3], q[4], q[5]], [0, 0, 1.0]])
        break
    Sn = np.array([[1 / 50.0, 0, -m0[0] / 50.0], [0, 1 / 50.0, -m0[1] / 50.0], [0, 0, 1.0]])
    return np.linalg.inv(Sn) @ Tn @ Sn


class _Spostato:
    """La calibrazione «modello» guardata attraverso una trasformazione del piano W: bed_to_img(b) =
    modello.bed_to_img(W·b). Serve a provare una correzione senza toccare il modello (che può avere il reticolato)."""

    def __init__(self, modello, W):
        self.modello, self.W = modello, np.asarray(W, float)
        self.valid, self.bed, self.frame_size = modello.valid, modello.bed, modello.frame_size

    def bed_to_img(self, P):
        return self.modello.bed_to_img(_applica(self.W, np.atleast_2d(np.asarray(P, float))))


def _posizione(es, m, scuro, chiaro, att, sdf, g, tipo, modello, libera0, grossolana=None, seme=None):
    """La camera c'era già: si ritrova dove guarda ora, tenendo la sua lente."""
    es.modo = "posizione"
    es.ppm = _scala_px_mm(modello.bed_to_img, g)
    g.ppm_foto = es.ppm
    S, Si = g.S(), np.linalg.inv(g.S())

    def a_foto(Wb_):
        if modello.campo is not None:
            return _Spostato(modello, Wb_)  # con il reticolato: la calibrazione di adesso, guardata in Wb·b
        p_ = CC.CameraModel(modello.H @ Wb_, modello.coef, modello.order, modello.center, modello.scale, modello.bed,
                            modello.frame_size, k=modello.k)
        p_.valid = modello.valid
        return p_

    def raddrizza(Wb_):
        f = a_foto(Wb_).bed_to_img
        return (_rettifica(scuro, f, g), _rettifica(m * 255, f, g, cv2.INTER_NEAREST),
                _rettifica(chiaro * 255, f, g, cv2.INTER_NEAREST))

    def calmo(Wb_, r_scuro_):
        """Per il primo aggancio: ciò che si è scurito, senza le zone dove lo sfondo cambia da solo (se quel che
        resta basta: un lavoro fatto tutto su uno sfondo così si aggancia con tutto)."""
        if g.mosso is None:
            return r_scuro_
        c_ = r_scuro_ * (_rettifica(g.mosso * 255, a_foto(Wb_).bed_to_img, g, cv2.INTER_NEAREST) == 0)
        return c_ if float(c_.sum()) >= 0.3 * float(r_scuro_.sum()) else r_scuro_

    # 1) spostamento di insieme (camera urtata anche di molto). Prima si toglie ciò che di sicuro non è il lavoro
    #    (zone schiarite, fasce scure da parte a parte); poi, sapendo dove cade il disegno, anche le macchie scure
    #    larghe che non gli corrispondono (testa, braccio, ombre), e si ricontrolla lo spostamento
    Wb = np.eye(3)
    largo = 0.0
    libera = libera0
    if seme is not None:
        Wb = np.asarray(seme, float)
        vicino = cv2.dilate((att > 0).astype(np.uint8), _disco(2 * RIGHE_ATTORNO_MM, g))
        libera0 = np.where(vicino > 0, libera0, 0).astype(np.uint8)
    elif grossolana:
        # 0) calibrazione di partenza grossolana: fra le scale possibili attorno al punto sotto la camera si tiene
        #    quella con cui il disegno, spostato dove serve, cade meglio sui segni
        from . import autocal_testa as AT

        centro = grossolana.get("nadir") or (g.x0 + g.w / (2 * g.ppm), g.y0 + g.h / (2 * g.ppm))
        k_max = float(grossolana.get("scala_max") or AT.SCALA_MAX)
        meglio = (-1.0, 0.0, Wb)
        mo0 = _modello(sdf, 0.0)
        k_min = min(0.0, float(grossolana.get("scala_min") or 0.0))  # «a mano» può sbagliare nei due versi
        for k in np.arange(k_min, k_max + 1e-9, PASSO_SCALA):
            W0 = AT.scala_attorno(centro, k)
            r_scuro, m_r, c_r = raddrizza(W0)
            lib_k = _coperto(libera0, m_r, c_r, g, None)
            dx, dy, picco = _sposta_grossa(mo0, calmo(W0, r_scuro), lib_k, g, SPOSTA_GROSSA_MM, con_picco=True)
            if picco > meglio[0]:
                meglio = (picco, float(k), W0 @ np.array([[1, 0, dx / g.ppm], [0, 1, dy / g.ppm], [0, 0, 1.0]]))
        Wb = meglio[2]
        es.dati["scala"] = _r(meglio[1])
        es.dati["aggancio"] = _r(meglio[0])
    for giro in range(3 if seme is None else 0):
        r_scuro, m_r, c_r = raddrizza(Wb)
        libera = _coperto(libera0, m_r, c_r, g, None if giro == 0 else (sdf + largo * g.ppm) > 0)
        largo = _largo(m_r, att, libera, g)
        dx, dy = _sposta_grossa(_modello(sdf, largo * g.ppm), calmo(Wb, r_scuro), libera, g)
        if giro and math.hypot(dx, dy) < 1.0 * g.ppm:
            break
        Wb = Wb @ np.array([[1, 0, dx / g.ppm], [0, 1, dy / g.ppm], [0, 0, 1.0]])
    r_scuro, m_r, c_r = raddrizza(Wb)
    libera = _coperto(libera0, m_r, c_r, g, (sdf + largo * g.ppm) > 0)
    largo = _largo(m_r, att, libera, g)
    es.dati["coperto"] = _r(_quanto_coperto(att, libera))
    if es.dati["coperto"] > COPERTO_MAX:
        es.motivo = MOTIVO_GROSSA if grossolana else MOTIVO_COPERTO
        return
    # 2) zona per zona, ogni cella da sola; la correzione si stima con lo stesso peso per ogni cella
    if seme is not None and grossolana:
        # la posa di una telecamera vera, già rifinita sui segni (autocal_figure): qui si controlla soltanto
        agg, spi, celle = _misure(scuro, m, att, sdf, g, libera, a_foto(Wb).bed_to_img, largo)
    else:
        Wb, agg, spi, celle = _affina(Wb, a_foto, scuro, m, att, sdf, g, libera, largo, tipo, giri=6)
    # 3) rifinitura d'insieme (prospettiva compresa), tenuta solo se le celle dicono che va meglio
    cc = 0.0
    if celle and not (seme is not None and grossolana):
        r_now = _rettifica(scuro, a_foto(Wb).bed_to_img, g)
        cc, Wc = _ecc(_modello(sdf, largo * g.ppm), r_now, np.eye(3), tipo, libera, livelli=(2.0, 1.0))
        if Wc is not None:
            Wn = Wb @ S @ Wc @ Si
            a2, s2, c2 = _misure(scuro, m, att, sdf, g, libera, a_foto(Wn).bed_to_img, largo)
            if len(c2) >= len(celle) and _mediana(c2) <= _mediana(celle) + 0.02:
                Wb, agg, spi, celle = Wn, a2, s2, c2
    if not celle:
        es.motivo = "il disegno non si sovrappone a ciò che vede la camera"
        return
    # la proposta: la misura vale nella sua zona; lontano non tocca ciò che è già preciso (autocal_reticolo)
    from . import autocal_reticolo as AR

    # la zona del lavoro: i punti del disegno che la telecamera ha potuto vedere (non coperti da testa o braccio)
    Ez = _bordo_bed(att, g)
    if len(Ez):
        ij = np.clip(np.round((Ez - [g.x0, g.y0]) * g.ppm).astype(int), 0, [g.w - 1, g.h - 1])
        Ez = Ez[libera[ij[:, 1], ij[:, 0]] > 0]
    if len(Ez) < 3:
        Ez = np.array([(c[0], c[1]) for c in celle], float)
    Ez = Ez[::max(1, len(Ez) // 400)]
    prop, ret = AR.proposta(modello, Wb, Ez, _rms(celle), fresca=bool(grossolana), n_celle=len(celle))
    es.dati["reticolo"], es.dati["freno"] = ret["reticolo"], ret["freno"]
    es.dati["nodi_cambiati"] = ret["nodi_cambiati"]
    if ret.get("zona_q_prima") is not None:
        es.dati["zona_q_prima"] = _r(ret["zona_q_prima"])
    if ret["conflitto_mm"] is not None:
        es.dati["conflitto_mm"] = _r(ret["conflitto_mm"])
    es.dati["cc"] = _r(cc)
    # con la calibrazione di adesso, in ogni cella: quello che resta con la proposta più quanto le due differiscono
    # scarto zona per zona con la calibrazione di adesso: quanto le due calibrazioni differiscono lì, più quello
    # che la cella misura ancora (solo nelle direzioni in cui misura)
    es.zone = []
    for x, y, dx, dy, M in celle:
        ddx, ddy = (_applica(Wb, [[x, y]]) - [[x, y]])[0]
        rx, ry = M @ np.array([dx, dy])
        es.zone.append((x, y, float(ddx + rx), float(ddy + ry)))
    E = _bordo_bed(att, g)
    sc = _applica(Wb, E) - E  # dove la calibrazione di adesso mette sul piano il segno vero
    es.scarto = tuple(float(v) for v in sc.mean(axis=0))
    es.scarto_max = float(np.hypot(*sc.T).max())
    es.prima_mm = float(np.sqrt(np.mean(np.hypot(*sc.T) ** 2)))  # errore della calibrazione di adesso sul lavoro
    _chiudi(es, prop, cc, agg, spi, celle, largo, len(E), seme is not None)
    if es.ok and es.scarto_max > GRANDE_MM and not grossolana:
        es.avvisi.append(("lo scarto è grande ({0:.1f} mm): se il pezzo è stato spostato dopo il lavoro, non usare "
                          "questa calibrazione", es.scarto_max))
    if es.ok and ret["conflitto_mm"] is not None:
        es.avvisi.append(("in questa zona la calibrazione era già precisa e ora risulta spostata di {0:.1f} mm: la "
                          "telecamera o il pezzo si sono mossi? Se è stata la telecamera, usa questa calibrazione: "
                          "vale per tutto il piano", ret["conflitto_mm"]))
    if es.ok and es.scarto_max < SCARTO_MIN_MM:
        es.ok = False
        es.motivo = "la calibrazione di adesso va già bene su questo lavoro: niente da cambiare"
        es.proposta = None


def _da_zero(es, m, scuro, chiaro, att, sdf, g, tipo, bed, frame_size, libera):
    """Nessuna calibrazione: si prova a sovrapporre il disegno nelle 8 posizioni possibili del suo riquadro."""
    es.modo = "da zero"
    ys, xs = np.nonzero(att)
    P_att = np.stack([xs, ys], axis=1).astype(np.float32)  # pixel della griglia
    rect_e = cv2.minAreaRect(P_att)
    if min(rect_e[1]) < 2.0 * g.ppm:
        es.motivo = "il lavoro è quasi una riga sola: per agganciare da zero serve un disegno largo nelle due direzioni"
        return
    box_e = cv2.boxPoints(rect_e).astype(float)
    insiemi = [m]
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 2:  # la testa (scura) può comparire come una macchia grossa: si prova anche senza la più grande
        grossa = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        insiemi.append(np.where(lab == grossa, 0, m).astype(np.uint8))
    # …e senza tutto ciò che è «largo» (testa, braccio, ombre; se il lavoro è fatto di righe resta intero)
    dd = max(5, int(round(0.006 * math.hypot(*m.shape)))) | 1
    disco = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dd, dd))
    spesse = cv2.dilate(cv2.morphologyEx(m, cv2.MORPH_OPEN, disco), cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * dd + 1, 2 * dd + 1)))
    if spesse.any():
        insiemi.append(np.where(spesse > 0, 0, m).astype(np.uint8))
    # le 8 posizioni si provano su una griglia ridotta (2 pixel per mm): costa poco e basta per scegliere
    gc, f = _griglia_ridotta(g, 2.0)
    att_c = (cv2.resize(att, (gc.w, gc.h), interpolation=cv2.INTER_AREA) > 64).astype(np.uint8) * 255
    lib_c = cv2.resize(libera, (gc.w, gc.h), interpolation=cv2.INTER_NEAREST)
    mo_c = _modello(_distanza_firmata(att_c), 0.0)
    Cf = np.diag([f, f, 1.0])  # pixel della griglia piena → pixel della griglia ridotta
    sol = []
    for mm in insiemi:
        yy, xx = np.nonzero(mm)
        if len(xx) < MIN_SCURO_PX:
            continue
        O = np.stack([xx, yy], axis=1).astype(np.float32)
        lo, hi = np.percentile(O, 0.5, axis=0), np.percentile(O, 99.5, axis=0)
        O = O[np.all((O >= lo) & (O <= hi), axis=1)]
        rect_o = cv2.minAreaRect(O)
        if min(rect_o[1]) < 3.0:
            continue
        box_o = cv2.boxPoints(rect_o).astype(float)
        foto = scuro * mm.astype(np.float32) if mm is not m else scuro
        for spec in (False, True):
            for giro in range(4):
                idx = [(giro + (-j if spec else j)) % 4 for j in range(4)]
                W0 = _stima(box_e, box_o[idx], "affine") @ np.linalg.inv(Cf)  # griglia ridotta → foto
                r = _ecc_raddrizzato(mo_c, foto, W0, "affine", lib_c, gc, bed, frame_size)
                if r is None:
                    continue
                Wc = r[1]
                m_r = _rettifica(mm * 255, _a_foto0(Wc @ np.linalg.inv(gc.S()), gc, bed, frame_size).bed_to_img,
                                 gc, cv2.INTER_NEAREST) > 0
                sol.append((_sovrapposti(att_c > 0, m_r, lib_c > 0), Wc @ Cf, mm))
    if not sol:
        es.motivo = "il disegno non si sovrappone a ciò che vede la camera"
        return
    sol.sort(key=lambda z: -z[0])
    cc, W, mm = sol[0]
    es.dati["sovrapposti"] = _r(cc)
    # due agganci diversi che spiegano la foto quasi allo stesso modo: disegno simmetrico, non si sa quale è giusto
    centro = P_att[:: max(1, len(P_att) // 500)]
    P_best = _applica(W, centro)
    s = math.sqrt(abs(np.linalg.det(W[:2, :2])))
    for cc2, W2, _m2 in sol[1:]:
        if cc2 < PARI * cc:
            break
        if float(np.median(np.hypot(*(_applica(W2, centro) - P_best).T))) > max(3.0, 2.0 * s * g.ppm):
            es.motivo = ("il disegno è simmetrico: da zero non si capisce come è girata la camera. Serve una "
                         "calibrazione di partenza o un lavoro non simmetrico (per esempio una «L» o una scritta)")
            es.dati["agganci_pari"] = [round(cc, 3), round(cc2, 3)]
            return
    foto = scuro * mm.astype(np.float32) if mm is not m else scuro

    def a_foto(W_):
        return _a_foto0(W_ @ np.linalg.inv(g.S()), g, bed, frame_size)

    prop = a_foto(W)
    # ora che si sa dove cade il disegno: via ciò che copre il piano (si guarda la foto intera, non l'insieme scelto)
    m_r = _rettifica(m * 255, prop.bed_to_img, g, cv2.INTER_NEAREST)
    c_r = _rettifica(chiaro * 255, prop.bed_to_img, g, cv2.INTER_NEAREST)
    largo = _largo(_rettifica(mm * 255, prop.bed_to_img, g, cv2.INTER_NEAREST), att, libera, g)
    libera = _coperto(libera, m_r, c_r, g, (sdf + largo * g.ppm) > 0)
    es.dati["coperto"] = _r(_quanto_coperto(att, libera))
    if es.dati["coperto"] > COPERTO_MAX:
        es.motivo = MOTIVO_COPERTO
        return
    mm, foto = m, scuro  # da qui la maschera dice che cosa non conta: si torna alla foto intera
    largo = _largo(m_r, att, libera, g)
    r2 = _ecc_raddrizzato(_modello(sdf, largo * g.ppm), foto, W, tipo if tipo != "sposta" else "simile", libera, g,
                          bed, frame_size, livelli=(2.0, 1.0))
    if r2 is not None:
        cc, W = r2
    es.dati["cc"] = _r(cc)
    Wb, agg, spi, celle = _affina(W @ np.linalg.inv(g.S()), lambda Wb_: _a_foto0(Wb_, g, bed, frame_size), foto, mm,
                                  att, sdf, g, libera, largo, tipo)
    prop = _a_foto0(Wb, g, bed, frame_size)
    es.ppm = _scala_px_mm(prop.bed_to_img, g)
    _chiudi(es, prop, cc, agg, spi, celle, largo, len(_bordo_bed(att, g)))
    if es.ok:
        es.avvisi.append(("calibrazione buona nella zona del lavoro, solo stimata nel resto del piano",))


def _sposta_grossa(mo, foto, libera, g, max_mm=SPOSTA_MAX_MM, con_picco=False):
    """Spostamento di insieme (pixel della griglia) per cui il disegno cade meglio sui segni: correlazione semplice
    dei bordi, su copie ridotte a 1 pixel per mm e sfocate. Regge le parti del disegno che nella foto mancano, e
    con i bordi una zona piena grande non pesa più di una riga lunga quanto il suo contorno."""
    f = min(1.0, 1.0 / g.ppm)
    lib = (libera > 0).astype(np.float32)

    def bordi(x):
        x = cv2.GaussianBlur(cv2.resize(x * lib, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), (0, 0), 1.0)
        return cv2.GaussianBlur(cv2.magnitude(cv2.Sobel(x, cv2.CV_32F, 1, 0), cv2.Sobel(x, cv2.CV_32F, 0, 1)),
                                (0, 0), 1.5)

    a, b = bordi(mo), bordi(foto)
    a = a - a.mean()
    b = b - b.mean()
    h, w = a.shape
    lim = int(round(max_mm * g.ppm * f))
    # disegno più piccolo dello spostamento cercato (una scritta alta 2 mm): la tabella deve contenerli tutti
    H, W = (cv2.getOptimalDFTSize(max(2 * n, 2 * lim + 2)) for n in (h, w))
    Fa = np.fft.rfft2(a, (H, W))
    Fb = np.fft.rfft2(b, (H, W))
    c = np.fft.irfft2(Fb * np.conj(Fa), (H, W))
    yy = np.r_[0:lim + 1, H - lim:H]
    xx = np.r_[0:lim + 1, W - lim:W]
    sub = c[np.ix_(yy, xx)]
    i, j = np.unravel_index(int(np.argmax(sub)), sub.shape)
    dy, dx = yy[i], xx[j]
    dy = dy - H if dy > H // 2 else dy
    dx = dx - W if dx > W // 2 else dx
    if con_picco:  # quanto bene cade (0…1): serve a confrontare più tentativi fra loro
        norma = float(np.linalg.norm(a) * np.linalg.norm(b))
        return float(dx) / f, float(dy) / f, (float(sub[i, j]) / norma if norma > 0 else 0.0)
    return float(dx) / f, float(dy) / f


def _griglia_ridotta(g, ppm):
    f = min(1.0, ppm / g.ppm)
    return Griglia(g.x0, g.y0, g.ppm * f, max(8, int(round(g.w * f))), max(8, int(round(g.h * f)))), f


def _sovrapposti(att, vista, lib):
    """Quanto il disegno e il segno visto coincidono (0…1), con un pixel di tolleranza."""
    k = np.ones((3, 3), np.uint8)
    a, v = att & lib, vista & lib
    na, nv = int(a.sum()), int(v.sum())
    if not na or not nv:
        return 0.0
    agg = float((a & (cv2.dilate(v.astype(np.uint8), k) > 0)).sum()) / na
    spi = float((v & (cv2.dilate(a.astype(np.uint8), k) > 0)).sum()) / nv
    return agg * spi


def _ecc_raddrizzato(mo, foto, W0, tipo, libera, g, bed, frame_size, livelli=(4.0, 2.0, 1.0)):
    """Allineamento quando la foto è in un'altra scala: la si raddrizza sulla griglia con W0 (griglia → foto), si
    allinea lì e si compone. Ritorna (cc, W) o None."""
    Sinv = np.linalg.inv(g.S())
    r = _rettifica(foto, _a_foto0(W0 @ Sinv, g, bed, frame_size).bed_to_img, g)
    cc, Wc = _ecc(mo, r, np.eye(3), tipo, libera, livelli=livelli)
    if Wc is None:
        return None
    return cc, W0 @ Wc


def _a_foto0(Hb, g, bed, frame_size):
    """Modello «da zero»: solo una prospettiva dai mm del piano ai pixel della foto (niente lente)."""
    return CC.CameraModel(Hb, None, 0, (g.x0 + g.w / (2 * g.ppm), g.y0 + g.h / (2 * g.ppm)), (50.0, 50.0), bed,
                          frame_size)


def _affina(Wb, a_foto, scuro, m, att, sdf, g, libera, largo, tipo, giri=3):
    """Ogni cella misura da sola quanto resta da correggere; la correzione si stima dando a ogni cella lo stesso
    peso (una zona grande piena non schiaccia una riga sottile lontana), contando di ognuna solo le direzioni in
    cui misura, e lasciando fuori le celle che non tornano con le altre (un pezzo del disegno che nella foto
    manca). Wb entra in a_foto (a destra: Wb ∘ correzione). Ritorna (Wb, agganciati, spiegati, celle buone)."""
    agg, spi, celle = _misure(scuro, m, att, sdf, g, libera, a_foto(Wb).bed_to_img, largo)
    ordine = ["sposta", "simile", "affine"]
    for _ in range(giri):
        if not celle:
            break
        C = np.array([c[:2] for c in celle])
        D = np.array([c[2:4] for c in celle])
        Ms = [c[4] for c in celle]
        if _mediana(celle) < 0.02:
            break
        # la correzione dalle celle resta semplice: la prospettiva viene dalla rifinitura d'insieme, e poche celle
        # non reggono di più senza inventare dove non si è lavorato
        buone = np.ones(len(C), bool)
        R = np.eye(3)
        for _k in range(3):
            n = int(buone.sum())
            t_r = ordine[min(ordine.index(tipo) if tipo in ordine else 2, 2 if n >= 6 else 1 if n >= 3 else 0)]
            R = _stima_pesata(C[buone], D[buone], [M for M, b_ in zip(Ms, buone) if b_], t_r)
            resto = _applica(R, C) - (C + D)
            res = np.array([_lungo(M, r_[0], r_[1]) for M, r_ in zip(Ms, resto)])
            nuove = res <= max(0.3, 3.0 * float(np.median(res[buone])))
            if nuove.sum() < max(1, 0.5 * len(C)) or np.array_equal(nuove, buone):
                break
            buone = nuove
        Wn = Wb @ R
        a2, s2, c2 = _misure(scuro, m, att, sdf, g, libera, a_foto(Wn).bed_to_img, largo)
        if len(c2) < 0.8 * len(celle) or _mediana(c2) >= _mediana(celle):
            break
        Wb, agg, spi, celle = Wn, a2, s2, c2
    if celle:  # le celle che restano lontane dalle altre non contano per l'errore
        r = np.array([_lungo(c[4], c[2], c[3]) for c in celle])
        celle = [c for c, v in zip(celle, r) if v <= max(0.3, 3.0 * float(np.median(r)))]
    return Wb, agg, spi, celle


def _mediana(celle):
    return float(np.median([_lungo(c[4], c[2], c[3]) for c in celle])) if celle else 9.0


def _bordo_bed(att, g, passo_mm=1.0):
    cs, _ = cv2.findContours(att, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    passo = max(1, int(round(passo_mm * g.ppm)))
    pts = [c.reshape(-1, 2)[::passo] for c in cs if len(c) >= 3]
    if not pts:
        return np.zeros((0, 2))
    p = np.concatenate(pts).astype(float)
    return np.stack([g.x0 + p[:, 0] / g.ppm, g.y0 + p[:, 1] / g.ppm], axis=1)


def _scala_px_mm(bed_to_img, g):
    """Pixel della foto per mm del piano, al centro della griglia."""
    c = np.array([[g.x0 + g.w / (2 * g.ppm), g.y0 + g.h / (2 * g.ppm)]])
    a, bx, by = bed_to_img(c), bed_to_img(c + [1.0, 0.0]), bed_to_img(c + [0.0, 1.0])
    return float(0.5 * (np.hypot(*(bx - a)[0]) + np.hypot(*(by - a)[0])))


def _chiudi(es, prop, cc, agg, spi, celle, largo, n, righe=False):
    """Numeri finali, fiducia e decisione di proporre o no. celle: errore che resta, zona per zona."""
    dopo = _rms(celle)
    es.agganciati, es.spiegati, es.dopo_mm, es.n_punti = agg, spi, dopo, int(n)
    es.dati["celle"] = len(celle)
    es.dati["allargamento_mm"] = _r(largo)  # quanto il segno visto è più largo del disegno, per parte
    prop.rms_mm = dopo
    prop.n_points = int(n)
    d = 9.0 if dopo is None else dopo
    if cc >= 0.6 and agg >= 0.85 and spi >= 0.7 and d <= 0.5:
        es.fiducia = "alta"
    elif cc >= 0.4 and agg >= 0.65 and spi >= 0.45 and d <= 1.0:
        es.fiducia = "media"
    elif righe and len(celle) >= 3 and d <= 0.6:
        # il disegno è già stato riconosciuto dalle sue righe (autocal_figure: quanto ne trova, quanto spiega, nessun
        # altro posto possibile); qui conta solo che le zone misurate siano d'accordo fra loro
        es.fiducia = "media"
    elif agg >= POCO_VISIBILE and spi >= 0.6 and len(celle) >= 3 and d <= 0.5:
        # si vede solo una parte del disegno (riga sottile a tratti su legno chiaro), ma almeno tre zone misurate
        # ognuna per conto suo danno lo stesso spostamento, e ciò che si vede è quasi tutto disegno
        es.fiducia = "media"
    else:
        es.fiducia = "bassa"
        es.motivo = ("il disegno non si sovrappone bene a ciò che vede la camera (pezzo mosso, testa davanti o segni "
                     "poco visibili?)")
        return
    es.proposta = prop
    es.ok = True
    if (es.dati.get("coperto") or 0.0) > 0.05:
        es.avvisi.append(("la testa o il braccio coprono circa il {0} % del disegno: misurato sul resto",
                          round(100 * es.dati["coperto"])))
    if agg < 0.85:
        es.avvisi.append(("una parte del disegno non si vede nella foto (circa il {0} %): testa davanti, pezzo non "
                          "inciso o fuori dall'inquadratura?", round(100 * (1 - agg))))


# ------------------------------------------------------------------ file: «Usa questa» e «Riprendi quella di prima»
def file_prima(camera_path):
    base, ext = os.path.splitext(camera_path)
    return base + "_prima" + (ext or ".json")


def sostituisci(camera_path, proposta, extra):
    """«Usa questa»: la calibrazione di adesso va da parte (si può riprendere), la proposta prende il suo posto.
    Senza una calibrazione di prima si mette da parte un segno «nessuna»."""
    from .. import safe_write

    prima = file_prima(camera_path)
    if os.path.exists(camera_path):
        try:
            with open(camera_path, encoding="utf-8") as fh:
                vecchio = fh.read()
            json.loads(vecchio)  # si mette da parte solo un file leggibile
        except ValueError:  # file rovinato: non deve impedire di salvare una calibrazione buona
            os.replace(camera_path, camera_path + ".rovinato")
        else:
            safe_write.write_text(prima, vecchio)
    else:
        safe_write.write_text(prima, json.dumps({"nessuna": True}))
    ricorda(camera_path)
    proposta.save(camera_path, extra)
    ricorda(camera_path)


def riprendi(camera_path):
    """Scambia la calibrazione di adesso con quella messa da parte (così si può anche tornare indietro).
    Ritorna True se ha scambiato."""
    from .. import safe_write

    prima = file_prima(camera_path)
    if not os.path.exists(prima):
        return False
    with open(prima, encoding="utf-8") as fh:
        p = fh.read()
    dp = json.loads(p)
    ora = None
    if os.path.exists(camera_path):
        with open(camera_path, encoding="utf-8") as fh:
            ora = fh.read()
    if dp.get("nessuna"):
        if ora is None:
            return False
        safe_write.write_text(prima, ora)
        os.remove(camera_path)
        return True
    ricorda(camera_path)
    safe_write.write_text(prima, ora if ora is not None else json.dumps({"nessuna": True}))
    safe_write.write_text(camera_path, p)
    ricorda(camera_path)
    return True


def c_e_prima(camera_path):
    return os.path.exists(file_prima(camera_path))


# ------------------------------------------------------------------ storia delle calibrazioni (solo su questo PC)
STORIA_QUANTE = 12  # calibrazioni tenute nella storia: le più vecchie si tolgono


def cartella_storia(camera_path):
    base, _ext = os.path.splitext(camera_path)
    return base + "_storia"


def _impronta_testo(testo):
    import hashlib

    return hashlib.sha1(testo.encode("utf-8")).hexdigest()[:10]


def _leggi(path):
    """(testo, dati) di un file di calibrazione leggibile, altrimenti (None, None)."""
    try:
        with open(path, encoding="utf-8") as fh:
            testo = fh.read()
        dati = json.loads(testo)
    except (OSError, ValueError):
        return None, None
    if not isinstance(dati, dict) or dati.get("nessuna") or "H" not in dati:
        return None, None
    return testo, dati


def ricorda(camera_path):
    """Mette nella storia la calibrazione di adesso, se non c'è già (stesso contenuto = stessa voce). Un errore qui non
    deve mai fermare chi chiama: la storia è una comodità. Ritorna il nome della voce o None."""
    testo, _dati = _leggi(camera_path)
    if testo is None:
        return None
    return _ricorda_testo(cartella_storia(camera_path), testo)


def _crea(cart):
    os.makedirs(cart, exist_ok=True)
    return cart


def _ricorda_testo(cart, testo):
    from .. import safe_write

    try:
        _crea(cart)
        imp = _impronta_testo(testo)
        nomi = sorted(n for n in os.listdir(cart) if n.endswith(".json"))
        for n in nomi:
            if n[:-5].endswith("-" + imp):
                return n
        # il numero davanti dà l'ordine in cui le calibrazioni sono entrate in uso
        ultimo = max([int(n.split("-")[0]) for n in nomi if n.split("-")[0].isdigit()] or [0])
        nome = "%06d-%s.json" % (ultimo + 1, imp)
        safe_write.write_text(os.path.join(cart, nome), testo)
        for n in (nomi + [nome])[:-STORIA_QUANTE]:
            try:
                os.remove(os.path.join(cart, n))
            except OSError:
                pass
        return nome
    except (OSError, ValueError):
        return None


def storia(camera_path):
    """Le calibrazioni tenute, dalla più vecchia alla più nuova: [{nome, quando, metodo, come, errore_mm, grossolana,
    in_uso, da_parte}]."""
    cart = cartella_storia(camera_path)
    ora, d_ora = _leggi(camera_path)
    parte, d_parte = _leggi(file_prima(camera_path))
    try:
        vuota = not any(n.endswith(".json") for n in os.listdir(cart))
    except OSError:
        vuota = True
    if vuota and parte is not None and ora is not None and str(d_parte.get("created") or "") <= str(
            d_ora.get("created") or ""):
        _ricorda_testo(cart, parte)  # storia appena nata: quella da parte è la più vecchia, entra per prima
    ricorda(camera_path)
    if parte is not None:
        _ricorda_testo(cart, parte)  # anche quella da parte deve stare nell'elenco
    imp_ora = None if ora is None else _impronta_testo(ora)
    imp_parte = None if parte is None else _impronta_testo(parte)
    voci = []
    try:
        nomi = sorted(n for n in os.listdir(cart) if n.endswith(".json"))
    except OSError:
        nomi = []
    for n in nomi:
        _t, d = _leggi(os.path.join(cart, n))
        if d is None:
            continue
        imp = n[:-5].split("-")[-1]
        rms = d.get("rms_mm")
        voci.append({"nome": n, "quando": str(d.get("created") or ""), "metodo": str(d.get("method") or ""),
                     "come": str((d.get("dai_lavori") or {}).get("come") or ""),
                     "errore_mm": float(rms) if isinstance(rms, (int, float)) else None,
                     "grossolana": bool(d.get("grossolana")), "in_uso": imp == imp_ora, "da_parte": imp == imp_parte})
    return voci


def da_parte_e_successiva(camera_path):
    """True se la calibrazione messa da parte è entrata in uso DOPO quella di adesso: si è tornati indietro, e il
    pulsante deve dire «recupera la successiva», non «torna alla precedente»."""
    voci = storia(camera_path)
    uso = [i for i, v in enumerate(voci) if v["in_uso"]]
    parte = [i for i, v in enumerate(voci) if v["da_parte"]]
    return bool(uso and parte and parte[-1] > uso[-1])


def scegli(camera_path, nome):
    """Rimette in uso la calibrazione «nome» della storia; quella di adesso va da parte (si riprende con lo stesso
    pulsante di sempre). Ritorna True se ha cambiato."""
    from .. import safe_write

    testo, _dati = _leggi(os.path.join(cartella_storia(camera_path), os.path.basename(nome)))
    if testo is None:
        return False
    ora, _d = _leggi(camera_path)
    if ora is not None and _impronta_testo(ora) == _impronta_testo(testo):
        return False
    ricorda(camera_path)
    safe_write.write_text(file_prima(camera_path), ora if ora is not None else json.dumps({"nessuna": True}))
    safe_write.write_text(camera_path, testo)
    return True


def registra(path, esito, profilo="", impronta=""):
    """Una riga per misura nel registro locale (solo numeri: niente foto, disegni o nomi di file)."""
    d = esito.per_registro()
    d["profilo"] = str(profilo)[:60]
    d["calibrazione"] = str(impronta)[:16]
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    except OSError:
        pass


def impronta(camera_path):
    import hashlib

    try:
        with open(camera_path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except OSError:
        return ""
