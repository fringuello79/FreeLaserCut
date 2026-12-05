# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.11 (funzione in prova) — «Taratura in un colpo»: il materiale si tara sul pezzo, con la camera del piano.

Progetto: freeburn/proposta-taratura-in-un-colpo.md (v3, dopo la revisione critica). Qui c'è la fase F2: incisione,
un livello alla volta, alle condizioni di quel livello. Niente Qt (salvo il generatore del G-code che usa i suoi
tipi): si prova tutto con immagini sintetiche.

Modello del dato
- Coordinate: millimetri del piano (X verso destra, Y verso il fondo), come in tutto il programma.
- Le foto della tessera sono «raddrizzate» sul piano con la calibrazione della camera: riga 0 = Y più grande,
  colonna 0 = X più piccola della zona (stesso verso di CameraModel.rectify). ppm = pixel per mm della foto.
- Luminosità: L* di CIE Lab (0 nero … 100 bianco), che segue la percezione, non i valori RGB.
- Una cella = rettangolo w × h (w lungo il verso della scansione), incisa con il generatore vero (gcode.generate),
  con le impostazioni del livello da tarare: cambia SOLO la potenza (A2 della proposta).
- Per ogni cella: ΔL* = L* dopo − L* prima (stessi pixel, foto allineate), corretto per lo spostamento di luce
  misurato sul materiale nudo. Il contrasto c = ΔL* con il segno del materiale (scurisce o schiarisce: A6).

Strade che cambiano il dato: potenza (scelta qui), velocità, interlinea, passate, M3/M4, aria, overscan, angolo e
bidirezionale (del livello, mai cambiati qui tranne le passate quando il materiale non segna), luce della stanza e
esposizione della camera (corrette sul nudo), posizione della camera (allineamento prima/dopo, residuo misurato).

Invarianti: nessuna cella fuori dal piano o dalla zona vista dalla camera; il risultato «alta» solo se tutti i
controlli numerici passano (F della proposta); un materiale vietato non si tara mai.

0.23.12 (Ale, 5/12/2026: pezzo bucato e macchina in protezione alla prova sul B1 40W): la potenza non ha più un tetto
in percentuale ma in ENERGIA (J/mm² = watt × % / (mm/s × interlinea) × passate), con i limiti di
core/taratura_limiti.py ricavati dalle tabelle ufficiali. Invarianti nuovi: nessuna cella oltre il tetto del giro;
un giro non supera mai il doppio dell'energia più alta già provata, e solo se la misura dice che non basta; mai
oltre il massimo del materiale né un terzo dell'energia di taglio; dopo una fermata il giro dopo ha la potenza
massima dimezzata; senza i watt del laser la taratura non parte; il lavoro di un giro che supera il limite non si
genera (ValueError).
"""
import json
import math
import os
import random
import re
import time
from dataclasses import asdict, dataclass, field, replace

import numpy as np

from freelasercut.i18n import tr  # noqa: E402

VERSIONE = 1
FILE = "tarature.json"
MAX_GIRI = 3
CELLE_SCALA = 8  # potenze del giro 1 (scala logaritmica)
COLONNE = 5
RIGHE_BLOCCO = 2  # ogni giro ha il suo blocco di 2 × 5 celle
GAP = 3.0  # mm fra le celle (A11: calore e fumo della vicina)
BORDO = 4.0  # mm di materiale nudo intorno alla tessera (allineamento e luce)
MARGINE_CELLA = 0.2  # parte della cella lasciata fuori dalla misura su ogni lato (bordi, rincorse)
PX_UTILI_MIN = 12  # pixel misurati sul lato corto della cella (A9)
RESIDUO_STOP = 0.30  # mm: oltre, le foto non coincidono più (A5)
RESIDUO_ALTA = 0.15
SPOSTAMENTO_MAX = 3.0  # mm: oltre, la camera si è mossa (o il pezzo)
SIGMA_MIN = 0.3  # L*: sotto non si scende (quantizzazione della camera)
P_MIN = 0.5  # % più bassa che si prova
PLATEAU_REL = 0.08  # le ultime celle sono «piatte» se differiscono meno di così (o di 2σ)

GIRI_PREVISTI = 2  # per la stima del tempo: il terzo giro si fa solo se serve
TEMPO_LUNGO = 8 * 60.0  # s: oltre, la finestra lo dice prima di partire
# materiali della finestra (0.23.12: i limiti non sono più qui ma, in energia, in core/taratura_limiti.py)
MATERIALI = ("legno", "mdf", "cartone", "carta", "pelle", "sughero", "acrilico_scuro", "ardesia", "anodizzato",
             "altro")
# materiali che non si lavorano mai (gas tossici o corrosivi): «materiali» di Lucio e sicurezza (G della proposta)
_VIETATI = re.compile(r"\b(?:pvc|vinil\w*|vynil\w*|similpelle|ecopelle|finta pelle|skai|forex|policarbonat\w*|lexan|"
                      r"abs|teflon|ptfe|vetroresina|fibra di vetro|neoprene|gomma sintetica|polistirol\w*|"
                      r"faux leather|vinyl|polycarbonate|fiberglass|kunstleder)\b", re.I)


# ====================================================================== controlli prima di partire
def materiale_vietato(nome):
    """Il motivo per cui il materiale non si lavora, o None."""
    if _VIETATI.search(str(nome or "")):
        return tr("Questo materiale non si lavora con il laser: bruciando fa gas tossici o corrosivi (PVC, vinile, "
                  "similpelle, policarbonato e simili). La taratura non parte.")
    return None


def macchina_adatta(profile, rotativo=False):
    """Il motivo per cui con questa macchina «In un colpo» non si può usare, o None."""
    if getattr(profile, "galvo", False):
        return tr("Gli incisori galvo non sono ancora pilotati per la taratura: usa «A occhio» o «Dalla tabella».")
    if getattr(profile, "power_knob", False) or getattr(profile, "k40_board", ""):
        return tr("Sulla K40 la potenza si regola con la manopola: la taratura in un colpo arriverà più avanti. Per ora "
                  "usa «A occhio».")
    if rotativo:
        return tr("Con il rotativo acceso la taratura non si fa: spegnilo e metti il pezzo piatto sul piano.")
    return None


def livello_adatto(cs):
    """Il motivo per cui il livello non si tara qui, o None. Si tarano Riempimento e Immagine (incisione)."""
    if cs is None:
        return tr("Scegli un livello da tarare.")
    if cs.mode == "line":
        return tr("Il livello è in Linea (taglio o contorno): la taratura del taglio arriverà più avanti. Per ora "
                  "usa «A occhio» con il test materiale in Linea.")
    if cs.mode not in ("fill", "image"):
        return tr("Questo tipo di livello non si tara qui.")
    if float(cs.speed) <= 0:
        return tr("Il livello ha velocità zero.")
    return None


# ====================================================================== condizioni del livello
@dataclass
class Condizioni:
    """Le condizioni del livello alle quali vale la taratura (il «dominio di validità», E della proposta)."""
    modo: str = "fill"
    velocita: float = 3000.0  # mm/min
    interlinea: float = 0.1  # mm
    passate: int = 1
    comando: str = "M4"  # M4 (potenza che segue la velocità) o M3 (costante)
    aria: bool = True
    overscan: float = 2.5
    angolo: float = 0.0
    bidirezionale: bool = True
    watt: float = 0.0  # 0.23.12: watt ottici del laser con cui si sono fatti i conti dell'energia (0 = non noti)

    @classmethod
    def dal_livello(cls, cs, watt=0.0):
        intervallo = float(cs.interval)
        if cs.mode == "image":  # foto: le righe sono alla risoluzione della foto
            intervallo = 25.4 / max(float(cs.dpi), 1.0)
        return cls(modo=cs.mode, velocita=float(cs.speed), interlinea=round(max(intervallo, 0.01), 4),
                   passate=max(1, int(cs.passes)), comando="M3" if cs.constant_power else "M4", aria=bool(cs.air),
                   overscan=float(cs.overscan), angolo=float(cs.angle), bidirezionale=bool(cs.bidirectional),
                   watt=float(watt or 0.0))

    def energia(self, potenza, passate=None):
        """J/mm² di una cella a quella potenza (inf se i watt non sono noti: così nessun controllo passa per caso)."""
        from . import taratura_limiti as L

        if self.watt <= 0:
            return float("inf")
        return L.energia(self.watt, potenza, self.velocita, self.interlinea, self.passate if passate is None else passate)

    def testo(self):
        from .. import units

        return tr("{0} · interlinea {1:g} mm · {2} passata/e · {3} · aria {4}", units.fmt(self.velocita),
                  self.interlinea, self.passate, self.comando, tr("sì") if self.aria else tr("no"))


# ====================================================================== tessera
@dataclass
class Cella:
    blocco: int  # 0 = giro 1, 1 = giro 2, 2 = giro 3
    posto: int  # 0..9 dentro il blocco
    x: float
    y: float
    w: float
    h: float
    tipo: str = ""  # scala | zero | ripetuta (vuoto = non ancora usata)
    potenza: float = 0.0
    passate: int = 1

    @property
    def rect(self):
        return (self.x, self.y, self.w, self.h)


@dataclass
class Tessera:
    x0: float
    y0: float
    w: float  # cella (mm, lungo la scansione)
    h: float
    celle: list = field(default_factory=list)

    @property
    def larghezza(self):
        return COLONNE * self.w + (COLONNE - 1) * GAP + 2 * BORDO

    @property
    def altezza(self):
        righe = MAX_GIRI * RIGHE_BLOCCO
        return righe * self.h + (righe - 1) * GAP + 2 * BORDO

    @property
    def rect(self):
        return (self.x0, self.y0, self.larghezza, self.altezza)

    def blocco(self, b):
        return [c for c in self.celle if c.blocco == b]


def misura_cella(ppm_camera, interlinea=0.1):
    """Lato corto della cella (mm) perché sul lato corto restino almeno PX_UTILI_MIN pixel misurati, oppure None se la
    camera vede troppo poco (servirebbero celle più alte di 12 mm: meglio il telefono). Almeno 10 righe di incisione."""
    if not ppm_camera or ppm_camera <= 0:
        return None
    h = PX_UTILI_MIN / ((1 - 2 * MARGINE_CELLA) * float(ppm_camera))
    h = max(h, 4.0, 10 * float(interlinea))
    h = math.ceil(h * 2) / 2.0
    return None if h > 12.0 else h


def tessera(x0, y0, h):
    """La tessera con l'angolo in basso a sinistra in (x0, y0): tre blocchi di 2 × 5 celle, il giro 1 in basso.
    0.23.12: celle quadrate (prima larghe il doppio): stessa lettura, circa il 38 % di tempo in meno a giro."""
    w = max(float(h), 8.0)
    t = Tessera(float(x0), float(y0), w, h)
    for b in range(MAX_GIRI):
        for r in range(RIGHE_BLOCCO):
            for c in range(COLONNE):
                riga = b * RIGHE_BLOCCO + r
                x = t.x0 + BORDO + c * (w + GAP)
                y = t.y0 + BORDO + riga * (h + GAP)
                t.celle.append(Cella(b, r * COLONNE + c, x, y, w, h))
    return t


def potenze_log(a, b, n):
    a, b = max(float(a), P_MIN), max(float(b), P_MIN)
    if n <= 1 or abs(b - a) < 1e-9:
        return [round(a, 2)] * max(n, 1)
    r = (b / a) ** (1.0 / (n - 1))
    return [round(a * r ** i, 2) for i in range(n)]


def assegna(t, blocco, potenze, passate, ripeti=None, zero=True, seme=0):
    """Mette le potenze nelle celle del blocco, in posti mescolati (A11): una cella «zero» (non si incide: misura il
    rumore) e una «ripetuta» (stessa potenza di un'altra: misura la ripetibilità). -> le celle da incidere, nell'ordine
    in cui incidere (anche questo mescolato, così calore e fumo non diventano una tendenza)."""
    celle = t.blocco(blocco)
    voci = [("scala", p) for p in potenze]
    if ripeti is not None:
        voci.append(("ripetuta", float(ripeti)))
    if zero:
        voci.append(("zero", 0.0))
    if len(voci) > len(celle):
        raise ValueError("troppe celle per il blocco")
    rnd = random.Random(1000 + 17 * blocco + seme)
    posti = list(range(len(celle)))
    rnd.shuffle(posti)
    for c in celle:
        c.tipo, c.potenza, c.passate = "", 0.0, passate
    for (tipo, p), k in zip(voci, posti):
        celle[k].tipo, celle[k].potenza, celle[k].passate = tipo, p, passate
    da_incidere = [c for c in celle if c.tipo in ("scala", "ripetuta")]
    rnd.shuffle(da_incidere)
    # mai due potenze vicine una dopo l'altra (se capita, si scambia con la successiva)
    for i in range(1, len(da_incidere)):
        if abs(da_incidere[i].potenza - da_incidere[i - 1].potenza) < 1e-9 and i + 1 < len(da_incidere):
            da_incidere[i], da_incidere[i + 1] = da_incidere[i + 1], da_incidere[i]
    return da_incidere


# ====================================================================== G-code: il generatore vero
def lavoro(profile, cs, celle, opts, watt=0.0, limite=None):
    """Il lavoro del giro: ogni cella è un rettangolo su un livello suo, copia del livello da tarare in cui cambia solo
    la potenza (e le passate se il giro le raddoppia). Le priorità danno l'ordine. Stesso generatore dei lavori veri:
    stesso overscan, stessa interlinea, stesso M3/M4, stessa aria (A2 della proposta).
    0.23.12, ultima difesa: con limite (J/mm²) e watt, se una cella supera il limite il lavoro NON si genera."""
    from PySide6.QtGui import QTransform

    from . import gcode
    from .document import Document, RectShape

    doc = Document()
    src = cs.cleaned() if hasattr(cs, "cleaned") else cs
    cond = Condizioni.dal_livello(src, watt)
    if limite is not None:
        for c in celle:
            e = cond.energia(c.potenza, c.passate)
            if not e <= float(limite) * 1.001:
                raise ValueError(f"cella a {c.potenza:g} % × {c.passate}: {e:.2f} J/mm² oltre il limite di "
                                 f"{float(limite):.2f}")
    for k, c in enumerate(celle):
        lc = replace(src, index=k, name=f"T{k + 1} {c.potenza:g}%", mode="fill", power_max=float(c.potenza),
                     power_min=min(float(src.power_min), float(c.potenza)), passes=int(c.passate), output=True,
                     show=True, priority=k, interval=cond.interlinea, pause_before=False, kerf=0.0, tabs=False,
                     ramp=False, gray_power=False, perforate=False, z_step=0.0, burn_curve="")
        doc.layers[k] = lc
        r = RectShape(c.w, c.h, layer=k)
        b = r.bounds()
        r.apply(QTransform.fromTranslate(c.x - b.x(), c.y - b.y()))
        doc.add(r)
    o = replace(opts, start_from="absolute", only_ids=None, rotary=None, optimize=False, inner_first=False,
                name="taratura")
    return gcode.generate(doc, profile, o)


# ====================================================================== foto
def luminanza(img):
    """L* (0..100) di un'immagine BGR uint8 o già in scala di grigi."""
    import cv2

    a = np.asarray(img)
    if a.ndim == 2:
        a = cv2.cvtColor(np.clip(a, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    f = a.astype(np.float32) / 255.0
    return cv2.cvtColor(f, cv2.COLOR_BGR2LAB)[..., 0]


def mediana_scatti(frames):
    """Più scatti della stessa scena → mediana per pixel (sfarfallio delle luci, rumore: A17)."""
    fr = [np.asarray(f) for f in frames if f is not None]
    if not fr:
        return None
    if len(fr) == 1:
        return fr[0]
    return np.median(np.stack(fr, 0), axis=0).astype(np.uint8)


def zona_foto(t, margine=3.0):
    """Zona del piano da fotografare (mm): la tessera più un margine."""
    x, y, w, h = t.rect
    return (x - margine, y - margine, w + 2 * margine, h + 2 * margine)


def raddrizza(frame, model, zona, ppm):
    """La zona del piano vista dall'alto, ppm pixel per mm, dalla foto della camera calibrata."""
    import cv2

    x0, y0, w, h = zona
    W, H = int(round(w * ppm)), int(round(h * ppm))
    jj, ii = np.meshgrid(np.arange(W), np.arange(H))
    xs = x0 + (jj + 0.5) / ppm
    ys = y0 + h - (ii + 0.5) / ppm
    img = model.bed_to_img(np.stack([xs.ravel(), ys.ravel()], axis=1))
    mx = img[:, 0].reshape(H, W).astype(np.float32)
    my = img[:, 1].reshape(H, W).astype(np.float32)
    return cv2.remap(frame, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def ppm_camera(model, x, y):
    """Pixel della camera per mm del piano nel punto (x, y), sul lato peggiore (A9)."""
    p = model.bed_to_img(np.array([[x, y], [x + 1.0, y], [x, y + 1.0]]))
    return float(min(np.hypot(*(p[1] - p[0])), np.hypot(*(p[2] - p[0]))))


def dentro_camera(model, rect):
    """La zona (mm) sta tutta dove la camera è calibrata?"""
    if model is None:
        return False
    v = getattr(model, "valid", None)
    if v is None:
        bx, by = model.bed
        v = (0.0, 0.0, bx, by)
    x, y, w, h = rect
    return x >= v[0] - 1e-6 and y >= v[1] - 1e-6 and x + w <= v[0] + v[2] + 1e-6 and y + h <= v[1] + v[3] + 1e-6


# ====================================================================== misura
class ErroreMisura(Exception):
    """La misura non si può fare: il testo dice perché e che cosa fare."""


@dataclass
class Misura:
    """Il giro letto dalle foto."""
    blocco: int
    celle: list  # [(Cella, ΔL*, alone ΔL*)] per le celle con un tipo
    deriva: float  # spostamento di luce del nudo (L*), già tolto
    spostamento: tuple  # mm (dx, dy) fra prima e dopo
    residuo: object  # mm, o None se non misurabile (materiale senza trama)
    trama: float  # L*: quanto è «disegnato» il nudo
    sigma_pixel: float  # rumore di un pixel (L*), dal nudo
    px_utili: int
    L_nudo: float


def _px(zona, ppm, x, y):
    x0, y0, w, h = zona
    return (x - x0) * ppm, (y0 + h - y) * ppm


def _box(zona, ppm, rect, dentro=0.0, shape=None):
    x, y, w, h = rect
    u0, v1 = _px(zona, ppm, x + dentro, y + dentro)
    u1, v0 = _px(zona, ppm, x + w - dentro, y + h - dentro)
    a0, a1, b0, b1 = int(math.ceil(v0)), int(math.floor(v1)), int(math.ceil(u0)), int(math.floor(u1))
    if shape is not None:
        a0, b0 = max(a0, 0), max(b0, 0)
        a1, b1 = min(a1, shape[0]), min(b1, shape[1])
    return a0, a1, b0, b1


def _mascera_nudo(shape, zona, ppm, t, allarga=1.5):
    m = np.ones(shape, bool)
    bordo = int(round(1.0 * ppm))
    m[:bordo, :] = m[-bordo:, :] = False
    m[:, :bordo] = m[:, -bordo:] = False
    for c in t.celle:
        if c.tipo in ("scala", "ripetuta") or c.potenza > 0:
            a0, a1, b0, b1 = _box(zona, ppm, (c.x - allarga, c.y - allarga, c.w + 2 * allarga, c.h + 2 * allarga),
                                  shape=shape)
            m[a0:a1, b0:b1] = False
    return m


def _passa_alto(L, nudo=None):
    """La trama del materiale: differenza di due sfocature (in pixel), senza le variazioni lente di luce. Con nudo,
    le celle incise sono prima riempite con la media del materiale intorno (convoluzione normalizzata): così il filtro
    non vede i loro bordi e la trama si legge anche vicino alle celle."""
    import cv2

    L = L.astype(np.float32)
    if nudo is not None and nudo.any() and not nudo.all():
        w = nudo.astype(np.float32)
        fill = cv2.GaussianBlur(L * w, (0, 0), 6.0) / np.maximum(cv2.GaussianBlur(w, (0, 0), 6.0), 1e-3)
        L = np.where(nudo, L, fill)
    return cv2.GaussianBlur(L, (0, 0), 1.2) - cv2.GaussianBlur(L, (0, 0), 3.6)


def _sposta(img, d):
    """img(x + d): l'immagine letta spostata di d = (dx, dy) pixel (interpolazione lineare)."""
    import cv2

    M = np.array([[1, 0, d[0]], [0, 1, d[1]]], np.float32)
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def _ncc(a, b, m):
    am, bm = a[m], b[m]
    am = am - am.mean()
    bm = bm - bm.mean()
    den = math.sqrt(float((am * am).sum()) * float((bm * bm).sum()))
    return float((am * bm).sum()) / den if den > 0 else 0.0


CORRELAZIONE = 9.0  # pixel vicini che il filtro rende simili: la varianza della stima va moltiplicata per tanto


def _lk(a, b, m, d, iters=40, cov=False):
    """Rifinitura sub-pixel (Lucas–Kanade, solo traslazione, con guadagno e scostamento della luce): il d che fa
    coincidere b(x + d) con a(x) sui pixel m. -> d, oppure None se non converge. Con cov=True -> (d, covarianza 2×2
    della stima in px²): grande nelle direzioni in cui la trama non dice niente (le venature dritte non fissano lo
    spostamento lungo le venature)."""
    d = np.array(d, np.float64)
    fatto = False
    for _ in range(iters):
        bw = _sposta(b, d)
        gy, gx = np.gradient(bw)
        A = np.stack([gx[m], gy[m], bw[m], np.ones(int(m.sum()))], 1).astype(np.float64)
        r = (a[m] - bw[m]).astype(np.float64)
        try:
            sol, *_ = np.linalg.lstsq(A, r, rcond=None)
        except np.linalg.LinAlgError:
            return None
        g = 1.0 + sol[2]
        step = -sol[:2] / max(g, 1e-3)
        d -= step  # b(x + d - step) ≈ b + ∇b·(-step): il segno segue la scelta di _sposta
        if not np.isfinite(d).all() or np.abs(d).max() > 200:
            return None
        if np.hypot(*step) < 1e-3:
            fatto = True
            break
    if not cov:
        return d
    bw = _sposta(b, d)
    gy, gx = np.gradient(bw)
    A = np.stack([gx[m], gy[m], bw[m], np.ones(int(m.sum()))], 1).astype(np.float64)
    r = (a[m] - bw[m]).astype(np.float64)
    sol, *_ = np.linalg.lstsq(A, r, rcond=None)
    res = r - A @ sol
    s2 = float(res @ res) / max(len(r) - 4, 1) * CORRELAZIONE
    try:
        C = s2 * np.linalg.inv(A.T @ A)[:2, :2]
    except np.linalg.LinAlgError:
        C = np.eye(2) * 1e6
    return (d if fatto or True else d), C


def allinea(prima, dopo, nudo, ppm):
    """Sovrappone «dopo» a «prima» sulla trama del materiale nudo, lontano dalle celle incise: ricerca grossa per
    correlazione (fino a SPOSTAMENTO_MAX), poi rifinitura sub-pixel. -> (dopo allineata, (dx, dy) in mm, residuo in
    mm o None, trama). Il residuo è quanto i quattro quarti della tessera, allineati ognuno da solo, si scostano
    dall'allineamento di tutta la tessera: se la camera si è inclinata o il pezzo si è mosso, i quarti non vanno
    d'accordo (A4, A5 della proposta). Con un materiale senza trama (MDF liscio, carta) lo spostamento non si misura:
    si tiene la foto com'è e il residuo è None (la fiducia non può essere «alta»)."""
    import cv2

    ha, hb = _passa_alto(prima, nudo), _passa_alto(dopo, nudo)
    m = nudo.copy()
    m[:4, :] = m[-4:, :] = False
    m[:, :4] = m[:, -4:] = False
    trama = float(np.std(ha[m])) if m.sum() > 50 else 0.0
    if trama < 0.25 or m.sum() < 300:
        return dopo.astype(np.float32), (0.0, 0.0), None, trama
    # ricerca grossa su una griglia di passi interi (immagini dimezzate se grandi)
    k = int(math.ceil(SPOSTAMENTO_MAX * ppm)) + 2
    passo = 2 if k > 8 else 1
    best, bd = -2.0, (0, 0)
    for dy in range(-k, k + 1, passo):
        for dx in range(-k, k + 1, passo):
            v = _ncc(ha, _sposta(hb, (dx, dy)), m)
            if v > best:
                best, bd = v, (dx, dy)
    if passo > 1:
        for dy in range(bd[1] - 1, bd[1] + 2):
            for dx in range(bd[0] - 1, bd[0] + 2):
                v = _ncc(ha, _sposta(hb, (dx, dy)), m)
                if v > best:
                    best, bd = v, (dx, dy)
    if best < 0.3:
        raise ErroreMisura(tr("Non riesco a sovrapporre le due foto: il pezzo o la camera si sono mossi? Rifai il giro "
                              "senza toccare il pezzo né il coperchio."))
    # dove la foto di dopo, spostata, non ha più contenuto vero (bordo): fuori dal confronto
    ex, ey = int(math.ceil(abs(bd[0]))) + 2, int(math.ceil(abs(bd[1]))) + 2
    if bd[0] > 0:
        m[:, -ex:] = False
    elif bd[0] < 0:
        m[:, :ex] = False
    if bd[1] > 0:
        m[-ey:, :] = False
    elif bd[1] < 0:
        m[:ey, :] = False
    d = _lk(ha, hb, m, bd)
    if d is None:
        d = np.array(bd, np.float64)
    # residuo: le due metà (sinistra/destra, sopra/sotto) allineate ognuna da sola. La precisione di ogni stima si
    # misura dividendo la metà in due scacchiere intrecciate (quadretti di 8 px): lo scarto fra le due dice quanto la
    # trama «tiene» in quella direzione (le venature dritte non fissano lo spostamento lungo le venature). Conta solo
    # lo scarto oltre 3 volte quella precisione (più 0,05 px di interpolazione). Una rotazione di 0,5° si vede.
    H, W = prima.shape
    yy, xx = np.mgrid[0:H, 0:W]
    scacchi = ((yy // 8 + xx // 8) % 2) == 0
    peggio, metà = 0.0, 0
    for (r0, r1, c0, c1) in ((0, H, 0, W // 2), (0, H, W // 2, W), (0, H // 2, 0, W), (H // 2, H, 0, W)):
        q = np.zeros_like(m)
        q[r0:r1, c0:c1] = m[r0:r1, c0:c1]
        if q.sum() < 300 or float(np.std(ha[q])) < 0.25:
            continue
        dq = _lk(ha, hb, q, d)
        if dq is None:
            continue
        d1, d2 = _lk(ha, hb, q & scacchi, dq), _lk(ha, hb, q & ~scacchi, dq)
        if d1 is None or d2 is None:
            continue
        # direzioni in cui la trama della metà fissa davvero lo spostamento (tensore della struttura): lungo le
        # venature dritte no, e lì lo scarto non si conta
        gy, gx = np.gradient(ha)
        Tq = np.array([[float((gx[q] ** 2).sum()), float((gx[q] * gy[q]).sum())],
                       [float((gx[q] * gy[q]).sum()), float((gy[q] ** 2).sum())]])
        val, vec = np.linalg.eigh(Tq)
        utile = val >= 0.1 * max(float(val.max()), 1e-12)
        delta = vec.T @ (dq - d)
        e = np.abs(vec.T @ (d1 - d2)) / 2.0
        eff = np.where(utile, np.maximum(0.0, np.abs(delta) - 3.0 * e - 0.05), 0.0)
        peggio = max(peggio, float(np.hypot(*eff)))
        metà += 1
    # i centri delle metà stanno a metà strada dai bordi: una rotazione ai bordi sposta il doppio
    residuo = 2.0 * peggio / ppm if metà >= 2 else None
    allineata = _sposta(dopo.astype(np.float32), d)
    return allineata, (float(d[0]) / ppm, -float(d[1]) / ppm), residuo, trama


def misura(prima_bgr, dopo_bgr, t, blocco, zona, ppm):
    """Legge il giro: ΔL* di ogni cella del blocco (e delle celle già incise dei giri prima, per la maschera)."""
    prima, dopo = luminanza(prima_bgr), luminanza(dopo_bgr)
    if prima.shape != dopo.shape:
        raise ErroreMisura(tr("Le due foto hanno misure diverse: rifai il giro."))
    nudo = _mascera_nudo(prima.shape, zona, ppm, t)
    allineata, spost, residuo, trama = allinea(prima, dopo, nudo, ppm)
    if math.hypot(*spost) > SPOSTAMENTO_MAX:
        raise ErroreMisura(tr("Fra la foto di prima e quella di dopo il pezzo o la camera si sono spostati di {0:.1f} mm. "
                              "Non toccare il pezzo né il coperchio durante la taratura e rifai il giro.",
                              math.hypot(*spost)))
    if residuo is not None and residuo > RESIDUO_STOP:
        raise ErroreMisura(tr("Le due foto non coincidono (scarto {0:.2f} mm): la camera si è mossa? Se la camera è sul "
                              "coperchio, non aprirlo durante la taratura. Rifai il giro.", residuo))
    diff = allineata - prima
    deriva = float(np.median(diff[nudo])) if nudo.any() else 0.0
    mad = float(np.median(np.abs(diff[nudo] - deriva))) if nudo.any() else 0.0
    sigma_pixel = 1.4826 * mad
    L_nudo = float(np.median(prima[nudo])) if nudo.any() else float(np.median(prima))
    out, px_min = [], 10 ** 9
    altre = [c for c in t.celle if c.tipo or c.potenza > 0]
    for c in t.blocco(blocco):
        if not c.tipo:
            continue
        dentro = MARGINE_CELLA * min(c.w, c.h)
        a0, a1, b0, b1 = _box(zona, ppm, c.rect, dentro, prima.shape)
        if a1 - a0 < 3 or b1 - b0 < 3:
            raise ErroreMisura(tr("La cella è troppo piccola nella foto: avvicina la camera o usa il telefono."))
        px_min = min(px_min, a1 - a0, b1 - b0)
        d = float(np.median(diff[a0:a1, b0:b1])) - deriva
        # alone: anello da 0,5 a 2 mm intorno alla cella, solo dove non c'è un'altra cella (A11)
        A0, A1, B0, B1 = _box(zona, ppm, (c.x - 2, c.y - 2, c.w + 4, c.h + 4), shape=prima.shape)
        anello = np.zeros(prima.shape, bool)
        anello[A0:A1, B0:B1] = True
        i0, i1, j0, j1 = _box(zona, ppm, (c.x - 0.5, c.y - 0.5, c.w + 1, c.h + 1), shape=prima.shape)
        anello[i0:i1, j0:j1] = False
        for o in altre:
            if o is c:
                continue
            k0, k1, l0, l1 = _box(zona, ppm, (o.x - 0.5, o.y - 0.5, o.w + 1, o.h + 1), shape=prima.shape)
            anello[k0:k1, l0:l1] = False
        alone = float(np.median(diff[anello])) - deriva if anello.sum() > 10 else 0.0
        out.append((c, d, alone))
    return Misura(blocco, out, deriva, spost, residuo, trama, sigma_pixel, int(px_min if out else 0), L_nudo)


# ====================================================================== analisi
@dataclass
class Analisi:
    esito: str  # ok | bianco | nero | non_arriva
    segno: int  # -1 scurisce, +1 schiarisce
    punti: list  # [(potenza, contrasto, passate)] in ordine di potenza (ripetute mediate)
    sigma: float
    plateau: bool
    c_plateau: float
    ginocchio: object  # potenza (%) dove il contrasto arriva al 90 % del pieno
    soglia: object  # potenza dove si comincia a vedere il segno
    mezzo: object  # potenza del tono medio (50 %)
    scava: object  # potenza oltre la quale il fondo torna più chiaro (A7), o None
    alone: float  # contrasto dell'alone al ginocchio, rispetto a quello della cella (0..1)
    fiducia: str  # alta | media | bassa
    motivi: list  # perché la fiducia non è alta
    rapporto: float  # segnale / rumore
    residuo: object
    px_utili: int
    monotona: bool


def _incrocio(p, c, livello):
    """La prima potenza (interpolata su log p) dove il contrasto arriva a «livello»."""
    for i in range(len(p)):
        if c[i] >= livello:
            if i == 0:
                return p[0]
            lp0, lp1 = math.log(p[i - 1]), math.log(p[i])
            f = (livello - c[i - 1]) / max(c[i] - c[i - 1], 1e-9)
            return math.exp(lp0 + f * (lp1 - lp0))
    return None


def analizza(misure, passate=None, segno=None):
    """Dal giro (o dai giri) al risultato: segno del materiale, rumore, ginocchio, soglia, «scava», fiducia (F della
    proposta, con le soglie numeriche scritte qui sopra). segno: None = dal materiale (lo si fissa solo nelle prove)."""
    righe = [(c, d, a, m) for m in misure for (c, d, a) in m.celle]
    if passate is None:
        passate = max((c.passate for c, _d, _a, _m in righe if c.tipo != "zero"), default=1)
    zeri = [abs(d) for c, d, _a, _m in righe if c.tipo == "zero"]
    sigma_zero = max(zeri) if zeri else 0.0
    # celle ripetute: la gemella è la cella di scala con la stessa potenza nello stesso giro
    sig_rep = []
    for c, d, _a, m in righe:
        if c.tipo == "ripetuta":
            gem = [d2 for c2, d2, _a2, m2 in righe if m2 is m and c2.tipo == "scala" and abs(c2.potenza - c.potenza) < 1e-6]
            if gem:
                sig_rep.append(abs(d - gem[0]) / math.sqrt(2))
    sigma_rep = max(sig_rep) if sig_rep else 0.0
    px = min((m.px_utili for m in misure), default=0)
    sigma_pix = max((m.sigma_pixel for m in misure), default=0.0) * 1.25 / max(1.0, math.sqrt((px * px * 2) / 4.0))
    sigma = max(SIGMA_MIN, sigma_zero, sigma_rep, sigma_pix)
    # segno: il verso dei cambiamenti più forti
    vere = [(c, d, a) for c, d, a, _m in righe if c.tipo in ("scala", "ripetuta") and c.passate == passate]
    forti = [d for _c, d, _a in vere if abs(d) > 3 * sigma]
    if segno is None:
        segno = -1 if sum(1 for d in forti if d < 0) >= sum(1 for d in forti if d > 0) else 1
    per_p = {}
    aloni = {}
    for c, d, a in vere:
        per_p.setdefault(round(c.potenza, 4), []).append(segno * d)  # contrasto: positivo nel verso del materiale
        aloni.setdefault(round(c.potenza, 4), []).append(segno * a)
    p = sorted(per_p)
    cc = [float(np.mean(per_p[k])) for k in p]
    punti = [(k, v, passate) for k, v in zip(p, cc)]
    residui = [m.residuo for m in misure]
    residuo = None if any(r is None for r in residui) else max(residui, default=None)
    vuota = Analisi("bianco", segno, punti, sigma, False, 0.0, None, None, None, None, 0.0, "bassa", [], 0.0,
                    residuo, px, True)
    if not p:
        vuota.motivi.append(tr("Nessuna cella letta"))
        return vuota
    cmax = max(cc)
    imax = cc.index(cmax)
    if cmax < 3 * sigma:
        vuota.motivi.append(tr("Il materiale non ha preso nessun segno visibile"))
        return vuota
    # «scava»: dopo il massimo il contrasto cala più del rumore (A7)
    scava = None
    for j in range(imax + 1, len(p)):
        if cmax - cc[j] > max(3 * sigma, 0.1 * cmax):
            scava = p[imax]
            break
    # plateau: le ultime 3 celle fino al massimo differiscono meno del rumore (o di poco: il legno scurisce piano)
    plateau = False
    cp = cmax
    if imax >= 2:
        ultime = cc[imax - 2:imax + 1]
        if max(ultime) - min(ultime) <= max(2 * sigma, PLATEAU_REL * cmax):
            plateau = True
            cp = float(np.mean(ultime))
    elif imax < 2 and len(p) >= 3 and max(cc[:3]) - min(cc[:3]) <= max(2 * sigma, PLATEAU_REL * cmax):
        plateau = True
        cp = float(np.mean(cc[:3]))
    if scava is not None and not plateau:  # il massimo prima che scavi è il pieno possibile del materiale
        plateau, cp = True, cmax
    pp, ccu = p[:imax + 1], cc[:imax + 1]
    ginocchio = _incrocio(pp, ccu, 0.9 * cp)
    mezzo = _incrocio(pp, ccu, 0.5 * cp)
    soglia = _incrocio(pp, ccu, max(3 * sigma, 0.1 * cp))
    monotona = all(ccu[i + 1] >= ccu[i] - 2 * sigma for i in range(len(ccu) - 1))
    alone = 0.0
    if ginocchio is not None:  # alone al ginocchio, rispetto al contrasto della cella: la cella misurata più vicina
        k = min(p, key=lambda q: abs(math.log(q) - math.log(ginocchio)))
        alone = max(0.0, float(np.mean(aloni[k])) / max(float(np.mean(per_p[k])), 1e-6))
    if not plateau:
        esito = "non_arriva"
    elif ginocchio is not None and ginocchio <= p[0] * 1.0001 and cc[0] >= 0.9 * cp:
        esito = "nero"
    else:
        esito = "ok"
    rapporto = (0.9 * cp) / sigma
    motivi = []
    if rapporto < 10:
        motivi.append(tr("segnale poco più forte del rumore (rapporto {0:.0f}, servono 10)", rapporto))
    if residuo is None:
        motivi.append(tr("il materiale ha poca trama: lo spostamento della camera non si può misurare"))
    elif residuo > RESIDUO_ALTA:
        motivi.append(tr("le foto coincidono a {0:.2f} mm (servono 0,15)", residuo))
    if px < PX_UTILI_MIN:
        motivi.append(tr("celle piccole nella foto ({0} pixel, ne servono {1})", px, PX_UTILI_MIN))
    if sig_rep and sigma_rep > 2 * max(SIGMA_MIN, sigma_zero, sigma_pix):
        motivi.append(tr("le due celle con la stessa potenza sono diverse fra loro"))
    if not monotona:
        motivi.append(tr("più potenza non ha sempre dato più segno"))
    if esito == "non_arriva":
        motivi.append(tr("a questa velocità il materiale non arriva al pieno"))
    if esito == "nero":
        motivi.append(tr("già la potenza più bassa dà il pieno: serve una scala più bassa"))
    if scava is not None:
        motivi.append(tr("oltre {0:.1f} % il fondo torna più chiaro: il pieno è stimato fra due celle", scava))
    if esito == "ok" and not motivi:
        fiducia = "alta"
    elif rapporto >= 5 and (residuo is None or residuo <= RESIDUO_STOP) and esito in ("ok", "nero"):
        fiducia = "media"
    else:
        fiducia = "bassa"
    return Analisi(esito, segno, punti, sigma, plateau, cp, ginocchio, soglia, mezzo, scava, alone, fiducia, motivi,
                   rapporto, residuo, px, monotona)


# ====================================================================== giri
@dataclass
class Piano:
    """Che cosa incidere nel giro: potenze, passate, ripetuta."""
    potenze: list
    passate: int
    ripeti: object
    perche: str = ""


def giro1(cond, lim, watt=None):
    """Il primo giro: otto potenze in scala logaritmica, da 1/30 del tetto fino al tetto del materiale IN ENERGIA
    (lim.giro1, J/mm²), convertito in % con i watt del laser, la velocità e l'interlinea del livello.
    -> Piano, oppure None se non si può fare una scala (watt non noti, o anche la potenza minima supera il tetto:
    serve più velocità)."""
    from . import taratura_limiti as L

    w = float(watt if watt is not None else cond.watt)
    if w <= 0:
        return None
    alto = min(L.potenza_per(lim.giro1, w, cond.velocita, cond.interlinea, cond.passate), 100.0)
    if alto < P_MIN * 2:
        return None
    alto = math.floor(alto * 100) / 100.0  # arrotondato in giù: mai sopra il tetto
    pot = potenze_log(max(alto / L.SCALA_GIU, P_MIN), alto, CELLE_SCALA)
    pot[-1] = min(pot[-1], alto)
    return Piano(pot, cond.passate, pot[CELLE_SCALA // 2], tr("scala larga"))


def energia_piu_alta(piano, cond, watt=None):
    """J/mm²: l'energia più alta del piano (potenza più alta × passate)."""
    from . import taratura_limiti as L

    w = float(watt if watt is not None else cond.watt)
    return L.energia(w, max(piano.potenze), cond.velocita, cond.interlinea, piano.passate)


def prossimo(an, piano, giro, lim, cond, watt=None):
    """Il giro dopo, adattivo (A19), o None se non serve o non si può (massimo MAX_GIRI).
    0.23.12: si sale solo se la misura lo chiede (il materiale non arriva al pieno), al massimo al DOPPIO dell'energia
    più alta già provata e mai oltre lim.massimo (che comprende il terzo dell'energia di taglio). Le passate si
    raddoppiano solo se in una passata il laser non arriva a quell'energia. Negli altri casi non si sale mai."""
    from . import taratura_limiti as L

    if giro >= MAX_GIRI:
        return None
    w = float(watt if watt is not None else cond.watt)
    if w <= 0:
        return None
    pot = sorted(piano.potenze)
    if an.esito == "bianco" or an.esito == "non_arriva":
        fatta = energia_piu_alta(piano, cond, w)
        nuova = min(2.0 * fatta, lim.massimo)
        if nuova <= fatta * 1.05:
            return None  # siamo già al limite di sicurezza: non si sale
        passate = piano.passate
        alto = L.potenza_per(nuova, w, cond.velocita, cond.interlinea, passate)
        while alto > 100.0 and passate < 4:
            passate *= 2
            alto = L.potenza_per(nuova, w, cond.velocita, cond.interlinea, passate)
        if alto > 100.0:
            alto = 100.0
            if L.energia(w, alto, cond.velocita, cond.interlinea, passate) <= fatta * 1.05:
                return None
        alto = math.floor(alto * 100) / 100.0
        nuove = potenze_log(max(alto / 4, P_MIN), alto, CELLE_SCALA)
        nuove[-1] = min(nuove[-1], alto)
        perche = (tr("il materiale non arriva al pieno: stessa velocità, passate raddoppiate, entro il limite di "
                     "sicurezza") if passate != piano.passate else
                  tr("il materiale non arriva al pieno: scala più alta, al massimo il doppio di prima"))
        return Piano(nuove, passate, nuove[CELLE_SCALA // 2], perche)
    if an.esito == "nero":
        lo = max(pot[0] / 8, P_MIN)
        if lo >= pot[0] * 0.95:
            return None
        nuove = potenze_log(lo, min(pot[0] * 1.2, pot[-1]), CELLE_SCALA)
        return Piano(nuove, piano.passate, nuove[CELLE_SCALA // 2], tr("scala più bassa"))
    if an.ginocchio is None or giro >= 2:
        return None
    # scala fine: 6 celle fra le due potenze del giro prima intorno al ginocchio, 2 oltre (per vedere se scava).
    # 0.23.12: mai oltre la potenza più alta già provata
    tetto = pot[-1]
    sotto = max([q for q in pot if q <= an.ginocchio] or [pot[0]])
    sopra = min([q for q in pot if q > an.ginocchio] or [pot[-1]])
    if sopra <= sotto * 1.05:
        sotto, sopra = an.ginocchio / 1.3, an.ginocchio * 1.3
    fini = potenze_log(max(sotto, P_MIN), min(sopra, tetto), 6)
    oltre = [round(min(an.ginocchio * f, tetto), 2) for f in (1.6, 2.2)]
    nuove = sorted(set(fini + [o for o in oltre if o > fini[-1] * 1.02]))
    return Piano(nuove, piano.passate, fini[3], tr("scala fine intorno al punto trovato"))


def dopo_fermata(piano):
    """0.23.12: il giro si è fermato (Stop, allarme, protezione della macchina). Il giro dopo non rifà mai le stesse
    potenze: la più alta è la metà di prima, stesse passate. -> Piano, o None se più in basso non si può andare."""
    alto = max(piano.potenze) / 2.0
    if alto < P_MIN * 2:
        return None
    alto = math.floor(alto * 100) / 100.0
    basso = max(min(min(piano.potenze), alto / 4), P_MIN)
    nuove = potenze_log(basso, alto, CELLE_SCALA)
    nuove[-1] = min(nuove[-1], alto)
    return Piano(nuove, piano.passate, nuove[CELLE_SCALA // 2], tr("dopo la fermata: potenza massima dimezzata"))


def tempo_giro(profile, cs, t, piano, opts, watt=0.0, limite=None):
    """Secondi di un giro, dal generatore vero (lo stesso lavoro che partirà)."""
    ordine = assegna(t, 0, piano.potenze, piano.passate, piano.ripeti)
    job = lavoro(profile, cs, ordine, opts, watt, limite)
    return float(job.seconds or 0.0)


# ====================================================================== risultato
@dataclass
class Risultato:
    potenza: float  # % consigliata per il pieno (Riempimento) o per il nero (Immagine)
    potenza_min: object  # Immagine: potenza del bianco (dove il segno comincia); None per il Riempimento
    passate: int
    fiducia: str
    testo: str


def risultato(an, cond):
    """Che cosa mettere nel livello. Il pieno = ginocchio (non oltre il punto in cui scava)."""
    if an.ginocchio is None:
        if an.esito in ("bianco",):
            return None
        best = max(an.punti, key=lambda t: t[1])[0] if an.punti else None
        if best is None:
            return None
        return Risultato(round(best, 1), None, cond.passate, "bassa",
                         tr("Il materiale non arriva al pieno: questa è la potenza più forte provata. Rallenta o usa più "
                            "passate."))
    p = an.ginocchio
    if an.scava is not None:
        p = min(p, an.scava)
    pmin = None
    if cond.modo == "image" and an.soglia is not None:
        pmin = round(max(0.0, min(an.soglia, p) * 0.95), 1)
    verso = tr("scurisce") if an.segno < 0 else tr("schiarisce")
    testo = tr("Il materiale {0}. Pieno a {1:.1f} %, segno visibile da {2} %", verso, p,
               f"{an.soglia:.1f}" if an.soglia is not None else "—")
    if an.scava is not None:
        testo += " · " + tr("oltre {0:.1f} % il fondo torna più chiaro (scava): non andare oltre", an.scava)
    if an.alone > 0.25:
        testo += " · " + tr("alone intorno alle celle: accendi l'aria o usa il nastro di carta")
    return Risultato(round(p, 1), pmin, cond.passate, an.fiducia, testo)


def campioni_curva(analisi, cond):
    """Per i «materiali imparati» (core/burn_curve): [(energia, scuro 0..1, colore, potenza, velocità)], con lo scuro
    definito come nella lettura delle foto dei test (ΔL* diviso lo spazio che resta fino al nero o al bianco)."""
    from . import burn_curve

    return [(burn_curve.energy(p, cond.velocita, cond.interlinea, passate), float(c), None, float(p), cond.velocita)
            for p, c, passate in analisi.punti]


# ====================================================================== archivio
def percorso():
    from ..profile import config_dir

    return os.path.join(config_dir(), FILE)


def carica():
    try:
        with open(percorso(), encoding="utf-8") as fh:
            d = json.load(fh)
        return list(d.get("tarature", [])) if isinstance(d, dict) else []
    except (OSError, ValueError):
        return []


def salva(voce):
    """Aggiunge una taratura all'archivio (tarature.json nella cartella delle impostazioni)."""
    from .. import safe_write

    tutte = [v for v in carica() if v.get("uid") != voce.get("uid")]
    tutte.insert(0, voce)
    testo = json.dumps({"formato": "freelasercut-tarature", "versione": VERSIONE, "tarature": tutte[:200]},
                       ensure_ascii=False, indent=1)
    safe_write.write_text(percorso(), testo)
    return voce


def voce(profile, materiale, tipo, spessore, cond, an, ris):
    """La riga dell'archivio: macchina, modulo, materiale, dominio di validità, risultato e numeri della misura."""
    import uuid

    return {"uid": uuid.uuid4().hex[:12], "data": time.strftime("%Y-%m-%d %H:%M"),
            "macchina": str(getattr(profile, "name", "")), "modulo": str(getattr(profile, "optical_power", "")),
            "materiale": str(materiale), "tipo": str(tipo), "spessore": float(spessore or 0.0),
            "condizioni": asdict(cond), "potenza": ris.potenza if ris else None,
            "potenza_min": ris.potenza_min if ris else None, "passate": ris.passate if ris else cond.passate,
            "fiducia": an.fiducia, "esito": an.esito, "segno": an.segno, "rumore": round(an.sigma, 3),
            "rapporto": round(an.rapporto, 2), "residuo": an.residuo, "celle": len(an.punti),
            "punti": [[round(p, 3), round(c, 3), n] for p, c, n in an.punti]}


def fuori_dominio(voce_t, cs):
    """I motivi per cui il livello è fuori dalle condizioni in cui il materiale è stato tarato (lista vuota = dentro)."""
    c = voce_t.get("condizioni") or {}
    adesso = Condizioni.dal_livello(cs)
    out = []
    if c.get("velocita") and abs(adesso.velocita - c["velocita"]) > 0.05 * c["velocita"]:
        out.append(tr("velocità diversa"))
    if c.get("interlinea") and abs(adesso.interlinea - c["interlinea"]) > 0.1 * c["interlinea"]:
        out.append(tr("interlinea diversa"))
    if c.get("comando") and adesso.comando != c["comando"]:
        out.append(tr("comando del laser diverso"))
    if "aria" in c and adesso.aria != c["aria"]:
        out.append(tr("aria diversa"))
    return out
