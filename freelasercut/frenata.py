# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Arresto degli spostamenti a mano ($J=): una frenata sola per ogni movimento vero (0.24.0).

Rapporto E8E3 (MicheleM, GRBL 1.1h, frecce in «Continuo»): dopo tre o quattro clic veloci la scheda dice Idle, non
risponde più «ok» e riparte solo scollegandola. In GRBL 1.1 (protocol.c, protocol_exec_rt_system) l'arresto del jog
(0x85) si accetta se la scheda è in Jog ma si esegue dopo: se nel frattempo il movimento è finito la scheda resta
sospesa, e le righe non le legge più. Con i clic veloci partiva un secondo 0x85 mentre la testa frenava già per il primo.

Regole, uguali per frecce, joystick, telefono, contorno e calibrazioni:
1. uno 0x85 per ogni movimento partito davvero: si manda dopo l'«ok» della riga $J= (GRBL risponde quando il movimento è
   già in Jog), al più tardi dopo ATTESA_OK_S; mentre la testa frena non se ne manda un altro;
2. finché la scheda non dice di essere ferma nessuna riga $J= nuova parte: aspetta in coda, e se viene rilasciata prima si
   toglie dalla coda, senza un altro 0x85;
3. se una riga $J= resta senza «ok» con la scheda in Idle da BLOCCATA_S, lo si dice (jog_stuck): la persona può premere
   «Sblocca» (reset). Mai da soli, e mai «~»: farebbe partire le righe rimaste nella memoria della scheda.
"""
import threading
import time


# pezzetti del joystick: durano un ventesimo di secondo. L'arresto parte subito, senza aspettare l'«ok» dell'ultimo: se quel
# pezzetto comincia dopo, finisce da solo
CORTI = ("joy",)


def is_jog(cmd):
    return cmd.line.startswith("$J=")


class Frenata:
    ATTESA_OK_S = 0.25  # senza «ok» entro questo tempo l'arresto parte lo stesso: la testa non deve proseguire
    RIPETI_S = 1.5  # ancora in Jog senza rallentare dopo questo tempo: l'arresto non è stato preso, si ripete
    BLOCCATA_S = 2.0

    def __init__(self, ctl):
        self.ctl = ctl
        self._lock = threading.RLock()
        self.azzera()

    def azzera(self):
        """Code svuotate (reset, scollegamento): non c'è più niente da fermare."""
        with self._lock:
            self.attiva = False  # arresto chiesto e scheda non ancora ferma
            self._aspetta_ok = False
            self._t_invio = 0.0
            self._t_ok = 0.0
            self._feed = None
            self._pos = None
            self._ferma = False  # due stati di fila in Idle nella stessa posizione, dopo l'ultimo «ok»
            self.bloccata = False  # detto alla persona che la scheda non risponde
            self._giro = getattr(self, "_giro", 0) + 1

    # ------------------------------------------------------------- chiesto da chi muove
    def ferma(self, tag=None):
        """Ferma lo spostamento in corso e toglie quelli non ancora mandati (solo quelli con `tag`, se c'è)."""
        ctl = self.ctl
        with ctl._lock:
            for c in [c for c in ctl._pending if (c.tag == tag if tag is not None else is_jog(c))]:
                ctl._pending.remove(c)
            in_viaggio = any(is_jog(c) for c in ctl._inflight)
        with self._lock:
            if self.attiva:
                return  # sta già frenando
            if in_viaggio and tag not in CORTI:
                self.attiva = self._aspetta_ok = True
                self._t_invio = 0.0
                giro = self._giro
                t = threading.Timer(self.ATTESA_OK_S, self._tardi, args=(giro,))
                t.daemon = True
                t.start()
            elif not self._ferma:
                self._manda()

    def _manda(self):
        self.attiva = True
        self._t_invio = time.time()
        self._feed = None
        self.ctl.realtime(0x85)

    def _tardi(self, giro):
        with self._lock:
            if giro == self._giro and self.attiva and self._aspetta_ok and not self._t_invio:
                self._manda()

    # ------------------------------------------------------------- dal filo di lettura
    def trattiene(self, cmd):
        """La riga deve aspettare che la testa sia ferma?"""
        return self.attiva and is_jog(cmd)

    def risposta(self, cmd, ok):
        """La scheda ha risposto a una riga."""
        if not is_jog(cmd):
            return
        with self._lock:
            self.bloccata = False
            if ok:
                self._t_ok = time.time()
                self._ferma, self._pos = False, None
            if not (self.attiva and self._aspetta_ok):
                return
            with self.ctl._lock:
                altre = any(is_jog(c) for c in self.ctl._inflight)
            self._aspetta_ok = altre
            if ok:
                self._manda()
            elif not altre and not self._t_invio:
                self.attiva = False  # rifiutata: non si è mosso niente

    def stato(self, st):
        """Uno stato nuovo della scheda. -> True se le righe trattenute possono ripartire."""
        s = str(st.get("state", ""))
        now = time.time()
        with self._lock:
            pos = tuple(st.get("MPos") or ()) or None
            self._ferma = s == "Idle" and pos is not None and pos == self._pos
            self._pos = pos if s == "Idle" else None
            libera = False
            if self.attiva and not self._aspetta_ok:
                if not s.startswith("Jog"):
                    self.attiva = False
                    libera = True
                else:
                    feed = float(st.get("feed") or 0.0)
                    rallenta = self._feed is not None and feed < self._feed * 0.95
                    self._feed = feed
                    if now - self._t_invio > self.RIPETI_S and not rallenta:
                        self._manda()
            self._bloccata(s, now)
            return libera

    def _bloccata(self, s, now):
        if s != "Idle" or self.bloccata:
            return
        ctl = self.ctl
        with ctl._lock:
            c = ctl._inflight[0] if ctl._inflight else None
            if c is None or not is_jog(c) or not c.t or now - max(c.t, ctl.last_reply) < self.BLOCCATA_S:
                return
        self.bloccata = True
        ctl.note.emit("la scheda è in Idle ma non risponde più agli spostamenti ($J= senza «ok»)")
        ctl.jog_stuck.emit()
