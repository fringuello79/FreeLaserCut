# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Scrittura dei file dell'utente senza rischi per il file che c'è già (0.23.7).

Un file aperto in scrittura viene prima svuotato e poi riempito: se in mezzo qualcosa va storto (disco pieno, chiavetta
tolta, un valore che non si può scrivere, il PC che si spegne) al posto del file buono resta un file vuoto o a metà.
Qui il contenuto nuovo si scrive tutto in un file provvisorio accanto a quello vero, e solo quando è completo prende il
suo posto, in un colpo solo. Lo usano i progetti (anche il salvataggio automatico), la libreria dei materiali, la
calibrazione della camera e il profilo della macchina. Nessuna dipendenza da Qt.
"""
import os
import shutil
import time

TRIES = 6  # tentativi di scambio quando il file è tenuto aperto da un altro programma (Windows)
WAIT = 0.1  # secondi fra un tentativo e l'altro


def temp_path(path):
    """Il file provvisorio accanto a `path` (stessa cartella: lo scambio è un colpo solo solo sullo stesso disco)."""
    return f"{path}.{os.getpid()}.tmp"


def discard(tmp):
    try:
        os.remove(tmp)
    except OSError:
        pass


def can_create(tmp):
    """Si può creare il file provvisorio? No = cartella dove non si possono aggiungere file (alcune cartelle di rete o
    protette), in cui però il file che c'è già si può riscrivere: lì si scrive direttamente, come si è sempre fatto."""
    try:
        with open(tmp, "wb"):
            pass
    except OSError:
        return False
    return True


def swap_in(tmp, path):
    """Mette `tmp` (già completo) al posto di `path`. Su Windows lo scambio è rifiutato finché un altro programma
    tiene aperto il file (sincronizzazione delle cartelle, antivirus): si riprova per un attimo, poi si copia il
    contenuto sopra il file. In ogni caso il contenuto nuovo è già tutto sul disco prima di toccare quello vecchio."""
    for k in range(TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if k < TRIES - 1:
                time.sleep(WAIT)
    shutil.copyfile(tmp, path)
    discard(tmp)


def write_text(path, text, encoding="utf-8", newline=None):
    """Scrive `text` in `path` senza mai lasciare un file a metà. `text` è già tutto pronto: chi chiama prepara prima
    il testo e poi scrive, così un errore nel prepararlo non tocca il file."""
    tmp = temp_path(path)
    if not can_create(tmp):
        with open(path, "w", encoding=encoding, newline=newline) as fh:
            fh.write(text)
        return
    try:
        with open(tmp, "w", encoding=encoding, newline=newline) as fh:
            fh.write(text)
        swap_in(tmp, path)
    except BaseException:
        discard(tmp)
        raise
