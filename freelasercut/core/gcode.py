# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Generatore di G-code per GRBL in modalità laser.

Da documento + profilo macchina a righe G-code, con:
  - modalità di livello: linea, riempimento (scansione), riempimento offset, immagine;
  - ottimizzazione percorsi: fori interni prima dei contorni, vicino-più-vicino,
    punto di partenza migliore sulle forme chiuse, verso migliore sulle linee aperte;
  - overscan che non esce MAI dall'area di lavoro (niente allarmi da finecorsa);
  - partenza: coordinate assolute / posizione attuale / origine utente, con ancoraggio a 9 punti;
  - aria per livello (M8/M9), passate, ponticelli (tab), compensazione del kerf.
"""
import bisect
import math
import time
from dataclasses import dataclass, field, replace

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QTransform

from . import burn_curve, geom, imaging
from .document import DITHER_LABELS, Document, ImageShape, gray_power
from freelasercut.i18n import tr  # noqa: E402

ANCHOR_NAMES = ["basso-sinistra", "basso-centro", "basso-destra", "centro-sinistra", "centro",
                "centro-destra", "alto-sinistra", "alto-centro", "alto-destra"]


def flip_preview(pv, fx, fy):
    """Ribalta un'anteprima letta dal G-code sugli assi invertiti (piano = -uscita + offset su quell'asse)."""
    if pv is None or not (fx or fy):
        return pv
    import numpy as np

    for arr, xs, ys in ((pv.segs, (0, 2), (1, 3)), (pv.cut, (0, 2), (1, 3)), (pv.travel, (0, 2), (1, 3))):
        if arr is None or not len(arr):
            continue
        if fx:
            arr[:, list(xs)] = -arr[:, list(xs)]
        if fy:
            arr[:, list(ys)] = -arr[:, list(ys)]
    if fx:
        pv.min_x, pv.max_x = -pv.max_x, -pv.min_x
    if fy:
        pv.min_y, pv.max_y = -pv.max_y, -pv.min_y
    return pv


def _plane_rot(profile):
    """Quarti di giro del piano mostrato rispetto alla macchina (0 = non ruotato; profili senza il dato = 0)."""
    rot = getattr(profile, "rot", None)
    return rot() if callable(rot) else 0


def unmap_preview(pv, profile):
    """Riporta sul piano (come si vede) un'anteprima letta dal G-code, che è in coordinate d'uscita: verso degli
    assi e, dalla 0.19.3, piano ruotato. A parte lo spostamento (out_to_bed), che resta a chi chiama."""
    fx, fy = bool(getattr(profile, "invert_x", False)), bool(getattr(profile, "invert_y", False))
    if not _plane_rot(profile):
        return flip_preview(pv, fx, fy)
    if pv is None:
        return pv
    import numpy as np

    (a, c), (b, d) = profile.from_machine_delta(1.0, 0.0), profile.from_machine_delta(0.0, 1.0)  # colonne della matrice
    for arr in (pv.segs, pv.cut, pv.travel):
        if arr is None or not len(arr):
            continue
        for i, j in ((0, 1), (2, 3)):
            x, y = arr[:, i].copy(), arr[:, j].copy()
            arr[:, i] = a * x + b * y
            arr[:, j] = c * x + d * y
    if pv.min_x <= pv.max_x:
        pts = [(a * x + b * y, c * x + d * y) for x in (pv.min_x, pv.max_x) for y in (pv.min_y, pv.max_y)]
        pv.min_x, pv.max_x = min(q[0] for q in pts), max(q[0] for q in pts)
        pv.min_y, pv.max_y = min(q[1] for q in pts), max(q[1] for q in pts)
    return pv


def orient_job_preview(job, profile, out_at):
    """Con un asse invertito l'anteprima va ribaltata e l'offset è l'uscita del punto 0 del piano su quell'asse.
    Con il piano ruotato (0.19.3) l'uscita è una rotazione del piano: l'anteprima si riporta sul piano e il suo
    spostamento è il punto del piano che esce in 0,0 (out_at è lineare: uscita = L·piano + c)."""
    if _plane_rot(profile):
        if job.preview is not None:
            unmap_preview(job.preview, profile)
        c = out_at(0.0, 0.0)
        job.out_to_bed = tuple(profile.from_machine_delta(-c[0], -c[1]))
        return
    fx, fy = bool(getattr(profile, "invert_x", False)), bool(getattr(profile, "invert_y", False))
    if not (fx or fy) or job.preview is None:
        return
    flip_preview(job.preview, fx, fy)
    o0 = out_at(0.0, 0.0)
    ox, oy = job.out_to_bed
    job.out_to_bed = (o0[0] if fx else ox, o0[1] if fy else oy)


TOOL_LAYER = 30  # come ui.editor.TOOL_LAYER: da qui in su sono livelli strumenti
OVERSIZE = 100.0  # 0.23.7: un disegno oltre 100 volte il lato del piano non si prepara nemmeno (vedi _generate)


@dataclass
class JobOptions:
    start_from: str = "absolute"  # absolute | current | origin
    anchor: int = 0  # 0..8 per current / origin
    # 0.23.18 (Daniel, dima con le penne): con «dalla testa» / «dall'origine utente» il punto di riferimento (i 9
    # pallini) si prende su tutto il disegno che si vede, anche sui livelli con l'uscita spenta. Spento (di serie):
    # solo su quello che si incide, come sempre
    anchor_all: bool = False
    current_pos: tuple = (0.0, 0.0)  # posizione della testa, coordinate piano (per "current")
    work_origin: tuple = (0.0, 0.0)  # origine utente, coordinate piano (per "origin")
    laser_cmd: str = "M4"
    finish: str = "origin"  # origin | stay | park (0.23.18: al parcheggio di Macchina → «Dopo l'homing»)
    optimize: bool = True
    inner_first: bool = True
    only_ids: object = None  # set di id: solo la selezione
    raster_gap_g1: float = 8.0  # mm: buchi più corti in riempimento/immagine si percorrono con G1 S0
    gray_levels: int = 64
    set_g55: bool = True  # azzera G55 (sistema "assoluto" di FreeLaserCut) se non già fatto
    no_g55: bool = False  # scheda senza G55: coordinate assolute in G54, togliendo l'offset G54 attuale
    g54_offset: tuple = (0.0, 0.0)  # offset G54 della scheda (WCO) quando no_g55
    name: str = ""
    rotary: object = None  # dict: kind (roller | chuck), mm_per_rev, roller_d, object_d, axis (Y | Z) — None = piano normale
    # 0.17.2: foto con punti molto fitti e velocità alta: unisce i punti vicini in tratti più lunghi (meno comandi),
    # solo nei livelli dove la porta non ce la farebbe (vedi stream_vmax)
    compact_raster: bool = False


@dataclass
class LayerStats:
    index: int
    name: str
    mode: str
    items: int = 0
    cut_mm: float = 0.0
    lines: int = 0
    speed: float = 0.0  # mm/min del livello (limitata al massimo della macchina)
    power: float = 0.0  # potenza massima del livello, %
    tones: int = 0  # 0.20.7: riempimento con la potenza dal grigio: quanti toni diversi (0 = potenza unica)
    start: int = 0  # 0.23.12: riga del lavoro (job.lines) da cui comincia il livello; finisce a start + lines


# ======================================================================= flusso dei comandi (0.17.2)
# Con le foto ogni cambio di potenza lungo la riga è un comando G-code. Se i comandi sono più corti di quanto la porta
# riesce a mandarne in un secondo, la scheda svuota la coda e la testa va a scatti (segnalato a 10000 mm/min con il
# dithering). La stima è prudente ma semplice: byte al secondo della porta (10 bit per byte, il 90% utile, meno i
# rapporti di stato) diviso i byte di un comando, per la lunghezza dei comandi nelle righe più fitte della foto.
# 0.23.17 (Luca, 12/12/2026): sulla K40 (scheda M2 Nano) le linee oltre i 50 mm/s possono non partire: la testa resta
# ferma con il laser acceso per tutto il lavoro e poi perde la posizione. Il riempimento regge velocità più alte (lì
# la scheda fa la sua rampa a ogni riga). Prove di Evo sulla K40 vera a 10 e 30 mm/s; Luca: a 20 mm/s le linee partono.
K40_LINE_WARN = 3000.0  # mm/min (50 mm/s)
K40_GRAY_DITHER = "stucki"  # 0.23.3: retino usato da solo al posto della scala di grigi sulla K40
STREAM_BYTES = 13  # byte di un comando tipico di una foto a toni di grigio («X118.3 S512.5» + a capo)
STREAM_BYTES_DOTS = 10  # con il dithering la potenza è una sola: comandi più corti («X118.3 S0»)
STREAM_MIN_CMDS = 8  # righe con meno comandi non contano (bordi, righe quasi vuote)
COMPACT_MAX = 6  # al massimo 6 punti uniti in un gruppo


def stream_vmax(seg_mm, baud, bytes_per_cmd=STREAM_BYTES):
    """Velocità (mm/min) oltre la quale una porta a 'baud' non manda abbastanza in fretta comandi lunghi seg_mm."""
    if not seg_mm or seg_mm <= 0 or not baud or baud <= 0:
        return math.inf
    cmds_s = max(baud / 10.0 * 0.9 - 300.0, 100.0) / max(float(bytes_per_cmd), 4.0)
    return cmds_s * seg_mm * 60.0


def _dense_seg(lines):
    """Lunghezza (mm) dei comandi nelle righe fitte di una foto: la mediana fra le righe con almeno
    STREAM_MIN_CMDS comandi. 0 = nessuna riga fitta (nessun problema di flusso)."""
    ls = []
    for _y, segs in lines:
        if len(segs) < STREAM_MIN_CMDS // 2:
            continue
        cmds = len(segs) + sum(1 for a, b in zip(segs, segs[1:]) if abs(b[0] - a[1]) > 1e-9)
        if cmds < STREAM_MIN_CMDS:
            continue
        ext = abs(max(segs[-1][1], segs[0][0]) - min(segs[-1][1], segs[0][0]))
        if ext > 0:
            ls.append(ext / cmds)
    return float(np.percentile(ls, 50)) if ls else 0.0


def _block_mean(a, k, axis):
    """Media di k punti vicini lungo axis (l'ultimo gruppo può essere più corto)."""
    a = np.asarray(a, dtype=float)
    t = a if axis == 1 else a.T
    h, w = t.shape
    m = -(-w // k)
    pad = np.zeros((h, m * k))
    pad[:, :w] = t
    cnt = np.full(m, float(k))
    if w % k:
        cnt[-1] = w % k
    out = pad.reshape(h, m, k).sum(axis=2) / cnt[None, :]
    return out if axis == 1 else out.T


def _compact_rows(a, k, right_first, lead=0):
    """_compact su righe già allineate al gruppo: a (h, w) → stesse dimensioni. lead: punti finti (spenti) all'inizio."""
    h, w = a.shape
    m = -(-w // k)
    pad = np.zeros((h, m * k), dtype=float)
    pad[:, :w] = a
    blk = pad.reshape(h, m, k)
    c = (blk > 0).sum(axis=2)
    pval = np.where(c > 0, blk.sum(axis=2) / np.maximum(c, 1), 0.0)
    right = (np.arange(m) % 2 == 0) == right_first
    if w % k:
        right[-1] = False  # l'ultimo gruppo è incompleto: a sinistra, così non esce dalla foto
    if lead:
        right[0] = True  # il primo gruppo comincia con punti finti: a destra, sui punti veri
    start = np.where(right[None, :], k - c, 0)
    idx = np.arange(k)[None, None, :]
    mask = (idx >= start[..., None]) & (idx < (start + c)[..., None])
    return np.where(mask, pval[..., None], 0.0).reshape(h, m * k)[:, :w]


def _compact(power, k, axis=1):
    """Unisce i punti vicini lungo la riga (axis = verso di scansione): ogni gruppo di k punti diventa un tratto solo,
    lungo quanto i punti accesi del gruppo e con la loro potenza media (stessa quantità di bruciato, quindi stessi
    toni). I gruppi si attaccano a coppie (uno a destra, il successivo a sinistra), così due gruppi vicini fanno un
    tratto unico. L'inizio dei gruppi cambia da una riga all'altra (sempre uguale per la stessa foto), altrimenti si
    vedrebbero righe verticali. Meno comandi per riga; si perdono solo i dettagli più fini di k punti lungo la riga."""
    k = int(k)
    if k <= 1:
        return power
    a = np.asarray(power, dtype=float)
    a = a if axis == 1 else a.T
    h, w = a.shape
    shifts = np.random.default_rng(1729).integers(0, 2 * k, size=h)
    out = np.zeros_like(a)
    for sh in range(2 * k):
        rows = np.nonzero(shifts == sh)[0]
        if not len(rows):
            continue
        o = sh % k
        part = np.zeros((len(rows), w + o))
        part[:, o:] = a[rows]
        out[rows] = _compact_rows(part, k, sh < k, o)[:, o:]
    return out if axis == 1 else out.T


def compact_factor(seg_mm, step_mm, speed, baud, bytes_per_cmd=STREAM_BYTES, spread=False):
    """Quanti punti unire perché i comandi bastino alla velocità data (1 = non serve).
    spread: dithering rifatto su punti più lunghi (i comandi si allungano di circa k volte); altrimenti i punti si
    uniscono in tratti lunghi almeno k punti."""
    vmax = stream_vmax(seg_mm, baud, bytes_per_cmd)
    if speed <= vmax * 1.05 or step_mm <= 0:
        return 1
    ratio = speed * 1.15 / vmax
    k = math.ceil(ratio) if spread else max(math.ceil(ratio), math.ceil(seg_mm * ratio / step_mm))
    return int(max(2, min(COMPACT_MAX, k)))


def compact_spreads(dither):
    """Con questi metodi la compattazione rifà il dithering su punti più lunghi (vedi _image_lines)."""
    return dither not in ("grayscale", "halftone", "threshold")


PAUSE_TAG = "; PAUSA FLC:"  # 0.20.2: commento davanti a M0, con il messaggio per la persona


@dataclass
class GcodeJob:
    lines: list = field(default_factory=list)
    bounds: object = None  # QRectF in coordinate piano (dove brucerà davvero, overscan incluso)
    out_to_bed: tuple = (0.0, 0.0)  # piano = uscita + offset (per l'anteprima)
    motion_bounds: object = None  # dove passa la testa (trasferimenti e overscan inclusi)
    warnings: list = field(default_factory=list)
    layers: list = field(default_factory=list)
    seconds: float = 0.0
    gen_ms: float = 0.0
    rotary_k: float = 1.0  # rotativo: Y macchina = riferimento + (Y piano - riferimento) × k
    rotary_ref: tuple = (0.0, 0.0)  # punto di riferimento sul piano (ancoraggio del disegno)
    rotary_axis: str = ""  # 0.22.6: "Z" se il rotativo è sul motore della Z (le righe hanno Z al posto di Y)
    refused: str = ""  # 0.22.6: il lavoro non si è preparato per questo motivo (da dire a chi prova ad avviarlo)
    # 0.23.7: la testa esce dall'area di lavoro: l'avvio va bloccato, in ogni lingua. È il testo dell'avviso (già
    # tradotto), vuoto se il lavoro sta nel piano: chi blocca guarda questo campo, non le parole dell'avviso
    out_of_area: str = ""
    preview: object = None  # gcode_preview.Preview delle righe generate (coordinate di uscita)
    pauses: list = field(default_factory=list)  # 0.20.2: pause fra i livelli [{index, label, msg}]
    # 0.17.2: per ogni livello Immagine {index, label, speed, seg (mm), bytes, compact (punti uniti, 1 = no)}
    stream: list = field(default_factory=list)

    def choppy(self, baud):
        """[(livello, velocità, velocità massima per la porta, punti uniti)] dove la testa può andare a scatti.
        baud None (Wi-Fi, simulatore): nessuna stima."""
        out = []
        if not baud:
            return out
        for st in self.stream:
            vmax = stream_vmax(st.get("seg", 0.0), baud, st.get("bytes", STREAM_BYTES))
            if st.get("speed", 0.0) > vmax * 1.05:
                out.append((st.get("label", ""), st["speed"], vmax, st.get("compact", 1)))
        return out

    @property
    def compacted(self):
        return any(st.get("compact", 1) > 1 for st in self.stream)


def rotary_scale(r):
    """Fattore dell'asse Y per il rotativo. A rulli conta il diametro del rullo (l'oggetto ruota alla stessa
    velocità di superficie); a mandrino conta il diametro dell'oggetto."""
    if not r:
        return 1.0
    d = float(r.get("roller_d", 0) if r.get("kind", "roller") == "roller" else r.get("object_d", 0))
    mm = float(r.get("mm_per_rev", 0))
    if d <= 0 or mm <= 0:
        return 1.0
    # 0.23.3: «Inverti il senso di rotazione» (motore montato al contrario): fattore negativo, cioè l'asse del rotativo
    # si specchia attorno all'ancoraggio del disegno. La X non cambia; la velocità si corregge sulle distanze
    return -mm / (math.pi * d) if r.get("invert") else mm / (math.pi * d)


def rotary_axis(r):
    """0.22.6: asse che comanda il rotativo ("Y" o "Z"), "" se spento."""
    if not r:
        return ""
    return "Z" if str(r.get("axis", "Y")).upper() == "Z" else "Y"


def y_to_z(line):
    """0.22.6 (rotativo sul motore della Z): la Y della riga diventa Z. I commenti restano come sono."""
    if not line or line.startswith(";") or "Y" not in line:
        return line
    return " ".join("Z" + t[1:] if t[:1] == "Y" else t for t in line.split(" "))


def _fmt(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


class _Writer:
    """Scrive G-code compatto (omette coordinate, F e S che non cambiano) e misura
    sia dove il laser brucia sia dove la testa passa (overscan e trasferimenti inclusi)."""

    def __init__(self, out_map, s_max):
        self.lines = []
        self.map = out_map
        self.s_max = s_max
        self.x = self.y = None  # ultima posizione in coordinate di USCITA
        self.pb = None  # ultima posizione in coordinate PIANO
        self.f = None
        self.s = None
        self.mode = None
        self.rot_k = 1.0  # rotativo: la F si corregge perché la velocità sulla superficie resti quella scelta
        self.cut = 0.0
        self.scan_offset = None  # f(velocità) -> sfasamento mm fra andata e ritorno (None = nessuna correzione)
        self.travel_feed = None  # 0.21.2: spostamenti a vuoto lenti (G1 S0 a questa velocità) invece di G0
        self.approach_feed = None  # 0.23.9: solo finché non si è acceso niente (la strada fino al disegno)
        self.burn = [math.inf, math.inf, -math.inf, -math.inf]
        self.motion = [math.inf, math.inf, -math.inf, -math.inf]

    @staticmethod
    def _grow(box, x, y):
        box[0] = min(box[0], x)
        box[1] = min(box[1], y)
        box[2] = max(box[2], x)
        box[3] = max(box[3], y)

    def raw(self, text):
        # 0.23.7: una riga è una riga. Il nome di un livello o del progetto con un «a capo» dentro (progetto importato
        # o scaricato) spezzava il commento, e il resto finiva nel G-code salvato come se fosse un comando
        if "\n" in text or "\r" in text:
            text = " ".join(text.split())
        self.lines.append(text)

    def _xy(self, ox, oy):
        parts = []
        if self.x is None or abs(ox - self.x) >= 1e-4:
            parts.append("X" + _fmt(ox))
        if self.y is None or abs(oy - self.y) >= 1e-4:
            parts.append("Y" + _fmt(oy))
        return parts

    def rapid(self, bx, by):
        if self.travel_feed:  # 0.21.2: «Spostamenti a vuoto più lenti»: laser spento (S0) alla velocità scelta
            self.feed(bx, by, 0.0, self.travel_feed)
            return
        if self.approach_feed and self.cut == 0.0:
            # 0.23.9 (Evoluzione2): la testa partiva veloce per arrivare all'inizio del disegno. Finché non c'è stato
            # un tratto acceso (self.cut cresce solo lì) gli spostamenti a vuoto vanno alla velocità scelta
            self.feed(bx, by, 0.0, self.approach_feed)
            return
        ox, oy = self.map(bx, by)
        xy = self._xy(ox, oy)
        if not xy:
            return
        self.lines.append("G0 " + " ".join(xy))
        self.mode = 0
        self.x, self.y = ox, oy
        self._grow(self.motion, bx, by)
        self.pb = (bx, by)

    def feed(self, bx, by, power_pct, speed):
        # chiamata milioni di volte per le foto: stesso risultato della versione "leggibile", con meno passaggi
        ox, oy = self.map(bx, by)
        x, y = self.x, self.y
        parts = [] if self.mode == 1 else ["G1"]
        if x is None or abs(ox - x) >= 1e-4:
            parts.append("X" + _fmt(ox))
        if y is None or abs(oy - y) >= 1e-4:
            parts.append("Y" + _fmt(oy))
        if len(parts) == (0 if self.mode == 1 else 1):
            return  # nessun movimento
        s = round((power_pct if power_pct > 0.0 else 0.0) / 100.0 * self.s_max, 1)
        if s != self.s:
            parts.append("S" + _fmt(s))
            self.s = s
        if self.rot_k != 1.0 and self.pb is not None and x is not None:
            ld = math.dist(self.pb, (bx, by))
            if ld > 1e-9:
                speed = round(speed * math.dist((x, y), (ox, oy)) / ld)
        if speed != self.f:
            parts.append("F" + _fmt(speed))
            self.f = speed
        self.lines.append(" ".join(parts))
        pb = self.pb
        if s > 0 and pb is not None:
            self.cut += math.dist(pb, (bx, by))
            b = self.burn
            for px, py in (pb, (bx, by)):
                if px < b[0]:
                    b[0] = px
                if py < b[1]:
                    b[1] = py
                if px > b[2]:
                    b[2] = px
                if py > b[3]:
                    b[3] = py
        m = self.motion
        if bx < m[0]:
            m[0] = bx
        if by < m[1]:
            m[1] = by
        if bx > m[2]:
            m[2] = bx
        if by > m[3]:
            m[3] = by
        self.mode = 1
        self.x, self.y = ox, oy
        self.pb = (bx, by)

    def track(self, bx, by):  # compatibilità: la posizione è già tracciata da rapid/feed
        pass


# ======================================================================= raccolta
def _collect(doc, opts):
    """{indice_livello: [(leaf, tf)]} solo forme visibili (e selezionate, se richiesto)."""
    out = {}
    for s in doc.shapes:
        if s.hidden:
            continue
        if opts.only_ids is not None and s.id not in opts.only_ids:
            continue
        for leaf, tf in s.leaves():
            if leaf.hidden:
                continue
            out.setdefault(leaf.layer, []).append((leaf, tf))
    return out


def riferimento_tutto(doc):
    """0.23.18 (Daniel): ingombro di tutto il disegno che si vede sul piano, anche sui livelli con l'uscita spenta (la
    dima da tagliare una volta sola). Fuori: forme nascoste, livelli nascosti, livelli strumenti (dal 30: contorno del
    materiale, guide). None se non c'è niente.
    0.23.19 (Daniel, 19/12): anche le forme degli altri piani di lavoro. La dima spostata su un altro piano per non
    inciderla più spariva dal riferimento e il pezzo finiva sull'origine, cioè sopra la dima."""
    rects = []
    for s in doc.all_shapes():
        if s.hidden:
            continue
        for leaf, tf in s.leaves():
            if leaf.hidden or leaf.layer >= TOOL_LAYER or not doc.layer(leaf.layer).show:
                continue
            rects.append(tf.map(leaf.local_path()).boundingRect())
    return geom.rect_union(rects) if rects else None


def _polys_of(items, tol=geom.FLATTEN_TOL):
    polys = []
    for k, (leaf, tf) in enumerate(items):
        if isinstance(leaf, ImageShape):
            continue
        if not k & 31:
            _tick()
        polys.extend(geom.flatten(tf.map(leaf.local_path()), tol))
    return polys


def _gray_fill_groups(items, cs):
    """0.20.7: riempimento con la potenza dal grigio. Ogni forma brucia con la potenza del suo grigio
    (`document.gray_power`), solo nella parte che si vede: le forme dopo nel disegno stanno sopra e coprono quelle
    prima (come nel file di Inkscape). I fori delle forme seguono la regola pari-dispari, come il
    riempimento normale. -> [(potenza %, contorni)] con le potenze dalla più alta, toni uguali uniti, bianco escluso."""
    seq = []
    for k, (leaf, tf) in enumerate(items):
        if isinstance(leaf, ImageShape):
            continue
        if not k & 15:
            _tick()
        seq.append((getattr(leaf, "gray", None), geom.flatten(tf.map(leaf.local_path()), geom.FLATTEN_TOL)))
    out = {}
    for gray, seen in gray_regions(seq):
        pw = round(gray_power(cs, gray), 2)
        if pw > 0:
            out.setdefault(pw, []).extend(seen)
    return sorted(out.items(), key=lambda kv: -kv[0])


def gray_regions(seq):
    """0.20.7: [(grigio, contorni)] in ordine di disegno -> [(grigio, contorni della parte che si vede)], dalla forma
    più in alto. Usata dal G-code e dall'anteprima sulla tela (ui/fill_preview.tones)."""
    above = []
    out = []
    for gray, polys in reversed(seq):
        region = geom.union_evenodd([p for p in polys if p.closed and len(p.pts) >= 3])
        if not region:
            continue
        seen = geom.boolean(region, above, "difference") if above else region
        above = geom.boolean(above + region, [], "union")
        if seen:
            out.append((gray, seen))
    return out


def gray_regions_vicine(seq):
    """0.23.19 (rapporto FLC-20261218-2325-3C75): come gray_regions, ma senza tenere una sola unione di tutte le forme
    sopra (che cresce a ogni forma: con cento nomi trasformati in tracciato erano 12-18 secondi a ogni spostamento).
    Le forme già viste stanno in gruppi, ognuno con il suo riquadro e l'unione delle sue forme: una forma nuova si
    confronta solo con i gruppi il cui riquadro tocca il suo, poi quei gruppi e la forma diventano un gruppo solo.
    Forme sparse = tanti gruppi piccoli; forme una sopra l'altra = un gruppo solo (rapporto 1B3F: confrontarle una per
    una era 16 volte più lento di prima). Stessa parte che si vede, stesso ordine. Per ora la usa solo l'anteprima sul
    piano: il G-code resta su gray_regions, riga per riga come prima."""
    gruppi = []  # [[x0, y0, x1, y1, unione dei contorni]] delle forme già viste, cioè più in alto
    out = []
    for gray, polys in reversed(seq):
        region = geom.union_evenodd([p for p in polys if p.closed and len(p.pts) >= 3])
        if not region:
            continue
        xs = [x for p in region for x, _ in p.pts]
        ys = [y for p in region for _, y in p.pts]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        tocca = [g for g in gruppi if g[0] <= x1 and x0 <= g[2] and g[1] <= y1 and y0 <= g[3]]
        vicine = [p for g in tocca for p in g[4]]
        seen = geom.boolean(region, vicine, "difference") if vicine else region
        if tocca:
            gruppi = [g for g in gruppi if not any(g is t for t in tocca)]
            unione = geom.boolean(vicine + region, [], "union")
            gruppi.append([min([x0] + [g[0] for g in tocca]), min([y0] + [g[1] for g in tocca]),
                           max([x1] + [g[2] for g in tocca]), max([y1] + [g[3] for g in tocca]), unione])
        else:
            gruppi.append([x0, y0, x1, y1, region])
        if seen:
            out.append((gray, seen))
    return out


def _depths(polys):
    """Profondità di annidamento di ogni contorno chiuso (0 = esterno).

    0.19.2: stesso risultato di prima, ma con aree e ingombri calcolati una volta sola; tolto il limite dei 3000
    contorni, oltre il quale la profondità era sempre 0 (fori trattati da contorni esterni: kerf dalla parte sbagliata)."""
    n = len(polys)
    depth = [0] * n
    if n < 2:
        return depth
    closed = np.array([p.closed for p in polys], bool)
    outer = np.nonzero(closed)[0]
    if not len(outer):
        return depth
    areas = np.array([abs(p.area()) for p in polys], float)
    box = np.array([p.bounds() for p in polys], float).reshape(n, 4)
    oa, ob = areas[outer], box[outer]
    for i, inner in enumerate(polys):
        if not i & 63:
            _tick()
        x0, y0, x1, y1 = box[i]
        m = (ob[:, 0] <= x0) & (ob[:, 1] <= y0) & (ob[:, 2] >= x1) & (ob[:, 3] >= y1)
        if closed[i]:
            m &= oa > areas[i]
        for j in outer[m]:
            j = int(j)
            if j != i and geom.contains(polys[j], inner):
                depth[i] += 1
    return depth


def _orient(polys):
    """Esterni antiorari, fori orari: serve a Clipper per kerf e offset corretti."""
    d = _depths(polys)
    out = []
    for p, k in zip(polys, d):
        if not p.closed:
            out.append(p)
            continue
        ccw = p.area() > 0
        want_ccw = k % 2 == 0
        out.append(p if ccw == want_ccw else p.reversed())
    return out


# ======================================================================= ottimizzazione
# ---------------------------------------------------------------- segni di vita durante i calcoli lunghi
# 0.19.2: chi prepara un lavoro (la finestra principale) può passare a generate() una funzione «tick» da chiamare
# spesso: tiene viva la finestra, mostra l'avanzamento e, se l'utente annulla, solleva un'eccezione che interrompe
# il calcolo. Senza tick (prove, comandi senza finestra) non cambia niente.
_TICK = None


def _tick():
    if _TICK is not None:
        _TICK()


def order_polys(polys, start=(0.0, 0.0), inner_first=True, optimize=True):
    """Ordina le polilinee riducendo i trasferimenti; i fori prima dei contorni che li contengono.

    0.19.2: aree e ingombri si calcolano una volta sola e il test «sta dentro» (geom.contains) si fa solo dove
    l'ingombro del contorno contiene quello dell'altro. Prima ogni tracciato veniva confrontato con tutti gli altri
    ricalcolando ogni volta l'area (2000 tracciati: 8 milioni di aree, circa 6 s) e oltre i 3000 tracciati i fori
    non venivano più messi prima dei contorni, senza avviso. L'ordine che esce è lo stesso di prima."""
    n = len(polys)
    if n == 0 or not optimize:
        return polys
    children = [[] for _ in range(n)]
    if inner_first:
        areas = np.array([abs(p.area()) for p in polys], float)
        box = np.array([p.bounds() for p in polys], float).reshape(n, 4)
        outer = np.array([j for j, p in enumerate(polys) if p.closed and len(p.pts) >= 3], int)
        if len(outer):
            oa, ob = areas[outer], box[outer]
            for i, inner in enumerate(polys):
                if not i & 63:
                    _tick()
                x0, y0, x1, y1 = box[i]
                near = outer[(oa > areas[i]) & (ob[:, 0] <= x0) & (ob[:, 1] <= y0) & (ob[:, 2] >= x1) & (ob[:, 3] >= y1)]
                for j in near:
                    j = int(j)
                    if j != i and geom.contains(polys[j], inner):
                        children[j].append(i)
    remaining_children = np.array([len(c) for c in children], int)
    parents = [[] for _ in range(n)]
    for j, cs in enumerate(children):
        for i in cs:
            parents[i].append(j)
    done = np.zeros(n, bool)
    # punto rappresentativo per la ricerca veloce: inizio o centro
    reps = np.array([[p.pts[0][0], p.pts[0][1]] if not p.closed else
                     [sum(q[0] for q in p.pts) / len(p.pts), sum(q[1] for q in p.pts) / len(p.pts)] for p in polys])
    ends = np.array([[p.pts[-1][0], p.pts[-1][1]] for p in polys])
    cur = np.array(start, float)
    out = []
    for step in range(n):
        if not step & 63:
            _tick()
        avail = (~done) & (remaining_children == 0)
        if not avail.any():
            avail = ~done
        idx = np.nonzero(avail)[0]
        d1 = np.hypot(reps[idx, 0] - cur[0], reps[idx, 1] - cur[1])
        d2 = np.hypot(ends[idx, 0] - cur[0], ends[idx, 1] - cur[1])
        dmin = np.minimum(d1, d2)
        k = int(idx[int(np.argmin(dmin))])
        p = polys[k]
        if p.closed:
            pts = np.array(p.pts)
            vi = int(np.argmin(np.hypot(pts[:, 0] - cur[0], pts[:, 1] - cur[1])))
            p = geom.Poly(p.pts[vi:] + p.pts[:vi], True)
            last = p.pts[0]
        else:
            if math.dist(p.pts[-1], tuple(cur)) < math.dist(p.pts[0], tuple(cur)):
                p = p.reversed()
            last = p.pts[-1]
        out.append(p)
        done[k] = True
        for par in parents[k]:
            remaining_children[par] -= 1
        cur = np.array(last, float)
    return out


# ======================================================================= modalità
def _apply_tabs(polys, size, count):
    out = []
    for p in polys:
        if not p.closed or count <= 0 or size <= 0:
            out.append(p)
            continue
        pts = p.pts + [p.pts[0]]
        seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        total = sum(seg)
        if total < count * size * 3:
            out.append(p)
            continue
        gaps = [(total * (k + 0.5) / count - size / 2, total * (k + 0.5) / count + size / 2) for k in range(count)]

        def at(dist):
            acc = 0.0
            for i, L in enumerate(seg):
                if acc + L >= dist:
                    t = (dist - acc) / L if L else 0
                    return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t), i
                acc += L
            return pts[-1], len(seg) - 1

        bounds = [0.0] + [g for gap in gaps for g in gap] + [total]
        for a, b in zip(bounds[0::2], bounds[1::2]):
            if b - a < 1e-3:
                continue
            pa, ia = at(a)
            pb, ib = at(b)
            part = [pa] + pts[ia + 1:ib + 1] + [pb]
            out.append(geom.Poly(part, False))
    return out


def _apply_perforation(polys, cut, gap):
    """0.21.0: linea tratteggiata. Ogni tracciato (aperto o chiuso) diventa una fila di tratti lunghi `cut` mm
    separati da `gap` mm spenti, dall'inizio del tracciato. I tracciati più corti di un tratto restano interi."""
    if cut <= 0 or gap <= 0:
        return list(polys)
    out = []
    for p in polys:
        pts = list(p.pts) + ([p.pts[0]] if p.closed and p.pts else [])
        if len(pts) < 2:
            out.append(p)
            continue
        seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        total = sum(seg)
        if total <= cut + 1e-9:
            out.append(geom.Poly(pts, False) if p.closed else p)
            continue
        cum = [0.0]
        for L in seg:
            cum.append(cum[-1] + L)

        def at(dist):
            i = max(0, min(len(seg) - 1, bisect.bisect_right(cum, dist) - 1))
            L = seg[i]
            t = (dist - cum[i]) / L if L else 0.0
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t), i

        a = 0.0
        while a < total - 1e-6:
            b = min(total, a + cut)
            if b - a > 1e-3:
                pa, ia = at(a)
                pb, ib = at(b)
                part = [pa] + [pts[k] for k in range(ia + 1, ib + 1) if cum[k] < b - 1e-9] + [pb]
                out.append(geom.Poly(part, False))
            a = b + gap
    return out


def _scanlines(polys, interval, angle):
    """Riempimento a scansione (pari-dispari). Ritorna [(y, [(xa, xb), ...])] nel sistema ruotato."""
    closed = [p for p in polys if p.closed and len(p.pts) >= 3]
    if not closed:
        return [], None
    a = math.radians(angle)
    ca, sa = math.cos(-a), math.sin(-a)
    edges = []
    for p in closed:
        pts = np.array(p.pts)
        rx = pts[:, 0] * ca - pts[:, 1] * sa
        ry = pts[:, 0] * sa + pts[:, 1] * ca
        x1, y1 = rx, ry
        x2, y2 = np.roll(rx, -1), np.roll(ry, -1)
        keep = np.abs(y2 - y1) > 1e-12
        edges.append(np.stack([x1[keep], y1[keep], x2[keep], y2[keep]], axis=1))
    E = np.concatenate(edges) if edges else np.zeros((0, 4))
    if not len(E):
        return [], None
    ymin_e = np.minimum(E[:, 1], E[:, 3])
    ymax_e = np.maximum(E[:, 1], E[:, 3])
    # righe a metà passo su una griglia globale: mai esattamente su un bordo, forme diverse allineate fra loro
    y0 = (math.ceil(ymin_e.min() / interval - 0.5) + 0.5) * interval
    y1 = ymax_e.max()
    order = np.argsort(ymin_e)
    E, ymin_e, ymax_e = E[order], ymin_e[order], ymax_e[order]
    lines = []
    y = y0
    n_rows = 0
    while y < y1:
        hi = np.searchsorted(ymin_e, y, side="right")
        cand = slice(0, hi)
        m = ymax_e[cand] > y
        if m.any():
            e = E[cand][m]
            t = (y - e[:, 1]) / (e[:, 3] - e[:, 1])
            xs = np.sort(e[:, 0] + t * (e[:, 2] - e[:, 0]))
            segs = [(float(xs[i]), float(xs[i + 1])) for i in range(0, len(xs) - 1, 2) if xs[i + 1] - xs[i] > 1e-4]
            if segs:
                lines.append((y, segs))
        y += interval
        n_rows += 1
        if not n_rows & 255:
            _tick()  # 0.23.7: un riempimento molto grande si può annullare anche qui
    return lines, (math.cos(a), math.sin(a))


def _clamp_dir(px, py, dx, dy, dist, bed):
    """Allunga (px,py) di dist lungo (dx,dy) senza uscire dal piano."""
    if dist <= 0:
        return px, py
    tmax = dist
    bx, by = bed
    for p, d, lo, hi in ((px, dx, 0.0, bx), (py, dy, 0.0, by)):
        if d > 1e-12:
            tmax = min(tmax, (hi - p) / d)
        elif d < -1e-12:
            tmax = min(tmax, (lo - p) / d)
    tmax = max(0.0, tmax)
    return px + dx * tmax, py + dy * tmax


def _emit_scan(w, lines, rot, cs, bed, gap_g1, power_of=None, first_forward=True, scan_fix=True):
    """Emette righe di scansione: [(y, [(xa, xb, potenza%), ...])] nel sistema ruotato di 'rot'.
    first_forward=False: la prima riga va nel verso opposto a 'rot' (es. righe verticali che partono dall'alto).
    scan_fix=False: niente correzione avanti/indietro (è misurata lungo X: non vale per le righe verticali)."""
    cos_a, sin_a = rot
    # correzione della scansione avanti e indietro: ogni riga si sposta di metà sfasamento contro il proprio verso,
    # così andata e ritorno si incontrano (il laser si accende e si spegne con un piccolo ritardo)
    half = 0.0
    if cs.bidirectional and scan_fix and w.scan_offset is not None:
        half = 0.5 * float(w.scan_offset(cs.speed))
    shift = [0.0]

    if half:
        bx_, by_ = bed

        def back(x, y):
            x += shift[0]
            px, py = x * cos_a - y * sin_a, x * sin_a + y * cos_a
            return min(max(px, 0.0), bx_), min(max(py, 0.0), by_)
    else:
        def back(x, y):
            return x * cos_a - y * sin_a, x * sin_a + y * cos_a

    dxu, dyu = cos_a, sin_a  # direzione di scansione nel piano
    forward = bool(first_forward)
    # 0.21.2: «Velocità costante anche a laser spento»: vuoti di ogni lunghezza e cambio di riga alla velocità del
    # livello (G1 S0); resta veloce solo l'arrivo alla prima riga
    steady = getattr(cs, "steady_travel", False) is True
    if steady:
        gap_g1 = math.inf
    # 0.22.1 (Evoluzione2, foto con l'effetto Matita): un vuoto si salta veloce solo se il tratto veloce, tolte le due
    # rincorse, resta lungo almeno gap_g1. Prima bastava il vuoto: con rincorse lunghe il salto veloce era cortissimo o
    # tornava indietro, e sulle foto con tanti puntini sparsi la testa andava avanti e indietro a scatti
    gap_rapid = gap_g1 + 2.0 * max(float(cs.overscan or 0.0), 0.0)
    started = False
    for row_n, (y, segs) in enumerate(lines):
        if not row_n & 15:
            _tick()
        if not segs:
            continue
        if not forward:
            segs = [(b, a, p) for a, b, p in reversed(segs)]
        sgn = 1.0 if forward else -1.0
        ddx, ddy = dxu * sgn, dyu * sgn
        shift[0] = -sgn * half
        sx, sy = back(segs[0][0], y)
        ox, oy = _clamp_dir(sx, sy, -ddx, -ddy, cs.overscan, bed)
        if steady and started:
            w.feed(ox, oy, 0.0, cs.speed)
        else:
            w.rapid(ox, oy)
        started = True
        w.track(ox, oy)
        w.feed(sx, sy, 0.0, cs.speed)
        w.track(sx, sy)
        for k, (xa, xb, pw) in enumerate(segs):
            ax, ay = back(xa, y)
            bxx, byy = back(xb, y)
            if k > 0:
                gap = abs(xa - segs[k - 1][1])
                if gap < 1e-9:
                    pass  # pixel attaccato al precedente: il movimento a S0 sarebbe lungo zero (feed non scrive nulla)
                elif gap <= gap_rapid:
                    w.feed(ax, ay, 0.0, cs.speed)
                else:
                    ex, ey = _clamp_dir(*back(segs[k - 1][1], y), ddx, ddy, cs.overscan, bed)
                    w.feed(ex, ey, 0.0, cs.speed)
                    ox, oy = _clamp_dir(ax, ay, -ddx, -ddy, cs.overscan, bed)
                    w.rapid(ox, oy)
                    w.feed(ax, ay, 0.0, cs.speed)
                w.track(ax, ay)
            w.feed(bxx, byy, pw, cs.speed)
            w.track(bxx, byy)
        ex, ey = _clamp_dir(*back(segs[-1][1], y), ddx, ddy, cs.overscan, bed)
        w.feed(ex, ey, 0.0, cs.speed)
        w.track(ex, ey)
        if cs.bidirectional:
            forward = not forward


def _emit_polys(w, polys, cs):
    for k, p in enumerate(polys):
        if not k & 63:
            _tick()
        w.rapid(*p.pts[0])
        w.track(*p.pts[0])
        for q in p.pts[1:]:
            w.feed(q[0], q[1], cs.power_max, cs.speed)
            w.track(*q)
        if p.closed:
            w.feed(p.pts[0][0], p.pts[0][1], cs.power_max, cs.speed)
            w.track(*p.pts[0])


def _fill_clusters(polys, grouping):
    if grouping != "each":
        return [polys]
    closed = [p for p in polys if p.closed]
    d = _depths(closed)
    outers = [i for i, k in enumerate(d) if k % 2 == 0]
    clusters = {i: [closed[i]] for i in outers}
    for i, k in enumerate(d):
        if k % 2 == 1:
            # foro: va con l'esterno più piccolo che lo contiene
            best, best_a = None, math.inf
            for j in outers:
                if geom.contains(closed[j], closed[i]) and abs(closed[j].area()) < best_a:
                    best, best_a = j, abs(closed[j].area())
            if best is not None:
                clusters[best].append(closed[i])
    return list(clusters.values())


def _emit_fill(w, polys, cs, bed, opts, grouping):
    angles = [cs.angle] + ([cs.angle + 90.0] if cs.crosshatch else [])
    for ang in angles:
        clusters = _fill_clusters(polys, grouping)
        if grouping == "each" and len(clusters) > 1:
            # ordine dei gruppi: vicino-più-vicino a partire dalla posizione attuale
            start = w.pb or (0.0, 0.0)
            reps = [geom.Poly([((min(p.bounds()[0] for p in c) + max(p.bounds()[2] for p in c)) / 2,
                                (min(p.bounds()[1] for p in c) + max(p.bounds()[3] for p in c)) / 2)], False) for c in clusters]
            order = order_polys(reps, start, False, True)
            idx = [next(i for i, r in enumerate(reps) if r.pts[0] == o.pts[0]) for o in order]
            clusters = [clusters[i] for i in idx]
        for cluster in clusters:
            lines, rot = _scanlines(cluster, cs.interval, ang)
            if getattr(cs, "ramp", False) and cs.ramp_len > 0 and lines:
                lines = _ramp_lines(cluster, lines, ang, cs)  # 0.21.0: rampa (timbri in gomma)
            else:
                lines = [(y, [(a, b, cs.power_max) for a, b in segs]) for y, segs in lines]
            if lines:
                _emit_scan(w, lines, rot, cs, bed, opts.raster_gap_g1)


RAMP_LEVELS = 24  # gradini di potenza della rampa: abbastanza per una pendenza liscia, pochi comandi in più
RAMP_MAX_PX = 3000  # lato massimo dell'immagine delle distanze


def _ramp_lines(polys, lines, angle, cs):
    """0.21.0, rampa dei riempimenti (timbri in gomma): la potenza parte dalla Potenza minima sul bordo della zona
    incisa e sale fino alla massima a `ramp_len` mm dal bordo. Così intorno alle lettere (che restano in rilievo) il
    fondo scende a scivolo e le sostiene. La distanza dal bordo vera (non solo lungo la riga) si misura su
    un'immagine della zona, nel sistema ruotato delle righe. -> righe [(y, [(da, a, potenza%)])]."""
    import cv2

    a = math.radians(angle)
    ca, sa = math.cos(-a), math.sin(-a)
    rings = []
    for p in polys:
        if p.closed and len(p.pts) >= 3:
            pts = np.asarray(p.pts, float)
            rings.append(np.stack([pts[:, 0] * ca - pts[:, 1] * sa, pts[:, 0] * sa + pts[:, 1] * ca], axis=1))
    lo = np.min([r.min(axis=0) for r in rings], axis=0)
    hi = np.max([r.max(axis=0) for r in rings], axis=0)
    ramp = float(cs.ramp_len)
    res = max(min(cs.interval, ramp / 6.0, 0.1), float(max(hi - lo)) / RAMP_MAX_PX, 0.005)
    pad = 2
    ox, oy = lo[0] - pad * res, lo[1] - pad * res
    W = int(math.ceil((hi[0] - lo[0]) / res)) + 2 * pad + 1
    H = int(math.ceil((hi[1] - lo[1]) / res)) + 2 * pad + 1
    mask = np.zeros((H, W), np.uint8)
    shift = 4  # sottopixel di fillPoly
    cnt = [np.round(((r - (ox, oy)) / res - 0.5) * (1 << shift)).astype(np.int32) for r in rings]
    cv2.fillPoly(mask, cnt, 1, lineType=cv2.LINE_8, shift=shift)  # pari-dispari: i fori restano vuoti
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5) * res  # mm dal punto vuoto più vicino
    pmin, pmax = float(cs.power_min), float(cs.power_max)
    step = (pmax - pmin) / RAMP_LEVELS
    out = []
    for y, segs in lines:
        r = int(min(H - 1, max(0, round((y - oy) / res - 0.5))))
        row = dist[r]
        new = []
        for xa, xb in segs:
            c0 = int(math.floor((xa - ox) / res))
            c1 = int(math.ceil((xb - ox) / res))
            d = row[max(0, c0):min(W, c1 + 1)]
            if not len(d):
                new.append((xa, xb, pmax))
                continue
            # distanza anche dai due capi del tratto (il bordo della riga stessa)
            xs = ox + (np.arange(max(0, c0), max(0, c0) + len(d)) + 0.5) * res
            d = np.minimum(d, np.minimum(np.abs(xs - xa), np.abs(xb - xs)))
            k = np.clip(d / ramp, 0.0, 1.0)
            lev = np.round(k * RAMP_LEVELS).astype(int) if step else np.full(len(k), RAMP_LEVELS)
            j = 0
            while j < len(lev):
                e = j
                while e + 1 < len(lev) and lev[e + 1] == lev[j]:
                    e += 1
                sa_ = xa if j == 0 else float(xs[j] - res / 2)
                sb_ = xb if e == len(lev) - 1 else float(xs[e] + res / 2)
                sa_, sb_ = max(sa_, xa), min(sb_, xb)
                if sb_ - sa_ > 1e-4:
                    pw = pmin + step * lev[j] if step else pmax
                    if new and abs(new[-1][1] - sa_) < 1e-9 and abs(new[-1][2] - pw) < 1e-9:
                        new[-1] = (new[-1][0], sb_, pw)
                    else:
                        new.append((sa_, sb_, pw))
                j = e + 1
        if new:
            out.append((y, new))
    return out


def _best_grouping(w, polys, cs, bed, opts, profile):
    """Riempimento 'Automatico': prova entrambe le strategie e sceglie la più rapida (stima con le accelerazioni)."""
    closed = [p for p in polys if p.closed]
    if len(closed) < 2:
        return "together"
    from .. import gcode_preview

    best, best_t = "together", math.inf
    for g in ("together", "each"):
        tmp = _Writer(w.map, w.s_max)
        tmp.scan_offset = w.scan_offset
        tmp.travel_feed = w.travel_feed
        tmp.approach_feed, tmp.cut = w.approach_feed, w.cut
        tmp.x, tmp.y, tmp.pb, tmp.f, tmp.s, tmp.mode = w.x, w.y, w.pb, w.f, w.s, w.mode
        _emit_fill(tmp, polys, cs, bed, opts, g)
        t = gcode_preview.plan_time(_moves_of(tmp.lines, w.x, w.y), profile.accel_x, profile.accel_y,
                                    profile.max_rate_x, profile.max_rate_y, profile.junction_dev)
        if t < best_t:
            best, best_t = g, t
    return best


def _moves_of(lines, x0, y0):
    """Righe G0/G1 assolute -> movimenti per la stima dei tempi."""
    x = x0 or 0.0
    y = y0 or 0.0
    feed = 1000.0
    rapid = False
    out = []
    for l in lines:
        parts = l.split()
        if not parts:
            continue
        nx, ny = x, y
        for p in parts:
            c, v = p[0], p[1:]
            if c == "G":
                rapid = v == "0"
            elif c == "X":
                nx = float(v)
            elif c == "Y":
                ny = float(v)
            elif c == "F":
                feed = float(v)
        d = math.hypot(nx - x, ny - y)
        if d > 0:
            out.append((nx - x, ny - y, d, feed, rapid))
        x, y = nx, ny
    return out


def _runs(vals, origin, step, shrink):
    """Una riga (o colonna) di potenze -> tratti [(da, a, potenza%)]; i buchi spenti li percorre _emit_scan a S0."""
    vals = np.asarray(vals)
    nz = np.flatnonzero(vals > 0)
    if not len(nz):
        return []
    # 0.25.1: i cambi di potenza si cercano tutti insieme, non un punto per volta (foto grandi: stessi tratti, meno attesa)
    first, last = int(nz[0]), int(nz[-1])
    v = vals[first:last + 1]
    starts = np.concatenate(([0], np.flatnonzero(v[1:] != v[:-1]) + 1))
    ends = np.append(starts[1:] - 1, len(v) - 1)
    on = v[starts] > 0
    starts, ends = starts[on], ends[on]
    a = origin + (starts + first - 0.5) * step
    b = origin + (ends + first + 0.5) * step
    if shrink:
        cut = b - a > 2 * shrink + 0.02
        a, b = np.where(cut, a + shrink, a), np.where(cut, b - shrink, b)
    return list(zip(a.tolist(), b.tolist(), v[starts].astype(float).tolist()))


def _merge_images(photos, step, falling):
    """0.25.0 (Evoluzione2): più foto dello stesso livello -> gruppi di righe in comune.

    Le righe di tutte le foto di un livello stanno già sulla stessa griglia (_image_lines la conta dallo zero del piano),
    quindi quelle alla stessa altezza si percorrono in una passata sola: gli stessi tratti con la stessa potenza, e fra una
    foto e l'altra il laser spento (_emit_scan). Due foto che si sovrappongono restano in gruppi diversi: dove si
    sovrappongono il laser passa due volte, come facendole una per volta.
    photos: [righe]; falling: le righe scendono (dall'alto, o da sinistra nel sistema ruotato) -> [righe]"""
    def box(lines):
        return (min(s[0][0] for _y, s in lines), min(y for y, _s in lines),
                max(s[-1][1] for _y, s in lines), max(y for y, _s in lines))

    groups = []  # [(riquadri, righe per altezza)]
    for lines in photos:
        if not lines:
            continue
        b = box(lines)
        for boxes, rows in groups:
            if all(b[2] <= o[0] or o[2] <= b[0] or b[3] < o[1] - step / 2 or o[3] < b[1] - step / 2 for o in boxes):
                break
        else:
            boxes, rows = [], {}
            groups.append((boxes, rows))
        boxes.append(b)
        for y, segs in lines:
            rows.setdefault(round(y / step - 0.5), []).append((y, segs))
    out = []
    for _boxes, rows in groups:
        out.append([(rows[k][0][0], sorted((s for _y, segs in rows[k] for s in segs), key=lambda s: s[0]))
                    for k in sorted(rows, reverse=falling)])
    return out


def _emit_images(w, done, cs, bed, opts, profile, grouping):
    """Le foto di un livello con le righe in comune («together») o nel modo più rapido dei due («auto»)."""
    # verso e partenza delle righe sono uguali per tutte (dipendono solo dal livello): si leggono da una foto che ha
    # righe, perché una foto vuota o senza dati risponde sempre «orizzontale»
    rot, first = next(((r, f) for lines, r, f in done if lines), (done[0][1], done[0][2]))
    each = [lines for lines, _r, _f in done if lines]
    merged = _merge_images(each, 25.4 / max(cs.dpi, 10.0), getattr(cs, "image_start", "top") in ("top", "left"))

    def emit(target, photos):
        for lines in photos:
            for _ in range(max(1, cs.passes)):
                _emit_scan(target, lines, rot, cs, bed, opts.raster_gap_g1, first_forward=first,
                           scan_fix=rot == (1.0, 0.0))

    if grouping == "auto" and len(merged) < len(each):
        from .. import gcode_preview

        times = []
        for photos in (merged, each):
            tmp = _Writer(w.map, w.s_max)
            tmp.scan_offset, tmp.travel_feed = w.scan_offset, w.travel_feed
            tmp.approach_feed, tmp.cut = w.approach_feed, w.cut
            tmp.x, tmp.y, tmp.pb, tmp.f, tmp.s, tmp.mode = w.x, w.y, w.pb, w.f, w.s, w.mode
            emit(tmp, photos)
            times.append(gcode_preview.plan_time(_moves_of(tmp.lines, w.x, w.y), profile.accel_x, profile.accel_y,
                                                 profile.max_rate_x, profile.max_rate_y, profile.junction_dev))
        if times[1] <= times[0]:
            merged = each
    emit(w, merged)


def _image_lines(leaf, tf, cs, s_levels, bed, compact=1):
    """Una forma immagine -> (righe [(y, [(xa, xb, potenza%), ...])], rotazione, verso della prima riga).

    cs.image_start sceglie da dove parte: «top» dall'alto (righe orizzontali, come sempre), «bottom» dal basso,
    «left» / «right» con righe verticali da sinistra / da destra, la prima riga dall'alto verso il basso.
    I punti incisi sono gli stessi: cambia solo l'ordine in cui la testa li percorre."""
    img = leaf._doc_image if hasattr(leaf, "_doc_image") else None
    if img is None:
        return [], (1.0, 0.0), True
    dark = imaging.to_dark(img)
    step = 25.4 / max(cs.dpi, 10.0)
    r = tf.map(leaf.photo_path()).boundingRect()  # 0.20.6: la griglia resta quella della foto intera (stesso G-code)
    x0 = math.floor(r.left() / step) * step + step / 2
    y0 = math.floor(r.top() / step) * step + step / 2
    nx = max(1, int(math.ceil((r.right() - x0) / step)) + 1)
    ny = max(1, int(math.ceil((r.bottom() - y0) / step)) + 1)
    inv, ok = tf.inverted()
    if not ok:
        return [], (1.0, 0.0), True
    grid = imaging.sample_to_grid(dark, inv, leaf.w, leaf.h, x0, y0, nx, ny, step)
    # 0.22.3: con le parti trasparenti le regolazioni si fanno sul disegno: il trasparente non si incide mai, nemmeno
    # in negativo o con luminosità e contrasto abbassati. Senza trasparenza (o regolazioni neutre) come prima.
    alpha = None
    if not imaging.neutral(leaf.brightness, leaf.contrast, leaf.gamma, cs.negative):
        a = imaging.alpha_of(img)
        if a is not None:
            alpha = imaging.sample_to_grid(a, inv, leaf.w, leaf.h, x0, y0, nx, ny, step)
    grid = imaging.adjust_alpha(grid, alpha, leaf.brightness, leaf.contrast, leaf.gamma, cs.negative)
    # 0.20.3: fuori dalla foto (e fuori dalla sagoma del ritaglio) il laser resta spento, anche in negativo o con
    # luminosità e contrasto: prima, con una foto ruotata, si incidevano gli angoli del riquadro che la contiene
    keep = imaging.grid_inside(inv, leaf.w, leaf.h, x0, y0, nx, ny, step)
    clip = getattr(leaf, "clip", None)
    inside_clip = None  # celle dentro la sagoma del ritaglio (None = foto non ritagliata)
    if clip:
        from . import photo_clip

        inside_clip = photo_clip.grid_mask(clip, tf, x0, y0, nx, ny, step)
        keep &= inside_clip
    grid = np.where(keep, grid, 0.0).astype(np.float32)
    cell_px = max(cs.halftone_cell / step, 2.0)
    start = getattr(cs, "image_start", "top")
    scan_axis = 0 if start in ("left", "right") else 1
    spread = compact > 1 and compact_spreads(cs.dither)
    if spread:  # 0.17.2: dithering su punti lunghi k lungo la riga (la diffusione dell'errore li mette dove servono)
        grid = _block_mean(grid, int(compact), scan_axis)
    vals = imaging.dither(grid[::-1].copy(), cs.dither, cell_px, cs.halftone_angle,
                          getattr(cs, "halftone_size", 100.0))[::-1]  # dithering dall'alto
    if spread:
        vals = np.repeat(vals, int(compact), axis=scan_axis)[:ny, :nx]
    if inside_clip is not None:
        # i punti di un retino, l'errore diffuso e i punti lunghi possono accendersi appena oltre il bordo: fuori dalla
        # sagoma mai (solo per le foto ritagliate: le altre restano identiche a prima)
        vals = np.where(inside_clip, vals, 0.0).astype(vals.dtype)
    pmin, pmax = cs.power_min, cs.power_max
    if cs.dither == "grayscale":
        q = np.round(vals * (s_levels - 1)) / (s_levels - 1)
        curve = burn_curve.get(getattr(cs, "burn_curve", ""))
        if curve is not None and curve.ok:  # materiale imparato: grigi = scurezze equidistanti sul legno vero
            power = np.where(q > 0, curve.tone_map(q, cs.speed, step, pmin, pmax, cs.passes), 0.0)
        else:
            power = np.where(q > 0, pmin + (pmax - pmin) * q, 0.0)
    else:
        power = np.where(vals > 0.5, pmax, 0.0)
    shrink = cs.dot_correction / 2.0 if cs.dither != "grayscale" else 0.0
    if compact > 1 and not spread:  # 0.17.2: toni di grigio, retino, soglia: punti vicini uniti in tratti
        power = _compact(power, int(compact), axis=scan_axis)
        if inside_clip is not None:  # i tratti uniti non scavalcano la sagoma
            power = np.where(inside_clip, power, 0.0)
    lines = []
    if start in ("left", "right"):
        # righe verticali: nel sistema ruotato di 90° la riga è a v = −x e i tratti corrono lungo y
        cols = range(nx) if start == "left" else range(nx - 1, -1, -1)
        for j in cols:
            _tick()
            segs = _runs(power[:, j], y0, step, shrink)
            if segs:
                lines.append((-(x0 + j * step), segs))
        return lines, (0.0, 1.0), False
    rows = range(ny - 1, -1, -1) if start != "bottom" else range(ny)  # di partenza dall'alto verso il basso
    for i in rows:
        _tick()
        segs = _runs(power[i], x0, step, shrink)
        if segs:
            lines.append((y0 + i * step, segs))
    return lines, (1.0, 0.0), True


# ======================================================================= lavoro
def generate(doc: Document, profile, opts: JobOptions = None, tick=None) -> GcodeJob:
    """Prepara il lavoro. tick (facoltativo): funzione senza argomenti chiamata spesso durante il calcolo; può
    sollevare un'eccezione per interromperlo (Annulla). Vedi ui/busy.py."""
    global _TICK
    before, _TICK = _TICK, tick  # una preparazione dentro l'altra (rara) non perde il tick di quella esterna
    try:
        return _generate(doc, profile, opts)
    finally:
        _TICK = before


def _generate(doc: Document, profile, opts: JobOptions = None) -> GcodeJob:
    t0 = time.time()
    opts = opts or JobOptions()
    job = GcodeJob()
    bed = (profile.bed_x, profile.bed_y)
    by_layer = _collect(doc, opts)
    # 0.18.16: i livelli strumenti (T1, dal 30 in su: contorno del materiale, guide, numeri dei pannelli) non si
    # incidono mai. Prima finivano nel lavoro come un livello qualsiasi, e il contorno del materiale veniva tagliato
    # 0.23.7: copie con i numeri dentro i limiti (document.LAYER_LIMITS): un intervallo a zero o negativo, una velocità
    # a zero o un numero di passate non intero non arrivano più fin qui, da qualunque parte vengano
    layers = [cs.cleaned() for cs in doc.used_layers() if cs.output and cs.index in by_layer and cs.index < TOOL_LAYER]
    if not layers:
        job.warnings.append(tr("Niente da incidere: nessuna forma su livelli con uscita attiva"))
        return job
    # ingombro del disegno (per l'ancoraggio)
    drawn = geom.rect_union(tf.map(leaf.local_path()).boundingRect()  # 0.20.2: anche linee piatte e punti
                            for cs in layers for leaf, tf in by_layer[cs.index])
    if opts.anchor_all and opts.start_from != "absolute":
        tutto = riferimento_tutto(doc)
        if tutto is not None:
            drawn = geom.rect_union([drawn, tutto])
    anchor = geom.rect_anchor(drawn, opts.anchor)
    big = OVERSIZE * max(bed[0], bed[1], 1.0)
    if drawn.width() > big or drawn.height() > big:
        # 0.23.7: disegno enormemente più grande del piano (un file importato con le unità sbagliate): prepararlo
        # teneva fermo il programma per minuti, e comunque non si poteva incidere
        job.refused = job.out_of_area = tr("Il lavoro esce dall'area di lavoro: spostalo o cambia origine")
        job.warnings.append(job.refused)
        return job
    # posizionamento: piano -> uscita
    if opts.start_from == "absolute":
        place = (0.0, 0.0)
        off = tuple(opts.g54_offset) if opts.no_g55 else (0.0, 0.0)

        def out_map(bx, by):
            mx, my = profile.to_machine(bx, by)
            return mx - off[0], my - off[1]
        mx0, my0 = profile.to_machine(0.0, 0.0)
        job.out_to_bed = (-mx0 + off[0], -my0 + off[1])
    else:
        target = opts.current_pos if opts.start_from == "current" else opts.work_origin
        place = (target[0] - anchor.x(), target[1] - anchor.y())

        sx, sy = profile.axis_sign() if hasattr(profile, "axis_sign") else (1.0, 1.0)

        if _plane_rot(profile):  # 0.19.3: piano ruotato, lo spostamento sul piano va girato prima dei segni
            def out_map(bx, by):
                return profile.to_machine_delta(bx - anchor.x(), by - anchor.y())
        else:
            def out_map(bx, by):  # relative alla testa: con un asse invertito il verso si capovolge
                return sx * (bx - anchor.x()), sy * (by - anchor.y())
        job.out_to_bed = (target[0], target[1])

    # il disegno viene "spostato" sul piano di place: genero già in coordinate piano finali
    pl_tf = QTransform.fromTranslate(place[0], place[1])

    def placed_map(bx, by):
        return out_map(bx - place[0], by - place[1])

    rot_k = rotary_scale(opts.rotary)
    rot_z = rotary_axis(opts.rotary) == "Z" and rot_k != 1.0
    if rot_z and opts.start_from != "current":
        # 0.22.6: con il rotativo sulla Z la scheda non sa dov'è l'oggetto sull'asse Z: si parte solo dalla testa
        job.refused = tr("Rotativo sulla Z: in «Partenza» scegli «Posizione attuale della testa» (con le altre "
                         "partenze il lavoro non si prepara)")
        job.warnings.append(job.refused)
        return job
    if rot_k != 1.0 and _plane_rot(profile):
        # 0.19.3: il rotativo scala l'asse Y della macchina, che con il piano ruotato non è più il verticale del
        # disegno. Non provato: meglio rifiutarlo che incidere fuori misura
        if rot_z:  # sulla Z niente lavoro «senza rotativo»: si inciderebbe piatto su un oggetto rotondo
            job.refused = tr("Con il piano ruotato il rotativo non si può usare: rimetti il piano non ruotato "
                             "(Configurazione guidata della macchina)")
            job.warnings.append(job.refused)
            return job
        rot_k = 1.0
        job.warnings.insert(0, tr("Con il piano ruotato il rotativo non si può usare: il lavoro è preparato senza. "
                                  "Per il rotativo rimetti il piano non ruotato (Configurazione guidata della macchina)"))
    if rot_k != 1.0:  # rotativo: l'asse Y gira l'oggetto, si scala attorno all'ancoraggio del disegno
        ref = (anchor.x() + place[0], anchor.y() + place[1])
        _, ref_oy = placed_map(*ref)
        flat_map = placed_map

        def placed_map(bx, by):
            ox, oy = flat_map(bx, by)
            return ox, ref_oy + (oy - ref_oy) * rot_k
        job.rotary_k, job.rotary_ref = rot_k, ref
        job.rotary_axis = "Z" if rot_z else "Y"
        job.warnings.append(tr("Rotativo attivo: asse {1} × {0:.4f} (in anteprima il disegno resta com'è sul piano)",
                               abs(rot_k), job.rotary_axis)
                            + (" · " + tr("senso di rotazione invertito") if rot_k < 0 else ""))
    w = _Writer(placed_map, profile.s_max)
    w.travel_feed = profile.travel_speed() if hasattr(profile, "travel_speed") else None
    w.approach_feed = profile.approach_speed() if hasattr(profile, "approach_speed") else None
    if getattr(profile, "scan_offsets", None):
        w.scan_offset = profile.scan_offset
    w.rot_k = rot_k
    if getattr(profile, "power_knob", False):
        # 0.22.6 (K40): la scheda accende e spegne soltanto; la potenza è quella della manopola
        job.warnings.append(tr("Su questa macchina la potenza si regola con la manopola: il lavoro accende e spegne "
                               "soltanto (la potenza dei livelli non conta)"))
        # 0.22.9: non conta davvero. Fino alla 0.22.8 un livello a potenza 0 % (o una potenza minima sopra lo zero)
        # arrivava alla scheda come «spento» (o «sempre acceso»): ora ogni livello accende al 100 % e spegne a 0
        layers = [replace(cs, power_max=100.0, power_min=0.0) for cs in layers]
        grays = [cs.label() for cs in layers if cs.mode == "image" and getattr(cs, "dither", "") == "grayscale"]
        if grays:
            # 0.23.1 (Evoluzione2): era solo un avviso, e la foto si incideva a laser sempre acceso (ogni grigio vale
            # «acceso» e la potenza è quella della manopola): bruciava tutto il riquadro. Il lavoro non partiva.
            # 0.23.3 (Ale: «riusciamo a sbloccare anche quelle?»): il grigio diventa da solo un retino (Stucki, quello
            # che Evo usa sulla sua K40). Sulla K40 il grigio a impulsi da un passo il tubo
            # non segue (file di Evo del 25/11): brucia tutto lo stesso.
            layers = [replace(cs, dither=K40_GRAY_DITHER) if cs.mode == "image" and cs.dither == "grayscale" else cs
                      for cs in layers]
            job.warnings.append(tr("{0}: su questa macchina la scala di grigi non si può fare (la potenza non cambia "
                                   "da programma): la foto si incide con il retino {1}", ", ".join(grays),
                                   DITHER_LABELS.get(K40_GRAY_DITHER, K40_GRAY_DITHER)))
    if getattr(profile, "k40_board", ""):
        for cs in layers:
            v = cs.speed if cs.mode == "line" else (cs.outline_settings().speed if cs.outline_on() else 0.0)
            if v > K40_LINE_WARN:
                job.warnings.append(tr("{0}: linee a {1:g} mm/min ({2:.0f} mm/s). Sulla K40 sopra i 50 mm/s la testa "
                                       "può restare ferma con il laser acceso: abbassa la velocità delle linee (per "
                                       "provare, 20 mm/s = 1200 mm/min). Se succede, premi subito Stop.",
                                       cs.label(), v, v / 60.0))
    title = opts.name or doc.name
    w.raw(f"; FreeLaserCut — {title}")
    w.raw(f"; macchina: {profile.name} · {profile.bed_x:g}×{profile.bed_y:g} mm · S max {profile.s_max:g}")
    w.raw(f"; partenza: {opts.start_from}" + ("" if opts.start_from == "absolute" else f" · ancoraggio {ANCHOR_NAMES[opts.anchor]}"))
    # 0.18.5: i comandi dell'aria sono quelli del profilo (M8, M7 o nessuno), non più M8/M9 fissi
    air_cmd_on, air_cmd_off = profile.air_cmds() if hasattr(profile, "air_cmds") else ("M8", "M9")
    # 0.23.11 (galvo in prova): righe che il firmware vuole all'inizio di ogni lavoro (Nano Duo: «M98»)
    for line in _job_lines(getattr(profile, "job_start", "")):
        w.raw(line)
    w.raw("G90 G21")
    w.raw("M5 S0")
    if air_cmd_off:
        w.raw(air_cmd_off)
    if opts.start_from == "absolute" and opts.no_g55:
        w.raw("G54")  # la scheda non ha G55: coordinate già corrette per l'offset G54
    elif opts.start_from == "absolute":
        if opts.set_g55:
            w.raw("G10 L2 P2 X0 Y0")
        w.raw("G55")
    elif opts.start_from == "current":
        w.raw("G92 X0 Y0")
    else:
        w.raw("G54")
    w.raw(f"{opts.laser_cmd} S0")
    current_cmd = opts.laser_cmd
    cur = opts.current_pos if opts.start_from == "current" else (0.0, 0.0)
    air_on = False
    job.pauses = []
    for n_layer, cs in enumerate(layers):
        _tick()
        # 0.20.2: pausa prima del livello. Laser e aria spenti, testa da parte se chiesto, poi M0 (pausa del
        # programma GRBL, per i file salvati e la scheda SD). Nell'invio diretto M0 non arriva alla scheda: si ferma
        # FreeLaserCut (grbl.GrblController, «job_pause») e riparte quando la persona preme Riprendi.
        if getattr(cs, "pause_before", False):
            if n_layer == 0:
                job.warnings.append(tr("{0}: la pausa prima del primo livello non serve (il lavoro non è ancora "
                                       "partito): ignorata", cs.label()))
            else:
                from .document import clean_pause_msg

                msg = clean_pause_msg(getattr(cs, "pause_msg", "")) or tr("Pausa prima del livello {0}", cs.label())
                w.raw("M5 S0")
                w.s = 0.0
                if air_on and air_cmd_off:
                    w.raw(air_cmd_off)
                air_on = False
                if getattr(cs, "pause_park", False) and opts.start_from == "absolute":
                    # solo con le coordinate del piano: con «posizione attuale» o «origine utente» l'angolo dell'homing
                    # non si sa dov'è rispetto al lavoro (si potrebbe andare oltre i finecorsa)
                    home = profile.home_point(10.0) if hasattr(profile, "home_point") else (10.0, 10.0)
                    w.rapid(home[0], home[1])
                elif getattr(cs, "pause_park", False):
                    job.warnings.append(tr("{0}: la testa va da parte durante la pausa solo partendo dalle coordinate "
                                           "della macchina: qui resta dov'è", cs.label()))
                w.raw(f"{PAUSE_TAG} {msg}")
                w.raw("M0")
                w.raw(f"{current_cmd} S0")
                job.pauses.append({"index": cs.index, "label": cs.label(), "msg": msg})
        items = [(leaf, tf * pl_tf) for leaf, tf in by_layer[cs.index]]
        st = LayerStats(cs.index, cs.label(), cs.mode, items=len(items),
                        speed=min(cs.speed, profile.max_rate_x, profile.max_rate_y), power=cs.power_max)
        cut_before = w.cut
        n_before = len(w.lines)
        if cs.speed > min(profile.max_rate_x, profile.max_rate_y):
            job.warnings.append(tr("{0}: velocità {1:g} oltre il massimo della macchina, verrà limitata", cs.label(), cs.speed))
        if cs.power_max <= 0:
            job.warnings.append(tr("{0}: potenza 0%, il livello non inciderà nulla", cs.label()))
        if cs.mode == "image" and cs.dither == "grayscale" and getattr(cs, "burn_curve", "") and \
                burn_curve.get(cs.burn_curve) is None:
            job.warnings.append(tr("{0}: il materiale imparato scelto non c'è (eliminato o su un altro computer), toni senza correzione",
                                   cs.label()))
        if cs.air != air_on:
            if air_cmd_on:
                w.raw(air_cmd_on if cs.air else air_cmd_off)
            air_on = cs.air
        w.raw(f"; livello {cs.label()} · {cs.mode} · {cs.speed:g} mm/min · {cs.power_max:g}% · {cs.passes}×")
        layer_cmd = "M3" if getattr(cs, "constant_power", False) else opts.laser_cmd
        if layer_cmd != current_cmd:
            w.raw(f"{layer_cmd} S0")
            w.s = 0.0
            current_cmd = layer_cmd
        if cs.mode == "image":
            imgs = [(l, t) for l, t in items if isinstance(l, ImageShape)]
            if len(imgs) < len(items):
                job.warnings.append(tr("{0}: in modalità Immagine le forme vettoriali vengono ignorate", cs.label()))
            segs_l, k_l = [], 1
            insieme = getattr(cs, "image_grouping", "each") if len(imgs) > 1 else "each"
            fatte = []  # con «insieme» o «automatico»: (righe, rotazione, verso), si incidono dopo averle raccolte tutte
            for leaf, tf in imgs:
                leaf._doc_image = doc.images.get(leaf.image_id)
                lines, rot, first = _image_lines(leaf, tf, cs, opts.gray_levels, bed)
                seg = _dense_seg(lines)
                if opts.compact_raster and seg > 0:
                    k = compact_factor(seg, 25.4 / max(cs.dpi, 10.0), st.speed, getattr(profile, "baud", 115200),
                                       STREAM_BYTES if cs.dither == "grayscale" else STREAM_BYTES_DOTS,
                                       compact_spreads(cs.dither))
                    if k > 1:
                        lines, rot, first = _image_lines(leaf, tf, cs, opts.gray_levels, bed, compact=k)
                        seg = _dense_seg(lines)
                        k_l = max(k_l, k)
                if seg > 0:
                    segs_l.append(seg)
                if insieme != "each":
                    fatte.append((lines, rot, first))
                    continue
                for _ in range(max(1, cs.passes)):
                    _emit_scan(w, lines, rot, cs, bed, opts.raster_gap_g1, first_forward=first,
                               scan_fix=rot == (1.0, 0.0))
            if fatte:
                _emit_images(w, fatte, cs, bed, opts, profile, insieme)
            if segs_l:
                new_lines = w.lines[n_before:]
                nb = (sum(len(x) for x in new_lines) / len(new_lines) + 1.0) if new_lines else STREAM_BYTES
                job.stream.append({"index": cs.index, "label": cs.label(), "speed": st.speed, "seg": min(segs_l),
                                   "bytes": nb, "compact": k_l, "dither": cs.dither})
        else:
            if any(isinstance(l, ImageShape) for l, _ in items):
                job.warnings.append(tr("{0}: le foto su un livello che non è in modalità Immagine non vengono incise: "
                                       "mettile su un livello Immagine", cs.label()))
            polys = _polys_of(items)
            if cs.mode == "line":
                if cs.kerf:
                    closed = _orient([p for p in polys if p.closed])
                    polys = geom.offset(closed, cs.kerf / 2.0, "miter") + [p for p in polys if not p.closed]
                if cs.tabs:
                    polys = _apply_tabs(polys, cs.tab_size, cs.tab_count)
                if getattr(cs, "perforate", False):
                    polys = _apply_perforation(polys, cs.perf_cut, cs.perf_gap)
                z_step = float(getattr(cs, "z_step", 0.0) or 0.0)
                z_on = z_step > 0 and cs.passes > 1 and bool(getattr(profile, "z_motor", False)) and not rot_z
                if z_step > 0 and cs.passes > 1 and rot_z:
                    job.warnings.append(tr("{0}: con il rotativo sulla Z lo Z non si abbassa fra le passate (il motore "
                                           "della Z gira l'oggetto)", cs.label()))
                elif z_step > 0 and cs.passes > 1 and not z_on:
                    job.warnings.append(tr("{0}: lo Z si abbassa a ogni passata solo sui laser con l'asse Z motorizzato "
                                           "(Laser → profilo): qui resta fermo", cs.label()))
                z_down = 0.0
                # 0.23.6 (Costanzo): «Tutte le passate su una forma, poi la successiva». Ogni forma si finisce prima
                # di andare alla prossima (fori compresi, sempre prima del loro contorno): niente giri a vuoto fra una
                # passata e l'altra. Le linee aperte si rifanno avanti e indietro. Con lo Z che scende a ogni passata
                # non vale: lì serve un giro intero per quota.
                each = getattr(cs, "passes_each", False) and cs.passes > 1 and not z_on
                if each:
                    ordered = order_polys(polys, cur, opts.inner_first, opts.optimize)
                    for p in ordered:
                        for k_pass in range(cs.passes):
                            back = not p.closed and k_pass % 2 == 1
                            _emit_polys(w, [geom.Poly(p.pts[::-1], False) if back else p], cs)
                    if ordered:
                        last = ordered[-1]
                        cur = last.pts[0] if last.closed or cs.passes % 2 == 0 else last.pts[-1]
                for k_pass in range(0 if each else max(1, cs.passes)):
                    if z_on and k_pass:
                        # 0.21.0 (rapporto H): fra una passata e l'altra lo Z scende del passo scelto, laser spento
                        w.raw("M5 S0")
                        w.s = 0.0
                        w.raw("G91")
                        w.raw(f"G0 Z{_fmt(-z_step)}")
                        w.raw("G90")
                        w.mode = None  # dopo il G0 il prossimo movimento deve ridire G0 o G1
                        w.raw(f"{current_cmd} S0")
                        z_down += z_step
                    ordered = order_polys(polys, cur, opts.inner_first, opts.optimize)
                    _emit_polys(w, ordered, cs)
                    if ordered:
                        last = ordered[-1]
                        cur = last.pts[0] if last.closed else last.pts[-1]
                if z_down:
                    w.raw("M5 S0")  # finito il livello lo Z torna dov'era
                    w.s = 0.0
                    w.raw("G91")
                    w.raw(f"G0 Z{_fmt(z_down)}")
                    w.raw("G90")
                    w.mode = None
                    w.raw(f"{current_cmd} S0")
            elif cs.mode == "offset_fill":
                closed = _orient([p for p in polys if p.closed])
                rings = []
                k = 0
                layer = closed
                while layer and k < 2000:
                    rings.append(layer)
                    k += 1
                    layer = geom.offset(closed, -cs.interval * k, "round")
                flat = [p for ring in rings for p in ring]
                for _ in range(max(1, cs.passes)):
                    # anelli concentrici: il vicino-più-vicino li percorre già in sequenza
                    _emit_polys(w, order_polys(flat, cur, False, opts.optimize), cs)
            else:  # fill
                if any(not p.closed for p in polys):
                    job.warnings.append(tr("{0}: le linee aperte non si possono riempire e vengono ignorate", cs.label()))
                if getattr(cs, "gray_power", False) and any(getattr(l, "gray", None) is not None for l, _ in items):
                    # 0.20.7: potenza dal grigio di ogni forma (SVG con riempimenti grigi): ogni tono è un
                    # riempimento a sé con la sua potenza; dove le forme si coprono conta quella sopra
                    groups = _gray_fill_groups(items, cs)
                    for pw, gpolys in groups:
                        cs_g = replace(cs, power_max=pw)
                        grouping = cs.fill_grouping
                        if grouping == "auto":
                            grouping = _best_grouping(w, gpolys, cs_g, bed, opts, profile)
                        for _ in range(max(1, cs.passes)):
                            _emit_fill(w, gpolys, cs_g, bed, opts, grouping)
                    st.tones = len(groups)
                else:
                    grouping = cs.fill_grouping
                    if grouping == "auto":
                        grouping = _best_grouping(w, polys, cs, bed, opts, profile)
                    for _ in range(max(1, cs.passes)):
                        _emit_fill(w, polys, cs, bed, opts, grouping)
            if cs.outline_on():
                # 0.23.14 (MicheleM; dalla 0.23.15 per tutti): finito il riempimento si ripassa il contorno delle forme
                # riempite (le sole chiuse, come il riempimento), con velocità, potenza e passate del contorno. Sta
                # dentro il livello: una sola voce nelle statistiche, righe contigue (job_layers conta un livello una
                # volta)
                cs_o = cs.outline_settings()
                edges = [p for p in polys if p.closed]
                if cs_o.speed > min(profile.max_rate_x, profile.max_rate_y):
                    job.warnings.append(tr("{0}: velocità {1:g} oltre il massimo della macchina, verrà limitata",
                                           cs.label(), cs_o.speed))
                if cs_o.power_max <= 0:
                    job.warnings.append(tr("{0}: contorno con potenza 0%, non inciderà nulla", cs.label()))
                if edges:
                    w.raw(f"; contorno {cs.label()} · {cs_o.speed:g} mm/min · {cs_o.power_max:g}% · {cs_o.passes}×")
                    at = w.pb if w.pb is not None else cur
                    for _ in range(max(1, cs_o.passes)):
                        ordered = order_polys(edges, at, opts.inner_first, opts.optimize)
                        _emit_polys(w, ordered, cs_o)
                        if ordered:
                            at = ordered[-1].pts[0]
                    cur = at
        st.cut_mm = w.cut - cut_before
        st.lines = len(w.lines) - n_before
        st.start = n_before
        job.layers.append(st)
    w.raw("M5 S0")
    if air_on and air_cmd_off:
        w.raw(air_cmd_off)
    if w.approach_feed:  # 1.0: anche il ritorno a fine lavoro alla velocità dell'avvicinamento (il laser è spento)
        w.travel_feed = w.travel_feed or w.approach_feed
    park = None
    if opts.finish == "park" and not opts.rotary and not getattr(profile, "galvo", False):
        # 0.23.18 (rapporto 7DE2): a fine lavoro la testa va al parcheggio del profilo, in tutti i modi di partenza.
        # Con il rotativo l'asse Y è l'oggetto che gira e sul galvo non c'è una testa: lì non si muove niente.
        # Senza un parcheggio nel profilo (tolto dopo aver scelto l'opzione) la testa resta dov'è.
        park = profile.park_point() if hasattr(profile, "park_point") else None
    if park is not None:
        w.rapid(min(max(park[0], 0.0), bed[0]), min(max(park[1], 0.0), bed[1]))
    elif opts.finish == "origin":
        # destinazione in coordinate PIANO: casa (assoluto) o punto di ancoraggio (attuale/origine).
        # Con coordinate macchina negative "G0 X0 Y0" porterebbe la testa all'angolo opposto.
        if opts.start_from == "absolute":
            # vicino a casa ma a 10 mm dai finecorsa: arrivare esattamente su 0,0 può far scattare l'interruttore
            # (sul B1 è successo: allarme 1 a pochi mm dall'origine)
            # 0.19.3: «casa» è l'angolo dello 0 della macchina (quello dell'homing), non sempre davanti a sinistra
            home = profile.home_point(10.0) if hasattr(profile, "home_point") else (min(10.0, bed[0]), min(10.0, bed[1]))
            w.rapid(home[0], home[1])
        else:
            target = opts.current_pos if opts.start_from == "current" else opts.work_origin
            w.rapid(target[0], target[1])
    if opts.start_from == "absolute":
        w.raw("G54")
    elif opts.start_from == "current":
        w.raw("G92.1")
    if job.pauses:
        job.warnings.append(tr("{0} pause fra i livelli: il tempo stimato non le conta. Nei file salvati la pausa è "
                               "M0: si riprende con il pulsante di avvio della macchina (o ~); provala prima a vuoto, "
                               "non tutte le schede la rispettano", len(job.pauses)))
    for line in _job_lines(getattr(profile, "job_end", "")):  # 0.23.11: e alla fine (Nano Duo: «M99»)
        w.raw(line)
    w.raw("; fine")
    job.lines = w.lines
    b, m = w.burn, w.motion
    if b[0] <= b[2]:
        job.bounds = QRectF(b[0], b[1], b[2] - b[0], b[3] - b[1])
    eps = 0.01
    if m[0] <= m[2] and (m[0] < -eps or m[1] < -eps or m[2] > bed[0] + eps or m[3] > bed[1] + eps):
        job.out_of_area = tr("Il lavoro esce dall'area di lavoro: spostalo o cambia origine")
        job.warnings.insert(0, job.out_of_area)
    job.motion_bounds = QRectF(m[0], m[1], m[2] - m[0], m[3] - m[1]) if m[0] <= m[2] else None
    job.gen_ms = (time.time() - t0) * 1000
    from .. import gcode_preview

    job.preview = gcode_preview.parse(job.lines, profile=profile, tick=_TICK)  # riusata dall'interfaccia: una sola lettura
    orient_job_preview(job, profile, placed_map)
    job.seconds = job.preview.seconds
    if rot_z:
        # 0.22.6: il lavoro è fatto come con il rotativo sulla Y; solo qui la lettera Y diventa Z (G92 compreso).
        # Anteprima, tempi e limiti restano quelli letti prima, con la Y: una riga per riga, stesse posizioni
        job.lines = [y_to_z(l) for l in job.lines]
    return job


def _job_lines(text):
    """0.23.11: le righe di inizio o fine lavoro del profilo, pulite: niente righe vuote né commenti. Le lettere
    restano come sono: i comandi propri di Longer («$nano/…») sono in minuscolo."""
    out = []
    for raw in str(text or "").replace("\r", "\n").split("\n"):
        line = raw.split(";", 1)[0].strip()
        if line:
            out.append(line)
    return out


def write_file(path, lines, crlf=False):
    """0.19.6: scrive il G-code; fine riga "\n" (di sempre) o "\r\n" (Windows, a richiesta). Prima tutto il testo,
    poi il file."""
    nl = "\r\n" if crlf else "\n"
    data = (nl.join(lines) + nl).encode("utf-8")
    with open(path, "wb") as fh:
        fh.write(data)
