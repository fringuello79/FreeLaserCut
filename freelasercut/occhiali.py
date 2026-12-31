# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: per quale luce servono gli occhiali con la macchina attiva, e se il raggio si vede.

Gli occhiali di protezione valgono solo per le lunghezze d'onda scritte sopra (EN 207): dire «450 nm» a chi ha un CO2 o
un infrarosso è un consiglio sbagliato. Il tipo di laser si ricava da quello che il profilo dice già (potenza, modello,
scheda K40); se non si capisce non si scrive nessun numero e non si toglie niente. Nessuna dipendenza da Qt."""
import re

from .i18n import tr

BLU, IR, CO2 = 450, 1064, 10600  # nm
VISIBILE = 700  # nm: da qui in su il raggio non si vede
_attivo = None


def usa(profile):
    """Il profilo in uso (lo dice la finestra principale quando cambia)."""
    global _attivo
    _attivo = profile


def onde(profile=None):
    """-> le lunghezze d'onda della macchina in nm: (450,), (1064,), (10600,), (450, 1064)… oppure () se non si sa."""
    p = profile if profile is not None else _attivo
    if p is None:
        return ()
    from .profile import MachineProfile

    modello, potenza = str(getattr(p, "model", "") or ""), str(getattr(p, "optical_power", "") or "")
    if getattr(p, "k40_board", "") or getattr(p, "power_knob", False) or "CO2" in (modello + potenza).upper():
        return (CO2,)
    b1 = MachineProfile.__dataclass_fields__
    if potenza == b1["optical_power"].default and modello != b1["model"].default:
        potenza = ""  # la potenza del B1 rimasta in un profilo di un'altra macchina: non dice niente
    nm = [int(x) for x in re.findall(r"(\d{3,5})\s*nm", potenza)]
    if nm:
        return tuple(sorted({BLU if 440 <= x <= 470 else x for x in nm}))
    if re.search(r"infraross|\bIR\b", modello + " " + potenza, re.I):
        due = len(re.findall(r"\d\s*W", potenza)) > 1 or "diodo" in potenza
        return (BLU, IR) if due else (IR,)
    from . import machines

    if any(modello == r[0] for r in machines.CATALOG):  # tutti gli altri modelli del catalogo sono diodi blu
        return (BLU,)
    return ()


def per(profile=None):
    """Che cosa scrivere dopo «occhiali protettivi per …»."""
    o = onde(profile)
    if not o:
        return tr("la lunghezza d'onda del tuo laser")
    if len(o) == 1:
        return tr("{0} nm", o[0])
    return tr("{0} nm o {1} nm, secondo il modulo che usi", o[0], o[1])


def invisibile(profile=None):
    """True se con questa macchina il raggio non si vede mai (infrarosso o CO2): un puntatore non mostra niente e
    illumina gli occhi senza che nessuno se ne accorga. Con due moduli, o se non si sa, False."""
    o = onde(profile)
    return bool(o) and min(o) >= VISIBILE


def perche_spento():
    return tr("Il raggio di questo laser è invisibile: Puntino e Lucciola non si accendono. Per vedere dove andrà il "
              "lavoro usa il Contorno a laser spento.")
