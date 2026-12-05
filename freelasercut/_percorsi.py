# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Percorsi dei moduli senza la cartella corrente (0.23.12, riesame della 0.23.11, N8).

Stessa difesa di `freelasercut/__main__.py` (0.23.11, difetto D1), per gli altri ingressi che partono con
«python -m …» (il server MCP che Claude avvia da solo): Python mette la cartella corrente in cima ai percorsi dei
moduli, e un `json.py` o `socket.py` che si trova lì verrebbe caricato al posto di quello vero.
Solo `os` e `sys`, che l'interprete ha già caricato prima di guardare la cartella corrente."""
import os
import sys


def senza_cartella_corrente(path=None, cwd=None, here=None):
    """-> l'elenco dei percorsi senza la cartella corrente, salvo quando è quella che contiene il programma (avvio
    dal codice sorgente). Deve dare gli stessi risultati di `__main__._senza_cartella_corrente` (lo controlla una
    prova)."""
    path = sys.path if path is None else path

    def norm(p):
        return os.path.normcase(os.path.realpath(p))

    try:
        cwd = norm(os.getcwd() if cwd is None else cwd)
        here = norm(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if here is None else here)
    except (OSError, ValueError):
        return list(path)
    if cwd == here:
        return list(path)
    out = []
    for p in path:
        try:
            if p in ("", ".") or norm(p) == cwd:
                continue
        except (OSError, ValueError, TypeError):
            pass
        out.append(p)
    return out
