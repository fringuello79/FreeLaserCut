# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Zona riempita dei livelli Riempimento, nell'anteprima del piano e nelle miniature dei piani di lavoro (0.18.1).

Prima ogni forma si colorava da sola: un quadrato con il suo offset (due forme sullo stesso livello) mostrava
l'interno più scuro, come se lì si incidesse di più, mentre il laser incide solo la fascia fra i due contorni
(segnalazione di Stefano). Qui la zona si calcola come la calcola il G-code (core/gcode.py), per livello e non per
forma:
- Riempimento «tutto insieme» o «automatico»: tutti i contorni del livello insieme, regola pari-dispari;
- Riempimento «forma per forma»: ogni forma esterna con i suoi fori (gcode._fill_clusters), ciascuna pari-dispari:
  dove due gruppi si sovrappongono il laser passa due volte e il colore si somma, come nella realtà;
- Offset fill: contorni orientati come per Clipper (esterni pieni, fori vuoti), regola non-zero.
Le linee aperte non si riempiono (il G-code le ignora). Nel Riempimento «automatico» il programma sceglie al
momento del lavoro la strada più rapida: le due danno la stessa zona tranne quando forme diverse si sovrappongono
in parte; in quel caso l'anteprima mostra «tutto insieme».
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainterPath

from ..core import geom, gcode
from ..core.document import ImageShape

FILL_MODES = ("fill", "offset_fill")


def _poly_path(polys, rule):
    p = QPainterPath()
    p.setFillRule(rule)
    for poly in polys:
        if not poly.closed or len(poly.pts) < 3:
            continue
        p.moveTo(*poly.pts[0])
        for x, y in poly.pts[1:]:
            p.lineTo(x, y)
        p.closeSubpath()
    return p


def _closed_only(path):
    """Solo i sottopercorsi chiusi (le linee aperte il G-code non le riempie)."""
    polys = [p for p in geom.flatten(path, geom.FLATTEN_TOL) if p.closed]
    return polys


def regions(entries, layers):
    """entries: [(foglia, percorso già nel piano)] in ordine di disegno; layers: doc.layers.
    Ritorna [(indice del livello, QPainterPath)] da colorare (un percorso per livello, o per gruppo con
    «forma per forma»)."""
    by_layer = {}
    for leaf, mapped in entries:
        if leaf.hidden or isinstance(leaf, ImageShape) or leaf.layer >= 30:
            continue
        cs = layers.get(leaf.layer)
        if cs is None or not cs.show or cs.mode not in FILL_MODES:
            continue
        by_layer.setdefault(leaf.layer, []).append(mapped)
    out = []
    for idx, paths in by_layer.items():
        cs = layers[idx]
        if cs.mode == "offset_fill":
            polys = [p for m in paths for p in _closed_only(m)]
            out.append((idx, _poly_path(gcode._orient(polys), Qt.WindingFill)))
        elif cs.fill_grouping == "each":
            polys = [p for m in paths for p in _closed_only(m)]
            for cluster in gcode._fill_clusters(polys, "each"):
                out.append((idx, _poly_path(cluster, Qt.OddEvenFill)))
        else:  # «tutto insieme» o «automatico»
            if any(_has_open(m) for m in paths):
                out.append((idx, _poly_path([p for m in paths for p in _closed_only(m)], Qt.OddEvenFill)))
                continue
            p = QPainterPath()
            p.setFillRule(Qt.OddEvenFill)
            for m in paths:
                p.addPath(m)
            p.setFillRule(Qt.OddEvenFill)  # addPath può riportare la regola del percorso aggiunto
            out.append((idx, p))
    return out


def tones(entries, layers):
    """0.20.7: livelli Riempimento con «Potenza dal grigio delle forme»: la parte che si vede di ogni forma con il suo
    grigio, come la incide il G-code (gcode.gray_regions; qui la sua versione veloce, stessa zona). -> [(grigio 0-255, QPainterPath)], da disegnare sopra le
    zone del livello. Le forme senza grigio sono nere (potenza massima)."""
    by_layer = {}
    for leaf, mapped in entries:
        if leaf.hidden or isinstance(leaf, ImageShape) or leaf.layer >= 30:
            continue
        cs = layers.get(leaf.layer)
        if cs is None or not cs.show or cs.mode != "fill" or not getattr(cs, "gray_power", False):
            continue
        by_layer.setdefault(leaf.layer, []).append((getattr(leaf, "gray", None), _closed_only(mapped)))
    out = []
    for seq in by_layer.values():
        if not any(g is not None for g, _ in seq):
            continue  # nessuna forma con un grigio: il livello si incide come sempre
        for gray, polys in _toni_livello(seq):
            out.append((0 if gray is None else gray, _poly_path(polys, Qt.WindingFill)))
    return out


_TONI_RICORDATI = {}  # impronta delle forme di un livello -> parti che si vedono con il loro grigio
_TONI_QUANTI = 16


def _impronta_toni(seq):
    """Impronta di ciò da cui dipendono i toni di un livello: ordine, grigio e punti delle forme."""
    import hashlib

    h = hashlib.sha1()
    for gray, polys in seq:
        h.update(b"g%r|" % (gray,))
        for p in polys:
            h.update(b"c" if p.closed else b"o")
            h.update(repr(p.pts).encode())
    return h.hexdigest()


def _toni_livello(seq):
    """0.23.19 (rapporto 1B3F): i toni si ricalcolano solo se le forme del livello sono cambiate. Prima ogni modifica
    del progetto, anche la sola velocità cambiata da «Impostazioni rapide», rifaceva il calcolo (4-8 s a ogni clic
    con una cinquantina di forme in grigio)."""
    k = _impronta_toni(seq)
    fatto = _TONI_RICORDATI.get(k)
    if fatto is None:
        fatto = gcode.gray_regions_vicine(seq)  # 0.23.19 (rapporto 3C75): prima gray_regions
        if len(_TONI_RICORDATI) >= _TONI_QUANTI:
            _TONI_RICORDATI.pop(next(iter(_TONI_RICORDATI)))
        _TONI_RICORDATI[k] = fatto
    return fatto


def _has_open(path):
    """True se il percorso ha un sottopercorso aperto (linea, arco aperto).
    0.20.4: si guardano il primo e l'ultimo punto di ogni sottopercorso (li dà Qt), non tutti gli elementi."""
    for poly in path.toSubpathPolygons():
        if poly.size() < 2:
            continue
        a, b = poly.first(), poly.last()
        if abs(a.x() - b.x()) > 1e-6 or abs(a.y() - b.y()) > 1e-6:
            return True
    return False


def _has_open_slow(path):
    """Come _has_open, un elemento alla volta (com'era fino alla 0.20.3: resta per le prove di confronto)."""
    start = None
    last = None
    for i in range(path.elementCount()):
        e = path.elementAt(i)
        if e.type == QPainterPath.ElementType.MoveToElement:
            if start is not None and last is not None and (abs(last[0] - start[0]) > 1e-6 or abs(last[1] - start[1]) > 1e-6):
                return True
            start = (e.x, e.y)
        last = (e.x, e.y)
    return start is not None and last is not None and (abs(last[0] - start[0]) > 1e-6 or abs(last[1] - start[1]) > 1e-6)
