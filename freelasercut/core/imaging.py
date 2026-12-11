# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Elaborazione immagini per l'incisione raster.

Il campionamento avviene direttamente alla risoluzione di uscita (righe del laser),
seguendo qualunque trasformazione dell'immagine (ruotata, specchiata, scalata):
il dithering lavora sui "punti" che il laser farà davvero, non sui pixel originali.

Valori: 0 = bianco (niente laser) ... 1 = nero (potenza massima).
"""
import math

import cv2
import numpy as np

try:
    from numba import njit
except ImportError:  # pragma: no cover
    njit = None

KERNELS = {
    # (dx, dy, peso), divisore
    "floyd": ([(1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)], 16.0),
    "jarvis": ([(1, 0, 7), (2, 0, 5), (-2, 1, 3), (-1, 1, 5), (0, 1, 7), (1, 1, 5), (2, 1, 3),
                (-2, 2, 1), (-1, 2, 3), (0, 2, 5), (1, 2, 3), (2, 2, 1)], 48.0),
    "stucki": ([(1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4), (0, 1, 8), (1, 1, 4), (2, 1, 2),
                (-2, 2, 1), (-1, 2, 2), (0, 2, 4), (1, 2, 2), (2, 2, 1)], 42.0),
    "atkinson": ([(1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1), (1, 1, 1), (0, 2, 1)], 8.0),
}

_BAYER8 = np.array([
    [0, 32, 8, 40, 2, 34, 10, 42], [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38], [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41], [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37], [63, 31, 55, 23, 61, 29, 53, 21]], dtype=np.float32) / 64.0 + 1 / 128.0

# piccole variazioni di soglia per un futuro retino stocastico (riserva: oggi nessun metodo le usa)
_JITTER = (0.1621, 0.2402, 0.1504, 0.1309, 0.1582, 0.2285, 0.166, 0.1387, 0.1387, 0.127, 0.4707,
           0.4629, 0.4355, 0.0566, 0.2246, 0.166, 0.209, 0.209, 0.1816, 0.1309, 0.127)


def _diffuse_py(img, kx, ky, kw, div):
    h, w = img.shape
    out = np.zeros((h, w), np.uint8)
    buf = img.astype(np.float64).copy()
    n = len(kx)
    for y in range(h):
        rev = y % 2 == 1  # serpentina: meno "vermi" nel dithering
        rng = range(w - 1, -1, -1) if rev else range(w)
        for x in rng:
            old = buf[y, x]
            new = 1.0 if old >= 0.5 else 0.0
            out[y, x] = 1 if new > 0 else 0
            err = (old - new) / div
            for k in range(n):
                xx = x - kx[k] if rev else x + kx[k]
                yy = y + ky[k]
                if 0 <= xx < w and yy < h:
                    buf[yy, xx] += err * kw[k]
    return out


_diffuse = njit(cache=True)(_diffuse_py) if njit is not None else _diffuse_py


def adjust(dark, brightness=0.0, contrast=0.0, gamma=1.0, negative=False):
    """dark: array 0..1 (1 = nero). Luminosità/contrasto -100..100, gamma 0.2..5."""
    d = dark.astype(np.float32)
    if negative:
        d = 1.0 - d
    if brightness:
        d = d - brightness / 200.0  # più luminoso = meno scuro
    if contrast:
        c = (100.0 + contrast) / 100.0
        d = (d - 0.5) * c * c + 0.5 if contrast > 0 else (d - 0.5) * c + 0.5
    d = np.clip(d, 0.0, 1.0)
    if gamma and abs(gamma - 1.0) > 1e-3:
        d = 1.0 - np.power(1.0 - d, 1.0 / gamma)
    return np.clip(d, 0.0, 1.0)


def dither(dark, method, cell_px=6.0, angle=45.0, dot_size=100.0):
    """dark 0..1 -> per 'grayscale' potenza 0..1; altrimenti 0/1 (punto acceso).
    dot_size (0.19.0): solo per le mezzetinte, dimensione del punto in % (100 = l'area del punto segue lo scuro)."""
    if method == "grayscale":
        return dark.astype(np.float32)
    if method == "threshold":
        return (dark >= 0.5).astype(np.float32)
    if method == "bayer":
        h, w = dark.shape
        tile = np.tile(_BAYER8, (h // 8 + 1, w // 8 + 1))[:h, :w]
        return (dark > tile).astype(np.float32)
    if method == "halftone":
        return _halftone(dark, cell_px, angle, dot_size)
    kern, div = KERNELS.get(method, KERNELS["floyd"])
    kx = np.array([k[0] for k in kern], np.int64)
    ky = np.array([k[1] for k in kern], np.int64)
    kw = np.array([k[2] for k in kern], np.float64)
    # nel buffer: 1 = bianco, così la soglia funziona come per la luminosità
    lum = 1.0 - dark.astype(np.float64)
    out = _diffuse(lum, kx, ky, kw, div)
    return (1 - out).astype(np.float32)


def _halftone(dark, cell, angle, dot_size=100.0):
    """Retino a punti tondi: l'area del punto è proporzionale allo scuro medio della cella. dot_size (%) ingrandisce
    o rimpicciolisce tutti i punti lasciando ferma la distanza fra loro (vedi core/halftone)."""
    from .halftone import clamp_size

    h, w = dark.shape
    cell = max(cell, 2.0)
    blur = cv2.GaussianBlur(dark.astype(np.float32), (0, 0), cell / 2.5)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(angle)
    u = xx * math.cos(a) + yy * math.sin(a)
    v = -xx * math.sin(a) + yy * math.cos(a)
    du = (u / cell) - np.floor(u / cell) - 0.5
    dv = (v / cell) - np.floor(v / cell) - 0.5
    dist = np.sqrt(du * du + dv * dv)  # 0 al centro della cella, ~0.707 agli angoli
    radius = np.sqrt(np.clip(blur, 0, 1) / math.pi)  # area = scuro
    size = clamp_size(dot_size) / 100.0
    if size != 1.0:
        radius = radius * np.float32(size)
    return (dist <= radius).astype(np.float32)


def to_dark(pil_image):
    """PIL -> scuro 0..1 (trasparente = bianco)."""
    img = pil_image
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        arr = np.asarray(img).astype(np.float32) / 255.0
        lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
        alpha = arr[..., 3]
        lum = lum * alpha + (1.0 - alpha)
    else:
        lum = np.asarray(img.convert("L")).astype(np.float32) / 255.0
    return 1.0 - lum


def gray_on_white(pil_image):
    """0.23.16: PIL -> grigi uint8 con le parti trasparenti composte sul bianco (come le vede to_dark). Da usare al
    posto di convert("L"), che con un'immagine «LA» o «RGBA» butta via la trasparenza e mostra ciò che c'è sotto."""
    return np.clip(np.rint((1.0 - to_dark(pil_image)) * 255.0), 0, 255).astype(np.uint8)


# 0.22.3: immagini con le parti trasparenti (PNG con lo sfondo trasparente). Lo «scuro» di to_dark è già
# moltiplicato per la trasparenza (trasparente = bianco = 0). Le regolazioni (negativo, luminosità, contrasto,
# gamma) però vanno fatte sul disegno, non sul bianco messo al posto del trasparente: prima il negativo trasformava
# lo sfondo trasparente in nero pieno, e lo incideva. Qui l'unico punto che lo sa fare; usato da tutti.
ALPHA_MODES = ("RGBA", "LA", "P")  # gli stessi modi in cui to_dark usa la trasparenza


def alpha_of(pil_image):
    """PIL -> trasparenza 0..1 (float32, grande come l'immagine), oppure None se l'immagine non ha parti
    trasparenti (nessun canale, o canale tutto pieno): con None ogni strada resta quella di prima."""
    img = pil_image
    if img is None or img.mode not in ALPHA_MODES:
        return None
    a = np.asarray(img.convert("RGBA").getchannel("A"))
    if not a.size or int(a.min()) >= 255:
        return None
    return a.astype(np.float32) / 255.0


def neutral(brightness=0.0, contrast=0.0, gamma=1.0, negative=False):
    """Le regolazioni non cambiano niente (adjust lascia lo scuro com'è)."""
    return not negative and not brightness and not contrast and (not gamma or abs(gamma - 1.0) <= 1e-3)


def unpremultiply(dark, alpha):
    """Scuro già moltiplicato per la trasparenza -> scuro del solo disegno (0 dove è del tutto trasparente)."""
    a = alpha.astype(np.float32)
    out = np.zeros(dark.shape, np.float32)
    np.divide(dark.astype(np.float32), a, out=out, where=a > 1e-6)
    return np.clip(out, 0.0, 1.0)


def adjust_alpha(dark, alpha, brightness=0.0, contrast=0.0, gamma=1.0, negative=False):
    """adjust() che rispetta le parti trasparenti: le regolazioni si fanno sul disegno e il risultato si rimoltiplica
    per la trasparenza, così il trasparente resta sempre 0 (laser spento) e i bordi sfumati restano sfumati.
    Senza trasparenza o con le regolazioni neutre è esattamente adjust() (stesso G-code di prima)."""
    if alpha is None or neutral(brightness, contrast, gamma, negative):
        return adjust(dark, brightness, contrast, gamma, negative)
    d = adjust(unpremultiply(dark, alpha), brightness, contrast, gamma, negative)
    return np.clip(d * alpha.astype(np.float32), 0.0, 1.0)


def alpha_hit_mask(alpha, side=512, threshold=0.05):
    """Trasparenza -> maschera ridotta (lato lungo <= side) delle parti che si vedono, per il clic sulla tela.
    Ogni cella è «piena» se in quel blocco c'è almeno un pixel visibile (massimo, non media: una linea sottile
    non sparisce). -> (maschera bool, fattore di riduzione)."""
    vis = alpha > threshold
    H, W = vis.shape
    f = max(1, int(math.ceil(max(H, W) / float(side))))
    if f == 1:
        return vis, 1
    hh, ww = int(math.ceil(H / f)), int(math.ceil(W / f))
    pad = np.zeros((hh * f, ww * f), bool)
    pad[:H, :W] = vis
    return pad.reshape(hh, f, ww, f).any(axis=(1, 3)), f


# 0.23.12 (rapporto di Marcello, 1306: «Unable to allocate 850 MiB for an array with shape (8251, 13501)»): la griglia
# del laser si calcola a fasce di righe. Prima le coordinate di tutta la griglia stavano in memoria in otto tabelle
# a 64 bit (per 111 milioni di punti quasi 7 GB); ora, oltre al risultato, serve solo la memoria di una fascia.
# I conti sono gli stessi, punto per punto: il G-code non cambia.
GRID_STRIP_CELLS = 2_000_000


def _grid_strips(nx, ny):
    """Fasce di righe [a, b) da circa GRID_STRIP_CELLS celle."""
    rows = max(1, GRID_STRIP_CELLS // max(int(nx), 1))
    for a in range(0, int(ny), rows):
        yield a, min(int(ny), a + rows)


def _grid_local(t, x0, y0, nx, a, b, step):
    """Coordinate locali della foto (lx, ly) per le righe a..b della griglia."""
    jj = np.arange(nx, dtype=np.float64)[None, :]
    ii = np.arange(a, b, dtype=np.float64)[:, None]
    bx = x0 + jj * step
    by = y0 + ii * step
    return t.m11() * bx + t.m21() * by + t.m31(), t.m12() * bx + t.m22() * by + t.m32()


def sample_to_grid(dark, shape_tf_inv, shape_w, shape_h, x0, y0, nx, ny, step):
    """Campiona l'immagine sulla griglia del laser.

    Griglia: colonna j -> x = x0 + j*step; riga i -> y = y0 + i*step (mm, Y su, coordinate piano).
    shape_tf_inv: QTransform piano -> locale immagine (0..w, 0..h, Y su)."""
    H, W = dark.shape
    src = dark.astype(np.float32)
    how = cv2.INTER_AREA if step * W / shape_w < 1 else cv2.INTER_LINEAR
    out = np.empty((int(ny), int(nx)), np.float32)
    for a, b in _grid_strips(nx, ny):
        lx, ly = _grid_local(shape_tf_inv, x0, y0, nx, a, b, step)
        px = (lx / shape_w) * W - 0.5
        py = (1.0 - ly / shape_h) * H - 0.5
        part = cv2.remap(src, px.astype(np.float32), py.astype(np.float32), how,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
        part[~((lx >= 0) & (lx <= shape_w) & (ly >= 0) & (ly <= shape_h))] = 0.0
        out[a:b] = part
    return out


def grid_inside(shape_tf_inv, shape_w, shape_h, x0, y0, nx, ny, step):
    """0.20.3: celle della griglia del laser che cadono dentro il rettangolo della foto (come in sample_to_grid).
    Serve dopo le regolazioni: negativo, luminosità e contrasto non devono accendere il laser fuori dalla foto
    (con una foto ruotata gli angoli del riquadro che la contiene si incidevano)."""
    out = np.empty((int(ny), int(nx)), bool)
    for a, b in _grid_strips(nx, ny):  # 0.23.12: a fasce, come sample_to_grid
        lx, ly = _grid_local(shape_tf_inv, x0, y0, nx, a, b, step)
        out[a:b] = (lx >= 0) & (lx <= shape_w) & (ly >= 0) & (ly <= shape_h)
    return out


def warmup():
    """Compila in anticipo il dithering (prima volta: ~1 s), così il primo lavoro non attende."""
    dither(np.random.rand(8, 8).astype(np.float32), "floyd")
