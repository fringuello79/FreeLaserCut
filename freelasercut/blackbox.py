# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.6: scatola nera dell'invio del lavoro.

Perché (rapporto FLC-20261128-1439-FEF1, Evoluzione2, «foto Stella»): il rapporto all'assistenza segnava i tempi una
riga ogni 200 e li prendeva dalla finestra, non dal filo che parla con la scheda. Con quei dati non si capiva se la
scheda restava senza righe, né per quanto, né per colpa di chi. La scatola nera segna i momenti veri, nel filo che
manda e riceve: ogni riga mandata, ogni risposta, quante righe erano in viaggio, lo stato che la scheda dichiara, i
momenti in cui la finestra è rimasta ferma, e (K40) le chiusure del lavoro fatte dal ponte.

Che cosa NON registra: il testo del G-code, il disegno, le foto, i nomi dei file. Solo numeri di riga, lunghezze in
byte e tempi.

Peso: una chiamata costa meno di un microsecondo di lavoro e un lucchetto mai conteso; gli eventi stanno in vettori
compatti (17 byte l'uno) e oltre MAX_EVENTS si buttano i più vecchi (i conteggi restano di tutto il lavoro).
Nessuna dipendenza da Qt: si prova da sola.
"""
import array
import collections
import threading
import time

SENT, ACK, ERR, STATUS, MARK, START, END = 1, 2, 3, 4, 5, 6, 7
KINDS = {SENT: "manda", ACK: "ok", ERR: "errore", STATUS: "stato", MARK: "nota", START: "inizio", END: "fine"}
MAX_EVENTS = 400_000  # circa 7 MB in memoria; un lavoro da 150 000 righe ci sta intero
CSV_EVENTS = 250_000  # nel rapporto vanno al massimo gli ultimi (il rapporto ha un tetto di peso)
# soglie (secondi) dei contatori: tempo fra una riga mandata e la successiva, tempo di reazione del programma
GAPS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0)
STATES = ("Idle", "Run", "Hold", "Jog", "Alarm", "Door", "Check", "Home", "Sleep")
_STATE_N = {s: i + 1 for i, s in enumerate(STATES)}
# note conosciute (le altre prendono un numero man mano; l'elenco finisce nel file)
MARKS = ["finestra_ferma_ms", "pausa_persona", "ripresa_persona", "pausa", "ripresa", "reset", "allarme",
         "k40_raster_entra", "k40_raster_esce", "k40_chiuso_silenzio_ms", "k40_fine", "k40_errore", "k40_pausa",
         "k40_ripresa", "k40_reset"]


def _hist():
    return [0] * (len(GAPS) + 1)


def _put(h, v):
    for i, g in enumerate(GAPS):
        if v < g:
            h[i] += 1
            return
    h[-1] += 1


class BlackBox:
    """Una per controllore. Tutti i metodi si possono chiamare da qualsiasi filo."""

    def __init__(self, clock=time.perf_counter, max_events=MAX_EVENTS):
        self._clock = clock
        self._max = int(max_events)
        self._lock = threading.Lock()
        self.on = True
        self._marks = list(MARKS)
        self._reset(0, 0, {})
        self.active = False

    # ------------------------------------------------------------------ registrazione
    def _reset(self, total, window, info):
        self._t = array.array("d")
        self._k = array.array("B")
        self._a = array.array("i")
        self._b = array.array("i")
        self._c = array.array("i")
        self.dropped = 0
        self.t0 = self._clock()
        self.wall0 = time.time()
        self.total, self.window, self.info = int(total), int(window or 0), dict(info or {})
        self._flight = collections.deque()  # tempi di invio delle righe non ancora confermate
        self._last_sent = None
        self._last_ack = None
        self._ack_pending_gap = False
        s = self.stats = {
            "mandate": 0, "confermate": 0, "errori": 0, "byte": 0, "stati": 0,
            "in_viaggio_max": 0, "in_viaggio_byte_max": 0, "in_viaggio_somma": 0,
            "risposta_max_s": 0.0, "risposta_somma_s": 0.0, "risposta": _hist(),
            "fra_invii_max_s": 0.0, "fra_invii": _hist(),
            "reazione_max_s": 0.0, "reazione": _hist(),
            "ferma_in_lavoro": 0, "buffer_vuoto": 0, "blocchi_liberi_max": 0, "rx_liberi_max": 0,
            "buffer_dichiarato": False, "finestra_ferma_n": 0, "finestra_ferma_s": 0.0, "note": {},
            "durata_s": 0.0, "finito": None,
        }
        self._first_ack_t = None
        return s

    def _add(self, t, k, a=0, b=0, c=0):
        if len(self._t) >= self._max:  # via la metà più vecchia, in un colpo (raro)
            n = self._max // 2
            for arr in (self._t, self._k, self._a, self._b, self._c):
                del arr[:n]
            self.dropped += n
        self._t.append(t)
        self._k.append(k)
        self._a.append(a)
        self._b.append(b)
        self._c.append(c)

    def start(self, total, window=0, **info):
        """Un lavoro parte: total righe, window byte che il programma tiene in viaggio; info va nel file (porta,
        versione, scheda riconosciuta…: niente dati della persona)."""
        if not self.on:
            return
        with self._lock:
            self._reset(total, window, info)
            self.active = True
            self._add(0.0, START, int(total), int(window or 0))

    def sent(self, index, nbytes, inflight_lines, inflight_bytes=0):
        """Una riga del lavoro è appena stata scritta sulla porta."""
        if not self.active:
            return
        now = self._clock()
        with self._lock:
            t = now - self.t0
            s = self.stats
            s["mandate"] += 1
            s["byte"] += nbytes
            s["in_viaggio_somma"] += inflight_lines
            if inflight_lines > s["in_viaggio_max"]:
                s["in_viaggio_max"] = inflight_lines
            if inflight_bytes > s["in_viaggio_byte_max"]:
                s["in_viaggio_byte_max"] = inflight_bytes
            if self._last_sent is not None:
                g = now - self._last_sent
                _put(s["fra_invii"], g)
                if g > s["fra_invii_max_s"]:
                    s["fra_invii_max_s"] = g
            if self._ack_pending_gap and self._last_ack is not None:
                # tempo fra una risposta della scheda e la riga che il programma manda dopo: la reazione del programma
                g = now - self._last_ack
                _put(s["reazione"], g)
                if g > s["reazione_max_s"]:
                    s["reazione_max_s"] = g
                self._ack_pending_gap = False
            self._last_sent = now
            self._flight.append(now)
            self._add(t, SENT, int(index), int(nbytes), int(inflight_lines))

    def acked(self, index, ok=True, inflight_lines=0):
        """La scheda ha risposto a una riga del lavoro («ok» o «error»)."""
        if not self.active:
            return
        now = self._clock()
        with self._lock:
            s = self.stats
            s["confermate" if ok else "errori"] += 1
            if self._flight:
                d = now - self._flight.popleft()
                s["risposta_somma_s"] += d
                _put(s["risposta"], d)
                if d > s["risposta_max_s"]:
                    s["risposta_max_s"] = d
            self._last_ack = now
            self._ack_pending_gap = True
            if self._first_ack_t is None:
                self._first_ack_t = now
            self._add(now - self.t0, ACK if ok else ERR, int(index), 0, int(inflight_lines))

    def status(self, state, buffer=None, pending=True):
        """Un report di stato della scheda durante il lavoro. buffer: [blocchi liberi, byte liberi] se la scheda li
        dichiara (campo «Bf:»). pending: ci sono ancora righe da mandare o in viaggio."""
        if not self.active:
            return
        now = self._clock()
        with self._lock:
            s = self.stats
            s["stati"] += 1
            name = str(state or "").split(":")[0]
            blocks = rx = -1
            if buffer and len(buffer) >= 1:
                s["buffer_dichiarato"] = True
                blocks = int(buffer[0])
                rx = int(buffer[1]) if len(buffer) > 1 else -1
                if blocks > s["blocchi_liberi_max"]:
                    s["blocchi_liberi_max"] = blocks
                if rx > s["rx_liberi_max"]:
                    s["rx_liberi_max"] = rx
                # tutti i blocchi liberi a lavoro in corso = la scheda non ha niente da fare (è rimasta a secco)
                if pending and self._first_ack_t is not None and blocks >= max(s["blocchi_liberi_max"] - 1, 1) \
                        and name in ("Run", "Idle"):
                    s["buffer_vuoto"] += 1
            if pending and name == "Idle" and self._first_ack_t is not None:
                s["ferma_in_lavoro"] += 1
            self._add(now - self.t0, STATUS, _STATE_N.get(name, 0), blocks, rx)

    def mark(self, kind, value=0, extra=0):
        """Un fatto da mettere sulla linea del tempo (finestra ferma, pausa, chiusure del ponte K40…)."""
        if not self.active:
            return
        now = self._clock()
        with self._lock:
            kind = str(kind)
            if kind not in self._marks:
                if len(self._marks) >= 250:
                    return
                self._marks.append(kind)
            s = self.stats
            s["note"][kind] = s["note"].get(kind, 0) + 1
            if kind == "finestra_ferma_ms":
                s["finestra_ferma_n"] += 1
                s["finestra_ferma_s"] += max(0, int(value)) / 1000.0
            self._add(now - self.t0, MARK, self._marks.index(kind), int(value), int(extra))

    def end(self, ok=True):
        if not self.active:
            return
        now = self._clock()
        with self._lock:
            self.stats["durata_s"] = now - self.t0
            self.stats["finito"] = bool(ok)
            self._add(now - self.t0, END, 1 if ok else 0)
            self.active = False

    # ------------------------------------------------------------------ lettura
    def has_data(self):
        return len(self._t) > 1

    def summary(self):
        """I numeri del lavoro (dizionario semplice, per il rapporto e per le prove)."""
        with self._lock:
            s = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
                 for k, v in self.stats.items()}
            if self.active:
                s["durata_s"] = self._clock() - self.t0
            s["righe_totali"], s["finestra_byte"] = self.total, self.window
            s["eventi"], s["eventi_buttati"] = len(self._t), self.dropped
            s["info"] = dict(self.info)
        n = max(s["mandate"], 1)
        s["in_viaggio_media"] = round(s["in_viaggio_somma"] / n, 1)
        s["risposta_media_s"] = round(s["risposta_somma_s"] / max(s["confermate"] + s["errori"], 1), 4)
        s["righe_al_secondo"] = round(s["confermate"] / s["durata_s"], 1) if s["durata_s"] > 0 else 0.0
        return s

    def text(self):
        """Il riassunto da leggere (va nel rapporto come «scatola-nera.txt»)."""
        if not self.has_data():
            return ""
        s = self.summary()
        edges = ["< 0,05 s", "0,05–0,1", "0,1–0,25", "0,25–0,5", "0,5–1", "1–2", "≥ 2 s"]

        def h(v):
            return " · ".join(f"{e}: {n}" for e, n in zip(edges, v) if n)

        out = [
            "Scatola nera dell'invio (tempi presi nel filo che parla con la scheda; niente G-code, solo numeri)",
            f"Inizio: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.wall0))} · durata {s['durata_s']:.1f} s"
            f" · finito: {'sì' if s['finito'] else 'no' if s['finito'] is not None else 'in corso'}",
            f"Righe: {s['righe_totali']} nel lavoro · {s['mandate']} mandate · {s['confermate']} confermate · "
            f"{s['errori']} errori · {s['byte']} byte · {s['righe_al_secondo']:g} righe/s in media",
            f"Finestra di invio: {s['finestra_byte']} byte · righe in viaggio: media {s['in_viaggio_media']:g}, "
            f"massimo {s['in_viaggio_max']} ({s['in_viaggio_byte_max']} byte)",
            f"Risposta della scheda a una riga: media {s['risposta_media_s'] * 1000:.0f} ms, massimo "
            f"{s['risposta_max_s']:.2f} s · {h(s['risposta'])}",
            f"Tempo fra una riga mandata e la successiva: massimo {s['fra_invii_max_s']:.2f} s · {h(s['fra_invii'])}",
            f"Reazione del programma (dalla risposta della scheda alla riga dopo): massimo "
            f"{s['reazione_max_s']:.2f} s · {h(s['reazione'])}",
            f"Stati letti: {s['stati']} · scheda ferma (Idle) con righe ancora da fare: {s['ferma_in_lavoro']} volte",
        ]
        if s["buffer_dichiarato"]:
            out.append(f"Buffer dichiarato dalla scheda: blocchi liberi al massimo {s['blocchi_liberi_max']}, byte "
                       f"liberi al massimo {s['rx_liberi_max']} · letture con il buffer dei movimenti vuoto a lavoro "
                       f"in corso: {s['buffer_vuoto']}")
        else:
            out.append("Buffer della scheda: non dichiarato nei report di stato (campo Bf assente)")
        out.append(f"Finestra del programma ferma: {s['finestra_ferma_n']} volte, {s['finestra_ferma_s']:.1f} s in tutto")
        if s["note"]:
            out.append("Note: " + " · ".join(f"{k} × {v}" for k, v in sorted(s["note"].items())))
        if s["info"]:
            out.append("Contesto: " + " · ".join(f"{k} = {v}" for k, v in sorted(s["info"].items())))
        if s["eventi_buttati"]:
            out.append(f"Eventi più vecchi non tenuti: {s['eventi_buttati']} (i conteggi qui sopra li comprendono)")
        return "\n".join(out) + "\n"

    def csv(self, limit=CSV_EVENTS):
        """La linea del tempo, una riga per evento: millisecondi dall'inizio; tipo; tre numeri.
        manda: riga, byte, righe in viaggio · ok/errore: riga, 0, righe in viaggio · stato: stato, blocchi liberi,
        byte liberi (−1 = non dichiarati) · nota: quale, valore, altro."""
        with self._lock:
            n = len(self._t)
            i0 = max(0, n - int(limit))
            t, k, a, b, c = (x[i0:] for x in (self._t, self._k, self._a, self._b, self._c))
            marks = list(self._marks)
            missing = i0 + self.dropped
        head = ["# FreeLaserCut scatola nera v1", "# ms;tipo;a;b;c",
                "# stati: " + ",".join(f"{i + 1}={s}" for i, s in enumerate(STATES)),
                "# note: " + ",".join(f"{i}={m}" for i, m in enumerate(marks))]
        if missing:
            head.append(f"# mancano i primi {missing} eventi")
        rows = [f"{int(round(tt * 1000))};{KINDS.get(kk, kk)};{aa};{bb};{cc}" for tt, kk, aa, bb, cc in zip(t, k, a, b, c)]
        return "\n".join(head + rows) + "\n"


class NoBox:
    """Scatola spenta: stessi metodi, non fa niente."""
    active = False
    on = False

    def start(self, *a, **k): pass
    def sent(self, *a, **k): pass
    def acked(self, *a, **k): pass
    def status(self, *a, **k): pass
    def mark(self, *a, **k): pass
    def end(self, *a, **k): pass
    def has_data(self): return False
    def text(self): return ""
    def csv(self, *a, **k): return ""
    def summary(self): return {}
