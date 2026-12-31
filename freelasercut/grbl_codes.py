# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Tabelle GRBL 1.1: descrizioni in italiano di impostazioni, allarmi ed errori."""
from freelasercut.i18n import tr  # noqa: E402

# numero -> (descrizione, unità)
SETTINGS = {
    0: (tr("Durata impulso step"), "µs"),
    1: (tr("Ritardo inattività motori"), "ms"),
    2: (tr("Inversione impulso step (maschera)"), "mask"),
    3: (tr("Inversione direzione (maschera)"), "mask"),
    4: (tr("Inverti abilitazione step"), "bool"),
    5: (tr("Inverti pin finecorsa"), "bool"),
    6: (tr("Inverti pin sonda"), "bool"),
    10: (tr("Contenuto report di stato (maschera)"), "mask"),
    11: (tr("Deviazione di giunzione"), "mm"),
    12: (tr("Tolleranza archi"), "mm"),
    13: (tr("Report in pollici"), "bool"),
    20: (tr("Soft limits"), "bool"),
    21: (tr("Hard limits"), "bool"),
    22: (tr("Ciclo di homing"), "bool"),
    23: (tr("Direzione homing (maschera)"), "mask"),
    24: (tr("Velocità homing fine"), "mm/min"),
    25: (tr("Velocità ricerca homing"), "mm/min"),
    26: (tr("Debounce homing"), "ms"),
    27: (tr("Distacco dal finecorsa"), "mm"),
    30: (tr("Potenza massima laser (S max)"), "S"),
    31: (tr("Potenza minima laser (S min)"), "S"),
    32: (tr("Modalità laser"), "bool"),
    100: (tr("Passi/mm asse X"), "step/mm"),
    101: (tr("Passi/mm asse Y"), "step/mm"),
    102: (tr("Passi/mm asse Z"), "step/mm"),
    110: (tr("Velocità massima X"), "mm/min"),
    111: (tr("Velocità massima Y"), "mm/min"),
    112: (tr("Velocità massima Z"), "mm/min"),
    120: (tr("Accelerazione X"), "mm/s²"),
    121: (tr("Accelerazione Y"), "mm/s²"),
    122: (tr("Accelerazione Z"), "mm/s²"),
    130: (tr("Corsa massima X"), "mm"),
    131: (tr("Corsa massima Y"), "mm"),
    132: (tr("Corsa massima Z"), "mm"),
}

# schede ESP32 a 6 assi (come la LS_ESP32 del B1): assi A, B, C non usati dal laser
for _base, _label, _unit in ((100, tr("Passi/mm asse"), "step/mm"), (110, tr("Velocità massima"), "mm/min"),
                             (120, tr("Accelerazione"), "mm/s²"), (130, tr("Corsa massima"), "mm")):
    for _i, _ax in enumerate("ABC", start=3):
        SETTINGS[_base + _i] = (tr("{0} {1} (non usato dal laser)", _label, _ax), _unit)

# parametri propri del firmware Longer/MKS: senza documentazione pubblica, sola lettura in FreeLaserCut
VENDOR_SETTINGS = set(range(28, 30)) | set(range(33, 100))
VENDOR_LABEL = (tr("Parametro del firmware Longer/MKS (non documentato): sola lettura"), "")
for _n in (28, 37, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54):
    SETTINGS.setdefault(_n, VENDOR_LABEL)
SETTINGS[51] = (tr("Tipo di scheda (firmware Longer/MKS): sola lettura"), "")

# 0.17.2: area di lavoro credibile per un laser da hobby o da laboratorio. Un valore fuori (visto: $131=234500,
# probabilmente «234.500» letto senza il punto) non diventa il piano: FreeLaserCut lo ignora, avvisa e rilegge.
TRAVEL_MIN, TRAVEL_MAX = 10.0, 3000.0


def travel_ok(value):
    """Corsa ($130/$131) credibile, in mm."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return False
    return TRAVEL_MIN <= v <= TRAVEL_MAX


def bad_travel(settings):
    """[(numero, "valore")] di $130/$131 presenti ma non credibili. Lo zero non conta: molte schede lo lasciano
    così quando la corsa non è impostata, e allora il piano resta quello del profilo, come sempre."""
    out = []
    for n in (130, 131):
        v = (settings or {}).get(n, (settings or {}).get(str(n)))
        if v is None:
            continue
        try:
            if float(v) == 0:
                continue
        except (TypeError, ValueError):
            pass
        if not travel_ok(v):
            out.append((n, str(v)))
    return out


# impostazioni che contano di più per un laser: evidenziate nell'interfaccia
KEY_SETTINGS = {21, 22, 30, 31, 32, 110, 111, 120, 121, 130, 131}

ALARMS = {
    1: tr("Finecorsa attivato durante il movimento: posizione persa, rifai l'homing"),
    2: tr("Comando oltre l'area di lavoro (soft limits)"),
    3: tr("Reset durante il movimento: posizione persa, rifai l'homing"),
    4: tr("Sonda non nello stato iniziale"),
    5: tr("Sonda non toccata"),
    6: tr("Homing interrotto da un reset"),
    7: tr("Homing fallito: porta di sicurezza aperta"),
    8: tr("Homing fallito: finecorsa non rilasciato"),
    9: tr("Homing fallito: finecorsa non trovato"),
    10: tr("Homing fallito: finecorsa doppio"),
}

# 0.23.10 (rapporto 0CB6, Atomstack Hurricane): con il coperchio aperto la scheda dice «[MSG:Check door]», è nello
# stato Door, e se si accende il laser manda «ALARM:13» seguito da «ALARM:Door Open» e si riavvia. 13 non è un
# allarme di GRBL 1.1 (in grblHAL vuol dire un'altra cosa): vale come porta aperta solo con la porta vista
DOOR_ALARM = tr("Coperchio o porta della macchina aperti: chiudili. Con il coperchio aperto la scheda non accende il "
                "laser e si ferma")


# 1.0 (rapporti 5570 e seguenti, Longer B1): quando il sensore di fiamma scatta la scheda scrive «[MSG:!!!Warning!!!
# --------Flame sensor]», poi «ALARM:3», «[WARNING]flaeme sensor on» (scritto così) e «ALARM:12». 12 non è di GRBL 1.1 e
# in grblHAL è un finecorsa: vale come fiamma solo con quella riga vista. «FlameSensor on pin» dell'accensione dice solo
# dov'è collegato. Che cosa controllare: longer.net, «Ray5 Flame Sensor and Motion Sensor Alarm Troubleshooting».
FLAME_ALARM = tr("Il sensore di fiamma della macchina ha visto una fiamma. Guarda subito se c'è fuoco vero e spegnilo. "
                 "Se non c'è, può averlo ingannato una luce forte (sole, lampada) o lo sporco sul sensore: togli la luce, "
                 "pulisci il sensore, poi sblocca e rifai l'homing")


def fiamma_nel_testo(line):
    """La riga della scheda dice che il sensore di fiamma è scattato?"""
    t = str(line or "").lower()
    return "warning" in t and ("flame sensor" in t or "flaeme sensor" in t)


# 0.25.1: dal 10 in su i numeri degli allarmi, e dal 18 quelli degli errori, cambiano da un firmware all'altro. Con una
# tabella sola il pulsante di emergenza di una grblHAL («ALARM:10») diventava «Homing fallito: finecorsa doppio».
# Fonti, lette il 28/12/2026: grblHAL core, alarms.h, alarms.c, errors.h, errors.c; FluidNC, Alarm.h, Error.h, Error.cpp,
# Protocol.cpp e ProcessSettings.cpp.
GRBLHAL, FLUIDNC = "grblhal", "fluidnc"

_PULSANTE_FERMO = tr("Pulsante di emergenza premuto: rilascialo quando è tutto a posto, poi premi Sblocca")
_SERVE_HOMING = tr("La scheda vuole l'homing prima di muoversi: premi Homing")
_FINECORSA = tr("Un finecorsa risulta premuto: allontana la testa dal bordo, poi riprova")
_ACCENSIONE = tr("Un finecorsa o un pulsante della macchina risulta premuto già all'accensione: controllalo, poi premi "
                 "Sblocca")
_SONDA = tr("Protezione della sonda intervenuta: controlla la sonda, poi premi Sblocca")
_LASER_PRONTO = tr("Il laser o il mandrino non ha risposto alla scheda nel tempo previsto")
_MODULO = tr("Un modulo collegato alla scheda non risponde: spegni la macchina e controlla i collegamenti")
_AUTOTEST = tr("La scheda non ha superato il controllo dell'accensione: spegnila e riaccendila")
_MOTORE = tr("Guasto segnalato da un motore: spegni la macchina e controlla motori e cavi")
_CONFIG = tr("La configurazione della scheda ha un errore: guarda i messaggi dell'accensione nella Console")
_FUORI_LIMITI = tr("Valore fuori dai limiti accettati dalla scheda")
_NON_DISPONIBILE = tr("Funzione spenta o assente su questa scheda")
_MEMORIA_FILE = tr("La scheda non riesce a leggere o scrivere la sua memoria o la scheda SD")
_PASSWORD = tr("La scheda chiede una password per questo comando")
_ESPRESSIONE = tr("La scheda non capisce un'espressione o un comando di programma nella riga")
_NON_SUPPORTATO = tr("Comando G-code non supportato")

ALARMS_FW = {
    GRBLHAL: {10: _PULSANTE_FERMO, 11: _SERVE_HOMING, 12: _FINECORSA, 13: _SONDA, 14: _LASER_PRONTO,
              15: tr("Homing fallito: finecorsa doppio"), 16: _AUTOTEST, 17: _MOTORE,
              18: tr("Homing fallito: configurazione della scheda sbagliata"), 19: _MODULO, 20: _MODULO,
              21: tr("La memoria delle impostazioni della scheda non funziona"),
              22: tr("La scheda ha ricevuto più dati di quanti ne può tenere")},
    FLUIDNC: {10: _LASER_PRONTO, 11: _ACCENSIONE,
              12: tr("Un finecorsa è premuto e la scheda non sa da che parte: allontana la testa dal bordo a mano, a "
                     "macchina spenta"),
              13: _PULSANTE_FERMO, 14: _SERVE_HOMING, 15: _CONFIG, 16: _MODULO,
              17: tr("La scheda si è fermata per una riga di G-code che non accetta"), 18: _SONDA},
}
# allarmi dopo i quali la posizione letta non è più affidabile: 1-10 come in GRBL, poi quelli di ogni firmware
_POSIZIONE_PERSA = frozenset({1, 2, 3, 6, 7, 8, 9, 10})
_POSIZIONE_PERSA_FW = {GRBLHAL: frozenset({11, 15, 16, 17, 18}), FLUIDNC: frozenset({12, 13, 14, 16})}

ERRORS_FW = {
    GRBLHAL: {18: tr("La scheda si sta riavviando"), 19: _FUORI_LIMITI, 39: _FUORI_LIMITI,
              40: tr("La scheda aspetta un cambio utensile"),
              42: _NON_SUPPORTATO, 43: tr("Velocità più alta di quella massima della scheda"),
              44: tr("Potenza fuori dai limiti della scheda ($30 e $31)"), 45: _FINECORSA, 46: _SERVE_HOMING,
              48: tr("Comandi in conflitto nella stessa riga"), 49: _AUTOTEST, 50: _PULSANTE_FERMO, 51: _MOTORE,
              52: _FUORI_LIMITI, 53: _NON_DISPONIBILE, 58: _NON_DISPONIBILE, 77: _PASSWORD, 78: _PASSWORD,
              79: tr("La scheda è ferma per un allarme grave: sistema la causa, poi premi Sblocca"),
              84: _MEMORIA_FILE, 85: _MEMORIA_FILE, 86: _NON_DISPONIBILE, 89: _MEMORIA_FILE,
              **{n: _MEMORIA_FILE for n in range(60, 67)}, **{n: _ESPRESSIONE for n in range(71, 77)},
              **{n: _ESPRESSIONE for n in range(80, 84)}, 93: _ESPRESSIONE},
    FLUIDNC: {5: _NON_DISPONIBILE,
              18: tr("Nella configurazione della scheda non c'è nessun homing"),
              19: tr("La scheda non permette l'homing di un asse solo"),
              38: _FUORI_LIMITI, 39: _FUORI_LIMITI, 40: _ACCENSIONE, 80: _FUORI_LIMITI, 81: _FUORI_LIMITI,
              82: _MEMORIA_FILE, 83: _MEMORIA_FILE, 100: _MEMORIA_FILE, 101: _MEMORIA_FILE, 110: _PASSWORD,
              113: tr("La scheda si sta riavviando"),
              120: tr("La scheda è occupata da un altro programma o dalla sua pagina web"),
              130: tr("Spostamento annullato"), 150: _CONFIG, 151: _CONFIG, 152: _CONFIG,
              160: _MEMORIA_FILE, 161: _MEMORIA_FILE, 162: _NON_DISPONIBILE, 182: _NON_SUPPORTATO,
              **{n: _MEMORIA_FILE for n in range(60, 71)}, **{n: _ESPRESSIONE for n in range(170, 182)}},
}


def firmware_di(*testi):
    """Il firmware dal saluto della scheda e dalle righe di $I: GRBLHAL, FLUIDNC oppure "" (GRBL e tutti gli altri)."""
    t = " ".join(str(x) for x in testi if x).lower()
    return FLUIDNC if "fluidnc" in t else GRBLHAL if "grblhal" in t else ""


def posizione_persa(code, fw=""):
    return code in _POSIZIONE_PERSA or code in _POSIZIONE_PERSA_FW.get(fw, ())


def error_text(code, fw=""):
    """Testo di «error:N». Il numero resta sempre scritto accanto: se non è in tabella si dice che non lo si conosce."""
    return ERRORS_FW.get(fw, {}).get(code) or ERRORS.get(code) or tr("Errore sconosciuto")


def alarm_text(line, door_seen=False, fw="", flame_seen=False):
    """Testo di una riga «ALARM:…» della scheda. `fw`: vedi firmware_di. `flame_seen` (1.0): la scheda ha appena
    scritto che il sensore di fiamma è scattato."""
    body = line.split(":", 1)[1].strip() if ":" in line else ""
    try:
        code = int(body)
    except ValueError:
        code = None
    if flame_seen and code in (3, 12):
        return FLAME_ALARM
    if code in ALARMS_FW.get(fw, {}):
        return ALARMS_FW[fw][code]
    if code in ALARMS:
        return ALARMS[code]
    if "door" in body.lower() or (code == 13 and door_seen):
        return DOOR_ALARM
    return tr("Allarme sconosciuto")


ERRORS = {
    1: tr("Lettera di comando mancante"),
    2: tr("Valore numerico non valido"),
    3: tr("Comando $ non riconosciuto"),
    4: tr("Valore negativo non ammesso"),
    5: tr("Homing non abilitato ($22)"),
    6: tr("Impulso step troppo breve"),
    7: tr("Lettura memoria impostazioni fallita"),
    8: tr("Comando $ non ammesso durante il movimento"),
    9: tr("Bloccato da allarme: sblocca ($X) o fai homing ($H)"),
    10: tr("I soft limits richiedono l'homing"),
    11: tr("Riga troppo lunga"),
    12: tr("Velocità di step troppo alta"),
    13: tr("Porta di sicurezza aperta"),
    14: tr("Riga di avvio troppo lunga"),
    15: tr("Jog oltre l'area di lavoro"),
    16: tr("Comando di jog non valido"),
    17: tr("La modalità laser richiede l'uscita PWM"),
    20: tr("Comando G-code non supportato"),
    21: tr("Comandi in conflitto nella stessa riga"),
    22: tr("Avanzamento F non impostato"),
    23: tr("Serve un valore intero"),
    24: tr("Più comandi che usano gli assi nella stessa riga"),
    25: tr("Parola G-code ripetuta"),
    26: tr("Assi mancanti nel comando"),
    27: tr("Numero di riga non valido"),
    28: tr("Valore mancante"),
    29: "G59.x non supportato",
    30: "G53 ammesso solo con G0 o G1",
    31: tr("Assi non usati nella riga"),
    32: tr("Arco senza assi nel piano selezionato"),
    33: tr("Destinazione del movimento non valida"),
    34: tr("Geometria dell'arco non valida"),
    35: tr("Arco senza offset"),
    36: tr("Parole G-code non usate"),
    37: tr("Offset utensile non valido"),
    38: tr("Numero utensile non valido"),
}

# colore per stato macchina (usato da UI)
STATE_COLORS = {
    "Idle": "#30A46C",
    "Run": "#2E7CF6",
    "Jog": "#22B8CF",
    "Hold": "#F5A524",
    "Door": "#F5A524",
    "Home": "#8E6CF0",
    "Alarm": "#E5484D",
    "Check": "#8A9BBE",
    "Sleep": "#8A9BBE",
    "Attesa": "#8A9BBE",  # 0.23.13: porta aperta, la scheda non ha ancora risposto
    "Muta": "#F5A524",  # 0.23.13: porta aperta, la scheda non risponde
}
