# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.17 (Stefano Modena, Falcon A1 Pro, rapporto 9317): prima di ogni calibrazione che muove la testa da sola.

Se l'area di lavoro del profilo è più grande di quella dichiarata per il modello (più di 5 mm su un asse), la
calibrazione non parte finché la persona non sceglie: «Usa X × Y» (il profilo prende l'area di targa) oppure «Tengo
la mia area» (macchina modificata: la scelta si ricorda per queste stesse misure). Annulla = non parte niente.

Un solo cancello per tutte le procedure (camera del piano, camera della testa, «Controlla», parcheggi delle prove di
materiale), così nessuna resta senza controllo.

0.24.0 (Roberto C., Falcon A1): si guarda anche la corsa che la scheda dichiara ($130/$131). Con il modello sbagliato nel
profilo (400 × 415) il confronto con la targa non trovava niente, la macchina era 381 × 305 e la testa batteva sul fondo.
Questo controllo vale anche per Contorno, Avvio, ripresa, parcheggio e «Vai qui» (ready).
"""
import os

from PySide6.QtWidgets import QMessageBox

from ..i18n import tr

# Solo per le prove automatiche (senza finestre): "use", "keep" o "cancel". None = senza finestre non si parte.
ANSWER = None
LID_ANSWER = None  # come sopra, per il coperchio aperto: True = «È chiuso, continua»


def _fix(win, p, nx, ny, follow=False):
    """Il profilo prende l'area di targa: salvato (mai con il simulatore), pannello Macchina, piano e lavoro
    aggiornati come quando si cambia l'area a mano."""
    p.area_board_ignored = [] if follow else board_says(win, p)  # finché la scheda ripete questi valori, l'area resta quella scelta
    p.set_travel(nx, ny)
    p.area_kept = []
    p.area_kept_board = []
    _save(win, p)
    f = getattr(win, "on_profile", None)
    if callable(f):
        f(p)
    m = getattr(win, "machine", None)
    if m is not None and hasattr(m, "refresh_profile"):
        m.refresh_profile()
    f = getattr(win, "plane_changed", None)
    if callable(f):
        f()


def board_says(win, p):
    """Le corse ($130, $131) che la scheda dice adesso: quelle lette in questo collegamento, altrimenti le ultime
    scritte nel profilo. 0 per un asse che non si conosce (scheda che non risponde a «$$», simulatore, valore non
    credibile): varrà il primo valore che la scheda dirà (vedi MachineProfile.follows_board)."""
    from ..grbl import SIM_PORT
    from ..grbl_codes import travel_ok

    vals = (None, None)
    ctl = getattr(win, "ctl", None)
    if ctl is not None and getattr(ctl, "connected", False) and getattr(ctl, "port", None) != SIM_PORT:
        bs = getattr(ctl, "board_settings", None) or {}
        vals = (bs.get(130, bs.get("130")), bs.get(131, bs.get("131")))
    raw = getattr(p, "raw_settings", None) or {}
    out = []
    for v, k in zip(vals, ("130", "131")):
        if v is None:
            v = raw.get(k)
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = 0.0
        out.append(v if travel_ok(v) else 0.0)
    return out


def _save(win, p):
    from ..grbl import SIM_PORT

    if getattr(getattr(win, "ctl", None), "port", None) == SIM_PORT:
        return
    try:
        p.save()
    except OSError:
        pass


def excess(win):
    """0.24.0 -> (profilo, targa o None, scheda o None) se le corse del profilo superano quelle del modello o quelle
    dichiarate dalla scheda, altrimenti None."""
    p = getattr(win, "profile", None)
    if p is None or not hasattr(p, "area_excess"):
        return None
    nom = p.area_excess()
    get = getattr(getattr(win, "ctl", None), "board_travel", None)
    board = p.board_excess(get()) if callable(get) and hasattr(p, "board_excess") else None
    if nom is None and board is None:
        return None
    return (nom or board)[0], nom[1] if nom else None, board[1] if board else None


def lid_ok(parent, win):
    """0.24.0 (Falcon A1): con il coperchio o il cassetto aperto la scheda rifiuta i movimenti, e quando si richiude si
    riavvia e perde la posizione. Se dice che è aperto lo si chiede prima di muovere. -> True se si può muovere."""
    ctl = getattr(win, "ctl", None)
    if getattr(ctl, "lid_open", None) is not True:
        return True
    text = tr("La scheda dice che il coperchio o il cassetto è aperto. Chiudilo: la scheda può riavviarsi, quindi dopo "
              "fai l'homing e riprova.")
    _say(win, text)
    if LID_ANSWER is not None or os.environ.get("FLC_NO_DIALOGS"):
        return bool(LID_ANSWER)
    box = QMessageBox(parent or win)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(tr("Coperchio aperto"))
    box.setText(text)
    go = box.addButton(tr("È chiuso, continua"), QMessageBox.DestructiveRole)
    no = box.addButton(QMessageBox.Cancel)
    box.setDefaultButton(no)
    box.exec()
    if box.clickedButton() is go:
        ctl.lid_open = None  # la persona ha guardato: vale finché la scheda non dice altro
        return True
    return False


def ready(parent, win, what=""):
    """0.24.0: coperchio chiuso e area non più grande della corsa che la scheda dichiara. Per Contorno, Avvio, ripresa,
    parcheggio e «Vai qui». La sola differenza dalla targa del modello qui non ferma niente, come prima."""
    ex = excess(win)
    return lid_ok(parent, win) and (ex is None or ex[2] is None or check(parent, win, what, lid=False))


def check(parent, win, what="", lid=True):
    """-> True se la procedura può muovere la testa. win: la finestra principale (profilo, macchina, piano)."""
    if lid and not lid_ok(parent, win):
        return False
    ex = excess(win)
    if ex is None:
        return True
    p = win.profile
    (tx, ty), nom, board = ex
    note = getattr(getattr(win, "ctl", None), "note", None)
    if note is not None:
        try:
            note.emit(f"area del profilo {tx:g} × {ty:g} mm, più grande di "
                      + " e ".join(([f"targa {nom[0]:g} × {nom[1]:g}"] if nom else [])
                                   + ([f"scheda {board[0]:g} × {board[1]:g}"] if board else []))
                      + f": {what or 'calibrazione'} ferma in attesa di una scelta")
        except RuntimeError:
            pass
    choice = ANSWER
    if choice == "use":
        choice = "nominal" if nom else "board"
    if choice is None and not os.environ.get("FLC_NO_DIALOGS"):
        choice = _ask(parent or win, p, (tx, ty), nom, board)
    if choice == "board" and board:
        _fix(win, p, board[0], board[1], follow=True)
        _say(win, tr("Area di lavoro corretta: {0:g} × {1:g} mm", *board))
        return True
    if choice == "nominal" and nom:
        _fix(win, p, *nom)
        if board:  # scelta fatta vedendo anche la misura della scheda: non si richiede
            p.area_kept_board = [float(v) for v in (*p.travel(), *board)]
            _save(win, p)
        _say(win, tr("Area di lavoro corretta: {0:g} × {1:g} mm", *nom))
        return True
    if choice == "keep":
        if nom:
            p.area_kept = [tx, ty]
        if board:
            p.area_kept_board = [tx, ty, board[0], board[1]]
            p.area_board_ignored = board_says(win, p)  # altrimenti la prossima lettura di «$$» rimette quella della scheda
        _save(win, p)
        return True
    _say(win, tr("La testa non si è mossa: controlla l'area di lavoro nella scheda Macchina"))
    return False


def _ask(parent, p, mine, nom, board):
    """La domanda. -> "board", "nominal", "keep" o "cancel"."""
    tx, ty = mine
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(tr("Area di lavoro più grande della macchina"))
    if board:
        text = tr("<b>Il profilo dice {0:g} × {1:g} mm, ma la scheda della macchina dichiara {2:g} × {3:g} mm.</b>", tx, ty,
                  *board)
        if nom:
            text += "<br>" + tr("Il produttore del {0} dichiara {1:g} × {2:g} mm.", p.model, *nom)
    else:
        text = tr("<b>Il profilo dice {0:g} × {1:g} mm, ma il {2} ha un'area di {3:g} × {4:g} mm.</b>", tx, ty, p.model, *nom)
    box.setText(text + "<br><br>" + tr("Oltre la corsa vera la testa va a sbattere: la macchina va in allarme o si riavvia, "
                                       "e il lavoro o la calibrazione escono sbagliati."))
    box.setInformativeText(tr("Se l'area più grande è vera (macchina modificata, o misura della scheda mai impostata), scegli "
                              "«Tengo la mia area»: non te lo chiedo più. Puoi cambiarla quando vuoi nella scheda Macchina."))
    b_board = box.addButton(tr("Usa {0:g} × {1:g}", *board), QMessageBox.AcceptRole) if board else None
    b_nom = box.addButton(tr("Usa {0:g} × {1:g}", *nom), QMessageBox.AcceptRole) if nom and nom != board else None
    keep = box.addButton(tr("Tengo la mia area"), QMessageBox.DestructiveRole)
    box.addButton(QMessageBox.Cancel)
    box.setDefaultButton(b_board or b_nom)
    box.exec()
    b = box.clickedButton()
    return "board" if b is not None and b is b_board else "nominal" if b is not None and b is b_nom \
        else "keep" if b is keep else "cancel"


def _say(win, text):
    try:
        win.statusBar().showMessage(text, 9000)
    except Exception:  # noqa: BLE001
        pass
