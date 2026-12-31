# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Tempo che manca alla fine del lavoro (0.23.5, Deborah K.: «il tempo rimanente salta su e giù»).

Fino alla 0.23.4 il tempo rimanente era «tempo trascorso / righe fatte × righe che mancano», ricalcolato a ogni
risposta della scheda. Le righe però durano tempi molto diversi (un taglio lungo contro un puntino di una foto), le
risposte arrivano a raffiche (la scheda ne accetta molte insieme finché il suo buffer è libero) e il tempo in pausa
contava come lavoro: il numero saltava su e giù di continuo.

Ora:
- ogni riga pesa quanto la stima del suo tempo (la stessa del «Tempo stimato», con accelerazioni e velocità della
  macchina: `gcode_preview.parse`, `seg_times` e `seg_line`); senza stima (prove, file senza anteprima) si contano
  le righe come prima;
- il rapporto fra tempo vero e tempo stimato si misura sul lavoro fatto, partendo dalla stima (che vale per i primi
  secondi) e passando via via a quello misurato;
- il tempo in pausa non conta;
- senza stima (0.23.15) il ritmo delle righe si misura sulla seconda metà di quelle fatte: l'avvio (la testa che va
  sul punto di una ripresa) non entra nel conto;
- il numero mostrato scende di un secondo al secondo e si corregge piano verso il calcolo (costante TAU_S; al massimo
  MAX_RATE secondi al secondo verso l'alto, MAX_RATE_GIU verso il basso): non salta a ogni risposta e non risale
  mai, scende solo più piano o più in fretta; se però è molto sopra il calcolo (0.23.15: più della metà, e più di
  un minuto) scende senza quel limite, perché è sbagliato e non un'oscillazione;
  in pausa resta fermo; arrotondato (5 s sotto il minuto, 10 s sotto i 10 minuti, poi al minuto).
- 1.0 (Schivo): le righe confermate ma ancora nella coda della scheda non sono fatte. Prima se ne toglievano sempre 15, e
  confermata l'ultima il numero andava a zero: con una scheda da 127 posti, o con pochi tagli lunghi, restava 0:00 per
  minuti. Ora vale la coda dichiarata dalla scheda, e dentro la coda si va avanti con il tempo (vedi JobClock._punto).
Nessuna dipendenza da Qt: lo usa il controllo della scheda (`grbl.py`), da due fili (lettura e interfaccia).
"""
import math
import threading
import time
from bisect import bisect_right

PRIOR_S = 10.0  # peso della stima all'inizio, in secondi stimati
TAU_S = 10.0  # tempo con cui il numero mostrato segue il calcolo
MAX_RATE = 0.75  # correzione verso l'alto, in secondi al secondo: il numero scende più piano ma non risale
MAX_RATE_GIU = 3.0  # correzione verso il basso: può scendere fino a 4 s al secondo (lavoro più veloce della stima)
MIN_RIGHE_SENZA_STIMA = 20  # senza stima: righe da vedere prima di dire un tempo (come prima)
# 0.23.15 (rapporto 111C, Thor): senza stima il ritmo si misura sulla seconda metà delle righe fatte, non dall'inizio
# (vedi JobClock._ritmo); servono almeno queste righe e questi secondi di lavoro dopo il punto di misura
MIN_RIGHE_DOPO = 10
MIN_S_DOPO = 5.0
# 0.23.15: se il numero mostrato supera il calcolo di più di SCARTO × calcolo + SCARTO_S secondi non è un'oscillazione,
# è sbagliato: scende verso il calcolo senza il limite di MAX_RATE_GIU (resta la levigatura di TAU_S)
SCARTO = 0.5
SCARTO_S = 60.0
# La scheda conferma una riga quando entra nel suo buffer, non quando è fatta: le ultime righe confermate (circa quante
# ne tiene il buffer di GRBL) sono ancora da fare. Con i tagli lunghi sono parecchi secondi.
RIGHE_NEL_BUFFER = 15
CODA_MAX = 250  # più posti di così non se ne sono visti
CODA_S = 2.0  # 1.0: la coda vera si misura nei primi secondi, quando la scheda accetta righe più in fretta di come le fa


class JobClock:
    def __init__(self, total, now=None, coda=None):
        """coda (1.0): posti nella coda dei movimenti dichiarati dalla scheda (None: quella di GRBL)."""
        self.total = max(0, int(total))
        try:
            self.coda = min(max(int(coda or 0), RIGHE_NEL_BUFFER), CODA_MAX)
        except (TypeError, ValueError):
            self.coda = RIGHE_NEL_BUFFER
        self._piena = None  # 1.0: righe che la scheda ha davvero tenuto in coda (misurate, vedi _punto; None: non si sa)
        self._visto = 0  # righe confermate all'ultima misura del rapporto
        self._rapporto = 1.0  # 1.0: tempo vero / stimato per il tempo che manca (vedi _punto)
        self._ritmo_u = None  # senza stima: ultimo ritmo misurato, e tempo di lavoro all'ultima riga confermata
        self._t_tutte = None
        self._cum = None  # secondi stimati cumulati per riga (indice = riga pulita), o None
        self._lock = threading.Lock()
        self.done = 0
        self.active = 0.0  # secondi di lavoro, senza le pause
        self.paused = False
        self._last = time.monotonic() if now is None else now
        self._shown = None
        self._shown_t = None
        self._ratio = None  # 0.23.12: ultimo rapporto tempo vero / stimato misurato con la coda piena (executing)
        self._punti = []  # 0.23.15: senza stima, (secondi di lavoro, righe fatte) a ogni raddoppio delle righe fatte
        self._base = 0  # 0.23.15: punto da cui si misura il ritmo (0: ancora nessuno)
        self._exec = 0  # 0.23.12: riga in esecuzione più avanti detta finora (un lavoro non torna indietro)

    # ------------------------------------------------------------------ dati
    def set_estimate(self, cum):
        """cum: sequenza (anche numpy) dei secondi stimati cumulati, uno per riga mandata. Ignorata se non torna."""
        try:
            n = len(cum)
            last = float(cum[-1]) if n else 0.0
        except (TypeError, ValueError, IndexError):
            return False
        if n != self.total or not (last > 0.0) or not math.isfinite(last):
            return False
        with self._lock:
            self._cum = cum
        return True

    @property
    def has_estimate(self):
        return self._cum is not None

    def tick(self, now=None, paused=None):
        """Fa avanzare il tempo di lavoro (non in pausa). paused: nuovo stato, se noto."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if not self.paused:
                self.active += max(0.0, now - self._last)
            self._last = now
            if paused is not None:
                self.paused = bool(paused)

    def progress(self, done):
        with self._lock:
            self.done = max(0, min(int(done), self.total))

    # ------------------------------------------------------------------ calcolo
    def _est(self, n):
        if n <= 0:
            return 0.0
        return float(self._cum[min(n, self.total) - 1])

    def raw_left(self, now=None):
        """Secondi che mancano secondo i dati di adesso (senza la levigatura), o None se ancora non si sa."""
        self.tick(now)
        with self._lock:
            n = self.done
            if self._cum is not None:
                # finché il lavoro è in corso non si dice zero: la macchina può essere più lenta della stima
                return max(1.0, (self._est(self.total) - self._punto(n)) * self._rapporto)
            if n < MIN_RIGHE_SENZA_STIMA or self.active <= 0:
                return None
            fatte = max(1, n - self.coda)
            if n >= self.total:  # tutte confermate: restano quelle in coda, al ritmo misurato fin qui
                if self._t_tutte is None:
                    self._t_tutte = self.active
                if self._ritmo_u is None:
                    return None
                return max(0.0, self._ritmo_u * (self.total - fatte) - (self.active - self._t_tutte))
            ritmo = self._ritmo(fatte)
            if ritmo is None:
                return None
            self._ritmo_u = ritmo
            return max(0.0, ritmo * (self.total - fatte))

    def _punto(self, n):
        """1.0: secondi stimati già eseguiti davvero, con n righe confermate. Aggiorna anche _rapporto.

        La testa non può essere oltre l'ultima riga confermata, né più indietro di quante righe tiene la coda: due limiti
        certi per il punto, e quindi per il rapporto fra tempo vero e stimato. Quante righe siano davvero in coda non si
        può credere alla scheda (chi ne dichiara 63 può riempirne 20): si contano nei primi secondi, sono quelle
        confermate che non ha avuto il tempo di fare (se sono troppo corte per dirlo, vale la coda dichiarata). Da lì, a ogni conferma nuova il punto è una coda più indietro e il
        rapporto si misura; se la coda fosse più corta i due limiti lo tengono a posto. Fra una conferma e l'altra, e dopo
        l'ultima, si va avanti con il tempo di lavoro. Si chiama con il lucchetto preso."""
        w = min(PRIOR_S, 0.2 * self._est(self.total))
        if self.active <= CODA_S and self._est(n) > 3.0 * self.active + 1.0:
            tenute = min(n - bisect_right(self._cum, 2.0 * self.active), CODA_MAX)
            self._piena = max(self._piena or RIGHE_NEL_BUFFER, tenute)
            self.coda = max(self.coda, self._piena)
        lo, hi = self._est(n - self.coda), self._est(n)
        vero = self.active + w
        if n != self._visto:
            self._visto = n
            coda = self._piena or self.coda
            if coda < n < self.total:
                self._rapporto = vero / (self._est(n - coda) + w)
        self._rapporto = max(vero / (hi + w), min(self._rapporto, vero / (lo + w)))
        return max(lo, min(hi, vero / self._rapporto - w))

    def _ritmo(self, fatte):
        """Senza stima: secondi per riga, misurati sulla seconda metà delle righe fatte finora. None: troppo presto.

        Fino alla 0.23.14 era «tempo di lavoro / righe fatte» dall'inizio. Le prime righe però non sono il lavoro:
        una ripresa comincia portando la testa sul punto (secondi) e solo dopo la scheda conferma le righe che le
        stanno nella coda. Rapporto 111C: 3 s per 5 righe, per le 727 000 che mancavano = 121 ore, mostrate a una
        ripresa da un'ora e mezza; e il numero, che scende al più di MAX_RATE_GIU, ci avrebbe messo 30 ore a
        tornare giusto. Ora a ogni raddoppio delle righe fatte si segna un punto (secondi di lavoro, righe) e il
        ritmo si misura dal punto più recente che sta a metà strada o prima. Il primo punto non si usa mai (è
        l'avvio); un punto vale quando dopo di lui ci sono MIN_RIGHE_DOPO righe e MIN_S_DOPO secondi, e finché il
        punto nuovo non vale si tiene quello di prima (il numero, una volta comparso, non sparisce).
        Si chiama con il lucchetto preso."""
        p = self._punti
        if not p or fatte >= 2 * p[-1][1]:
            p.append((self.active, fatte))
        for k in range(len(p) - 1, max(0, self._base), -1):  # dal più recente; mai il primo, mai più indietro
            t0, f0 = p[k]
            if 2 * f0 <= fatte:
                if fatte - f0 >= MIN_RIGHE_DOPO and self.active - t0 >= MIN_S_DOPO:
                    self._base = k
                break
        if self._base <= 0:
            return None
        t0, f0 = p[self._base]
        return (self.active - t0) / (fatte - f0)

    def left(self, now=None):
        """Secondi che mancano da mostrare: scendono di un secondo al secondo e si correggono piano. None: non si sa."""
        now = time.monotonic() if now is None else now
        raw = self.raw_left(now)
        with self._lock:
            if raw is None:
                return None
            if self._shown is None:
                self._shown, self._shown_t = raw, now
                return raw
            dt = max(0.0, now - self._shown_t)
            self._shown_t = now
            if self.paused:  # in pausa il numero resta fermo (la scheda intanto può ancora riempire il suo buffer)
                return self._shown
            pred = self._shown - dt
            a = 1.0 - math.exp(-dt / TAU_S)
            giu = MAX_RATE_GIU * dt
            if pred - raw > SCARTO * raw + SCARTO_S:  # 0.23.15: molto sopra il calcolo: è sbagliato, non oscilla
                giu = float("inf")
            self._shown = max(min(raw, 1.0), pred + max(-giu, min(MAX_RATE * dt, a * (raw - pred))))
            if self.done >= self.total:
                self._shown = min(self._shown, raw + 5.0)
            return self._shown


    def executing(self, now=None, buffer=RIGHE_NEL_BUFFER + 1):
        """0.23.12 (segno del livello in incisione): indice, fra le righe mandate, di quella che la macchina sta
        eseguendo adesso. È una stima con due limiti certi: non può essere oltre l'ultima riga confermata, e non può
        essere più indietro di `buffer` righe (la scheda conferma una riga quando entra nella sua coda dei movimenti,
        che tiene al più buffer − 1 blocchi). Dentro questi limiti decide il tempo: tempo di lavoro (senza pause)
        diviso per il rapporto fra tempo vero e stimato, cercato fra i tempi cumulati delle righe. Con i lavori fitti
        (foto) i due limiti distano millisecondi; con poche righe lunghe (tre quadrati) tutte le righe sono confermate
        subito e senza il tempo il segno salterebbe all'ultimo livello. -> indice, o None se non c'è ancora niente."""
        self.tick(now)
        with self._lock:
            n = min(self.done, self.total)
            if self.total <= 0 or n <= 0:
                return None
            hi = n - 1
            lo = max(0, n - max(1, int(buffer)))
            if self._cum is None:
                self._exec = max(self._exec, lo)
                return self._exec
            tot = self._est(self.total)
            if n < self.total:  # la scheda sta ancora ricevendo: la sua coda è piena, il rapporto si può misurare
                # il peso della stima iniziale qui si spegne man mano che c'è lavoro misurato: tenuto fisso (come nel
                # tempo che manca, dove serve a non far saltare il numero) con una macchina più lenta della stima
                # lascerebbe il segno sempre qualche secondo avanti
                fatto = self._est(n - RIGHE_NEL_BUFFER)
                w = max(0.0, min(PRIOR_S, 0.2 * tot) - fatto)
                self._ratio = (self.active + w) / (fatto + w) if fatto + w > 0 else 1.0
            ratio = self._ratio if self._ratio and self._ratio > 0 else 1.0
            t = self.active / ratio
            a, b = lo, hi  # prima riga, fra lo e hi, che finisce dopo l'istante t
            while a < b:
                m = (a + b) // 2
                if float(self._cum[m]) > t:
                    b = m
                else:
                    a = m + 1
            self._exec = min(hi, max(self._exec, a))  # mai indietro: il conto oscilla di una riga sul confine
            return self._exec


def cumulative_from_preview(preview, raw_index, shift=0):
    """Secondi stimati cumulati per ogni riga mandata. preview: `gcode_preview.parse` delle righe originali;
    raw_index: per ogni riga mandata, la sua posizione fra le righe originali. -> array numpy o None.
    shift (0.23.12): il programma mandato è «preambolo + coda» del lavoro della stima (ripresa): riga del lavoro =
    riga del programma − shift; le righe del preambolo valgono zero secondi."""
    try:
        import numpy as np

        times = getattr(preview, "seg_times", None)
        lines = getattr(preview, "seg_line", None)
        if times is None or lines is None or len(times) != len(lines) or not len(raw_index):
            return None
        idx = np.asarray(raw_index, dtype=np.int64) - int(shift or 0)
        fuori = idx < 0
        idx = np.where(fuori, 0, idx)
        n_raw = int(max(int(idx.max()) + 1, int(lines.max()) + 1 if len(lines) else 0))
        per_raw = np.bincount(np.asarray(lines, dtype=np.int64), weights=np.asarray(times, dtype=np.float64),
                              minlength=n_raw)
        cum = np.cumsum(np.where(fuori, 0.0, per_raw[idx]))
        if not len(cum) or not (cum[-1] > 0):
            return None
        return cum
    except Exception:  # noqa: BLE001 — una stima che non torna non deve mai fermare un lavoro
        return None


def round_left(sec):
    """Arrotondamento per lo schermo: 5 s sotto il minuto, 10 s sotto i 10 minuti, poi al minuto."""
    sec = max(0.0, float(sec))
    if sec < 60:
        return int(math.ceil(sec / 5.0) * 5)
    if sec < 600:
        return int(round(sec / 10.0) * 10)
    return int(round(sec / 60.0) * 60)
