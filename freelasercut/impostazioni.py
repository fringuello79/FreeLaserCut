# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Lettura delle impostazioni salvate con tipo e limiti, in un punto solo (0.23.12).

Le impostazioni stanno nel registro di Windows o in un file: possono arrivare rovinate (un testo al posto di un numero,
un elenco al posto di un testo) per una scrittura interrotta, una versione futura, una modifica a mano. Chi le legge
con `int(qs.value(...))` cade, e se succede mentre nasce la finestra principale il programma non parte più, a ogni
avvio (riesame della 0.23.11, N3: `job_anchor`, `jog_feed`, `profile_path`, `recent`, `saved_positions`).

Qui ogni lettura dà sempre un valore del tipo giusto e dentro i limiti: se quello salvato non si capisce, vale il
predefinito. Le letture nuove passano da qui; quelle vecchie ci arrivano un po' alla volta (Audit D, D-10).
"""
import json
import math
import os


def intero(qs, chiave, predefinito, minimo=None, massimo=None):
    """-> int. Valore non numerico, non finito o fuori dai limiti: il predefinito."""
    try:
        v = qs.value(chiave, predefinito)
        if isinstance(v, bool) or isinstance(v, (list, tuple, dict)):
            return predefinito
        f = float(v)
        if not math.isfinite(f) or f != int(f):
            return predefinito
        n = int(f)
    except (TypeError, ValueError, OverflowError):
        return predefinito
    if (minimo is not None and n < minimo) or (massimo is not None and n > massimo):
        return predefinito
    return n


def numero(qs, chiave, predefinito, minimo=None, massimo=None):
    """-> float finito. Valore non numerico, non finito o fuori dai limiti: il predefinito."""
    try:
        v = qs.value(chiave, predefinito)
        if isinstance(v, bool) or isinstance(v, (list, tuple, dict)):
            return float(predefinito)
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return float(predefinito)
    if not math.isfinite(f) or (minimo is not None and f < minimo) or (massimo is not None and f > massimo):
        return float(predefinito)
    return f


def testo(qs, chiave, predefinito=""):
    """-> str. Qualsiasi cosa che non sia un testo: il predefinito."""
    v = qs.value(chiave, predefinito)
    return v if isinstance(v, str) else predefinito


def elenco_testi(qs, chiave):
    """-> lista di testi non vuoti (un testo solo vale come elenco di uno, come lo salva Qt). Il resto si scarta."""
    v = qs.value(chiave, [])
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, (list, tuple)):
        return []
    return [x for x in v if isinstance(x, str) and x]


def elenco_json(qs, chiave, valida):
    """Un elenco salvato come testo JSON. `valida(voce)` -> la voce ripulita oppure None per scartarla.
    -> lista delle voci buone (vuota se il testo non è un elenco JSON)."""
    v = qs.value(chiave, "[]")
    if not isinstance(v, str):
        return []
    try:
        dati = json.loads(v)
    except ValueError:
        return []
    if not isinstance(dati, list):
        return []
    out = []
    for voce in dati:
        try:
            buona = valida(voce)
        except (TypeError, ValueError, KeyError, OverflowError):
            buona = None
        if buona is not None:
            out.append(buona)
    return out


# ------------------------------------------------------------------ avvio con le impostazioni predefinite
def metti_da_parte(qs, cartella, quando=None):
    """Copia TUTTE le impostazioni di adesso in un file .ini dentro `cartella` e poi le azzera: il programma riparte
    come appena installato, e niente va perso (il file si può riaprire o rimandare all'assistenza).
    -> percorso del file. Se la copia non riesce NON si azzera niente e si alza OSError."""
    import time

    from PySide6.QtCore import QSettings

    os.makedirs(cartella, exist_ok=True)
    nome = "impostazioni-messe-da-parte-" + time.strftime("%Y%m%d-%H%M%S", time.localtime(quando)) + ".ini"
    dest = os.path.join(cartella, nome)
    copia = QSettings(dest, QSettings.IniFormat)
    n = 0
    for k in qs.allKeys():
        copia.setValue(k, qs.value(k))
        n += 1
    copia.sync()
    if copia.status() != QSettings.NoError or (n and not os.path.exists(dest)):
        raise OSError(f"copia delle impostazioni non riuscita: {dest}")
    if len(QSettings(dest, QSettings.IniFormat).allKeys()) != n:
        raise OSError(f"copia delle impostazioni incompleta: {dest}")
    qs.clear()
    qs.sync()
    return dest


def rimetti(qs, file):
    """Rimette nelle impostazioni quelle messe da parte in `file` (l'avvio con le predefinite non è servito: la causa
    era un'altra, quindi all'utente restano le sue). -> numero di chiavi rimesse."""
    from PySide6.QtCore import QSettings

    copia = QSettings(file, QSettings.IniFormat)
    qs.clear()
    n = 0
    for k in copia.allKeys():
        qs.setValue(k, copia.value(k))
        n += 1
    qs.sync()
    return n
