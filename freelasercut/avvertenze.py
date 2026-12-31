# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: avvertenze di sicurezza e limitazione di responsabilità, da accettare prima di usare il programma.

Un testo solo per tutti: la finestra al primo avvio (ui/dialogs_avvertenze.py), la pagina dell'installatore
(build/prepara_installer.py lo scrive in stage/AVVERTENZE.txt), il README e il sito. Se il testo cambia nella sostanza
si alza VERSIONE: la finestra torna a chiedere a tutti, una volta.
L'accettazione sta in un file suo nella cartella dei dati, non nelle impostazioni: chi le esporta, le importa o le
azzera non accetta per un'altra persona. Nessuna dipendenza da Qt.
"""
import json
import os
import time

from . import i18n
from .i18n import tr

VERSIONE = 1
FILE = "avvertenze.json"


def titolo():
    return tr("FreeLaserCut: avvertenze di sicurezza e limitazione di responsabilità")


def punti():
    """Gli otto punti, senza il numero davanti."""
    return [
        tr("FreeLaserCut è un programma libero e gratuito, distribuito senza scopo di lucro con licenza GNU GPL 3.0, "
           "«così com'è», senza alcuna garanzia di funzionamento, di idoneità a uno scopo o di sicurezza."),
        tr("Un incisore laser è una macchina pericolosa: può causare incendi, ustioni, danni permanenti alla vista, fumi "
           "nocivi e danni a persone, animali e cose. FreeLaserCut non sostituisce le protezioni della macchina, le "
           "istruzioni del costruttore né le norme di sicurezza. Il comando Stop del programma non sostituisce il "
           "pulsante di emergenza della macchina."),
        tr("Chi usa FreeLaserCut lo fa sotto la propria esclusiva responsabilità. Si impegna a usare la macchina secondo "
           "il manuale del costruttore; a non lasciarla mai senza sorveglianza durante il lavoro; a usare occhiali di "
           "protezione adatti alla lunghezza d'onda del laser, aspirazione dei fumi ed estintore a portata di mano; a "
           "controllare ogni lavoro prima di avviarlo (anteprima, cornice a potenza zero); a non lavorare materiali che "
           "producono gas tossici o corrosivi (per esempio PVC)."),
        tr("Nei limiti massimi consentiti dalla legge, l'autore e chi contribuisce a FreeLaserCut non rispondono di alcun "
           "danno, diretto o indiretto, a persone, animali, cose, macchine o dati, compresi i danni a terzi, derivante "
           "dall'uso o dal mancato funzionamento del programma. Restano fermi solo i casi di dolo o colpa grave, per i "
           "quali la legge non consente esclusioni."),
        tr("L'utente risponde dei danni a terzi causati dal proprio uso del programma e della macchina e tiene indenne "
           "l'autore e chi contribuisce da ogni richiesta al riguardo."),
        tr("Usare FreeLaserCut al posto del software del costruttore può far decadere la garanzia della macchina."),
        tr("I nomi di marchi e di macchine servono solo a indicare la compatibilità: FreeLaserCut non è affiliato né "
           "approvato da alcun costruttore."),
        tr("Le funzioni in prova (sbloccabili con password) e i moduli aggiuntivi sono sperimentali, incompleti e non "
           "verificati, presenti solo a scopo di studio e di prova: chi li attiva li usa a proprio esclusivo rischio."),
    ]


def chiusura():
    return tr("Premendo «Accetto» dichiari di aver letto e accettato queste condizioni. Se non le accetti, non installare "
              "e non usare FreeLaserCut.")


def casella_1():
    return tr("Ho letto e accetto le avvertenze.")


def casella_2():
    return tr("Approvo specificamente, ai sensi degli artt. 1341 e 1342 del Codice civile, i punti 3 (responsabilità "
              "dell'utente), 4 (limitazione di responsabilità), 5 (danni a terzi e manleva) e 8 (funzioni in prova e "
              "moduli aggiuntivi).")


def testo(lang=None):
    """Tutto il testo semplice, nella lingua in uso o in quella chiesta (per l'installatore)."""
    prima = i18n.language()
    if lang is not None and lang != prima:
        i18n.set_language(lang)
    try:
        righe = [titolo(), ""]
        for n, p in enumerate(punti(), 1):
            righe += [f"{n}. {p}", ""]
        return "\n".join(righe + [chiusura()]) + "\n"
    finally:
        if i18n.language() != prima:
            i18n.set_language(prima)


# ------------------------------------------------------------------------- che cosa è stato accettato
def _percorso(cartella=None):
    if cartella is None:
        from .profile import config_dir

        cartella = config_dir()
    return os.path.join(cartella, FILE)


def accettazione(cartella=None):
    """{"versione": n, "data": "2026-12-29 10:20", …} oppure None (mai accettate, o file che non si legge)."""
    try:
        with open(_percorso(cartella), encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    v = d.get("versione") if isinstance(d, dict) else None
    return d if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def da_chiedere(cartella=None):
    d = accettazione(cartella)
    return d is None or d["versione"] < VERSIONE


def accetta(cartella=None):
    """Segna l'accettazione. -> False se non si è potuto scrivere: vale per adesso, al prossimo avvio si richiede."""
    from . import __version__, safe_write

    d = {"versione": VERSIONE, "data": time.strftime("%Y-%m-%d %H:%M"), "lingua": i18n.language(),
         "programma": __version__}
    try:
        safe_write.write_text(_percorso(cartella), json.dumps(d, ensure_ascii=False, indent=1) + "\n")
    except OSError:
        return False
    return True
