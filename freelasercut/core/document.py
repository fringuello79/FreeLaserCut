# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Documento di FreeLaserCut: forme, livelli (impostazioni di taglio), immagini, salvataggio .flcut.

Ogni forma ha una geometria "locale" parametrica (rettangolo, ellisse, testo...) e una
trasformazione affine (sposta/scala/ruota/specchia). Così un rettangolo resta un
rettangolo modificabile (raggio degli angoli, dimensioni) finché non lo converti in tracciato.
"""
import base64
import copy
import io
import json
import math
import uuid
import zipfile
from dataclasses import asdict, dataclass, field, replace

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from . import geom, text as textmod, ties, variables
from freelasercut.i18n import tr  # noqa: E402

FORMAT_VERSION = 1
NOTES_MAX = 100000  # 0.23.5: caratteri delle note del progetto (ui/notes_tab.py), circa 15 000 parole


def _path_elements_slow(path):
    els = []
    for i in range(path.elementCount()):
        e = path.elementAt(i)
        els.append([int(e.type.value) if hasattr(e.type, "value") else int(e.type), e.x, e.y])
    return els


def _path_raw(path):
    """Il percorso scritto da Qt in memoria (numero di elementi, poi tipo e due coordinate per ciascuno, poi la regola
    di riempimento) e i suoi elementi in blocco: (byte, matrice numpy con i campi t, x, y). None se il blocco non ha la
    forma attesa (allora si legge un elemento alla volta)."""
    n = path.elementCount()
    try:
        import numpy as np
        from PySide6.QtCore import QByteArray, QDataStream, QIODevice

        ba = QByteArray()
        ds = QDataStream(ba, QIODevice.OpenModeFlag.WriteOnly)
        ds << path
        raw = bytes(ba.data())
        if len(raw) == 4 + 20 * n + 8 and int.from_bytes(raw[:4], "big") == n:
            a = np.frombuffer(raw, dtype=np.dtype([("t", ">i4"), ("x", ">f8"), ("y", ">f8")]), count=n, offset=4)
            if n == 0 or (int(a["t"].min()) >= 0 and int(a["t"].max()) <= 3):
                return raw, a
    except Exception:  # noqa: BLE001
        pass
    return None


# 0.20.5: gli elementi dei tracciati già letti, per percorso (i byte scritti da Qt sono la chiave: un percorso uguale
# dà gli stessi byte). Annulla prende un'istantanea di tutto il disegno all'inizio e alla fine di ogni trascinamento:
# con centinaia di tracciati da migliaia di punti, rileggerli ogni volta fermava la finestra per mezzo secondo sui PC
# lenti (rapporto FLC-20261116-0746-D046). Le liste restituite sono condivise fra le istantanee: nessuno le modifica.
_ELEMENTS_CACHE = {}
_ELEMENTS_CACHE_MAX = 3_000_000  # elementi in tutto, poi si ricomincia (la memoria resta limitata)
_ELEMENTS_CACHE_N = [0]


def path_elements(path):
    """[[tipo, x, y], …] di un QPainterPath (0 inizio, 1 linea, 2 curva, 3 dati della curva).
    0.20.4: i tracciati lunghi si leggono in blocco (il percorso scritto da Qt in memoria: numero di elementi, poi
    tipo e due coordinate per ciascuno) invece che un elemento alla volta: serve a ogni Annulla, a ogni
    trascinamento e a ogni salvataggio, e con migliaia di punti era la parte più lenta. Se il blocco non ha la
    forma attesa si torna alla lettura lenta, che dà lo stesso risultato.
    0.20.5: un percorso già letto non si rilegge (vedi _ELEMENTS_CACHE)."""
    n = path.elementCount()
    if n >= 32:
        got = _path_raw(path)
        if got is not None:
            raw, a = got
            els = _ELEMENTS_CACHE.get(raw)
            if els is None:
                els = [list(z) for z in zip(a["t"].tolist(), a["x"].tolist(), a["y"].tolist())]
                if _ELEMENTS_CACHE_N[0] + n > _ELEMENTS_CACHE_MAX:
                    _ELEMENTS_CACHE.clear()
                    _ELEMENTS_CACHE_N[0] = 0
                _ELEMENTS_CACHE[raw] = els
                _ELEMENTS_CACHE_N[0] += n
            return list(els)
    return _path_elements_slow(path)


def path_arrays(path):
    """0.20.5: tipi e coordinate degli elementi di un QPainterPath come matrici numpy (t interi, x, y), lette in
    blocco: per i conti su tutti i punti (misure, aggancio) senza passare dagli elementi uno a uno."""
    import numpy as np

    got = _path_raw(path) if path.elementCount() >= 8 else None
    if got is not None:
        a = got[1]
        return a["t"].astype(np.int8), a["x"].astype(float), a["y"].astype(float)
    els = _path_elements_slow(path)
    if not els:
        return np.zeros(0, np.int8), np.zeros(0), np.zeros(0)
    arr = np.asarray(els, float)
    return arr[:, 0].astype(np.int8), arr[:, 1].copy(), arr[:, 2].copy()

# 30 colori di livello: distinti fra loro, leggibili su fondo scuro e su foto
LAYER_COLORS = [
    "#111111", "#2E7CF6", "#E5484D", "#30A46C", "#F5A524", "#8E6CF0", "#22B8CF", "#E54DB0",
    "#8A5A2B", "#7C8A99", "#F07A2E", "#0F7D7E", "#B8D435", "#6B4BD8", "#D6336C", "#1C7ED6",
    "#2F9E44", "#E8590C", "#5C940D", "#862E9C", "#C2255C", "#0B7285", "#A61E4D", "#364FC7",
    "#087F5B", "#D9480F", "#5F3DC4", "#1864AB", "#E67700", "#495057",
]
MODES = ("line", "fill", "offset_fill", "image")
MODE_LABELS = {"line": tr("Linea"), "fill": tr("Riempimento"), "offset_fill": tr("Riempimento offset"), "image": tr("Immagine")}
DITHERS = ("grayscale", "threshold", "floyd", "jarvis", "stucki", "atkinson", "bayer", "halftone")
DITHER_LABELS = {
    "grayscale": tr("Scala di grigi (potenza variabile)"), "threshold": tr("Soglia"), "floyd": "Floyd–Steinberg",
    "jarvis": tr("Jarvis"), "stucki": tr("Stucki"), "atkinson": tr("Atkinson"), "bayer": tr("Ordinato (Bayer)"),
    "halftone": tr("Mezzetinte (retino)"),
}
# punto di partenza delle immagini: chiave -> nome nella finestra
IMAGE_STARTS = {
    "top": tr("Dall'alto, righe orizzontali"),
    "bottom": tr("Dal basso, righe orizzontali"),
    "left": tr("Da sinistra, righe verticali"),
    "right": tr("Da destra, righe verticali"),
}


def clean_material(m):
    """0.23.18: il materiale di un livello letto da un file (anche rovinato o di una versione futura) -> dict pulito
    {"nome", "operazione", "spessore"} oppure {}."""
    if not isinstance(m, dict):
        return {}
    nome = m.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        return {}
    op = m.get("operazione") if isinstance(m.get("operazione"), str) else ""
    t = m.get("spessore")
    t = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t == t and 0.0 <= t <= 1000.0 else 0.0
    return {"nome": " ".join(nome.split())[:80], "operazione": " ".join(op.split())[:20], "spessore": round(t, 2)}


@dataclass
class CutSettings:
    index: int = 0
    name: str = ""
    mode: str = "line"
    speed: float = 1500.0  # mm/min
    power_max: float = 30.0  # %
    power_min: float = 0.0  # %
    passes: int = 1
    air: bool = True
    constant_power: bool = False  # M3 invece di M4
    output: bool = True
    show: bool = True
    priority: int = 0
    # linea
    kerf: float = 0.0  # mm: >0 verso fuori sui contorni esterni
    tabs: bool = False
    tab_size: float = 0.5  # mm di ponticello
    tab_count: int = 4
    # 0.23.6 (Costanzo): con più passate in Linea, tutte le passate su una forma e poi la successiva (di partenza no:
    # un giro intero per passata, come sempre)
    passes_each: bool = False
    # 0.21.0: linea tratteggiata (perforazione, linee da piegare o da staccare a mano): tratti accesi e spenti
    perforate: bool = False
    perf_cut: float = 2.0  # mm di tratto acceso
    perf_gap: float = 1.0  # mm di tratto spento
    # 0.21.0 (rapporto H): fra una passata e l'altra lo Z scende di tanto (mm, 0 = fermo); solo con lo Z motorizzato
    z_step: float = 0.0
    # riempimento
    interval: float = 0.1  # mm fra le righe
    angle: float = 0.0  # gradi
    crosshatch: bool = False
    bidirectional: bool = True
    overscan: float = 2.5  # mm
    fill_grouping: str = "auto"  # auto | together | each
    # 0.25.0 (Evoluzione2): foto dello stesso livello, una per volta (come sempre) o con le righe in comune
    image_grouping: str = "each"  # each | together | auto
    # 0.21.0: rampa (timbri in gomma): dal bordo la potenza sale dalla minima alla massima in ramp_len mm
    ramp: bool = False
    ramp_len: float = 1.0
    # 0.21.2 (Mauro C., Ale): dentro il riempimento anche gli spostamenti a laser spento (vuoti e cambio di riga) alla
    # velocità del livello, invece che veloci: meno vibrazioni, pezzo che non si sposta, macchina meno sotto sforzo
    steady_travel: bool = False
    # immagine
    dpi: float = 254.0
    dither: str = "grayscale"
    negative: bool = False
    dot_correction: float = 0.0  # mm
    halftone_cell: float = 1.0  # mm
    halftone_angle: float = 45.0
    halftone_size: float = 100.0  # % del diametro dei punti del retino (0.19.0): 100 = l'area segue lo scuro della foto
    image_start: str = "top"  # immagini: da dove parte (vedi IMAGE_STARTS)
    burn_curve: str = ""  # foto in scala di grigi: curva di un materiale imparato (core/burn_curve), "" = nessuna
    # 0.20.2: pausa prima del livello (girare il pezzo, pulire, cambiare materiale, mettere a fuoco)
    pause_before: bool = False
    pause_msg: str = ""  # messaggio facoltativo («Gira il pezzo»)
    pause_park: bool = False  # durante la pausa la testa va da parte (angolo dell'homing): piano libero
    # 0.20.7: riempimento con la potenza che segue il grigio di ogni forma (SVG con riempimenti grigi):
    # nero = Potenza massima, bianco = Potenza minima; le forme senza grigio usano la Potenza massima
    gray_power: bool = False
    # 0.23.14 (richiesta di MicheleM, funzione in prova): finito il riempimento, il laser ripassa il contorno delle
    # stesse forme con la sua velocità, la sua potenza e le sue passate (bordi più netti). Vale solo nei modi
    # Riempimento e Riempimento offset; spento = lavoro identico a prima. Il resto (aria, M3/M4) è quello del livello.
    outline: bool = False
    outline_speed: float = 1500.0  # mm/min
    outline_power: float = 30.0  # %
    outline_passes: int = 1
    # 0.23.18 (proposta dei costi 2.3 e dei valori per macchina, punto 3): il materiale applicato dalla libreria al
    # livello, {"nome", "operazione", "spessore"}. Vuoto = non si sa. Non entra nel G-code. Nel file solo se c'è, così
    # i progetti senza materiale si salvano come prima e le versioni vecchie lo ignorano
    material: dict = field(default_factory=dict)

    @property
    def color(self):
        return LAYER_COLORS[self.index % len(LAYER_COLORS)]

    def label(self):
        return self.name or f"C{self.index:02d}"

    def to_dict(self):
        d = asdict(self)
        if not d.get("material"):
            d.pop("material", None)  # 0.23.18: solo se c'è (file identici a prima per chi non usa la libreria)
        if d.get("image_grouping") == "each":
            d.pop("image_grouping")  # 0.25.0: come sopra, il file resta quello di prima
        return d

    def material_label(self):
        """0.23.18: «Pioppo 3 mm» (nome come si vede, più lo spessore se c'è), o "" se il livello non lo sa."""
        m = self.material if isinstance(self.material, dict) else {}
        if not m.get("nome"):
            return ""
        from .materials import shown

        t = m.get("spessore") or 0.0
        return shown(m["nome"]) + (f" {t:g} mm" if t else "")

    @classmethod
    def from_dict(cls, d):
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        cs = cls(**known)
        cs.material = clean_material(cs.material)
        if not isinstance(cs.image_start, str) or cs.image_start not in IMAGE_STARTS:  # versione futura o file rovinato
            cs.image_start = "top"
        if not isinstance(cs.burn_curve, str):
            cs.burn_curve = ""
        cs.pause_before = cs.pause_before is True
        cs.pause_park = cs.pause_park is True
        cs.gray_power = cs.gray_power is True
        cs.outline = cs.outline is True
        cs.perforate = cs.perforate is True
        cs.passes_each = cs.passes_each is True
        cs.ramp = cs.ramp is True
        cs.steady_travel = cs.steady_travel is True
        if cs.image_grouping not in ("each", "together", "auto"):
            cs.image_grouping = "each"
        cs.z_step = 0.0 if not isinstance(cs.z_step, (int, float)) or isinstance(cs.z_step, bool) \
            or cs.z_step != cs.z_step else float(min(5.0, max(0.0, cs.z_step)))
        cs.ramp_len = min(clean_perf(cs.ramp_len, 1.0), 20.0)
        cs.perf_cut, cs.perf_gap = clean_perf(cs.perf_cut, 2.0), clean_perf(cs.perf_gap, 1.0)
        cs.pause_msg = clean_pause_msg(cs.pause_msg)
        from .halftone import clamp_size

        cs.halftone_size = clamp_size(cs.halftone_size)
        return cs.clean()

    def clean(self):
        """0.23.7: i numeri del livello dentro i loro limiti (`LAYER_LIMITS`), qui e solo qui. Serve a tutto quello che
        non passa dal pannello dei livelli: un progetto scritto da un'altra versione o rovinato, uno scaricato dalla
        Galleria, un progetto importato, il collegamento con l'assistente. Un valore valido non cambia mai; uno che
        non è un numero torna al valore di partenza. Ritorna il livello stesso."""
        for key, (lo, hi, whole) in LAYER_LIMITS.items():
            v = getattr(self, key, None)
            start = type(self).__dataclass_fields__[key].default
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                v = start
            elif v < lo:
                v = start if key in LAYER_RESET_BELOW else lo
            elif v > hi:
                v = start if key in LAYER_RESET_ABOVE else hi
            elif not whole or isinstance(v, int):
                continue  # valore buono: resta com'è, anche nel tipo (un progetto riaperto si risalva identico)
            setattr(self, key, int(v) if whole else float(v))
        return self

    def outline_on(self):
        """0.23.14: questo livello ripassa il contorno dopo il riempimento? (solo nei modi di riempimento)"""
        return self.outline is True and self.mode in ("fill", "offset_fill")

    def outline_settings(self):
        """Il livello «Linea» con cui si ripassa il contorno: velocità, potenza e passate del contorno, aria e
        M3/M4 del livello, nessuna delle opzioni della linea (kerf, ponticelli, tratteggio, Z che scende)."""
        return replace(self, mode="line", speed=self.outline_speed, power_max=self.outline_power, power_min=0.0,
                       passes=self.outline_passes, kerf=0.0, tabs=False, perforate=False, passes_each=False,
                       z_step=0.0, gray_power=False, ramp=False, outline=False, pause_before=False)

    def cleaned(self):
        """Una copia con i numeri dentro i limiti: chi prepara il lavoro usa questa e non tocca il progetto."""
        return replace(self).clean()


# 0.23.7: limiti dei numeri di un livello: campo → (minimo, massimo, numero intero). Dove il pannello dei livelli ha un
# campo sono uguali o più larghi dei suoi: un valore che il pannello accetta non viene mai cambiato. Servono a fermare
# i valori che bloccano la preparazione del lavoro, che la scheda rifiuta o che brucerebbero molto più del voluto:
# intervallo zero o negativo, velocità zero, passate non intere, potenza oltre il 100 %, «non numero».
LAYER_LIMITS = {
    "speed": (1.0, 1_000_000.0, False),
    "power_max": (0.0, 100.0, False),
    "power_min": (0.0, 100.0, False),
    "passes": (1, 1000, True),
    "outline_speed": (1.0, 1_000_000.0, False),
    "outline_power": (0.0, 100.0, False),
    "outline_passes": (1, 1000, True),
    "kerf": (-50.0, 50.0, False),
    "tab_size": (0.0, 1000.0, False),
    "tab_count": (0, 1000, True),
    "interval": (0.001, 1000.0, False),
    "angle": (-36000.0, 36000.0, False),
    "overscan": (0.0, 1000.0, False),
    "dpi": (10.0, 25400.0, False),
    "dot_correction": (0.0, 10.0, False),
    "halftone_cell": (0.05, 1000.0, False),
    "halftone_angle": (-36000.0, 36000.0, False),
}
# Fuori dai limiti il valore si ferma sul limite, tranne dove il limite sarebbe la scelta più pericolosa: una velocità
# o un intervallo sotto il minimo (più lento o più fitto = più energia sul pezzo) e un numero di passate o di punti per
# pollice sopra il massimo tornano al valore di partenza del livello.
LAYER_RESET_BELOW = ("speed", "interval", "halftone_cell", "outline_speed")
LAYER_RESET_ABOVE = ("passes", "dpi", "outline_passes")


def clean_perf(v, default):
    """0.21.0: lunghezza di un tratto della linea tratteggiata, fra 0,05 e 1000 mm; altro = valore di partenza."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return default
    return float(min(1000.0, max(0.05, v)))


LAYER_MAX = 99  # indice più alto accettato per il livello di una forma letto da un file


def clean_layer(v, default=1):
    """0.23.12 (ricerca dei difetti, D2, caso peggiore): il livello di una forma letto da un progetto. Un file
    rovinato o scritto da altri poteva portare un testo, un elenco, «NaN» o un numero enorme: il progetto si apriva,
    si salvava e poi non si riapriva più. Qui diventa sempre un intero fra 0 e LAYER_MAX; se non si capisce, il
    livello di partenza (1), come per una forma senza livello."""
    if isinstance(v, bool):
        return default
    if isinstance(v, str):
        try:
            v = float(v.strip())
        except ValueError:
            return default
    if not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return default
    if v != int(v) or not 0 <= v <= LAYER_MAX:
        return default
    return int(v)


def clean_gray(v):
    """0.20.7: grigio di una forma, intero fra 0 (nero) e 255 (bianco); qualunque altra cosa = nessun grigio."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return int(min(255, max(0, round(v))))


def gray_power(cs, gray):
    """0.20.7: potenza (%) di una forma con il grigio `gray` su un livello con «Potenza dal grigio»:
    nero = Potenza massima, quasi bianco = Potenza minima, in mezzo in proporzione; bianco pieno = non si incide
    (come le foto in scala di grigi). Senza grigio: Potenza massima."""
    if gray is None:
        return cs.power_max
    if gray >= 255:
        return 0.0
    return cs.power_min + (cs.power_max - cs.power_min) * (1.0 - gray / 255.0)


def clean_pause_msg(text):
    """Messaggio della pausa: una riga, senza i caratteri che il G-code usa per i commenti, al massimo 80 caratteri."""
    if not isinstance(text, str):
        return ""
    t = " ".join(text.replace(";", ",").replace("(", "[").replace(")", "]").split())
    return t[:80]


# 0.23.4 (Richmond, Ale 26/11): i livelli scelti con «Usa questi livelli per i progetti nuovi». {indice: impostazioni
# (CutSettings.to_dict senza l'indice)}. Li riempie la finestra all'avvio, dalle preferenze; vuoto = valori di fabbrica.
_USER_LAYERS = {}
USER_LAYER_MAX = 30  # il livello strumenti (30) non si incide e non ha impostazioni da ricordare


def set_user_layers(layers):
    """Imposta i livelli di partenza dei progetti nuovi ({indice: dict}); quelli rovinati si saltano."""
    _USER_LAYERS.clear()
    for k, d in (layers or {}).items():
        try:
            i = int(k)
            if 0 <= i < USER_LAYER_MAX and isinstance(d, dict):
                CutSettings.from_dict({**d, "index": i})  # controllo: se non si legge, non entra
                _USER_LAYERS[i] = {kk: vv for kk, vv in d.items() if kk != "index"}
        except Exception:  # noqa: BLE001 — preferenze di una versione futura o rovinate
            continue


def user_layers():
    """-> copia dei livelli di partenza dei progetti nuovi ({indice: dict})."""
    return {i: dict(d) for i, d in _USER_LAYERS.items()}


def default_layer(index, user=False):
    """Impostazioni di partenza di un livello. user=True: quelle scelte dall'utente per i progetti nuovi, se ci sono
    (0.23.4); altrimenti, e per chi chiede quelle di fabbrica (file aperti, pezzi del puzzle, foto spostate su un
    livello libero), i valori di sempre."""
    if user and index in _USER_LAYERS:
        try:
            return CutSettings.from_dict({**_USER_LAYERS[index], "index": index})
        except Exception:  # noqa: BLE001
            pass
    cs = CutSettings(index=index)
    if index == 0:
        cs.mode, cs.speed, cs.power_max = "fill", 3000.0, 25.0
    return cs


# ======================================================================= forme
class Shape:
    kind = "shape"

    def __init__(self, layer=1):
        self.id = uuid.uuid4().hex[:12]
        self.layer = layer
        self.tf = QTransform()
        self.locked = False
        self.hidden = False
        self.role = ""  # 0.18.5: compito speciale della forma («pc1» / «pc2» = crocette di Stampa e taglia)
        self.origin = ""  # 0.20.0: nome del file da cui è stata importata (vuoto = disegnata qui)
        self.gray = None  # 0.20.7: grigio del riempimento letto dal file (0 = nero … 255 = bianco), None = nessuno
        self.ties = []  # 0.23.0: distanze fisse di questa forma verso le forme di riferimento (core/ties.py)
        self._cache = None

    # geometria
    def local_path(self) -> QPainterPath:  # pragma: no cover - sottoclassi
        return QPainterPath()

    def invalidate(self):
        self._cache = None

    def _scale(self):
        """Quanto è stirata la forma dalla sua trasformazione (ridimensionata dopo il disegno): mm per unità.
        (0.17.15 nel rettangolo; 0.18.2 qui per tutte, la usa anche il poligono.)"""
        t = self.tf
        sx = math.hypot(t.m11(), t.m12()) or 1.0
        sy = math.hypot(t.m21(), t.m22()) or 1.0
        return sx, sy

    def path(self) -> QPainterPath:
        if self._cache is None:
            self._cache = self.tf.map(self.local_path())
        return self._cache

    def bounds(self) -> QRectF:
        return self.path().boundingRect()

    def closed(self):
        polys = geom.flatten(self.path(), 0.05)
        return bool(polys) and all(p.closed for p in polys)

    def set_transform(self, tf):
        self.tf = QTransform(tf)
        self.invalidate()

    def apply(self, tf):
        """Applica una trasformazione nel sistema del piano (dopo quella esistente)."""
        self.tf = self.tf * tf
        self.invalidate()

    def leaves(self, tf=None):
        """Forme elementari con la trasformazione completa (i gruppi si "aprono")."""
        yield self, (self.tf if tf is None else self.tf * tf)

    # serializzazione
    def params(self):
        return {}

    def to_dict(self):
        d = {"kind": self.kind, "id": self.id, "layer": self.layer, "tf": geom.transform_to_list(self.tf),
             "locked": self.locked, "hidden": self.hidden, "p": self.params()}
        if self.role:  # solo se c'è: i progetti senza restano identici
            d["role"] = self.role
        if self.origin:  # 0.20.0: file di provenienza, solo se c'è
            d["origin"] = self.origin
        if self.gray is not None:  # 0.20.7: solo se c'è
            d["gray"] = self.gray
        if self.ties:  # 0.23.0: solo se ci sono (le versioni precedenti ignorano la chiave)
            d["ties"] = [dict(t, **({"er": list(t["er"]), "es": list(t["es"]), "u": list(t["u"])}
                                     if t["axis"] == "p" else {})) for t in self.ties]
        return d

    def _load_common(self, d):
        self.id = d.get("id", self.id)
        self.layer = clean_layer(d.get("layer", 1))  # 0.23.12 (D2): sempre un intero valido
        self.tf = geom.transform_from_list(d["tf"]) if "tf" in d else QTransform()
        self.locked = d.get("locked", False)
        self.hidden = d.get("hidden", False)
        role = d.get("role", "")
        self.role = role if isinstance(role, str) else ""
        origin = d.get("origin", "")
        self.origin = origin if isinstance(origin, str) else ""
        self.gray = clean_gray(d.get("gray"))
        self.ties = ties.clean(d.get("ties"))

    def clone(self, new_id=True):
        c = shape_from_dict(self.to_dict(), getattr(self, "_doc_images", None))
        if new_id:
            renew_ids(c)
        return c

    def describe(self):
        return self.kind


class RectShape(Shape):
    kind = "rect"
    CORNERS = ("tl", "tr", "br", "bl")  # ordine dei raggi: in alto a sinistra, in alto a destra, in basso a destra…
    K = 0.5522847498  # quarto di cerchio con una curva di Bézier

    def __init__(self, w=10.0, h=10.0, radius=0.0, layer=1, radii=None):
        super().__init__(layer)
        self.w, self.h, self.radius = float(w), float(h), float(radius)
        # 0.17.13: raggio di ogni angolo (come si vede sul piano: ↖ ↗ ↘ ↙); None = tutti uguali a «radius»
        # 0.20.5: un raggio NEGATIVO è un angolo raccordato verso l'interno (scavato: un quarto di cerchio con il
        # centro sullo spigolo), sia in «radius» sia in «radii». Le versioni precedenti leggono un valore negativo
        # come 0 (spigolo vivo): il progetto si apre lo stesso, senza gli angoli scavati.
        self.radii = [float(v) for v in radii] if radii is not None and len(radii) == 4 else None

    def max_radius(self):
        """0.17.15: raggio massimo in mm, metà del lato più corto come si vede sul piano."""
        sx, sy = self._scale()
        return min(abs(self.w) * sx, abs(self.h) * sy) / 2

    @staticmethod
    def clamp_radius(v, lim):
        """Un raggio dentro i limiti: da -lim (verso l'interno) a +lim (arrotondato). Valori non numerici = 0."""
        try:
            v = float(v)
        except (TypeError, ValueError):
            return 0.0
        if v != v:  # NaN
            return 0.0
        return max(-lim, min(v, lim))

    def corner_radii(self):
        """[↖, ↗, ↘, ↙] in mm sul piano, già limitati alla metà del lato più corto. Positivo = arrotondato,
        negativo = raccordato verso l'interno (0.20.5), 0 = spigolo vivo."""
        lim = self.max_radius()
        vals = self.radii if self.radii is not None else [self.radius] * 4
        return [self.clamp_radius(v, lim) for v in vals]

    def local_path(self):
        # 0.17.15: i raggi sono in mm veri anche se il rettangolo è stato ridimensionato dopo il disegno (prima erano
        # nelle misure di quando era stato disegnato: il massimo restava quello vecchio e i valori non cambiavano)
        sx, sy = self._scale()
        p = QPainterPath()
        if self.radii is None and self.radius >= 0:  # il caso di sempre: stesso tracciato di prima
            r = max(0.0, min(self.radius, self.max_radius()))
            if r > 0:
                p.addRoundedRect(QRectF(0, 0, self.w, self.h), r / sx, r / sy)
            else:
                p.addRect(QRectF(0, 0, self.w, self.h))
            return p
        tl, tr_, br, bl = self.corner_radii()
        x0, x1 = min(0.0, self.w), max(0.0, self.w)
        y0, y1 = min(0.0, self.h), max(0.0, self.h)  # sul piano Y va verso l'alto: y1 è il lato in alto
        k = self.K

        def corner(a, c, b, r):
            """Dallo spigolo c: a è il punto sul lato che arriva, b quello sul lato che parte (a |r| mm da c)."""
            if r == 0:
                p.lineTo(*c)
                return
            p.lineTo(*a)
            if r > 0:  # arrotondato: l'arco ha il centro dentro la forma
                p.cubicTo(a[0] + k * (c[0] - a[0]), a[1] + k * (c[1] - a[1]),
                          b[0] + k * (c[0] - b[0]), b[1] + k * (c[1] - b[1]), b[0], b[1])
            else:  # 0.20.5, verso l'interno: l'arco ha il centro sullo spigolo e scava la forma
                p.cubicTo(a[0] + k * (b[0] - c[0]), a[1] + k * (b[1] - c[1]),
                          b[0] + k * (a[0] - c[0]), b[1] + k * (a[1] - c[1]), b[0], b[1])

        # in coordinate locali un raggio di r mm è r/sx in orizzontale e r/sy in verticale
        tl_, tr2, br_, bl_ = abs(tl), abs(tr_), abs(br), abs(bl)
        p.moveTo(x0 + bl_ / sx, y0)
        corner((x1 - br_ / sx, y0), (x1, y0), (x1, y0 + br_ / sy), br)
        corner((x1, y1 - tr2 / sy), (x1, y1), (x1 - tr2 / sx, y1), tr_)
        corner((x0 + tl_ / sx, y1), (x0, y1), (x0, y1 - tl_ / sy), tl)
        corner((x0, y0 + bl_ / sy), (x0, y0), (x0 + bl_ / sx, y0), bl)
        p.closeSubpath()
        return p

    def params(self):
        d = {"w": self.w, "h": self.h, "radius": self.radius}
        if self.radii is not None:
            d["radii"] = list(self.radii)
        return d

    def describe(self):
        return tr("Rettangolo")


class EllipseShape(Shape):
    kind = "ellipse"

    def __init__(self, w=10.0, h=10.0, layer=1):
        super().__init__(layer)
        self.w, self.h = float(w), float(h)

    def local_path(self):
        p = QPainterPath()
        p.addEllipse(QRectF(0, 0, self.w, self.h))
        return p

    def params(self):
        return {"w": self.w, "h": self.h}

    def describe(self):
        return tr("Cerchio") if abs(self.w - self.h) < 1e-6 else tr("Ellisse")


class PolygonShape(Shape):
    kind = "polygon"

    def __init__(self, w=10.0, h=10.0, sides=6, star=0.0, layer=1, radius=0.0):
        super().__init__(layer)
        self.w, self.h = float(w), float(h)
        self.sides = int(sides)
        self.star = float(star)  # 0 = poligono; 0..0.95 = rientranza della stella
        self.radius = float(radius)  # 0.18.2: raggio degli angoli in mm veri sul piano (0 = spigoli vivi)

    def _points(self):
        n = max(3, self.sides)
        rx, ry = self.w / 2, self.h / 2
        pts = []
        count = n * 2 if self.star > 0 else n
        for i in range(count):
            a = math.pi / 2 + 2 * math.pi * i / count
            k = (1 - self.star) if (self.star > 0 and i % 2 == 1) else 1.0
            pts.append((rx + rx * k * math.cos(a), ry + ry * k * math.sin(a)))
        return pts

    def max_radius(self):
        """0.18.2: raggio più grande senza che nessun angolo venga limitato (mm sul piano)."""
        from . import nodes

        sx, sy = self._scale()
        return nodes.corner_limit([(x * sx, y * sy) for x, y in self._points()])

    def local_path(self):
        pts = self._points()
        if self.radius > 0:
            from . import nodes

            # gli archi si calcolano in mm veri (forma ridimensionata dopo il disegno) e si riportano in locale
            sx, sy = self._scale()
            sp = nodes.round_corners([(x * sx, y * sy) for x, y in pts], self.radius)
            back = lambda q: None if q is None else (q[0] / sx, q[1] / sy)  # noqa: E731
            for nd in sp.nodes:
                nd.x, nd.y = nd.x / sx, nd.y / sy
                nd.cin, nd.cout = back(nd.cin), back(nd.cout)
            return nodes.to_path([sp])
        p = QPainterPath()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        p.closeSubpath()
        return p

    def params(self):
        d = {"w": self.w, "h": self.h, "sides": self.sides, "star": self.star}
        if self.radius > 0:  # senza raggio il file resta identico a prima
            d["radius"] = self.radius
        return d

    def describe(self):
        return f"Stella {self.sides} punte" if self.star > 0 else f"Poligono {self.sides} lati"


class PathShape(Shape):
    kind = "path"

    def __init__(self, path=None, layer=1):
        super().__init__(layer)
        self.qpath = QPainterPath(path) if path is not None else QPainterPath()

    def local_path(self):
        return QPainterPath(self.qpath)

    def set_path(self, path):
        self.qpath = QPainterPath(path)
        self.invalidate()

    def params(self):
        return {"elements": path_elements(self.qpath)}

    @staticmethod
    def path_from_elements(els):
        p = QPainterPath()
        i = 0
        while i < len(els):
            t, x, y = els[i]
            if t == 0:
                p.moveTo(x, y)
                i += 1
            elif t == 1:
                p.lineTo(x, y)
                i += 1
            elif t == 2 and i + 2 < len(els):
                p.cubicTo(x, y, els[i + 1][1], els[i + 1][2], els[i + 2][1], els[i + 2][2])
                i += 3
            else:
                i += 1
        return p

    def describe(self):
        polys = geom.flatten(self.qpath, 0.1)
        if len(polys) == 1:
            return tr("Tracciato chiuso") if polys[0].closed else tr("Linea")
        return f"Tracciato ({len(polys)} parti)"


class TextShape(Shape):
    kind = "text"

    def __init__(self, text=tr("Testo"), family="Arial", size=10.0, layer=1, **kw):
        super().__init__(layer)
        self.text = text
        self.family = family
        self.size = float(size)
        self.bold = kw.get("bold", False)
        self.italic = kw.get("italic", False)
        self.align = kw.get("align", "left")
        self._letter_spacing = float(kw.get("letter_spacing", 0.0))
        # 0.20.3: la spaziatura delle lettere è stata corretta (niente salto uscendo da 0, allineamento giusto). I testi
        # salvati prima con una spaziatura diversa da zero («lsv» 1 nel file, o assente) restano com'erano; quelli nuovi
        # («lsv» 2) usano la spaziatura corretta. Riportando la spaziatura a 0 un testo vecchio diventa nuovo (a 0 le
        # due sono uguali, quindi senza salti).
        self.spacing_legacy = bool(self._letter_spacing) and int(kw.get("lsv", 2) or 2) < 2
        self.line_spacing = float(kw.get("line_spacing", 1.0))
        self.upper = kw.get("upper", False)
        self.weld = kw.get("weld", False)
        self.arc = float(kw.get("arc", 0.0))  # gradi d'arco: 0 = dritto, + a ponte, - a sorriso
        self.var_offset = int(kw.get("var_offset", 0))  # copia n° (testo variabile)

    @property
    def letter_spacing(self):
        return self._letter_spacing

    @letter_spacing.setter
    def letter_spacing(self, v):
        self._letter_spacing = float(v)
        if not self._letter_spacing:
            self.spacing_legacy = False

    @property
    def single_line(self):
        return textmod.is_single_line(self.family)

    @property
    def variable(self):
        return variables.has_vars(self.text)

    def shown_text(self):
        return variables.expand(self.text, self.var_offset) if self.variable else self.text

    def local_path(self):
        p = textmod.text_path(self.shown_text(), self.family, self.size, self.bold, self.italic, self.align,
                              self.letter_spacing, self.line_spacing, self.upper, self.spacing_legacy)
        if self.weld and not self.single_line:
            polys = geom.union_all(geom.flatten(p, 0.02))
            p = geom.polys_to_path(polys)
        if self.arc:
            p = textmod.bend_path(p, self.arc, self.size * 0.8)
        return p

    def params(self):
        d = {"text": self.text, "family": self.family, "size": self.size, "bold": self.bold,
             "italic": self.italic, "align": self.align, "letter_spacing": self.letter_spacing,
             "line_spacing": self.line_spacing, "upper": self.upper, "weld": self.weld, "arc": self.arc,
             "var_offset": self.var_offset}
        if self.letter_spacing:  # 0.20.3: solo con una spaziatura, i testi senza restano identici nel file
            d["lsv"] = 1 if self.spacing_legacy else 2
        return d

    def describe(self):
        return tr("Testo variabile") if self.variable else tr("Testo")


class TextPathShape(TextShape):
    """Testo che segue una curva qualsiasi (copia della curva al momento della creazione)."""

    kind = "textpath"

    def __init__(self, text=tr("Testo"), family="Arial", size=10.0, layer=1, **kw):
        kw = dict(kw)
        self.curve = kw.pop("curve", [])  # elementi del percorso (formato di PathShape)
        self.start = float(kw.pop("start", 0.5))
        self.offset = float(kw.pop("offset", 0.0))
        self.reverse = bool(kw.pop("reverse", False))
        kw["arc"] = 0.0
        kw.setdefault("align", "center")
        super().__init__(text, family, size, layer, **kw)

    def curve_path(self):
        return PathShape.path_from_elements(self.curve)

    def local_path(self):
        # 0.23.14: il tracciato dipende solo dal testo, dal carattere e dalla curva, non da dove sta la forma. Si
        # tiene l'ultimo calcolato con i dati da cui è nato: spostando, ruotando o ridimensionando la forma non si
        # rimettono le lettere sulla curva a ogni movimento del mouse (dalla 0.23.13 quel conto comprende anche
        # l'allontanamento delle lettere che si toccano ed è più lungo). Qualunque dato cambi, si ricalcola
        key = (self.shown_text(), self.family, self.size, self.bold, self.italic, self.letter_spacing,
               self.line_spacing, self.upper, self.spacing_legacy, self.start, self.align, self.offset, self.reverse,
               bool(self.weld), self.single_line, repr(self.curve))
        memo = getattr(self, "_fit_memo", None)
        if memo is not None and memo[0] == key:
            self.fit_info = dict(memo[2])
            return QPainterPath(memo[1])
        p = textmod.text_path(self.shown_text(), self.family, self.size, self.bold, self.italic, "left",
                              self.letter_spacing, self.line_spacing, self.upper, self.spacing_legacy)
        # 0.23.11: prima si mettono le lettere sulla curva (rigide, una per una), poi si saldano: saldate prima
        # sarebbero un contorno solo e si muoverebbero tutte insieme come una lettera unica
        # 0.23.13: quanto sono state allontanate le lettere per non toccarsi (per la finestra; non si salva)
        self.fit_info = {}
        p = textmod.follow_path(p, self.curve_path(), self.start, self.align, self.offset, self.reverse,
                                info=self.fit_info)
        if self.weld and not self.single_line:
            p = geom.polys_to_path(geom.union_all(geom.flatten(p, 0.02)))
        self._fit_memo = (key, QPainterPath(p), dict(self.fit_info))
        return p

    def params(self):
        d = super().params()
        d.update({"curve": self.curve, "start": self.start, "offset": self.offset, "reverse": self.reverse})
        return d

    def describe(self):
        return tr("Testo su tracciato")


class ImageShape(Shape):
    """Immagine raster. Pixel conservati nel documento (doc.images), qui solo il riferimento."""

    kind = "image"

    def __init__(self, image_id=None, w=50.0, h=50.0, layer=0):
        super().__init__(layer)
        self.image_id = image_id
        self.w, self.h = float(w), float(h)
        self.brightness = 0.0  # -100..100
        self.contrast = 0.0  # -100..100
        self.gamma = 1.0
        self.source_id = None  # «Prepara foto»: immagine originale (image_id è quella preparata)
        self.photo = None  # «Prepara foto»: impostazioni usate (dict), per riaprire la finestra da dove eri
        # 0.20.3: sagoma del ritaglio con una forma (core/photo_clip): pezzi di anelli in mm locali, None = nessuna
        self._clip = None

    @property
    def clip(self):
        return self._clip

    @clip.setter
    def clip(self, value):
        # 0.20.6: la sagoma decide l'ingombro della foto (local_path): cambiandola si rifà il tracciato
        self._clip = value
        self.invalidate()

    def image_ids(self):
        return [i for i in (self.image_id, self.source_id) if i]

    def photo_path(self):
        """Il riquadro intero della foto (mm locali), anche se è ritagliata: dove stanno i pixel."""
        p = QPainterPath()
        p.addRect(QRectF(0, 0, self.w, self.h))
        return p

    def local_path(self):
        """0.20.6: una foto ritagliata con una forma è, per tutto il programma (misure, maniglie, Allinea, aggancio
        del lavoro, nesting), solo la parte ritagliata; i pixel interi restano (photo_path) e «Togli il ritaglio» li
        rimette. Prima l'ingombro era sempre la foto intera (Evoluzione2, 16/11)."""
        if self._clip:
            from . import photo_clip

            p = photo_clip.outline_path(self._clip, self.w, self.h)
            if not p.isEmpty():
                return p
        return self.photo_path()

    def closed(self):
        return True

    def params(self):
        d = {"image_id": self.image_id, "w": self.w, "h": self.h, "brightness": self.brightness,
             "contrast": self.contrast, "gamma": self.gamma}
        if self.source_id:
            d["source_id"] = self.source_id
        if self.photo:
            d["photo"] = dict(self.photo)
        if self.clip:  # 0.20.3: solo se c'è, i progetti senza restano identici
            d["clip"] = [[[list(p) for p in ring] for ring in piece] for piece in self.clip]
        return d

    def describe(self):
        return tr("Immagine")


def bake_mirror(img, w, h, tf):
    """Se la trasformazione di una foto contiene uno specchio, lo sposta nei pixel.

    Sul piano non cambia nulla, ma i pixel restano nel verso in cui la foto si vede: così «Prepara foto»
    (che mostra i pixel) la presenta uguale al piano. -> (immagine, trasformazione), invariate se non serve.
    Lo specchio tolto è quello (verticale o orizzontale) che lascia la trasformazione più vicina a una foto dritta."""
    if img is None or tf.determinant() >= 0:
        return img, tf
    from PIL import Image

    fv = QTransform(1, 0, 0, -1, 0, h) * tf
    fh = QTransform(-1, 0, 0, 1, w, 0) * tf

    def straight(t):
        sx = math.hypot(t.m11(), t.m12()) or 1.0
        sy = math.hypot(t.m21(), t.m22()) or 1.0
        return t.m11() / sx + t.m22() / sy

    if straight(fh) > straight(fv) + 1e-9:
        return img.transpose(Image.FLIP_LEFT_RIGHT), fh
    return img.transpose(Image.FLIP_TOP_BOTTOM), fv


class SpecialShape(Shape):
    """Forma della galleria (freccia, cuore, ingranaggio, scudo…), parametrica."""

    kind = "special"

    def __init__(self, form="arrow", w=20.0, h=20.0, param=None, layer=1):
        super().__init__(layer)
        from . import shapes_lib

        self.form = form if form in shapes_lib.SHAPES else "arrow"
        self.w, self.h = float(w), float(h)
        self.param = float(shapes_lib.default_param(self.form) if param is None else param)
        # 0.20.6: opzioni dell'ingranaggio a evolvente (core/gears). Gli ingranaggi nuovi le hanno ({} = valori
        # predefiniti); None = disegno della versione precedente (denti a trapezio), per i progetti già salvati
        self.opts = {} if self.form == "gear" else None

    def gear_module(self):
        """0.20.6: modulo vero (mm sul piano) dell'ingranaggio: diametro esterno / (denti + 2), sul lato più corto."""
        sx, sy = self._scale()
        return min(self.w * sx, self.h * sy) / (int(round(self.param)) + 2)

    def local_path(self):
        from . import shapes_lib

        if self.form == "gear" and self.opts is not None:
            return self._gear_path()
        return shapes_lib.make(self.form, self.w, self.h, self.param)

    def _gear_path(self):
        """0.20.6: denti veri in mm del piano (foro, gioco e raccordi restano in mm anche se la forma è stata
        ridimensionata con le maniglie), riportati nel riquadro locale w × h."""
        from . import gears

        z = int(round(self.param))
        m = self.gear_module()
        ra = m * (z + 2) / 2.0
        kx, ky = self.w / (2 * ra), self.h / (2 * ra)
        p = QPainterPath()
        for ring in gears.profile(z, m, self.opts):
            p.moveTo(self.w / 2 + ring[0][0] * kx, self.h / 2 + ring[0][1] * ky)
            for x, y in ring[1:]:
                p.lineTo(self.w / 2 + x * kx, self.h / 2 + y * ky)
            p.closeSubpath()
        return p

    def closed(self):
        from . import shapes_lib

        return self.form not in shapes_lib.OPEN_SHAPES

    def params(self):
        d = {"form": self.form, "w": self.w, "h": self.h, "param": self.param}
        if self.opts is not None:  # 0.20.6: solo l'ingranaggio a evolvente; gli altri progetti restano identici
            d["opts"] = dict(self.opts)
        return d

    def describe(self):
        from . import shapes_lib

        return shapes_lib.SHAPES.get(self.form, ("Forma",))[0]


class CodeShape(Shape):
    """Codice QR o a barre, parametrico. I dati possono contenere variabili ({n}, {data}, colonne CSV):
    nelle serie ogni copia ha il suo codice."""

    kind = "code"

    def __init__(self, code="qr", data="https://", w=30.0, h=0.0, ecc="M", quiet=2, invert=False, text=True,
                 layer=1, var_offset=0):
        super().__init__(layer)
        self.code, self.data = code, data
        self.w, self.h = float(w), float(h)
        self.ecc, self.quiet = ecc, int(quiet)
        self.invert, self.text = bool(invert), bool(text)
        self.var_offset = int(var_offset)
        self.error = ""

    @property
    def variable(self):
        return variables.has_vars(self.data)

    def shown_data(self):
        return variables.expand(self.data, self.var_offset) if self.variable else self.data

    def local_path(self):
        from . import codes

        try:
            p = codes.code_path(self.code, self.shown_data(), self.w, self.h or None, self.ecc, self.quiet,
                                self.invert, self.text)
            self.error = ""
            return p
        except codes.CodeError as exc:
            self.error = str(exc)
            p = QPainterPath()  # segnaposto visibile: un riquadro barrato
            side = max(self.w, 5.0)
            hh = side if self.code == "qr" else max(self.h, 8.0)
            p.addRect(0, 0, side, hh)
            p.moveTo(0, 0)
            p.lineTo(side, hh)
            return p

    def closed(self):
        return True

    def params(self):
        return {"code": self.code, "data": self.data, "w": self.w, "h": self.h, "ecc": self.ecc, "quiet": self.quiet,
                "invert": self.invert, "text": self.text, "var_offset": self.var_offset}

    def describe(self):
        from . import codes

        return tr("Codice {0}", codes.KINDS.get(self.code, ("?",))[0])


class GroupShape(Shape):
    kind = "group"

    def __init__(self, children=None, layer=1):
        super().__init__(layer)
        self.children = list(children or [])

    def local_path(self):
        p = QPainterPath()
        for c in self.children:
            p.addPath(c.path())
        return p

    def invalidate(self):
        super().invalidate()

    def leaves(self, tf=None):
        full = self.tf if tf is None else self.tf * tf
        for c in self.children:
            yield from c.leaves(full)

    def params(self):
        return {"children": [c.to_dict() for c in self.children]}

    def describe(self):
        return f"Gruppo ({len(self.children)})"


_KINDS = {c.kind: c for c in (RectShape, EllipseShape, PolygonShape, PathShape, TextShape, ImageShape, GroupShape,
                               SpecialShape, CodeShape, TextPathShape)}


def set_origin(shapes, name):
    """0.20.0: segna su ogni forma importata (e sulle forme dentro i gruppi) il nome del file da cui viene."""
    for s in shapes:
        s.origin = name
        if isinstance(s, GroupShape):
            set_origin(s.children, name)


def origins(shapes):
    """0.20.0: i file di provenienza delle forme (e delle forme nei gruppi), senza doppioni, nell'ordine."""
    out = []
    for s in shapes:
        names = [s.origin] if s.origin else []
        if isinstance(s, GroupShape):
            names += origins(s.children)
        for n in names:
            if n and n not in out:
                out.append(n)
    return out


def shape_from_dict(d, images=None):
    kind = d["kind"]
    p = d.get("p", {})
    if kind == "rect":
        s = RectShape(p.get("w", 10), p.get("h", 10), p.get("radius", 0), radii=p.get("radii"))
    elif kind == "ellipse":
        s = EllipseShape(p.get("w", 10), p.get("h", 10))
    elif kind == "polygon":
        s = PolygonShape(p.get("w", 10), p.get("h", 10), p.get("sides", 6), p.get("star", 0), radius=p.get("radius", 0))
    elif kind == "path":
        s = PathShape(PathShape.path_from_elements(p.get("elements", [])))
    elif kind in ("text", "textpath"):
        q = dict(p)
        q.setdefault("lsv", 1)  # 0.20.3: file di prima (senza il campo) = spaziatura delle lettere di allora
        cls = TextPathShape if kind == "textpath" else TextShape
        s = cls(q.pop("text", ""), q.pop("family", "Arial"), q.pop("size", 10), **q)
    elif kind == "image":
        s = ImageShape(p.get("image_id"), p.get("w", 50), p.get("h", 50))
        s.brightness = p.get("brightness", 0.0)
        s.contrast = p.get("contrast", 0.0)
        s.gamma = p.get("gamma", 1.0)
        s.source_id = p.get("source_id")
        s.photo = p.get("photo")
        if "clip" in p:  # 0.20.3
            from . import photo_clip

            s.clip = photo_clip.sanitize(p.get("clip"))
    elif kind == "group":
        s = GroupShape([shape_from_dict(c, images) for c in p.get("children", [])])
    elif kind == "special":
        s = SpecialShape(p.get("form", "arrow"), p.get("w", 20), p.get("h", 20), p.get("param"))
        from . import gears

        # 0.20.6: senza «opts» il disegno di prima (anche per un ingranaggio salvato fino alla 0.20.5)
        s.opts = gears.clean(p.get("opts")) if (s.form == "gear" and "opts" in p) else None
    elif kind == "code":
        s = CodeShape(**{k: v for k, v in p.items() if k in ("code", "data", "w", "h", "ecc", "quiet", "invert", "text",
                                                               "var_offset")})
    else:
        raise ValueError(tr("tipo di forma sconosciuto: {0}", kind))
    s._load_common(d)
    return s


# ---------------------------------------------------------------------- 0.23.12: un progetto dentro un altro
# Chiesto da Francesco (email del 4/12/2026): importare un .flcut nel progetto aperto, con livelli e parametri.
# Modello del dato
# - forme: quelle del piano di lavoro che il progetto importato aveva aperto, nelle posizioni del file (già sul piano
#   come si vede: le ha girate Document.load); gli altri suoi piani restano fuori e lo si dice;
# - livelli: sono di tutto il progetto di arrivo. Un livello che qui non è usato prende le impostazioni del progetto
#   importato. Uno già usato con le stesse impostazioni resta. Uno già usato con impostazioni diverse: le forme
#   importate vanno sul primo livello libero, con le loro impostazioni (il lavoro importato incide come era stato
#   preparato; se qui c'è già un livello che incide proprio così si usa quello); se non ci sono livelli liberi
#   restano dov'erano con le impostazioni di qui, e lo si dice;
# - foto: entrano con il loro identificativo; se qui ce n'è già una diversa con lo stesso, ne prendono uno nuovo;
# - identificativi delle forme: restano (con le distanze fisse fra loro) se qui non ci sono già; altrimenti tutte le
#   forme importate ne prendono di nuovi, come una copia;
# - variabili dei testi, note, guide, zone vietate, nome e file del progetto: restano quelli del progetto di arrivo.
_SAME_LAYER_SKIP = ("index", "name", "show")  # non cambiano come un livello incide
_FREE_LAYERS = range(1, 30)  # livelli da proporre per le forme spostate (0 è il riempimento di partenza, 30+ attrezzi)


def same_engraving(a, b):
    """Due livelli incidono allo stesso modo? (nome e «visibile» non contano)"""
    da, db = a.to_dict(), b.to_dict()
    return all(da.get(k) == db.get(k) for k in set(da) | set(db) if k not in _SAME_LAYER_SKIP)


def _deep(shapes):
    for s in shapes:
        yield s
        yield from _deep(getattr(s, "children", None) or ())


def import_plan(dst, src):
    """Prepara l'importazione delle forme di `src` (piano aperto) in `dst` senza toccare `dst`.
    -> dict: shapes (pronte, con livelli e identificativi già sistemati), layers {indice: CutSettings da mettere in
    dst}, images {id: immagine da aggiungere}, moved [(indice di prima, indice nuovo)], kept [indici rimasti con le
    impostazioni di dst pur essendo diverse], plates (quanti piani aveva src), plate_name."""
    from dataclasses import replace

    shapes = list(src.shapes)
    leaves = [leaf for s in shapes for leaf, _ in s.leaves()]
    used_here = dst.used_layer_indices()
    wanted = sorted({leaf.layer for leaf in leaves})
    layers, remap, moved, kept = {}, {}, [], []
    taken = set(used_here) | set(wanted)
    for idx in wanted:
        cs_src = src.layers.get(idx) or default_layer(idx)
        if idx not in used_here:
            layers[idx] = replace(cs_src, index=idx)
            continue
        cs_here = dst.layers.get(idx) or default_layer(idx)
        if same_engraving(cs_src, cs_here):
            continue
        if idx >= 30:
            kept.append(idx)
            continue
        # un livello di qui (o appena deciso) che incide proprio così: si usa quello, senza moltiplicare i livelli
        # (lo stesso progetto importato due volte finisce sugli stessi livelli)
        twin = next((k for k in sorted(used_here | set(layers)) if 0 < k < 30 and k != idx and same_engraving(
            cs_src, layers.get(k) or dst.layers.get(k) or default_layer(k))), None)
        if twin is not None:
            remap[idx] = twin
            moved.append((idx, twin))
            continue
        free = next((k for k in _FREE_LAYERS if k not in taken), None)
        if free is None:
            kept.append(idx)
            continue
        taken.add(free)
        remap[idx] = free
        moved.append((idx, free))
        layers[free] = replace(cs_src, index=free, name=cs_src.name or "")
    if remap:
        for s in _deep(shapes):
            if getattr(s, "layer", None) in remap:
                s.layer = remap[s.layer]
                s.invalidate()
    images = {}
    for leaf in leaves:
        if not isinstance(leaf, ImageShape):
            continue
        iid, img = leaf.image_id, src.images.get(leaf.image_id)
        if img is None:
            continue
        other = dst.images.get(iid)
        if other is not None and other is not img and not _same_image(other, img):
            new = next((k for k, v in images.items() if v is img), None) or uuid.uuid4().hex[:12]
            leaf.image_id = new
            iid = new
        images[iid] = img
    ids_here = {s.id for s in _deep(dst.all_shapes())}
    if any(s.id in ids_here for s in _deep(shapes)):
        for s in shapes:
            renew_ids(s)
    return {"shapes": shapes, "layers": layers, "images": images, "moved": moved, "kept": kept,
            "plates": len(src.plates), "plate_name": src.plate_name(src.current)}


def _same_image(a, b):
    try:
        return a.size == b.size and a.mode == b.mode and a.tobytes() == b.tobytes()
    except Exception:  # noqa: BLE001
        return False


def renew_ids(shape):
    """Id nuovi alla forma e a tutto quello che contiene, gruppi dentro i gruppi compresi: una copia non deve mai
    avere lo stesso id dell'originale (separando i gruppi due forme diverse avrebbero lo stesso id)."""
    shape.id = uuid.uuid4().hex[:12]
    shape.ties = []  # 0.23.0: una copia non eredita le distanze fisse (sono dell'originale)
    for ch in getattr(shape, "children", None) or ():
        renew_ids(ch)
    return shape


# ======================================================================= documento
# ---------------------------------------------------------------- piano ruotato: la porta del file (0.19.3)
# Decisione di Ale (13/11): il disegno è legato al piatto. Il file del progetto resta sempre nelle coordinate della
# macchina (il «telaio»: X da sinistra, Y dal davanti); se nel profilo il piano è mostrato ruotato, è il programma
# che lo gira quando apre e lo rigira quando salva. Così un altro FreeLaserCut con il piano non ruotato (o una
# versione precedente) vede lo stesso progetto com'era, e aprire e salvare senza toccare niente non cambia il file.
_DOOR = None  # il profilo della macchina in uso (lo imposta la finestra principale); None = piano non ruotato


def set_door(profile):
    global _DOOR
    _DOOR = profile


def plane_transforms(profile):
    """(telaio → piano, piano → telaio) come QTransform, oppure (None, None) se il piano non è ruotato.
    Sono rotazioni vere (determinante +1): niente specchi."""
    rot = getattr(profile, "rot", None)
    k = rot() if callable(rot) else 0
    if not k:
        return None, None
    w, h = float(profile.bed_x), float(profile.bed_y)
    if k == 1:  # u = w − y, v = x
        to_plane = QTransform(0.0, 1.0, -1.0, 0.0, w, 0.0)
    elif k == 2:  # u = w − x, v = h − y
        to_plane = QTransform(-1.0, 0.0, 0.0, -1.0, w, h)
    else:  # u = y, v = h − x
        to_plane = QTransform(0.0, -1.0, 1.0, 0.0, 0.0, h)
    to_frame, ok = to_plane.inverted()
    return (to_plane, to_frame) if ok else (None, None)


def _clean(values):
    """Niente «-0.0» nel file (nasce moltiplicando per le rotazioni): è 0."""
    return [v + 0.0 for v in values]


def _to_file(shape, to_frame):
    """Dizionario di una forma di primo livello per il file, con la posizione nelle coordinate della macchina.
    Una forma non toccata da quando è stata aperta ci torna con gli stessi numeri che aveva nel file."""
    d = shape.to_dict()
    if to_frame is None:
        return d
    ties.map_dict_tree(d, to_frame)  # 0.23.0: le distanze fisse girano con il piano
    now = geom.transform_to_list(shape.tf)
    kept = getattr(shape, "_door_tf", None)
    if kept is not None and kept[0] == now:
        d["tf"] = list(kept[1])
    else:
        d["tf"] = _clean(geom.transform_to_list(shape.tf * to_frame))
    return d


def _from_file(shapes, to_plane):
    """Forme appena lette dal file (coordinate della macchina) → sul piano come si vede."""
    if to_plane is None:
        return
    for s in shapes:
        in_file = geom.transform_to_list(s.tf)
        s.set_transform(s.tf * to_plane)
        ties.map_shape_tree(s, to_plane)
        s._door_tf = (geom.transform_to_list(s.tf), in_file)


def _map_guides(guides, tf):
    from . import guides as gd

    return gd.transform(guides, lambda x, y: (lambda q: (q.x(), q.y()))(tf.map(QPointF(x, y))))


class Plate:
    """Un piano di lavoro del progetto: le sue forme. Macchina, piano e livelli (impostazioni di taglio) sono in
    comune a tutti i piani; ogni piano è un lavoro a sé (si incide il piano attivo)."""

    def __init__(self, shapes=None, name=""):
        self.shapes = list(shapes or [])
        self.name = name  # vuoto = nome predefinito («Piano 2»)
        self.uid = uuid.uuid4().hex[:12]


class Document:
    def __init__(self):
        self.plates = [Plate()]
        self.current = 0  # piano attivo: quello che si vede, si modifica e si incide
        self.layers = {}  # indice colore -> CutSettings
        self.images = {}  # id -> PIL.Image (modalità L o RGBA)
        self.name = tr("Senza titolo")
        # 0.20.1: il nome viene da un file importato (progetto mai salvato): segue i file che restano sul piano
        # (segnalazione di Evoluzione2, 15/11: tolte le forme di «Pippo», il progetto si chiamava ancora «Pippo»).
        # Non si salva nel file: un progetto salvato o aperto ha il nome del suo file.
        self.name_auto = False
        self.import_order = []  # 0.20.1: i file importati, nell'ordine (nomi come in Shape.origin)
        self.path = None
        self.notes = ""  # 0.23.5: note del progetto (testo libero, mai inciso; ui/notes_tab.py)
        self.preventivo = {}  # 0.23.16: costi e preventivo del lavoro (costi.py), solo se cambiato
        self.guides = []  # 0.20.9: guide del piano [("h", y) | ("v", x)] in mm sul piano come si vede (core/guides.py)
        # 0.23.9: zone vietate alla testa solo per questo progetto (core/zona.py: nel telaio della macchina, come nel
        # file; il piano ruotato non le sposta)
        self.zones = []
        self.zones_machine = ""  # 0.23.10: nome della macchina con cui sono state fatte le zone del progetto

    # ---- piani di lavoro
    @property
    def shapes(self):
        """Le forme del piano attivo (tutto il programma lavora su queste)."""
        return self.plates[self.current].shapes

    @shapes.setter
    def shapes(self, value):
        self.plates[self.current].shapes = list(value)

    @property
    def plate(self):
        return self.plates[self.current]

    def plate_name(self, i):
        return self.plates[i].name or tr("Piano {0}", i + 1)

    def plate_index(self, uid):
        return next((i for i, p in enumerate(self.plates) if p.uid == uid), None)

    def move_plate(self, i, j):
        """0.25.0 (Ale): il piano i va al posto j, gli altri si stringono. Il piano attivo resta quello che era. I nomi
        automatici («Piano 2») dipendono dal posto: quelli che cambierebbero diventano nomi veri, così il piano porta con
        sé il suo nome. L'ordine è quello delle linguette, della vista d'insieme e del file (le versioni vecchie aprono il
        primo piano). -> True se è cambiato qualcosa."""
        n = len(self.plates)
        if not (0 <= i < n and 0 <= j < n) or i == j:
            return False
        for k in range(min(i, j), max(i, j) + 1):
            self.plates[k].name = self.plate_name(k)
        attivo = self.plates[self.current].uid
        self.plates.insert(j, self.plates.pop(i))
        self.current = self.plate_index(attivo)
        return True

    def order_plates(self, uids, names=None, da=None):
        """0.25.0 (annulla e ripeti): rimette l'ordine e i nomi dati; i piani nati dopo restano in fondo, quelli eliminati
        si saltano. `da`: i nomi lasciati dallo spostamento; un piano rinominato dopo a mano tiene il suo nome."""
        attivo = self.plates[self.current].uid
        posto = {u: k for k, u in enumerate(uids)}
        self.plates.sort(key=lambda p: posto.get(p.uid, len(posto)))
        for p in self.plates:
            if names and p.uid in names and (da is None or p.name == da.get(p.uid)):
                p.name = names[p.uid]
        self.current = self.plate_index(attivo)

    def add_plate(self, name=""):
        if not name:
            usati = {self.plate_name(k) for k in range(len(self.plates))}
            k = len(self.plates) + 1
            if tr("Piano {0}", k) in usati:  # 0.25.0: dopo uno spostamento quel numero può essere già di un altro piano
                while tr("Piano {0}", k) in usati:
                    k += 1
                name = tr("Piano {0}", k)
        self.plates.append(Plate(name=name))
        return len(self.plates) - 1

    def remove_plate(self, i):
        """Toglie il piano i (con le sue forme). Il primo piano rimasto prende il posto di quello attivo se serve."""
        if len(self.plates) < 2 or not 0 <= i < len(self.plates):
            return False
        prima = {p.uid: self.plate_name(k) for k, p in enumerate(self.plates)}
        del self.plates[i]
        dati = {p.name for p in self.plates if p.name}
        for k, p in enumerate(self.plates):  # 0.25.0: il nuovo nome automatico è già di un altro piano: resta quello di prima
            if not p.name and self.plate_name(k) in dati:
                p.name = prima[p.uid]
        if self.current > i or self.current >= len(self.plates):
            self.current = max(0, self.current - 1)
        return True

    def all_shapes(self):
        return [s for p in self.plates for s in p.shapes]

    def other_shapes(self):
        """Le forme degli altri piani (si vedono in grigio come riferimento)."""
        return [s for i, p in enumerate(self.plates) if i != self.current for s in p.shapes]

    def used_layer_indices(self):
        """Livelli usati in qualsiasi piano (i livelli sono in comune: un livello «libero» non deve esserlo solo
        nel piano attivo)."""
        return {leaf.layer for s in self.all_shapes() for leaf, _ in s.leaves()}

    # ---- livelli
    def layer(self, index):
        if index not in self.layers:
            # 0.23.4: un livello nuovo parte dalle impostazioni scelte per i progetti nuovi, se ci sono
            self.layers[index] = default_layer(index, user=True)
        return self.layers[index]

    def used_layers(self):
        used = sorted({leaf.layer for s in self.shapes if not s.hidden for leaf, _ in s.leaves()})
        for i in used:
            self.layer(i)
        return [self.layers[i] for i in sorted(used, key=lambda i: (self.layers[i].priority, i))]

    # ---- foto e disegni su livelli separati
    def keep_photos_apart(self, batch, tool_layer=30):
        """Foto e disegni (testi, forme) non possono stare sullo stesso livello: un livello in modalità Immagine
        incide solo le foto, gli altri solo i disegni, e il resto verrebbe saltato (un portachiavi con foto e
        scritta usciva con una sola delle due). Le forme di `batch` (appena aggiunte o spostate) che finirebbero
        insieme all'altro tipo vengono messe su un livello adatto. Chi resta: sul livello in modalità Immagine le
        foto, sugli altri i disegni. -> [(foglia, livello di prima, livello nuovo)]."""
        ids = {id(leaf) for s in batch for leaf, _ in s.leaves()}
        others = [leaf for s in self.all_shapes() for leaf, _ in s.leaves() if id(leaf) not in ids]
        mine = [leaf for s in batch for leaf, _ in s.leaves()]
        used = {leaf.layer for leaf in others} | {leaf.layer for leaf in mine}

        def kinds(index):
            imgs = any(isinstance(l, ImageShape) and l.layer == index for l in others)
            vecs = any(not isinstance(l, ImageShape) and l.layer == index for l in others)
            return imgs, vecs

        def free():
            for i in range(tool_layer):
                if i not in used:
                    used.add(i)
                    return i
            return None

        def new_layer():
            """Sempre un livello libero, con le impostazioni predefinite: mai uno già usato (potrebbe essere un
            taglio a piena potenza, o un livello che non esce), così niente viene inciso con impostazioni altrui."""
            i = free()
            if i is not None:
                self.layers[i] = default_layer(i)
            return i

        moved = []
        for index in sorted({leaf.layer for leaf in mine}):
            if index == tool_layer:
                continue
            imgs = [l for l in mine if l.layer == index and isinstance(l, ImageShape)]
            vecs = [l for l in mine if l.layer == index and not isinstance(l, ImageShape)]
            o_img, o_vec = kinds(index)
            cs = self.layer(index)
            if imgs and not vecs and not o_vec:
                cs.mode = "image"  # solo foto: il livello diventa (o resta) Immagine
                continue
            if vecs and not imgs and not o_img:
                if cs.mode == "image":  # livello Immagine rimasto senza foto: torna come gli altri
                    cs.mode = default_layer(index).mode if default_layer(index).mode != "image" else "line"
                continue
            # sul livello Immagine restano le foto (i disegni vanno su un livello nuovo); sugli altri i disegni
            group = vecs if cs.mode == "image" else imgs
            if not group:
                continue
            target = new_layer()
            if target is None:
                continue  # nessun livello libero: resta com'è (l'avviso del lavoro lo dirà)
            for leaf in group:
                leaf.layer = target
                leaf.invalidate()
                moved.append((leaf, index, target))
            if group is imgs:
                self.layer(target).mode = "image"
        for s in batch:  # il gruppo prende il livello del primo figlio, come quando si crea
            if isinstance(s, GroupShape) and s.children:
                s.layer = s.children[0].layer
        return moved

    # ---- forme
    def add(self, shape):
        self.shapes.append(shape)
        self.layer(shape.layer)
        return shape

    def remove(self, shapes):
        ids = {s.id for s in shapes}
        self.shapes = [s for s in self.shapes if s.id not in ids]

    def find(self, sid):
        for s in self.shapes:
            if s.id == sid:
                return s
        return None

    def bounds(self, shapes=None):
        shapes = self.shapes if shapes is None else shapes
        return geom.rect_union(s.bounds() for s in shapes)  # 0.20.2: anche linee piatte e punti

    # ---- istantanee (annulla/ripeti)
    def snapshot(self):
        """Forme del piano attivo e livelli (che sono di tutti i piani)."""
        return {"shapes": [s.to_dict() for s in self.shapes],
                "layers": {str(k): v.to_dict() for k, v in self.layers.items()},
                "plate": self.plate.uid}

    def _plate_of(self, snap):
        i = self.plate_index(snap.get("plate"))
        return self.plates[self.current if i is None else i]

    def restore(self, snap):
        self._plate_of(snap).shapes = [shape_from_dict(d, self.images) for d in snap["shapes"]]
        self.layers = {int(k): CutSettings.from_dict(v) for k, v in snap["layers"].items()}

    def restore_step(self, target, other, skip=()):
        """Annulla/ripeti un passo: target è lo stato da rimettere, other quello da cui si parte. Le forme del suo
        piano tornano come in target; dei livelli cambiano solo quelli che il passo aveva cambiato (un livello
        modificato dopo, lavorando su un altro piano, resta com'è; quelli in skip non si toccano). -> livelli
        lasciati com'erano. Un passo «sposta sull'altro piano» toglie o
        rimette le forme anche nel piano di arrivo."""
        self._plate_of(target).shapes = [shape_from_dict(d, self.images) for d in target["shapes"]]
        lt, lo = target["layers"], other["layers"]
        for snap, put in ((other, False), (target, True)):
            mv = snap.get("moved")
            if not mv:
                continue
            ids = {d["id"] for d in mv["shapes"]}
            i = self.plate_index(mv["plate"])
            if i is not None:
                dest = self.plates[i]
                pos = {s.id: k for k, s in enumerate(dest.shapes) if s.id in ids}
                if not put and pos:
                    mv["_pos"] = pos  # dove stavano: ripetendo tornano lì (conta l'ordine di disegno e di taglio)
                    # e come erano diventate là (spostate, ruotate…): ripetendo tornano così
                    mv["_cur"] = [s.to_dict() for s in dest.shapes if s.id in ids]
                dest.shapes = [s for s in dest.shapes if s.id not in ids]
            else:  # piano di arrivo eliminato nel frattempo: le forme restano sul piano di partenza, non si perdono
                dest = self._plate_of(target)
            if put:
                here = {s.id for s in dest.shapes}
                src = mv.get("_cur") if i is not None and mv.get("_cur") else mv["shapes"]
                new = [shape_from_dict(d, self.images) for d in src if d["id"] not in here]
                where = mv.get("_pos", {}) if i is not None else {}
                for sh in sorted(new, key=lambda sh: where.get(sh.id, 1 << 30)):
                    dest.shapes.insert(min(where.get(sh.id, len(dest.shapes)), len(dest.shapes)), sh)
        used = None
        kept = set()
        for k in set(lt) | set(lo):
            if lt.get(k) == lo.get(k):
                continue
            now = self.layers.get(int(k))
            if k in skip or (now.to_dict() if now is not None else None) != lo.get(k):
                kept.add(k)  # cambiato dopo, lavorando su un altro piano: vale l'ultima modifica
                continue
            if k in lt:
                self.layers[int(k)] = CutSettings.from_dict(lt[k])
            else:  # livello nato con il passo: si toglie solo se nessun piano lo usa (i livelli sono di tutti)
                used = self.used_layer_indices() if used is None else used
                if int(k) not in used:
                    self.layers.pop(int(k), None)
        # mai la stessa forma su due piani: se una forma ripresa dalla cronologia vive già su un altro piano (vi è
        # stata spostata e il piano di passaggio è stato eliminato), vale quella dell'altro piano
        here = self._plate_of(target)
        elsewhere = set()
        for p in self.plates:
            if p is not here:
                elsewhere.update(leaf.id for sh in p.shapes for leaf, _ in sh.leaves())
                elsewhere.update(sh.id for sh in p.shapes)
        if elsewhere:
            here.shapes = [sh for sh in here.shapes
                           if sh.id not in elsewhere and not any(leaf.id in elsewhere for leaf, _ in sh.leaves())]
        for p in self.plates:  # ogni livello usato ha le sue impostazioni (anche se un altro piano lo aveva tolto)
            for sh in p.shapes:
                for leaf, _ in sh.leaves():
                    if leaf.layer not in self.layers:
                        d = lt.get(str(leaf.layer))
                        self.layers[leaf.layer] = CutSettings.from_dict(d) if d else default_layer(leaf.layer)
        return kept

    def replane(self, tf):
        """Applica la stessa trasformazione del piano a tutte le forme di tutti i piani di lavoro (0.19.3: il piano
        mostrato cambia orientamento e il disegno resta dov'è sulla macchina)."""
        for s in self.all_shapes():
            s.apply(tf)
            ties.map_shape_tree(s, tf)  # 0.23.0
        if self.guides:  # 0.20.9: anche le guide restano dove sono sulla macchina
            self.guides = _map_guides(self.guides, tf)

    def from_frame(self, shapes=None, door=None):
        """Forme lette da un file nelle coordinate della macchina (progetti .lbrn2) → sul piano come si vede."""
        to_plane, _ = plane_transforms(_DOOR if door is None else door)
        _from_file(self.all_shapes() if shapes is None else shapes, to_plane)
        if shapes is None and to_plane is not None and self.guides:
            self.guides = _map_guides(self.guides, to_plane)

    # ---- file
    def save(self, path):
        # "shapes" è il primo piano: le versioni precedenti di FreeLaserCut aprono quello; gli altri piani sono in
        # "plates" (il primo lì ha solo il nome)
        _, to_frame = plane_transforms(_DOOR)  # 0.19.3: nel file le posizioni sono quelle della macchina
        meta = {"format": "freelasercut", "version": FORMAT_VERSION, "name": self.name,
                "shapes": [_to_file(s, to_frame) for s in self.plates[0].shapes],
                "layers": {str(k): v.to_dict() for k, v in self.layers.items()},
                "variables": variables.to_dict()}
        if len(self.plates) > 1 or self.plates[0].name:
            meta["plates"] = [{"name": p.name, **({"shapes": [_to_file(s, to_frame) for s in p.shapes]} if i else {})}
                              for i, p in enumerate(self.plates)]
            meta["current"] = self.current
        if self.guides:  # 0.20.9: solo se ci sono (i file senza guide restano come prima)
            gl = _map_guides(self.guides, to_frame) if to_frame is not None else self.guides
            meta["guides"] = [[k, p] for k, p in gl]
        if getattr(self, "zones", None):  # 0.23.9: solo se ci sono
            from . import zona

            meta["zones"] = zona.pulisci(self.zones)
            if getattr(self, "zones_machine", ""):  # 0.23.10: con quale macchina sono state fatte
                meta["zones_machine"] = str(self.zones_machine)[:120]
        notes = getattr(self, "notes", "") or ""
        if notes.strip():  # 0.23.5: solo se c'è (le versioni precedenti ignorano la chiave)
            meta["notes"] = notes[:NOTES_MAX]
        prev = getattr(self, "preventivo", None)
        if prev:  # 0.23.16: solo se diverso da quello di serie (le versioni precedenti ignorano la chiave)
            from .. import costi

            if not costi.preventivo_vuoto(prev):
                meta["preventivo"] = costi.pulisci_preventivo(prev)
        # 0.23.7: prima tutto il progetto in un file provvisorio accanto a quello vero, poi lo scambio (safe_write).
        # Prima il file vero veniva aperto in scrittura, quindi svuotato, e riempito dopo: un errore a metà (disco pieno,
        # chiavetta tolta, un valore che non si può scrivere, il PC che si spegne) lasciava sul disco un progetto vuoto
        # o senza foto al posto di quello buono. Vale anche per il salvataggio automatico.
        from .. import safe_write

        text = json.dumps(meta, indent=1)
        used = {i for s in self.all_shapes() for leaf, _ in s.leaves() if isinstance(leaf, ImageShape)
                for i in leaf.image_ids()}

        def write(target):
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("project.json", text)
                for iid in used:
                    img = self.images.get(iid)
                    if img is None:
                        continue
                    buf = io.BytesIO()
                    img.save(buf, "PNG")
                    z.writestr(f"images/{iid}.png", buf.getvalue())

        tmp = safe_write.temp_path(path)
        if not safe_write.can_create(tmp):
            write(path)  # cartella dove non si possono aggiungere file: direttamente, come si è sempre fatto
        else:
            try:
                write(tmp)
                safe_write.swap_in(tmp, path)
            except BaseException:
                safe_write.discard(tmp)
                raise
        self.path = path

    @classmethod
    def load(cls, path, keep_variables=False):
        """keep_variables (0.23.12): il file si legge per prenderne le forme (Importa un progetto dentro un altro):
        le variabili dei testi sono del programma, non del documento, e devono restare quelle del progetto aperto."""
        from PIL import Image

        doc = cls()
        with zipfile.ZipFile(path) as z:
            meta = json.loads(z.read("project.json"))
            for name in z.namelist():
                if name.startswith("images/") and name.endswith(".png"):
                    iid = name[7:-4]
                    doc.images[iid] = Image.open(io.BytesIO(z.read(name))).copy()
        doc.name = meta.get("name", "Progetto")
        if not keep_variables:
            variables.from_dict(meta.get("variables"))
        doc.restore({"shapes": meta.get("shapes", []), "layers": meta.get("layers", {})})
        plates = meta.get("plates")
        if isinstance(plates, list) and plates:
            doc.plates[0].name = str(plates[0].get("name") or "")
            for p in plates[1:]:
                doc.plates.append(Plate([shape_from_dict(d, doc.images) for d in p.get("shapes", [])],
                                        str(p.get("name") or "")))
            cur = meta.get("current", 0)
            doc.current = cur if isinstance(cur, int) and 0 <= cur < len(doc.plates) else 0
        from . import guides as gd

        doc.guides = gd.clean(meta.get("guides") if isinstance(meta.get("guides"), list) else [])
        notes = meta.get("notes")
        doc.notes = notes[:NOTES_MAX] if isinstance(notes, str) else ""
        from .. import costi

        prev = meta.get("preventivo")
        doc.preventivo = costi.pulisci_preventivo(prev) if isinstance(prev, dict) else {}
        from . import zona

        doc.zones = zona.pulisci(meta.get("zones") if isinstance(meta.get("zones"), list) else [])
        zm = meta.get("zones_machine")
        doc.zones_machine = zm[:120] if isinstance(zm, str) else ""
        doc.from_frame()  # 0.19.3: il file è nelle coordinate della macchina; con il piano ruotato si gira qui
        doc.path = path
        return doc
