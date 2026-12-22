# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Calibrazione della telecamera del piano e spessore del pezzo (0.23.19).

Il fatto: la telecamera guarda da un'altezza H. Un punto a quota t si vede dove si vedrebbe, sul piano di quota t0,
il punto n + (p − n)·(H − t0)/(H − t), con n il punto del piano sotto la telecamera. Un pezzo più alto di quello su cui
la calibrazione è stata fatta appare quindi allargato a raggiera attorno a n: non spostato tutto insieme, come succede
quando è la telecamera a muoversi.

Unità: millimetri del piano. La calibrazione salvata vale per lo spessore t0 («spessore_ref» nel file); H
(«altezza_mm») si ricava la prima volta che lo stesso piano si misura con uno spessore diverso.
Qui solo conti: niente finestre, niente file.
"""
import math

import numpy as np

from .. import camera_calib as CC

ALTEZZA_MIN, ALTEZZA_MAX = 100.0, 4000.0  # mm: fuori di qui non è una telecamera sopra un laser
DIVERSO_MM = 0.5  # due spessori più vicini di così sono lo stesso
SPOSTA_MIN_MM = 0.6  # sotto questo spostamento medio non si chiede niente
SPIEGA_MIN = 0.85  # parte dello scarto che la raggiera deve spiegare, per parlare di spessore
BRACCIO_MIN_MM = 25.0  # lavoro tutto sotto la telecamera: lì lo spessore quasi non sposta, e non si può misurare


def nadir_di(modello):
    """Punto del piano al centro della foto: sotto la telecamera, se guarda quasi a piombo."""
    w, h = modello.frame_size
    n = modello.img_to_bed(np.array([[w / 2.0, h / 2.0]]))[0]
    return float(n[0]), float(n[1])


def fattore(altezza, t0, t):
    """Quanto un pezzo di quota t appare più grande che sul piano di quota t0."""
    return (float(altezza) - float(t0)) / (float(altezza) - float(t))


def altezza_valida(altezza, t=0.0):
    try:
        a = float(altezza)
    except (TypeError, ValueError):
        return False
    return math.isfinite(a) and ALTEZZA_MIN <= a <= ALTEZZA_MAX and a > 2.0 * abs(float(t))


def alza(modello, nadir, altezza, t0, t):
    """La calibrazione fatta a quota t0, portata a quota t (serve l'altezza della telecamera). Andata e ritorno
    ridanno la stessa calibrazione, a meno di frazioni di centesimo nel reticolato."""
    k = fattore(altezza, t0, t)
    if abs(k - 1.0) < 1e-9:
        return modello
    n = np.asarray(nadir, float)
    A = np.array([[k, 0.0, n[0] * (1.0 - k)], [0.0, k, n[1] * (1.0 - k)], [0.0, 0.0, 1.0]])
    # la correzione a curve è in pixel e dipende dal punto: stessa funzione, coordinate cambiate
    centro = n + (np.asarray(modello.center, float) - n) / k
    m = CC.CameraModel(modello.H @ A, modello.coef, modello.order, centro, np.asarray(modello.scale, float) / k,
                       modello.bed, modello.frame_size, modello.rms_mm, modello.max_mm, modello.n_points, k=modello.k)
    m.created = modello.created
    m.valid = modello.valid
    if modello.campo is not None:
        d = np.asarray(modello.campo["d"], float)
        passo = float(modello.campo["passo"])
        ny, nx = d.shape[:2]
        X, Y = np.meshgrid(np.arange(nx) * passo, np.arange(ny) * passo)
        P = np.stack([X.ravel(), Y.ravel()], axis=1)
        q = n + (P - n) * k
        m.campo = {"passo": passo, "d": (modello.campo_in(q) / k).reshape(ny, nx, 2),
                   "q": np.asarray(modello.campo["q"], float)}
    return m


LARGA_MM = 60.0  # scarto tipo dei punti misurati, su X e su Y, per ricavare anche il punto sotto la telecamera
CELLE_LARGHE = 6


def nadir_misurato(zone, nadir):
    """Il punto sotto la telecamera ricavato dagli scarti stessi, se il lavoro è abbastanza grande; se no quello dato.
    Serve con una telecamera un po' inclinata: il centro della foto non è il punto che le sta sotto."""
    z = np.asarray(zone, float).reshape(-1, 4)
    if len(z) < CELLE_LARGHE or z[:, 0].std() < LARGA_MM or z[:, 1].std() < LARGA_MM:
        return tuple(nadir)
    c = z[:, :2] - z[:, :2].mean(axis=0)
    d = z[:, 2:] - z[:, 2:].mean(axis=0)
    s = float((c * d).sum()) / float((c ** 2).sum())
    if abs(s) < 1e-3:
        return tuple(nadir)
    n = z[:, :2].mean(axis=0) - z[:, 2:].mean(axis=0) / s
    lontano = float(np.hypot(*(n - np.asarray(nadir, float))))
    return (float(n[0]), float(n[1])) if lontano <= 3.0 * float(z[:, :2].std()) else tuple(nadir)


def raggiera(zone, nadir):
    """zone: [(x, y, dx, dy)] scarti misurati (mm). Quanto somigliano a un allargamento attorno a nadir.
    -> {"s": allargamento (0,01 = 1 %), "spiega": 0…1, "medio": mm, "braccio": mm} oppure None."""
    z = np.asarray(zone, float).reshape(-1, 4)
    if not len(z):
        return None
    r = z[:, :2] - np.asarray(nadir, float)
    d = z[:, 2:]
    rr, dd = float((r ** 2).sum()), float((d ** 2).sum())
    if rr <= 0 or dd <= 0:
        return None
    s = float((r * d).sum()) / rr
    resto = float(((d - s * r) ** 2).sum())
    return {"s": s, "spiega": max(0.0, 1.0 - resto / dd), "medio": float(np.hypot(*d.T).mean()),
            "braccio": math.sqrt(rr / len(z))}


def sembra_spessore(zone, nadir):
    """Lo scarto di questo lavoro è a raggiera (pezzo più alto o più basso), non uno spostamento d'insieme?"""
    r = raggiera(zone, nadir)
    return bool(r and r["medio"] >= SPOSTA_MIN_MM and r["spiega"] >= SPIEGA_MIN and r["braccio"] >= BRACCIO_MIN_MM)


def altezza_da(s, t0, t):
    """Altezza della telecamera da un allargamento s misurato con un pezzo di quota t, calibrazione a quota t0.
    None se i numeri non tornano (spessori uguali, verso sbagliato, altezza inverosimile)."""
    dt = float(t) - float(t0)
    if abs(dt) < DIVERSO_MM or abs(s) < 1e-6 or (dt > 0) != (s > 0):
        return None
    h = float(t) + dt / float(s)
    return h if altezza_valida(h, t) else None
