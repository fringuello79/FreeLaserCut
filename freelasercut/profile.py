# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Profilo macchina: descrive il laser e genera i limiti per il G-code.

Il profilo "Longer B1 40W" nasce con i valori di targa e viene poi
riscritto con i valori reali letti dalla macchina ($I e $$).
"""
import copy
import json
import os
import re
from dataclasses import asdict, dataclass, field
from freelasercut.i18n import tr  # noqa: E402


LEGACY_DIR = "Freeburn"  # nome delle versioni fino alla 0.5.0
FIRST_RUN_FLAG = "avviso_sicurezza_ok"


def config_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, "FreeLaserCut")
    if not os.path.isdir(path):
        old = os.path.join(base, LEGACY_DIR)
        if os.path.isdir(old):  # aggiornamento da Freeburn: profili, materiali, camera e impostazioni restano
            try:
                import shutil

                shutil.copytree(old, path, ignore=shutil.ignore_patterns("remote.json", "*.log"))
                with open(os.path.join(path, FIRST_RUN_FLAG), "w", encoding="utf-8") as fh:
                    fh.write("dati copiati da Freeburn\n")
            except OSError:
                pass
    os.makedirs(os.path.join(path, "profiles"), exist_ok=True)
    return path


def _non_finito(v):
    """Vero se `v` è un numero non finito (NaN, infinito), anche dentro un elenco o un dizionario."""
    if isinstance(v, float):
        return v != v or v in (float("inf"), float("-inf"))
    if isinstance(v, (list, tuple)):
        return any(_non_finito(x) for x in v)
    if isinstance(v, dict):
        return any(_non_finito(x) for x in v.values())
    return False


def migrate_qsettings():
    """Copia una volta le preferenze (porta, finestre, cartelle) dal vecchio nome Freeburn."""
    from PySide6.QtCore import QSettings

    from .settings_store import app_settings

    new = app_settings()
    if new.value("_migrato_da_freeburn") or new.allKeys():
        return new
    old = QSettings(LEGACY_DIR, LEGACY_DIR)
    for k in old.allKeys():
        new.setValue(k, old.value(k))
    new.setValue("_migrato_da_freeburn", 1)
    new.sync()
    return new


def _f(settings, n, default):
    try:
        return float(settings[n])
    except (KeyError, ValueError, TypeError):
        return default


def neg_axes(value):
    """0.25.0 (#46): `negative_space` letto asse per asse -> (X negativa?, Y negativa?). True o False valgono per
    tutti e due gli assi (così è sempre stato); "x" o "y" = solo quell'asse conta in negativo. None = non ancora noto,
    vale come positivo."""
    if value in ("x", "y"):
        return value == "x", value == "y"
    return bool(value), bool(value)


def neg_value(nx, ny):
    """Il contrario di neg_axes: il valore da tenere nel profilo."""
    return bool(nx) if bool(nx) == bool(ny) else ("x" if nx else "y")


def neg_from_board(info, settings, mpos):
    """0.25.0 (#46): come conta le coordinate una scheda grblHAL che mette lo zero dove finisce l'homing ($22 con il bit
    8). Lo dice il verso dell'homing ($23), asse per asse: chi va a cercare il finecorsa verso il meno poi conta da 0
    in su, chi lo cerca verso il più conta da 0 in giù (grblHAL, machine_limits.c, limits_set_work_envelope).
    Dalla posizione non si capisce: dopo l'homing è 0, 0 in tutti i casi. None = non è una scheda così."""
    if "GRBLHAL" not in "\n".join(str(x) for x in (info or [])).upper():
        return None
    s = settings or {}
    try:
        flags = int(float(s.get(22, s.get("22", 0))))
        mask = int(float(s.get(23, s.get("23"))))
    except (TypeError, ValueError):
        return None
    if not flags & 8 or max(abs(float(mpos[0])), abs(float(mpos[1]))) > 1.0:
        return None
    return neg_value(not mask & 1, not mask & 2)


@dataclass
class MachineProfile:
    name: str = "Longer B1 40W"
    model: str = "Longer B1 40W"
    source: str = tr("valori di targa")  # oppure "letto dalla macchina"
    firmware: str = ""
    vendor_fw: str = ""  # es. "LGT V1.2.3" (firmware Longer)
    board: str = ""  # es. "LS_ESP32"
    rx_buffer: int = 128
    planner_blocks: int = 16
    negative_space: object = None  # True/False dopo il primo homing ("x"/"y" = solo quell'asse), None = non ancora noto
    hard_limits: bool = False
    junction_dev: float = 0.01
    baud: int = 115200
    bed_x: float = 450.0
    bed_y: float = 440.0
    s_max: float = 1000.0
    s_min: float = 0.0
    laser_mode: bool = True
    homing: bool = True
    soft_limits: bool = False
    max_rate_x: float = 36000.0
    max_rate_y: float = 36000.0
    accel_x: float = 2500.0
    accel_y: float = 2500.0
    steps_x: float = 80.0
    steps_y: float = 80.0
    spot_x_mm: float = 0.10
    spot_y_mm: float = 0.15
    focus_mm: float = 50.0
    optical_power: str = "44–48 W (4 diodi, 450–460 nm)"
    air_on: str = "M8"
    air_off: str = "M9"
    # 0.20.1: il comando dell'aria l'ha scelto la persona (Macchina → Air assist): rifacendo il profilo dalla scheda
    # («Riconosci la macchina → Applica») resta il suo, non quello di partenza del modello
    air_chosen: bool = False
    raw_settings: dict = field(default_factory=dict)
    # 0.23.17 (Stefano Modena, Falcon A1 Pro, rapporto 9317): corse (X, Y) che la persona ha confermato con «Tengo la
    # mia area» anche se più grandi dell'area di targa del modello (macchina modificata). [] = mai confermate
    area_kept: list = field(default_factory=list)
    # 0.25.0 (Roberto C., Falcon A1): [corsa X, corsa Y, $130, $131] confermate con «Tengo la mia area» anche se la
    # scheda dichiara una corsa più piccola. Vale solo per questi quattro numeri
    area_kept_board: list = field(default_factory=list)
    # 0.23.17 (riesame della F, problema 1): le corse ($130, $131) che la scheda diceva quando la persona ha scelto
    # «Usa X × Y» nel cancello delle calibrazioni. Finché la scheda ripete questi valori l'area del profilo resta
    # quella scelta (prima ogni lettura di «$$» la riportava a quella della scheda, anche a calibrazione partita).
    # 0 = quell'asse la scheda non l'aveva ancora detto: vale il primo valore che dirà. [] = nessuna scelta
    area_board_ignored: list = field(default_factory=list)
    # 0.23.19: bordi del piano (come si vede) dove la testa ha toccato un finecorsa in un giro automatico:
    # {"x0": mm, "y0": mm, "x1": mm, "y1": mm}, solo i lati toccati. I movimenti automatici restano più in qua
    bordi_toccati: dict = field(default_factory=dict)
    # 1.0: distanza dai bordi (mm) dei movimenti automatici, scelta dalla persona; 0 = decide il programma
    margine_giri: float = 0.0
    # 1.0: velocità (mm/min) dei movimenti automatici, scelta dalla persona; 0 = quella degli spostamenti a vuoto, al
    # massimo giri.VEL_MAX
    vel_giri: float = 0.0
    # 1.0: riquadro [x0, y0, x1, y1] dei dischi dell'ultima calibrazione incisa, per ritrovarli sul cartone
    dischi_incisi: list = field(default_factory=list)
    # scansione avanti e indietro: [[velocità mm/min, sfasamento mm fra righe di andata e ritorno], ...]
    scan_offsets: list = field(default_factory=list)
    # la scheda non conosce G55 (es. firmware Acmer): il sistema «assoluto» si fa in G54 togliendo il suo offset
    no_g55: bool = False
    # 0.22.6 (funzione in prova): K40 con la scheda Lihuiyu («M2» ecc.; "" = non è una K40) e potenza dalla manopola
    # della macchina (il programma accende e spegne soltanto: niente puntino, niente scala di grigi)
    k40_board: str = ""
    power_knob: bool = False
    # assi invertiti rispetto al piano di FreeLaserCut (0,0 davanti a sinistra): per esempio macchine con l'origine
    # dietro, o motori montati al contrario. Il piano resta come lo vedi; cambiano coordinate inviate e jog.
    invert_x: bool = False
    invert_y: bool = False
    # angolo dello 0 scelto nella configurazione guidata: "fl" davanti a sinistra, "bl" dietro a sinistra, "fr" davanti
    # a destra, "br" dietro a destra; "" = non indicato. Serve solo per gli assi non ancora provati con le frecce:
    # quando l'homing dice se le coordinate sono negative, il loro verso si ricalcola da qui.
    origin_corner: str = ""
    # assi provati con le frecce (o decisi a mano con le spunte): il loro verso è un fatto, non si ricalcola più
    tested_x: bool = False
    tested_y: bool = False
    axes_tested: bool = False  # tutti e due (dalla 0.13.0; resta per i profili già salvati)
    # 0.19.3: piano mostrato ruotato rispetto alla macchina, in quarti di giro antiorari: 0 = non ruotato, 1 = «ruotato
    # a sinistra», 3 = «ruotato a destra» (2 = capovolto: la matematica lo regge, la configurazione non lo offre).
    # Cambia solo da dove si guarda il piatto: assi, punto zero e file dei progetti restano quelli della macchina.
    # Con il piano ruotato bed_x/bed_y sono le misure del piano COME SI VEDE (larghezza, altezza): le corse della
    # macchina sono travel(). Nel file del profilo restano le corse della macchina (save/load le scambiano), così
    # una versione precedente che legge lo stesso file trova l'area giusta.
    view_rot: int = 0
    # 0.17.12: asse Z motorizzato e autofocus con sonda (comando GRBL G38.2). La sonda deve essere collegata
    # all'ingresso «Probe» della scheda, non a un finecorsa.
    z_motor: bool = False
    af_probe: bool = False
    af_distance: float = 8.0  # dopo il tocco la testa si allontana di tanto: distanza di fuoco dal materiale (mm)
    af_travel: float = 30.0  # corsa massima in cerca del materiale (mm): oltre, si ferma con un errore
    af_feed: float = 200.0  # velocità di ricerca (mm/min)
    af_slow: float = 40.0  # secondo tocco, lento e preciso (mm/min)
    af_toward_minus: bool = True  # verso il materiale = Z− (normale); False per le macchine al contrario
    # 0.21.2 (Ale): spostamenti a vuoto del lavoro e del Contorno a una velocità scelta (G1 S0) invece che alla
    # velocità massima della scheda (G0): per le macchine che vibrano, o se il pezzo si sposta
    slow_travel: bool = False
    travel_feed: float = 3000.0  # mm/min
    # 0.23.9 (Evoluzione2): solo la strada fino al disegno a quella velocità (dalla posizione della testa al primo
    # tratto acceso, e l'andata al primo punto del Contorno); dentro il lavoro gli spostamenti restano veloci
    slow_approach: bool = False
    # 0.25.2: l'avvicinamento lento si è acceso da solo (macchina nuova) e la persona non l'ha ancora saputo: lo dice la
    # finestra «Avvio del lavoro», la prima volta. False = già detto, o scelto da lei
    approach_note: bool = False
    # 0.23.9 (Ale): zone vietate alla testa che valgono per questa macchina (un perno fisso, un morsetto): nel TELAIO
    # della macchina (core/zona.py), così restano dove sono anche con il piano ruotato. E l'ingombro della testa:
    # quanto sporge dal punto del laser a sinistra, a destra, davanti e dietro (mm)
    zones: list = field(default_factory=list)
    head_box: list = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])
    # 0.23.9: passare sopra una zona con la testa alzata (solo con z_motor). zone_lift = mm di alzata (0 = spenta);
    # vale solo se la persona ha fatto la «prova dell'alzata» e ha confermato che la testa SALE: zone_lift_tested =
    # mm provati, zone_lift_sign = verso della Z con cui è stata fatta la prova (+1 = Z+ sale). Se poi il verso della
    # Z del profilo cambia (af_toward_minus), la prova non vale più e la testa torna a girare intorno
    zone_lift: float = 0.0
    zone_lift_tested: float = 0.0
    zone_lift_sign: int = 0
    # 0.25.1 (Leone, Mauro): puntatore rosso a croce di fianco al laser: (croce − laser) nei versi della macchina, mm;
    # [] = non misurato (ui/puntatore_ui.py)
    pointer: list = field(default_factory=list)
    # 0.23.10 (Mauro, 30/11): potenza (%) e velocità dei dischi incisi dalla calibrazione della camera dall'alto.
    # 0 = scelta da FreeLaserCut secondo la potenza del laser (prima era sempre il 40%: su un laser forte passava il
    # cartone e incideva il piano)
    # 0.23.10: macchina senza finecorsa con zone vietate: «Non chiedere più» se la testa è nello 0
    zone_zero_noask: bool = False
    target_pct: float = 0.0
    target_feed: float = 1000.0
    # 0.23.11 (Nano Duo di Valerio, rapporto FDBB, funzione in prova): incisore galvo con firmware GRBL (specchi al
    # posto della testa: niente homing, campo fisso) e righe che il firmware vuole all'inizio e alla fine di ogni
    # lavoro (sul Nano Duo «M98» e «M99», dal file di configurazione di Longer). Vuote = nessuna riga in più
    galvo: bool = False
    job_start: str = ""
    job_end: str = ""
    # 0.23.11 (Roberto C., Falcon A1: il programma del produttore, dopo l'homing, porta la testa dietro a sinistra,
    # fuori dalla vista della camera sul coperchio): dove portare la testa dopo l'homing chiesto dall'utente. Angolo del PIANO come
    # lo vedi ("bl" dietro a sinistra, "br", "fl", "fr", "c" centro), "" = resta dov'è (come sempre)
    park_after_home: str = ""
    # 0.23.16: pause di raffreddamento nei lavori lunghi (raffreddamento.py): ogni quanti minuti di lavoro, per quanti
    # minuti, se riprende da sola, se spegne l'aria e se porta la testa da parte. Spente nei profili di prima
    cool_on: bool = False
    cool_every_min: float = 30.0
    cool_for_min: float = 10.0
    cool_auto: bool = True
    cool_air_off: bool = True
    cool_park: bool = False
    # 0.23.19 («Calibra gli assi», funzione in prova). Valori vuoti di serie: un profilo di prima si carica uguale.
    # kinematics: struttura detta dalla persona ("" non detta, "cartesiana", "corexy"); axis_cal: l'ultima calibrazione
    # scritta {"quando", "prima": [x, y], "dopo": [x, y], "correzione": [cx, cy]} (per «Rimetti i valori di prima» e per
    # accorgersi di una scheda che non la conserva); axis_redo: cose da ricontrollare dopo (camera_piano, camera_testa,
    # rilevatore, zone, origine, area, scansione). Legati a questa macchina: non vanno nei profili condivisi
    kinematics: str = ""
    axis_cal: dict = field(default_factory=dict)
    axis_redo: list = field(default_factory=list)

    def park_point(self, margin=10.0):
        """0.23.11: il punto del piano (mm) del parcheggio dopo l'homing, o None."""
        k = str(self.park_after_home or "")
        if not k:
            return None
        bx, by = float(self.bed_x), float(self.bed_y)
        pts = {"fl": (margin, margin), "fr": (bx - margin, margin), "bl": (margin, by - margin),
               "br": (bx - margin, by - margin), "c": (bx / 2, by / 2)}
        return pts.get(k)

    def rest_point(self, margin=10.0):
        """0.23.18 (rapporto 7DE2): dove va la testa alla fine di un lavoro di prova (test materiale, prova della
        scansione, rilievo, cucina): il parcheggio scelto in Macchina → «Dopo l'homing» o, se non c'è, vicino a casa
        (`home_point`). Prima andava sempre nel punto 0,0 del piano: l'angolo davanti a sinistra anche con l'homing da
        un'altra parte, ed esattamente sul bordo."""
        return self.park_point(margin) or self.home_point(margin)

    def travel_speed(self):
        """0.21.2: velocità degli spostamenti a vuoto se «Spostamenti a vuoto più lenti» è acceso, altrimenti None.
        Fra 100 mm/min e la velocità massima della scheda."""
        if self.slow_travel is not True:
            return None
        try:
            v = float(self.travel_feed)
        except (TypeError, ValueError):
            v = 3000.0
        if v != v:
            v = 3000.0
        vmax = min(float(self.max_rate_x or 6000.0), float(self.max_rate_y or 6000.0))
        return float(round(min(max(v, 100.0), max(vmax, 100.0))))

    def laser_watts(self):
        """0.23.10: la potenza ottica più alta scritta nel profilo, in W («20–40 W» → 40), None se non c'è."""
        import re

        txt = str(self.optical_power or "").replace(",", ".")
        vals = [float(v) for v in re.findall(r"(\d+(?:\.\d+)?)\s*(?=W)", txt)]
        vals += [float(b) for _a, b in re.findall(r"(\d+(?:\.\d+)?)\s*[–-]\s*(\d+(?:\.\d+)?)\s*W", txt)]
        return max(vals) if vals else None

    def target_power(self):
        """0.23.10: potenza (%) dei dischi della calibrazione: quella scelta, o una prudente secondo il laser."""
        try:
            v = float(self.target_pct)
        except (TypeError, ValueError):
            v = 0.0
        if 1.0 <= v <= 100.0:
            return v
        w = self.laser_watts()
        if w is None:
            return 40.0
        return 12.0 if w >= 40 else 20.0 if w >= 20 else 30.0 if w >= 10 else 40.0

    def target_speed(self):
        try:
            v = float(self.target_feed)
        except (TypeError, ValueError):
            v = 1000.0
        return min(max(v, 100.0), 20000.0)

    def nuova_macchina(self):
        """0.25.2 (Evoluzione2, Alberto: passi persi negli spostamenti veloci): una macchina aggiunta adesso parte con
        l'«Avvicinamento lento» acceso. Non si chiama mai su un profilo che c'è già. Fuori la K40 (gli spostamenti veloci
        li fa la scheda, alla velocità sua) e i galvo (specchi, nessuna testa da spostare). -> self"""
        if not self.k40_board and not self.galvo and self.slow_travel is not True:
            self.slow_approach = self.approach_note = True
        return self

    def approach_speed(self):
        """0.23.9: velocità dell'avvicinamento al disegno (prima del primo tratto acceso), None = veloce.
        Con «Spostamenti a vuoto più lenti» acceso vale quella; altrimenti «Avvicinamento lento» usa la stessa velocità."""
        v = self.travel_speed()
        if v is not None or self.slow_approach is not True:
            return v
        on, self.slow_travel = self.slow_travel, True
        try:
            return self.travel_speed()
        finally:
            self.slow_travel = on

    @classmethod
    def from_machine(cls, settings, info_lines=None, base=None, hold_area=False):
        """hold_area (0.23.17): c'è una procedura che muove la testa da sola (calibrazione, allineamento): l'area resta
        quella con cui è partita, qualunque cosa dica la scheda adesso; il resto delle impostazioni si aggiorna."""
        p = base or cls()
        s = {int(k): v for k, v in settings.items()}
        if s:
            # 0.23.17 (rapporto 9317): con la risposta a «$$» vuota il profilo non diventa «letto dalla macchina»:
            # area e impostazioni restano quelle di prima, non verificate sulla scheda
            p.raw_settings = {str(k): v for k, v in sorted(s.items())}
            p.source = tr("letto dalla macchina")
            p.s_max = _f(s, 30, p.s_max)
            p.s_min = _f(s, 31, p.s_min)
            p.laser_mode = _f(s, 32, 1) >= 1
            p.homing = _f(s, 22, 1 if p.homing else 0) >= 1  # senza $22 (FluidNC) resta quello che si sa già
            p.soft_limits = _f(s, 20, 0) >= 1
            p.max_rate_x = _f(s, 110, p.max_rate_x)
            p.max_rate_y = _f(s, 111, p.max_rate_y)
            p.accel_x = _f(s, 120, p.accel_x)
            p.accel_y = _f(s, 121, p.accel_y)
            p.steps_x = _f(s, 100, p.steps_x)
            p.steps_y = _f(s, 101, p.steps_y)
            p.hard_limits = _f(s, 21, 0) >= 1
            p.junction_dev = _f(s, 11, p.junction_dev)
            travel_x, travel_y = _f(s, 130, 0), _f(s, 131, 0)
            from .grbl_codes import travel_ok

            tx, ty = p.travel()  # 0.19.3: $130/$131 sono le corse della macchina, non le misure del piano come si vede
            if travel_ok(travel_x):  # 0.17.2: un valore non credibile (es. 234500) non diventa il piano
                tx = travel_x
            if travel_ok(travel_y):
                ty = travel_y
            if p.follows_board(travel_x, travel_y) and not hold_area:
                p.set_travel(tx, ty)
        if any(str(l).startswith(("[VER:", "[OPT:")) for l in info_lines or []):
            # 0.23.15 (rapporto 1FAA): la scheda ha risposto a $I, quindi nome del firmware e della scheda sono quelli
            # che dice adesso. Prima restavano quelli della macchina letta in precedenza: un profilo provato con il
            # simulatore («LGT V1.2.3», «LS_ESP32-SIM») li teneva anche dopo aver letto una scheda vera diversa
            p.vendor_fw, p.board = "", ""
        for line in info_lines or []:
            m = re.match(r"\[VER:([^\]]*)\]", line)
            if m:
                p.firmware = m.group(1).strip(":")
            m = re.match(r"\[OPT:[^,\]]*,(\d+),(\d+)", line)
            if m:
                p.planner_blocks, p.rx_buffer = int(m.group(1)), int(m.group(2))
            m = re.match(r"\[MSG:FW:([^|\]]*)(?:\|MB:([^\]]*))?", line)
            if m:
                p.vendor_fw = m.group(1).strip()
                p.board = (m.group(2) or "").strip()
            m = re.match(r"^\[(LGT[^\]]*)\]$", line)
            if m and not p.vendor_fw:
                p.vendor_fw = m.group(1).strip()
        return p

    def scan_offset(self, speed):
        """Sfasamento (mm) fra le righe di andata e quelle di ritorno alla velocità data (mm/min).
        Fra due valori della tabella si interpola; fuori dalla tabella il valore cresce in proporzione alla
        velocità, perché il ritardo del laser è un tempo. Tabella vuota = nessuna correzione."""
        pts = []
        for item in self.scan_offsets or []:
            try:
                s, d = float(item[0]), float(item[1])
            except (TypeError, ValueError, IndexError):
                continue
            if s > 0:
                pts.append((s, d))
        if not pts or speed <= 0:
            return 0.0
        pts.sort()
        if speed <= pts[0][0]:
            return pts[0][1] * speed / pts[0][0]
        if speed >= pts[-1][0]:
            return pts[-1][1] * speed / pts[-1][0]
        for (sa, da), (sb, db) in zip(pts, pts[1:]):
            if sa <= speed <= sb:
                return da + (db - da) * (speed - sa) / (sb - sa)
        return 0.0

    def firmware_label(self):
        parts = [x for x in (self.vendor_fw, f"GRBL {self.firmware}" if self.firmware else "", self.board) if x]
        return "  ·  ".join(parts)

    def bed_offset(self):
        """Da coordinate macchina (MPos) al telaio della macchina (0..corsa): telaio = MPos + offset."""
        nx, ny = neg_axes(self.negative_space)
        tx, ty = self.travel()
        return (tx if nx else 0.0, ty if ny else 0.0)

    # ---------------------------------------------------------------- piano ruotato (0.19.3)
    # Tre sistemi: il PIANO come si vede e si disegna (u orizzontale 0..bed_x, v verso l'alto 0..bed_y); il TELAIO
    # della macchina vista di fronte (x 0..corsa X da sinistra, y 0..corsa Y dal davanti: è il piano di sempre, quando
    # non è ruotato); le coordinate MACCHINA che vanno nel G-code (telaio, più verso degli assi e coordinate negative).
    # È sempre una rotazione vera: il solo scambio di X con Y sarebbe uno specchio e le scritte uscirebbero rovesciate.
    def rot(self):
        try:
            return int(self.view_rot or 0) % 4
        except (TypeError, ValueError):
            return 0

    def travel(self):
        """(corsa X, corsa Y) della macchina, in mm."""
        if self.rot() % 2:
            return (self.bed_y, self.bed_x)
        return (self.bed_x, self.bed_y)

    def set_travel(self, tx, ty):
        """Corse della macchina → misure del piano come si vede."""
        if self.rot() % 2:
            self.bed_x, self.bed_y = float(ty), float(tx)
        else:
            self.bed_x, self.bed_y = float(tx), float(ty)

    def set_view_rot(self, k):
        """Cambia l'orientamento del piano lasciando ferme le corse della macchina. -> True se è cambiato."""
        try:
            k = int(k) % 4
        except (TypeError, ValueError):
            k = 0
        if k == self.rot():
            self.view_rot = k
            return False
        tx, ty = self.travel()
        self.view_rot = k
        self.set_travel(tx, ty)
        return True

    def plane_to_frame(self, u, v):
        k = self.rot()
        if k == 1:
            return v, self.bed_x - u
        if k == 2:
            return self.bed_x - u, self.bed_y - v
        if k == 3:
            return self.bed_y - v, u
        return u, v

    def frame_to_plane(self, x, y):
        k = self.rot()
        if k == 1:
            return self.bed_x - y, x
        if k == 2:
            return self.bed_x - x, self.bed_y - y
        if k == 3:
            return y, self.bed_y - x
        return x, y

    def frame_delta(self, du, dv):
        """Uno spostamento sul piano, visto nel telaio della macchina."""
        k = self.rot()
        if k == 1:
            return dv, -du
        if k == 2:
            return -du, -dv
        if k == 3:
            return -dv, du
        return du, dv

    def plane_delta(self, dx, dy):
        """Uno spostamento nel telaio della macchina, visto sul piano."""
        k = self.rot()
        if k == 1:
            return -dy, dx
        if k == 2:
            return -dx, -dy
        if k == 3:
            return dy, -dx
        return dx, dy

    def to_machine_delta(self, du, dv):
        """Uno spostamento sul piano → lo spostamento da chiedere alla macchina (frecce, lavori «dalla testa»)."""
        dx, dy = self.frame_delta(du, dv)
        sx, sy = self.axis_sign()
        return sx * dx, sy * dy

    def from_machine_delta(self, dmx, dmy):
        """Uno spostamento della macchina → lo spostamento che si vede sul piano."""
        sx, sy = self.axis_sign()
        return self.plane_delta(sx * dmx, sy * dmy)

    def homing_mask(self):
        """$23 della scheda (verso dell'homing: 1 = X verso il meno, 2 = Y verso il meno), o None se non è noto."""
        raw = getattr(self, "raw_settings", None) or {}
        try:
            return int(float(raw.get("23", raw.get(23))))
        except (TypeError, ValueError):
            return None

    def home_machine(self):
        """Coordinate macchina del punto in cui l'homing lascia la testa, o None se non si può sapere.
        Coordinate positive (o non ancora note): è lo 0. Coordinate negative (GRBL classico, corsa da −corsa a 0):
        dipende dal verso dell'homing ($23): verso il più è lo 0, verso il meno è l'estremo opposto (così fa, per
        esempio, il Longer B1 quando conta in negativo)."""
        if not self.negative_space:
            return (0.0, 0.0)
        mask = self.homing_mask()
        if mask is None:
            return None
        tx, ty = self.travel()
        nx, ny = neg_axes(self.negative_space)
        return (-tx if nx and mask & 1 else 0.0, -ty if ny and mask & 2 else 0.0)

    def home_corner(self):
        """L'angolo del piano (come si vede) in cui l'homing lascia la testa: «casa». Se non si può sapere
        (coordinate negative e $23 non letto) resta l'angolo davanti a sinistra della macchina, come fino alla 0.19.2."""
        hm = self.home_machine()
        if hm is None:
            u, v = self.frame_to_plane(0.0, 0.0)
        else:
            u, v = self.to_bed(*hm)
        w, h = float(self.bed_x), float(self.bed_y)
        return (0.0 if u < w / 2 else w, 0.0 if v < h / 2 else h)

    def home_point(self, margin=10.0):
        """Punto del piano vicino a «casa» (l'angolo dell'homing), a `margin` mm dai bordi: è dove torna la testa a
        fine lavoro con le coordinate assolute. Arrivare esattamente nell'angolo può far scattare il finecorsa (sul
        B1 è successo). Fino alla 0.19.2 era sempre l'angolo davanti a sinistra, anche per le macchine con l'homing
        da un'altra parte (rapporti del 13–14/11: K40 con l'homing dietro a sinistra, testa mandata davanti)."""
        w, h = float(self.bed_x), float(self.bed_y)
        cu, cv = self.home_corner()
        mx, my = min(float(margin), w), min(float(margin), h)
        return (mx if cu == 0.0 else w - mx, my if cv == 0.0 else h - my)

    def air_cmds(self):
        """(comando che accende l'aria, comando che la spegne) per lavori, prove e pulsante Aria (0.18.5).
        M8/M9 di solito; M7/M9 su alcune schede; ("", "") = nessun comando (aria a mano o sempre accesa).
        Valori diversi da quelli ammessi (profilo scritto a mano) non arrivano mai alla scheda."""
        on = str(self.air_on or "").strip().upper()
        off = str(self.air_off or "").strip().upper()
        if on not in ("M7", "M8", "M106"):
            return "", ""
        if off not in ("M9", "M107"):
            off = "M107" if on == "M106" else "M9"
        return on, off

    def axis_sign(self):
        """(+1|-1, +1|-1): verso degli assi della macchina rispetto al piano."""
        return (-1.0 if self.invert_x else 1.0, -1.0 if self.invert_y else 1.0)

    @staticmethod
    def corner_inversion(corner, negative=None):
        """(inverti X, inverti Y) che mettono lo 0 della macchina nell'angolo indicato del piano.
        Con le coordinate positive (quasi tutti i laser a diodo) lo 0 è dove gli assi partono; con le coordinate
        negative (GRBL classico dopo l'homing) lo 0 sta all'altra estremità, quindi il verso si rovescia."""
        corner = corner or "fl"
        nx, ny = neg_axes(negative)
        return (("r" in corner[1:]) != nx, (corner[0] == "b") != ny)

    def corner_now(self):
        """Angolo del piano in cui cade lo 0 della macchina con le impostazioni attuali (sempre ricavato dal verso
        degli assi e dalle coordinate: così non resta mai indietro rispetto a quello che fa la macchina)."""
        nx, ny = neg_axes(self.negative_space)
        return ("b" if self.invert_y != ny else "f") + ("r" if self.invert_x != nx else "l")

    def corner_conflict(self):
        """0.21.1 (rapporto 2E95, Falcon A1): l'angolo dello 0 scelto nella configurazione guidata e il verso degli assi
        provati con le frecce dicono due cose diverse? -> l'angolo scelto, oppure None se vanno d'accordo (o se non si
        può ancora dire: senza l'homing non si sa se le coordinate sono negative, e l'angolo degli assi non è sicuro).
        Fino alla 0.21.0 vinceva in silenzio la prova delle frecce: lo 0, il pallino verde e il ritorno a fine lavoro
        finivano nell'angolo opposto a quello indicato, e la freccia «su» mandava la testa verso il davanti."""
        c = str(self.origin_corner or "")
        if len(c) != 2 or c[0] not in "fb" or c[1] not in "lr" or self.negative_space is None:
            return None
        return c if self.corner_now() != c else None

    def follow_corner(self, corner):
        """0.21.1: gli assi seguono l'angolo dello 0 (quello dove va la testa con l'homing). Gli assi che cambiano
        tornano «da provare»; l'angolo resta quello scelto. -> True se è cambiato qualcosa."""
        ix, iy = self.corner_inversion(corner, self.negative_space)
        old = (self.invert_x, self.invert_y, self.tested_x, self.tested_y, self.origin_corner)
        if bool(self.invert_x) != bool(ix):
            self.invert_x, self.tested_x = bool(ix), False
        if bool(self.invert_y) != bool(iy):
            self.invert_y, self.tested_y = bool(iy), False
        self.axes_tested = bool(self.tested_x and self.tested_y)
        self.origin_corner = corner
        return (self.invert_x, self.invert_y, self.tested_x, self.tested_y, self.origin_corner) != old

    # 0.25.2: quello che nel profilo ha deciso o misurato la persona, e che la scheda non può dire
    SCELTE = ("slow_travel", "travel_feed", "slow_approach", "approach_note", "zones", "head_box", "zone_lift",
              "zone_lift_tested", "zone_lift_sign", "zone_zero_noask", "z_motor", "af_probe", "af_distance", "af_travel",
              "af_feed", "af_slow", "af_toward_minus", "park_after_home", "cool_on", "cool_every_min", "cool_for_min",
              "cool_auto", "cool_air_off", "cool_park", "target_pct", "target_feed", "pointer", "kinematics", "axis_cal",
              "axis_redo", "margine_giri", "vel_giri")

    def _stessa_z(self, old):
        """Stessa scheda, con la Z impostata allo stesso modo? False anche quando non si sa."""
        if not (self.vendor_fw or self.board or self.firmware) or \
                (self.vendor_fw, self.board, self.firmware) != (old.vendor_fw, old.board, old.firmware):
            return False
        for n in ("3", "102"):
            try:
                if abs(float(self.raw_settings[n]) - float(old.raw_settings[n])) > 1e-3:
                    return False
            except (KeyError, TypeError, ValueError):
                return False
        return True

    def keep_user_orientation(self, old):
        """0.19.5: «Riconosci la macchina → Applica» rifà il profilo dalla scheda; quello che l'utente ha deciso per la
        stessa macchina non va perso: piano ruotato, angolo dello 0, assi provati con le frecce (o decisi a mano) e
        il loro verso. Gli assi non provati seguono di nuovo l'angolo scelto, con le coordinate lette ora."""
        self.set_view_rot(old.rot())
        if self.negative_space is None and old.negative_space is not None:
            self.negative_space = old.negative_space  # già visto con l'homing su questa macchina
        if old.origin_corner:
            self.origin_corner = old.origin_corner
        if old.tested_x or old.axes_tested:
            self.invert_x, self.tested_x = old.invert_x, True
        if old.tested_y or old.axes_tested:
            self.invert_y, self.tested_y = old.invert_y, True
        self.axes_tested = bool(self.tested_x and self.tested_y)
        self.recompute_untested_axes()
        # 0.25.2: anche tutto il resto che ha messo la persona: prima rifare il profilo cancellava senza dirlo le zone
        # vietate, il parcheggio, le pause di raffreddamento, gli spostamenti lenti…
        for k in self.SCELTE:
            setattr(self, k, copy.deepcopy(getattr(old, k)))
        if old.scan_offsets:  # misurata su questa macchina: vale più di quella del catalogo
            self.scan_offsets = copy.deepcopy(old.scan_offsets)
        if all(abs(a - b) < 0.01 for a, b in zip(self.travel(), old.travel())):  # stessa area: anche le risposte date
            for k in ("area_kept", "area_kept_board", "area_board_ignored", "bordi_toccati",
                      "dischi_incisi"):
                setattr(self, k, copy.deepcopy(getattr(old, k)))
        # la «prova dell'alzata» dice che con quel verso della Z la testa SALE: resta valida solo se la scheda è la stessa
        # e la Z è impostata come allora ($3 verso, $102 passi). Con qualunque dubbio si rifà
        if not self._stessa_z(old):
            self.zone_lift_tested, self.zone_lift_sign = 0.0, 0
        # 0.20.1: anche il comando dell'aria, se l'ha scelto la persona o se non è quello di partenza di prima (M8):
        # prima della 0.20.1 rifare il profilo lo riportava sempre a M8 (rapporti del 15/11, MKS DLC32 che vuole M7)
        if old.air_chosen or str(old.air_on or "").strip().upper() != "M8":
            self.air_on, self.air_off = old.air_cmds()
            self.air_chosen = True

    def recompute_untested_axes(self):
        """Dopo l'homing (coordinate negative o no ora note): il verso degli assi NON provati segue l'angolo scelto.
        Gli assi provati con le frecce restano come sono. -> True se è cambiato qualcosa."""
        if not self.origin_corner:
            return False
        ix, iy = self.corner_inversion(self.origin_corner, self.negative_space)
        old = (self.invert_x, self.invert_y)
        if not self.tested_x:
            self.invert_x = ix
        if not self.tested_y:
            self.invert_y = iy
        return (self.invert_x, self.invert_y) != old

    def to_machine(self, x, y):
        """Punto del piano (come si vede) → coordinate macchina."""
        x, y = self.plane_to_frame(x, y)
        tx, ty = self.travel()
        ox, oy = self.bed_offset()
        if self.invert_x:
            x = tx - x
        if self.invert_y:
            y = ty - y
        return x - ox, y - oy

    def to_bed(self, mx, my):
        """Coordinate macchina → punto del piano (come si vede)."""
        tx, ty = self.travel()
        ox, oy = self.bed_offset()
        bx, by = mx + ox, my + oy
        if self.invert_x:
            bx = tx - bx
        if self.invert_y:
            by = ty - by
        return self.frame_to_plane(bx, by)

    def reach_box(self, board_travel=None, negative=None):
        """0.21.2 (rapporto 3802): il rettangolo del piano (come si vede: x0, y0, x1, y1) dove la testa può andare
        davvero. È il piano del profilo; se la scheda ha i limiti software attivi (board_travel = ($130, $131), da
        ctl.soft_limits()) è anche la parte di piano che la scheda accetta: -corsa..0 con le coordinate negative,
        0..corsa con quelle positive. Senza sapere il verso delle coordinate (`negative` None e homing non ancora
        visto) resta il piano del profilo."""
        x0, y0, x1, y1 = 0.0, 0.0, float(self.bed_x), float(self.bed_y)
        neg = self.negative_space if self.negative_space is not None else negative
        if not board_travel or neg is None:
            return (x0, y0, x1, y1)
        tx, ty = float(board_travel[0]), float(board_travel[1])
        nx, ny = neg_axes(neg)
        lo, hi = (-tx if nx else 0.0, -ty if ny else 0.0), (0.0 if nx else tx, 0.0 if ny else ty)
        prof = self
        if self.negative_space is None:
            import copy

            prof = copy.copy(self)
            prof.negative_space = neg
        pts = [prof.to_bed(mx, my) for mx in (lo[0], hi[0]) for my in (lo[1], hi[1])]
        bx0, bx1 = min(p[0] for p in pts), max(p[0] for p in pts)
        by0, by1 = min(p[1] for p in pts), max(p[1] for p in pts)
        box = (max(x0, bx0), max(y0, by0), min(x1, bx1), min(y1, by1))
        if box[2] - box[0] < 1.0 or box[3] - box[1] < 1.0:  # misure che non si toccano: meglio il piano del profilo
            return (x0, y0, x1, y1)
        return box

    def board_smaller(self, board_travel):
        """0.21.2: (corsa X, corsa Y) della scheda se il piano del profilo è più grande di più di 1 mm su un asse,
        altrimenti None."""
        if not board_travel:
            return None
        tx, ty = self.travel()
        bx, by = float(board_travel[0]), float(board_travel[1])
        return (bx, by) if tx > bx + 1.0 or ty > by + 1.0 else None

    def checks(self):
        """Lista di (livello, messaggio, correzione_suggerita|None). livello: ok/info/warn."""
        out = []
        if self.laser_mode:
            out.append(("ok", tr("Modalità laser attiva ($32=1): la potenza segue la velocità"), None))
        else:
            out.append(("warn", tr("Modalità laser disattivata: nelle curve e in accelerazione il legno si brucia di più"),
                        (32, "1")))
        if self.s_max == 1000:
            out.append(("ok", tr("Potenza su scala S0–S1000 (1000 livelli)"), None))
        else:
            out.append(("info", tr("Potenza massima S{0:g}: FreeLaserCut scala le percentuali su questo valore", self.s_max), None))
        if self.homing:
            out.append(("ok", tr("Homing attivo ($22=1): l'origine macchina è sempre la stessa"), None))
        else:
            out.append(("info", tr("Homing disattivato: l'origine è dove si trova la testa all'accensione"), None))
        # 0.17.4: prima il confronto era sempre con la targa del Longer B1 (450×440), anche per le altre macchine
        nom = self.nominal_area()
        tx, ty = self.travel()  # le misure della macchina, non quelle del piano ruotato
        if nom and min(abs(tx - nom[0]) + abs(ty - nom[1]),
                       abs(tx - nom[1]) + abs(ty - nom[0])) > 10:
            out.append(("info", tr("Area di lavoro {0:g}×{1:g} mm (il produttore dichiara {2:g}×{3:g})", tx,
                                   ty, nom[0], nom[1]), None))
        else:
            out.append(("ok", tr("Area di lavoro {0:g}×{1:g} mm", tx, ty), None))
        if self.rot():
            out.append(("info", tr("Piano mostrato ruotato di 90°: sullo schermo è largo {0:g} e alto {1:g} mm. Assi, "
                                   "punto zero e file restano quelli della macchina", self.bed_x, self.bed_y), None))
        if not self.soft_limits and self.homing:
            out.append(("info", tr("Soft limits disattivi ($20=0): FreeLaserCut controlla comunque i bordi prima di inviare"), None))
        if self.max_rate_x < 3000 or self.max_rate_y < 3000:
            out.append(("warn", tr("Velocità massima molto bassa: incisioni raster lente"), None))
        if self.board:
            out.append(("ok", tr("Scheda {0}, buffer {1} byte e {2} blocchi: FreeLaserCut usa il buffer pieno per un raster più fluido", self.board, self.rx_buffer, self.planner_blocks), None))
        if self.hard_limits:
            out.append(("info", tr("Finecorsa di sicurezza attivi ($21=1): se la testa li tocca la macchina va in "
                                "allarme e serve l'homing"), None))
        acc = min(self.accel_x, self.accel_y)
        if acc < 1000:
            out.append(("info", tr("Accelerazione {0:g} mm/s²: dolce per il telaio; FreeLaserCut ne tiene conto nella stima dei tempi", acc), None))
        if self.negative_space is None:
            out.append(("info", tr("Fai un homing: FreeLaserCut impara come la scheda conta le coordinate "
                                "e allinea piano, camera e testa"), None))
        else:
            nx, ny = neg_axes(self.negative_space)
            how = (tr("negative (0 = fine corsa)") if nx and ny else tr("positive dall'origine") if not (nx or ny)
                   else tr("X negative, Y positive") if nx else tr("X positive, Y negative"))
            out.append(("ok", tr("Coordinate macchina {0}: riconosciute all'homing", how), None))
        return out

    # ---------------------------------------------------------------- file
    def path(self):
        safe = re.sub(r"[^A-Za-z0-9_-]+", "_", self.name).strip("_") or "profilo"
        return os.path.join(config_dir(), "profiles", f"{safe}.json")

    def file_dict(self):
        """Il profilo come va nel file: l'area è sempre quella della macchina (corse X e Y), anche con il piano
        ruotato."""
        data = asdict(self)
        data["bed_x"], data["bed_y"] = self.travel()
        data["view_rot"] = self.rot()
        return data

    def save(self):
        path = self.path()
        data = self.file_dict()  # prima il testo, poi il file: un errore qui non deve azzerare il profilo salvato
        text = json.dumps(data, indent=2, ensure_ascii=False)
        from . import safe_write  # 0.23.7: e il file senza mai restare a metà (PC che si spegne mentre scrive)

        safe_write.write_text(path, text)
        return path

    @classmethod
    def k40(cls, board="M2"):
        """0.22.6: profilo della K40 (scheda M2 Nano) collegata con il ponte. 300 × 200 mm, casa dietro a sinistra,
        coordinate positive (X verso destra, Y verso il davanti), solo G54."""
        p = cls(name=tr("K40 (scheda M2 Nano)"), model="K40 (M2 Nano)", source=tr("valori di targa"))
        p.bed_x, p.bed_y = 300.0, 200.0
        # 0.23.2: 250 mm/s (la fabbrica dichiara 300–350 per le foto; le linee il ponte le tiene a 240, vedi scrittore)
        p.max_rate_x = p.max_rate_y = 15000.0
        p.no_g55 = True
        p.rx_buffer = 128
        p.origin_corner = "bl"
        p.negative_space = False
        p.invert_x, p.invert_y = False, True
        p.tested_x = p.tested_y = True
        p.k40_board, p.power_knob = str(board or "M2"), True
        p.z_motor = False
        p.af_probe = False
        p.laser_mode = True
        return p

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        # 0.23.12 (riesame, N4): «NaN» o «Infinity» in un numero del profilo (file rovinato o scritto a mano) entrava
        # così com'era: con la potenza massima non numerica il G-code usciva con «Snan». Un profilo così non si carica
        bad = sorted(k for k, v in known.items() if _non_finito(v))
        if bad:
            raise ValueError("numeri non validi: " + ", ".join(bad))
        if "axes_tested" in known and "tested_x" not in known:  # profilo salvato dalla 0.13.0/0.13.1
            if known["axes_tested"]:
                known["tested_x"] = known["tested_y"] = True
            else:
                # quelle versioni salvavano un angolo anche senza sceglierlo (o ricavato da una prova a metà):
                # non lo do per vero, altrimenti il primo homing potrebbe capovolgere gli assi
                known["origin_corner"] = ""
        p = cls(**known)
        k = p.rot()  # nel file l'area è quella della macchina: con il piano ruotato il piano la vede scambiata
        p.view_rot = 0
        p.fix_bed()
        p.set_view_rot(k)
        return p

    def follows_board(self, bx, by):
        """0.23.17 (riesame della F, problema 1). Le corse che la scheda dice adesso ($130, $131) devono entrare nel
        profilo? -> False finché la scheda ripete i valori che la persona ha scartato scegliendo «Usa X × Y»
        (area_board_ignored); un asse che allora non si conosceva prende il primo valore credibile. Se la scheda dice
        un valore diverso (qualcuno ha cambiato $130/$131, o è un'altra scheda) la scelta decade e si torna a seguirla.
        I valori non credibili non contano: nel profilo non entrano comunque."""
        ign = self.area_board_ignored or []
        if len(ign) != 2:
            return True
        try:
            new = [max(0.0, float(ign[0])), max(0.0, float(ign[1]))]
        except (TypeError, ValueError):
            self.area_board_ignored = []
            return True
        from .grbl_codes import travel_ok

        for k, b in enumerate((bx, by)):
            if not travel_ok(b):
                continue
            if new[k] <= 0:
                new[k] = float(b)
            elif abs(new[k] - float(b)) > 0.01:
                self.area_board_ignored = []
                return True
        self.area_board_ignored = new
        return False

    AREA_TOL = 5.0  # mm in più sulla targa che si accettano senza chiedere (tolleranze, misure arrotondate)

    def area_overhang(self):
        """0.23.17: di quanti mm (X, Y) le corse del profilo superano l'area di targa del modello; (0, 0) se non la
        superano, se il modello non è nel catalogo, per la K40 e se la persona ha confermato queste corse con «Tengo la
        mia area». Gli assi si confrontano come sono, mai scambiati: uno scambio potrebbe far passare per buona un'area
        che sull'asse vero è troppo lunga."""
        if getattr(self, "k40_board", ""):
            return (0.0, 0.0)
        nom = self.nominal_area()
        if not nom:
            return (0.0, 0.0)
        tx, ty = (float(v) for v in self.travel())
        kept = self.area_kept or []
        try:
            if len(kept) == 2 and abs(float(kept[0]) - tx) < 0.01 and abs(float(kept[1]) - ty) < 0.01:
                return (0.0, 0.0)
        except (TypeError, ValueError):
            pass
        return (max(0.0, tx - float(nom[0])), max(0.0, ty - float(nom[1])))

    def area_excess(self, tol=None):
        """0.23.17 (Stefano Modena, Falcon A1 Pro 358 × 268 con il profilo a 300 × 300: la calibrazione della camera
        mandava la testa a Y 286, oltre la corsa → finecorsa, allarme 1). Le corse del profilo superano la targa di più
        di `tol` mm su almeno un asse? -> ((corsa X, corsa Y), (targa X, targa Y)) oppure None (vedi area_overhang)."""
        ox, oy = self.area_overhang()
        tol = self.AREA_TOL if tol is None else float(tol)
        if ox <= tol and oy <= tol:
            return None
        nom = self.nominal_area()
        return tuple(float(v) for v in self.travel()), (float(nom[0]), float(nom[1]))

    def board_excess(self, board, tol=None):
        """0.25.0 (Roberto C., Falcon A1 381 × 305 con il profilo di un modello da 400 × 415: la testa batteva sul fondo e
        la scheda si riavviava). Le corse del profilo superano di più di `tol` mm quelle che la scheda dichiara ($130,
        $131; `board` = ctl.board_travel())? -> ((corsa X, corsa Y), ($130, $131)) o None, anche quando la persona ha
        già confermato la sua area per questi stessi valori."""
        if not board or getattr(self, "k40_board", "") or getattr(self, "galvo", False):
            return None
        tol = self.AREA_TOL if tol is None else float(tol)
        tx, ty = (float(v) for v in self.travel())
        bx, by = float(board[0]), float(board[1])
        if tx <= bx + tol and ty <= by + tol:
            return None
        kept = self.area_kept_board or []
        try:
            if len(kept) == 4 and all(abs(float(a) - b) < 0.01 for a, b in zip(kept, (tx, ty, bx, by))):
                return None
        except (TypeError, ValueError):
            pass
        return (tx, ty), (bx, by)

    def board_limit(self, ctl):
        """La corsa della scheda oltre la quale non si va: quella dei limiti software accesi, oppure (0.25.0) quella
        dichiarata, se il profilo la supera e la persona non ha confermato la sua area. None = nessuna."""
        if not getattr(ctl, "connected", False):
            return None
        get = getattr(ctl, "soft_limits", None)
        lim = get() if callable(get) else None
        if lim:
            return lim
        get = getattr(ctl, "board_travel", None)
        ex = self.board_excess(get()) if callable(get) else None
        return ex[1] if ex else None

    def nominal_area(self):
        """Area dichiarata dal produttore per il modello del profilo (mm), o None se il modello non è nel catalogo."""
        if self.model == "Longer B1 40W":
            return 450.0, 440.0
        try:
            from . import machines
        except ImportError:
            return None
        for n, _v, bx, by, *_ in machines.CATALOG:
            if n == self.model:
                return tuple(float(v) for v in machines.AREA_NOTE.get(n, (bx, by)))
        return None

    def fix_bed(self):
        """0.17.4: un profilo salvato con un'area non credibile (visto 365 × 32764 mm, dalla lettura della scheda delle
        versioni precedenti) torna all'area del modello, o a 400 mm per il laser generico; l'asse buono resta.
        Ritorna l'area di prima se l'ha cambiata (anche in self.bed_fixed), altrimenti None."""
        from .grbl_codes import travel_ok

        self.bed_fixed = None
        if travel_ok(self.bed_x) and travel_ok(self.bed_y):
            return None
        if self.rot() % 2:  # 0.19.3: i valori di riserva sono corse della macchina; qui si lavora non ruotati
            k = self.rot()
            self.bed_x, self.bed_y = self.bed_y, self.bed_x
            self.view_rot = 0
            old = self.fix_bed()
            self.view_rot = k
            self.bed_x, self.bed_y = self.bed_y, self.bed_x
            return old
        old = (self.bed_x, self.bed_y)
        if self.model == "Longer B1 40W":
            nx, ny = 450.0, 440.0
        else:
            from . import machines

            pre = machines.preset_profile(self.model) if self.model in machines.catalog_names() else None
            nx, ny = (pre.bed_x, pre.bed_y) if pre is not None else (400.0, 400.0)
        if not travel_ok(self.bed_x):
            self.bed_x = nx
        if not travel_ok(self.bed_y):
            self.bed_y = ny
        self.bed_fixed = old
        return old

    @classmethod
    def load_default(cls):
        p = cls()
        if os.path.exists(p.path()):
            try:
                return cls.load(p.path())
            except (OSError, ValueError, TypeError):
                pass
        return p
