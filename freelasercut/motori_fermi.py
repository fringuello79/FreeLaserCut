# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Motori alimentati anche da fermi durante una calibrazione (0.23.12; Jens, Ortur R2, 3-4/12/2026).

Che cosa succede. Sulle schede GRBL l'impostazione «$1» (Step idle delay) dice dopo quanti millisecondi da ferma la
scheda toglie corrente ai motori; 255 = motori sempre alimentati (Grbl v1.1, «Configuration»). Le calibrazioni con la
telecamera parcheggiano la testa e aspettano la foto: se nel frattempo i motori si spengono, cavi o tubo dell'aria
possono spostare la testa senza che la scheda lo sappia, e quello che si incide dopo finisce fuori posto.

Che cosa fa questo modulo (un solo meccanismo per tutte le procedure che parcheggiano e fotografano):
- solo se chi usa il programma lo ha scelto, all'inizio scrive «$1=255» e alla fine rimette il valore di prima;
- il valore di prima si scrive su disco PRIMA di toccare la scheda (file motori-fermi.json nella cartella delle
  impostazioni, una voce per macchina) e si toglie solo quando la scheda ha confermato di averlo di nuovo: così si
  rimette sempre, anche dopo uno Stop, un allarme, il cavo staccato o il programma chiuso a metà (alla prima
  connessione alla stessa macchina);
- dopo ogni scrittura rilegge «$$» per conferma; se la scheda non accetta, la procedura va avanti senza e lo dice.

Dato e invarianti.
- $1: intero 0…255, letto da «$$» (testo, es. "25"). Si conosce solo dopo una lettura; schede che non lo dichiarano
  (K40, galvo, Ruida, GRBL particolari) = niente da fare.
- Il valore «di prima» salvato non è mai 255: è quello che la persona aveva. Se la scheda è a 255 e una voce in
  sospeso c'è già, vale quella (una seconda procedura non la sostituisce con il 255 temporaneo).
- Senza la scelta della persona non si scrive niente sulla scheda.
- Le impostazioni «$» si scrivono solo a macchina ferma: Idle per accendere; Idle o Alarm per rimettere (Grbl v1.1,
  system.c: le impostazioni si salvano in IDLE e in ALARM).
- Una macchina si riconosce da un'impronta (righe di «$I», passi/mm e area): una voce in sospeso non si applica mai a
  un'altra macchina collegata alla stessa porta.
- Se la scheda ha un valore che non è né 255 né quello di prima, qualcuno lo ha cambiato apposta: è suo, la voce si
  toglie senza scrivere niente.

Niente Qt qui dentro: si usa dai fili delle procedure (Guardia) e dalla finestra (ui/motori_ui.py).
"""
import hashlib
import json
import os
import threading
import time

from .i18n import tr
from .profile import config_dir

SEMPRE = 255
FILE = "motori-fermi.json"
FISSE = ("[VER:", "[OPT:", "[BOARD:", "[MODEL:", "[FIRMWARE:", "[PRODUCER:")
ATTESA_FERMA = 12.0  # s: quanto si aspetta la macchina ferma prima di scrivere
ATTESA_LETTURA = 6.0  # s: quanto si aspetta la rilettura di «$$» dopo una scrittura

_lucchetto = threading.RLock()
_occupate = 0  # procedure al lavoro adesso: finché ce n'è una, la finestra non rimette niente


# ---------------------------------------------------------------------------------------------- lettura del dato
def valore(settings):
    """«$1» da una lettura di «$$» ({numero: testo}) -> intero 0…255, oppure None se non c'è o non si capisce."""
    if not isinstance(settings, dict):
        return None
    raw = settings.get(1, settings.get("1"))
    try:
        f = float(raw)
    except (TypeError, ValueError):
        return None
    if f != f or f != int(f) or not 0 <= f <= SEMPRE:
        return None
    return int(f)


def _grbl(ctl):
    from .grbl import K40_PORT

    return bool(getattr(ctl, "connected", False)) and getattr(ctl, "port", None) != K40_PORT


def serve(ctl):
    """C'è qualcosa da fare su questa macchina? Solo scheda che dichiara «$1» sotto 255."""
    if not _grbl(ctl):
        return False
    v = valore(getattr(ctl, "board_settings", None))
    return v is not None and v < SEMPRE


def impronta(ctl):
    """Come si riconosce la macchina: righe fisse di «$I» (versione, opzioni, scheda), passi/mm e area di lavoro.
    "" finché la scheda non è stata letta."""
    s = getattr(ctl, "board_settings", None) or {}
    # solo le righe che non cambiano da una connessione all'altra (niente rete, indirizzi, messaggi)
    info = [str(x).strip() for x in (getattr(ctl, "board_info", None) or [])
            if str(x).strip().upper().startswith(FISSE)]
    nums = [str(s.get(k, s.get(str(k), ""))).strip() for k in (100, 101, 130, 131)]
    if not any(x.upper().startswith("[VER:") for x in info) or not all(nums):
        return ""
    return hashlib.sha256("\n".join(sorted(info) + nums).encode("utf-8", "replace")).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------- memoria su disco
def percorso():
    return os.path.join(config_dir(), FILE)


_memoria = None  # il file letto una volta sola: tutte le scritture di questo programma passano da _scrivi


def dimentica():
    """Rilegge il file alla prossima domanda (come dopo un riavvio del programma; serve alle prove)."""
    global _memoria
    with _lucchetto:
        _memoria = None


def _leggi():
    """{impronta: voce}. File mancante o rovinato: {} (una voce che non si capisce non vale: mai scrivere a caso)."""
    global _memoria
    if _memoria is None:
        _memoria = _dal_file()
    return {k: dict(v) for k, v in _memoria.items()}


def _dal_file():
    try:
        with open(percorso(), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            if not (isinstance(k, str) and k and isinstance(v, dict)):
                continue
            p = v.get("prima")
            if isinstance(p, bool) or not isinstance(p, int) or not 0 <= p < SEMPRE:
                continue
            out[k] = {"prima": p, "porta": str(v.get("porta", "")), "quando": str(v.get("quando", ""))}
    return out


def _scrivi(d):
    global _memoria
    path = percorso()
    _memoria = {k: dict(v) for k, v in d.items()}
    if not d:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


def in_sospeso(chi=None):
    """La voce in sospeso per l'impronta «chi» (None: tutte, {impronta: voce})."""
    with _lucchetto:
        d = _leggi()
    return d if chi is None else d.get(chi)


def _segna(chi, prima, porta=""):
    """Scrive la voce PRIMA di toccare la scheda (prima = il valore letto adesso, mai 255). -> il valore segnato."""
    if not 0 <= int(prima) < SEMPRE:
        raise ValueError("il valore di prima non può essere 255")
    with _lucchetto:
        d = _leggi()
        d[chi] = {"prima": int(prima), "porta": str(porta or ""), "quando": time.strftime("%Y-%m-%d %H:%M:%S")}
        _scrivi(d)
        return int(prima)


def _togli(chi):
    with _lucchetto:
        d = _leggi()
        if chi in d:
            del d[chi]
            _scrivi(d)


def veri(ctl, settings):
    """Le impostazioni della scheda come le vuole la persona: se «$1» è il 255 temporaneo di una procedura, al suo
    posto il valore di prima. Per le copie delle impostazioni della scheda (mai salvare il 255 come valore suo)."""
    try:
        if valore(settings) != SEMPRE:
            return settings
        voce = in_sospeso(impronta(ctl))
        if not voce:
            return settings
        out = dict(settings)
        out["1" if "1" in out and 1 not in out else 1] = str(voce["prima"])
        return out
    except Exception:  # noqa: BLE001 — la copia è un aiuto: non deve mai fermare la connessione
        return settings


# ---------------------------------------------------------------------------------------------- procedure al lavoro
def occupa():
    global _occupate
    with _lucchetto:
        _occupate += 1


def libera():
    global _occupate
    with _lucchetto:
        _occupate = max(0, _occupate - 1)


def occupate():
    return _occupate


def _stato(ctl):
    st = getattr(ctl, "last_status", None)
    return st.get("state") if isinstance(st, dict) else None


def _ferma(ctl, stati):
    return (_grbl(ctl) and _stato(ctl) in stati and not getattr(ctl, "busy", False)
            and not getattr(ctl, "job_active", False) and not getattr(ctl, "checking", False))


def _aspetta(cond, timeout, stop=None):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        if stop is not None and stop():
            return False
        time.sleep(0.03)
    return bool(cond())


def scrivi_e_rileggi(ctl):
    """Chiede «$$» -> il numero delle letture di prima (per riconoscere quella nuova)."""
    n = getattr(ctl, "settings_reads", 0)
    ctl.request_settings()
    return n


def riletto(ctl, n):
    return getattr(ctl, "settings_reads", 0) > n


def che_fare(ctl):
    """Per la finestra, a macchina letta. -> ("rimetti", prima) | ("togli", prima) | ("aspetta", None) | (None, None).
    «togli»: la scheda ha già il valore di prima, oppure un altro valore scelto dalla persona: la voce non serve più."""
    chi = impronta(ctl)
    if not in_sospeso():
        return None, None
    if occupate() or not _grbl(ctl) or not chi:
        return "aspetta", None
    voce = in_sospeso(chi)
    if voce is None:
        return "aspetta", None  # in sospeso c'è un'altra macchina: questa non si tocca
    v = valore(getattr(ctl, "board_settings", None))
    if v is None:
        return "aspetta", None
    if v != SEMPRE:
        return "togli", voce["prima"]
    return "rimetti", voce["prima"]


def chiudi_voce(ctl):
    _togli(impronta(ctl))


class Guardia:
    """Una procedura che tiene i motori alimentati: prenota() dalla finestra prima di partire, accendi() prima del
    primo movimento, ripristina() alla fine comunque sia andata. Se ripristina() non riesce la voce resta su disco e
    ci pensa la finestra (ui/motori_ui.Custode) appena la macchina è ferma, o alla prossima connessione."""

    def __init__(self, ctl):
        self.ctl = ctl
        self.chi = ""
        self.prima = None  # il valore da rimettere
        self.scritto = False  # «$1=255» è partito verso la scheda
        self.accesa = False  # …e la scheda lo ha confermato
        self.chiusa = False
        self.avviso = ""  # da dire a chi usa il programma (scrittura rifiutata, ripristino non riuscito)

    def prenota(self):
        """-> True se c'è da fare. Scrive su disco il valore di prima: da qui in poi si può sempre rimettere."""
        ctl = self.ctl
        if not _grbl(ctl):
            return False
        chi = impronta(ctl)
        v = valore(getattr(ctl, "board_settings", None))
        if not chi or v is None:
            return False
        voce = in_sospeso(chi)
        if v == SEMPRE:
            if voce is None:
                return False  # 255 è la scelta della persona: niente da fare
            # 255 lasciato da una procedura finita male: lo prendiamo in carico e alla fine lo rimettiamo
            self.chi, self.prima, self.scritto, self.accesa = chi, voce["prima"], True, True
            return True
        self.chi = chi
        self.prima = _segna(chi, v, getattr(ctl, "port", ""))
        return True

    def accendi(self, stop=None):
        """Dal filo della procedura, prima del primo movimento. -> True se i motori restano alimentati."""
        if self.prima is None or self.chiusa:
            return False
        if self.accesa:
            return True
        ctl = self.ctl
        if not _aspetta(lambda: _ferma(ctl, ("Idle",)), ATTESA_FERMA, stop):
            _togli(self.chi)  # niente è stato scritto sulla scheda
            self.prima = None
            self.avviso = tr("Non ho potuto tenere alimentati i motori (la macchina non era ferma): la procedura va "
                             "avanti senza. Tieni d'occhio la testa.")
            return False
        self.scritto = True
        ctl.write_setting(1, SEMPRE)
        n = scrivi_e_rileggi(ctl)
        _aspetta(lambda: riletto(ctl, n), ATTESA_LETTURA, stop)
        v = valore(getattr(ctl, "board_settings", None))
        if riletto(ctl, n) and v == SEMPRE:
            self.accesa = True
            return True
        if riletto(ctl, n) and v == self.prima:  # la scheda ha rifiutato: è rimasto il valore di prima
            _togli(self.chi)
            self.scritto = False
            self.prima = None
        # altrimenti non si sa com'è rimasta: la voce resta e alla fine si rimette comunque il valore di prima
        self.avviso = tr("La scheda non ha accettato di tenere alimentati i motori ($1=255): la procedura va avanti "
                         "senza. Tieni d'occhio la testa.")
        return False

    def ripristina(self):
        """Alla fine, comunque sia andata; si può chiamare più volte. -> True se la scheda è com'era prima."""
        if self.chiusa:
            return True
        if self.prima is None:
            self.chiusa = True
            return True
        ctl = self.ctl
        if not self.scritto:
            _togli(self.chi)
            self.chiusa = True
            return True
        ok = False
        if _aspetta(lambda: _ferma(ctl, ("Idle", "Alarm")), ATTESA_FERMA, lambda: not _grbl(ctl)):
            ctl.write_setting(1, self.prima)
            n = scrivi_e_rileggi(ctl)
            _aspetta(lambda: riletto(ctl, n), ATTESA_LETTURA, lambda: not _grbl(ctl))
            ok = riletto(ctl, n) and valore(getattr(ctl, "board_settings", None)) == self.prima
        if ok:
            _togli(self.chi)
            self.chiusa = True
            return True
        self.avviso = da_rimettere_a_mano(self.prima)
        return False


def da_rimettere_a_mano(prima):
    return tr("Per la calibrazione i motori sono stati tenuti alimentati (impostazione $1=255 della scheda) e adesso "
              "non sono riuscito a rimettere il valore di prima. Ci riprovo da solo appena la macchina è ferma o alla "
              "prossima connessione; per farlo subito scrivi $1={0} nella console.", prima)
