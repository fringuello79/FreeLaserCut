# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Evoluzione2: «la verifica prima di partire è lenta»): verifica rapida.

Nella verifica ($C) la scheda legge ogni riga senza muoversi. Su un GRBL vero vanno circa 480 righe al secondo (misura
di Evo): una foto da 40 000 righe chiede un minuto e mezzo, e oltre 40 000 righe la verifica oggi non si fa proprio.
La quasi totalità delle righe di una foto è fatta solo di coordinate e potenza («X12.3S80»): qui si sceglie quali
mandare alla scheda perché il risultato sia lo stesso della verifica completa.

Perché basta (sorgente di gnea/grbl 1.1h, gcode.c, motion_control.c, system.c, nuts_bolts.c). In modalità di prova
una riga di movimento può dare errore solo per:
1. come è scritta (lettere, numeri: read_float). Le righe «semplici» qui sotto sono controllate qui, carattere per
   carattere, con regole più strette di GRBL: se una riga non passa, va alla scheda;
2. lo stato del parser (G0/G1/G2/G3, G90/G91, F definita, G93…), che cambia solo con le righe NON semplici: queste vanno
   tutte alla scheda. Per ogni gruppo di righe semplici fra due righe non semplici lo stato è lo stesso, quindi va alla
   scheda la prima riga di ogni «forma» (X, Y, XY, XS, YS, XYS, S): se una dà errore, la danno tutte quelle con la
   stessa forma;
3. i limiti software, che GRBL guarda ASSE PER ASSE (system_check_travel_limits) anche in prova (mc_line). Dentro un
   gruppo in G90 l'origine non cambia: vanno alla scheda le righe con la X più piccola e più grande e con la Y più
   piccola e più grande. Ogni altra riga del gruppo sta fra quelle, asse per asse.
Un arco (G2/G3) o un'altra riga non semplice dipende anche dalla posizione da cui parte: prima di ogni riga non
semplice va alla scheda l'ultima riga del gruppo che ha dato la X e l'ultima che ha dato la Y, così la scheda è nello
stesso punto in cui sarebbe con la verifica completa.

Quando lo stato non è sicuro (inizio del file prima di un G90 e di un G0/G1 scritti, G91, archi, una riga che qui non
si sa leggere, fine programma M2/M30) le righe semplici vanno tutte alla scheda.

Che cosa cambia rispetto alla verifica completa: se la stessa riga sbagliata si ripete, la scheda la segnala una volta
per gruppo invece che tutte le volte. Che ci sia almeno un errore, e su quale tipo di riga, resta uguale.

Niente Qt qui: righe di testo, si prova da solo.
"""
import re

# riga semplice: solo X, Y, S, ognuna al più una volta, numeri scritti come li legge GRBL (S mai negativa: error:4)
_SEMPLICE = re.compile(r"(?:[XY]-?(?:\d+\.?\d*|\.\d+)|S(?:\d+\.?\d*|\.\d+))+")
_PAROLA = re.compile(r"([XYS])(-?(?:\d+\.?\d*|\.\d+))")
# riga non semplice che si sa leggere: lettere seguite da un numero, niente altro
_PAROLE = re.compile(r"(?:[A-Z][-+]?(?:\d+\.?\d*|\.\d+))+")
_G = re.compile(r"G([-+]?(?:\d+\.?\d*|\.\d+))")
_M = re.compile(r"M([-+]?(?:\d+\.?\d*|\.\d+))")
MOTI = {0.0: 0, 1.0: 1, 2.0: 2, 3.0: 3, 38.2: 38, 38.3: 38, 38.4: 38, 38.5: 38, 80.0: 80}


def _pulita(riga):
    # GRBL toglie spazi e tabulazioni e porta tutto in maiuscolo (protocol.c) prima di leggere la riga
    return riga.upper().replace(" ", "").replace("\t", "")


def semplice(riga):
    """Le parole di una riga semplice ({lettera: valore}), None se la riga non è semplice."""
    s = _pulita(riga)
    if not s or not _SEMPLICE.fullmatch(s):
        return None
    parole = _PAROLA.findall(s)
    lettere = [p[0] for p in parole]
    if len(set(lettere)) != len(lettere):
        return None  # parola ripetuta: error:25, decide la scheda
    return {k: float(v) for k, v in parole}


def _stato(riga, dist, moto):
    """Stato del parser dopo una riga non semplice: (distanza 90/91/None, moto 0/1/2/3/38/80/None).
    None = non si sa (riga che qui non si legge, fine programma)."""
    s = _pulita(riga)
    if not _PAROLE.fullmatch(s):
        return None, None
    for v in _M.findall(s):
        if float(v) in (2.0, 30.0):
            return None, None  # fine programma: GRBL rimette parte dello stato (e G54)
    for v in _G.findall(s):
        g = float(v)
        if g == 90.0:
            dist = 90
        elif g == 91.0:
            dist = 91
        elif g in MOTI:
            moto = MOTI[g]
    return dist, moto


def riduci(righe):
    """Indici (crescenti) delle righe da mandare alla scheda nella verifica rapida."""
    tieni = []
    dist = moto = None
    gruppo = []  # (indice, parole) delle righe semplici dopo l'ultima non semplice

    def chiudi():
        if not gruppo:
            return
        if dist != 90 or moto not in (0, 1):
            tieni.extend(i for i, _ in gruppo)
            return
        scelte = set()
        forme = set()
        estremi = {}
        ultima = {}
        for i, p in gruppo:
            forma = frozenset(p)
            if forma not in forme:
                forme.add(forma)
                scelte.add(i)
            for asse in ("X", "Y"):
                if asse in p:
                    v = p[asse]
                    lo = estremi.get(asse + "-")
                    hi = estremi.get(asse + "+")
                    if lo is None or v < lo[0]:
                        estremi[asse + "-"] = (v, i)
                    if hi is None or v > hi[0]:
                        estremi[asse + "+"] = (v, i)
                    ultima[asse] = i
        scelte.update(i for _, i in estremi.values())
        scelte.update(ultima.values())
        tieni.extend(sorted(scelte))

    for i, riga in enumerate(righe):
        p = semplice(riga)
        if p is not None:
            gruppo.append((i, p))
            continue
        chiudi()
        gruppo = []
        tieni.append(i)
        dist, moto = _stato(riga, dist, moto)
    chiudi()
    return tieni
