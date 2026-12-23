# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Calibrazione approssimata della telecamera dall'alto con i clic della persona.

La testa va in cinque punti del piano (i quattro angoli e il centro, a laser spento); in ogni foto la persona clicca
sulla testa, sempre nello stesso punto. Ogni clic lega un punto noto del piano (mm) a un punto della foto (px): da lì
una prospettiva, controllata (clic che non tornano con gli altri, inclinazione non credibile). Il punto cliccato sta
in alto sulla testa e non sul piano: la calibrazione è approssimata e la sistema il primo lavoro misurato
(core.autocal_lavori), che cerca scala e spostamento attorno al punto sotto la telecamera.
Solo conti: nessuna finestra, nessun movimento."""
import math

import cv2
import numpy as np

from .. import camera_calib as CC
from . import autocal_testa as AT

MIN_CLIC = 3  # con meno non si calcola niente
CLIC_FUORI = 0.02  # della diagonale della foto (44 px a 1920 × 1080): oltre, i clic non tornano fra loro
LATI_MAX = AT.PROSP_LATI_MAX + AT.PROSP_LATI_SFUMA  # inclinazione massima credibile (rapporto fra lati opposti)
PX_MM_MIN, PX_MM_MAX = 0.5, 8.0  # scala credibile della foto
# Ricerca della scala per il primo lavoro. Il punto cliccato (per esempio il centro della ventola) sta più in alto
# del punto preso dal giro automatico: sul B1 vero (21/12) serviva 0,40–0,42, con 0,30 il primo lavoro non agganciava
SCALA_MAX = 0.45
METODO = "clic sulla testa"


def punti_da_visitare(box):
    """I punti dove va la testa dentro box = (x0, y0, x1, y1) mm: prima il centro (lì la testa si riconosce meglio e
    il clic fa da esempio per gli altri), poi i quattro angoli partendo da quello dello zero (x0, y0)."""
    x0, y0, x1, y1 = (float(v) for v in box)
    return [((x0 + x1) / 2.0, (y0 + y1) / 2.0), (x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def rientra(p, centro, quota=0.1, bed=(1.0, 1.0)):
    """Il punto p spostato verso il centro di un decimo del piano (per «Qui non si vede»)."""
    dx, dy = float(centro[0]) - float(p[0]), float(centro[1]) - float(p[1])
    d = math.hypot(dx, dy)
    passo = quota * max(float(bed[0]), float(bed[1]))
    if d <= passo or d < 1e-9:
        return (float(centro[0]), float(centro[1]))
    return (float(p[0]) + dx / d * passo, float(p[1]) + dy / d * passo)


class Esito:
    def __init__(self):
        self.ok = False
        self.modello = None
        self.motivo = ""
        self.valori = ()
        self.avvisi = []
        self.rifare = False  # i clic non tornano fra loro: vanno rifatti sulle stesse foto
        self.scarti_px = None  # per clic: distanza fra il clic e dove lo mette il modello
        self.nadir = None  # punto del piano sotto il centro della foto (mm)
        self.n = 0
        self.prospettiva = False

    def extra(self):
        return {"method": METODO, "grossolana": {"nadir": [round(float(v), 1) for v in (self.nadir or (0.0, 0.0))],
                                                 "scala_max": SCALA_MAX, "viste": int(self.n)}}


def _modello(H, bed, frame_size, k=None):
    centro = (float(bed[0]) / 2.0, float(bed[1]) / 2.0)
    mod = CC.CameraModel(np.asarray(H, np.float64), None, 0, centro, (50.0, 50.0),
                         (float(bed[0]), float(bed[1])), (int(frame_size[0]), int(frame_size[1])))
    if k is not None:
        mod.k = (float(k[0]), float(k[1]))
    return mod


def _calcola(B, I):
    """Prospettiva con 4 o più clic, similitudine con 3. -> (H, prospettiva?)"""
    if len(B) >= 4:
        H, _ = cv2.findHomography(B.reshape(-1, 1, 2), I.reshape(-1, 1, 2), 0)
        if H is not None and abs(np.linalg.det(H)) > 1e-12:
            return H, True
    H, _sp = AT._simile(B, I)
    return H, False


def _scarti(H, B, I):
    return np.hypot(*(cv2.perspectiveTransform(B.reshape(-1, 1, 2), H).reshape(-1, 2) - I).T)


def _px_mm(H, bed):
    bx, by = float(bed[0]), float(bed[1])
    q = cv2.perspectiveTransform(np.array([[[0.0, 0.0]], [[bx, 0.0]], [[0.0, by]]]), H).reshape(-1, 2)
    return float(np.hypot(*(q[1] - q[0])) / bx), float(np.hypot(*(q[2] - q[0])) / by)


def _convesso(H, bed):
    """Il piano nella foto resta un quadrilatero convesso, nello stesso verso (niente ribaltamenti)."""
    bx, by = float(bed[0]), float(bed[1])
    q = cv2.perspectiveTransform(np.array([[[0.0, 0.0]], [[bx, 0.0]], [[bx, by]], [[0.0, by]]]), H).reshape(-1, 2)
    segni = []
    for i in range(4):
        a, b, c = q[i], q[(i + 1) % 4], q[(i + 2) % 4]
        segni.append(np.sign((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])))
    return all(s == segni[0] and s != 0 for s in segni)


def calibra(punti, clic, bed, frame_size, k=None):
    """punti: [(x, y)] mm del piano dove stava la testa; clic: [(u, v) | None] px nella foto (None = non si vede).
    k: lente della calibrazione di prima, se è la stessa telecamera. -> Esito."""
    es = Esito()
    usati = [i for i, c in enumerate(clic) if c is not None]
    es.n = len(usati)
    if len(usati) < MIN_CLIC:
        es.motivo = "servono almeno {0} punti in cui si vede la testa: ne hai indicati {1}"
        es.valori = (MIN_CLIC, len(usati))
        return es
    B = np.array([punti[i] for i in usati], np.float64)
    I = np.array([clic[i] for i in usati], np.float64)
    w, h = float(frame_size[0]), float(frame_size[1])
    diag = math.hypot(w, h)
    H, es.prospettiva = _calcola(B, I)
    if H is None:
        es.motivo = "i clic non descrivono un piano visto dall'alto: rifalli"
        return es
    # Con cinque clic la prospettiva (otto numeri) ha solo due controlli in più: un clic sbagliato si vede come scarto
    # fra il clic e il modello, ma non sempre (dipende dal verso dell'errore). Provato sui clic veri del B1 (21/12):
    # scarto massimo 3,9 px; con clic imprecisi di 12 px al massimo 38; un clic sbagliato di 100–150 px dà di solito
    # 24–36. Quale clic è sbagliato invece non si può dire (il modello si piega verso quello sbagliato): oltre
    # CLIC_FUORI si chiede di rifarli tutti sulle stesse foto, senza muovere la testa. Il resto lo vede la persona
    # nella foto raddrizzata e lo corregge il primo lavoro.
    r = _scarti(H, B, I)
    if len(usati) >= 5 and float(r.max()) > CLIC_FUORI * diag:
        es.rifare = True
        es.motivo = ("i clic non tornano bene fra loro: rifalli, sulla testa e sempre nello stesso punto (per esempio il "
                     "centro della ventola)")
        return es
    sx, sy = _px_mm(H, bed)
    if (not _convesso(H, bed) or max(AT.lati_opposti(H, bed)) > LATI_MAX
            or not (PX_MM_MIN <= sx <= PX_MM_MAX and PX_MM_MIN <= sy <= PX_MM_MAX)):
        es.motivo = "i clic non descrivono un piano visto dall'alto: rifalli"
        return es
    es.scarti_px = [float(v) for v in _scarti(H, B, I)]
    es.modello = _modello(H, bed, frame_size, k)
    nad = es.modello.img_to_bed(np.array([[w / 2.0, h / 2.0]]))[0]
    es.nadir = (float(nad[0]), float(nad[1]))
    if len(usati) < 5:
        es.avvisi.append(("la testa si vedeva solo in {0} punti su 5: la calibrazione è più approssimata del solito, la "
                          "sistema il primo lavoro", len(usati)))
    es.ok = True
    return es
