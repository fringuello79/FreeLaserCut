# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Simulatore GRBL 1.1 che si comporta come un Longer B1 40W.

Serve per provare FreeLaserCut senza macchina e per i test automatici.
Come la scheda vera: i comandi realtime (?, !, ~, Ctrl-X, jog-cancel) sono
gestiti subito; le righe vanno in coda, i movimenti in un planner da 15
blocchi eseguito in parallelo, e l'"ok" arriva quando il blocco entra nel planner.
"""
import collections
import math
import os
import random
import re
import threading
import time

_WORD = re.compile(r"([A-Z])\s*(-?\d*\.?\d+)")
PLANNER_SIZE = 15
_G_OK = {0, 1, 2, 3, 4, 10, 17, 18, 19, 20, 21, 28, 30, 38.2, 38.3, 38.4, 38.5, 40, 43.1, 49, 53, 54, 55, 56,
         57, 58, 59, 61, 80, 90, 91, 91.1, 92, 92.1, 93, 94}


class SimSerial:
    preset = None  # prove (0.18.17): funzione chiamata su ogni simulatore nuovo (la scheda Wi-Fi finta che si riavvia)
    # 0.21.1 (prove del joystick): i jog vanno nella coda dei movimenti come sulle schede vere (GRBL 1.1 risponde «ok»
    # appena il jog entra in coda, non quando è finito; 0x85 ferma e svuota la coda dei jog). False = come prima: un jog
    # alla volta, l'«ok» subito e la riga dopo aspetta la fine del movimento.
    jog_planner = False
    # 0.25.0 (rapporto E8E3): GRBL 1.1 accetta 0x85 in Jog e lo esegue dopo; un secondo 0x85 arrivato mentre la testa frena
    # si esegue a movimento finito e la scheda resta sospesa: stato Idle, righe non più lette fino al reset o a «~»
    jog_block = False
    jog_brake_s = 0.15  # quanto dura la frenata quando jog_block è acceso

    def __init__(self, *args, speedup=1.0, negative=None, glitch=None, travel=None, **kwargs):
        self.is_open = True
        self.wifi = None  # 0.18.17: scheda con il Wi-Fi finta (vedi wifi_board); None = il simulatore di sempre
        self._broken = False
        self.speedup = speedup
        # GRBL classico: dopo l'homing le coordinate macchina sono negative (0 = fondo corsa)
        self.negative = os.environ.get("FLC_SIM_NEGATIVE") == "1" if negative is None else negative
        self.greeting = "Grbl 1.1h ['$' for help]"  # 0.25.0: altre schede salutano diversamente
        self.no_home = False  # 0.25.0: homing rifiutato con error:5 anche se $$ non lo dice (FluidNC senza finecorsa)
        self.crash_on_reset, self.crash_delay = False, 0.5  # 0.25.0: errore interno al reset con movimenti in coda
        self.reset_alarm = os.environ.get("FLC_SIM_RESET_ALARM") == "1"  # 0.23.16: allarme 3 al reset in movimento
        # schede ESP32: report di stato infilati a metà riga
        self.glitch = os.environ.get("FLC_SIM_GLITCH") == "1" if glitch is None else glitch
        self._rng = random.Random(5)
        self._out = bytearray()
        self._cv = threading.Condition()
        self._line = bytearray()
        self._rx = collections.deque()
        self._rx_cv = threading.Condition()
        self._planner = collections.deque()
        self.planner_size = PLANNER_SIZE  # 0.21.1: posti nella coda dei movimenti (15 Longer, 63 MKS, 127 Falcon A1)
        self._pl_cv = threading.Condition()
        self._cancel = threading.Event()
        self.jog_cancels = []  # 0.25.0: ogni 0x85 arrivato, con lo stato in quel momento
        self._braking = self._late_cancel = self.blocked = False
        self._generation = 0
        self.pos = [0.0, 0.0, 0.0]
        self.cs_offsets = {n: [0.0, 0.0, 0.0] for n in range(1, 7)}  # G54..G59
        self.active_cs = 1
        self.g92 = [0.0, 0.0, 0.0]
        self.check_mode = False
        # varianti di firmware per le prove: scheda senza G55, risposte perse in verifica, $I diverso
        self.no_g55 = False
        self.g55_stalls = False  # in verifica: error:2 su G55 e poi silenzio (OMTech K40); "mute" (0.19.2): solo
        #                          silenzio, e l'error:2 arriva al «$C» di uscita, come nel rapporto del 12/11/2026
        self.g55_job = None  # 0.19.2, nel lavoro: "error" = error:2 su G55; "mute" = da G55 in poi nessuna risposta
        # 0.22.6 (rapporto FLC-20261123-1214-08D5, Ortur con GrblHAL): uscendo dalla verifica la scheda risponde subito
        # [MSG:5:Disabled] e «ok», poi si riavvia: per questi secondi non risponde a niente (né «?» né righe, che vanno
        # perse) e alla fine manda il suo saluto. La posizione resta. 0 = come GRBL classico (reset e saluto subito)
        self.check_exit_reboot_s = 0.0
        self._mute_until = 0.0
        self._g55_job_mute = False
        self._g55_mute = False
        self.drop_check_after = None  # in verifica, dopo N righe le risposte smettono di arrivare
        self._check_lines = 0
        self.lose_ok_at = set()  # 0.18.4: numeri (da 1) degli «ok» che non partono; _oks li conta tutti
        self.rx_cap = None  # 0.23.15: byte veri del buffer di ricezione (None = senza limite): oltre, i byte si perdono
        self._rx_bytes = 0
        self._oks = 0
        self.info_text = None
        self._cpos = None  # verifica: posizione "letta" dal parser (la testa non si muove)
        self._critical = False  # allarme critico (limiti): la scheda ignora tutto finché non arriva un reset
        self.state = "Idle"
        self.feed = 0.0
        self.power = 0.0
        self.absolute = True
        self.laser = False
        self.s_word = 0.0
        self.laser_m = 5  # 0.23.12: ultimo M3/M4/M5 capito dal parser (per `standing`)
        self.reset_reply_delay = 0.0  # 0.23.12 (prove di N1): secondi fra il Ctrl+X e il saluto «Grbl …»
        self.f_word = 1000.0
        self.burn_marks = []  # punti (mm) dove il laser ha segnato il materiale
        # 0.23.12 (Jens, Ortur R2): motori che si spengono da fermi. Con $1 sotto 255, se la testa resta ferma più del
        # ritardo $1 dentro idle_slip_zone (x0, y0, x1, y1 in coordinate della scheda; None = ovunque), al movimento
        # dopo la testa vera è spostata di idle_slip (dx, dy) mm e la scheda non lo sa: i segni finiscono spostati.
        # L'homing rimette a zero lo spostamento. Di serie spento.
        self.refuse_settings = set()  # numeri di «$n=» che la scheda rifiuta (error:3)
        self.setting_writes = []  # (numero, valore, accettata) nell'ordine in cui sono arrivate
        # 0.23.19 («Calibra gli assi», prove). Tutto spento di serie: il simulatore fa esattamente come prima.
        # mech = [passi veri per mm di X, di Y]: la meccanica vera. La testa va davvero a posizione × $100 / passi veri
        # (+ lo spostamento lasciato da una scrittura in modo «hal»): i segni (burn_marks) sono dove va davvero.
        # steps_mode, quando si scrive $100/$101: "classico" = GRBL 1.1 tiene il contatore dei passi (la posizione in
        # mm cambia da sola, system.c:297-304); "hal" = grblHAL riscala il contatore (i mm restano, la testa no:
        # settings.c:1520-1530); None = come prima (niente). steps_write: "ok" | "errore12" (error:12) | "ignora" (ok ma
        # il valore non cambia) | "muta" (nessuna risposta)
        self.mech = None
        self.steps_mode = None
        self.steps_write = "ok"
        self._phys_off = [0.0, 0.0]
        self.idle_slip = None
        self.idle_slip_zone = None
        self.slip_xy = [0.0, 0.0]
        self.slips = 0
        # 1.0 (E18 PRO, prove): passi persi negli spostamenti veloci. passi_persi = (mm/min oltre cui succede, mm persi in
        # X e in Y ogni 100 mm verso il positivo, idem verso il negativo). finecorsa_veri = (x0, y0, x1, y1) in
        # coordinate della scheda: se la testa VERA ci arriva, allarme 1. Di serie spenti
        self.passi_persi = None
        self.finecorsa_veri = None
        self.velocita_viste = []  # mm/min di ogni spostamento, se passi_persi o finecorsa_veri sono accesi
        self._idle_since = None
        self.motion = 0
        # 0.17.12, autofocus: superficie del materiale (Z macchina) e dove è collegata la sonda.
        # None = nessuna sonda: il report dice sempre Pn:P, come il B1 vero (ingresso sonda non collegato).
        self.surface_z = None
        self.probe_wiring = "probe"  # "probe" (ingresso Probe) | "zlimit" (finecorsa Z, come IO34 sulla DLC32)
        self.probe_supported = True  # False: firmware senza G38.2 (error:20)
        # 0.18.1: sonda «normalmente chiusa» (segnale attivo a riposo, come quella di Giuseppe): con $6=0 la scheda
        # la vede sempre toccata e serve $6=1. Il report e G38.2 usano il segnale dopo l'inversione di $6.
        self.probe_nc = False
        # parametri letti dal Longer B1 40W vero (report del 29/10/2026)
        self.settings = {
            0: "10",
            1: "25",
            2: "0",
            3: "2",
            4: "0",
            5: "1",
            6: "0",
            10: "1",
            11: "0.010",
            12: "0.002",
            13: "0",
            20: "1",
            21: "1",
            22: "1",
            23: "3",
            24: "250.000",
            25: "2000.000",
            26: "250.000",
            27: "1.000",
            28: "1000.000",
            30: "1000.000",
            31: "0.000",
            32: "1",
            37: "1",
            39: "1",
            40: "200",
            41: "40",
            42: "1700",
            43: "5",
            44: "1",
            45: "1",
            46: "1",
            47: "1",
            48: "1",
            49: "1",
            50: "0",
            51: "MKS_DLC",
            52: "12345678",
            53: "RAY5-TEST",
            54: "88888888",
            100: "80.000",
            101: "80.000",
            102: "250.000",
            103: "100.000",
            104: "100.000",
            105: "100.000",
            110: "36000.000",
            111: "36000.000",
            112: "1000.000",
            113: "1000.000",
            114: "1000.000",
            115: "1000.000",
            120: "500.000",
            121: "500.000",
            122: "10.000",
            123: "200.000",
            124: "200.000",
            125: "200.000",
            130: "450.000",
            131: "440.000",
            132: "200.000",
            133: "300.000",
            134: "300.000",
            135: "300.000",
        }
        try:  # 0.21.2: la corsa del profilo attivo, così il simulatore non rifiuta il bordo di un piano più grande
            tx, ty = (float(v) for v in travel) if travel else (0.0, 0.0)
        except (TypeError, ValueError):
            tx = ty = 0.0
        if 10.0 <= tx <= 5000.0 and 10.0 <= ty <= 5000.0:
            self.settings[130], self.settings[131] = f"{tx:.3f}", f"{ty:.3f}"
        threading.Thread(target=self._processor, daemon=True).start()
        threading.Thread(target=self._executor, daemon=True).start()
        self._emit("\r\nGrbl 1.1h ['$' for help]\r\n")
        if SimSerial.preset is not None:
            SimSerial.preset(self)

    # ---- interfaccia stile pyserial ------------------------------------
    def write(self, data):
        for b in data:
            if b == ord("?"):
                if time.monotonic() < self._mute_until:
                    continue  # 0.22.6: si sta riavviando
                self._status()
            elif b == 0x18:
                self._reset()
            elif b == 0x85:
                self.jog_cancels.append((time.monotonic(), self.state))
                if self.state == "Jog":
                    if self.jog_block and self._braking:
                        self._late_cancel = True
                    if self.jog_planner:  # 0.21.1: come GRBL, l'arresto del jog svuota anche la coda dei jog
                        with self._pl_cv:
                            keep = [blk for blk in self._planner if len(blk) < 5]
                            self._planner.clear()
                            self._planner.extend(keep)
                            self._pl_cv.notify_all()
                    self._cancel.set()
            elif b == ord("!"):
                if self.state in ("Run", "Jog", "Idle") and (self._planner or self.state != "Idle"):
                    self.state = "Hold"
            elif b == ord("~"):
                self.blocked = False
                if self.state == "Hold":
                    self.state = "Run" if self._planner else "Idle"
            elif b in (0xA0, 0xA1):  # 0.23.0: aria subito (M8 / M7), come GRBL 1.1: a macchina ferma, in lavoro, in pausa
                if self.state in ("Idle", "Run", "Hold"):
                    self._coolant_set(self._coolant() ^ {"F" if b == 0xA0 else "M"})
            elif b >= 0x80:
                self._override(b)
            elif b in (10, 13):
                if self._line:
                    line = self._line.decode(errors="replace").strip()
                    self._line.clear()
                    with self._rx_cv:
                        self._rx.append(line)
                        self._rx_bytes += len(line) + 1
                        self._rx_cv.notify()
            else:
                if self.rx_cap is not None and self._rx_bytes + len(self._line) >= self.rx_cap:
                    continue  # 0.23.15: buffer di ricezione pieno, il byte va perso (come su una scheda vera)
                self._line.append(b)
        return len(data)

    def _coolant(self):
        return set(getattr(self, "coolant", set()))

    def _coolant_set(self, acc):
        """0.23.0: aria accesa (F = M8, M = M7). Come GRBL: dopo un cambio il report dice Ov e A:."""
        self.coolant = set(acc)
        if not hasattr(self, "ov"):
            self.ov = [100, 100, 100]

    def _override(self, b):
        """Override realtime GRBL: 0x90-0x94 velocità, 0x99-0x9D potenza."""
        if not hasattr(self, "ov"):
            self.ov = [100, 100, 100]
        f, s = self.ov[0], self.ov[2]
        f = {0x90: 100, 0x91: f + 10, 0x92: f - 10, 0x93: f + 1, 0x94: f - 1}.get(b, f)
        s = {0x99: 100, 0x9A: s + 10, 0x9B: s - 10, 0x9C: s + 1, 0x9D: s - 1}.get(b, s)
        self.ov = [max(10, min(200, f)), 100, max(10, min(200, s))]

    def readline(self):
        if self._broken:  # 0.18.17: la porta è caduta (riavvio della scheda Wi-Fi finta)
            raise OSError("porta caduta al riavvio della scheda")
        with self._cv:
            if b"\n" not in self._out:
                self._cv.wait(timeout=0.1)
            i = self._out.find(b"\n")
            if i < 0:
                return b""
            line = bytes(self._out[: i + 1])
            del self._out[: i + 1]
            return line

    def reset_input_buffer(self):
        with self._cv:
            self._out.clear()

    def flush(self):
        pass

    def close(self):
        self.is_open = False
        self._cancel.set()
        with self._rx_cv:
            self._rx_cv.notify_all()
        with self._pl_cv:
            self._pl_cv.notify_all()

    # ---- uscita ---------------------------------------------------------
    def _emit(self, text):
        if self.glitch and not text.startswith("<") and len(text.strip()) >= 2 and self._rng.random() < 0.3:
            cut = self._rng.randint(1, len(text.rstrip()) - 1)
            text = text[:cut] + self._status_text() + text[cut:]
        with self._cv:
            self._out += text.encode()
            self._cv.notify_all()

    @property
    def wco(self):
        off = self.cs_offsets[self.active_cs]
        return [off[i] + self.g92[i] for i in range(3)]

    def bed_size(self):
        return float(self.settings[130]), float(self.settings[131])

    def to_bed(self, x, y):
        bx, by = self.bed_size()
        nx, ny = self._neg()
        return x + (bx if nx else 0.0), y + (by if ny else 0.0)

    def _neg(self):
        """0.25.0: (X negativa?, Y negativa?). `negative` True/False vale per tutti e due; "x"/"y" = solo quell'asse,
        come una scheda grblHAL con lo zero dove finisce l'homing."""
        if self.negative in ("x", "y"):
            return self.negative == "x", self.negative == "y"
        return bool(self.negative), bool(self.negative)

    def _ok(self):
        self._oks += 1
        if self._oks in self.lose_ok_at:
            return  # 0.18.4: risposta persa, come nel registro di un Creality Falcon A1 (ESP32-S3, USB nativo)
        self._emit("ok\r\n")

    def _status_text(self):
        # stesso formato del B1 vero: MPos e WPos, niente WCO
        x, y, z = self.pos
        wx, wy, wz = self.wco
        return (f"<{self.state}|MPos:{x:.3f},{y:.3f},{z:.3f}|WPos:{x - wx:.3f},{y - wy:.3f},{z - wz:.3f}"
                f"|FS:{self.feed:.0f},{self.power:.0f}{self._pins()}"
                + (f"|Ov:{self.ov[0]},{self.ov[1]},{self.ov[2]}" if hasattr(self, "ov") else "")
                + (f"|A:{''.join(sorted(self._coolant()))}" if self._coolant() and hasattr(self, "ov") else "") + ">")

    def _touching(self):
        return self.surface_z is not None and self.pos[2] <= self.surface_z + 1e-6

    def _probe_invert(self):
        try:
            return int(float(self.settings.get(6, 0))) == 1
        except (TypeError, ValueError):
            return False

    def _probe_seen(self):
        """L'ingresso «Probe» come lo legge GRBL (dopo $6). Senza sonda (surface_z None) l'ingresso libero risulta
        attivo, come sul B1 vero: con $6=0 il report dice sempre Pn:P."""
        if self.surface_z is None:
            active = True
        elif self.probe_wiring != "probe":
            return False
        else:
            active = self._touching() != bool(self.probe_nc)
        return active != self._probe_invert()

    def _pins(self):
        pins = "P" if self._probe_seen() else ""
        if self.surface_z is not None and self.probe_wiring == "zlimit" and self._touching():
            pins += "Z"
        return f"|Pn:{pins}" if pins else ""

    def _probe(self, up, gen):
        """G38.2 (solo Z, come serve all'autofocus): scende fino al tocco, oppure ALARM:5 a fine corsa."""
        words = dict(_WORD.findall(up.replace("G38.2", "")))
        if "Z" not in words:
            return self._emit("error:26\r\n")
        if "F" in words:
            self.f_word = float(words["F"])
        self._wait_idle(gen)
        z0 = self.pos[2]
        dz = float(words["Z"])
        target = z0 + dz if not self.absolute else float(words["Z"]) + self.wco[2]
        if self.probe_wiring == "probe" and self._probe_seen():
            # già «toccata» prima di partire: sonda appoggiata, ingresso libero o segnale al contrario ($6)
            self.state = "Alarm"
            return self._emit("ALARM:4\r\n")
        hit = None
        if self.surface_z is not None and target < z0 and target <= self.surface_z <= z0:
            hit = self.surface_z
        if hit is not None and self.probe_wiring == "zlimit":
            # sonda sul finecorsa Z: G38.2 non la vede; con i limiti hardware ($21=1) il tocco ferma tutto
            self.pos[2] = hit
            if float(self.settings.get(21, 0)) >= 1:
                self.state = "Alarm"
                self._critical = True
                self._emit("ALARM:1\r\n[MSG:Reset to continue]\r\n")
                return
            hit = None
        if hit is None:
            self.pos[2] = target
            self.state = "Alarm"
            self._emit("ALARM:5\r\n")
            return
        self.pos[2] = hit
        x, y, z = self.pos
        self._emit(f"[PRB:{x:.3f},{y:.3f},{z:.3f}:1]\r\n")
        return self._ok()

    def _status(self):
        with self._cv:
            self._out += (self._status_text() + "\r\n").encode()
            self._cv.notify_all()

    def _reset(self):
        self._generation += 1
        self._late_cancel = self.blocked = False
        if getattr(self, "coolant", None):  # 0.23.0: come GRBL, il reset spegne l'aria
            self._coolant_set(set())
        self._cancel.set()
        with self._rx_cv:
            self._rx.clear()
        with self._pl_cv:
            self._planner.clear()
            self._pl_cv.notify_all()
        # come GRBL: il reset esce dal check mode; un allarme resta finché non si sblocca o si fa l'homing
        alarm = self.state == "Alarm"
        # 0.23.16 (riesame): GRBL 1.1 (motion_control.c, mc_reset) dà l'allarme 3 se il reset arriva con la macchina in
        # movimento, in pausa o in homing. Qui solo se chiesto (reset_alarm o FLC_SIM_RESET_ALARM=1): le prove vecchie
        # fanno Stop a metà lavoro e ripartono senza sbloccare
        crash = self.crash_on_reset and self.state in ("Run", "Hold")
        lost = bool(self.reset_alarm) and self.state in ("Run", "Jog", "Hold", "Home")
        alarm = alarm or lost
        self._critical = False
        self.check_mode = False
        self._g55_mute = False
        self._g55_job_mute = False
        self._cpos = None
        self.absolute = True  # come GRBL: dopo il reset il parser torna in G90
        self.state = "Alarm" if alarm else "Idle"
        self.feed = 0
        self.power = 0
        self.laser = False
        self.laser_m = 5

        def saluto():
            if lost:
                self._emit("ALARM:3\r\n")
            self._emit("\r\n" + self.greeting + "\r\n")
            if crash:  # Acmer S2 PRO (rapporto 625F): dopo mezzo secondo l'errore, poi la scheda riparte da 0,0
                threading.Timer(self.crash_delay, lambda: self.is_open and self._panic()).start()
            if alarm:
                self._emit("[MSG:'$H'|'$X' to unlock]\r\n")

        if self.reset_reply_delay > 0:  # 0.23.12 (prove di N1): la scheda è già ripartita, il saluto arriva dopo
            threading.Timer(self.reset_reply_delay, lambda: self.is_open and saluto()).start()
        else:
            saluto()

    @property
    def standing(self):
        """0.23.12: la potenza che una scheda vera terrebbe a TESTA FERMA con lo stato del parser di adesso. Con M3
        (potenza costante) il laser resta acceso al valore S anche senza movimento; con M4 e M5 è spento (fonte:
        documentazione di Grbl 1.1, «Laser Mode»). `power` resta la potenza durante i movimenti."""
        return float(self.s_word) if (self.laser and self.laser_m == 3 and not self.check_mode) else 0.0

    def _panic(self):
        """0.25.0: la scheda va in errore e riparte (testi veri del rapporto 625F, senza l'elenco dei registri)."""
        self._emit("Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\r\n")
        self._emit("Rebooting...\r\n")
        self.pos = [0.0, 0.0, 0.0]
        self.state = "Alarm"
        time.sleep(self.crash_delay)
        self.reboot(self.greeting)

    def reboot(self, banner="Grbl 1.1f ['$' for help]"):
        """0.21.2: la scheda si riavvia da sola (calo di tensione, cavo, watchdog): movimento perso, coordinate da capo
        (GRBL riparte da 0,0 finché non si fa l'homing), il banner arriva senza che nessuno abbia chiesto un reset."""
        self._generation += 1
        self._cancel.set()
        with self._rx_cv:
            self._rx.clear()
        with self._pl_cv:
            self._planner.clear()
            self._pl_cv.notify_all()
        self.pos = [0.0, 0.0, 0.0]
        self.check_mode = False
        self.absolute = True
        self.state = "Idle"
        self.feed = self.power = 0
        self.laser = False
        self._emit("\r\n" + banner + "\r\n[MSG:Using cpu_map...esp32-s3]\r\n")

    def _limits(self):
        bx, by = self.bed_size()
        nx, ny = self._neg()
        lo = (-bx if nx else 0.0, -by if ny else 0.0)
        hi = (0.0 if nx else bx, 0.0 if ny else by)
        return lo, hi

    def _outside(self, p):
        lo, hi = self._limits()
        return not (lo[0] - 0.001 <= p[0] <= hi[0] + 0.001 and lo[1] - 0.001 <= p[1] <= hi[1] + 0.001)

    def _soft_limit_alarm(self):
        """Limiti software ($20=1) superati: allarme 2 critico, come GRBL anche in modalità verifica."""
        self.check_mode = False
        self._cpos = None
        self.state = "Alarm"
        self._critical = True
        self._emit("ALARM:2\r\n")
        self._emit("[MSG:Reset to continue]\r\n")

    # ---- thread ---------------------------------------------------------
    def _processor(self):
        while self.is_open:
            with self._rx_cv:
                while (not self._rx or self.blocked) and self.is_open:
                    self._rx_cv.wait(timeout=0.2 if not self.blocked else 0.02)
                if not self.is_open:
                    return
                line = self._rx.popleft()
                self._rx_bytes = max(0, self._rx_bytes - len(line) - 1)
            gen = self._generation
            try:
                self._process(line, gen)
            except Exception:  # noqa: BLE001
                self._emit("error:2\r\n")

    def _executor(self):
        while self.is_open:
            with self._pl_cv:
                while not self._planner and self.is_open:
                    self._pl_cv.wait(timeout=0.2)
                if not self.is_open:
                    return
                block = self._planner[0]
            target, feed, power, gen = block[:4]
            is_jog = len(block) >= 5
            if gen == self._generation:
                if self.state not in ("Hold",):
                    self.state = "Jog" if is_jog else "Run"
                self.power = power
                self._move_to(target, feed, gen)
            with self._pl_cv:
                if self._planner and self._planner[0] is block:
                    self._planner.popleft()
                self._pl_cv.notify_all()
                if not self._planner:
                    self._idle_since = time.monotonic()  # 0.23.12: da qui la testa è ferma (vedi idle_slip)
                if not self._planner and self.state in ("Run", "Jog"):
                    self.state = "Idle"
                    self.power = 0
                    self.feed = 0

    def _motors_let_go(self):
        """0.23.12: la testa è rimasta ferma con i motori spenti? Se sì, si è spostata (vedi idle_slip)."""
        t0, self._idle_since = self._idle_since, None
        slip, zone = self.idle_slip, self.idle_slip_zone
        if not slip or t0 is None:
            return
        try:
            delay = float(self.settings.get(1, 255))
        except (TypeError, ValueError):
            return
        if delay >= 255 or time.monotonic() - t0 < delay / 1000.0:
            return
        x, y = self.pos[0], self.pos[1]
        if zone and not (zone[0] <= x <= zone[2] and zone[1] <= y <= zone[3]):
            return
        self.slip_xy = [self.slip_xy[0] + slip[0], self.slip_xy[1] + slip[1]]
        self.slips += 1

    def _move_to(self, target, feed, gen):
        self._cancel.clear()
        self._motors_let_go()
        start = list(self.pos)
        dist = math.dist(start[:2], target[:2])
        rate = max(feed, 1.0) / 60.0 * self.speedup  # mm/s
        if (self.passi_persi is not None or self.finecorsa_veri is not None) and self.state != "Home":
            target = self._meccanica(start, target, feed)
            dist = math.dist(start[:2], target[:2])
        duration = min(dist / rate, 6.0) if dist > 0 else 0
        steps = max(int(duration / 0.01), 1)
        self.feed = feed
        marking = self.power >= 0.1 * float(self.settings[30])  # sotto il 10% non segna il cartone
        if marking:
            sub = max(int(dist / 0.3), 1)  # traccia fitta per l'incisione simulata
            for i in range(sub + 1):
                t = i / sub
                px = start[0] + (target[0] - start[0]) * t
                py = start[1] + (target[1] - start[1]) * t
                if self.mech is not None:  # 0.23.19: dove va davvero la testa con quei passi
                    px, py = self.fisica(px, py)
                self.burn_marks.append((px + self.slip_xy[0], py + self.slip_xy[1]))
        for i in range(1, steps + 1):
            if self._cancel.is_set() or gen != self._generation:
                if self.jog_block and gen == self._generation and self.state == "Jog":
                    self._braking = True
                    time.sleep(self.jog_brake_s)
                    self._braking = False
                    if self._late_cancel:
                        self._late_cancel, self.blocked = False, True
                break
            while self.state == "Hold" and gen == self._generation and self.is_open:
                time.sleep(0.02)
            t = i / steps
            self.pos = [start[k] + (target[k] - start[k]) * t for k in range(3)]
            if duration:
                time.sleep(duration / steps)
        if self._tocca:
            self._finecorsa_toccato()
            return
        if not self._planner:  # 0.23.12: movimento diretto (jog) finito: da qui la testa è ferma (vedi idle_slip)
            self._idle_since = time.monotonic()

    def _meccanica(self, da, a, feed):
        """1.0: passi persi e finecorsa veri (vedi __init__). -> dove arriva il conto della scheda."""
        self.velocita_viste.append((float(feed), math.dist(da[:2], a[:2])))
        a = list(a)
        for k in (0, 1):
            d = a[k] - da[k]
            if self.passi_persi is not None and feed > self.passi_persi[0]:
                piu, meno = self.passi_persi[1][k], self.passi_persi[2][k]
                self.slip_xy[k] -= d / 100.0 * (piu if d > 0 else meno)
        if self.finecorsa_veri is not None:
            f = self.finecorsa_veri
            t = 1.0
            for k in (0, 1):
                v0, v1 = da[k] + self.slip_xy[k], a[k] + self.slip_xy[k]
                if v1 < f[k] - 1e-6:
                    t = min(t, 0.0 if v0 <= f[k] else (v0 - f[k]) / (v0 - v1))
                elif v1 > f[k + 2] + 1e-6:
                    t = min(t, 0.0 if v0 >= f[k + 2] else (f[k + 2] - v0) / (v1 - v0))
            if t < 1.0:
                a = [da[k] + (a[k] - da[k]) * t for k in range(3)]
                self._tocca = True
        return a

    def _finecorsa_toccato(self):
        """Allarme 1 come GRBL: tutto fermo, coda buttata, posizione della scheda dov'era arrivata."""
        self._tocca = False
        self.state, self.power, self.feed = "Alarm", 0, 0
        self._critical = True
        with self._pl_cv:
            self._planner.clear()
            self._pl_cv.notify_all()
        self._emit("ALARM:1\r\n")
        self._emit("[MSG:Reset to continue]\r\n")

    _tocca = False

    def fisica(self, x, y):
        """0.23.19: posizione vera della testa (mm veri) per una posizione della scheda, con la meccanica `mech`."""
        if self.mech is None:
            return x, y
        sx, sy = float(self.settings[100]), float(self.settings[101])
        return (x * sx / float(self.mech[0]) + self._phys_off[0], y * sy / float(self.mech[1]) + self._phys_off[1])

    def _scrivi_passi(self, n, v):
        """0.23.19: scrittura di $100/$101 con steps_mode (vedi __init__). -> True se il valore è stato preso."""
        k = n - 100
        try:
            nuovo, vecchio = float(v), float(self.settings[n])
        except (TypeError, ValueError):
            return False
        if nuovo <= 0:
            return False
        if self.steps_mode == "classico":  # il contatore dei passi resta: la posizione in mm cambia
            self.pos[k] = self.pos[k] * vecchio / nuovo
        elif self.steps_mode == "hal" and self.mech is not None:  # i mm restano: la testa vera non si è mossa
            vero = float(self.mech[k])
            fis = self.pos[k] * vecchio / vero + self._phys_off[k]
            self._phys_off[k] = fis - self.pos[k] * nuovo / vero
        self.settings[n] = v
        return True

    def _wait_idle(self, gen):
        while self._planner and gen == self._generation and self.is_open:
            time.sleep(0.01)

    # ---- interprete -------------------------------------------------------
    # ---- 0.18.17: scheda con il Wi-Fi (ESP32) finta, per le prove di «Collegamento Wi-Fi del laser» ------------------
    WIFI_INFO = {
        "lgt": "[LGT V1.2.3]\r\n[VER:1.1.2023080801:]\r\n[OPT:VPH,63,256]\r\n[MSG:FW:LGT V1.2.3|MB:LS_ESP32-SIM]\r\n",
        "mks": "[VER:1.1.2022100101:MKS DLC32]\r\n[OPT:VPH,63,256]\r\n[MSG:Using machine:MKS DLC32]\r\n",
        "grbl_esp32": "[VER:1.3a.20210424:Grbl_ESP32]\r\n[OPT:PHS,15,128]\r\n[MSG:Using machine:ESP32 board]\r\n",
        "fluidnc": "[VER:3.7 FluidNC v3.7.8:]\r\n[OPT:PH,15,128]\r\n",
        "numeric": "[VER:1.1h.20190825:]\r\n[OPT:V,15,128]\r\n[MSG:WiFi board]\r\n",
        # 0.23.19: come il Mecpow X5 del rapporto FLC-20261220-1539-AFAA (MKS DLC32 V4.00: niente «[ESP100]», rete in $53/$54)
        "mks4": "[V4.00(8M.H35.20231018)]\r\n[VER:1.1h.2023101801:]\r\n[OPT:VMPH,63,256]\r\n"
                "[MSG:Using machine:MKS DLC32]\r\n",
        "locked": "[VER:1.1f.20230414:]\r\n[OPT:VL,15,254]\r\n[MSG:FW:TOUCH V2|MB:ESP32-S3]\r\n",
        "none": "[VER:1.1h.20190830:]\r\n[OPT:V,15,128]\r\n",
        # 0.19.1: come il Mecpow vero del rapporto FLC-20261112-2153 (interruttore «$wifi», niente $50…$54)
        "thmg": "[PRODUCER:THMG LS WIFI V1.1]\r\n[V1.0.10(8M.H35.20260130)]\r\n[VER:1.1h.20260130:]\r\n"
                "[OPT:VPH,63,512]\r\n[MSG:Using machine:THMG LS WIFI V1.1]\r\n",
        # 0.23.6: come la Longer Ray5 Mini vera del rapporto FLC-20261128-1845-0A95 (due reti insieme, niente $50…$54)
        "ray5": "[VER:1.3a.20211103:]\r\n[OPT:HSW,63,2048]\r\n[Board:LGT Laser RAY5 MINI V1.1]\r\n[Machine:RAY5mini]\r\n"
                "[Software:v0.4.1]\r\n[Working Size:XSIZE=130.000:YSIZE=140.000]\r\n",
    }

    def wifi_board(self, kind="lgt", **kw):
        """Da qui il simulatore si comporta come una scheda con il Wi-Fi. kind:
        "lgt" Longer («[ESP110]», «[ESP111]», rete in $53/$54; «[ESP100]» non esiste, come sul B1 vero),
        "mks" Makerbase («[ESP100]», «[ESP101]»), "grbl_esp32" e "fluidnc" («$Sta/SSID=»…),
        "numeric" (solo $50…$54), "locked" (ESP32 che rifiuta tutti i comandi), "none" (8 bit, senza Wi-Fi),
        "thmg" Mecpow (0.19.1): accetta «[ESP100]», «[ESP101]», «[ESP110]STA» ma al riavvio decide «$wifi» (0 = rete
        propria, 1 = rete di casa); in rete non scrive «Connected with…» ma «TELNET Started 8080»; con crash=True
        la prima accensione in rete va in errore e riparte da sola, come è successo sulla scheda vera.
        "lgt" con switch50=True (0.19.2): il Longer B1 come si è comportato davvero il 13/11/2026. «[ESP110]STA»
        risponde ok ma non accende niente; l'interruttore è «$50» (s50: "0" spento, "2" rete di casa). «$50=2» fa
        partire subito il collegamento («Wifi Connecting...» → «Wifi Connected» oppure, dopo fail_s secondi, «Wifi
        Connection failed») e risponde ok solo alla fine; al riavvio con «$50=2» riprova da sola e, se fallisce, scrive
        «WiFi Off» e rimette «$50=0». Senza switch50 "lgt" resta la scheda finta di prima (messaggi delle MKS).
        "mks" con silent=True (0.20.5): come le MKS DLC32 vere dei rapporti del 16/11/2026: al riavvio provano la rete di
        casa senza scrivere niente; se non la trovano riaccendono subito la loro rete e «[ESP110]» resta STA.
        Con keeps_mode=False la modalità torna AP a ogni riavvio (una scheda che non tiene la rete di casa).
        "mks4" (0.23.19): il Mecpow X5 del rapporto AFAA. «[ESP100]», «[ESP101]» error:3, rete in $53/$54, «[ESP110]»
        dice la modalità e «[ESP110]STA» risponde ok senza cambiarla; la cambia «$50=STA» (o «$50=AP»). Parte in AP.
        "ray5" (0.23.6): la Longer Ray5 Mini del rapporto 0A95. Tiene accese insieme la sua rete (192.168.0.1) e la rete
        di casa; «[ESP100]», «[ESP101]», «[ESP110]STA» ok, «$53=…» e «$54=…» rifiutati; «[ESP111]» dice sempre
        192.168.0.1; all'avvio «Local access point … 192.168.0.1», «HTTP Started», «TELNET Started 8847», «Client
        Started», «Connecting <rete>» e poi «Connected with <indirizzo>» (con la password sbagliata niente altro).
        nets: {rete: password} che esistono «in casa»; join_ip: l'indirizzo che la scheda riceve."""
        w = dict(kind=kind, mode="OFF", ip="0.0.0.0", ssid="", password="", ap="MKS_DLC",
                 nets={"CasaMia": "passwordgiusta"}, join_ip="192.168.1.77", messages=True, restart=True, drop=False,
                 reject=(), boots=0, delay=0.25, log=[], switch=0, crash=False, telnet=8080, switch50=False, s50="0",
                 fail_s=1.5, silent=False, keeps_mode=True)
        if kind == "thmg":
            w.update(mode="AP", ip="192.168.4.1", ap="MECPOW_SIM")
        if kind == "ray5":
            w.update(mode="STA", ip="0.0.0.0", ap="LongerLaser_4F08", telnet=8847)
        if kind == "mks4":
            w.update(mode="AP", ip="192.168.4.1", ap="Mecpow_27810")
        w.update(kw)
        return self._wifi_resume(w, boot=False)

    def _wifi_resume(self, w, boot=True):
        self.wifi = w
        self.info_text = self.WIFI_INFO[w["kind"]]
        if w["kind"] in ("none", "locked", "fluidnc", "grbl_esp32", "thmg", "ray5"):
            for n in (50, 51, 52, 53, 54):
                self.settings.pop(n, None)
        else:
            s50 = w["s50"] if w["switch50"] else ("0" if w["mode"] == "OFF" else "2")
            self.settings.update({50: s50, 51: w["ap"], 52: "12345678", 53: w["ssid"], 54: w["password"]})
        if boot:
            threading.Thread(target=self._wifi_connect, daemon=True).start()
        return w

    def _wifi_status_line(self):
        w = self.wifi
        if w["kind"] == "ray5":  # le due righe, come la scheda vera
            sta = ""
            if w["ip"] != "0.0.0.0":
                sta = f"[MSG:Mode=STA:SSID={w['ssid']}:Status=Connected:IP={w['ip']}:MAC=30-ED-A0-DD-4F-08]\r\n"
            return sta + f"[MSG:Mode=AP:SSDI={w['ap']}:IP=192.168.0.1:MAC=30-ED-A0-DD-4F-09]\r\n"
        if w["switch50"]:  # il B1 vero: «No Wifi» a Wi-Fi spento, altrimenti lo stato del collegamento
            if w["s50"] != "2":
                return "[MSG:No Wifi]\r\n"
            st = "Connected" if w["ip"] != "0.0.0.0" else "Not connected"
            return f"[MSG:Mode=STA:SSID={w['ssid']}:Status={st}:IP={w['ip']}:MAC=00-00-00-00-00-00]\r\n"
        if w["kind"] == "fluidnc" and w["mode"] == "STA":
            st = "Connected" if w["ip"] not in ("0.0.0.0", "192.168.4.1") else "Not connected"
            return f"[MSG: Mode=STA:SSID={w['ssid']}:Status={st}:IP={w['ip']}:MAC=00-00-00-00-00-00]\r\n"
        if w["kind"] in ("lgt", "mks") and w["mode"] == "OFF":
            return "[MSG:No Wifi]\r\n"  # sul B1 vuol dire «Wi-Fi spento», non «scheda senza Wi-Fi»
        if w["kind"] == "thmg":  # scritto proprio così, «SSDI», quando fa la sua rete
            if w["mode"] == "STA" and w["ip"] not in ("0.0.0.0", "192.168.4.1"):
                return f"[MSG:Mode=STA:SSID={w['ssid']}:Status=Connected:IP={w['ip']}:MAC=00-00-00-00-00-00]\r\n"
            return f"[MSG:Mode=AP:SSDI={w['ap']}:IP=192.168.4.1:MAC=00-00-00-00-00-00]\r\n"
        return ""

    def _wifi_connect(self):
        """Dopo un riavvio: la scheda prova a entrare nella rete e lo dice (se i messaggi sono accesi)."""
        w = self.wifi
        say = (lambda t: self._emit(t + "\r\n")) if w["messages"] else (lambda t: None)
        time.sleep(w["delay"])
        if w["kind"] == "thmg":
            return self._wifi_connect_thmg(w, say)
        if w["kind"] == "ray5":
            return self._wifi_connect_ray5(w, say)
        if w["switch50"]:
            return self._wifi_boot_50(w, say)
        if w["silent"] and not w["keeps_mode"]:  # scheda che al riavvio torna sempre alla sua rete
            w["mode"] = "AP"
        if w["mode"] == "STA" and w["silent"]:
            # 0.20.5: come le MKS DLC32 vere (firmware Makerbase, mks_StartSTA): prova senza dire niente; rete che non
            # si trova = rete propria subito, password sbagliata = rete propria dopo un po'; la modalità resta STA
            if w["ssid"] not in w["nets"]:
                w["ip"] = "192.168.4.1"
                say(f"[MSG:Local access point {w['ap']} started, 192.168.4.1]")
            elif w["nets"][w["ssid"]] != w["password"]:
                time.sleep(w["delay"] * 8)
                w["ip"] = "192.168.4.1"
                say(f"[MSG:Local access point {w['ap']} started, 192.168.4.1]")
            else:
                time.sleep(w["delay"])
                w["ip"] = w["join_ip"]
                say("[MSG:HTTP Started]")
                say(f"[MSG:TELNET Started {w['telnet']}]")
        elif w["mode"] == "STA":
            say(f"[MSG:Connecting {w['ssid']}]")
            time.sleep(w["delay"])
            if w["ssid"] in w["nets"] and w["nets"][w["ssid"]] == w["password"]:
                w["ip"] = w["join_ip"]
                say(f"[MSG:Connected with {w['ip']}]")
            else:  # come la scheda vera: non entra e torna a fare la sua rete
                w["mode"], w["ip"] = "AP", "192.168.4.1"
                say(f"[MSG:Cannot connect to {w['ssid']}]")
                say(f"[MSG:Local access point {w['ap']} started, 192.168.4.1]")
        elif w["mode"] == "AP":
            w["ip"] = "192.168.4.1"
            say(f"[MSG:Local access point {w['ap']} started, 192.168.4.1]")
        else:
            w["ip"] = "0.0.0.0"

    def _wifi_join_50(self, w, say):
        """Longer vero: un tentativo di entrare nella rete salvata. -> True se è entrata."""
        say("[MSG:Wifi Connecting...]")
        if w["ssid"] in w["nets"] and w["nets"][w["ssid"]] == w["password"]:
            time.sleep(w["delay"] * 2)  # sul vero 5 secondi
            w["ip"] = w["join_ip"]
            say("[MSG:Wifi Connected]")
            return True
        time.sleep(w["fail_s"])  # sul vero 40 secondi
        w["ip"] = "0.0.0.0"
        say("[MSG:Wifi Connection failed]")
        return False

    def _wifi_services_50(self, w, say):
        say("[MSG:Start mDNS with hostname:http://mks_grbl.local/]")
        say("[MSG:HTTP Started]")
        say(f"[MSG:TELNET Started {w['telnet']}]")

    def _wifi_boot_50(self, w, say):
        """Longer vero, all'accensione: con «$50=2» riprova da sola; se fallisce spegne il Wi-Fi e rimette «$50=0»."""
        w["ip"] = "0.0.0.0"
        if w["s50"] == "2":
            if self._wifi_join_50(w, say):
                return self._wifi_services_50(w, say)
            w["s50"] = "0"
            self.settings[50] = "0"
        say("[MSG:WiFi Off]")

    def _wifi_connect_ray5(self, w, say):
        """Longer Ray5 Mini (rapporto 0A95): prima la rete propria e i servizi, poi prova anche la rete di casa."""
        w["ip"] = "0.0.0.0"
        say(f"[MSG:Local access point {w['ap']} started, 192.168.0.1]")
        say("[MSG:HTTP Started]")
        say(f"[MSG:TELNET Started {w['telnet']}]")
        if w["mode"] != "STA" or not w["ssid"]:
            return
        say("[MSG:Client Started]")
        say(f"[MSG:Connecting {w['ssid']}]")
        time.sleep(w["delay"] * 4)  # sul vero 1,5 secondi
        if w["ssid"] in w["nets"] and w["nets"][w["ssid"]] == w["password"]:
            w["ip"] = w["join_ip"]
            say(f"[MSG:Connected with {w['ip']}]")
            say("[MSG:SSDP Started]")

    def _wifi_connect_thmg(self, w, say):
        """Mecpow: all'accensione conta solo «$wifi». 0 = rete propria subito, senza provare; 1 = rete di casa, senza
        dire «Connecting» né «Connected»: solo i servizi che partono."""
        services = ("[MSG:HTTP Started]", f"[MSG:TELNET Started {w['telnet']}]")
        if w["switch"] == 1 and w["ssid"] in w["nets"] and w["nets"][w["ssid"]] == w["password"]:
            time.sleep(w["delay"] * 3)  # entrare in rete richiede qualche secondo (qui accorciato)
            w["mode"], w["ip"] = "STA", w["join_ip"]
            say("[MSG:Start mDNS with hostname:http://mks_grbl.local/]")
            for t in services:
                say(t)
            if w["crash"]:  # la prima volta in rete la scheda vera è andata in errore ed è ripartita da sola
                w["crash"] = False
                say("Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.")
                say("Rebooting...")
                w["ip"] = "0.0.0.0"
                time.sleep(w["delay"])
                self._emit("\r\nGrbl 1.1h ['$' for help]\r\n")
                return self._wifi_connect_thmg(w, say)
            return
        w["mode"], w["ip"] = "AP", "192.168.4.1"
        if w["switch"] == 1:  # rete inesistente o password sbagliata: ci prova per un po', poi torna alla sua
            time.sleep(w["delay"] * 3)
        say(f"[MSG:Local access point {w['ap']} started, 192.168.4.1]")
        for t in services:
            say(t)

    def _wifi_restart(self):
        w = self.wifi
        w["boots"] += 1
        if w["drop"]:  # la porta cade al riavvio; il simulatore che si apre dopo continua da qui
            w["drop"] = False
            SimSerial.preset = lambda sim, ww=w: (setattr(SimSerial, "preset", None), sim._wifi_resume(ww))
            self._broken = True
            with self._cv:
                self._cv.notify_all()
            return
        self._emit("\r\nGrbl 1.1h ['$' for help]\r\n")
        threading.Thread(target=self._wifi_connect, daemon=True).start()

    def _wifi_line(self, line):
        """Una riga per la scheda Wi-Fi finta. -> True se l'ha gestita lei."""
        w, s = self.wifi, line.strip()
        kind, up = w["kind"], line.strip().upper()
        w["log"].append(s)
        if w.get("mute"):
            return True  # scheda muta: non risponde a niente

        def rej(code=3):
            self._emit(f"error:{code}\r\n")
            return True

        def ok():
            self._ok()
            return True

        if any(up.startswith(str(r).upper()) for r in w["reject"]):
            return rej()
        if up == "$I":
            self._emit(self.info_text + self._wifi_status_line())
            return ok()
        if kind == "thmg":
            m = re.match(r"^\$wifi(?:=(.*))?$", s, re.I)
            if m:
                if m.group(1) is None:
                    self._emit(f"$wifi={w['switch']}\r\n")
                    return ok()
                if m.group(1).strip() not in ("0", "1"):
                    return rej(2)
                w["switch"] = int(m.group(1))
                return ok()
        m = re.match(r"^\[ESP(\d+)\](.*)$", s, re.I)
        if m:
            num, arg = m.group(1), m.group(2)
            if kind not in ("lgt", "mks", "grbl_esp32", "thmg", "ray5", "mks4"):
                return rej()
            if num == "110":
                if not arg:
                    mode = ("STA" if w["s50"] == "2" else "NONE") if w["switch50"] else w["mode"]
                    self._emit(f"$ESP110={mode}\r\n")
                    return ok()
                if arg.upper() not in ("STA", "AP", "OFF", "BT"):
                    return rej(2)
                if not w["switch50"] and kind != "mks4":  # sul B1 vero risponde ok ma non cambia niente: decide «$50»
                    w["mode"] = arg.upper()
                return ok()
            if num == "111":
                self._emit(("192.168.0.1" if kind == "ray5" else w["ip"]) + "\r\n")
                return ok()
            if num in ("100", "101"):
                if kind in ("lgt", "mks4"):
                    return rej()  # sul B1 vero «[ESP100]» risponde error:3
                if not arg:
                    if kind == "thmg" and num == "100":  # sul Mecpow «[ESP100]» da solo dice la rete salvata
                        self._emit(f"$ESP100={w['ssid']}\r\n")
                        return ok()
                    return rej(2)
                w["ssid" if num == "100" else "password"] = arg
                return ok()
            if num == "444" and arg.upper() == "RESTART" and w["restart"]:
                self._ok()
                self._wifi_restart()
                return True
            return rej()
        m = re.match(r"^\$(5[0-4])=(.*)$", s)
        if m and kind == "ray5":
            return rej(3)  # sul vero «error: Invalid $ statement»
        if m and kind == "mks4" and m.group(1) == "50":
            v = m.group(2).strip().upper()
            if v not in ("STA", "AP"):
                return rej(2)
            w["mode"] = v
            return ok()
        if m and kind in ("lgt", "mks", "numeric", "mks4"):
            n, v = int(m.group(1)), m.group(2)
            self.settings[n] = v
            if n == 53:
                w["ssid"] = v
            elif n == 54:
                w["password"] = v
            elif n == 50 and kind == "numeric":
                w["mode"] = {"0": "OFF", "1": "STA", "2": "AP"}.get(v.strip(), w["mode"])
            elif n == 50 and w["switch50"]:
                w["s50"] = v.strip()
                say = (lambda t: self._emit(t + "\r\n")) if w["messages"] else (lambda t: None)
                if w["s50"] == "2":  # parte subito, e l'ok arriva solo a collegamento finito
                    joined = self._wifi_join_50(w, say)
                    self._ok()
                    if joined:
                        self._wifi_services_50(w, say)
                    return True
                w["ip"] = "0.0.0.0"
            return ok()
        m = re.match(r"^\$(Sta/SSID|Sta/Password|Radio/Mode|WiFi/Mode)(?:=(.*))?$", s, re.I)
        if m:
            key, val = m.group(1).lower(), m.group(2)
            if kind not in ("grbl_esp32", "fluidnc") or (key == "wifi/mode" and kind != "fluidnc") \
                    or (key == "radio/mode" and kind != "grbl_esp32"):
                return rej()
            field = {"sta/ssid": "ssid", "sta/password": "password"}.get(key, "mode")
            if val is None:
                shown = "********" if field == "password" else w[field]
                self._emit(f"${m.group(1)}={shown}\r\n")
                return ok()
            w[field] = val.upper() if field == "mode" else val
            return ok()
        if up == "$BYE" and kind == "fluidnc" and w["restart"]:
            self._ok()
            self._wifi_restart()
            return True
        if up.startswith("[ESP") or up.startswith("$STA/") or up.startswith("$RADIO/") or up.startswith("$WIFI/") \
                or up == "$BYE":
            return rej()
        return False

    def _process(self, line, gen):
        if self._critical:
            return  # stato critico: nessuna risposta finché non arriva Ctrl-X
        if time.monotonic() < self._mute_until:
            self.lost_lines = getattr(self, "lost_lines", 0) + 1
            self.lost = getattr(self, "lost", []) + [line]
            return  # 0.22.6: si sta riavviando: la riga va persa
        if self.wifi is not None and self._wifi_line(line):
            return
        up = line.upper().replace(" ", "")
        if self._g55_job_mute:
            return  # 0.19.2: dopo G55, nel lavoro, la scheda non risponde più a niente fino al reset
        if not self.check_mode and self.g55_job and up == "G55":
            # 0.19.2 (rapporto FLC-20261112-2308-104A): la stessa scheda, nel lavoro, a G55 risponde error:2 oppure
            # non risponde affatto
            if self.g55_job == "mute":
                self._g55_job_mute = True
                return
            return self._emit("error:2\r\n")
        if self.check_mode and up == "$C" and self.g55_stalls == "mute" and self._g55_mute:
            return self._emit("error:2\r\n")  # l'errore di G55 arriva solo adesso; si esce dalla verifica con il reset
        if self.check_mode and up != "$C" and self.g55_stalls:
            # 0.18.15: come la scheda di un OMTech K40 (rapporto FLC-20261111-2131-0A9C): in verifica risponde
            # error:2 alla riga G55 e da lì non risponde più a niente, finché non si esce dalla verifica
            if self._g55_mute:
                return
            if up == "G55":
                self._g55_mute = True
                return None if self.g55_stalls == "mute" else self._emit("error:2\r\n")
        if self.check_mode and up != "$C" and self.drop_check_after is not None:
            self._check_lines += 1
            if self._check_lines > self.drop_check_after:
                return  # risposta persa (come nel registro di un Acmer S1)
        if self.check_mode and up in ("$H", "$I", "$$"):
            return self._emit("error:8\r\n")
        if up == "$C" and not self.check_mode and (self._planner or self.state in ("Run", "Jog", "Hold", "Home")):
            return self._emit("error:8\r\n")  # come GRBL: $C solo a macchina ferma (Idle)
        if up.startswith("$") and not up.startswith("$J="):
            self._wait_idle(gen)
        if up == "$$":
            for k in sorted(self.settings):
                self._emit(f"${k}={self.settings[k]}\r\n")
            return self._ok()
        if up == "$I" and self.info_text:
            self._emit(self.info_text)
            return self._ok()
        if up == "$I":
            self._emit("[LGT V1.2.3]\r\n[VER:1.1.2023080801:]\r\n[OPT:VPH,63,256]\r\n"
                       "[MSG:FW:LGT V1.2.3|MB:LS_ESP32-SIM]\r\n[MSG:No Wifi]\r\n")
            return self._ok()
        if up in ("$G",):
            self._emit(f"[GC:G0 G54 G17 G21 {'G90' if self.absolute else 'G91'} G94 M5 M9 T0 F0 S0]\r\n")
            return self._ok()
        if up == "$H" and (self.no_home or float(self.settings.get(22, 1) or 0) < 1):  # 0.25.0: come GRBL e FluidNC con l'homing spento
            self._emit("error:5\r\n")
            return
        if up == "$H":
            self.state = "Home"
            bx, by = self.bed_size()
            pull = float(self.settings[27])
            home = [-bx + pull, -by + pull, 0.0] if self.negative is True else [0.0, 0.0, 0.0]
            self._move_to(home, 3000, gen)
            self.slip_xy = [0.0, 0.0]  # 0.23.12: l'homing ritrova la posizione vera
            if self.mech is not None:  # 0.23.19: i finecorsa sono dove sono: la posizione vera torna quella
                self.pos = list(home)
                self._phys_off = [home[i] - home[i] * float(self.settings[100 + i]) / float(self.mech[i]) for i in (0, 1)]
            self.state = "Idle"
            return self._ok()
        if up == "$C":
            self.check_mode = not self.check_mode
            self._check_lines = 0
            self._g55_mute = False
            if self.check_mode:
                self.state = "Check"
                self._cpos = list(self.pos)
                self._emit("[MSG:Enabled]\r\n")
                return self._ok()
            if self.check_exit_reboot_s > 0:  # 0.22.6: come la Ortur con GrblHAL del rapporto 08D5
                self._emit("[MSG:5:Disabled]\r\n")
                self._ok()
                self._mute_until = time.monotonic() + self.check_exit_reboot_s

                def back():
                    self._mute_until = 0.0
                    self.check_mode = False
                    self._cpos = None
                    self.state = "Idle"
                    self._emit("Ortur Laser Master 3 Ready!\r\nGrblHAL 1.1f ['$' or '$HELP' for help]\r\n")
                t = threading.Timer(self.check_exit_reboot_s, back)
                t.daemon = True
                t.start()
                return
            self._emit("[MSG:Disabled]\r\n")
            self._ok()
            self._reset()  # come GRBL: uscire dal check mode fa un reset
            return
        if up == "$X":
            self.state = "Idle"
            self._emit("[MSG:Caution: Unlocked]\r\n")
            return self._ok()
        m = re.match(r"^\$(\d+)=(.+)$", up)
        if m and int(m.group(1)) in self.refuse_settings:  # 0.23.12 (prove): scheda che non accetta quella scrittura
            self.setting_writes.append((int(m.group(1)), m.group(2), False))
            return self._emit("error:3\r\n")
        if m and int(m.group(1)) in (100, 101) and (self.steps_write != "ok" or self.steps_mode or self.mech):
            n = int(m.group(1))  # 0.23.19: modi di scrittura dei passi (vedi __init__)
            if self.steps_write == "muta":
                self.setting_writes.append((n, m.group(2), None))
                return None
            if self.steps_write == "errore12":
                self.setting_writes.append((n, m.group(2), False))
                return self._emit("error:12\r\n")
            if self.state not in ("Idle", "Alarm"):
                self.setting_writes.append((n, m.group(2), False))
                return self._emit("error:8\r\n")  # GRBL: $ solo da ferma (system.c:173)
            if self.steps_write == "ignora":
                self.setting_writes.append((n, m.group(2), True))
                return self._ok()
            if not self._scrivi_passi(n, m.group(2)):
                self.setting_writes.append((n, m.group(2), False))
                return self._emit("error:4\r\n")  # valore negativo (settings.c:194)
            self.setting_writes.append((n, m.group(2), True))
            return self._ok()
        if m:
            self.setting_writes.append((int(m.group(1)), m.group(2), True))
            self.settings[int(m.group(1))] = m.group(2)
            return self._ok()
        if self.state == "Alarm":
            return self._emit("error:9\r\n")
        if up.startswith("$J="):
            body = up[3:]
            words = dict(_WORD.findall(body))
            rel = "G91" in body
            machine = "G53" in body
            if self.jog_planner:  # 0.21.1: i jog in coda partono da dove finisce l'ultimo movimento in coda
                with self._pl_cv:
                    base = list(self._planner[-1][0]) if self._planner else list(self.pos)
            else:
                base = list(self.pos)
            target = list(base)
            for i, ax in enumerate("XYZ"):
                if ax in words:
                    v = float(words[ax])
                    target[i] = base[i] + v if rel else (v if machine else v + self.wco[i])
            bx, by = self.bed_size()
            nx, ny = self._neg()
            lo_x, hi_x = (-bx, 0.0) if nx else (0.0, bx)
            lo_y, hi_y = (-by, 0.0) if ny else (0.0, by)
            if not (lo_x - 0.001 <= target[0] <= hi_x + 0.001 and lo_y - 0.001 <= target[1] <= hi_y + 0.001):
                return self._emit("error:15\r\n")
            if self.jog_planner:
                with self._pl_cv:
                    while len(self._planner) >= self.planner_size and gen == self._generation and self.is_open:
                        self._pl_cv.wait(timeout=0.05)
                    if gen != self._generation:
                        return
                    if self.state == "Idle":
                        self.state = "Jog"
                    self._planner.append((target, float(words.get("F", 1000)), 0.0, gen, "jog"))
                    self._pl_cv.notify_all()
                return self._ok()
            self._wait_idle(gen)
            self.state = "Jog"
            self._ok()
            self._move_to(target, float(words.get("F", 1000)), gen)
            if self.state == "Jog":
                self.state = "Idle"
            return
        if up.startswith("$"):
            return self._emit("error:3\r\n")
        if "G38.2" in up:
            if not self.probe_supported or self.check_mode:
                return self._emit("error:20\r\n")
            for g in re.findall(r"G(\d+(?:\.\d+)?)", up):
                if g == "91":
                    self.absolute = False
                elif g == "90":
                    self.absolute = True
            return self._probe(up, gen)
        m4 = re.fullmatch(r"G0?4P(\d+(?:\.\d+)?)", up)
        if m4:  # 0.23.15: la pausa G4 dura davvero (in verifica no, come GRBL): serve alla prova del buffer
            if not self.check_mode:
                self._wait_idle(gen)
                end = time.monotonic() + float(m4.group(1))
                while time.monotonic() < end and gen == self._generation and self.is_open:
                    time.sleep(0.005)
            return self._ok()
        words = _WORD.findall(up)
        # validazione come GRBL: lettere e codici non supportati -> error:20
        for letter, val in words:
            v = float(val)
            if letter not in "GMSFXYZIJKPLRTN":
                return self._emit("error:20\r\n")
            if letter == "G" and (v not in _G_OK or (self.no_g55 and v == 55)):
                return self._emit("error:20\r\n")
            if letter == "M" and v not in (0, 1, 2, 3, 4, 5, 7, 8, 9, 30):
                return self._emit("error:20\r\n")
        leftovers = _WORD.sub("", up).strip()
        if leftovers:
            return self._emit("error:1\r\n")
        d = {}
        motion = None
        for letter, val in words:
            v = float(val)
            if letter == "G":
                if v in (0, 1, 2, 3):
                    motion = int(v)
                elif 54 <= v <= 59 and float(v).is_integer():
                    self.active_cs = int(v) - 53
                elif v == 90:
                    self.absolute = True
                elif v == 91:
                    self.absolute = False
            elif letter == "M":
                if v in (3, 4):
                    self.laser = True
                    self.laser_m = int(v)
                elif v == 5:
                    self.laser = False
                    self.laser_m = 5
                elif v in (7, 8):  # 0.23.0: aria
                    self._coolant_set(self._coolant() | {"M" if v == 7 else "F"})
                elif v == 9:
                    self._coolant_set(set())
            elif letter == "S":
                self.s_word = v
            elif letter == "F":
                self.f_word = v
            else:
                d[letter] = v
        if motion is not None and not any(ax in d for ax in "XYZ"):
            self.motion = motion  # 0.25.0: come GRBL, «G1 S500 F6000» senza assi cambia il movimento in vigore
        if re.search(r"G10(?!\d)", up):
            self._wait_idle(gen)
            n = int(d.get("P", 1)) or self.active_cs
            if n < 1 or n > 6:
                return self._emit("error:29\r\n")
            off = self.cs_offsets[n]
            for i, ax in enumerate("XYZ"):
                if ax in d:
                    if "L20" in up:
                        off[i] = self.pos[i] - d[ax] - self.g92[i]
                    elif "L2" in up:
                        off[i] = d[ax]
            return self._ok()
        if "G92.1" in up:
            self.g92 = [0.0, 0.0, 0.0]
            return self._ok()
        if re.search(r"G92(?![.\d])", up):
            self._wait_idle(gen)
            off = self.cs_offsets[self.active_cs]
            for i, ax in enumerate("XYZ"):
                if ax in d:
                    self.g92[i] = self.pos[i] - off[i] - d[ax]
            return self._ok()
        m_cs = re.search(r"G5([4-9])(?![.\d])", up)
        if m_cs and not any(ax in d for ax in "XYZ"):
            self.active_cs = int(m_cs.group(1)) - 3
            return self._ok()
        if self.check_mode:
            # verifica: nessun movimento, ma GRBL calcola comunque la destinazione e applica i limiti software
            if any(ax in d for ax in "XYZ"):
                base = self._cpos if self._cpos is not None else list(self.pos)
                target = list(base)
                for i, ax in enumerate("XYZ"):
                    if ax in d:
                        target[i] = (d[ax] + self.wco[i]) if self.absolute else base[i] + d[ax]
                if motion is not None:
                    self.motion = motion
                pts = [target]
                if self.motion in (2, 3) and ("I" in d or "J" in d):
                    from .gcode_preview import _arc
                    pts = [[px, py, target[2]] for px, py in _arc(base[0], base[1], target[0], target[1], d, 1.0,
                                                                  self.motion == 2)]
                if float(self.settings.get(20, 0)) >= 1 and any(self._outside(q) for q in pts):
                    return self._soft_limit_alarm()
                self._cpos = target
            return self._ok()
        if any(ax in d for ax in "XYZ"):
            base = self._planner[-1][0] if self._planner else self.pos
            target = list(base)
            for i, ax in enumerate("XYZ"):
                if ax in d:
                    target[i] = (d[ax] + self.wco[i]) if self.absolute else base[i] + d[ax]
            if motion is not None:
                self.motion = motion
            is_rapid = self.motion == 0
            feed = float(self.settings[110]) / 3 if is_rapid else self.f_word
            power = self.s_word if (self.laser and not is_rapid) else 0.0
            targets = [target]
            if self.motion in (2, 3) and ("I" in d or "J" in d):
                from .gcode_preview import _arc
                pts = _arc(base[0], base[1], target[0], target[1], d, 1.0, self.motion == 2)
                targets = [[px, py, target[2]] for px, py in pts]
            for tg in targets:
                with self._pl_cv:
                    while len(self._planner) >= self.planner_size and gen == self._generation and self.is_open:
                        self._pl_cv.wait(timeout=0.1)
                    if gen != self._generation:
                        return
                    self._planner.append((tg, feed, power, gen))
                    self._pl_cv.notify_all()
        self._ok()
