# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16: finestre delle pause di raffreddamento (raffreddamento.py): le regolazioni della macchina e la pausa in
corso con il conto alla rovescia."""
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox, QSpinBox, QVBoxLayout,
)

from .. import raffreddamento
from freelasercut.i18n import tr  # noqa: E402


class CoolDialog(QDialog):
    """Regolazioni della macchina scelta: si salvano nel suo profilo."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        p = win.profile
        self.setWindowTitle(tr("Pause di raffreddamento"))
        v = QVBoxLayout(self)
        intro = QLabel(tr("Nei lavori lunghi la macchina si ferma ogni tanto per far raffreddare il laser, poi "
                          "riprende dallo stesso punto. Si ferma solo dove il laser è spento (fra un tratto e "
                          "l'altro), mai a metà di una riga incisa. Vale per la macchina «{0}» e per i lavori mandati "
                          "da FreeLaserCut (non per il G-code salvato su file o su scheda SD).", p.name or p.model))
        intro.setWordWrap(True)
        v.addWidget(intro)
        self.on = QCheckBox(tr("Fai le pause di raffreddamento"))
        self.on.setChecked(getattr(p, "cool_on", False) is True)
        v.addWidget(self.on)
        f = QFormLayout()
        self.every = QSpinBox()
        self.every.setRange(raffreddamento.EVERY_MIN, raffreddamento.EVERY_MAX)
        self.every.setSuffix(tr(" min di lavoro"))
        self.every.setValue(int(round(raffreddamento._num(getattr(p, "cool_every_min", 30), raffreddamento.EVERY_MIN,
                                                          raffreddamento.EVERY_MAX, raffreddamento.EVERY_DEF))))
        self.length = QSpinBox()
        self.length.setRange(raffreddamento.FOR_MIN, raffreddamento.FOR_MAX)
        self.length.setSuffix(tr(" min"))
        self.length.setValue(int(round(raffreddamento._num(getattr(p, "cool_for_min", 10), raffreddamento.FOR_MIN,
                                                           raffreddamento.FOR_MAX, raffreddamento.FOR_DEF))))
        f.addRow(tr("Ogni"), self.every)
        f.addRow(tr("Ferma per"), self.length)
        v.addLayout(f)
        self.auto = QCheckBox(tr("Riprendi da sola alla fine della pausa"))
        self.auto.setChecked(getattr(p, "cool_auto", True) is not False)
        self.air = QCheckBox(tr("Spegni l'aria durante la pausa"))
        self.air.setChecked(getattr(p, "cool_air_off", True) is not False)
        self.park = QCheckBox(tr("Porta la testa da parte durante la pausa (di solito resta sul pezzo)"))
        self.park.setChecked(getattr(p, "cool_park", False) is True)
        self.park.setToolTip(tr("Va all'angolo dell'homing (o al punto di parcheggio scelto) e alla ripresa torna "
                                "esattamente dov'era. Solo con l'homing fatto e il rotativo spento."))
        for w in (self.auto, self.air, self.park):
            v.addWidget(w)
        note = QLabel(tr("Se al lavoro mancano meno di 2 minuti la pausa non si fa. Il tempo delle pause non conta "
                         "nelle ore di lavoro del laser."))
        note.setObjectName("muted")
        note.setWordWrap(True)
        v.addWidget(note)
        why = raffreddamento.unsupported(p)
        if why:
            w_ = QLabel(why)
            w_.setWordWrap(True)
            v.addWidget(w_)
            self.on.setChecked(False)
            self.on.setEnabled(False)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.on.toggled.connect(self._enable)
        self._enable(self.on.isChecked())

    def _enable(self, on):
        for w in (self.every, self.length, self.auto, self.air, self.park):
            w.setEnabled(on)

    def apply(self):
        p = self.win.profile
        p.cool_on = bool(self.on.isChecked())
        p.cool_every_min = float(self.every.value())
        p.cool_for_min = float(self.length.value())
        p.cool_auto = bool(self.auto.isChecked())
        p.cool_air_off = bool(self.air.isChecked())
        p.cool_park = bool(self.park.isChecked())
        try:
            p.save()
        except OSError:
            pass


def fmt(sec):
    sec = max(0, int(round(sec)))
    return f"{sec // 60}:{sec % 60:02d}"


class CoolPauseBox(QMessageBox):
    """La pausa in corso: conto alla rovescia, Riprendi adesso, Annulla il lavoro. Non blocca il programma."""

    def __init__(self, win, info):
        super().__init__(win)
        self.win, self.info = win, dict(info)
        self.setWindowTitle(tr("Pausa di raffreddamento"))
        self.setIcon(QMessageBox.Information)
        self.b_go = self.addButton(tr("Riprendi adesso"), QMessageBox.AcceptRole)
        self.b_stop = self.addButton(tr("Annulla il lavoro"), QMessageBox.DestructiveRole)
        self.setModal(False)
        self.note = ""
        self._beeped = set()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        self.buttonClicked.connect(self._done)
        self.tick()

    def set_note(self, text):
        self.note = text
        self.info["auto"] = False
        self.tick()

    def tick(self):
        left = self.info.get("t_end", 0.0) - time.monotonic()
        if self.info.get("auto"):
            text = tr("Laser spento. Riparte da sola fra {0}.", fmt(left))
            warn = tr("Non mettere le mani nella macchina: riparte da sola.")
            if left <= 10.0:
                s = int(max(left, 0))
                if s not in self._beeped:
                    self._beeped.add(s)
                    QApplication.beep()
                warn = "⚠ " + warn
            self.setText(text)
            self.setInformativeText(warn + ("\n" + self.note if self.note else ""))
        else:
            if left > 0:
                self.setText(tr("Laser spento. Pausa consigliata ancora per {0}.", fmt(left)))
            else:
                self.setText(tr("La pausa è finita: premi «Riprendi adesso» quando sei pronto."))
            self.setInformativeText(self.note)

    def _done(self, btn):
        self.timer.stop()
        ctl = self.win.ctl
        if btn is self.b_go:
            if not ctl.resume_user_pause():
                self.win.statusBar().showMessage(tr("Il lavoro non è più in pausa"), 6000)
        elif btn is self.b_stop:
            ctl.stop_job()
        if getattr(self.win, "_pause_box", None) is self:
            self.win._pause_box = None

    def close_quietly(self):
        self.timer.stop()
        self.hide()
        self.deleteLater()


def show_pause(win, info):
    old = getattr(win, "_pause_box", None)
    if old is not None:
        old.hide()
        old.deleteLater()
    box = CoolPauseBox(win, info)
    win._pause_box = box  # _user_resumed la chiude, come la pausa fra i livelli
    win.statusBar().showMessage(tr("Pausa di raffreddamento: {0}", fmt(info.get("for_s", 0))), 0)
    box.setWindowModality(Qt.NonModal)
    box.show()
    QApplication.beep()
    return box
