# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Controller GRBL 1.1 per FreeLaserCut.

- Streaming con character-counting (buffer RX di GRBL ~128 byte): la macchina
  non resta mai a secco di comandi e non va mai in overflow.
- Comandi realtime (?, !, ~, Ctrl-X, jog-cancel) fuori dal buffer.
- Lettura di $I e $$ con raccolta delle risposte per comando.
- Segnali Qt thread-safe verso l'interfaccia.
"""
import collections
import sys
import re
import threading
import time

from PySide6.QtCore import QObject, Signal
from freelasercut.i18n import tr  # noqa: E402

try:
    import serial
    from serial.tools import list_ports
except ImportError:  # pragma: no cover
    serial = None
    list_ports = None

from .grbl_codes import alarm_text, bad_travel, error_text, fiamma_nel_testo, firmware_di, posizione_persa
from .blackbox import BlackBox
from .job_clock import RIGHE_NEL_BUFFER, JobClock, cumulative_from_preview
from .sim import SimSerial
from . import netport
from .frenata import Frenata

SIM_PORT = "SIMULATORE"
K40_FRAME_FEED = 1800.0  # mm/min: contorno della K40 (30 mm/s, la velocità delle prove di Evo con i cambi di verso)
K40_PORT = "K40"  # 0.22.6, funzione in prova: la K40 con la scheda M2 Nano, attraverso il ponte (k40/ponte.py)
RX_BUFFER = 127
# 0.20.6 (rapporto FLC-20261118-1316-895B, Atomstack in Wi-Fi): sulle porte di rete, con schede che non parlano
# direttamente in rete (un modulo Wi-Fi gira le righe alla scheda sul filo), le righe si mandano a pacchi più piccoli.
# Nei tratti veloci il modulo riceveva fino a 127 byte di fila e alcune righe arrivavano rovinate (error:1, error:2).
NET_BYTES = 80  # byte al massimo in viaggio verso la scheda
NET_LINES = 4  # righe al massimo in viaggio
NET_GARBLED = (1, 2)  # errori di una riga arrivata rovinata (lettera mancante, numero storto)
CHECK_NOTES = 20  # 0.23.17: di una verifica vanno nel registro al più così tante righe rifiutate (poi solo il conto)
POINTER_MAX = 20.0  # % massimo del puntino (oltre POINTER_WARN FreeLaserCut avvisa)
POINTER_WARN = 5.0
POLL_INTERVAL = 0.2
# 0.22.6 (rapporto FLC-20261123-1214-08D5, Ortur con GrblHAL): uscendo dalla verifica alcune schede rispondono «ok» e poi
# si riavviano per un paio di secondi. Fino a questo tempo dopo la fine della verifica uno stato «Check» è quello vecchio
CHECK_SETTLE_S = 10.0
# 0.18.7: «Lucciola», il laser lasciato acceso al minimo per vedere dove punta. Tetto di potenza in base ai watt
# ottici del laser (mai oltre il 2%; più il laser è potente, più il tetto scende), spegnimento da solo dopo GLOW_S.
GLOW_S = 300.0
GLOW_STEPS = ((5.0, 2.0, 1.0), (10.0, 1.5, 0.8), (20.0, 1.0, 0.5))  # (fino a W, tetto %, valore di partenza %)
GLOW_BIG = (0.5, 0.3)  # oltre 20 W
GLOW_UNKNOWN = (1.0, 0.5)  # potenza non scritta nel profilo
_WATT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:[–—-]\s*(\d+(?:[.,]\d+)?)\s*)?(m?)W\b")


def _timer(seconds, fn):
    """Un timer che non tiene in vita il programma: threading.Timer di suo non è «daemon», e finché non scade il
    processo resta aperto anche a finestra chiusa (0.18.9: un processo rimasto vivo bloccava l'installatore)."""
    t = threading.Timer(seconds, fn)
    t.daemon = True
    return t


def optical_watts(text):
    """Watt ottici dal testo del profilo («10 W», «44–48 W (4 diodi, 450–460 nm)», «500 mW»): il valore più alto
    scritto, None se non c'è."""
    best = None
    for a, b, milli in _WATT_RE.findall(str(text or "")):
        for v in (a, b):
            if v:
                w = float(v.replace(",", ".")) / (1000.0 if milli else 1.0)
                best = w if best is None else max(best, w)
    return best


def glow_limits(optical_power):
    """(tetto %, valore di partenza %) della Lucciola per un laser con quella potenza ottica."""
    w = optical_watts(optical_power)
    if w is None or w <= 0:
        return GLOW_UNKNOWN
    for upto, cap, start in GLOW_STEPS:
        if w <= upto:
            return cap, start
    return GLOW_BIG

# 0.18.4: alcune schede (visto su un Creality Falcon A1, ESP32-S3 con USB nativo) ogni tanto non mandano un «ok».
# Se alla fine mancano al massimo LOST_OK_MAX risposte e la scheda è ferma e muta da un po', sono risposte perse:
# la verifica e il lavoro si chiudono normalmente (con un avviso) invece di restare fermi.
LOST_OK_MAX = 3
LOST_OK_CHECK_S = 2.0  # in verifica le risposte arrivano in millesimi di secondo
LOST_OK_JOB_S = 3.0
# 0.23.9 (rapporto FLC-20261129-1320-1D26, Creality Falcon2: foto ferma al 48 % «senza allarmi»): ogni «ok» perso
# durante il lavoro toglie per sempre un posto dalla finestra di invio; dopo 7 persi la finestra da 127 byte era piena
# e il programma aspettava all'infinito una scheda ferma che aveva già fatto tutto. Ora, a metà lavoro: scheda ferma
# (Idle), nessuna risposta da LOST_OK_JOB_S, righe in viaggio e la testa esattamente dove porta l'ultima riga mandata
# (entro STALL_POS_MM) → quelle righe sono state eseguite, i loro «ok» sono persi: si contano come confermate e il
# lavoro prosegue. La posizione è una prova solo se le righe in viaggio la spostano di almeno STALL_MOVED_MM rispetto
# all'ultima riga confermata: un giro chiuso, o righe che non muovono niente, lasciano la testa dov'era anche su una
# scheda che non ha fatto niente. Senza prova (o senza conoscere la posizione) si aspetta STALL_BLIND_S, e si recupera
# una volta sola finché non arriva un «ok» vero: una scheda muta non viene «recuperata» all'infinito. Se la testa è
# altrove non si decide niente (allora sono le righe a non essere arrivate) e lo si dice.
STALL_POS_MM = 0.05
STALL_MOVED_MM = 0.2
STALL_BLIND_S = 8.0
# 0.20.6 (rapporto FLC-20261117-1408-E933, Creality con firmware «CV50-Pro»): la scheda interrompe le risposte lunghe
# ($$ si ferma a $13…$25) e l'«ok» finale non arriva. Prima l'«ok» del comando dopo veniva preso per quello di $$: da lì
# ogni risposta era sfasata di uno e FreeLaserCut credeva la scheda sempre occupata (la calibrazione della camera
# aspettava 60 s e si fermava). Ora le letture viaggiano da sole e, senza risposta per un po', si chiudono.
QUERY_TAGS = ("settings", "info")
JOB_TAGS = ("job", "job_pause")
PAUSE_TAGS = ("cool", "pause_back")  # 0.23.16: righe messe dal programma per una pausa e per la ripresa  # 0.23.16: righe del lavoro (anche la barriera della pausa)
ZL_SETTLE_S = 0.5  # 0.23.9: dopo un lavoro interrotto, il primo stato «fermo» più vecchio di così dice dov'è la Z
ZL_TOL_MM = 0.05
QUERY_LOST_S = 2.0
from .wifi_setup import mask_line as _mask  # noqa: E402 — 0.18.17: la password del Wi-Fi non esce mai in chiaro

_SETTING_RE = re.compile(r"^\$(\d+)=(.*)$")
_WRITE_RE = re.compile(r"^\$\d+\s*=")
_DWELL_RE = re.compile(r"G0*4(?!\d)", re.I)  # pausa G4 (non G40, G43…)
_STATUS_RE = re.compile(r"<[^<>]*>")
_OPT_RE = re.compile(r"^\[OPT:([^,\]]*),(\d+),(\d+)")
_USB_HINTS = ("CH340", "CH341", "1A86", "USB-SERIAL", "USB SERIAL", "CP210", "FTDI", "ESP32", "USB JTAG")


def list_serial_ports():
    """Ritorna [(porta, etichetta, probabile_laser)], le porte probabili per prime."""
    out = []
    if list_ports is not None:
        for p in list_ports.comports():
            desc = p.description or ""
            blob = f"{desc} {p.hwid or ''}".upper()
            likely = any(h in blob for h in _USB_HINTS)
            out.append((p.device, f"{p.device} — {desc}", likely))
    if sys.platform.startswith("linux"):  # 0.20.9: porte del driver WCH del produttore (/dev/ttyCH341USB0)
        from . import linux

        have = {t[0] for t in out}
        out += [(d, f"{d} — CH341", True) for d in linux.vendor_ttys() if d not in have]
    out.sort(key=lambda t: (not t[2], t[0]))
    out.append((SIM_PORT, tr("Simulatore (senza macchina)"), False))
    return out


# 0.25.0 (rapporto 625F, Acmer S2 PRO con scheda MKS DLC32): non tutte le schede salutano con «Grbl …»: questa scrive
# «SimpleLaser 1.1h ['$' for help]». Senza riconoscerla un riavvio passava inosservato e la posizione persa sembrava buona
_GREET_RE = re.compile(r"^grbl|\['\$'[^\]]*for help\]\s*$", re.I)
# le schede ESP32 che vanno in errore e ripartono da capo (la stessa, a ogni reset con movimenti ancora in coda)
_CRASH_RE = re.compile(r"^(Guru Meditation Error|Rebooting\.\.\.)", re.I)
_DOOR_RE = re.compile(r"\bdoor_state=([01])\b")  # 0.25.0: Creality Falcon A1


class _Cmd:
    __slots__ = ("line", "tag", "length", "data", "t", "pos")

    def __init__(self, line, tag=None):
        self.t = 0.0  # 0.20.6: quando è partita verso la scheda
        self.pos = None  # 0.23.9: righe del lavoro: dove porta la testa (coordinate macchina), None = non si sa
        self.line = line
        self.tag = tag
        self.length = len(line) + 1
        self.data = {} if tag == "settings" else []


def parse_status(text, last_wco):
    """'<Idle|MPos:1,2,3|FS:0,0|WCO:0,0,0>' -> dict."""
    parts = text.strip().strip("<>").split("|")
    state = parts[0].split(":")[0]
    st = {"state": state, "substate": parts[0], "feed": 0.0, "power": 0.0}
    for p in parts[1:]:
        key, _, val = p.partition(":")
        try:
            if key in ("MPos", "WPos", "WCO"):
                st[key] = [float(v) for v in val.split(",")]
            elif key == "FS":
                f = val.split(",")
                st["feed"] = float(f[0])
                st["power"] = float(f[1]) if len(f) > 1 else 0.0
            elif key == "F":
                st["feed"] = float(val)
            elif key == "Ov":
                ov = [int(v) for v in val.split(",")]
                if len(ov) == 3:  # 0.25.0: uno stato arrivato a metà («Ov:100») non si usa
                    st["ov"] = ov
            elif key == "Bf":
                st["buffer"] = [int(v) for v in val.split(",")]
            elif key == "Pn":
                st["pins"] = val
            elif key == "A":  # 0.23.0: accessori accesi (S/C mandrino, F aria M8, M nebbia M7)
                st["acc"] = val
        except ValueError:
            pass
    if "WCO" not in st and "MPos" in st and "WPos" in st:
        # il firmware del B1 manda MPos e WPos ma non WCO: lo ricavo dalla differenza
        st["WCO"] = [m - w for m, w in zip(st["MPos"], st["WPos"])]
    wco = st.get("WCO", last_wco)
    st["WCO"] = wco
    if "MPos" in st and "WPos" not in st:
        st["WPos"] = [m - w for m, w in zip(st["MPos"], wco)]
    elif "WPos" in st and "MPos" not in st:
        st["MPos"] = [w + c for w, c in zip(st["WPos"], wco)]
    return st


def _garbled(line):
    """Riga illeggibile: soprattutto caratteri sostituiti (�) o di controllo."""
    if len(line) < 6:
        return False
    bad = sum(1 for ch in line if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\t"))
    return bad >= 0.25 * len(line)


class GrblController(QObject):
    connection_changed = Signal(bool, str)  # connesso?, messaggio
    line_received = Signal(str)
    line_sent = Signal(str)
    status_changed = Signal(object)  # dict
    alarm_raised = Signal(int, str)
    jog_stuck = Signal()  # 0.25.0: scheda in Idle che non risponde più agli spostamenti (vedi frenata.py)
    error_raised = Signal(int, str, str)  # codice, testo, riga che l'ha causato
    message = Signal(str)  # [MSG:...] e banner
    buffer_probed = Signal(str, bool)  # 0.23.15: firma della scheda, prova del buffer superata o no
    settings_ready = Signal(object)  # {numero: "valore"}
    travel_suspect = Signal(object)  # [(numero, "valore")]: $130/$131 non credibili anche alla seconda lettura
    info_ready = Signal(object)  # ["[VER:...]", "[OPT:...]"]
    job_progress = Signal(int, int)  # fatte, totali
    job_finished = Signal(bool, str)  # completato?, messaggio
    homed_changed = Signal(bool, object)  # homing fatto?, spazio macchina negativo? (None = non ancora noto)
    job_error = Signal(int, str, int, str)  # indice riga, riga, codice, spiegazione (il lavoro è già in pausa)
    # 0.19.2: nel lavoro la scheda ha rifiutato la riga G55 ("error") oppure proprio lì ha smesso di rispondere
    # ("silent"): non ha il secondo sistema di coordinate. Il controllo ferma da solo il lavoro (arresto sicuro)
    g55_refused = Signal(str)
    check_finished = Signal(object)  # [(indice, riga, codice, spiegazione)] — verifica $C conclusa; None = interrotta
    check_progress = Signal(int, int)
    autofocus_done = Signal(bool, str, object)  # riuscito?, messaggio, Z del tocco (coordinate macchina) o None
    # 0.18.17: risposta a un comando mandato con tag «ask:…» (etichetta, accettato?, righe arrivate prima dell'ok):
    # chi fa una domanda alla scheda riceve la SUA risposta, anche se intanto rispondono altri comandi
    reply_ready = Signal(str, bool, object)
    # 0.20.2: pausa del lavoro chiesta dal G-code (M0, «pausa prima del livello»): la macchina è ferma, laser e aria
    # spenti; si riparte con resume_user_pause(), si annulla con stop_job()
    user_pause = Signal(str)  # messaggio per la persona
    user_resumed = Signal()  # la pausa è finita (Riprendi da qualsiasi parte)
    homing_refused = Signal()  # 0.25.0 (#47): la scheda ha rifiutato $H con error:5: l'homing è spento o non c'è
    board_rebooted = Signal()  # 0.21.2: la scheda si è riavviata da sola (banner senza un reset chiesto da noi)
    note = Signal(str)  # 0.21.2: un fatto da scrivere nel registro della comunicazione («#»), da qualsiasi filo
    air_changed = Signal(bool)  # 0.23.0: la scheda dice che l'aria (M7/M8) è accesa o spenta
    # 0.23.9: un movimento o un lavoro non è partito per una zona vietata alla testa: {"msg", "riga", "zona", "punto"}
    zone_refused = Signal(object)
    cool_paused = Signal(object)  # 0.23.16: pausa di raffreddamento cominciata: {"for_s", "auto", "t_end"}
    cool_note = Signal(str)  # 0.23.16: una cosa da dire sulla pausa di raffreddamento (ripresa diventata manuale…)
    lid_paused = Signal()  # 0.23.10 (Roberto C., Falcon A1): coperchio o cassetto aperti, la scheda ha messo il lavoro in pausa
    zone_path = Signal(object)  # 0.23.10: le strade intorno/sopra le zone del lavoro che parte (coordinate macchina)
    # 0.23.9: un lavoro che alzava la testa per passare sopra una zona si è fermato e la Z non è tornata dov'era:
    # di quanti mm è rimasta spostata (con il segno della Z della macchina); None = non si sa (scheda scollegata)
    zone_z_left = Signal(object)
    zone_z_ok = Signal()  # la Z è tornata dov'era (o la persona ha detto che è a posto)

    def __init__(self):
        super().__init__()
        self._ser = None
        self.port = None
        self._running = False
        self._lock = threading.Lock()
        self._wlock = threading.Lock()
        self._epoch = 0  # 0.23.7: cresce ogni volta che le code vengono svuotate (vedi _pump)
        self._stopping = False  # 0.25.0: Stop premuto, reset non ancora mandato
        self._gate = threading.RLock()  # 0.23.7: una riga della coda e un reset non si scavalcano (vedi soft_reset)
        # un solo _pump per volta (finestra e lettura della scheda lo chiamano da thread diversi): altrimenti due
        # gruppi di righe potevano partire in ordine diverso da quello delle risposte attese
        self._pump_lock = threading.RLock()
        self._pending = collections.deque()
        self._inflight = collections.deque()
        self._wco = [0.0, 0.0, 0.0]
        self.last_status = {"state": "Disconnesso"}
        self.status_time = 0.0
        self.frenata = Frenata(self)  # 0.25.0: arresto degli spostamenti a mano
        self.rx_buffer = RX_BUFFER
        self.homed = False
        # 0.23.5 (rapporto 4A62, Falcon A1): homing fatto almeno una volta da quando la porta è aperta. A differenza di
        # «homed» non si azzera con gli allarmi né con i riavvii da soli della scheda: dice solo che le coordinate
        # macchina sono quelle dell'homing (lo 0 è l'angolo dell'homing), non che la posizione sia ancora garantita
        self.homed_once = False
        # 0.23.18 (riavvii da soli del Falcon A1 di Roberto C.): la scheda si è riavviata senza che lo chiedessimo dopo
        # un homing di questo collegamento. La posizione che riporta dopo non è garantita: Contorno e Avvio con la
        # partenza dalle coordinate della macchina chiedono prima l'homing. Si toglie con il prossimo homing riuscito
        # e a ogni collegamento nuovo. Lo Stop (reset chiesto da noi) non lo mette.
        self.lost_after_reboot = False
        # 0.25.0 (Falcon A1, rapporti di Roberto C. del 20/12): coperchio o cassetto aperto, detto dalla scheda con
        # «door_state=0» (1 = chiuso). None = la scheda non lo dice
        self.lid_open = None
        self.negative_space = None
        self.sim_travel = None  # 0.21.2: corsa del simulatore (X, Y) in mm; la mette la finestra principale
        self.reboots = 0  # 0.21.2: riavvii della scheda non chiesti, da quando FreeLaserCut è aperto
        self._crash_t = 0.0  # 0.25.0: ultimo errore interno detto dalla scheda («Guru Meditation Error»)
        self._reset_asked_t = 0.0  # ultimo reset chiesto da noi (Ctrl+X, linee della porta) o apertura della porta
        self._reset_wait = 0.0  # 0.23.12 (N1): Ctrl+X mandato e saluto della scheda non ancora arrivato (0 = niente)
        self._check_space = False
        self._home_alarm = False  # allarme arrivato mentre l'homing era in corso: quell'homing non vale
        self._last_alarm = (0, 0.0)  # (codice, ora): un riavvio subito dopo un allarme ne è la conseguenza
        self._job_total = 0
        self._job_done = 0
        self._job_active = False
        self._job_idle = 0  # report "Idle" di fila dopo l'ultima riga confermata
        self.job_lines = []  # righe del lavoro in corso (per la ripresa)
        self.job_acked = 0  # righe confermate dalla scheda
        # 0.23.5 (Deborah K.): tempo che manca, pesato con la stima di ogni riga e senza le pause (job_clock.py)
        self.job_clock = None
        self._job_path = collections.deque(maxlen=700)  # 0.25.0: (riga, dove porta la testa) delle ultime righe mandate
        self._job_raw_index = None  # per ogni riga mandata, la sua posizione fra le righe ricevute
        self.planner_blocks = None  # 0.23.12: posti nella coda dei movimenti dichiarati dalla scheda in [OPT:…]
        self.pause_on_error = True
        self._g55_told = False  # 0.19.2: il rifiuto di G55 in questo lavoro è già stato segnalato
        self.user_paused = False  # 0.20.2: lavoro fermo a una pausa M0, in attesa di Riprendi
        self._frame_kind = None  # 0.23.16: contorno in corso: "jog", "g1" o None
        self.cool = None  # 0.23.16: regolazioni delle pause di raffreddamento per il prossimo lavoro (raffreddamento.py)
        self.beam_invisible = False  # 1.0: raggio che non si vede (infrarosso, CO2): niente Puntino, Lucciola, filo
        self.slow_return = None  # 1.0: funzione -> mm/min dei ritorni a laser spento nelle pause, None = veloci (G0)
        self.cool_park = None  # 0.23.16: (x, y) macchina dove portare la testa in pausa, o None
        self._cool = None  # 0.23.16: stato delle pause del lavoro in corso
        self._pause_pos = None  # 0.23.16: dov'era la testa (x, y macchina) quando è cominciata la pausa
        self._pause_touched = False  # 0.23.16: durante la pausa è stato mandato un comando
        self._pause_parked = False  # 0.23.16: la pausa ha mandato la testa da parte (il ritorno si fa sempre)
        self._pause_wait = False  # 0.23.16: righe della pausa o della ripresa non ancora confermate
        self._job_state = None  # 0.23.16: stato del laser dopo le righe del lavoro mandate (raffreddamento.LaserState)
        self.user_pause_msg = ""
        self._check = None  # verifica in corso: {"total", "done", "errors"}
        self.board_settings = {}  # ultimo $$ letto dalla scheda {numero: "valore"}
        self.settings_reads = 0  # 0.23.12: quante letture di $$ sono arrivate (per riconoscerne una nuova)
        # 0.22.6: rotativo sul motore della Z (lo imposta la finestra principale). Con True l'autofocus e le frecce
        # della Z non partono (girerebbero l'oggetto o, con l'interruttore sbagliato, il piano)
        self.rotary_z = False
        self.rotary_y = False  # 0.23.3: rotativo al posto della Y (le frecce della Y lo fanno girare)
        self.rotary_sign = 1.0  # 0.23.3: -1 con «Inverti il senso di rotazione» (vale per il solo asse del rotativo)
        self.home_guard = None  # 0.22.6: funzione chiamata prima dell'homing; se ritorna False l'homing non parte
        # 0.23.10 (Ale, 30/11): domande con le zone vietate attive. zone_confirm(tipo) -> True per andare avanti;
        # tipo «home» (ogni homing), «jog» (frecce senza homing, una volta per collegamento), «zero» (macchina senza
        # finecorsa: la testa è nello 0? una volta per collegamento)
        self.zone_confirm = None
        self._zone_jog_ok = self._zone_zero_ok = self._zone_asking = False
        self._zone_rot_told = None
        self.reset_count = 0  # 0.22.6: reset chiesti da noi (Stop compreso): chi aspetta di partire se ne accorge
        self.board_info = []  # ultimo $I
        self.firmware = ""  # 0.25.1: grblHAL o FluidNC, dal saluto o da $I (grbl_codes.firmware_di)
        self.no_homing = False  # 0.25.0: in questo collegamento la scheda ha rifiutato l'homing (error:5)
        # 0.25.0: righe già fatte prima di una ripresa. Serve solo a chi mostra l'avanzamento (barra, percento): un
        # lavoro ripreso continua dal punto dello Stop invece di ripartire da 0 %. L'invio non lo guarda mai
        self.progress_base = 0
        self._backup_done = False  # copia delle impostazioni già fatta in questa connessione
        self._travel_retry = False  # $130/$131 non credibili: ho già riletto $$ una volta
        self.line_resets = 0  # riavvii dalle linee DTR/RTS (0.17.3)
        self.baud = 115200  # velocità della porta seriale aperta
        self.last_backup = None
        self.auto_backup = True
        self.last_reply = 0.0  # ora dell'ultimo ok/error ricevuto
        self.axis_sign = (1.0, 1.0)  # dal profilo: -1 sugli assi invertiti
        self.axis_rot = 0  # 0.19.3, dal profilo: quarti di giro del piano mostrato rispetto alla macchina
        self.air_cmds = ("M8", "M9")  # dal profilo: comandi che accendono e spengono l'aria
        self.air_board = None  # 0.23.0: aria accesa secondo la scheda (campo A: del report); None = non si sa
        self.air_acc = None  # lettere del campo A: dell'ultimo report che lo diceva
        self._air_sync = False  # il pulsante si sta allineando alla scheda: non mandare niente
        self.stale_check_exit = False  # sto facendo uscire la scheda da un check mode rimasto acceso
        self.trusted_buffer = False  # scheda nota: uso tutto il buffer dichiarato in [OPT]
        # 0.23.15 (rapporto 1FAA, Evoluzione2, in prova): una scheda non «nota» che dichiara un buffer grande lo può
        # usare se supera la prova del buffer (vedi _probe_start). buffer_memory: firma della scheda -> "ok"/"no",
        # la riempie e la salva chi usa il collegamento; buffer_probe_on: la prova è permessa (funzioni in prova)
        self.buffer_declared = 0
        self.buffer_probe_on = False
        self.buffer_memory = {}
        self.buffer_probed_ok = False  # il buffer grande in uso viene dalla prova, non dall'elenco delle schede note
        self._probe = None
        self.check_stalled = False  # l'ultima verifica non ha ricevuto tutte le risposte
        # 0.23.6: scatola nera dell'invio (tempi veri di ogni riga e risposta dell'ultimo lavoro, vedi blackbox.py)
        self.box = BlackBox()
        self.job_finished.connect(lambda ok, _m: self.box.end(ok))
        self.job_finished.connect(self._zone_job_end)
        self.lost_replies = 0  # 0.18.4: risposte «ok» mai arrivate alla fine dell'ultima verifica o dell'ultimo lavoro
        self.no_g55 = False  # la scheda ha rifiutato G55 (error:20, o un altro errore su quella riga)
        self._check_end_t = 0.0
        self.last_line_t = 0.0  # 0.20.6: ora dell'ultima riga ricevuta che non sia un report di stato
        self._settings_retry = False  # 0.20.6: $$ rimasto senza risposta già riletto una volta
        # 0.23.9 (Evoluzione2: verifica lenta): alla scheda vanno solo le righe che decidono il risultato
        # (core/verifica.py). True = tutte le righe, come prima
        self.check_full = False
        self.net_prudent = True  # 0.20.6: invio a pacchi piccoli sulle porte di rete (vedi NET_BYTES)
        self.net_lines = NET_LINES  # scende a 1 dopo una riga arrivata rovinata (fino alla prossima connessione)
        self.garbled_lines = 0  # righe del lavoro arrivate rovinate alla scheda in questa connessione
        self._fire_timer = None
        self.fire_active = False
        self._af = None  # autofocus in corso: {"z": Z del tocco}
        # 0.23.9: zone vietate alla testa (core/zona.py). zone_source() -> Guardia (coordinate macchina) o None; la
        # imposta la finestra principale. zone_need_home() True = la macchina ha l'homing e le zone valgono solo dopo
        self.zone_source = None
        self.zone_need_home = None
        self._zg_let = None  # stato del G-code delle righe mandate da sole (G90/G91, unità, laser)
        self._zg_pos = None  # dove sarà la testa dopo l'ultima riga accodata (coordinate macchina)
        self._zg_told = ("", 0.0)
        self._zone_es = None
        self._zone_let_job = None  # stato del G-code alla fine del lavoro in corso (vedi _zone_job_end)
        # alzata con la Z: la Z macchina all'inizio dell'ultimo lavoro che alzava la testa (None = nessuno), se quel
        # lavoro muoveva la Z anche per conto suo, e se è finito male ed è da controllare
        self._zl_ref = None
        self._zl_own_z = False
        self._zl_watch_t = 0.0  # ora della fine del lavoro interrotto: il primo stato dopo dice dov'è la Z
        self.zone_z_pending = None  # mm di cui la Z è rimasta spostata (0.0 = non si sa quanto); None = a posto
        self._job_let = None  # 0.23.9: segue la posizione riga per riga, mentre le righe partono (vedi _job_track)
        self._job_sent_pos = None  # dove porta l'ultima riga del lavoro mandata (coordinate macchina), None = non si sa
        self._stall_idle = 0  # report «Idle» di fila con righe in viaggio e scheda muta (vedi _watch_job_stall)
        self._stall_told = False
        self._job_acked_pos = None  # dove porta l'ultima riga confermata (o da dove è partito il lavoro)
        self._stall_blind = False  # c'è stato un recupero senza prova e da allora nessun «ok» vero
        self._bf_max = None  # massimo visto del campo Bf: dei report (posti liberi, byte liberi): scheda vuota
        self.stall_recoveries = 0  # quante volte, in questo lavoro, le risposte perse sono state recuperate
        self._job_sent = []  # 0.23.9: le righe mandate davvero (job_lines sono quelle del lavoro com'era)
        self._job_origin = None  # per ogni riga mandata, l'indice della riga del lavoro da cui viene

    # ------------------------------------------------------------------ porta
    @property
    def connected(self):
        return self._ser is not None

    def connect_port(self, port, baud=115200):
        self.disconnect_port()
        self.air_board = self.air_acc = None  # 0.23.0: dell'aria della scheda nuova non si sa ancora niente
        self._reset_asked_t = time.time()  # 0.21.2: le schede Arduino si riavviano all'apertura della porta: è voluto
        self._crash_t = 0.0
        self._reset_wait = 0.0  # 0.23.12 (N1): collegamento nuovo, nessun saluto da aspettare
        try:
            if port == SIM_PORT:
                ser = SimSerial(travel=self.sim_travel)  # 0.21.2: None = la corsa di sempre (450 × 440)
            elif port == K40_PORT:
                ser = self._open_k40()
            elif netport.is_net(port):  # Wi-Fi / cavo di rete (FluidNC, grblHAL, ESP3D: telnet)
                ser = netport.NetSerial.from_port(port)
            else:
                if serial is None:
                    raise RuntimeError(tr("pyserial non è installato"))
                ser = serial.Serial(port, baud, timeout=0.1, write_timeout=2)
        except Exception as exc:  # noqa: BLE001
            from . import linux

            hint = linux.serial_hint(port, exc)  # Linux: manca il permesso del gruppo dialout (0.18.0)
            self.connection_changed.emit(False, f"Impossibile aprire {port}: {exc}" + (f"\n{hint}" if hint else ""))
            return False
        self._ser = ser
        self.port = port
        self.baud = int(baud or 115200)
        self._travel_retry = False
        self.rx_buffer = RX_BUFFER  # prudente finché $I non dice quanto è grande
        self.buffer_declared, self.buffer_probed_ok, self._probe = 0, False, None
        self.homed = False
        self._bf_max = None  # 0.23.9: un'altra scheda, altri posti
        self.homed_once = False
        self.lost_after_reboot = False  # 0.23.18: collegamento nuovo
        self.lid_open = None
        self._zone_jog_ok = self._zone_zero_ok = False  # 0.23.10: le domande delle zone valgono per un collegamento
        self._check_space = False
        self.board_settings = {}
        self.board_info = []
        self.firmware = ""
        self.no_homing = False
        self._backup_done = False
        self.stale_check_exit = False
        self.trusted_buffer = False
        self.check_stalled = False
        self.lost_replies = 0
        self.no_g55 = False
        self.net_lines = NET_LINES
        self.garbled_lines = 0
        self._settings_retry = False
        self.last_reply = time.time()
        self.connected_t = self.last_reply  # 0.23.13: da qui si conta se la scheda ha mai risposto (board_silent)
        self._check = None
        self._clear_queues()
        self._running = True
        self._read_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._read_thread.start()
        threading.Thread(target=self._poll_loop, daemon=True).start()
        self._write_raw(b"\r\n\r\n")
        self.connection_changed.emit(True, f"Connesso a {port}")
        # le schede Arduino si resettano all'apertura: attendo il banner
        _timer(1.5, self._after_connect).start()
        t0 = time.time()
        _timer(self.WAKE_AFTER_S, lambda: self._wake_if_silent(t0)).start()
        return True

    WAKE_AFTER_S = 2.5
    connected_t = 0.0

    def board_silent(self):
        """0.23.13 (rapporto 9955, iKier: collegato ma la scheda muta, e la finestra diceva «Pronta»). Porta aperta ma
        dalla scheda non è ancora arrivato niente: né uno stato né una risposta."""
        return self.connected and self.status_time <= self.connected_t and self.last_reply <= self.connected_t
    k40_links = None  # prove: funzione che dà i collegamenti grezzi (la scheda finta); None = quelli veri
    k40_board = "M2"
    k40_time_scale = 1.0

    def _open_k40(self):
        """0.22.6: apre la K40 con il primo collegamento che risponde (driver del programma originale o libusb)."""
        from .k40.ponte import K40Serial
        from .studio import lihuiyu

        links = self.k40_links() if self.k40_links is not None else lihuiyu.collegamenti()
        diario = None
        try:
            from .studio import Diario

            diario = Diario("k40", extra={"ponte": True})
        except Exception:  # noqa: BLE001 — senza diario si lavora lo stesso
            diario = None
        errors = []
        for link in links:
            try:
                ser = K40Serial(link, scheda=self.k40_board, diario=diario, scala_tempo=self.k40_time_scale)
                ser.scatola = self.box  # 0.23.6: entrate, uscite e chiusure del ponte sulla linea del tempo
                return ser
            except Exception as ex:  # noqa: BLE001
                errors.append(f"{getattr(link, 'nome', type(link).__name__)}: {ex}")
        why = lihuiyu.MOTIVI.get(lihuiyu.perche_nessun_collegamento(), "")
        raise RuntimeError(tr("nessun collegamento con la K40") + (f" ({'; '.join(errors)})" if errors else "")
                           + (f" — {why}" if why else ""))

    def _box_port(self):
        """Che tipo di collegamento è, per la scatola nera (mai indirizzi o nomi della rete)."""
        if self.port == SIM_PORT:
            return "simulatore"
        if self.port == K40_PORT:
            return "K40"
        return "rete" if netport.is_net(self.port or "") else "seriale"

    def virtual_port(self):
        """Porta che non è un cavo seriale: simulatore, rete o K40 (niente riavvii dalla porta, copie, velocità)."""
        return self.port in (SIM_PORT, K40_PORT) or netport.is_net(self.port or "")

    def _wake_if_silent(self, t0):
        """Alcune schede ESP32 (per esempio con il chip USB CH9102) dopo l'apertura della porta restano mute finché non
        si preme il loro pulsante di reset. Se in questi secondi la scheda non ha mai risposto, le mando un reset
        morbido (Ctrl+X, come il pulsante «reset» di GRBL): una scheda muta non sta eseguendo niente per noi.
        Una volta sola; niente in Wi-Fi e con il simulatore. Se non basta, la finestra principale lo dice."""
        if not self.connected or self.virtual_port():
            return False
        if self.status_time > t0 or self.last_reply > t0:
            return False
        self.message.emit(tr("La scheda non risponde: le mando un reset (Ctrl+X), come il pulsante sulla scheda"))
        self.note.emit(f"la scheda non ha mai risposto in {time.time() - t0:.1f} s: reset morbido (Ctrl+X)")  # 0.23.13
        self.realtime(0x18)
        self._clear_queues()  # $I e $$ mandati prima sono persi: li richiedo quando la scheda è ripartita

        def again():
            if not self.connected:
                return
            if self.status_time <= t0 and self.last_reply <= t0 and self._line_reset():
                # 0.17.3: muta anche dopo il Ctrl+X (visto con CH9102 + grblHAL: all'apertura della porta l'ESP32
                # finisce in modalità di programmazione, dove GRBL non gira). Riavvio vero dalle linee della porta,
                # come il pulsante: poi la scheda ha bisogno di qualche secondo per ripartire.
                _timer(self.BOOT_WAIT_S, again_info).start()
                return
            again_info()

        def again_info():
            if self.connected:
                if self.board_silent():  # 0.23.13
                    self.note.emit("dopo i riavvii la scheda non ha ancora mandato niente")
                self.request_info()
                self.request_settings()
        _timer(1.5, again).start()
        return True

    BOOT_WAIT_S = 3.0  # dopo il riavvio dalle linee DTR/RTS: avvio dell'ESP32 e di GRBL

    def _line_reset(self):
        """Riavvio dalla porta USB, come il pulsante di reset di una scheda ESP32: è la sequenza dello strumento
        ufficiale di programmazione (esptool, «hard reset»). DTR spento = pin di avvio libero, quindi la scheda
        riparte normale e non in programmazione; RTS acceso per un attimo = reset. Le due linee restano spente.
        Solo porte seriali vere; False se la porta non le gestisce."""
        from .machines import hard_reset

        ser = self._ser
        if ser is None or self.port == SIM_PORT or netport.is_net(self.port or "") \
                or not hasattr(ser, "dtr") or not hasattr(ser, "rts"):
            return False
        self.message.emit(tr("La scheda non risponde nemmeno al Ctrl+X: la riavvio dalla porta USB, come il pulsante "
                             "di reset"))
        self._reset_asked_t = time.time()
        if not hard_reset(ser):  # porta che non gestisce le linee: resta l'avviso della finestra
            self.note.emit("muta anche dopo il Ctrl+X; la porta non lascia muovere le linee DTR/RTS")  # 0.23.13
            return False
        # 0.23.13: nel registro, così un rapporto dice che cosa è stato provato (prima andava solo nella barra)
        self.note.emit("muta anche dopo il Ctrl+X: riavvio dalle linee DTR/RTS della porta USB, attendo "
                       f"{self.BOOT_WAIT_S:.0f} s")
        self._reset_asked_t = time.time() + self.BOOT_WAIT_S  # il banner arriva dopo l'avvio dell'ESP32
        self.line_resets += 1
        self._zone_z_lost()  # 0.23.9: riavvio vero della scheda: il contatore della Z riparte da zero
        return True

    def _after_connect(self):
        if self.connected:
            self.request_info()
            self.request_settings()

    def disconnect_port(self, reason=None):
        ser = self._ser
        if ser is None:
            return
        self._running = False
        self._ser = None
        if self._fire_timer is not None:  # puntino o Lucciola accesi: l'M5 qui sotto li spegne
            self._fire_timer.cancel()
            self._fire_timer = None
        self.fire_active = False
        try:
            ser.write(b"M5\n")
            ser.close()
        except Exception:  # noqa: BLE001
            from . import diag as _diag

            _diag.ignored("chiusura della porta: M5")
        self._clear_queues()
        self._end_check(None)
        if self._af is not None:
            self._af_fail(tr("Connessione chiusa durante l'autofocus."))
        if self._job_active:
            self._job_active = False
            self.job_finished.emit(False, tr("Connessione chiusa durante il lavoro"))
        self._zone_z_lost()  # 0.23.9: la Z di partenza di un lavoro interrotto con la testa alzata non vale più
        self.last_status = {"state": "Disconnesso"}
        self.connection_changed.emit(False, reason or "Disconnesso")

    # --------------------------------------------------------------- scrittura
    def _write_raw(self, data):
        ser = self._ser
        if ser is None:
            return
        try:
            with self._wlock:
                ser.write(data)
        except Exception as exc:  # noqa: BLE001
            self.disconnect_port(tr("Errore di scrittura: {0}", exc))

    def _clear_queues(self):
        self._zg_pos = None
        self._zg_let = None  # 0.23.9: le code si svuotano a un reset o a uno scollegamento: la scheda riparte da G90
        with self._lock:
            self._epoch += 1  # 0.23.7: le righe già prese da _pump e non ancora scritte non devono più partire
            self._pending.clear()
            self._inflight.clear()
            self.user_paused = False
            self._cool = None
            self._pause_wait = False
        self.frenata.azzera()

    def send_line(self, line, tag=None):
        line = line.strip()
        if not line or not self.connected:
            return
        if (tag is None and not self._backup_done and _WRITE_RE.match(line) and self.board_settings
                and self.port not in (SIM_PORT, K40_PORT)):
            # prima di cambiare un'impostazione della scheda: copia di tutte le impostazioni ($$)
            self._backup_done = True
            try:
                from . import board_backup

                from . import motori_fermi  # 0.23.12: mai il 255 temporaneo di una calibrazione al posto del suo

                self.last_backup = board_backup.save(motori_fermi.veri(self, self.board_settings), self.board_info,
                                                     tr("prima della modifica {0}", _mask(line)), self.port or "")
            except (OSError, ValueError):
                self.last_backup = None
        lines = [line]
        if not str(tag or "").startswith("check") and tag not in QUERY_TAGS:
            lines = self._zone_line(line)
            if not lines:
                return
        with self._lock:
            if self.user_paused and self._job_active:
                # 0.23.16 (riesame): in pausa il comando passa davanti alle righe del lavoro e parte subito. Prima
                # finiva in fondo alla coda e, per mandarlo, partivano tutte le righe del livello dopo senza Riprendi
                at = 0
                while at < len(self._pending) and self._pending[at].tag not in JOB_TAGS:
                    at += 1
                for k, one in enumerate(lines):
                    self._pending.insert(at + k, _Cmd(one, tag))
                if tag not in QUERY_TAGS:  # le domande alla scheda ($$, $I) non muovono niente
                    self._pause_touched = True
            else:
                for one in lines:
                    self._pending.append(_Cmd(one, tag))
        self._pump()

    # ------------------------------------------------------- 0.23.9: zone vietate alla testa
    def zone_guard(self):
        """La Guardia delle zone vietate in uso, o None."""
        src = self.zone_source
        if src is None:
            return None
        try:
            g = src()
        except Exception:  # noqa: BLE001 — un errore qui non deve fermare la macchina: niente zone
            return None
        asse = "Y" if self.rotary_y else "Z" if self.rotary_z else None
        if not g or asse is None:
            self._zone_rot_told = None
        elif self._zone_rot_told != asse:  # l'avviso una volta per ogni volta che si monta il rotativo
            self._zone_rot_told = asse
            if asse == "Y":
                self.message.emit(tr("Rotativo sul Y: le zone vietate alla testa sono spente (il Y fa girare "
                                     "l'oggetto, non muove la testa sul piano)"))
            else:
                self.message.emit(tr("Rotativo sulla Z: le zone vietate valgono su X e Y, la testa non si alza mai "
                                     "per passarci sopra"))
        if g and asse == "Y":
            # 0.23.10 (Ale, 30/11): con il rotativo sul Y il Y fa girare l'oggetto, le zone disegnate sul piano non
            # corrispondono più a niente: spente
            return None
        return g if g else None

    def _zone_ask(self, tipo):
        """0.23.10: domanda alla persona (finestra principale). Senza domanda possibile si va avanti."""
        ask = self.zone_confirm
        if ask is None:
            return True
        if self._zone_asking:
            return False  # una domanda è già aperta (frecce tenute premute): intanto niente
        self._zone_asking = True
        try:
            return bool(ask(tipo))
        except Exception:  # noqa: BLE001
            return True
        finally:
            self._zone_asking = False

    def _zone_zero_check(self):
        """0.23.10: macchina senza finecorsa con zone vietate: la posizione è quella dell'accensione. Una volta per
        collegamento si chiede se la testa era nello 0 -> True per andare avanti."""
        need = self.zone_need_home
        try:
            senza = need is not None and not bool(need())
        except Exception:  # noqa: BLE001
            senza = False
        if not senza or self._zone_zero_ok:
            return True
        if self._zone_ask("zero"):
            self._zone_zero_ok = True
            return True
        return False

    def head_mpos(self):
        """Posizione macchina (x, y) dell'ultimo report, o None."""
        st = self.last_status
        if st.get("MPos"):
            return float(st["MPos"][0]), float(st["MPos"][1])
        if st.get("WPos"):
            w, o = st["WPos"], st.get("WCO") or self._wco
            return float(w[0]) + float(o[0]), float(w[1]) + float(o[1])
        return None

    def _zone_unhomed(self):
        need = self.zone_need_home
        try:
            # 0.23.10: dopo un allarme, un reset in movimento o un riavvio della scheda la posizione è persa
            # (homed torna False): finché non si rifà l'homing le zone non si possono controllare
            return bool(need()) and not (self.homed_once and self.homed) if need is not None else False
        except Exception:  # noqa: BLE001
            return False

    def _zone_start(self):
        with self._lock:
            busy = bool(self._pending or self._inflight)
        if busy and self._zg_pos is not None:
            return self._zg_pos
        return self.head_mpos()

    def _zone_tell(self, rif):
        """Messaggio di una zona (al massimo uno uguale ogni 3 s: il joystick ne chiederebbe a raffica)."""
        msg = rif.get("msg", "")
        last, t = self._zg_told
        if msg != last or time.time() - t > 3.0:
            self._zg_told = (msg, time.time())
            self.message.emit(msg)
            self.zone_refused.emit(rif)

    def _zone_line(self, line):
        """Una riga mandata da sola, controllata con le zone -> righe da accodare ([] = non parte)."""
        guard = self.zone_guard()
        if guard is None:
            return [line]
        from .core import zona

        if self._zg_let is None:
            self._zg_let = zona.Lettore(g54=self._wco[:2], laser_mode=self._laser_mode())
        let = self._zg_let
        # l'offset che la scheda dice adesso è quello del sistema in vigore (G92 compreso)
        let.offs[let.sistema] = (float(self._wco[0]) - let.g92[0], float(self._wco[1]) - let.g92[1])
        up = line.upper().replace(" ", "")
        if up.startswith("$H"):
            # 0.23.10 (Ale, 30/11): l'homing va dritto verso l'angolo e non si può deviare: si chiede ogni volta
            if not self._zone_ask("home"):
                self.message.emit(tr("Homing annullato"))
                return []
            self._zg_pos = None
            return [line]
        start = self._zone_start()
        if self._zone_unhomed() or start is None:
            try:
                moving = zona.Lettore(start or (0.0, 0.0), self._wco[:2]).passo(line)
            except zona.Ignoto:
                moving = [None]
            if not moving:
                return [line]
            if all(t is not None and t.jog and t.relativo for t in moving):
                # le frecce servono per arrivare all'homing; 0.23.10: con le zone attive una domanda per collegamento
                if not self._zone_jog_ok:
                    if not self._zone_ask("jog"):
                        self.message.emit(tr("Frecce ferme: fai prima l'homing, così le zone vietate contano"))
                        return []
                    self._zone_jog_ok = True
                return [line]
            if start is None:
                msg = tr("C'è una zona vietata alla testa e non so ancora dov'è la testa: aspetta un momento e riprova")
            else:
                msg = tr("C'è una zona vietata alla testa: fai prima l'homing, se no non so dove sia la testa sul "
                         "piano")
            self._zone_tell({"msg": msg, "riga": 0, "zona": None, "punto": start})
            return []
        try:
            moving = zona.Lettore(start, self._wco[:2]).passo(line)
        except zona.Ignoto:
            moving = [None]
        if moving and not self._zone_zero_check():
            self.message.emit(tr("Movimento annullato: con le zone vietate serve sapere che la testa è partita dallo 0"))
            return []
        out, rif = zona.una_riga(let, line, guard, start)
        if rif is not None:
            self._zone_tell(rif)
            return []
        self._zg_pos = let.pos
        if len(out) > 1:
            self.note.emit(f"zona vietata: «{_mask(line)}» gira intorno ({len(out)} righe)")
        return out

    def zone_check_points(self, points, laser_on):
        """0.23.9: una spezzata in coordinate macchina (Contorno) prima di mandarla. Con il laser acceso nessun pezzo
        può entrare in una zona -> True se si può mandare (altrimenti il messaggio è già partito)."""
        guard = self.zone_guard()
        if guard is None or not points:
            return True
        if self._zone_unhomed():
            self._zone_tell({"msg": tr("C'è una zona vietata alla testa: fai prima l'homing, se no non so dove sia la "
                                       "testa sul piano"), "riga": 0, "zona": None, "punto": None})
            return False
        if not self._zone_zero_check():
            return False
        if not laser_on:
            return True  # a laser spento ogni riga gira da sola intorno alle zone (send_line)
        pts = [(float(x), float(y)) for x, y in points]
        for a, b in zip(pts, pts[1:]):
            k = guard.taglia(a, b)
            if k is None:
                k = guard.zona_di(a)
            if k is not None:
                self._zone_tell({"msg": tr("Il contorno con il laser acceso passerebbe nella zona vietata {0}: non "
                                           "parte. Fallo a laser spento, o sposta il disegno", guard.nome(k)),
                                 "riga": 0, "zona": k, "punto": a})
                return False
        return True

    def window(self):
        """0.20.6: quanto si manda alla scheda prima delle sue risposte -> (byte, righe; None = senza limite di righe).
        Sul cavo e con le schede che parlano direttamente in rete (FluidNC, grblHAL): tutto il buffer. Sulle altre
        porte di rete: pacchi piccoli (NET_BYTES, net_lines)."""
        if self.net_prudent and netport.is_net(self.port or "") and (not self.trusted_buffer
                                                                     or self.net_lines < NET_LINES):
            # 0.23.17: dopo una riga arrivata rovinata (net_lines = 1) una riga per volta anche sulle schede con il
            # buffer già provato: lì prima net_lines non contava, e la seconda verifica non sarebbe stata prudente
            return min(self.rx_buffer, NET_BYTES), self.net_lines
        return self.rx_buffer, None

    def _pump(self):
        with self._pump_lock:
            to_send = []
            limit, max_lines = self.window()
            with self._lock:
                used = sum(c.length for c in self._inflight)
                while self._pending and (used + self._pending[0].length <= limit or (
                        not self._inflight and limit < self.rx_buffer)):  # riga più lunga del pacco: da sola
                    if max_lines is not None and len(self._inflight) >= max_lines:
                        break
                    # 0.20.6: una lettura ($$, $I) viaggia da sola: niente insieme a lei, lei solo a scheda libera
                    if self._inflight and (self._pending[0].tag in QUERY_TAGS
                                           or any(c.tag in QUERY_TAGS for c in self._inflight)):
                        break
                    if self._stopping:
                        break  # 0.25.0: Stop premuto: fino al reset non parte più niente
                    if self.frenata.trattiene(self._pending[0]):
                        break  # 0.25.0: la testa sta ancora frenando
                    if self._pending[0].tag == "job_pause":
                        break  # 0.20.2: pausa M0: non parte niente finché la macchina non è ferma e la persona riprende
                    if self.user_paused and self._pending[0].tag in JOB_TAGS:
                        break  # 0.23.16: in pausa nessuna riga del lavoro, qualunque cosa chiami _pump
                    if self._pause_wait and self._pending[0].tag in JOB_TAGS:
                        # 0.23.16 (riesame 2): le righe del lavoro partono solo quando quelle della pausa/ripresa sono
                        # state confermate, così un errore su una di loro ferma il lavoro prima che riparta
                        if any(c.tag in PAUSE_TAGS for c in self._inflight):
                            break
                        self._pause_wait = False
                    cool = self._cool
                    if cool is not None and cool["hold"] and self._pending[0].tag in JOB_TAGS:
                        break  # 0.23.16: pausa di raffreddamento: il lavoro si ferma dopo il punto sicuro
                    cmd = self._pending.popleft()
                    if cmd.tag == "job" and self._job_state is not None:
                        self._job_state.feed(cmd.line)
                        if cool is not None and cool["armed"] and self._job_state.safe(self._laser_mode()):
                            cool["hold"] = True  # questa riga parte, le prossime aspettano la pausa
                    self._inflight.append(cmd)
                    used += cmd.length
                    to_send.append(cmd)
                epoch = self._epoch
            now = time.time()
            for cmd in to_send:
                cmd.t = now
                # 0.23.7: fra «tolta dalla coda» e «scritta» un altro filo può aver fermato tutto (Stop, reset, cavo
                # staccato): la riga appartiene a un lavoro che non c'è più e non va mandata a una scheda appena
                # ripartita. Il controllo e la scrittura stanno sotto lo stesso lucchetto del reset (_gate)
                with self._gate:
                    if epoch != self._epoch or self._stopping:
                        break
                    self._write_raw((cmd.line + "\n").encode())
                if cmd.tag == "job":
                    self._job_track(cmd)
                    self.box.sent(cmd.data, cmd.length, len(self._inflight), used)
                # 0.19.5: i pezzetti del joystick non riempiono la console. 0.23.2 (Evoluzione2, rapporto 5831): nemmeno
                # le righe della verifica: con una foto da 27 000 righe la finestra restava ferma due volte per 29 s
                if cmd.tag not in ("job", "joy", "check", "probe"):
                    self.line_sent.emit(_mask(cmd.line))  # console, registro, comando a distanza: mai la password

    # ------------------------------------------------ prova del buffer (0.23.15)
    PROBE_DWELL_S = 0.6  # la scheda sta ferma su una pausa e intanto le righe si accumulano nel suo buffer
    PROBE_WAIT_S = 4.0  # entro questo tempo devono essere tornate tutte le risposte
    PROBE_TRIES = 12  # tentativi di partire (uno al secondo) aspettando la scheda ferma e libera

    def board_signature(self):
        """Firma della scheda per ricordare l'esito della prova: le righe [VER:…] e [OPT:…] di $I."""
        return " ".join(l.strip() for l in self.board_info if l.startswith(("[VER:", "[OPT:")))

    def _probe_full(self):
        return max(RX_BUFFER, min(self.buffer_declared - 2, 1022))

    def _probe_plan(self):
        """Dopo $I: la scheda dichiara un buffer più grande di quello prudente ma non è fra quelle note. Se l'esito è
        già ricordato lo si usa; altrimenti, se la prova è permessa, la si mette in programma."""
        if self.trusted_buffer or self.buffer_declared - 2 <= RX_BUFFER:
            return
        if not self.buffer_probe_on or self.port in (SIM_PORT, K40_PORT) and not getattr(self, "probe_sim", False):
            return
        if netport.is_net(self.port or ""):
            return  # in rete la finestra è già decisa da net_prudent: fuori dalla prova
        esito = self.buffer_memory.get(self.board_signature())
        if esito == "ok":
            self.rx_buffer, self.buffer_probed_ok = self._probe_full(), True
            self.note.emit(f"buffer {self.rx_buffer} byte: prova del buffer già superata da questa scheda")
        elif esito is None:
            _timer(1.0, lambda: self._probe_start(self.PROBE_TRIES)).start()

    def _probe_start(self, tries):
        """La prova: una pausa (G4) e, subito dietro, tante pause da zero secondi quante ne servono a riempire il
        buffer dichiarato. Nessun movimento, niente laser, nessuno stato cambiato. Se il buffer è davvero quello
        dichiarato tornano tutte le risposte; se è più piccolo, o la scheda perde risposte sotto raffica, ne tornano
        meno: allora si resta alla finestra prudente."""
        if (not self.connected or self._probe is not None or self.trusted_buffer or self.buffer_probed_ok
                or self.buffer_memory.get(self.board_signature()) is not None):
            return
        fermo = (self.last_status.get("state") == "Idle" and not self._job_active and self._check is None
                 and not self.busy)
        if not fermo:
            if tries > 1:
                _timer(1.0, lambda: self._probe_start(tries - 1)).start()
            return
        full = self._probe_full()
        testa = f"G4 P{self.PROBE_DWELL_S:g}"
        n = max(1, (full - len(testa) - 1) // 6)  # «G4 P0» più l'a capo: 6 byte
        self._probe = {"t0": time.time(), "n": n + 1, "ok": 0, "bad": 0, "full": full, "firma": self.board_signature()}
        self.note.emit(f"prova del buffer: {n + 1} righe, {len(testa) + 1 + 6 * n} byte su {self.buffer_declared} "
                       f"dichiarati")
        self.rx_buffer = full
        self.send_line(testa, tag="probe")
        for _ in range(n):
            self.send_line("G4 P0", tag="probe")

    def _probe_reply(self, ok):
        p = self._probe
        if p is None:
            return
        p["ok" if ok else "bad"] += 1
        if p["ok"] + p["bad"] >= p["n"]:
            self._probe_end(p["bad"] == 0, f"{p['ok']} risposte su {p['n']}"
                            + (f", {p['bad']} righe rifiutate" if p["bad"] else ""))

    def _watch_probe(self):
        p = self._probe
        if p is not None and time.time() - p["t0"] > self.PROBE_WAIT_S:
            self._probe_end(False, f"{p['ok']} risposte su {p['n']} in {self.PROBE_WAIT_S:g} s")

    def _probe_end(self, ok, come):
        p, self._probe = self._probe, None
        if p is None:
            return
        if not ok:
            self.rx_buffer = RX_BUFFER
            with self._lock:  # le righe della prova rimaste senza risposta non devono tenere occupata la finestra
                self._inflight = type(self._inflight)(c for c in self._inflight if c.tag != "probe")
                self._pending = type(self._pending)(c for c in self._pending if c.tag != "probe")
        self.buffer_probed_ok = bool(ok)
        self.buffer_memory[p["firma"]] = "ok" if ok else "no"
        self.note.emit(f"prova del buffer: {'superata' if ok else 'non superata'} ({come}); finestra di invio "
                       f"{self.rx_buffer} byte")
        self.buffer_probed.emit(p["firma"], bool(ok))
        self._pump()

    def buffer_revoke(self, perche):
        """Il buffer grande preso dalla prova ha dato problemi durante un lavoro o una verifica: si torna alla
        finestra prudente e l'esito ricordato diventa «no»."""
        if not self.buffer_probed_ok:
            return
        self.buffer_probed_ok = False
        self.rx_buffer = RX_BUFFER
        firma = self.board_signature()
        self.buffer_memory[firma] = "no"
        self.note.emit(f"buffer grande tolto ({perche}): finestra di invio {RX_BUFFER} byte")
        self.buffer_probed.emit(firma, False)

    def realtime(self, byte):
        if byte == 0x18 or byte == b"\x18":
            self._reset_asked_t = time.time()  # il banner che arriverà è la risposta al nostro reset
            self._reset_wait = self._reset_asked_t  # 0.23.12 (N1): un lavoro nuovo aspetta quel saluto
        self._write_raw(bytes([byte]) if isinstance(byte, int) else byte)

    # --------------------------------------------------------- comandi utente
    def request_settings(self):
        self.send_line("$$", tag="settings")

    def request_info(self):
        self.send_line("$I", tag="info")

    def write_setting(self, number, value):
        self.send_line(f"${number}={value}")

    def home(self):
        """-> True se l'homing è stato chiesto alla scheda, False se la guardia l'ha rifiutato (0.23.11)."""
        if self.home_guard is not None and not self.home_guard():
            return False
        self._home_alarm = False
        self.send_line("$H")
        return True

    def unlock(self):
        self.send_line("$X")

    def soft_reset(self):
        self.box.mark("reset")
        self.reset_count += 1
        # 0.23.7: prima si svuotano le code (da qui nessuna riga già presa da _pump parte più), poi il reset: tutti e
        # due sotto il lucchetto delle righe (_gate), così fra l'uno e l'altro non passa niente
        with self._gate:
            self._clear_queues()
            self.realtime(0x18)
        # 0.21.2: il reset spegne il laser sulla scheda; prima FreeLaserCut continuava a credere accesi Puntino e
        # Lucciola (pulsante giallo, tempo che correva) dopo uno Stop
        if self.fire_active:
            if self._fire_timer is not None:
                self._fire_timer.cancel()
                self._fire_timer = None
            self.fire_active = False
        if self._af is not None:
            self._af_fail(tr("Autofocus interrotto."))
        self._end_check(None)
        if self._job_active:
            self._job_active = False
            self.job_finished.emit(False, "Lavoro interrotto (reset)")

    def feed_hold(self):
        self.box.mark("pausa")
        self.realtime(b"!")

    def resume(self):
        if self.user_paused:  # 0.20.2: «Riprendi» della barra durante una pausa fra i livelli
            self.resume_user_pause()
            return
        self.box.mark("ripresa")
        self.realtime(b"~")

    def jog(self, dx=0.0, dy=0.0, feed=3000, tag=None):
        sx, sy = self.axis_sign  # assi invertiti nel profilo: «su» sul piano resta «su» per la testa
        k = int(self.axis_rot or 0) % 4
        if k == 1:  # piano ruotato (0.19.3): lo spostamento sul piano, visto dalla macchina (come profile.frame_delta)
            dx, dy = dy, -dx
        elif k == 2:
            dx, dy = -dx, -dy
        elif k == 3:
            dx, dy = -dy, dx
        dx, dy = dx * sx, dy * sy
        if self.rotary_y and self.rotary_sign < 0:  # 0.23.3: rotativo con il senso invertito, solo il suo asse
            dy = -dy
        parts = []
        if dx:
            parts.append(f"X{dx:.3f}")
        if dy:
            parts.append(f"Y{dy:.3f}")
        if parts:
            # 0.23.3: sulla K40 i pezzetti del joystick si riconoscono («;JOY»): il ponte ne fa un movimento continuo
            joy = " ;JOY" if tag == "joy" and self.port == K40_PORT else ""
            self.send_line(f"$J=G91 G21 {' '.join(parts)} F{feed:.0f}{joy}", tag=tag)

    def jog_to(self, x, y, feed=6000):
        """Va a una posizione assoluta di lavoro (doppio clic sul piano)."""
        self.send_line(f"$J=G90 G21 X{x:.3f} Y{y:.3f} F{feed:.0f}")

    def jog_cancel(self, tag=None):
        """Ferma il jog. Con tag (0.19.5, joystick): prima toglie dalla coda i pezzetti di quel tag non ancora
        mandati, così dopo l'arresto la testa non riparte."""
        self._zg_pos = None  # 0.23.9: la testa si ferma dove si trova, non dove sarebbe arrivata
        self.frenata.ferma(tag)  # 0.25.0: un arresto solo per ogni movimento vero

    def jog_unblock(self):
        """0.25.0, «Sblocca» sotto le frecce: la scheda non risponde più agli spostamenti. Reset morbido (le righe
        rimaste si buttano, il laser si spegne, la testa non si muove). Mai durante un lavoro."""
        if self.connected and not self._job_active and self._check is None:
            self.soft_reset()

    def queued(self, tag):
        """Quanti comandi con questo tag sono in coda o mandati e in attesa dell'«ok» della scheda."""
        with self._lock:
            return sum(1 for c in self._pending if c.tag == tag) + sum(1 for c in self._inflight if c.tag == tag)

    def set_work_origin(self):
        self.send_line("G10 L20 P1 X0 Y0")

    def go_to_origin(self, feed=6000):
        self.send_line(f"$J=G90 G21 X0 Y0 F{feed:.0f}")

    def air(self, on):
        if self._air_sync:  # 0.23.0: il pulsante segue la scheda, non è la persona che lo preme
            return
        cmd = self.air_cmds[0] if on else self.air_cmds[1]  # 0.18.5: dal profilo (M8, M7 o nessun comando)
        if not cmd:
            self.message.emit(tr("Nel profilo della macchina l'aria è «nessun comando»: accendila a mano."))
            return
        if self._job_active and cmd in ("M7", "M8", "M9") and self.connected:
            # 0.23.0 (rapporto 8595, Sculpfun S9): con un lavoro in corso o in pausa M9 finiva in coda dietro a tutte
            # le righe del lavoro e l'aria si spegneva solo alla fine (in pausa mai). GRBL 1.1 ha due comandi immediati
            # che invertono l'aria (0xA0 = M8, 0xA1 = M7), validi a macchina ferma, durante il lavoro e in pausa.
            self._air_realtime(on)
            return
        self.send_line(cmd)

    def _air_realtime(self, on):
        """0.23.0: accende o spegne l'aria subito, senza passare dalla coda. Si inverte solo quello che va invertito:
        se la scheda ha già detto com'è l'aria (campo A:), si guarda quello; se no si va con il pulsante."""
        flood = self.air_cmds[0] != "M7"
        if on:
            if self.air_board is True:
                return
            codes = [0xA0 if flood else 0xA1]
        else:
            if self.air_board is False:
                return
            acc = self.air_acc or ""
            codes = [c for ch, c in (("F", 0xA0), ("M", 0xA1)) if ch in acc] or [0xA0 if flood else 0xA1]
        for c in codes:
            self.realtime(c)
        # quello che si è chiesto vale subito (due pressioni di fila prima del report non si perdono); il report
        # successivo della scheda conferma o corregge
        self.air_board = bool(on)
        self.air_acc = ("F" if flood else "M") if on else ""
        self._air_rt_t = time.time()  # un report partito prima del comando direbbe ancora l'aria di prima
        self.note.emit(f"aria {'accesa' if on else 'spenta'} con il comando immediato "
                       f"{' '.join(hex(c) for c in codes)} (righe in coda: lavoro in corso o in pausa)")

    @property
    def wco(self):
        return tuple(self._wco[:2])

    def frame(self, min_x, min_y, max_x, max_y, feed=6000):
        """Contorno: la testa percorre il perimetro del lavoro a laser spento (jog)."""
        pts = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y), (min_x, min_y)]
        for x, y in pts:
            self.send_line(f"$J=G90 G21 X{x:.3f} Y{y:.3f} F{feed:.0f}")

    def goto_machine(self, x, y, feed=6000, tag=None):
        """Spostamento in coordinate macchina (G53), a laser spento."""
        self.send_line(f"$J=G53 G21 X{x:.3f} Y{y:.3f} F{feed:.0f}", tag=tag)

    # ------------------------------------------------------- invio di un lavoro
    def ready_after_check(self):
        """0.22.6: dopo una verifica, la scheda è davvero ripartita? Serve uno stato letto DOPO la fine della verifica e
        che non sia più «Check». Con GRBL classico succede in pochi decimi di secondo; la Ortur con GrblHAL del rapporto
        08D5 risponde «ok» e poi si riavvia per circa 2 s: partire prima voleva dire righe perse e un $C in più."""
        if not self.connected or self.stale_check_exit:
            return False
        return self.status_time > self._check_end_t and self.last_status.get("state") not in ("Check", None)

    def check_settling(self):
        """0.22.6: la verifica è appena finita e l'ultimo stato «Check» può essere quello di prima: non è una scheda
        rimasta in modalità di prova."""
        return (self.last_status.get("state") == "Check" and not self.stale_check_exit
                and 0 < time.time() - self._check_end_t < CHECK_SETTLE_S and self.status_time <= self._check_end_t)

    RESET_REPLY_S = 2.0  # 0.23.12 (N1): quanto un lavoro nuovo aspetta il saluto della scheda dopo il nostro reset

    def _attendi_reset(self):
        """0.23.12 (N1, riesame della 0.23.11): Stop e subito Avvia. Lo Stop manda il reset; se il lavoro nuovo partiva
        prima del saluto della scheda («Grbl …»), le sue prime righe partivano, poi il saluto arrivava, veniva preso
        per un riavvio «durante il lavoro» e il lavoro nuovo era abbandonato senza M5: l'ultima riga arrivata alla
        scheda poteva essere un tratto acceso (con M3 il laser resta acceso a testa ferma). Qui si aspetta il saluto,
        al più RESET_REPLY_S secondi dal reset; il saluto lo legge il filo di lettura, quindi l'attesa non lo ferma.
        -> True se non c'era niente da aspettare o il saluto è arrivato, False se il tempo è scaduto."""
        t0 = self._reset_wait
        if not t0:
            return True
        if threading.current_thread() is getattr(self, "_read_thread", None):
            return False  # dal filo di lettura il saluto non potrebbe arrivare: niente attesa
        end = t0 + self.RESET_REPLY_S
        while self._reset_wait == t0 and self._running and self._ser is not None and time.time() < end:
            time.sleep(0.005)
        if self._reset_wait == t0:
            self._reset_wait = 0.0
            if self._running and self._ser is not None:
                self.note.emit("lavoro nuovo: la scheda non ha salutato dopo il reset entro "
                               f"{self.RESET_REPLY_S:g} s, parto lo stesso")
            return False
        return True

    def _spegni_dopo_riavvio(self):
        """0.23.12 (N1): un lavoro abbandonato perché la scheda si è riavviata finisce comunque con M5. Le righe
        partite prima del saluto la scheda può averle ancora da eseguire: l'M5 arriva dopo di loro e spegne."""
        if self.connected:
            self.send_line("M5", tag="spegni")

    prossimo_di_servizio = False  # 1.0: il programma che sta per partire è di una calibrazione (camera.AutoCam._manda)
    job_di_servizio = False  # …e quello in corso, o l'ultimo finito, lo è

    def stream_job(self, lines):
        self.job_di_servizio, self.prossimo_di_servizio = bool(self.prossimo_di_servizio), False
        self.job_clock = None  # 0.23.5: il tempo che manca è del lavoro che parte adesso
        self._attendi_reset()
        if self.check_settling():
            # 0.22.6: niente $C in più (rimetterebbe la scheda in prova): si aspetta che la scheda sia ripartita
            self.job_finished.emit(False, tr("La scheda sta ancora ripartendo dopo la verifica: riprova tra qualche "
                                             "secondo."))
            return
        if self.last_status.get("state") == "Check" or self.stale_check_exit:
            self.exit_stale_check()
            self.job_finished.emit(False, tr("La scheda era ancora in modalità di prova: la sto facendo uscire. "
                                             "Riprova tra qualche secondo."))
            return
        orig, raw_index = _clean_lines_index(lines)
        if not orig:
            self.job_finished.emit(False, tr("Il file non contiene comandi G-code"))
            return
        # 0.23.9: zone vietate alla testa. `orig` è il lavoro com'era (serve alla ripresa e al lavoro salvato sul
        # disco: ripartendo, le strade intorno alle zone si rifanno dalla posizione di quel momento); `clean` sono le
        # righe mandate davvero, con le strade intorno e le alzate
        try:
            track = self._lettore_iniziale()  # prima di _zone_job, che azzera lo stato delle righe mandate a mano
        except Exception:  # noqa: BLE001 — seguire la posizione è un aiuto, non deve fermare un lavoro
            track = None
        clean, origin = self._zone_job(orig)
        if clean is None:
            return
        if origin is not None:
            from array import array

            raw_index = array("q", (raw_index[k] for k in origin))  # gli indici restano quelli delle righe ricevute
        too_long = self._too_long(clean)
        if too_long:
            self.job_finished.emit(False, too_long)
            return
        if self.fire_active:  # 0.18.7: puntino o Lucciola accesi: si spengono prima del lavoro
            self.fire(False)
        self._job_total = len(clean)
        self._job_done = 0
        self._job_idle = 0
        self.job_clock = JobClock(len(clean), coda=self.planner_blocks)
        self._job_raw_index = raw_index
        self._job_active = True
        self._job_t0 = time.time()  # 0.23.19: un allarme arrivato da qui in poi è quello che ha fermato il lavoro
        self.job_lines = orig
        self._job_sent = clean
        self._job_origin = origin
        self._job_let = track
        self._job_path = collections.deque([(-1, track.pos if track is not None else None)], maxlen=700)
        self._job_sent_pos = track.pos if track is not None else None
        self._stall_idle, self._stall_told, self.stall_recoveries = 0, False, 0
        self._job_acked_pos, self._stall_blind = self._job_sent_pos, False
        self.job_acked = 0
        self.lost_replies = 0
        self._g55_told = False
        self.last_reply = time.time()  # 0.18.4: il silenzio si conta da qui (risposte perse alla fine del lavoro)
        self.user_paused = False
        from . import raffreddamento

        self._job_state = raffreddamento.LaserState()  # 0.23.16: sempre, serve a ogni ripresa dopo una pausa
        self._pause_parked = False
        self._pause_wait = False
        self._cool_reset()
        self.box.start(len(clean), self.window()[0], porta=self._box_port(), buffer=self.rx_buffer,
                       buffer_grande=self.trusted_buffer, baud=self.baud if not self.virtual_port() else 0)
        msgs = _pause_messages(lines)
        with self._lock:
            for i, line in enumerate(clean):
                if _is_pause(line):  # 0.20.2: M0/M1 li gestisce FreeLaserCut, uguale su tutte le schede
                    c = _Cmd(line, "job_pause")
                    c.data = (i, msgs.get(i if origin is None else origin[i]) or tr("Il G-code chiede una pausa (M0): la macchina è ferma, laser "
                                                   "spento. Riprendi quando sei pronto."))
                else:
                    c = _Cmd(line, "job")
                    c.data = i
                self._pending.append(c)
        self.job_progress.emit(0, self._job_total)
        self._pump()

    def _acked_orig(self, i):
        """0.23.9: quante righe del lavoro com'era sono finite del tutto, dopo la conferma della riga mandata i (una
        riga fatta girare intorno a una zona diventa più righe: conta quando è confermata l'ultima)."""
        o, i = self._job_origin, int(i)
        if o is None:
            return i + 1
        return o[i + 1] if i + 1 < len(o) else len(self.job_lines)

    def _laser_mode(self):
        """Modalità laser della scheda ($32): False solo se la scheda dice 0 (lì G0 non spegne il laser)."""
        try:
            return float(self.board_settings.get(32, 1)) >= 1
        except (TypeError, ValueError):
            return True

    def _zone_lift_ok(self, guard):
        return self.zone_lift_check(guard.alzata)

    def zone_lift_check(self, alzata):
        """0.23.9: la testa si può alzare di `alzata` mm (con il segno della Z che sale) adesso? -> (sì/no, perché no).
        Nel dubbio no: allora la testa gira intorno, e se non c'è strada il lavoro non parte."""
        if not alzata:
            return False, ""
        if self.rotary_z:
            return False, tr("il rotativo è sul motore della Z")
        if self.port == K40_PORT:
            return False, tr("questa macchina non ha l'asse Z")
        mp = self.last_status.get("MPos")
        if not mp or len(mp) < 3:
            return False, tr("la scheda non dice dov'è la Z")
        s = self.board_settings
        try:
            soft = float(s.get(20, 0)) >= 1
            zmax = float(s.get(132, 0))
            mask = int(float(s.get(23, 0)))
        except (TypeError, ValueError):
            return False, tr("non riesco a leggere i limiti della Z dalla scheda")
        if not soft:
            return True, ""  # senza limiti software la scheda non ferma niente: vale la prova fatta dalla persona
        if zmax <= 0:
            return False, tr("non riesco a leggere i limiti della Z dalla scheda")
        # con i limiti software la scheda accetta la Z fra -corsa e 0; alcune (origine all'homing) fra 0 e corsa. Quale
        # delle due non si sa: l'alzata va bene solo se resta dentro in ogni caso possibile con la Z di adesso
        z, tgt = float(mp[2]), float(mp[2]) + alzata
        ranges = [(-zmax, 0.0)] + ([(0.0, zmax)] if mask & 4 else [])
        here = [r for r in ranges if r[0] - 0.01 <= z <= r[1] + 0.01]
        if not here or not all(r[0] + 0.01 <= tgt <= r[1] - 0.01 for r in here):
            return False, tr("la Z non ha corsa per alzarsi di {0:g} mm (limiti software della scheda)",
                             abs(alzata))
        return True, ""

    def _lettore_iniziale(self, pos=None):
        """0.23.9: un lettore del G-code (core/zona.py) che parte dalla testa e dallo stato in vigore sulla scheda
        adesso (un G91 o un G55 mandati a mano prima restano). None se non si sa dov'è la testa."""
        pos = self.head_mpos() if pos is None else pos
        if pos is None:
            return None
        from .core import zona

        if self._zg_let is not None:
            return self._zg_let.continua(pos, self._wco[:2], self._laser_mode())
        return zona.Lettore(pos, self._wco[:2], self._laser_mode())

    def _job_track(self, cmd):
        """Una riga del lavoro è appena partita: dove porterà la testa. Costa un milionesimo di secondo a riga."""
        let = self._job_let
        if let is None:
            return
        try:
            if let.veloce(cmd.line) is None:
                let.passo(cmd.line)
            cmd.pos = self._job_sent_pos = let.pos
            self._job_path.append((cmd.data, cmd.pos))
        except Exception:  # noqa: BLE001 — riga che porta non si sa dove (G28…): da qui la posizione non si conosce
            self._job_let = None
            self._job_sent_pos = None

    def job_stop_line(self):
        """0.25.0: la riga (indice in job_lines) che la testa stava eseguendo quando il lavoro si è fermato, cercata fra le
        ultime mandate guardando su quale tratto si trova la posizione letta. Le righe confermate dopo quella erano solo
        nella coda dei movimenti della scheda, che uno Stop butta. None se non si sa (posizione non nota, nessun tratto).
        Con più tratti possibili vale il primo: meglio rifare qualche riga che saltarla."""
        mp = self.last_status.get("MPos")
        at = self.job_acked
        if not mp or len(mp) < 2 or not self.job_lines:
            return None
        px, py = float(mp[0]), float(mp[1])
        tail = min(max(int(self.planner_blocks or RIGHE_NEL_BUFFER), 15), 512) + 10
        path = list(self._job_path)
        for (_i, a), (i, b) in zip(path, path[1:]):
            k = i if self._job_origin is None or not 0 <= i < len(self._job_origin) else self._job_origin[i]
            if a is None or b is None or k < at - tail or k > at:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            if L2 < 1e-12:
                continue
            t = min(1.0, max(0.0, ((px - a[0]) * dx + (py - a[1]) * dy) / L2))
            if abs(a[0] + t * dx - px) <= STALL_POS_MM and abs(a[1] + t * dy - py) <= STALL_POS_MM:
                return max(0, min(k, at))
        return None

    def _at_sent_pos(self, st):
        """Le righe in viaggio sono state eseguite, a giudicare da dov'è la testa?
        True: la testa è dove porta l'ultima riga mandata, e quel punto è diverso da quello dell'ultima riga confermata
        (quindi la scheda si è mossa lungo le righe in viaggio). False: la testa è altrove. None: non si può dire
        (posizione non nota, oppure le righe in viaggio non spostano la testa)."""
        exp, before, mp = self._job_sent_pos, self._job_acked_pos, st.get("MPos")
        if exp is None or not mp or len(mp) < 2:
            return None
        if abs(float(mp[0]) - exp[0]) > STALL_POS_MM or abs(float(mp[1]) - exp[1]) > STALL_POS_MM:
            return False
        if before is None or (abs(before[0] - exp[0]) < STALL_MOVED_MM and abs(before[1] - exp[1]) < STALL_MOVED_MM):
            return None
        return True

    def _board_empty(self, st):
        """Dal campo Bf: del report (se la scheda lo manda): False se la scheda ha ancora righe o movimenti in corpo."""
        bf, top = st.get("buffer"), self._bf_max
        if not bf or len(bf) < 2 or top is None:
            return True  # non lo dice: valgono lo stato Idle e il tempo
        return bf[0] >= top[0] and bf[1] >= top[1]

    def _watch_job_stall(self, st):
        """0.23.9: a metà lavoro la scheda è ferma (Idle) e muta con righe in viaggio (vedi STALL_POS_MM). Chiamata
        dal filo che legge la scheda, a ogni report Idle: nessun «ok» può arrivare nel frattempo."""
        now = time.time()
        with self._lock:
            n = len(self._inflight)
            newest = self._inflight[-1] if n else None
            # non è il mio caso: una pausa G4 fra le righe in viaggio (la scheda aspetta e risulta Idle), oppure G55
            # prima riga senza risposta (scheda senza G55: se ne occupa _watch_g55)
            waiting = (bool(self._pending) and n > 0 and not self.user_paused
                       and all(c.tag == "job" for c in self._inflight)
                       and not any(_DWELL_RE.search(c.line) for c in self._inflight)
                       and not _is_g55(self._inflight[0].line))
            quiet = min(now - self.last_reply, now - (newest.t or now)) if newest is not None else 0.0
        if not waiting or quiet < LOST_OK_JOB_S or not self._board_empty(st):
            self._stall_idle = 0
            return
        there = self._at_sent_pos(st)
        if there is False:
            self._stall_idle = 0
            if not self._stall_told:  # le righe non sono arrivate, o la testa è stata fermata da altro: non decido io
                self._stall_told = True
                self.buffer_revoke("lavoro fermo, righe non arrivate")  # 0.23.15: mai più il buffer della prova
                self.note.emit(f"lavoro fermo: scheda Idle e muta da {quiet:.0f} s con {n} righe in viaggio, ma la "
                               f"testa non è dove porta l'ultima riga mandata: {self._job_sent_pos} contro "
                               f"{st.get('MPos')}")
                self.message.emit(tr("La scheda è ferma e non risponde, e la testa non è arrivata dove doveva: il "
                                     "lavoro non può proseguire da solo. Premi Stop; poi puoi riprenderlo da dove si "
                                     "era fermato."))
            return
        if there is None:
            if quiet < STALL_BLIND_S:
                return
            if self._stall_blind:
                # già recuperato una volta senza prova, e da allora la scheda non ha confermato niente: è muta
                if not self._stall_told:
                    self._stall_told = True
                    self.note.emit(f"lavoro fermo: scheda Idle e muta da {quiet:.0f} s anche dopo un recupero senza "
                                   f"prova: non recupero più")
                    self.message.emit(tr("La scheda è ferma e non conferma più nessuna riga: il lavoro non può "
                                         "proseguire da solo. Premi Stop; poi puoi riprenderlo da dove si era fermato."))
                return
        self._stall_idle += 1
        if self._stall_idle < 2:  # due report Idle di fila, come per la fine del lavoro
            return
        with self._lock:
            if not self._inflight or self._inflight[-1] is not newest or not self._job_active:
                self._stall_idle = 0
                return
            lost = list(self._inflight)
            self._inflight.clear()
        self._stall_idle = 0
        self._stall_blind = there is not True
        self._job_acked_pos = lost[-1].pos
        self.lost_replies += len(lost)
        self.stall_recoveries += 1
        self.buffer_revoke("risposte perse nel lavoro")  # 0.23.15
        self._job_done += len(lost)
        self.job_acked = self._acked_orig(lost[-1].data)
        self.last_reply = now
        self.box.mark("ok_persi", len(lost))
        self.note.emit(f"risposte perse a metà lavoro: scheda Idle e muta da {quiet:.0f} s, {len(lost)} righe in "
                       f"viaggio, testa {'sul punto' if there else 'in posizione non nota'}: contate come confermate, "
                       f"il lavoro prosegue (riga {self._job_done} di {self._job_total})")
        self.message.emit(tr("La scheda non ha confermato {0} righe (risposte perse), ma le ha eseguite: il lavoro "
                             "prosegue", len(lost)))
        self.job_progress.emit(self._job_done, self._job_total)
        self._pump()

    def _zone_plan(self, orig):
        """0.23.9: le righe pulite di un lavoro passate dalle zone vietate.
        -> (righe da mandare, origine, None) oppure (None, None, rifiuto {"msg", "riga", "zona", "punto"}).
        origine None = righe com'erano. Non manda segnali: lo fa chi chiama."""
        guard = self.zone_guard()
        if self.zone_z_pending is not None:
            dz = self.zone_z_pending
            how = tr("di {0:.1f} mm", abs(dz)) if dz else tr("non so di quanto")
            return None, None, {"msg": tr("La Z è rimasta spostata dal lavoro interrotto ({0}): rimettila a posto "
                                          "prima di far partire un lavoro (Laser → Sicurezza → Zone vietate alla testa…)", how),
                                "riga": None, "zona": None, "punto": None, "lavoro": True, "z": dz}
        if guard is None:
            return orig, None, None
        from .core import zona

        if self._zone_unhomed():
            return None, None, {"msg": tr("C'è una zona vietata alla testa: fai prima l'homing, se no non so dove "
                                          "sia la testa sul piano"), "riga": None, "zona": None, "punto": None,
                                "lavoro": True}
        pos = self.head_mpos()
        if pos is None:
            return None, None, {"msg": tr("C'è una zona vietata alla testa e non so ancora dov'è la testa: aspetta "
                                          "un momento e riprova"), "riga": None, "zona": None, "punto": None,
                                "lavoro": True}
        alza, why = self._zone_lift_ok(guard)
        # il lavoro parte dallo stato in vigore sulla scheda (un G91 o un G55 mandati a mano prima restano)
        es = zona.controlla(orig, guard, pos, lettore=self._lettore_iniziale(pos), alza=alza)
        if not es:
            rif = dict(es.rifiuto, lavoro=True)
            if guard.alzata and not alza and why:
                rif["msg"] += " · " + tr("La testa non si alza: {0}", why)
            return None, None, rif
        self._zone_es = es
        if not es.giri and not es.alzate:
            return orig, None, None
        return es.righe, es.origine, None

    def zone_preview(self, lines):
        """0.23.10 (Ale, 30/11 e 1/12: «l'anteprima deve essere sempre legata alla realtà»): che cosa farà la testa
        con le zone vietate per questo lavoro, senza mandare niente e senza messaggi. Lo stesso calcolo di quando il
        lavoro parte (zona.controlla). -> None se non ci sono zone attive, altrimenti un dizionario:
        «strade» [(«giro» | «alzata», [punti in coordinate macchina], indice della riga in lines)], «rifiuto» testo
        se il lavoro non partirebbe (None se parte). Con la testa in un punto non noto (macchina non collegata) si
        parte dallo 0 della macchina, dove la testa sta dopo l'homing."""
        guard = self.zone_guard()
        if guard is None:
            return None
        from .core import zona

        orig, idx = _clean_lines_index(list(lines))
        pos = self.head_mpos() if self.connected else None
        if pos is None:
            pos = (0.0, 0.0)
        alza = self._zone_lift_ok(guard)[0] if self.connected else False
        try:
            es = zona.controlla(orig, guard, pos, lettore=self._lettore_iniziale(pos), alza=alza)
        except Exception as e:  # noqa: BLE001 — l'anteprima non deve mai fermare la preparazione del lavoro
            return {"strade": [], "rifiuto": None, "errore": str(e)}
        if not es:
            return {"strade": [], "rifiuto": str(es.rifiuto.get("msg") or "")}
        strade = []
        for st in es.strade:
            riga = st[2] if len(st) > 2 else -1
            strade.append((st[0], list(st[1]), int(idx[riga]) if 0 <= riga < len(idx) else -1))
        return {"strade": strade, "rifiuto": None}

    def _zone_job(self, orig):
        """0.23.9: il lavoro (righe pulite) controllato con le zone vietate -> (righe da mandare, origine) oppure
        (None, None) se non parte (job_finished è già partito). origine None = righe com'erano."""
        self._zg_pos = None
        self._zone_es = None
        self._zone_let_job = None
        if self.zone_guard() is not None and not self._zone_zero_check():
            msg = tr("Lavoro annullato: con le zone vietate serve sapere che la testa è partita dallo 0")
            self.job_finished.emit(False, msg)
            return None, None
        sent, origin, rif = self._zone_plan(orig)
        if rif is not None:
            self.zone_refused.emit(rif)
            self.job_finished.emit(False, rif["msg"])
            return None, None
        es = self._zone_es
        self.zone_path.emit(list(es.strade) if es is not None else [])  # 0.23.10: sul piano le strade vere
        # i comandi mandati da soli dopo il lavoro: dallo stato in cui il lavoro lascia la scheda, se lo si è seguito;
        # altrimenti da quello di una scheda appena ripartita (i lavori di FreeLaserCut finiscono in G90)
        self._zg_let = None
        self._zone_let_job = es.lettore if es is not None else None
        self._zl_ref = None
        self._zl_watch_t = 0.0
        if es is None:
            return sent, origin
        if es.homing:
            self.message.emit(tr("Il lavoro contiene un homing: la testa va dritta verso l'angolo, la zona vietata "
                                 "non si può evitare. Controlla che la strada sia libera."))
        guard = self.zone_guard()
        if es.alzate:
            mp = self.last_status.get("MPos")
            self._zl_ref = float(mp[2])  # c'è di sicuro: senza la Z nel report l'alzata non è permessa
            self._zl_own_z = bool(es.ha_z)
            self.note.emit(f"zona vietata: {es.alzate} spostamenti con la testa alzata di {guard.alzata:g} mm "
                           f"(Z macchina alla partenza {self._zl_ref:.3f})")
            self.message.emit(tr("{0} spostamenti passano sopra una zona vietata con la testa alzata di {1:g} mm",
                                 es.alzate, abs(guard.alzata)))
        if es.giri:
            self.note.emit(f"zona vietata: {es.giri} spostamenti a laser spento girano intorno")
            self.message.emit(tr("{0} spostamenti a laser spento girano intorno alla zona vietata", es.giri))
        return sent, origin

    # ---- la Z dopo un lavoro interrotto mentre la testa era alzata
    def _zone_job_end(self, ok, _msg=""):
        let, self._zone_let_job = getattr(self, "_zone_let_job", None), None
        if ok and let is not None and not self._job_active:
            self._zg_let = let
        if self._zl_ref is None:
            return
        if ok:
            self._zl_ref = None
            return
        if not self.connected:
            self._zone_z_lost()
            return
        self._zl_watch_t = time.time()

    def _zone_z_lost(self):
        """La Z di partenza non vale più (scheda scollegata o riavviata): di quanto è rimasta alzata non si sa."""
        if self._zl_ref is None and not self.zone_z_pending:
            return  # nessun lavoro con alzate in sospeso, oppure si sa già che la Z non si sa
        self._zl_ref = None
        self._zl_watch_t = 0.0
        self.zone_z_pending = 0.0
        self.zone_z_left.emit(None)

    def _zone_z_status(self, st):
        """A ogni report di stato: dopo un lavoro interrotto che alzava la testa, dov'è rimasta la Z?"""
        ref = self._zl_ref
        if ref is None or self._job_active:
            return
        mp = st.get("MPos")
        if not mp or len(mp) < 3:
            return
        if self._zl_watch_t:
            if st.get("state") not in ("Idle", "Alarm") or time.time() - self._zl_watch_t < ZL_SETTLE_S:
                return
            self._zl_watch_t = 0.0
        elif self.zone_z_pending is None:
            return
        dz = float(mp[2]) - ref
        if abs(dz) <= ZL_TOL_MM:
            was = self.zone_z_pending is not None
            self.zone_z_pending = None
            self._zl_ref = None
            if was:
                self.zone_z_ok.emit()
            return
        if self.zone_z_pending is None or abs(dz - self.zone_z_pending) > ZL_TOL_MM:
            self.zone_z_pending = dz
            self.zone_z_left.emit(dz)

    def zone_z_restore(self, feed=300):
        """Riporta la Z dov'era all'inizio del lavoro interrotto. -> True se il movimento è partito."""
        dz = self.zone_z_pending
        if not dz or not self.connected or self.rotary_z or self._job_active:
            return False
        if self.last_status.get("state") != "Idle":
            return False
        self.send_line(f"$J=G91 G21 Z{-dz:.3f} F{feed:.0f}")
        return True

    def zone_z_clear(self):
        """La persona dice che la Z è a posto (l'ha sistemata lei, o ha rifatto il fuoco)."""
        was = self.zone_z_pending is not None
        self.zone_z_pending = None
        self._zl_ref = None
        self._zl_watch_t = 0.0
        if was:
            self.zone_z_ok.emit()

    def set_job_estimate(self, preview, shift=0):
        """0.23.5: la stima dei tempi delle righe del lavoro appena partito (`gcode_preview.parse` delle stesse righe
        date a stream_job). Senza, il tempo che manca si calcola contando le righe.
        shift (0.23.12): per una ripresa, la stima è quella del lavoro intero (vedi cumulative_from_preview)."""
        clk, idx = self.job_clock, self._job_raw_index
        if clk is None or idx is None or preview is None:
            return False
        return clk.set_estimate(cumulative_from_preview(preview, idx, shift))

    def job_line_now(self):
        """0.23.12 (segno del livello in incisione): la riga del lavoro che la macchina sta eseguendo adesso, come
        posizione fra le righe date a stream_job; stimata (vedi JobClock.executing). None se non c'è un lavoro.
        Solo lettura: non manda niente alla scheda e non cambia l'invio."""
        clk, idx = self.job_clock, self._job_raw_index
        if clk is None or idx is None or not self._job_active:
            return None
        try:
            clk.progress(self._job_done)
            p = self.planner_blocks
            i = clk.executing(buffer=(min(max(int(p), 15), 250) if p else RIGHE_NEL_BUFFER) + 1)
            return None if i is None else int(idx[min(max(int(i), 0), len(idx) - 1)])
        except Exception:  # noqa: BLE001 — è un'indicazione sullo schermo: non deve mai disturbare un lavoro
            return None

    def job_time_left(self):
        """0.23.5: secondi che mancano alla fine del lavoro in corso (levigati, senza le pause), o None."""
        clk = self.job_clock
        if clk is None or not self._job_active:
            return None
        clk.progress(self._job_done)
        return clk.left()

    def _maybe_user_pause(self):
        """La pausa M0 è la prossima riga, tutte le righe prima sono confermate e la macchina è ferma: si ferma qui."""
        with self._lock:
            head = self._pending[0] if self._pending else None
            go = (self._job_active and not self.user_paused and head is not None and head.tag == "job_pause"
                  and not self._inflight and self.last_status.get("state") == "Idle")
            if go:
                self._pending.popleft()
                self.user_paused = True
                self._pause_touched = False
                self._pause_parked = False
                self._pause_pos = self.head_mpos()  # 0.23.16: alla ripresa la testa torna qui (X e Y)
                i, msg = head.data
                self.user_pause_msg = msg
        if not go:
            return False
        self.job_acked = self._acked_orig(i)
        self._job_done += 1
        self.job_progress.emit(self._job_done, self._job_total)
        self.box.mark("pausa_persona")
        self.user_pause.emit(msg)
        return True

    def resume_user_pause(self):
        """Riprendi dopo una pausa M0: il lavoro continua dalla riga dopo."""
        if not self.user_paused or not self._job_active:
            return False
        lines = self._resume_lines()
        if lines is None:
            self.cool_note.emit(tr("Non riprendo da solo: per rimettere il laser com'era dovrei accenderlo a testa "
                                   "ferma. Ferma il lavoro e fallo ripartire da questo punto."))
            self.box.mark("ripresa_rifiutata")
            return False
        if lines:
            with self._lock:
                at = 0
                while at < len(self._pending) and self._pending[at].tag not in JOB_TAGS:
                    at += 1
                for k, one in enumerate(lines):
                    self._pending.insert(at + k, _Cmd(one, "pause_back"))
                self._pause_wait = True
            self.box.mark("ritorno_dopo_pausa")
        self.user_paused = False
        self.user_pause_msg = ""
        self.box.mark("ripresa_persona")
        self.user_resumed.emit()
        self._pump()
        self._maybe_user_pause()  # due pause di fila
        return True

    # ------------------------------------------------------- 0.23.16: pause di raffreddamento
    def _cool_reset(self):
        cfg = self.cool
        self._cool = None if not cfg else {"cfg": dict(cfg), "next": float(cfg["every_s"]), "armed": False,
                                          "hold": False, "skip": False, "paused": None}

    def cool_left(self, rest=None):
        """0.23.16: pause di raffreddamento che il lavoro in corso farà ancora, secondo il tempo che manca (stessa
        regola di _cool_tick: si salta quella con meno di SKIP_LAST_S alla fine). -> (quante, secondi in tutto)."""
        from . import raffreddamento

        c, clk = self._cool, self.job_clock
        if rest is None:
            rest = self.job_time_left()
        if c is None or clk is None or rest is None or c["skip"]:
            return 0, 0.0
        every, durata = float(c["cfg"]["every_s"]), float(c["cfg"]["for_s"])
        if every <= 0:
            return 0, 0.0
        act = float(clk.active)
        fine = act + max(0.0, float(rest)) - raffreddamento.SKIP_LAST_S
        n = 0
        if c["paused"] is not None:  # quella in corso non conta; la prossima scade dalla ripresa
            nxt = act + every
        elif c["armed"]:  # già decisa: aspetta solo il punto sicuro
            n, nxt = 1, act + every
        else:
            nxt = max(float(c["next"]), act)
        if fine >= nxt:
            n += int((fine - nxt) // every) + 1
        return n, n * durata

    def cool_pause_left(self):
        """0.23.18: secondi che mancano alla fine della pausa di raffreddamento in corso (0 se non c'è o se è già
        scaduta e aspetta Riprendi). Serve all'ora della fine: cool_left conta solo le pause che verranno."""
        c = self._cool
        p = c["paused"] if c is not None else None
        if not p:
            return 0.0
        try:
            return max(0.0, float(p["t_end"]) - time.monotonic())
        except (KeyError, TypeError, ValueError):
            return 0.0

    def cool_pausing(self):
        """La pausa di raffreddamento in corso ({"for_s", "auto", "t_end", "t0"}) o None."""
        c = self._cool
        return dict(c["paused"]) if c is not None and c["paused"] else None

    def _cool_tick(self, st):
        """Dal filo che legge la scheda, a ogni stato: arma la pausa allo scadere del tempo di lavoro; a pausa finita
        riprende da sola (se scelto, e solo con la macchina ferma e niente toccato)."""
        from . import raffreddamento

        c = self._cool
        clk = self.job_clock
        if c is None or clk is None:
            return
        if c["paused"] is not None:
            p = c["paused"]
            if p["auto"] and time.monotonic() >= p["t_end"]:
                if self._pause_touched:
                    p["auto"] = False
                    self.cool_note.emit(tr("Durante la pausa è stato mandato un comando alla macchina: la ripresa non "
                                           "è più automatica. Premi Riprendi quando sei pronto."))
                elif str(st.get("state", "")) == "Idle" and self.user_paused:
                    self.resume_user_pause()
            return
        if c["armed"] or c["skip"] or self.user_paused:
            return
        if clk.active >= c["next"]:
            left = self.job_time_left()
            if left is not None and left < raffreddamento.SKIP_LAST_S:
                c["skip"] = True  # Ale: se mancano meno di 2 minuti la pausa non si fa
                self.box.mark("raffreddamento_saltato")
            else:
                c["armed"] = True

    def _maybe_cool_pause(self):
        """Il lavoro si è fermato al punto sicuro (righe confermate, scheda ferma): comincia la pausa."""
        c = self._cool
        if c is None or not c["hold"] or c["paused"] is not None or self.user_paused:
            return False
        with self._lock:
            if self._inflight:
                return False
        pos = self.head_mpos()
        if pos is None:  # senza la posizione la ripresa non sa rimettere il G1: niente pausa, si riprova più avanti
            c["hold"] = c["armed"] = False
            c["next"] = (self.job_clock.active if self.job_clock else 0.0) + 60.0
            self._pump()
            return False
        cfg = c["cfg"]
        st = self._job_state
        lines = ["M5 S0"]
        if st is not None and st.air and cfg["air_off"]:
            lines.append("M9")
        park = self.cool_park if cfg["park"] and self.homed and not (self.rotary_y or self.rotary_z) else None
        if park is not None:
            lines += self._zone_line(self._ritorno(*park))
        now = time.monotonic()
        with self._lock:
            self.user_paused = True
            self._pause_touched = False
            self._pause_pos = pos
            self._pause_parked = park is not None
            c["air_was_off"] = bool(st is not None and st.air and cfg["air_off"])
            c["paused"] = {"for_s": cfg["for_s"], "auto": cfg["auto"], "t0": now, "t_end": now + cfg["for_s"]}
            for k, one in enumerate(lines):
                self._pending.insert(k, _Cmd(one, "cool"))
            self._pause_wait = True
        self.box.mark("raffreddamento")
        self.cool_paused.emit(dict(c["paused"]))
        self._pump()
        return True

    PAUSE_MOVED_MM = 0.02  # 0.23.16: oltre questo la testa è stata spostata durante la pausa

    def _ritorno(self, x, y):
        """1.0: la riga che sposta la testa a laser spento verso un punto della macchina, durante una pausa. Con
        «Avvicinamento lento» o «Spostamenti a vuoto più lenti» va alla velocità scelta: un passo perso qui sposta
        tutto il resto del lavoro. Sempre dopo «M5 S0»; il movimento e la F di prima li rimette restore_lines."""
        f = self.slow_return() if self.slow_return is not None else None
        return f"G53 G1 X{x:.3f} Y{y:.3f} S0 F{f:.0f}" if f else f"G53 G0 X{x:.3f} Y{y:.3f}"

    def _resume_lines(self):
        """0.23.16 (riesami dell'11/12): le righe da mandare prima delle righe del lavoro quando una pausa finisce
        (pausa prima del livello o di raffreddamento). [] se non serve niente, None se non si può riprendere senza
        accendere il laser a testa ferma.
        - La testa è andata da parte (sempre) o è stata spostata in X/Y durante la pausa (frecce, origine, homing):
          M5 S0 e ritorno al punto della pausa, in coordinate macchina e a laser spento. Il G-code di FreeLaserCut non
          riscrive le coordinate che non cambiano: senza ritorno il resto del lavoro partirebbe spostato. La Z resta
          dove l'ha messa la persona (rimettere a fuoco è lo scopo della pausa).
        - Pausa di raffreddamento (che ha mandato M5 S0) o testa spostata (che ha mandato G0): lo stato del laser di
          prima, con una sola strada già provata (raffreddamento.LaserState.restore_lines). L'aria si rimette solo se
          l'ha spenta la pausa."""
        c = self._cool
        cooled = c is not None and c["paused"] is not None
        was, now = self._pause_pos, self.head_mpos()
        parked = bool(self._pause_parked)
        moved = was is not None and (parked or (now is not None and (abs(now[0] - was[0]) > self.PAUSE_MOVED_MM
                                                                       or abs(now[1] - was[1]) > self.PAUSE_MOVED_MM)))
        if not moved and not cooled:
            return []
        out = []
        if moved:
            out += ["M5 S0"] + self._zone_line(self._ritorno(*was[:2]))
        st = self._job_state
        restore = st.restore_lines(self._laser_mode()) if st is not None else None
        if restore is None:
            return None
        if not (cooled and c.get("air_was_off")):
            restore = [x for x in restore if x not in ("M7", "M8")]  # l'aria non l'ha toccata la pausa
        out += restore
        self._pause_parked = False
        if cooled:
            with self._lock:
                clk = self.job_clock
                c["paused"] = None
                c["hold"] = c["armed"] = False
                c["next"] = (clk.active if clk is not None else 0.0) + c["cfg"]["every_s"]
            self.box.mark("raffreddamento_ripresa")
        return out

    # ------------------------------------------------------- verifica ($C)
    def check_job(self, lines):
        """Fa analizzare il lavoro alla scheda in modalità di controllo: nessun movimento, nessun laser.
        Alla fine la scheda fa un reset morbido (la posizione resta valida)."""
        orig = _clean_lines(lines)
        if not orig or not self.connected:
            return False
        # 0.23.9: si verificano le righe che partiranno davvero (strade intorno alle zone e alzate comprese: con i
        # limiti software la scheda dice subito se un'alzata esce dalla corsa); gli errori portano la riga del lavoro
        sent, origin, rif = self._zone_plan(orig)
        if rif is not None:
            self.message.emit(rif["msg"])
            self.zone_refused.emit(rif)
            return False
        clean = [(i if origin is None else origin[i], l) for i, l in enumerate(sent)]
        quick = None
        if not self.check_full:
            from .core import verifica

            keep = verifica.riduci([l for _, l in clean])
            if len(keep) < len(clean):
                quick = (len(keep), len(clean))
                clean = [clean[k] for k in keep]
        state = self.last_status.get("state")
        if state == "Check" or self.stale_check_exit:
            return False  # scheda ancora in modalità di prova: un altro $C la farebbe uscire e partire davvero
        if state != "Idle" or self._job_active or self._check is not None or self.busy:
            # $C si accetta solo a macchina ferma: altrimenti la scheda risponde error:8, NON entra in prova e le
            # righe accodate dietro verrebbero eseguite davvero, con il laser (per esempio durante un contorno)
            self.message.emit(tr("Verifica non avviata: la macchina non è ferma ({0}). Aspetta che finisca, poi riprova.",
                                 state or "?"))
            return False
        too_long = self._too_long(l for _, l in clean)
        if too_long:
            self.message.emit(too_long)
            return False
        if self.fire_active:  # 0.18.7: puntino o Lucciola accesi: si spengono prima della verifica
            self.fire(False)
        self._check = {"total": len(clean), "done": 0, "errors": [], "exiting": False, "lines": clean}
        self.lost_replies = 0
        self.last_reply = time.time()
        if quick is not None:
            self.message.emit(tr("Verifica rapida: la scheda controlla {0} righe su {1}. Le altre hanno solo coordinate "
                                 "e potenza comprese fra quelle controllate.", *quick))
        self.send_line("$C", tag="check_enter")  # le righe partono solo dopo il suo «ok» (vedi _finish)
        return True

    def _lid_job(self):
        """Coperchio aperto durante un lavoro: un avviso solo, finché il lavoro non riparte."""
        if self._job_active and not getattr(self, "_lid_told", False):
            self._lid_told = True
            self.box.mark("coperchio")
            self.lid_paused.emit()

    def _door_seen(self):
        """0.23.10: la scheda ha detto da poco che il coperchio è aperto (messaggio o stato Door)."""
        st = str(self.last_status.get("state") or "")
        return st.startswith("Door") or time.time() - getattr(self, "_door_t", 0.0) < 5.0

    def check_size(self, lines):
        """0.23.9: quante righe andranno alla scheda nella verifica (rapida o completa), senza mandare niente."""
        clean = _clean_lines(lines)
        if self.check_full:
            return len(clean)
        from .core import verifica

        return len(verifica.riduci(clean))

    def _too_long(self, lines):
        """Una riga più lunga del buffer della scheda non partirebbe mai e il lavoro resterebbe fermo in silenzio."""
        for n, l in enumerate(lines):
            if len(l) + 1 > self.rx_buffer:
                return tr("Riga {0} troppo lunga per la scheda ({1} caratteri, al massimo {2}): il lavoro non è partito.",
                          n + 1, len(l), self.rx_buffer - 1)
        return None

    @property
    def checking(self):
        return self._check is not None

    def exit_stale_check(self):
        """La scheda è rimasta in modalità di prova (verifica interrotta, FreeLaserCut chiuso a metà): la faccio uscire.
        GRBL esce con un reset morbido: finché non arriva il banner non mando altro."""
        if self._check is not None or self.stale_check_exit or not self.connected:
            return
        self.stale_check_exit = True
        self._clear_queues()
        # niente riga vuota prima: GRBL risponde «ok» anche a quella e le risposte successive slitterebbero di una
        self.send_line("$C", tag="check_exit_stale")
        self.message.emit(tr("La scheda era rimasta in modalità di prova ($C): la faccio uscire"))
        _timer(4.0, self._stale_timeout).start()

    def _stale_timeout(self):
        if self.stale_check_exit:  # nessun banner: riprovo con un reset
            self.stale_check_exit = False
            self.soft_reset()

    def _end_check(self, result):
        """Chiude la verifica (se ce n'è una): result = elenco degli errori, None = interrotta.
        Sotto il lucchetto: con il controllo delle risposte perse la verifica si chiude una volta sola."""
        with self._lock:
            if self._check is None:
                return
            self._check = None
        self._check_end_t = time.time()
        self._zg_let = None  # 0.23.9: uscendo dalla verifica la scheda fa un reset: riparte da G90, G21, G54
        if result:  # 0.23.17 (I1): il conto nel registro, con la finestra di invio usata (righe in viaggio)
            self.note.emit(f"verifica finita: {len(result)} righe rifiutate; righe in viaggio al massimo: "
                           f"{self.window()[1] or 'tutto il buffer'}")
        self.check_finished.emit(result)

    def stream_baud(self, default=115200):
        """Velocità della porta per la stima dei comandi al secondo (gcode.stream_vmax): quella aperta, o default se
        la macchina non è collegata. None in Wi-Fi e con il simulatore (lì la porta seriale non c'è)."""
        if self.connected:
            if self.virtual_port():
                return None
            return self.baud
        return default

    def soft_limits(self):
        """Limiti software attivi sulla scheda ($20=1): corsa ($130, $131) in mm, altrimenti None."""
        s = self.board_settings
        try:
            if float(s.get(20, 0)) < 1:
                return None
            tx, ty = float(s.get(130, 0)), float(s.get(131, 0))
        except (TypeError, ValueError):
            return None
        return (tx, ty) if tx > 0 and ty > 0 else None

    def board_travel(self):
        """0.25.0: le corse che la scheda ha dichiarato in questo collegamento ($130, $131), anche con i limiti software
        spenti; None se non le ha dette, se non sono credibili e con il simulatore o la K40."""
        from .grbl_codes import travel_ok

        if not self.connected or self.port in (SIM_PORT, K40_PORT):
            return None
        s = self.board_settings or {}
        t = [s.get(n, s.get(str(n))) for n in (130, 131)]
        return (float(t[0]), float(t[1])) if travel_ok(t[0]) and travel_ok(t[1]) else None

    # ------------------------------------------------------- override dal vivo
    def set_override(self, kind, pct):
        """kind: feed | power. pct 10..200. Comandi realtime GRBL (non passano dal buffer)."""
        pct = int(max(10, min(200, round(pct))))
        reset, p10, m10, p1, m1 = (0x90, 0x91, 0x92, 0x93, 0x94) if kind == "feed" else (0x99, 0x9A, 0x9B, 0x9C, 0x9D)
        seq = [reset]
        d = pct - 100
        seq += [p10 if d > 0 else m10] * (abs(d) // 10)
        seq += [p1 if d > 0 else m1] * (abs(d) % 10)
        self._write_raw(bytes(seq))

    # ------------------------------------------------------- fire (puntatore a bassa potenza)
    def fire(self, on, pct=1.0, max_pct=POINTER_MAX, timeout_s=20.0, s_max=1000.0):
        if on:
            if self._job_active:
                return False
            if self.port == K40_PORT:  # 0.22.6: la K40 non accende il laser da ferma (e la potenza è sulla manopola)
                self.message.emit(tr("Sulla K40 il puntino non c'è: la potenza si regola con la manopola e il laser "
                                     "si accende solo durante il lavoro"))
                return False
            if self.beam_invisible:  # 1.0: infrarosso o CO2: il puntatore non si vedrebbe e colpirebbe gli occhi
                from . import occhiali

                self.message.emit(occhiali.perche_spento())
                return False
            pct = max(0.1, min(pct, max_pct))
            self.send_line(f"M3 S{pct / 100.0 * s_max:.1f}")
            self.send_line("G1 F1000")
            self.fire_active = True
            if self._fire_timer is not None:
                self._fire_timer.cancel()
            self._fire_timer = _timer(timeout_s, lambda: self.fire(False))  # spegnimento automatico
            self._fire_timer.start()
        else:
            if self._fire_timer is not None:
                self._fire_timer.cancel()
                self._fire_timer = None
            if self.fire_active or self.connected:
                self.send_line("M5 S0")
            self.fire_active = False
        return True

    def fire_extend(self, timeout_s):
        """Fa ripartire il tempo dello spegnimento automatico senza mandare niente alla scheda (Lucciola: la testa si
        è mossa). Non accende: vale solo se il laser è già acceso."""
        if not self.fire_active:
            return False
        if self._fire_timer is not None:
            self._fire_timer.cancel()
        self._fire_timer = _timer(timeout_s, lambda: self.fire(False))
        self._fire_timer.start()
        return True

    def frame_path(self, points, feed=6000, laser_pct=0.0, s_max=1000.0, travel_feed=None, back=None, axes="XY",
                   approach_feed=None):
        """Percorre una spezzata in coordinate macchina: a laser spento con il jog (interrompibile),
        oppure con un filo di laser per vedere il contorno sul materiale. 0.21.2: travel_feed = «Spostamenti a
        vuoto più lenti» del profilo: il Contorno non va più veloce di così, e l'andata al primo punto è un G1 S0.
        0.22.2: back = punto (coordinate macchina) a cui tornare alla fine, a laser spento. Serve quando il lavoro
        parte dalla posizione della testa: senza, la testa restava sull'angolo e il lavoro si spostava.
        0.23.9: approach_feed = «Avvicinamento lento»: solo l'andata al primo punto a quella velocità."""
        if not points:
            return
        if laser_pct > 0 and self.beam_invisible:  # 1.0: con un raggio invisibile il Contorno si fa a laser spento
            laser_pct = 0.0
        approach_feed = travel_feed or approach_feed
        # 0.22.6: axes="XZ" con il rotativo sul motore della Z: il secondo numero di ogni punto va alla Z
        a, b = axes[0], axes[1]
        # 0.23.16 (Stefano Modena): le righe del contorno hanno un'etichetta loro, così lo Stop sa che cosa fermare.
        # «jog»: solo spostamenti $J= (si fermano con l'arresto del jog, senza allarme); «g1»: righe G0/G1 (puntino,
        # avvicinamento lento, K40): pausa immediata, fine della frenata, poi il reset
        used_g1 = laser_pct > 0 or self.port == K40_PORT or bool(approach_feed)
        self._frame_kind = "g1" if used_g1 else "jog"

        def send_line(line):
            self.send_line(line, tag="frame")

        if travel_feed:
            feed = min(feed, travel_feed)
        zone_ok = getattr(self, "zone_check_points", None)  # 0.23.9: zone vietate alla testa
        if zone_ok is not None and not zone_ok(list(points), laser_pct > 0):
            self._frame_kind = None
            return
        if laser_pct <= 0 and self.port == K40_PORT:
            # 0.22.9 (Evo): sulla K40 ogni freccia è uno spostamento veloce con la sua attesa, e il contorno si fermava a
            # ogni angolo. Qui: uno spostamento veloce fino al primo punto, poi il giro come un lavoro solo a laser
            # spento (M5 e S0: la K40 accende solo con M3/M4 e S > 0), senza soste. Velocità provata sulla macchina vera
            pts = list(points) + ([back] if back is not None else [])
            send_line("M5 S0")
            if approach_feed:
                send_line(f"G53 G1 X{pts[0][0]:.3f} Y{pts[0][1]:.3f} S0 F{approach_feed:.0f}")
            else:
                send_line(f"G53 G0 X{pts[0][0]:.3f} Y{pts[0][1]:.3f}")
            for x, y in pts[1:]:
                send_line(f"G53 G1 X{x:.3f} Y{y:.3f} S0 F{min(feed, K40_FRAME_FEED):.0f}")
            return
        if laser_pct <= 0:
            for k, (x, y) in enumerate(list(points) + ([back] if back is not None else [])):
                f = min(feed, approach_feed) if k == 0 and approach_feed else feed
                send_line(f"$J=G53 G21 {a}{x:.3f} {b}{y:.3f} F{f:.0f}")
            return
        x0, y0 = points[0]
        if approach_feed:
            send_line(f"G53 G1 {a}{x0:.3f} {b}{y0:.3f} S0 F{min(feed, approach_feed):.0f}")
        else:
            send_line(f"G53 G0 {a}{x0:.3f} {b}{y0:.3f}")
        send_line(f"M3 S{min(laser_pct, POINTER_MAX) / 100.0 * s_max:.1f}")
        for x, y in points[1:]:
            send_line(f"G53 G1 {a}{x:.3f} {b}{y:.3f} F{feed:.0f}")
        send_line("M5 S0")
        if back is not None:  # il ritorno sempre dopo aver spento il laser
            if travel_feed:
                send_line(f"G53 G1 {a}{back[0]:.3f} {b}{back[1]:.3f} S0 F{feed:.0f}")
            else:
                send_line(f"G53 G0 {a}{back[0]:.3f} {b}{back[1]:.3f}")

    # ------------------------------------------------------------- autofocus
    @property
    def autofocusing(self):
        return self._af is not None

    def jog_z(self, dz, feed=300, force=False):
        """force: la «Prova: un giro» del rotativo sulla Z (le frecce della Z invece con il rotativo non partono)."""
        if self.rotary_z and not force:
            return
        if self.rotary_z and self.rotary_sign < 0:  # 0.23.3: «Prova: un giro» nel verso del disegno
            dz = -dz
        if dz:
            self.send_line(f"$J=G91 G21 Z{dz:.3f} F{feed:.0f}")

    def autofocus(self, distance, travel, feed, slow, toward_minus=True):
        """0.17.12: autofocus con sonda (G38.2). Ritorna False (con il motivo in autofocus_done) se non può partire.
        Alla fine: autofocus_done(True, messaggio, z del tocco) oppure (False, motivo, None)."""
        from . import autofocus as af

        why = None
        if not self.connected:
            why = tr("Collega prima il laser.")
        elif self._job_active or self._check is not None or self._af is not None:
            why = tr("C'è già qualcosa in corso: aspetta che la macchina sia ferma.")
        elif self.last_status.get("state") not in ("Idle",):
            why = tr("La macchina non è ferma e pronta (stato: {0}). Se è in allarme, sbloccala o fai l'homing.",
                     self.last_status.get("state", "?"))
        elif af.pin_state(self.last_status.get("pins")) == "touch":
            why = af.explain_alarm(4)
        if self.rotary_z:  # prima di tutto: il motore della Z ora gira l'oggetto, la sonda non lo toccherebbe mai
            why = tr("Il rotativo è sul motore della Z: l'autofocus non si può usare. Spegni il rotativo e rimetti "
                     "l'interruttore sul piano.")
        if why:
            self.autofocus_done.emit(False, why, None)
            return False
        self._af = {"z": None}
        cmds = af.lines(distance, travel, feed, slow, toward_minus)
        for i, line in enumerate(cmds):
            self.send_line(line, tag="af_end" if i == len(cmds) - 1 else "af")
        return True

    def _af_fail(self, why):
        """Autofocus fermato: niente più righe dell'autofocus, la scheda torna in coordinate assolute."""
        with self._lock:
            self._pending = collections.deque(c for c in self._pending if c.tag not in ("af", "af_end"))
        self._af = None
        self.autofocus_done.emit(False, why, None)

    def stop_job(self):
        """Arresto sicuro: pausa immediata, poi reset (svuota il buffer), laser spento."""
        if self._stop_frame():
            return
        with self._gate:  # 0.25.0: una conferma arrivata fra la pausa e il reset non fa più partire la riga dopo
            self._stopping = True
            self.feed_hold()
        try:
            time.sleep(0.15)
            self.soft_reset()
        finally:
            self._stopping = False

    FRAME_HOLD_WAIT_S = 2.0  # 0.23.16: quanto si aspetta la fine della frenata prima del reset (contorno con G1)

    def _stop_frame(self):
        """0.23.16 (Stefano Modena, riesame): Stop durante un Contorno, fuori da un lavoro. Un reset mandato mentre la
        testa si muove o frena fa spegnere i motori di colpo a GRBL (allarme 3, passi persi: motion_control.c,
        mc_reset). Contorno fatto solo di spostamenti $J=: si tolgono le sue righe non ancora mandate e si manda
        l'arresto del jog (0x85): la scheda frena e torna pronta, senza allarme. Contorno con righe G1 (puntino,
        avvicinamento lento, K40): pausa immediata, si aspetta che la frenata sia finita («Hold:0», al più 2 s) e poi
        il reset: l'allarme resta (lo chiede GRBL dopo una pausa), ma la testa è ferma e la posizione è giusta.
        -> True se se n'è occupato lui."""
        kind = getattr(self, "_frame_kind", None)
        if not kind or self._job_active or self._check is not None or self._af is not None or self.fire_active:
            return False
        with self._lock:
            only_frame = all(c.tag == "frame" for c in self._pending) and all(c.tag == "frame"
                                                                              for c in self._inflight)
        state = str(self.last_status.get("state", "")).split(":")[0]
        if kind == "jog" and not (only_frame and state in ("Jog", "Idle")):
            # riesame 2: in coda o nella scheda c'è altro (console, macro) o la scheda fa un movimento che non è un
            # jog: l'arresto del jog non lo fermerebbe. Lo Stop di sempre
            self._frame_kind = None
            return False
        self._frame_kind = None
        self.box.mark("stop_contorno")
        with self._lock:
            self._pending = collections.deque(c for c in self._pending if c.tag != "frame")
        if kind == "jog":
            # 0.25.0: anche le righe $J= già nel buffer della scheda si fermano, ognuna con il suo arresto (frenata.py)
            self.frenata.ferma("frame")
            return True
        self.feed_hold()
        mine = self._ser

        def wait_then_reset():
            t0 = time.time()
            while time.time() - t0 < self.FRAME_HOLD_WAIT_S and self._ser is mine:
                st = str(self.last_status.get("state", ""))
                if st in ("Hold:0", "Idle", "Alarm") or st.startswith("Door"):
                    break
                if st == "Hold" and time.time() - t0 > 0.5:  # schede che non dicono se la frenata è finita
                    break
                time.sleep(0.02)
            if self._ser is mine:
                self.soft_reset()

        threading.Thread(target=wait_then_reset, daemon=True).start()
        return True

    @property
    def job_active(self):
        return self._job_active

    @property
    def busy(self):
        with self._lock:
            return bool(self._pending or self._inflight)

    @property
    def sim(self):
        """L'oggetto simulatore, se connessi al simulatore (per la camera simulata)."""
        return self._ser if isinstance(self._ser, SimSerial) else None

    # ----------------------------------------------------------------- lettura
    CHECK_STALL_S = 6.0  # in modalità di prova le risposte arrivano subito: 6 s senza risposte = ferma
    G55_SILENT_S = 4.0  # nel lavoro: G55 è la prima riga senza risposta e la scheda tace da tanto = non ha G55

    def _poll_loop(self):
        # 0.18.17: ogni filo resta legato al collegamento per cui è nato. Prima, scollegando e ricollegando in meno
        # di un decimo di secondo (come fa «Usa il Wi-Fi adesso»), i fili del collegamento vecchio non si accorgevano
        # del cambio e continuavano sul nuovo: due lettori sulla stessa porta, con righe di risposta perse
        mine = self._ser
        while self._running and self._ser is mine:
            self._write_raw(b"?")
            time.sleep(POLL_INTERVAL)
            self._watch_check()
            self._watch_g55()
            self._watch_query()
            self._watch_probe()

    def _watch_query(self):
        """0.20.6: una lettura ($$, $I) è partita, la scheda non manda più niente da QUERY_LOST_S e l'«ok» non è
        arrivato: la risposta è stata interrotta. La lettura si chiude; $$ si rilegge una volta, poi si usa quello che
        è arrivato e lo si dice."""
        with self._lock:
            head = self._inflight[0] if self._inflight else None
            if head is None or head.tag not in QUERY_TAGS or not head.t:
                return
            if time.time() - max(head.t, self.last_line_t) < QUERY_LOST_S:
                return
            self._inflight.popleft()
        self.lost_replies += 1
        if head.tag == "settings" and not self._settings_retry and self.connected:
            self._settings_retry = True
            self.message.emit(tr("La scheda ha interrotto l'elenco delle impostazioni ({0} ricevute): lo rileggo",
                                 len(head.data)))
            _timer(0.5, self.request_settings).start()
        elif head.tag == "settings":
            last = max((int(n) for n in head.data), default=None) if head.data else None
            self.message.emit(tr("La scheda manda solo una parte delle impostazioni (fino a ${0}): controlla l'area "
                                 "di lavoro nel profilo della macchina", last if last is not None else "?"))
            self._finish(head, ok=bool(head.data))
        else:
            self._finish(head, ok=True)
        self._pump()

    def _watch_g55(self):
        """0.19.2 (rapporto FLC-20261112-2308-104A, OMTech K40): nel lavoro, dopo le prime conferme, la scheda non
        risponde più, nemmeno con un errore, e la prima riga senza risposta è G55. Senza questo controllo il lavoro
        restava fermo per sempre «senza nessun errore»."""
        with self._lock:
            head = self._inflight[0] if self._inflight else None
            hit = (self._job_active and not self._g55_told and head is not None and head.tag == "job"
                   and _is_g55(head.line) and time.time() - self.last_reply > self.G55_SILENT_S)
            if hit:
                self._g55_told = True
        if hit:
            self.no_g55 = True
            self.g55_refused.emit("silent")  # prima dell'arresto: chi ascolta lo sa prima che arrivi «lavoro interrotto»
            self.stop_job()

    def _watch_check(self):
        lost = []
        with self._lock:
            chk = self._check
            waiting = len(self._inflight)
            quiet = time.time() - self.last_reply
            # 0.19.2: la prima riga senza risposta è G55? Allora il silenzio è il rifiuto di G55 (un OMTech K40 in
            # verifica non risponde nemmeno con l'errore: quello arriva solo dopo, all'uscita), non risposte perse
            head_g55 = bool(waiting) and self._inflight[0].tag == "check" and _is_g55(self._inflight[0].line)
            if (chk is not None and waiting and not self._pending and not chk["exiting"] and not head_g55
                    and waiting <= LOST_OK_MAX and quiet > LOST_OK_CHECK_S
                    and all(c.tag == "check" for c in self._inflight)):
                # 0.18.4: tutte le righe sono partite e ne mancano solo poche: la scheda ha perso le loro risposte
                lost = list(self._inflight)
                self._inflight.clear()
            stalled = (not lost and chk is not None and waiting and quiet > self.CHECK_STALL_S)
            if stalled:
                self._check = None  # sotto il lucchetto: il filo di lettura non la chiude due volte
                if head_g55:
                    self.no_g55 = True
        if lost:
            self.lost_replies = len(lost)
            chk["done"] += len(lost)
            self.check_progress.emit(chk["done"], chk["total"])
            self.message.emit(tr("La scheda non ha risposto alle ultime {0} righe della verifica (risposte perse, "
                                 "succede con alcune schede con l'USB nativo): le considero controllate.", len(lost)))
            chk["exiting"] = True
            self._reset_asked_t = time.time()  # 0.22.6: il reset (o riavvio) dell'uscita dalla verifica lo chiediamo noi
            self.send_line("$C", tag="check_exit")
            return
        if stalled:
            # la scheda non risponde più (risposte perse): chiudo la verifica invece di restare fermo,
            # passo al buffer prudente e la faccio uscire dalla modalità di prova
            self.check_stalled = True
            was_big = self.rx_buffer > RX_BUFFER
            self.buffer_revoke("la verifica si è fermata")  # 0.23.15: se veniva dalla prova del buffer, non vale più
            self.rx_buffer = RX_BUFFER
            errs = list(chk["errors"])
            if was_big:
                why = tr("La scheda ha smesso di rispondere durante la verifica ({0} righe "
                         "senza risposta). FreeLaserCut passa a una comunicazione più "
                         "prudente: rifai la verifica.", waiting)
            else:  # 0.18.4: la comunicazione era già prudente, rifare la verifica darebbe lo stesso risultato
                why = tr("La scheda ha smesso di rispondere durante la verifica ({0} righe senza risposta). Prova a "
                         "scollegare e ricollegare il cavo USB; se succede ancora, togli la spunta «Verifica il "
                         "G-code con la scheda prima di partire» e manda un rapporto "
                         "all'assistenza.", waiting)
            errs.append((-1, "", "NO_RISPOSTA", why))
            self._check_end_t = time.time()
            self._clear_queues()
            self.check_finished.emit(errs)
            self.exit_stale_check()

    def _watch_job_end(self, st=None):
        """0.18.4: tutte le righe sono partite, la macchina è ferma (Idle) e la scheda è muta da qualche secondo,
        ma mancano al massimo LOST_OK_MAX conferme: le risposte si sono perse e il lavoro è finito.
        0.23.9: anche più di LOST_OK_MAX, se la testa è esattamente dove porta l'ultima riga (le ha eseguite tutte)."""
        proved = st is not None and self._at_sent_pos(st) is True and self._board_empty(st)
        with self._lock:
            if self._inflight and _is_g55(self._inflight[0].line):
                proved = False  # scheda senza G55 (vedi _watch_g55): non sono risposte perse
        with self._lock:
            n = len(self._inflight)
            # le conferme arrivano in ordine: quelle che mancano sono sempre delle ultime righe, ma la risposta persa
            # può essere di una riga poco prima. Con una pausa G4 fra le ultime righe la scheda potrebbe essere
            # ancora ferma ad aspettare (in pausa risulta Idle): lì non decido io
            tail = self._job_sent[-(n + LOST_OK_MAX):] if n else []
            ok = (not self._pending and 0 < n and (n <= LOST_OK_MAX or proved)
                  and all(c.tag == "job" for c in self._inflight)
                  and not any(_DWELL_RE.search(l) for l in tail)
                  and time.time() - self.last_reply > LOST_OK_JOB_S)
            if not ok:
                self._job_idle = 0
                return
            self._job_idle += 1
            if self._job_idle < 2:  # due report Idle di fila, come per la fine normale
                return
            lost = list(self._inflight)
            self._inflight.clear()
        self.lost_replies += len(lost)  # 0.23.9: insieme a quelle già recuperate a metà lavoro
        self._job_done = self._job_total
        self.job_acked = len(self.job_lines)
        self.job_progress.emit(self._job_done, self._job_total)
        self._job_active = False
        self.job_finished.emit(True, tr("Lavoro completato: {0} righe (la scheda non ha confermato le ultime {1}: "
                                        "risposte perse, la macchina ha finito)", self._job_total, len(lost)))

    def _read_loop(self):
        mine = self._ser  # vedi _poll_loop: un solo lettore per collegamento
        while self._running:
            ser = mine
            if ser is None:
                break
            try:
                raw = ser.readline()
            except Exception as exc:  # noqa: BLE001
                if self._running and self._ser is mine:
                    self.disconnect_port(f"Connessione persa: {exc}")
                break
            if self._ser is not mine:
                break  # nel frattempo il collegamento è cambiato: questa riga non è più affar mio
            if not raw:
                continue
            line = raw.decode(errors="replace").strip()
            if line:
                try:
                    self._dispatch(line)
                except Exception:  # noqa: BLE001  un errore su una riga non deve fermare la lettura della scheda
                    import traceback

                    traceback.print_exc()

    def _dispatch(self, line):
        """Le schede ESP32 (come quella del B1) possono infilare un report di stato <...>
        in mezzo a un'altra riga, es. '$134=300.000<Idle|...>' oppure 'o<Idle|...>k'.
        Separo i report e ricompongo il resto, così nessun 'ok' va perso."""
        if "<" in line and ">" in line:
            for st in _STATUS_RE.findall(line):
                self._handle(st)
            line = _STATUS_RE.sub("", line).strip()
            if not line:
                return
        self._handle(line)

    def _handle(self, line):
        if not line.startswith("<"):
            self.last_line_t = time.time()
        if line.startswith("<"):
            st = parse_status(line, self._wco)
            self._wco = st["WCO"]
            self.last_status = st
            clk = self.job_clock
            if clk is not None and self._job_active:  # 0.23.5: il tempo in pausa non conta nel tempo che manca
                s = str(st.get("state", ""))
                clk.tick(paused=s.startswith("Hold") or s.startswith("Door") or bool(self.user_paused))
            if ("acc" in st or "ov" in st) and time.time() - getattr(self, "_air_rt_t", 0.0) > 0.4:
                # 0.23.0: GRBL dice gli accessori insieme a Ov (senza A: = tutto spento)
                acc = st.get("acc") or ""
                on = "F" in acc or "M" in acc
                self.air_acc = acc
                if on != self.air_board:
                    self.air_board = on
                    self.air_changed.emit(on)
            if (st["state"] == "Check" and self._check is None and not self.stale_check_exit
                    and time.time() - self._check_end_t > 3.0):  # subito dopo una verifica il report può essere vecchio
                self.exit_stale_check()
            self.status_time = time.time()
            bf = st.get("buffer")
            if bf and len(bf) >= 2:
                top = self._bf_max
                self._bf_max = (bf[0], bf[1]) if top is None else (max(top[0], bf[0]), max(top[1], bf[1]))
            if self._zl_ref is not None:
                self._zone_z_status(st)
            if self._job_active:
                self.box.status(st["state"], st.get("buffer"), bool(self._pending or self._inflight))
            if self._check_space and st["state"] == "Idle" and "MPos" in st:
                # dopo l'homing: GRBL classico mette la macchina in coordinate negative (0 = fondo corsa)
                self._check_space = False
                mx, my = st["MPos"][0], st["MPos"][1]
                from .profile import neg_from_board

                per_asse = neg_from_board(self.board_info, self.board_settings, (mx, my))  # 0.25.0 (#46)
                self.negative_space = (mx < -1.0 or my < -1.0) if per_asse is None else per_asse
                self.homed = True
                self.homed_once = True
                self._crash_t = 0.0
                self.lost_after_reboot = False  # 0.23.18: l'homing ha ritrovato la posizione
                self.homed_changed.emit(True, self.negative_space)
            if self._job_active and self._job_done >= self._job_total:
                # tutte le righe sono nella scheda, ma gli ultimi movimenti sono ancora nel suo buffer:
                # il lavoro è finito solo quando la macchina è ferma (due report Idle di fila)
                self._job_idle = self._job_idle + 1 if st["state"] == "Idle" else 0
                if self._job_idle >= 2:
                    self._job_active = False
                    self.job_finished.emit(True, f"Lavoro completato: {self._job_total} righe")
            elif self._job_active and st["state"] == "Idle":
                if not self._maybe_user_pause() and not self._maybe_cool_pause():
                    self._watch_job_end(st)
                    self._watch_job_stall(st)  # 0.23.9: risposte perse a metà lavoro
            elif self._job_active:
                self._job_idle = 0
            if self._cool is not None and self._job_active:
                self._cool_tick(st)
            if st["state"] == "Run":
                self._lid_told = False  # ripartito: un'altra apertura del coperchio si dice di nuovo
            if st["state"] in ("Idle", "Alarm") and getattr(self, "_frame_kind", None):
                with self._lock:
                    left = any(c.tag == "frame" for c in self._pending) or any(c.tag == "frame" for c in self._inflight)
                if not left:
                    self._frame_kind = None  # 0.23.16: contorno finito
            if self.frenata.stato(st):
                self._pump()
            self.status_changed.emit(st)
            return

        is_ok = line == "ok"
        is_err = line.startswith("error")
        if is_ok or is_err:
            self.last_reply = time.time()
            with self._lock:
                head = self._inflight.popleft() if self._inflight else None
            if head is not None:
                self.frenata.risposta(head, is_ok)
            if head is not None and head.tag == "job":
                self.box.acked(head.data, is_ok, len(self._inflight))
            if head is not None and head.tag not in ("job", "check", "probe") and (head.tag != "joy" or not is_ok):
                self.line_received.emit(line)  # 0.23.2: gli «ok» della verifica come quelli del lavoro: non uno per uno
            if is_err:
                code = _code(line)
                text = error_text(code, self.firmware)
                chk = self._check
                if code == 5 and head is not None and head.line.strip().upper().replace(" ", "") == "$H":
                    self.no_homing = True
                    self.homing_refused.emit()
                if head is not None and head.tag == "check" and chk is not None:
                    chk["errors"].append((head.data, head.line, code, text))
                    # 0.23.17 (I1, rapporto FLC-20261213-1340-FBC3): dalla 0.23.2 le risposte della verifica non vanno
                    # nel registro una per una; le righe rifiutate sì, così il rapporto dice quale riga e quale codice
                    if len(chk["errors"]) <= CHECK_NOTES:
                        try:
                            k = int(head.data) + 1
                        except (TypeError, ValueError):
                            k = "?"
                        self.note.emit(f"verifica: riga {k} rifiutata, error:{code}  «{_mask(head.line)[:60]}»")
                    if head.line.strip().upper() == "G55":
                        # 0.18.15: qualsiasi errore sulla riga G55, non solo error:20 (un OMTech K40 risponde
                        # error:2 e poi smette di rispondere): la scheda non ha G55, il lavoro si rifà in G54
                        self.no_g55 = True
                elif head is not None and head.tag == "job" and self._job_active and _is_g55(head.line):
                    # 0.19.2: G55 rifiutato nel lavoro (senza verifica): non è una riga da «continuare comunque»,
                    # perché senza G55 le coordinate seguenti varrebbero in un altro sistema. Il lavoro si ferma
                    # subito e del tutto (pausa e reset: le righe già nella scheda non devono partire); chi ascolta
                    # segna la scheda come «senza G55»
                    self.no_g55 = True
                    self._g55_told = True
                    self.g55_refused.emit("error")  # prima dell'arresto, vedi _watch_g55
                    self.stop_job()
                elif head is not None and head.tag in PAUSE_TAGS and self._job_active:
                    # 0.23.16 (riesame 2): una riga messa dal programma per la pausa o la ripresa (laser spento,
                    # parcheggio, ritorno, stato di prima) rifiutata: il lavoro continuerebbe con lo stato sbagliato.
                    # Si ferma subito in pausa, come per una riga del lavoro rifiutata
                    # (le righe del lavoro aspettano che queste siano confermate: nessuna è partita, niente da fermare)
                    with self._lock:
                        self.user_paused = True
                        self._pause_touched = True  # la ripresa non riparte da sola
                    self.job_error.emit(self._job_done, head.line + "  " + tr("(riga della pausa, non del lavoro)"),
                                        code, text)
                    self.error_raised.emit(code, text, head.line)
                elif head is not None and head.tag == "job" and self._job_active and self.pause_on_error:
                    if code in NET_GARBLED and netport.is_net(self.port or ""):
                        # 0.20.6: la riga era giusta (l'ha scritta FreeLaserCut) ed è arrivata rovinata: da qui in poi
                        # una riga per volta, più lento ma più sicuro
                        self.garbled_lines += 1
                        self.net_lines = 1
                    # sicurezza: alla prima riga rifiutata il lavoro si ferma subito in pausa
                    self.feed_hold()
                    k = int(head.data)  # 0.23.9: la riga del lavoro com'era (quelle mandate possono essere di più)
                    self.job_error.emit(k if self._job_origin is None else self._job_origin[k], head.line, code, text)
                    self.error_raised.emit(code, text, head.line)
                elif head is not None and head.tag in ("af", "af_end") and self._af is not None:
                    if code == 20 and "G38" in head.line.upper():
                        why = tr("La scheda non conosce il comando della sonda (G38.2): il suo firmware non ha "
                                 "l'autofocus con sonda.")
                    else:
                        why = tr("La scheda ha rifiutato «{0}»: {1}", head.line, text)
                    self._af_fail(why)
                    if head.tag == "af":
                        self.send_line("G90")
                    head = None  # già gestita
                elif head is not None and head.tag == "spegni":
                    # 0.23.12 (N1): l'M5 di sicurezza rifiutato (scheda in allarme dopo il riavvio: il laser è già
                    # spento e le righe rimaste non partono): niente finestra d'errore
                    self.note.emit(f"M5 dopo il riavvio rifiutato dalla scheda (error:{code})")
                elif head is not None and head.tag == "probe":
                    pass  # 0.23.15: una riga della prova del buffer rifiutata: la prova non vale, nessuna finestra
                elif head is None or head.tag != "check_enter":  # il $C rifiutato lo spiega già la verifica
                    self.error_raised.emit(code, text, _mask(head.line) if head else "")
            if head is not None:
                self._finish(head, is_ok)
            self._pump()
            return

        if _garbled(line):
            # 0.17.3: l'ESP32 all'avvio scrive i suoi messaggi a 115200 baud: a un'altra velocità sono caratteri
            # illeggibili. Nella console una riga che lo spiega, invece di una riga di simboli
            self.line_received.emit(tr("(messaggio di avvio della scheda a un'altra velocità: illeggibile, è normale)"))
            return
        self.line_received.emit(_mask(line))
        if line.startswith("[PRB:") and self._af is not None:
            # [PRB:x,y,z:1] posizione macchina del tocco; :0 = nessun tocco
            body = line[5:].rstrip("]")
            pos, _, ok = body.rpartition(":")
            try:
                if ok.strip() == "1":
                    self._af["z"] = float(pos.split(",")[2])
            except (IndexError, ValueError):
                pass
        if line.startswith("ALARM") and self._af is not None:
            from . import autofocus as af

            code = _code(line)
            with self._lock:  # la scheda in allarme rifiuta il resto: lo tolgo io
                self._pending.clear()
                self._inflight.clear()
            self._af_fail(af.explain_alarm(code))
            self.realtime(0x18)  # reset: la scheda torna in coordinate assolute (G90), resta da sbloccare
        if fiamma_nel_testo(line):
            self._fiamma_t = time.time()  # 1.0: la riga arriva subito prima di ALARM:3 e ALARM:12
        if line.startswith("ALARM"):
            code = _code(line)
            alarm_txt = alarm_text(line, self._door_seen(), self.firmware,
                                   time.time() - getattr(self, "_fiamma_t", 0.0) < 3.0)
            with self._lock:
                homing = any(c.line.strip().upper().replace(" ", "") == "$H" for c in list(self._inflight) + list(self._pending))
            self._last_alarm = (code, time.time())
            self._last_alarm_txt = alarm_txt
            if homing or self._check_space:
                # homing non riuscito (es. 6 = reset durante l'homing, 8/9 = finecorsa non trovato): la posizione letta
                # dopo non è lo zero della macchina e non deve decidere come sono le coordinate
                self._home_alarm = True
                self._check_space = False
            check = self._check
            if check is not None:
                # allarme durante la verifica (es. 2 = limiti software): la scheda ha scartato tutto e aspetta un
                # reset. La riga colpevole è la prima non ancora confermata.
                with self._lock:
                    head = next((c for c in self._inflight if c.tag == "check"), None)
                    self._pending.clear()
                    self._inflight.clear()
                text = alarm_txt
                errs = list(check["errors"])
                errs.append((int(head.data) if head is not None else -1, head.line if head is not None else "",
                             f"ALARM:{code}", text))
                self._check = None
                self._check_end_t = time.time()
                self.realtime(0x18)  # esce dallo stato critico: la testa è ferma (verifica), resta solo da sbloccare
            if posizione_persa(code, self.firmware) and self.homed:
                self.homed = False  # posizione non più garantita
                self.homed_changed.emit(False, self.negative_space)
            if self._job_active and self._job_done >= self._job_total:
                # allarme mentre la scheda finiva gli ultimi movimenti: il lavoro non è completo
                self._job_active = False
                self.job_finished.emit(False, tr("Lavoro interrotto da un allarme della macchina"))
            elif self._job_active and check is None:
                # 0.23.7: allarme a metà lavoro. La scheda ha già spento il laser e scartato tutto, e finché non viene
                # sbloccata rifiuta ogni riga: il lavoro è finito qui. Prima restava «in corso» con le sue righe in
                # coda (se la scheda non si riavviava da sola), e «Sblocca» e «Homing» finivano in fondo a quella coda
                # senza arrivare mai alla scheda: si usciva solo con Stop
                self._clear_queues()
                self._job_active = False
                self.job_finished.emit(False, tr("Lavoro interrotto dall'allarme {0}: {1}", code, alarm_txt))
            self.alarm_raised.emit(code, alarm_txt)
            if check is not None:
                self.check_finished.emit(errs)
            return
        crash = bool(_CRASH_RE.match(line))
        if crash and time.time() - self._crash_t < 8.0:
            return  # «Rebooting...» dello stesso errore
        if crash:
            # 0.25.0: anche se il reset l'avevamo chiesto noi (Stop), la scheda riparte da 0,0: la posizione è persa. Il
            # saluto che arriverà fra qualche secondo è di questo riavvio, già contato qui
            self._crash_t = time.time()
        if crash or _GREET_RE.search(line):
            self.firmware = firmware_di(line) or self.firmware
            self._reset_wait = 0.0  # 0.23.12 (N1): il reset ha avuto la sua risposta
            # la scheda si è riavviata: tutto ciò che era in volo è perso (anche un homing a metà)
            # 0.21.2 (rapporti E933 e 44A1): se non l'abbiamo chiesto noi è un riavvio da solo (cavo, hub, alimentazione,
            # watchdog): la posizione è persa e chi sta muovendo la testa (calibrazioni, camera) deve fermarsi
            chk0 = self._check
            asked = not crash and (time.time() - self._reset_asked_t < 8.0 or time.time() - self._crash_t < 15.0
                                   or (chk0 is not None and chk0.get("exiting")))
            if not asked:
                self.reboots += 1
                if self.homed_once:
                    self.lost_after_reboot = True  # 0.23.18: vedi __init__
                if self.homed:
                    self.homed = False
                    self.homed_changed.emit(False, self.negative_space)
                self.note.emit(f"la scheda si è riavviata da sola ({line.strip()}): posizione persa")
                self.board_rebooted.emit()
            self._clear_queues()
            self._check_space = False
            self.stale_check_exit = False
            chk = self._check
            if chk is not None:
                # fine normale (uscita dal check mode) oppure reset a metà verifica
                self._end_check(chk["errors"] if chk.get("exiting") else None)
            if self._job_active:
                # riavvio a metà lavoro (calo di tensione, watchdog): il lavoro è perso, non «ancora in corso»
                self._job_active = False
                code, t = self._last_alarm
                # la scheda si è riavviata da sola dopo un allarme: dico quale. Vale l'allarme arrivato durante questo
                # lavoro anche se il riavvio viene dopo più di tre secondi (B1 del 20/12: finecorsa toccato sul
                # ritorno a fine lavoro, la scheda si è riavviata più tardi e usciva solo «si è riavviata»)
                if code and (time.time() - t < 3.0 or t >= getattr(self, "_job_t0", float("inf"))):
                    self.job_finished.emit(False, tr("Lavoro interrotto dall'allarme {0}: {1}", code,
                                                     getattr(self, "_last_alarm_txt", None)
                                                     or alarm_text(f"ALARM:{code}", fw=self.firmware)))
                else:
                    self.job_finished.emit(False, tr("La scheda si è riavviata durante il lavoro: lavoro interrotto"))
                if not crash:  # la scheda che va in errore riparte da capo: il laser è spento e non ascolta ancora
                    self._spegni_dopo_riavvio()
            if not asked:
                self._zone_z_lost()  # 0.23.9: riavvio da sola = contatore della Z azzerato: la Z di partenza non vale
            self.message.emit(line)
            return
        door = _DOOR_RE.search(line)
        if door:
            self.lid_open = door.group(1) == "0"
        if line.startswith("[MSG:"):
            if "door" in line.lower():
                self._door_t = time.time()  # 0.23.10: «[MSG:Check door]» (coperchio aperto)
                self._lid_job()
            self.message.emit(line[5:].rstrip("]"))
        elif _lid_text(line):
            # 0.23.10 (rapporto 7A1E, Creality Falcon A1): aprendo il coperchio la scheda scrive «ERROR:24.», «The
            # machine is in an unsealed state.» e «Please close the protective cover…» e si mette in Hold (non si
            # riavvia). Non sono risposte a una riga (niente «error:» minuscolo): solo il coperchio da spiegare
            self._door_t = time.time()
            self._lid_job()

        with self._lock:
            head = self._inflight[0] if self._inflight else None
        if head is None:
            return
        if head.tag == "settings":
            m = _SETTING_RE.match(line)
            if m:
                head.data[int(m.group(1))] = m.group(2).strip()
        elif head.tag == "info" and line.startswith("["):
            head.data.append(line)
        elif head.tag and head.tag.startswith("ask:"):
            head.data.append(line)

    def _finish(self, cmd, ok=True):
        if cmd.tag == "probe":
            return self._probe_reply(ok)
        if cmd.tag and cmd.tag.startswith("ask:"):
            self.reply_ready.emit(cmd.tag, bool(ok), list(cmd.data))
            return
        if cmd.tag == "settings":
            bad = bad_travel(cmd.data) if ok and cmd.data else []
            if bad and not self._travel_retry and self.connected:
                # 0.17.2: area di lavoro non credibile (visto $131=234500): spesso è un carattere perso nella
                # lettura. Non la uso, lo dico e rileggo $$ una volta; se resta così lo dice la finestra.
                self._travel_retry = True
                self.message.emit(tr("La scheda ha risposto {0}: non è un'area di lavoro credibile, rileggo le "
                                     "impostazioni", ", ".join(f"${n}={v}" for n, v in bad)))
                _timer(0.4, self.request_settings).start()
                return
            if ok and cmd.data and not bad:
                self._travel_retry = False
            if ok and cmd.data:
                self.board_settings = dict(cmd.data)
                self.settings_reads += 1
                if not self._backup_done and self.auto_backup and self.port not in (SIM_PORT, K40_PORT) and not bad:
                    try:  # una copia a ogni connessione (se i valori sono cambiati dall'ultima)
                        from . import board_backup, motori_fermi

                        self.last_backup = board_backup.save(motori_fermi.veri(self, self.board_settings),
                                                             self.board_info, tr("lettura alla connessione"),
                                                             self.port or "")
                    except (OSError, ValueError):  # la copia è un aiuto: se non riesce, la connessione va avanti
                        pass
            if bad:
                self.travel_suspect.emit(bad)
            self.settings_ready.emit(dict(cmd.data))
        elif cmd.tag == "info":
            for l in cmd.data:
                m = _OPT_RE.match(l)
                if m:
                    # [OPT:VPH,63,256] -> buffer RX della scheda: lo uso quasi tutto (più fluido sul raster)
                    self.planner_blocks = int(m.group(2))
                    full = max(RX_BUFFER, min(int(m.group(3)) - 2, 1022))
                    txt = " ".join(cmd.data).upper()
                    # buffer grande solo per le schede che lo gestiscono davvero (provate): con altri firmware
                    # alcune risposte si perdono e la verifica o il lavoro restano fermi (visto su Acmer)
                    self.trusted_buffer = any(k in txt for k in ("LGT", "GRBLHAL", "FLUIDNC"))
                    self.rx_buffer = full if self.trusted_buffer else RX_BUFFER
                    self.buffer_declared = int(m.group(3))
            self.board_info = list(cmd.data)
            self.firmware = firmware_di(*cmd.data) or self.firmware
            self._probe_plan()
            self.info_ready.emit(list(cmd.data))
        elif ok and cmd.line.upper().replace(" ", "") == "$H":
            if self._home_alarm:  # «ok» arrivato dopo un allarme: l'homing non è riuscito
                self._home_alarm = False
            else:
                self._check_space = True  # al prossimo stato Idle capisco come sono le coordinate
        elif cmd.tag == "check_enter":
            chk = self._check
            if chk is None:
                return
            if ok:  # la scheda è in modalità di prova: ora, e solo ora, le righe da controllare
                self.last_reply = time.time()
                with self._lock:
                    if chk is self._check:  # nel frattempo nessuno l'ha chiusa
                        for i, line in chk["lines"]:
                            c = _Cmd(line, "check")
                            c.data = i
                            self._pending.append(c)
            else:
                with self._lock:
                    if chk is not self._check:
                        return
                    self._check = None
                self._check_end_t = time.time()
                self.check_finished.emit([(-1, "$C", "NON_PRONTA", tr(
                    "La scheda non è entrata in modalità di prova (non era ferma): niente è stato inviato. Aspetta "
                    "che la macchina sia ferma e rifai la verifica."))])
        elif cmd.tag == "check" and self._check is not None:
            chk = self._check
            if chk is None:
                return
            chk["done"] += 1
            if chk["done"] % 200 == 0 or chk["done"] == chk["total"]:
                self.check_progress.emit(chk["done"], chk["total"])
            if chk["done"] >= chk["total"] and not chk["exiting"]:
                # uscita dal check mode: GRBL fa un reset morbido e lo segnala col banner
                chk["exiting"] = True
                # 0.22.6: alcune schede (Ortur con GrblHAL) rispondono «ok» e il saluto arriva solo dopo un riavvio di
                # qualche secondo, a verifica già chiusa: anche quel saluto è la risposta alla nostra uscita
                self._reset_asked_t = time.time()
                self.send_line("$C", tag="check_exit")
        elif cmd.tag == "check_exit" and self._check is not None:
            chk = self._check
            if chk is not None:
                self._end_check(chk["errors"])
        elif cmd.tag == "af_end" and self._af is not None:
            z = self._af.get("z")
            self._af = None
            if ok:
                self.autofocus_done.emit(True, tr("Autofocus fatto: la testa è alla distanza di fuoco."), z)
        elif cmd.tag == "job" and self._job_active:
            self._job_acked_pos = cmd.pos
            self._stall_blind = False  # un «ok» vero: la scheda risponde
            self.job_acked = self._acked_orig(cmd.data)
            self._job_done += 1
            self.job_progress.emit(self._job_done, self._job_total)
            if self._job_done >= self._job_total:
                self._job_idle = 0  # la fine arriva dal report di stato, quando la testa si è fermata


_PAUSE_RE = re.compile(r"^M0*[01]$")


def _is_pause(line):
    """M0 / M00 / M1 / M01 da soli sulla riga (una riga con altro dentro non è una pausa da gestire)."""
    return bool(_PAUSE_RE.match(str(line).strip().upper().replace(" ", "")))


def _pause_messages(lines):
    """{indice della riga pulita: messaggio} dal commento «; PAUSA FLC: …» che precede ogni M0."""
    out, last, k = {}, "", 0
    for raw in lines:
        s = str(raw).strip()
        if s.startswith("; PAUSA FLC:"):
            last = s[len("; PAUSA FLC:"):].strip()
        line = re.sub(r"\(.*?\)", "", s.split(";")[0]).strip()
        if line:
            if _is_pause(line) and last:
                out[k] = last
            if not line.upper().startswith("M"):
                last = ""
            k += 1
    return out


def _clean_lines(lines):
    return _clean_lines_index(lines)[0]


def _clean_lines_index(lines):
    """Righe senza commenti e vuote, e per ognuna la sua posizione fra quelle ricevute (0.23.5: tempo che manca)."""
    from array import array

    out, idx = [], array("q")
    for i, raw in enumerate(lines):
        line = raw.split(";")[0].strip()
        if "(" in line:
            line = re.sub(r"\(.*?\)", "", line).strip()
        if line:
            out.append(line)
            idx.append(i)
    return out, idx


def _lid_text(line):
    """Riga di una scheda che dice «coperchio o cassetto aperti» con parole sue (Creality Falcon: «The machine is in
    an unsealed state», «Please close the protective cover and drawer…»)."""
    low = str(line).lower()
    return "unsealed" in low or "protective cover" in low


def _is_g55(line):
    return str(line).strip().upper().replace(" ", "") == "G55"


def _code(line):
    try:
        return int(line.split(":", 1)[1])
    except (IndexError, ValueError):
        return 0
