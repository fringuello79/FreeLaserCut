# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.24.0 (#47, JP): le calibrazioni della telecamera sulle macchine senza homing.

Una macchina senza finecorsa (o con l'homing spento nella scheda) conta le posizioni da dove si trova la testa quando si
accende. Prima le calibrazioni chiedevano comunque l'homing, la scheda rispondeva «error:5» e non si poteva andare avanti.
Ora, solo su queste macchine e solo in quel momento, si spiega come mettere la testa nello 0, si mostra dove FreeLaserCut
crede che sia e l'area che userà, e si parte dopo una conferma. Poi un giro di prova a passi crescenti, piano e a laser
spento, fa vedere subito uno 0 sbagliato (camera.AutoCam, `zero_a_mano`).
"""
import os

from PySide6.QtWidgets import QMessageBox

from ..i18n import tr

ANSWER = None  # solo per le prove automatiche (senza finestre): True / False


def senza_homing(win):
    """La macchina collegata non può fare l'homing? Lo dice il profilo ($22=0) o la scheda, rifiutando $H."""
    return not getattr(win.profile, "homing", True) or bool(getattr(win.ctl, "no_homing", False))


def testo(win):
    from .dialogs_setup import corner_name

    p = win.profile
    tx, ty = p.travel()
    h = win.canvas.head_pos()
    dove = (0, 0) if h is None else (int(round(h.x())), int(round(h.y())))
    return (tr("La tua macchina non ha i finecorsa: conta le posizioni da dove si trova la testa quando la accendi.")
            + "\n\n" + tr("1. Se non l'hai fatto, spegni la macchina, porta la testa a mano nell'angolo dello 0 ({0}) e "
                          "riaccendila.", corner_name(p.corner_now()))
            + "\n" + tr("2. Controlla che l'area della macchina sia quella vera: {0:g} × {1:g} mm (si cambia nella "
                        "scheda Macchina).", tx, ty)
            + "\n" + tr("3. Guarda la macchina: per FreeLaserCut la testa ora è a X {0}, Y {1} mm. Se non è vero, premi "
                        "Annulla e ricomincia dal punto 1.", *dove)
            + "\n\n" + tr("Prima di calibrare la testa farà un giro di prova, piano e a laser spento, sempre più lontano "
                          "dallo 0. Se va verso un bordo, ferma subito la calibrazione."))


def conferma(parent, win, titolo):
    """-> True se la persona conferma lo 0 e l'area. Di partenza è scelto «Annulla»."""
    if win.canvas.head_pos() is None:
        QMessageBox.warning(parent, titolo, tr("Ora FreeLaserCut non sa dove si trova la testa."))
        return False
    if ANSWER is not None:
        return bool(ANSWER)
    if os.environ.get("FLC_NO_DIALOGS"):
        return False
    box = QMessageBox(QMessageBox.Warning, titolo, testo(win), QMessageBox.NoButton, parent)
    si = box.addButton(tr("È tutto giusto, continua"), QMessageBox.AcceptRole)
    no = box.addButton(tr("Annulla"), QMessageBox.RejectRole)
    box.setDefaultButton(no)
    box.setEscapeButton(no)
    box.exec()
    return box.clickedButton() is si
