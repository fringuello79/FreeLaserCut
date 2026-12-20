# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Reticolato della calibrazione: la correzione misurata da un lavoro vale nella zona del lavoro.

Il dato. Sul piano c'è una griglia di nodi (uno ogni PASSO mm). Ogni nodo tiene:
  d = (dx, dy) mm — il punto del piano b si vede dove il resto della calibrazione mette b + d;
  q = precisione in mm di quel valore (NON_MISURATO = mai misurato lì).
Fra i nodi si passa in modo graduale (camera_calib.CameraModel.campo_in).

Un lavoro misura, nella sua zona, una trasformazione Wb (piano → piano): con la calibrazione di adesso il segno
disegnato in b si vede dove quella mette Wb·b. Lontano dalla zona Wb è una stima, tanto peggiore quanto più la zona è
piccola. Regole (decise con l'autore il 20/12/2026 dopo le prove sulla macchina vera):
  1. ogni zona si corregge con la misura fatta in quella zona;
  2. un valore già preciso non viene toccato da una misura meno precisa (media pesata con 1/precisione²: una stima
     da lontano pesa quasi zero); lo sostituisce una misura diretta più precisa, o una misura diretta che lo
     contraddice oltre le due precisioni messe insieme (lì il valore vecchio non vale più);
  3. dove non c'è ancora nessuna misura vale la stima migliore che c'è, segnata con la sua (poca) precisione;
  4. da una zona piccola, lontano si porta solo lo spostamento, non rotazione e scala (freno); non vale per il
     primo lavoro dopo la calibrazione grossolana del giro della testa, dove la misura è comunque la stima migliore;
  5. se una zona già precisa risulta spostata di molto, la telecamera o il pezzo si sono mossi: lo si dice, e la
     misura nuova vale dappertutto.
Solo conti: niente file, niente finestre.
"""
import math

import cv2
import numpy as np

from .. import camera_calib as CC

PASSO = 25.0  # mm fra i nodi (come le celle della misura)
NON_MISURATO = 999.0  # precisione di un nodo mai misurato
Q_MIN = 0.1  # mm: nessun nodo si dichiara più preciso di così, per quante misure riceva
E_MIN = 0.15  # mm: precisione minima attribuita a una misura sola
ATTORNO = 36.0  # mm: un nodo entro questa distanza da un segno visto è «nella zona» (poco più della diagonale di una
#                 maglia: così ogni punto della zona sta fra quattro nodi che portano tutta la misura)
RACCORDO = 50.0  # mm oltre la zona in cui si passa dalla trasformazione misurata a quella portata lontano
CRESCE = 0.01  # mm di precisione persi per ogni mm di distanza dalla zona, comunque
ZONA_LARGA = 120.0  # mm: sotto (o con meno di CELLE_LARGA celle) la zona è «piccola»: lontano solo lo spostamento
CELLE_LARGA = 8
SICURO = 1.0  # mm: un nodo con precisione entro questo valore conta come «già preciso»
CONFLITTO_MM = 3.0  # una zona già precisa spostata di più: telecamera o pezzo mossi
CONFLITTO_VOLTE = 6.0  # …e di più di tante volte la sua precisione
CONTRADDICE = 3.0  # misura diretta lontana dal valore vecchio più di tante volte le due precisioni insieme


def _applica(T, P):
    P = np.asarray(P, float).reshape(-1, 2)
    return cv2.perspectiveTransform(P.reshape(-1, 1, 2), np.asarray(T, float)).reshape(-1, 2)


def nodi(bed, passo=PASSO):
    """Coordinate dei nodi: (ny, nx, 2). L'ultimo nodo sta sul bordo del piano o appena oltre."""
    nx = int(math.ceil(float(bed[0]) / passo)) + 1
    ny = int(math.ceil(float(bed[1]) / passo)) + 1
    xs, ys = np.meshgrid(np.arange(nx) * passo, np.arange(ny) * passo)
    return np.stack([xs, ys], axis=2).astype(float)


def _larghezza(centri):
    c = np.asarray(centri, float).reshape(-1, 2)
    return float(math.sqrt((np.ptp(c[:, 0]) + PASSO) * (np.ptp(c[:, 1]) + PASSO)))


def zona_piccola(centri, n_celle=None):
    n = len(centri) if n_celle is None else int(n_celle)
    return n < CELLE_LARGA or _larghezza(centri) < ZONA_LARGA


def lontano(Wb, centri, n_celle=None):
    """La trasformazione da portare lontano dalla zona: Wb se la zona è larga, altrimenti solo lo spostamento medio
    misurato nella zona (freno). Ritorna (W, frenata)."""
    Wb = np.asarray(Wb, float)
    if not zona_piccola(centri, n_celle):
        return Wb, False
    c = np.asarray(centri, float).reshape(-1, 2)
    sp = (_applica(Wb, c) - c).mean(axis=0)
    return np.array([[1.0, 0.0, sp[0]], [0.0, 1.0, sp[1]], [0.0, 0.0, 1.0]]), True


def _distanza(N, centri):
    """Distanza (mm) di ogni nodo dalla zona misurata: 0 dentro."""
    c = np.asarray(centri, float).reshape(-1, 2)
    d = np.sqrt(((N[:, :, None, :] - c[None, None, :, :]) ** 2).sum(axis=3)).min(axis=2)
    return np.maximum(0.0, d - ATTORNO)


def precisione(dist, e0, larghezza, n_celle=None):
    """Precisione (mm) della misura portata a distanza dist dalla zona: cresce con la distanza, di più se la zona
    è piccola. Una misura fatta su poche celle è meno sicura di quanto dice il suo errore (con una cella sola
    l'errore che resta è quasi zero per forza)."""
    e0 = max(float(e0 or 0.0), E_MIN)
    if n_celle is not None:
        e0 *= math.sqrt(CELLE_LARGA / float(min(max(int(n_celle), 1), CELLE_LARGA)))
    return e0 * (1.0 + 3.0 * dist / max(larghezza, PASSO)) + CRESCE * dist


def proposta(modello, Wb, centri, e0, fresca=False, n_celle=None):
    """La calibrazione nuova dopo la misura di un lavoro. modello: quella di adesso; Wb: trasformazione misurata;
    centri: punti (x, y) del piano dove il lavoro ha lasciato segni visti dalla telecamera (la sua zona); e0: errore
    che resta nella zona (mm); n_celle: celle misurate (se manca: quanti sono i punti); fresca: la calibrazione di
    adesso è quella grossolana del giro della testa (la misura vale dappertutto).
    Ritorna (CameraModel, info) con info = {"reticolo": "nuovo" | "aggiornato" | "conflitto", "freno": bool,
    "conflitto_mm": float | None, "nodi_cambiati": int}."""
    Wb = np.asarray(Wb, float)
    centri = np.asarray(centri, float).reshape(-1, 2)
    N = nodi(modello.bed)
    ny, nx = N.shape[:2]
    P = N.reshape(-1, 2)
    dist = _distanza(N, centri)
    larg = _larghezza(centri)
    p_n = precisione(dist, e0, larg, n_celle)
    if fresca:
        # partenza grossolana (centimetri, con una scala): la misura del primo lavoro è comunque la stima migliore
        # per tutto il piano, anche da una zona piccola
        Wf, frenata = Wb, False
    else:
        Wf, frenata = lontano(Wb, centri, n_celle)
    t = np.clip(dist / RACCORDO, 0.0, 1.0).reshape(-1, 1)
    # dove sta, per la calibrazione di adesso, il segno disegnato in ogni nodo: nella zona la misura, lontano la
    # stima frenata, in mezzo un passaggio graduale
    C = ((1.0 - t) * _applica(Wb, P) + t * _applica(Wf, P)).reshape(ny, nx, 2)
    info = {"freno": bool(frenata), "conflitto_mm": None, "nodi_cambiati": int(ny * nx), "zona_q_prima": None}
    vecchio = modello.campo if not fresca else None
    if vecchio is not None and (vecchio["d"].shape[:2] != (ny, nx) or abs(float(vecchio["passo"]) - PASSO) > 1e-9):
        vecchio = None  # griglia di un'altra misura (piano cambiato): si riparte
    if vecchio is None:
        # nessun reticolato ancora: la trasformazione «da lontano» entra nella prospettiva, il resto nei nodi
        base = CC.CameraModel(modello.H @ Wf, modello.coef, modello.order, modello.center, modello.scale,
                              modello.bed, modello.frame_size, k=modello.k)
        base.valid = modello.valid
        d = _applica(np.linalg.inv(Wf), C.reshape(-1, 2)).reshape(ny, nx, 2) - N
        base.campo = {"passo": PASSO, "d": d, "q": np.minimum(p_n, NON_MISURATO)}
        info["reticolo"] = "nuovo"
        return base, info
    d0, q0 = np.asarray(vecchio["d"], float), np.asarray(vecchio["q"], float)
    # il valore nuovo di ogni nodo, nella stessa unità di quello vecchio
    cand = C + modello.campo_in(C.reshape(-1, 2)).reshape(ny, nx, 2) - N
    diff = np.hypot(*np.moveaxis(cand - d0, 2, 0))
    dentro = dist <= 0.0
    sicuri = dentro & (q0 <= SICURO)
    info["reticolo"] = "aggiornato"
    # quanto era precisa prima la zona di questo lavoro (mediana dei suoi nodi): una zona mai misurata da vicino può
    # avere centimetri di errore senza che nulla si sia mosso
    info["zona_q_prima"] = float(np.median(q0[dentro])) if dentro.any() else float(NON_MISURATO)
    if sicuri.any():
        sposta, q_med = float(np.median(diff[sicuri])), float(np.median(q0[sicuri]))
        if sposta > max(CONFLITTO_MM, CONFLITTO_VOLTE * q_med):
            info["reticolo"], info["conflitto_mm"] = "conflitto", sposta
            q0 = np.full_like(q0, NON_MISURATO)  # ciò che si sapeva non vale più: la misura nuova vale dappertutto
    mai = q0 >= NON_MISURATO
    contraddice = dentro & ~mai & (diff > CONTRADDICE * np.sqrt(q0 ** 2 + p_n ** 2))
    sostituisci = mai | contraddice
    w0, w1 = 1.0 / np.maximum(q0, Q_MIN) ** 2, 1.0 / np.maximum(p_n, Q_MIN) ** 2
    media = (d0 * w0[..., None] + cand * w1[..., None]) / (w0 + w1)[..., None]
    q_media = np.maximum(Q_MIN, 1.0 / np.sqrt(w0 + w1))
    d = np.where(sostituisci[..., None], cand, media)
    q = np.where(sostituisci, np.minimum(p_n, NON_MISURATO), q_media)
    info["nodi_cambiati"] = int((np.hypot(*np.moveaxis(d - d0, 2, 0)) > 0.05).sum())
    nuovo = CC.CameraModel(modello.H, modello.coef, modello.order, modello.center, modello.scale, modello.bed,
                           modello.frame_size, k=modello.k)
    nuovo.valid = modello.valid
    nuovo.campo = {"passo": PASSO, "d": d, "q": q}
    return nuovo, info
