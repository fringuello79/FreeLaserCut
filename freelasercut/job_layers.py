# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Quale livello sta incidendo la macchina (0.23.12, idea di Schivo: «durante l'esecuzione il cursore si potrebbe
spostare sul livello che sta lavorando»).

Solo lettura: non genera G-code, non manda niente alla scheda. Parte da due dati che esistono già:
- il lavoro preparato dice da quale riga comincia ogni livello (`gcode.LayerStats.start` e `.lines`);
- il controllo della scheda stima quale riga è in esecuzione adesso (`grbl.job_line_now`).

Modello del dato
- riga: posizione fra le righe del lavoro com'è stato preparato (`job.lines`), da 0;
- un livello occupa le righe da `start` (compresa) a `end` (esclusa); nel lavoro ogni livello compare una volta sola,
  con le sue passate dentro; fra un livello e l'altro possono esserci righe di nessuno (la pausa prima di un livello);
- `shift`: quando il programma mandato non è il lavoro intero (ripresa, «Parti da qui») le sue prime righe sono un
  preambolo e poi viene la coda del lavoro: riga del lavoro = riga del programma − shift.
Invarianti
- il segno non torna mai indietro (un livello dato per finito resta finito);
- un livello è «finito» solo quando la riga in esecuzione ha passato la sua ultima riga, oppure a lavoro finito bene;
- dopo uno Stop o un'interruzione il livello che era in corso resta senza segno: non è né in corso né finito.
Nessuna dipendenza da Qt.
"""


class LayerProgress:
    def __init__(self, layers, shift=0, first=0):
        """layers: [(indice del livello, etichetta, start, end)] nell'ordine del lavoro. shift e first: vedi sopra
        (first = prima riga del lavoro che questo programma esegue: quelle prima sono già state fatte)."""
        tab = []
        for idx, label, start, end in layers:
            start, end = int(start), int(end)
            if end > start:  # un livello senza righe non passa mai «in incisione»
                tab.append((int(idx), str(label), start, end))
        self.layers = sorted(tab, key=lambda t: t[2])
        self.shift = int(shift)
        self.first = max(0, int(first))
        self._line = self.first  # riga del lavoro più avanti vista finora
        self.closed = None  # None: in corso; True: finito bene; False: fermato

    @classmethod
    def from_job(cls, job, shift=0, first=0):
        """Dal lavoro preparato (gcode.GcodeJob). -> None se il lavoro non ha livelli (G-code esterno, prove)."""
        tab = [(st.index, st.name, getattr(st, "start", 0), getattr(st, "start", 0) + getattr(st, "lines", 0))
               for st in (getattr(job, "layers", None) or [])]
        out = cls(tab, shift, first)
        return out if out.layers else None

    def moved_to(self, shift, first):
        """La stessa tabella per un programma che riparte da metà (ripresa, «Parti da qui»)."""
        return LayerProgress(self.layers, shift, first)

    # ------------------------------------------------------------------ avanzamento
    def see(self, program_line):
        """La riga del programma mandato che la macchina sta eseguendo (None: non si sa, resta com'è)."""
        if program_line is None or self.closed is not None:
            return
        try:
            line = int(program_line) - self.shift
        except (TypeError, ValueError):
            return
        if line > self._line:
            self._line = line

    def finish(self, ok):
        """Lavoro finito bene (tutti i livelli finiti) o fermato (resta dov'era, niente livello in corso)."""
        self.closed = bool(ok)

    # ------------------------------------------------------------------ stato da mostrare
    def state(self):
        """-> (indice del livello in incisione o None, insieme degli indici finiti, posizione 1…n o 0, n)"""
        n = len(self.layers)
        if self.closed is True:
            return None, frozenset(t[0] for t in self.layers), 0, n
        done, current, pos = set(), None, 0
        for k, (idx, _label, start, end) in enumerate(self.layers):
            if self._line >= end:
                done.add(idx)
            elif self._line >= start and self.closed is None:
                current, pos = idx, k + 1
        return current, frozenset(done), pos, n

    def label(self, index):
        return next((t[1] for t in self.layers if t[0] == index), "")


def program_shift(program, job_lines):
    """Un programma di ripresa è «preambolo + coda del lavoro». -> (shift, first) con riga del lavoro = riga del
    programma − shift e first = prima riga del lavoro rifatta; None se il programma non è fatto così."""
    try:
        n, m = len(program), len(job_lines)
    except TypeError:
        return None
    if not n or not m:
        return None
    for head in range(0, min(n, 32)):  # il preambolo ha poche righe
        first = m - (n - head)
        if first < 0:
            continue
        if program[head:head + 8] == job_lines[first:first + 8] and program[-1] == job_lines[-1]:
            return head - first, first
    return None
