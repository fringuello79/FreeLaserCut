# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""I due segni del lavoro in corso accanto ai livelli (0.23.12): «in incisione adesso» (il simbolo del laser,
nell'arancione di percorso e scia) e «già inciso» (spunta grigia). Forme diverse, non solo colori diversi."""
from ..i18n import tr
from ..theme import C
from . import style

NOW, DONE = "now", "done"
ARANCIO = "#FF8A3D"  # lo stesso dell'anteprima e della scia sul piano (canvas)
_cache = {}


def pixmap(kind, size=14, dpr=1.0):
    """Il disegno del segno, nitido anche sugli schermi densi."""
    px = max(8, int(round(size * max(1.0, float(dpr)))))
    key = (kind, px, C.get("muted"))
    pm = _cache.get(key)
    if pm is None:
        pm = style._render("laser", ARANCIO, px, 2.4) if kind == NOW else style._render("check", C["muted"], px, 2.6)
        pm.setDevicePixelRatio(px / float(size))
        _cache[key] = pm
    return pm


def tip(kind):
    return tr("In incisione adesso") if kind == NOW else tr("Già inciso in questo lavoro") if kind == DONE else ""


def kind_of(index, current, done):
    return NOW if index == current and current is not None else DONE if index in (done or ()) else None
