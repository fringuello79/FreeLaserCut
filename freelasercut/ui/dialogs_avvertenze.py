# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: la finestra delle avvertenze. Al primo avvio chiede due conferme separate e senza tutte e due il programma si
chiude; da Aiuto → Avvertenze e responsabilità si rileggono soltanto. Testo e accettazione in avvertenze.py."""
import html
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from .. import avvertenze as A
from ..i18n import tr
from ..theme import C


class _Riga(QWidget):
    """Una casella con il testo che va a capo (QCheckBox da solo non lo sa fare): vale anche il clic sul testo."""

    def __init__(self, testo, parent=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.box = QCheckBox()
        self.box.setAccessibleName(testo)
        self.label = QLabel(testo)
        self.label.setWordWrap(True)
        self.label.mousePressEvent = lambda _e: self.box.toggle()
        h.addWidget(self.box, 0, Qt.AlignTop)
        h.addWidget(self.label, 1)


class AvvertenzeDialog(QDialog):
    def __init__(self, parent=None, chiedi=True):
        super().__init__(parent)
        self.setWindowTitle(tr("Avvertenze e responsabilità"))
        v = QVBoxLayout(self)
        t = QLabel("<b>" + html.escape(A.titolo(), quote=False) + "</b>")
        t.setWordWrap(True)
        v.addWidget(t)
        self.testo = QTextBrowser()
        self.testo.setStyleSheet(f"QTextBrowser {{ background: {C['panel']}; color: {C['text']}; padding: 6px; }}")
        self.testo.setHtml("".join(f"<p><b>{n}.</b> {html.escape(p, quote=False)}</p>"
                                   for n, p in enumerate(A.punti(), 1)))
        v.addWidget(self.testo, 1)
        self.uno = self.due = self.ok = None
        h = QHBoxLayout()
        if chiedi:
            f = QLabel(A.chiusura())
            f.setWordWrap(True)
            v.addWidget(f)
            self.uno, self.due = _Riga(A.casella_1()), _Riga(A.casella_2())
            for r in (self.uno, self.due):
                r.box.toggled.connect(self._stato)
                v.addWidget(r)
            no = QPushButton(tr("Non accetto: chiudi FreeLaserCut"))
            no.setAutoDefault(False)
            no.clicked.connect(self.reject)
            self.ok = QPushButton(tr("Accetto"))
            self.ok.setObjectName("primary")
            self.ok.clicked.connect(self.accept)
            h.addWidget(no)
            h.addStretch(1)
            h.addWidget(self.ok)
            self._stato()
        else:
            d = A.accettazione()
            if d is not None and isinstance(d.get("data"), str):
                h.addWidget(QLabel(tr("Accettate su questo computer: {0}", d["data"])))
            c = QPushButton(tr("Chiudi"))
            c.clicked.connect(self.reject)
            h.addStretch(1)
            h.addWidget(c)
        v.addLayout(h)
        s = QGuiApplication.primaryScreen()
        g = s.availableGeometry() if s is not None else None
        self.resize(min(720, g.width() - 40) if g else 720, min(680, g.height() - 60) if g else 680)

    def _stato(self, *_):
        self.ok.setEnabled(self.uno.box.isChecked() and self.due.box.isChecked())

    def accept(self):
        if self.ok is None or not self.ok.isEnabled():  # nessuna strada (Invio, codice) accetta senza le due caselle
            return
        super().accept()


def serve():
    """Vanno chieste adesso? Mai nelle prove automatiche (senza schermo): lì non c'è una persona che accetta."""
    return not os.environ.get("FLC_NO_FIRST_RUN") \
        and QGuiApplication.platformName() not in ("offscreen", "minimal") and A.da_chiedere()


def chiedi(esegui, crea=None):
    """Prima della finestra principale. `esegui` = come si apre una finestra d'avvio (run_startup_dialog).
    -> True se si può continuare."""
    if esegui((crea or AvvertenzeDialog)()) != QDialog.Accepted:
        return False
    A.accetta()
    return True
