# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Movimenti automatici della testa (calibrazioni, foto, controlli): una sola regola per velocità, attese e bordi.

Perché. Nelle procedure con la telecamera la testa va avanti e indietro decine di volte senza che nessuno la guidi. Fino
alla 0.25.1 ogni procedura aveva la sua velocità scritta nel codice (6000 mm/min) e verso i dischi da incidere si andava
in G0, cioè alla velocità massima della scheda, che il programma non conosce (e che un riavvio può cambiare). Due
macchine diverse perdevano passi così: il conto della scheda restava giusto, la testa no, e dopo un po' toccava un
finecorsa in un punto dove non ce n'è.

Modello. Velocità in mm/min, coordinate del piano in mm (0,0 davanti a sinistra, come si vede).
Regole (invarianti, controllate da tests/test_v252_giri_prudenti.py):
- nessun movimento automatico usa G0: sempre G1 a potenza zero o $J, con la velocità scritta;
- la velocità è quella scelta per le calibrazioni o, se non c'è, quella degli spostamenti a vuoto del profilo; mai oltre VEL_MAX né oltre quella della scheda;
- nessun punto automatico sta fuori da head_camera.safe_box, disco inciso compreso.
"""
import math

VEL_MAX = 3000.0  # mm/min: 50 mm/s. A 6000 due macchine vere perdevano la posizione, a 3000 no
VEL_MIN = 100.0
RAGGIO_DISCO = 2.0  # mm: il disco inciso sporge di tanto dal suo centro


def _numero(v, serve=0.0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return serve
    return f if math.isfinite(f) else serve


def velocita(profile, tetto=None):
    """Velocità (mm/min, intera) dei movimenti automatici per questa macchina, mai oltre `tetto` se c'è."""
    v = _numero(getattr(profile, "vel_giri", 0.0))
    v = v if v > 0 else _numero(getattr(profile, "travel_feed", 0.0))
    v = min(v, VEL_MAX) if v > 0 else VEL_MAX
    for nome in ("max_rate_x", "max_rate_y"):
        m = _numero(getattr(profile, nome, 0.0))
        if m > 0:
            v = min(v, m)
    if tetto:
        v = min(v, float(tetto))
    return float(int(max(v, VEL_MIN)))


def attesa(profile, feed):
    """Secondi da aspettare al massimo perché uno spostamento finisca: due giri del piano a quella velocità (anche con la
    strada più lunga intorno a una zona vietata), più un minuto."""
    lung = _numero(getattr(profile, "bed_x", 0.0)) + _numero(getattr(profile, "bed_y", 0.0))
    return 60.0 + 2.0 * max(lung, 0.0) / max(float(feed), VEL_MIN) * 60.0


def vai(x, y, feed):
    """Spostamento a laser spento dentro un programma (al posto di G0)."""
    return f"G1 X{x:.3f} Y{y:.3f} S0 F{feed:.0f}"


def riquadro_dischi(profile, ctl=None, margine=14.0):
    """(x0, y0, x1, y1): dove stanno i centri dei dischi della calibrazione. A `margine` mm dai bordi del piano, e più in
    dentro dove lo chiede la zona sicura (margine scelto dalla persona, bordi toccati, corsa della scheda)."""
    from . import head_camera as hc

    bx, by = float(profile.bed_x), float(profile.bed_y)
    s = hc.safe_box(profile, ctl)
    r = RAGGIO_DISCO + 0.5
    return (max(margine, s[0] + r), max(margine, s[1] + r), min(bx - margine, s[2] - r), min(by - margine, s[3] - r))


def riquadro_valido(q, bed_x, bed_y):
    """Un riquadro salvato che si può usare: quattro numeri, dentro il piano, con un lato vero. -> tupla o None."""
    try:
        x0, y0, x1, y1 = (float(v) for v in q)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1)):
        return None
    if x0 < 0 or y0 < 0 or x1 > float(bed_x) + 1e-6 or y1 > float(bed_y) + 1e-6 or x1 - x0 < 5 or y1 - y0 < 5:
        return None
    return (x0, y0, x1, y1)


def lati_di_casa(profile):
    """I due lati del piano dove l'homing tocca i finecorsa ({"x0", "y0"} se casa è davanti a sinistra). Lì lo zero lo
    fissa l'homing stesso: un finecorsa toccato più in dentro vuol dire posizione persa, non macchina più corta. Vuoto
    senza homing."""
    if not getattr(profile, "homing", False) or not hasattr(profile, "home_corner"):
        return set()
    try:
        cu, cv = profile.home_corner()
    except Exception:  # noqa: BLE001 — profilo a metà: nessuna conclusione
        return set()
    return {"x0" if cu <= 0.0 else "x1", "y0" if cv <= 0.0 else "y1"}


class Passata:
    """Dove la testa è già stata in questa procedura senza toccare niente (rettangolo, coordinate del piano)."""

    def __init__(self):
        self.box = None

    def segna(self, x, y, r=0.0):
        if not (math.isfinite(x) and math.isfinite(y)):
            return
        a = (x - r, y - r, x + r, y + r)
        self.box = a if self.box is None else (min(self.box[0], a[0]), min(self.box[1], a[1]),
                                               max(self.box[2], a[2]), max(self.box[3], a[3]))

    def gia_oltre(self, lato, pos, gioco=0.3):
        """Su quel lato la testa era già arrivata fin lì (o oltre)?"""
        if self.box is None:
            return False
        if lato.endswith("0"):
            return self.box[0 if lato[0] == "x" else 1] <= pos - gioco
        return self.box[2 if lato[0] == "x" else 3] >= pos + gioco


def spiega_tocco(profile, passata, meta, verso, dove, homed):
    """La testa andava a `meta` nel verso `verso` (dx, dy) e ha toccato un finecorsa. -> ("bordo", lato): da quel lato
    la macchina può davvero essere più corta del profilo; ("persa", ""): nessun lato lo spiega, quindi la testa non era
    dove la scheda credeva; ("", ""): non si sa.
    Un lato spiega il tocco se la testa ci andava incontro, non è quello dove l'homing fissa lo zero, e in questa
    procedura non ci si era ancora arrivati: si guarda la meta e, quando si sa (`dove`, altrimenti None), il punto."""
    casa = lati_di_casa(profile) if homed else set()
    mosso, buoni = False, []
    for k, asse, lung in ((0, "x", float(profile.bed_x)), (1, "y", float(profile.bed_y))):
        if abs(verso[k]) < 1e-6:
            continue
        mosso = True
        lato = asse + ("1" if verso[k] > 0 else "0")
        if lato in casa or passata.gia_oltre(lato, meta[k], 0.0):
            continue
        if dove is not None and passata.gia_oltre(lato, dove[k]):
            continue
        q = meta[k] if dove is None else dove[k]
        buoni.append(((q if lato.endswith("0") else lung - q) / max(lung, 1.0), lato))
    if not mosso:
        return "", ""
    return ("bordo", min(buoni)[1]) if buoni else ("persa", "")
