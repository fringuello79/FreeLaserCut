# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.7 (chiesto da Michele V., Ale 29/11/2026): «Il tuo laser non c'è? Chiedi di aggiungerlo…».

Un collegamento discreto sotto l'elenco dei modelli (primo avvio, configurazione guidata, «Riconosci la macchina»,
«Aggiungi un laser») e la voce in Aiuto aprono questa finestra. La persona scrive marca e modello; quello che parte
si legge per intero nel riquadro in basso prima di premere «Manda». La logica sta in `freelasercut/laser_request.py`."""
from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import i18n, laser_request, support
from freelasercut.i18n import tr  # noqa: E402

class _Done(QObject):
    done = Signal(bool, str)


def _board(win):
    """Quello che la scheda collegata ha detto di sé (ripulito), oppure ''. Anche (corsa X, corsa Y) se la dice."""
    ctl = getattr(win, "ctl", None)
    if ctl is None or not getattr(ctl, "connected", False):
        return "", (0.0, 0.0)
    from ..grbl import SIM_PORT

    if getattr(ctl, "port", None) == SIM_PORT:
        return "", (0.0, 0.0)  # il simulatore non è un laser da aggiungere
    settings = dict(getattr(ctl, "board_settings", None) or {})
    txt = laser_request.board_text(settings, list(getattr(ctl, "board_info", None) or []))
    area = []
    for n in (130, 131):
        try:
            v = float(settings.get(n, settings.get(str(n))))
        except (TypeError, ValueError):
            v = 0.0
        area.append(v if 10 <= v <= 5000 else 0.0)
    return txt, tuple(area)


class LaserRequestDialog(QDialog):
    sender = None  # le prove mettono qui il loro invio finto
    confirm = None  # 0.23.18: le prove mettono qui la risposta alla domanda «c'è già, mandare lo stesso?»

    def __init__(self, win=None, parent=None):
        super().__init__(parent or win)
        self.win = win
        self.setWindowTitle(tr("Chiedi di aggiungere il tuo laser"))
        self.setMinimumWidth(560)
        self.result_code = None
        self._sig = _Done()
        self._sig.done.connect(self._sent)
        self.board, area = _board(win)
        self.board_area = tuple(area)  # 0.23.18: l'area letta dalla scheda, per proporre i modelli con la stessa area
        # il contenuto sta in un riquadro che scorre: su uno schermo basso la finestra resta intera e i pulsanti si vedono
        outer = QVBoxLayout(self)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.inner = QWidget()
        self.area.setWidget(self.inner)
        self.area.viewport().setAutoFillBackground(False)
        self.inner.setAutoFillBackground(False)
        outer.addWidget(self.area, 1)
        v = QVBoxLayout(self.inner)
        v.setContentsMargins(0, 0, 6, 0)
        intro = QLabel(tr("Il tuo laser non è nell'elenco dei modelli? Dicci qual è: lo aggiungiamo in una delle "
                          "prossime versioni. Intanto lo puoi usare lo stesso: scegli «{0}» e collega la macchina.",
                          tr("Altro laser GRBL (si legge dalla macchina)")))
        intro.setWordWrap(True)
        v.addWidget(intro)
        f = QFormLayout()
        self.marca = QLineEdit()
        self.marca.setMaxLength(laser_request.LIMITS["marca"])
        self.marca.setPlaceholderText(tr("il nome del produttore"))
        f.addRow(tr("Marca"), self.marca)
        self.modello = QLineEdit()
        self.modello.setMaxLength(laser_request.LIMITS["modello"])
        self.modello.setPlaceholderText(tr("com'è scritto sulla macchina o sulla scatola"))
        f.addRow(tr("Modello"), self.modello)
        self.potenza = QLineEdit()
        self.potenza.setMaxLength(laser_request.LIMITS["potenza"])
        self.potenza.setPlaceholderText(tr("se la sai, per esempio 20 W"))
        f.addRow(tr("Potenza del laser"), self.potenza)
        ar = QHBoxLayout()
        self.area_x, self.area_y = self._mm(area[0]), self._mm(area[1])
        ar.addWidget(self.area_x)
        ar.addWidget(QLabel("×"))
        ar.addWidget(self.area_y)
        ar.addStretch(1)
        f.addRow(tr("Area di lavoro"), ar)
        self.link = QLineEdit()
        self.link.setMaxLength(laser_request.LIMITS["link"])
        self.link.setPlaceholderText(tr("se ce l'hai: https://…"))
        f.addRow(tr("Pagina del produttore"), self.link)
        self.note = QPlainTextEdit()
        self.note.setFixedHeight(54)
        self.note.setPlaceholderText(tr("quello che può servire: finecorsa, aria assistita, come si collega…"))
        f.addRow(tr("Altro da sapere"), self.note)
        self.contact = QLineEdit()
        self.contact.setMaxLength(laser_request.LIMITS["contatto"])
        self.contact.setPlaceholderText(tr("facoltativa: solo se vuoi sapere quando lo aggiungiamo"))
        f.addRow(tr("La tua email"), self.contact)
        v.addLayout(f)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")
        self.hint.hide()
        v.addWidget(self.hint)
        self.with_board = QCheckBox(tr("Aggiungi quello che dice la scheda collegata"))
        self.with_board.setChecked(bool(self.board))
        self.with_board.setVisible(bool(self.board))
        v.addWidget(self.with_board)
        self.board_note = QLabel(tr("Versione del firmware e impostazioni della scheda: è quello che ci aiuta di più "
                                    "a inserirlo bene."))
        self.board_note.setWordWrap(True)
        self.board_note.setObjectName("muted")
        self.board_note.setVisible(bool(self.board))
        v.addWidget(self.board_note)
        self.no_board = QLabel(tr("Se apri questa finestra con il laser collegato, puoi aggiungere quello che dice la "
                                  "sua scheda: è quello che ci aiuta di più."))
        self.no_board.setWordWrap(True)
        self.no_board.setObjectName("muted")
        self.no_board.setVisible(not self.board)
        v.addWidget(self.no_board)
        v.addWidget(QLabel(tr("Questo è tutto quello che parte:")))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(120)
        v.addWidget(self.preview)
        priv = QLabel(tr("Nient'altro: niente nome del computer, porte, rete, file o disegni. La richiesta resta "
                         "nell'account del progetto e serve solo ad aggiungere il modello. "
                         "<a href='{0}#laser'>Informativa sulla privacy</a>", support.PRIVACY_URL))
        priv.setWordWrap(True)
        priv.setTextFormat(Qt.RichText)
        priv.setOpenExternalLinks(True)
        priv.setObjectName("muted")
        v.addWidget(priv)
        v.addStretch(1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        b = QHBoxLayout()
        self.b_mail = QPushButton(tr("Invia per email…"))
        self.b_mail.setToolTip(tr("Apre il tuo programma di posta con la richiesta per {0} già scritta",
                                  support.SUPPORT_EMAIL))
        self.b_mail.clicked.connect(lambda *_: self.send_mail())
        b.addWidget(self.b_mail)
        b.addStretch(1)
        self.b_cancel = QPushButton(tr("Annulla"))
        self.b_cancel.clicked.connect(self.reject)
        b.addWidget(self.b_cancel)
        self.b_send = QPushButton(tr("Manda"))
        self.b_send.setObjectName("primary")
        self.b_send.setDefault(True)
        self.b_send.clicked.connect(lambda *_: self.send())
        b.addWidget(self.b_send)
        outer.addLayout(b)
        for w in (self.marca, self.modello, self.potenza, self.link, self.contact):
            w.textChanged.connect(self._update)
        self.note.textChanged.connect(self._update)
        self.area_x.valueChanged.connect(self._update)
        self.area_y.valueChanged.connect(self._update)
        self.with_board.toggled.connect(self._update)
        self._busy = False
        self._update()
        self._fit()

    def _fit(self):
        """Alta quanto serve per vedere tutto senza scorrere, ma mai più dello schermo."""
        wd = max(self.minimumWidth(), 560)
        lay = self.inner.layout()
        inside = wd - 40
        need = lay.totalHeightForWidth(inside) if lay.hasHeightForWidth() else self.inner.sizeHint().height()
        need += 40 + self.b_send.sizeHint().height() + 3 * self.fontMetrics().height()  # hint, stato, pulsanti, margini
        scr = self.screen() or (self.parent().screen() if self.parent() is not None else None)
        room = scr.availableGeometry().height() - 70 if scr is not None else 700
        self.resize(wd, max(320, min(need, room)))

    @staticmethod
    def _mm(value):
        s = QDoubleSpinBox()
        s.setRange(0.0, 5000.0)
        s.setDecimals(0)
        s.setSingleStep(10.0)
        s.setSuffix(" mm")
        s.setSpecialValueText(tr("non so"))
        s.setValue(float(value or 0.0))
        return s

    # ------------------------------------------------------------------ contenuto
    def package(self):
        ui = getattr(self.win, "ui_mode", "") if self.win is not None else ""
        return laser_request.package(
            self.marca.text(), self.modello.text(), self.potenza.text(), (self.area_x.value(), self.area_y.value()),
            self.link.text(), self.note.toPlainText(),
            self.board if self.with_board.isChecked() else "", ui or "", i18n.language())

    def _update(self, *_):
        p = self.package()
        contact = laser_request.clean(self.contact.text(), laser_request.LIMITS["contatto"])
        self.preview.setPlainText(laser_request.text(p) + (
            "\n\n" + tr("Email per la risposta: {0}", contact) if contact else ""))
        rows = []
        # 0.23.18 (lotto 15/12): la scritta di sicurezza copiata al posto del nome; non blocca mai l'invio
        if laser_request.label_text(p["marca"], p["modello"]):
            rows.append(tr("Sembra la scritta di sicurezza dell'etichetta, non il nome del modello. Il nome di solito è "
                           "sulla targhetta con il numero di serie (sotto o dietro la macchina) o sulla scatola."))
        if laser_request.scheda_k40(p["marca"], p["modello"]):  # 0.25.1
            rows.append(tr("Questa è la scheda delle K40: non sta nell'elenco dei modelli, ha un "
                           "comando suo. Laser → Configurazione della macchina → «Collega una K40 "
                           "(scheda M2 Nano)…», con il cavo USB. La M3 Nano usa gli stessi comandi "
                           "della M2, ma non l'abbiamo ancora provata su una macchina vera: la prima "
                           "volta resta vicino, pronto a premere Stop. La potenza si regola dalla "
                           "macchina."))
        same = self.maybe_known(p)
        if same:
            rows.append(tr("Forse c'è già: {0}. Se è lui, sceglilo nell'elenco dei modelli; se è un altro, "
                           "manda pure la richiesta.", ", ".join(same)))
        self.hint.setText("\n\n".join(rows))
        self.hint.setVisible(bool(rows))
        why = laser_request.problem(p)
        self.b_send.setEnabled(not self._busy and why is None and support.can_send())
        self.b_mail.setEnabled(not self._busy and why is None)
        if not self._busy and not self.result_code:
            self.status.setText({"marca": tr("Scrivi la marca."), "modello": tr("Scrivi il modello."),
                                 "link": tr("La pagina del produttore deve cominciare con https://")}.get(why, "")
                                if (p["marca"] or p["modello"] or p["link"]) else "")

    def maybe_known(self, p=None):
        """I modelli del catalogo che forse sono il suo: dal nome scritto e, con la scheda collegata, dall'area che la
        scheda dice ($130 × $131). Prima quelli del nome."""
        p = p or self.package()
        out = list(laser_request.known(p["marca"], p["modello"]))
        if self.board:
            out += [n for n in laser_request.same_area(self.board_area, text=f"{p['marca']} {p['modello']}")
                    if n not in out]
        return out[:4]

    def _ask_known(self, same):
        """0.23.18 (spunto dei rapporti del 13/12): se forse c'è già, una domanda prima di mandare. -> True = manda."""
        hook = type(self).confirm
        if hook is not None:
            return bool(hook(same))
        import os

        if os.environ.get("FLC_NO_DIALOGS"):
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Forse c'è già"))
        box.setText(tr("Forse il tuo laser è già nell'elenco dei modelli: {0}.\n\nSe è lui, non serve mandare la "
                       "richiesta: chiudi questa finestra e sceglilo nell'elenco.", ", ".join(same)))
        b_send = box.addButton(tr("Manda lo stesso"), QMessageBox.AcceptRole)
        box.addButton(tr("Torna alla finestra"), QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is b_send

    # ------------------------------------------------------------------ invio
    def send(self):
        p = self.package()
        if self._busy or laser_request.problem(p) is not None:
            return
        same = self.maybe_known(p)
        if same and not self._ask_known(same):
            self.status.setText(tr("Non inviata. Se il tuo laser è fra quelli proposti, sceglilo nell'elenco dei "
                                   "modelli."))
            return
        contact = laser_request.clean(self.contact.text(), laser_request.LIMITS["contatto"])
        sender = type(self).sender
        self._busy = True
        self._update()
        self.status.setText(tr("Invio in corso…"))

        def work():
            ok, info = laser_request.send(p, contact, sender)
            self._sig.done.emit(bool(ok), str(info))
        from . import bg

        bg.run(work, self, self._sig)

    def _sent(self, ok, info):
        self._busy = False
        if ok:
            self.result_code = info
            self.status.setText(tr("<b>Richiesta inviata.</b> Codice {0}. Grazie!", info))
            self.b_send.setEnabled(False)
            QMessageBox.information(self, tr("Richiesta inviata"),
                                    tr("Richiesta inviata, grazie!\nCodice: {0}\n\nIntanto puoi usare il tuo laser con "
                                       "«{1}».", info, tr("Altro laser GRBL (si legge dalla macchina)")))
            self.accept()
        else:
            self._update()
            self.status.setText(tr("Invio non riuscito ({0}). Puoi usare «Invia per email…».", info))

    def send_mail(self):
        p = self.package()
        if laser_request.problem(p) is not None:
            return None
        url = laser_request.mailto(p)
        QDesktopServices.openUrl(QUrl(url))
        self.status.setText(tr("Si è aperta la mail per {0} con la richiesta già scritta: premi Invia.",
                               support.SUPPORT_EMAIL))
        return url


def open_request(win=None, parent=None):
    """Apre la finestra della richiesta sopra la finestra da cui parte. -> la finestra, già chiusa."""
    dlg = LaserRequestDialog(win, parent)
    if win is not None:
        win._laser_request_dlg = dlg
    dlg.exec()
    if win is not None:
        win._laser_request_dlg = None
    return dlg


def link_button(win=None, parent=None):
    """Il collegamento discreto da mettere sotto un elenco di modelli."""
    b = QPushButton(tr("Il tuo laser non c'è? Chiedi di aggiungerlo…"))
    b.setObjectName("laserRequestLink")
    b.setFlat(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.TabFocus)
    f = b.font()
    f.setUnderline(True)
    b.setFont(f)
    b.setStyleSheet("QPushButton#laserRequestLink { border: none; background: transparent; text-align: left; "
                    "padding: 2px 0px; }")
    b.setProperty("help_key", "request_laser")
    b.setToolTip(tr("Scrivi marca e modello: li aggiungiamo all'elenco in una delle prossime versioni"))
    b.clicked.connect(lambda *_: open_request(win, parent or b.window()))
    return b
