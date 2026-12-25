# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.24.0: Test del kerf, i conti e il lavoro (nessuna finestra).

Basta un quadrato. Tagliando un quadrato di lato L il laser toglie una striscia larga K a cavallo della linea: il pezzo
che cade misura P = L − K, il foro che resta nella lastra F = L + K. Quindi
    K = (F − P) / 2      e      (F + P) / 2 = L:
la differenza dal lato chiesto non è kerf, è la scala della macchina (passi per mm), e si dice a parte.
K è la larghezza totale del taglio in mm, lo stesso numero della casella «Compensazione kerf» del livello.
"""
import copy
import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainterPath, QTransform

LATO_MIN = 20.0  # mm
KERF_MAX = 1.0  # mm: oltre non è un taglio laser, è una misura sbagliata
SCALA_MAX = 0.005  # 0,5 %
CALIBRO = 0.05  # mm: quanto può sbagliare una misura con il calibro
SMUSSO_X, SMUSSO_Y = 0.30, 0.15  # lo smusso è più lungo lungo X: così si sa sempre qual è X, anche a pezzo girato


def lato(spessore):
    """Lato del quadrato: almeno 20 mm, 5 volte lo spessore sui materiali grossi (il pezzo deve cadere). Numero intero."""
    try:
        t = float(spessore)
    except (TypeError, ValueError):
        t = 0.0
    return float(math.ceil(max(LATO_MIN, 5.0 * t if math.isfinite(t) and t > 0 else 0.0)))


def contorno(x, y, L):
    """Il quadrato con un angolo smussato (in alto a destra), angolo in basso a sinistra in (x, y)."""
    p = QPainterPath(QPointF(x, y))
    for px, py in ((x + L, y), (x + L, y + L * (1 - SMUSSO_Y)), (x + L * (1 - SMUSSO_X), y + L), (x, y + L)):
        p.lineTo(QPointF(px, py))
    p.closeSubpath()
    return p


@dataclass
class Misura:
    kerf: float = 0.0
    kerf_x: float = 0.0
    kerf_y: float = 0.0
    scala_x: float = 0.0  # 0,002 = la macchina fa i pezzi dello 0,2 % più grandi
    scala_y: float = 0.0
    incertezza: float = CALIBRO
    ovale: bool = False  # X e Y diversi più di quanto possa sbagliare il calibro
    errori: list = field(default_factory=list)  # parole fisse: chi mostra il testo lo traduce

    @property
    def ok(self):
        return not self.errori


def calcola(L, px, py, fx, fy, calibro=CALIBRO):
    """Lato chiesto, pezzo (X, Y) e foro (X, Y) in mm -> Misura. Con qualunque dubbio ci sono `errori` e il valore non
    va usato: «manca», «pezzo_foro» (pezzo più grande del foro), «troppo» (oltre 1 mm), «scala» (lato lontano da L)."""
    m = Misura(incertezza=float(calibro))
    try:
        v = [float(x) for x in (L, px, py, fx, fy)]
    except (TypeError, ValueError):
        m.errori.append("manca")
        return m
    if not all(math.isfinite(x) and x > 0 for x in v):
        m.errori.append("manca")
        return m
    L, px, py, fx, fy = v
    m.kerf_x, m.kerf_y = (fx - px) / 2.0, (fy - py) / 2.0
    m.kerf = (m.kerf_x + m.kerf_y) / 2.0
    m.scala_x, m.scala_y = (fx + px) / 2.0 / L - 1.0, (fy + py) / 2.0 / L - 1.0
    m.ovale = abs(m.kerf_x - m.kerf_y) > 2.0 * m.incertezza + 1e-9
    if m.kerf_x <= 0 or m.kerf_y <= 0:
        m.errori.append("pezzo_foro")
    if max(m.kerf_x, m.kerf_y) > KERF_MAX:
        m.errori.append("troppo")
    if max(abs(m.scala_x), abs(m.scala_y)) > SCALA_MAX + 1e-9:
        m.errori.append("scala")
    return m


def livelli(doc):
    """I livelli su cui si può fare il test: quelli in Linea, prima quelli usati nel disegno."""
    from .gcode import TOOL_LAYER

    usati = {cs.index for cs in doc.used_layers()}
    out = [cs for i, cs in sorted(doc.layers.items()) if cs.mode == "line" and i < TOOL_LAYER]
    return sorted(out, key=lambda c: (c.index not in usati, c.index))


def documento(doc, indice, x, y, L):
    """Un progetto nuovo con il solo quadrato sul livello scelto. Il livello è una copia: stessi valori (velocità,
    potenza, passate, aria), ma senza compensazione, ponticelli e tratteggio, che falserebbero la misura o terrebbero
    attaccato il pezzo. Il progetto aperto non viene toccato."""
    from .document import Document, PathShape

    cs = copy.deepcopy(doc.layer(indice))
    cs.kerf, cs.tabs, cs.perforate, cs.output = 0.0, False, False, True
    d = Document()
    d.layers[indice] = cs
    s = PathShape(contorno(0.0, 0.0, L), layer=indice)
    s.set_transform(QTransform.fromTranslate(x, y))
    d.shapes.append(s)
    return d


def lavoro(doc, indice, profile, opts, x, y, L):
    """Il lavoro del test, preparato come tutti gli altri (gcode.generate). Sempre in coordinate del piano."""
    from . import gcode

    o = copy.copy(opts)
    o.start_from, o.only_ids, o.rotary, o.name = "absolute", None, None, "test-kerf"
    return gcode.generate(documento(doc, indice, x, y, L), profile, o)
