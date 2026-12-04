# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Tessere sintetiche per provare la «Taratura in un colpo» (core/taratura.py) con una risposta del materiale NOTA.

Non è una prova da sola: la usano test_v2311_taratura.py e la camera finta del simulatore nelle prove.
Il materiale ha un colore, una trama (venature) e una risposta alla potenza: la frazione f(p) di cui la cella scurisce
(o schiarisce verso il bianco). La verità (contrasto L* vero per ogni potenza e ginocchio vero) si calcola dalla stessa
risposta, senza passare dall'analisi: così le prove confrontano l'analisi con un numero che non ha calcolato lei.
"""
import math

import cv2
import numpy as np


class Materiale:
    def __init__(self, colore=(120, 175, 215), trama=6.0, f_max=0.78, p0=4.0, tau=10.0, schiarisce=False,
                 scava=None, alone=0.0, seme=1):
        self.colore = np.array(colore, np.float32)  # BGR
        self.trama = float(trama)  # ampiezza delle venature (livelli 0..255)
        self.f_max, self.p0, self.tau = f_max, p0, tau
        self.schiarisce = schiarisce
        self.scava = scava  # potenza oltre la quale il fondo torna più chiaro
        self.alone = alone  # frazione dell'effetto che finisce in un anello di 1,5 mm intorno alla cella
        self.seme = seme

    def f(self, p):
        """Frazione dell'effetto alla potenza p (%)."""
        e = max(0.0, float(p) - self.p0)
        v = self.f_max * (1.0 - math.exp(-e / self.tau))
        if self.scava is not None and p > self.scava:
            v *= max(0.45, 1.0 - 0.6 * (p - self.scava) / self.scava)
        return v

    def colore_dopo(self, p):
        c = self.colore
        f = self.f(p)
        return c + (255.0 - c) * f if self.schiarisce else c * (1.0 - f)

    def contrasto_vero(self, p):
        """Contrasto L* vero (positivo) della cella incisa a p."""
        def L(bgr):
            a = np.clip(np.array(bgr, np.float32).reshape(1, 1, 3), 0, 255).astype(np.uint8)
            return float(cv2.cvtColor(a.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)[0, 0, 0])
        return abs(L(self.colore_dopo(p)) - L(self.colore))

    def ginocchio_vero(self, p_lo, p_hi, frac=0.9):
        """Potenza dove il contrasto vero arriva al 90 % del massimo raggiunto nel campo provato."""
        ps = np.exp(np.linspace(math.log(p_lo), math.log(p_hi), 4000))
        cs = np.array([self.contrasto_vero(p) for p in ps])
        top = cs.max()
        i = int(np.argmax(cs >= frac * top))
        return float(ps[i])


def fondo(shape, mat, ppm, rng):
    """Il materiale nudo: colore, venature lungo X con ondulazioni, macchie lente."""
    H, W = shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ph = rng.uniform(0, 6.28)
    ven = np.sin((yy / ppm) * 2.1 + 0.8 * np.sin(xx / ppm * 0.13 + ph)) + 0.5 * np.sin((yy / ppm) * 5.3 + ph)
    lento = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 6 * ppm)
    lento /= max(float(np.abs(lento).max()), 1e-6)
    fine = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.6 * ppm)
    tex = mat.trama * (0.6 * ven + 0.25 * lento + 0.6 * fine)
    img = np.empty((H, W, 3), np.float32)
    img[:] = mat.colore
    return img + tex[..., None] * np.array([0.8, 1.0, 1.0], np.float32)


def incidi(img, mat, tessera, zona, ppm, celle):
    """Le celle incise sull'immagine (in posto): scurite o schiarite della frazione f(p) e, se c'è, l'alone."""
    from freelasercut.core import taratura as T

    out = img.copy()
    for c in celle:
        if c.potenza <= 0:
            continue
        f = mat.f(c.potenza)
        if mat.alone > 0:
            a0, a1, b0, b1 = T._box(zona, ppm, (c.x - 1.5, c.y - 1.5, c.w + 3, c.h + 3), shape=img.shape[:2])
            fa = mat.alone * f
            reg = out[a0:a1, b0:b1]
            out[a0:a1, b0:b1] = reg + (255 - reg) * fa if mat.schiarisce else reg * (1 - fa)
        a0, a1, b0, b1 = T._box(zona, ppm, c.rect, shape=img.shape[:2])
        reg = img[a0:a1, b0:b1]
        out[a0:a1, b0:b1] = reg + (255 - reg) * f if mat.schiarisce else reg * (1 - f)
    return out


def foto(img, rng, rumore=2.0, guadagno=1.0, offset=0.0, sposta=(0.0, 0.0), ruota=0.0):
    """Lo scatto: esposizione, rumore e (se si vuole) camera spostata o ruotata (px, gradi)."""
    H, W = img.shape[:2]
    out = img * guadagno + offset
    if sposta != (0.0, 0.0) or ruota:
        M = cv2.getRotationMatrix2D((W / 2, H / 2), ruota, 1.0)
        M[0, 2] += sposta[0]
        M[1, 2] += sposta[1]
        out = cv2.warpAffine(out, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    out = out + rng.normal(0, rumore, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8)
