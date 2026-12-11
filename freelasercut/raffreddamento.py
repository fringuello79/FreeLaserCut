# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16: pause di raffreddamento nei lavori lunghi (richiesta di un utente su YouTube, 11/12/2026).

«Ogni N minuti di lavoro, fermati M minuti, poi riprendi.» La pausa è la stessa del «pausa prima del livello» (il
programma smette di mandare righe, la macchina è ferma, il tempo non conta), ma la mette il programma, non il G-code.

Dove fermarsi: solo dopo una riga che lascia uno stato in cui il laser non emette nemmeno a testa ferma («punto
sicuro»): laser spento (M5), oppure potenza 0, oppure movimento in vigore G0 con la scheda in modalità laser ($32=1).
Con M3 (potenza costante) GRBL tiene la potenza programmata anche a testa ferma; con M4 la spegne da sola quando la
testa è ferma; G0 in modalità laser non accende (wiki di GRBL 1.1, «Laser Mode»). Fermarsi dopo un tratto inciso in
M3 vorrebbe dire un buco bruciato: per questo si aspetta il punto sicuro.

Questo modulo non tocca la macchina: tiene le regolazioni e segue lo stato del laser lungo le righe mandate. Chi
manda le righe (grbl.GrblController) decide quando fermarsi.
"""
import math
import re

EVERY_MIN, EVERY_MAX, EVERY_DEF = 1, 600, 30  # minuti di lavoro fra una pausa e l'altra
FOR_MIN, FOR_MAX, FOR_DEF = 1, 120, 10  # durata della pausa, minuti
SKIP_LAST_S = 120.0  # Ale (11/12): se al lavoro mancano meno di 2 minuti la pausa non si fa


def _num(v, lo, hi, default):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(x):
        return float(default)
    return float(min(max(x, lo), hi))


def settings(profile):
    """Le regolazioni della macchina, pulite e nei limiti; None se le pause sono spente o la macchina non le può
    fare (galvo: il lavoro va alla scheda in blocco)."""
    if profile is None or getattr(profile, "cool_on", False) is not True:
        return None
    if getattr(profile, "galvo", False):
        return None
    return {"every_s": _num(getattr(profile, "cool_every_min", EVERY_DEF), EVERY_MIN, EVERY_MAX, EVERY_DEF) * 60.0,
            "for_s": _num(getattr(profile, "cool_for_min", FOR_DEF), FOR_MIN, FOR_MAX, FOR_DEF) * 60.0,
            "auto": getattr(profile, "cool_auto", True) is not False,
            "air_off": getattr(profile, "cool_air_off", True) is not False,
            "park": getattr(profile, "cool_park", False) is True}


def riassunto(profile):
    """La riga di sola lettura dei pannelli del lavoro: «Pause di raffreddamento: ogni 30 min per 10 min», oppure ""
    se sono spente (o la macchina non le può fare)."""
    from .i18n import tr

    cfg = settings(profile)
    if not cfg:
        return ""
    return tr("Pause di raffreddamento: ogni {0:g} min per {1:g} min", cfg["every_s"] / 60.0, cfg["for_s"] / 60.0)


def unsupported(profile):
    """Perché la macchina non può fare le pause (testo), o "" se può."""
    from .i18n import tr

    if getattr(profile, "galvo", False):
        return tr("Su un incisore galvo il lavoro va alla scheda tutto insieme: le pause di raffreddamento non si "
                  "possono fare.")
    return ""


_WORD = re.compile(r"([A-Z])\s*([-+]?\d*\.?\d+)")


class LaserState:
    """Lo stato del laser dopo le righe mandate: movimento in vigore (0–3), modo (3, 4 o 5), potenza S, aria."""

    __slots__ = ("moto", "mode", "s", "f", "air")

    def __init__(self):
        self.moto = 0
        self.mode = 5
        self.s = 0.0
        self.f = 0.0  # velocità in vigore (0 = non ancora detta)
        self.air = ""  # "" spenta, "M8", "M7"

    def copy(self):
        n = LaserState()
        n.moto, n.mode, n.s, n.f, n.air = self.moto, self.mode, self.s, self.f, self.air
        return n

    def feed(self, line):
        """Una riga mandata alla scheda. I commenti (; e parentesi) non contano; $J= e $H non cambiano lo stato."""
        up = str(line).split(";", 1)[0].upper()
        if "(" in up:
            up = re.sub(r"\([^)]*\)", "", up)
        up = up.strip()
        if not up or up.startswith("$"):
            return
        for letter, val in _WORD.findall(up.replace(" ", "")):
            try:
                v = float(val)
            except ValueError:
                continue
            if letter == "G":
                if v in (0, 1, 2, 3):
                    self.moto = int(v)
            elif letter == "M":
                if v in (3, 4, 5):
                    self.mode = int(v)
                elif v == 8:
                    self.air = "M8"
                elif v == 7:
                    self.air = "M7"
                elif v == 9:
                    self.air = ""
            elif letter == "S":
                self.s = v
            elif letter == "F":
                self.f = v

    def emits_at_rest(self, laser_mode=True):
        """Con questo stato il laser emette anche a testa ferma? Regole di GRBL 1.1:
        - M5 o S0: no;
        - scheda senza modalità laser ($32=0): M3 e M4 sono un mandrino acceso, sì;
        - modalità laser, M4: no (la potenza segue la velocità, a testa ferma è zero: spindle_control.c,
          spindle_set_state mette 0 per M4 in modalità laser);
        - modalità laser, M3: sì se il movimento in vigore è G1/G2/G3. Qualunque riga che lo rimette in pratica
          (un «S…», un «G1» senza assi, un movimento lungo zero) fa sincronizzare il laser alla potenza scritta
          (gcode.c; motion_control.c, mc_line: «Forces a buffer sync while in M3 laser mode only»). Con G0 no."""
        if self.mode == 5 or self.s <= 0:
            return False
        if not laser_mode:
            return self.mode in (3, 4)
        return self.mode == 3 and self.moto != 0

    def safe(self, laser_mode=True):
        """Punto dove fermarsi: fra un tratto e l'altro (laser spento, potenza 0 o movimento in vigore G0), mai a metà
        di un tratto inciso — anche con M4, che a testa ferma non emette, la riga verrebbe spezzata; il laser non
        emette a testa ferma; la ripresa sa rimettere lo stato (niente archi: un G2/G3 senza assi la scheda lo
        rifiuta)."""
        between = self.mode == 5 or self.s <= 0 or self.moto == 0
        return self.moto in (0, 1) and between and not self.emits_at_rest(laser_mode)

    def restore_lines(self, laser_mode=True):
        """Le righe che rimettono questo stato dopo una pausa (prima delle righe del lavoro), partendo da laser
        spento (la pausa manda M5 S0, il ritorno della testa G0). Movimento, modo, potenza e velocità sono «modali»:
        le righe del lavoro dopo, senza G o senza S, userebbero quelli rimasti.
        Ordine, perché nessuna riga accenda il laser a testa ferma: G0 (in modalità laser spegne); il modo a potenza
        zero; il movimento in vigore senza assi (con S0 non accende; con la F se già detta, altrimenti la scheda
        rifiuterebbe G1); la potenza (con G0 non accende; con M4 a testa ferma è zero).
        None se lo stato da rimettere emetterebbe a testa ferma, o se è un arco: allora la ripresa non si fa da sola
        (riesame dell'11/12: niente affidamento sul fatto che oggi capiti solo con potenza zero)."""
        if self.moto not in (0, 1) or self.emits_at_rest(laser_mode):
            return None
        out = ["G0", f"M{self.mode} S0"]
        if self.moto == 1:
            out.append(f"G1 F{self.f:g}" if self.f > 0 else "G1")
        if self.s > 0:
            out.append(f"S{self.s:g}")
        if self.air:
            out.append(self.air)
        return out
