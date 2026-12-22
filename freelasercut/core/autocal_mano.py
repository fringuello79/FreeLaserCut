# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Calibrazione della telecamera del piano «a mano» (0.23.19): la persona trascina quattro maniglie finché la foto
combacia con il piano. Solo conti, niente finestre.

Il dato: quattro punti della foto p (px, senza la distorsione della lente) tenuti ognuno da una maniglia in un punto
del piano c (mm). La calibrazione è la prospettiva che manda c → p: spostando una maniglia, il pezzo di foto che ha
sotto la segue. Limiti: forma convessa con lo stesso verso, inclinazione verosimile, grandezza verosimile.
"""
import math

import cv2
import numpy as np

from .. import camera_calib as CC
from . import autocal_testa as AT

METODO = "a mano"
RIENTRO = 0.12  # maniglie di partenza: un rettangolo rientrato di questa parte del piano
LATI_MAX = AT.PROSP_LATI_MAX + AT.PROSP_LATI_SFUMA  # inclinazione massima credibile (lati opposti del piano)
PX_MM_MIN, PX_MM_MAX = 0.3, 12.0  # pixel della foto per millimetro
SCALA_CERCA = 0.06  # quanto il primo lavoro cerca la scala, in più e in meno


class Mano:
    """Le quattro maniglie. c: (4, 2) mm del piano; p: (4, 2) px della foto senza lente."""

    def __init__(self, bed, frame_size, modello=None):
        self.bed = (float(bed[0]), float(bed[1]))
        self.frame_size = (int(frame_size[0]), int(frame_size[1]))
        self.k = (0.0, 0.0)
        if modello is not None and tuple(modello.frame_size) == self.frame_size:
            self.k = tuple(modello.k)
        else:
            modello = None
        self.da_zero = modello is None
        self.c0 = angoli(self.bed)
        if modello is not None:
            m = _modello(np.eye(3), self.bed, self.frame_size, self.k)
            self.p = CC._undistort(modello.bed_to_img(self.c0), m.c, m.f, self.k)
            if self._perche(self.c0, self.p):  # calibrazione di partenza inservibile: si comincia da capo
                self.da_zero = True
        if self.da_zero:
            self.p = _iniziale(self.bed, self.frame_size, self.c0)
        self.c = self.c0.copy()

    # ---------------------------------------------------------------- calibrazione
    def H(self, c=None):
        return cv2.getPerspectiveTransform(np.asarray(self.c if c is None else c, np.float32),
                                           np.asarray(self.p, np.float32))

    def modello(self):
        return _modello(self.H(), self.bed, self.frame_size, self.k)

    def _perche(self, c, p=None):
        """"" se le maniglie in c danno una calibrazione credibile, altrimenti perché no (frase da tradurre)."""
        c = np.asarray(c, float)
        p = self.p if p is None else np.asarray(p, float)
        if not np.isfinite(c).all() or not np.isfinite(p).all() or not _convesso(c) or not _convesso(p):
            return "le maniglie non possono incrociarsi"
        H = cv2.getPerspectiveTransform(c.astype(np.float32), p.astype(np.float32))
        if max(AT.lati_opposti(H, self.bed)) > LATI_MAX:
            return "oltre questa inclinazione la foto non è credibile"
        s = _px_mm(H, self.bed)
        if not PX_MM_MIN <= s <= PX_MM_MAX:
            return "la foto sarebbe troppo grande o troppo piccola"
        return ""

    def prova(self, c):
        """Mette le maniglie in c se si può. -> "" oppure il motivo per cui restano dov'erano."""
        perche = self._perche(c)
        if not perche:
            self.c = np.asarray(c, float).copy()
        return perche

    # ---------------------------------------------------------------- gesti
    def maniglia(self, i, x, y):
        c = self.c.copy()
        c[i] = (x, y)
        return self.prova(c)

    def sposta(self, dx, dy):
        return self.prova(self.c + [dx, dy])

    def scala(self, f, x, y):
        o = np.array([x, y], float)
        return self.prova(o + (self.c - o) * float(f))

    def ruota(self, gradi, x=None, y=None):
        o = np.array([self.bed[0] / 2 if x is None else x, self.bed[1] / 2 if y is None else y], float)
        a = math.radians(gradi)
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        return self.prova(o + (self.c - o) @ R.T)

    def specchia(self):
        c = self.c.copy()
        c[:, 0] = self.bed[0] - c[:, 0]
        return self.prova(c)

    def riavvicina(self):
        """Le maniglie tornano ai loro posti sul piano, tenendo ferma la foto (dopo averla spostata o girata)."""
        m = self.H()
        p = cv2.perspectiveTransform(self.c0.reshape(-1, 1, 2), m).reshape(-1, 2)
        if np.isfinite(p).all():
            self.c, self.p = self.c0.copy(), p

    def extra(self, sulla_testa=False):
        """Quello che si salva con la calibrazione: è approssimata, la affina il primo lavoro. Se la persona ha
        allineato la foto sulla testa (che sta più in alto del piano) il lavoro cerca una scala più larga."""
        w, h = self.frame_size
        n = self.modello().img_to_bed(np.array([[w / 2.0, h / 2.0]]))[0]
        return {"method": METODO,
                "grossolana": {"nadir": [round(float(v), 1) for v in n], "scala_min": -SCALA_CERCA,
                               "scala_max": AT.SCALA_MAX if sulla_testa else SCALA_CERCA}}


def angoli(bed, rientro=RIENTRO):
    x, y = bed[0] * rientro, bed[1] * rientro
    return np.array([[x, y], [bed[0] - x, y], [bed[0] - x, bed[1] - y], [x, bed[1] - y]], float)


def _modello(H, bed, frame_size, k):
    return CC.CameraModel(H, None, 0, (bed[0] / 2, bed[1] / 2), (bed[0] / 2, bed[1] / 2), bed, frame_size, k=k)


def _iniziale(bed, frame_size, c):
    """Senza calibrazione: tutta la foto si vede e il piano ci sta dentro, dritta (Y del piano verso l'alto)."""
    w, h = frame_size
    s = min(w / bed[0], h / bed[1])
    d = c - [bed[0] / 2, bed[1] / 2]
    return np.stack([w / 2 + s * d[:, 0], h / 2 - s * d[:, 1]], axis=1)


def _convesso(q):
    segni = []
    for i in range(4):
        a, b, c = q[i], q[(i + 1) % 4], q[(i + 2) % 4]
        segni.append((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
    s = np.array(segni)
    lato = max(float(np.hypot(*(q[2] - q[0]))), 1e-9)
    return bool(np.all(s > 1e-3 * lato ** 2) or np.all(s < -1e-3 * lato ** 2))


def _px_mm(H, bed):
    o = np.array([[bed[0] / 2, bed[1] / 2], [bed[0] / 2 + 1, bed[1] / 2], [bed[0] / 2, bed[1] / 2 + 1]], float)
    q = cv2.perspectiveTransform(o.reshape(-1, 1, 2), H).reshape(-1, 2)
    return math.sqrt(abs(float(np.cross(np.r_[q[1] - q[0], 0], np.r_[q[2] - q[0], 0])[2])))
