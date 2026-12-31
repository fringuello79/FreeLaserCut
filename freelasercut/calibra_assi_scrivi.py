# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.19 — «Calibra gli assi»: lo Scrittore, l'UNICA strada automatica che cambia $100/$101 nella scheda.
Senza finestra: si prova da solo sul simulatore.

Sequenza (un passo alla volta, ognuno con il suo tempo massimo; se una condizione manca si finisce SENZA scrivere altro
e, se qualcosa era già scritto, si torna ai valori di prima):
  1. controlli (collegata, GRBL, ferma in Idle, nessun lavoro/verifica/contorno, rotativo spento, homing fatto se la
     macchina ha i finecorsa, valori dentro i limiti);
  2. lettura fresca di «$$»: $100/$101 devono essere quelli usati nei conti;
  3. solo senza finecorsa: la testa torna a MPos 0,0 (a zero passi la posizione è 0 con qualsiasi scala: dopo la
     scrittura non salta niente, GRBL system.c:297-304);
  4. copia di sicurezza delle impostazioni (board_backup), esplicita;
  5. X: «$100=…» e rilettura; 6. Y: «$101=…» e rilettura; se Y non va, X torna com'era;
  7. profilo: solo ora (passi, impostazioni grezze, axis_cal, axis_redo) e salvataggio;
  8. con i finecorsa: la posizione non vale più (GRBL non riallinea la posizione del G-code dopo la scrittura:
     main.c:98-99, motion_control.c:246-247) -> homed = False e subito l'homing.
Non tocca grbl.py: usa send_line (righe con etichetta «ask:», che passano dalla guardia delle zone), reply_ready,
request_settings e home, come il resto del programma.
"""
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from . import giri
from .core import calibra_assi as CA
from .i18n import tr

T_RISPOSTA = 5.0  # s per una risposta della scheda
T_MOTO = 60.0  # s per un movimento o l'homing
TOLL = 1.5 * 10 ** -CA.DECIMALI  # due valori uguali «entro l'ultimo decimale» (come CA.scritto)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def condizioni(ctl, profile, rotativo=False):
    """Le condizioni per incidere i segni e per scrivere: [(chiave, vera?, testo)] nell'ordine in cui si mostrano.
    Le usano la finestra (✔/✘ dal vivo) e lo Scrittore (che le ricontrolla prima di ogni scrittura)."""
    from .grbl import K40_PORT

    st = str((getattr(ctl, "last_status", None) or {}).get("state", ""))
    collegata = bool(getattr(ctl, "connected", False))
    grbl = not (getattr(ctl, "port", "") == K40_PORT or getattr(profile, "k40_board", "") or getattr(profile, "galvo", False))
    occupata = bool(getattr(ctl, "job_active", False) or getattr(ctl, "checking", False)
                    or getattr(ctl, "_frame_kind", None))
    out = [("collegata", collegata, tr("Macchina collegata")),
           ("grbl", grbl, tr("Scheda GRBL (K40 e galvo non hanno i passi per millimetro)")),
           ("ferma", collegata and st.startswith("Idle") and not occupata,
            tr("Macchina ferma (nessun lavoro, contorno o allarme)"))]
    if getattr(profile, "homing", True):
        out.append(("homing", collegata and bool(getattr(ctl, "homed", False)), tr("Homing fatto")))
    out.append(("rotativo", not rotativo, tr("Rotativo spento")))
    return out


def mancanti(ctl, profile, rotativo=False):
    return [t for _k, ok, t in condizioni(ctl, profile, rotativo) if not ok]


class Scrittore(QObject):
    """avvia(nuovi=(x, y), attesi=(x, y)) -> esito con il segnale `finito(ok, codice, messaggio)`.
    codice: "ok" | "condizioni" | "valori" | "cambiate" | "lettura" | "zero" | "copia" | "rifiutata" | "non_cambiato" |
            "nessuna_risposta" | "scollegata" | "ritorno_fallito" | "homing" (valori scritti, homing non riuscito)."""
    progresso = Signal(str)
    finito = Signal(bool, str, str)

    def __init__(self, ctl, profile, salva_profilo, parent=None, rotativo=lambda: False, backup=None):
        super().__init__(parent)
        self.ctl, self.profile = ctl, profile
        self.salva_profilo = salva_profilo
        self.rotativo = rotativo
        self.backup = backup if backup is not None else self._backup
        self._timer = QTimer(self, singleShot=True, timeout=self._scaduto)
        self._attesa = None  # (tipo, dati) di quello che si aspetta adesso
        self._idle_ok = 0
        self._err = None  # (codice, testo) dell'ultimo rifiuto della scheda per la riga mandata
        self.occupato = False
        self.storia = []  # passi fatti (per le prove e per il rapporto)
        ctl.reply_ready.connect(self._risposta)
        ctl.settings_ready.connect(self._impostazioni)
        ctl.status_changed.connect(self._stato)
        ctl.homed_changed.connect(self._homed)
        ctl.error_raised.connect(self._errore)
        if hasattr(ctl, "connection_changed"):
            ctl.connection_changed.connect(self._collegamento)

    # ------------------------------------------------------------ avvio
    def avvia(self, nuovi, attesi, redo=(), cal=None, ripristina=False):
        """nuovi: (passi X, passi Y) da scrivere; attesi: quelli che la scheda deve avere adesso (usati nei conti);
        redo: voci di axis_redo; cal: axis_cal da salvare (None con ripristina: si svuota)."""
        if self.occupato:
            return False
        self.occupato = True
        self.storia = []
        self.nuovi = tuple(round(float(v), CA.DECIMALI) for v in nuovi)
        self.attesi = tuple(float(v) for v in attesi)
        self.redo, self.cal, self.ripristina = list(redo), cal, bool(ripristina)
        self.scritti = []  # assi già scritti: [(numero, valore vecchio)]
        manca = mancanti(self.ctl, self.profile, self.rotativo())
        if manca:
            return self._fine(False, "condizioni", tr("Non scrivo niente: manca «{0}».", manca[0]))
        cmd = [CA.comando(a, v) for a, v in zip("XY", self.nuovi)]
        if None in cmd or None in (_f(v) for v in self.attesi):
            return self._fine(False, "valori", tr("Non scrivo niente: i valori non sono credibili."))
        self.progresso.emit(tr("Rileggo le impostazioni della scheda…"))
        self._leggi("controllo")
        return True

    # ------------------------------------------------------------ attese
    def _aspetta(self, tipo, secondi, **dati):
        self._attesa = (tipo, dati)
        self._timer.start(int(secondi * 1000))

    def _leggi(self, perche):
        self._n_letture = self.ctl.settings_reads
        self._aspetta("lettura", T_RISPOSTA, perche=perche)
        self.ctl.request_settings()

    def _impostazioni(self, _data=None):
        if not self._attesa or self._attesa[0] != "lettura" or self.ctl.settings_reads <= self._n_letture:
            return
        perche = self._attesa[1]["perche"]
        self._timer.stop()
        self._attesa = None
        if perche == "controllo":
            return self._dopo_controllo()
        if perche.startswith("riletto:"):
            return self._dopo_rilettura(int(perche.split(":")[1]))
        if perche.startswith("ritorno:"):
            return self._dopo_ritorno(int(perche.split(":")[1]))

    def _valore(self, n):
        return _f((self.ctl.board_settings or {}).get(n))

    # ------------------------------------------------------------ 2-3
    def _dopo_controllo(self):
        self.storia.append("lettura")
        for n, att in zip((100, 101), self.attesi):
            v = self._valore(n)
            if v is None or abs(v - att) > TOLL:
                return self._fine(False, "cambiate", tr("Le impostazioni della scheda sono cambiate nel frattempo "
                                                        "(${0}={1}): non scrivo niente, rifai la misura.", n, v))
        if not getattr(self.profile, "homing", True):
            self.progresso.emit(tr("Riporto la testa al punto di partenza…"))
            self._idle_ok = 0
            # 1.0: non G0 (velocità massima della scheda) ma la velocità dei movimenti automatici, a laser spento;
            # l'attesa segue la velocità scelta (a 100 mm/min un piano grande non si attraversa in un minuto)
            v = giri.velocita(self.profile)
            self._aspetta("zero", max(T_MOTO, giri.attesa(self.profile, v)))
            self.storia.append("zero")
            self.ctl.send_line(f"G53 G1 X0 Y0 S0 F{v:.0f}")
            return
        self._copia()

    def _stato(self, st):
        if not self._attesa or self._attesa[0] != "zero":
            return
        mp = (st or {}).get("MPos") or None
        if str((st or {}).get("state", "")).startswith("Idle") and mp and abs(float(mp[0])) <= 0.01 \
                and abs(float(mp[1])) <= 0.01:
            self._idle_ok += 1
        else:
            self._idle_ok = 0
        if self._idle_ok >= 2:
            self._timer.stop()
            self._attesa = None
            self._copia()

    # ------------------------------------------------------------ 4
    def _backup(self):
        from . import board_backup, motori_fermi
        from .grbl import K40_PORT, SIM_PORT

        if self.ctl.port in (SIM_PORT, K40_PORT):
            return True  # come send_line: sul simulatore niente copia
        board_backup.save(motori_fermi.veri(self.ctl, self.ctl.board_settings), self.ctl.board_info,
                          tr("prima della calibrazione degli assi"), self.ctl.port or "")
        return True

    def _copia(self):
        try:
            ok = self.backup()
        except (OSError, ValueError):
            ok = False
        if not ok:
            return self._fine(False, "copia", tr("Non riesco a fare la copia di sicurezza delle impostazioni della "
                                                 "scheda: non scrivo niente."))
        self.storia.append("copia")
        self._scrivi(100)

    # ------------------------------------------------------------ 5-6
    def _scrivi(self, n):
        k = n - 100
        manca = mancanti(self.ctl, self.profile, self.rotativo())
        if manca:
            return self._annulla("condizioni", tr("Mi fermo: manca «{0}».", manca[0]))
        voluto = self.nuovi[k]
        if abs(voluto - (self._valore(n) or 0.0)) <= TOLL:  # già quello: niente da scrivere su questo asse
            return self._prossimo(n)
        self.progresso.emit(tr("Scrivo ${0}={1:.3f}…", n, voluto))
        self._err = None
        self._riga = CA.comando("XY"[k], voluto)
        self._aspetta("risposta", T_RISPOSTA, n=n, tag=f"ask:assi-{'xy'[k]}")
        self.storia.append(self._riga)
        self.ctl.send_line(self._riga, tag=f"ask:assi-{'xy'[k]}")

    def _errore(self, code, text, line):
        if self._attesa and self._attesa[0] in ("risposta", "ritorno") and str(line).strip() == getattr(self, "_riga", ""):
            self._err = (code, text)

    def _risposta(self, tag, ok, _data):
        if not self._attesa or self._attesa[0] not in ("risposta", "ritorno") or tag != self._attesa[1]["tag"]:
            return
        tipo, d = self._attesa
        self._timer.stop()
        self._attesa = None
        n = d["n"]
        if tipo == "ritorno":
            if not ok:
                return self._ritorno_fallito()
            return self._leggi(f"ritorno:{n}")
        if not ok:
            code, text = self._err or (0, "")
            return self._annulla("rifiutata", tr("La scheda ha rifiutato ${0} (error:{1} {2}).", n, code, text))
        self.scritti.append((n, self.attesi[n - 100]))
        self._leggi(f"riletto:{n}")

    def _dopo_rilettura(self, n):
        voluto, letto = self.nuovi[n - 100], self._valore(n)
        if not CA.scritto(voluto, letto):
            return self._annulla("non_cambiato", tr("La scheda ha risposto «ok» ma ${0} non è cambiato ({1}).", n, letto))
        self.storia.append(f"riletto {n}")
        self._prossimo(n)

    def _prossimo(self, n):
        if n == 100:
            return self._scrivi(101)
        self._profilo()

    # ------------------------------------------------------------ ritorno ai valori di prima
    def _annulla(self, codice, msg):
        self._msg_annulla = (codice, msg)
        self._da_tornare = [s for s in self.scritti if s[0] == 100] if any(s[0] == 100 for s in self.scritti) else []
        # (Y non è mai scritta prima di X: se X è scritta e Y no, si rimette X)
        if not self.ctl.connected or not self._da_tornare:
            if self._da_tornare:
                return self._ritorno_fallito()
            return self._fine(False, codice, msg + " " + tr("Nella scheda non è cambiato niente."))
        n, vecchio = self._da_tornare[0]
        self._riga = CA.comando("X", vecchio)
        self.storia.append("ritorno " + self._riga)
        self._aspetta("ritorno", T_RISPOSTA, n=n, tag="ask:assi-ritorno")
        self.ctl.send_line(self._riga, tag="ask:assi-ritorno")

    def _dopo_ritorno(self, n):
        vecchio = dict(self._da_tornare)[n]
        if not CA.scritto(vecchio, self._valore(n)):
            return self._ritorno_fallito()
        codice, msg = self._msg_annulla
        self._fine(False, codice, msg + " " + tr("Ho rimesso ${0} com'era: nella scheda non è cambiato niente.", n))

    def _ritorno_fallito(self):
        codice, msg = getattr(self, "_msg_annulla", ("ritorno_fallito", ""))
        righe = " ".join(CA.comando("XY"[n - 100], v) for n, v in self.scritti)
        self._fine(False, "ritorno_fallito", (msg + " " if msg else "") + tr(
            "Non sono riuscito a rimettere i valori di prima: scrivili tu nella console, uno alla volta: {0}", righe))

    # ------------------------------------------------------------ 7-8
    def _profilo(self):
        p = self.profile
        p.steps_x, p.steps_y = self.nuovi
        raw = dict(getattr(p, "raw_settings", None) or {})
        raw["100"], raw["101"] = f"{self.nuovi[0]:.3f}", f"{self.nuovi[1]:.3f}"
        p.raw_settings = raw
        if self.ripristina:
            p.axis_cal, p.axis_redo = {}, []
        else:
            p.axis_cal = dict(self.cal) if self.cal else {
                "quando": datetime.now().isoformat(timespec="seconds"), "prima": list(self.attesi),
                "dopo": list(self.nuovi),
                "correzione": [round(b / a - 1.0, 6) for a, b in zip(self.attesi, self.nuovi)]}
            p.axis_redo = list(self.redo)
        try:
            self.salva_profilo()
        except OSError:
            pass  # i valori sono nella scheda; il profilo si riallinea alla prossima lettura
        self.storia.append("profilo")
        if not getattr(p, "homing", True):
            return self._fine(True, "ok", tr("Fatto: valori scritti e riletti."))
        self.progresso.emit(tr("Valori scritti: rifaccio l'homing…"))
        self.ctl.homed = False  # la posizione non è più garantita (come grbl.py dopo un reset in movimento)
        self.ctl.homed_changed.emit(False, getattr(self.ctl, "negative_space", None))
        self._aspetta("homing", T_MOTO)
        self.storia.append("homing")
        if not self.ctl.home():
            self._timer.stop()
            self._attesa = None
            return self._fine(True, "homing", tr("I valori nuovi sono scritti, ma l'homing non è partito: fallo "
                                                 "prima di lavorare."))

    def _homed(self, ok, _neg=None):
        if self._attesa and self._attesa[0] == "homing" and ok:
            self._timer.stop()
            self._attesa = None
            self._fine(True, "ok", tr("Fatto: valori scritti, riletti, homing rifatto."))

    # ------------------------------------------------------------ fine, tempo scaduto, scollegata
    def _scaduto(self):
        tipo = self._attesa[0] if self._attesa else ""
        self._attesa = None
        if tipo == "homing":
            return self._fine(True, "homing", tr("I valori nuovi sono scritti, ma l'homing non è finito in tempo: "
                                                 "fallo prima di lavorare."))
        if tipo == "zero":
            return self._fine(False, "zero", tr("La testa non è tornata al punto di partenza: non scrivo niente."))
        if tipo == "lettura" and not self.scritti:
            return self._fine(False, "lettura", tr("La scheda non ha mandato le impostazioni in tempo: non scrivo niente."))
        if tipo == "ritorno":
            return self._ritorno_fallito()
        # senza risposta non si sa se il valore è stato preso: non si dice «niente è cambiato» e non si manda altro
        # (la riga è ancora in attesa nella coda della scheda)
        righe = f"{CA.comando('X', self.attesi[0])} {CA.comando('Y', self.attesi[1])}"
        self._fine(False, "nessuna_risposta", tr(
            "La scheda non ha risposto in tempo: non so se il valore è stato preso. Prima di lavorare scollega e "
            "ricollega la macchina e controlla $100 e $101 (Leggi dalla macchina). I valori di prima erano: {0}", righe))

    def _collegamento(self, collegata, *_a):
        if collegata or not self.occupato:
            return
        self._timer.stop()
        self._attesa = None
        if self.scritti:
            self._msg_annulla = ("scollegata", tr("La macchina si è scollegata a metà."))
            return self._ritorno_fallito()
        self._fine(False, "scollegata", tr("La macchina si è scollegata: nella scheda non è cambiato niente."))

    def _fine(self, ok, codice, msg):
        self._timer.stop()
        self._attesa = None
        self.occupato = False
        self.storia.append("fine " + codice)
        self.finito.emit(bool(ok), codice, msg)
        return ok
