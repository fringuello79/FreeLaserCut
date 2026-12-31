# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione della camera della testa: quale lavoro si può usare, domanda prima di muovere, esito.

Il lavoro. All'avvio si tiene solo un riferimento al lavoro preparato (niente conti: l'invio non rallenta e non cambia);
se finisce bene diventa «l'ultimo lavoro». Non vale più se parte un altro lavoro, se la scheda si riavvia, se cambia la
macchina o se la camera della testa non è calibrata.
Niente parte da solo: serve il pulsante nella vista della testa e un sì alla domanda. La calibrazione cambia solo con
«Usa questa», e «Torna alla precedente» la rimette."""
import os
import time

from PySide6.QtWidgets import QMessageBox

from .. import head_autocal as HA
from ..core import autocal_lavori as AL
from ..i18n import tr

SCADE_S = 3600.0  # dopo un'ora è facile che il pezzo sia stato tolto o spostato


PER_TUTTI = True  # 1.0: provata su un Longer B1 il 29/12/2026. False = solo con le funzioni in prova sbloccate


def attiva(win):
    if PER_TUTTI:
        return True
    from .autocal_ui import calibra_adesso_ok

    return calibra_adesso_ok(win)


def _macchina(win):
    p = win.profile
    return (getattr(p, "name", ""), float(p.bed_x), float(p.bed_y), getattr(p, "view_rot", 0))


def inizio(win, lines):
    """Appena prima dell'invio: il lavoro di prima non vale più; questo si segna se si potrà usare."""
    win._testa_lavoro = win._testa_in_corso = None
    try:
        if not attiva(win):
            return
        job, pv = getattr(win, "job", None), getattr(win, "job_preview", None)
        righe = getattr(job, "lines", None)
        if job is None or pv is None or righe is None or (righe is not lines and list(righe) != list(lines)) \
                or getattr(job, "rotary_k", 1.0) != 1.0:
            return  # prova, ripartenza da una riga, G-code esterno, rotativo
        win._testa_in_corso = {"segs": pv.segs, "off": tuple(win._preview_offset(job)), "macchina": _macchina(win),
                               "riavvii": getattr(win.ctl, "reboots", 0)}
    except Exception:  # noqa: BLE001 — non deve mai disturbare il lavoro
        win._testa_in_corso = None


def fine(win, ok):
    st, win._testa_in_corso = getattr(win, "_testa_in_corso", None), None
    if ok and st:
        win._testa_lavoro = {**st, "quando": time.time()}
        card = getattr(getattr(win, "camera", None), "head", None)
        if card is not None and card.window is not None:
            card.window.update_state()


def perche_no(card):
    """"" se si può fare adesso, altrimenti la frase per la persona."""
    win = card.win
    why = card._can_move()
    if why:
        return why
    if card.model.moves_with_head is False:
        return tr("Per ora funziona solo con una camera che sale e scende con il laser.")
    st = getattr(win, "_testa_lavoro", None)
    if not st:
        return tr("Prima incidi un lavoro dal disegno: a fine lavoro, senza spostare il pezzo, premi di nuovo qui.")
    if st["macchina"] != _macchina(win) or st["riavvii"] != getattr(win.ctl, "reboots", 0):
        return tr("Dopo l'ultimo lavoro la macchina è cambiata o si è riavviata: incidi un altro lavoro e riprova.")
    if time.time() - st["quando"] > SCADE_S:
        return tr("L'ultimo lavoro è di oltre un'ora fa: incidine un altro e riprova.")
    if card.ferma():
        return card.testo_ferma()
    return ""


def avvia(card, chiedi=True):
    """Il pulsante «Affina con l'ultimo lavoro…»."""
    win = card.win
    why = perche_no(card)
    if why:
        return card._say(why, 12000) and None
    from . import area_gate

    if not area_gate.check(card.window or card, win, "autocalibrazione della camera della testa"):
        return None
    if chiedi and QMessageBox.question(
            card.window or card, tr("Affina con l'ultimo lavoro"),
            tr("La testa si sposta attorno al lavoro appena inciso e lo fotografa da più punti, a laser spento (meno di "
               "un minuto). Poi FreeLaserCut confronta le foto con il disegno e ti dice se la camera va corretta.\n\n"
               "Il pezzo è ancora dove l'hai inciso e sul piano non c'è niente che la testa può urtare?"),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return None
    st = win._testa_lavoro
    tratti = AL.tratti_accesi(st["segs"], *st["off"])
    if not len(tratti):
        return card._say(tr("Nell'ultimo lavoro non ci sono tratti con il laser acceso."), 12000) and None
    job = HA.HeadWorkJob(card.ctl, card.src, win.profile, card.model, tratti)
    card.job = job  # occupa la testa come la foto a mosaico; «Annulla» la ferma
    job.progress.connect(card._cal_progress)
    job.finished.connect(lambda es, msg: _finita(card, job, es, msg))
    card.update_state()
    job.start()
    return job


def _finita(card, job, es, msg):
    card.job = None
    if es is not None:
        HA.salva_misura(es, job)
    card.ultimo_affina = es
    if es is not None and es.ok and card.model is job.model and _accetta(card, es, msg):
        HA.usa(es.modello)
        _metti(card, es.modello)
        msg += "\n" + tr("Correzione in uso. «Torna alla precedente» rimette quella di prima.")
    elif es is not None and es.ok:
        msg += "\n" + tr("La calibrazione è rimasta com'era.")
    card._say(msg.split("\n")[0], 12000)
    if card.window is not None:
        card.window.show_result(msg)
    card.update_state()


def _accetta(card, es, msg):
    if os.environ.get("FLC_NO_DIALOGS"):
        return False
    box = QMessageBox(card.window or card)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle(tr("Affina con l'ultimo lavoro"))
    testo = msg
    if es.spostata_mm > 0.3:
        testo += "\n\n" + tr("La camera risulta spostata di {0:.1f} mm rispetto al laser. Un pezzo spostato dopo il "
                             "lavoro dà lo stesso risultato: usa la correzione solo se sei sicuro che non si è mosso.",
                             es.spostata_mm)
    box.setText(testo)
    si = box.addButton(tr("Usa questa"), QMessageBox.AcceptRole)
    no = box.addButton(tr("Lascia com'è"), QMessageBox.RejectRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() is si


def _metti(card, modello):
    modello.set_thickness(None)
    card.model, card.model_ok, card.model_why = modello, True, ""
    card.update_marker()


def torna(card):
    if card.busy():
        return card._say(tr("Attendi la fine della calibrazione o della foto")) and None
    m = HA.torna()
    if m is None:
        return card._say(tr("Non c'è una calibrazione precedente da rimettere.")) and None
    card.model = m
    card._check_model_size() if card.src is not None else None
    m.set_thickness(card.thickness() if m.moves_with_head is False else None)
    msg = tr("Rimessa la calibrazione precedente della camera della testa (un altro clic torna indietro).")
    card._say(msg, 8000)
    if card.window is not None:
        card.window.show_result(msg)
    card.update_marker()
    card.update_state()
    return m
