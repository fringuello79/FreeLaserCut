# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: «Risoluzione della telecamera»: le foto a ogni risoluzione, una accanto all'altra (vedi camera_misure).

La persona guarda le foto e tocca quella in cui si vede tutto il piano. Accanto a ognuna FreeLaserCut scrive se
inquadra tutto o se ne perde una parte, quando riesce a confrontarle, e propone la migliore.
"""
import sys
import threading

import cv2
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

from .. import camera as camera_mod
from .. import camera_misure
from ..i18n import tr
from ..theme import C

FOTO = (232, 174)
COLONNE = 3


def collegamento(fai, testa=False):
    """La riga da premere sotto la telecamera scelta."""
    lab = QLabel()
    lab.setTextFormat(Qt.RichText)
    lab.setWordWrap(True)
    testo = (tr("Immagine poco nitida? Cambia risoluzione…") if testa
             else tr("Vedi solo una parte del piano, o poco nitido? Cambia risoluzione…"))
    lab.setText(f"<a href='#' style='color:{C['accent_hi']}'>{testo}</a>")
    lab.setCursor(Qt.PointingHandCursor)
    lab.linkActivated.connect(lambda *_: fai())
    lab.hide()
    return lab


class RisoluzioneDialog(QDialog):
    _trovata = Signal(object)
    _finito = Signal()

    def __init__(self, parent, index, ora, calibrata=None, testa=False):
        super().__init__(parent)
        self.index, self.ora, self.testa = index, tuple(ora or ()), testa
        self.calibrata = tuple(calibrata) if calibrata is not None else None
        self.voci, self.bottoni = [], []
        self.toccata = False  # la persona ha già scelto: la proposta non le cambia più la scelta
        self._ferma = False
        self.cerca = True
        self.setWindowTitle(tr("Risoluzione della telecamera"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        t = QLabel(tr("Tocca la foto più nitida: sulla testa conta più di quanto inquadra.") if testa else
                   tr("Tocca la foto in cui si vede tutto il piano. Se più foto lo vedono tutto, prendi quella con i "
                      "numeri più alti: è la più nitida."))
        t.setWordWrap(True)
        lay.addWidget(t)
        dentro = QWidget()
        self.griglia = QGridLayout(dentro)
        self.griglia.setContentsMargins(0, 0, 0, 0)
        self.griglia.setSpacing(8)
        self.griglia.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(dentro)
        area.setMinimumSize((FOTO[0] + 26) * COLONNE + 30, 2 * (FOTO[1] + 62))
        lay.addWidget(area, 1)
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(6)
        lay.addWidget(self.barra)
        self.stato = QLabel(tr("Provo le risoluzioni una alla volta: può volerci un minuto. Lascia accesa la luce e non "
                               "muovere niente."))
        self.stato.setWordWrap(True)
        self.stato.setObjectName("muted")
        lay.addWidget(self.stato)
        self.avviso = QLabel()
        self.avviso.setWordWrap(True)
        self.avviso.setStyleSheet(f"color:{C['warn']};")
        self.avviso.hide()
        lay.addWidget(self.avviso)
        riga = QHBoxLayout()
        self.b_basta = QPushButton(tr("Basta così"))
        self.b_basta.setToolTip(tr("Smette di cercare: scegli fra le foto già arrivate"))
        self.b_basta.clicked.connect(self.basta)
        riga.addWidget(self.b_basta)
        riga.addStretch(1)
        self.b_no = QPushButton(tr("Annulla"))
        self.b_no.clicked.connect(self.reject)
        self.b_si = QPushButton(tr("Usa questa"))
        self.b_si.setObjectName("primary")
        self.b_si.setDefault(True)
        self.b_si.setEnabled(False)
        self.b_si.clicked.connect(self.accept)
        riga.addWidget(self.b_no)
        riga.addWidget(self.b_si)
        lay.addLayout(riga)
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.gruppo.idClicked.connect(self._tocca)
        self._trovata.connect(self._aggiungi)
        self._finito.connect(self._fine)
        self._giro = camera_mod.misure_possibili(index, basta=lambda: self._ferma, testa=testa)
        self._filo = None
        if sys.platform == "darwin":  # sul Mac le telecamere si aprono solo dal filo della finestra: una per volta
            QTimer.singleShot(50, self._passo)
        else:
            self._filo = threading.Thread(target=self._lavora, daemon=True, name="flc-risoluzioni")
            self._filo.start()

    # ---- ricerca
    def _lavora(self):
        try:
            for v in self._giro:
                self._trovata.emit(v)
        except Exception as exc:  # noqa: BLE001 — una camera che si stacca a metà: si sceglie fra quelle arrivate
            camera_mod.cam_log(f"camera {self.index}: ricerca delle risoluzioni interrotta: {exc}")
        self._finito.emit()

    def _passo(self):
        try:
            v = next(self._giro, None)
        except Exception as exc:  # noqa: BLE001
            camera_mod.cam_log(f"camera {self.index}: ricerca delle risoluzioni interrotta: {exc}")
            v = None
        if v is None:
            self._finito.emit()
            return
        self._aggiungi(v)
        QTimer.singleShot(20, self._passo)

    def basta(self):
        self._ferma = True
        self.b_basta.setEnabled(False)
        self.stato.setText(tr("Finisco la prova in corso…"))

    def aspetta(self):
        """La camera dev'essere libera prima che qualcuno la riapra."""
        self._ferma = True
        if self._filo is not None:
            from PySide6.QtCore import QEventLoop
            from PySide6.QtWidgets import QApplication

            while self._filo.is_alive():
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
                self._filo.join(0.02)

    # ---- foto
    def _aggiungi(self, v):
        from ..camera_panel import to_qimage

        v = dict(v)
        foto = v["foto"]
        k = min(FOTO[0] / foto.shape[1], FOTO[1] / foto.shape[0])
        v["mini"] = cv2.resize(foto, (max(int(foto.shape[1] * k), 1), max(int(foto.shape[0] * k), 1)),
                               interpolation=cv2.INTER_AREA)
        if foto.shape[1] > 960:  # per il confronto basta così: cinque megapixel per otto foto sono memoria sprecata
            v["foto"] = cv2.resize(foto, (960, int(round(foto.shape[0] * 960 / foto.shape[1]))),
                                   interpolation=cv2.INTER_AREA)
        b = QToolButton()
        b.setCheckable(True)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setIcon(QIcon(QPixmap.fromImage(to_qimage(v["mini"]))))
        b.setIconSize(QSize(*FOTO))
        b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet(f"QToolButton{{border:2px solid {C['border']};border-radius:8px;padding:6px;}}"
                        f"QToolButton:checked{{border:3px solid {C['accent']};}}")
        n = len(self.voci)
        self.voci.append(v)
        self.bottoni.append(b)
        self.gruppo.addButton(b, n)
        self.griglia.addWidget(b, n // COLONNE, n % COLONNE)
        self._scritte([None] * len(self.voci))

    def _scritte(self, viste, migliore=None):
        for i, (v, b) in enumerate(zip(self.voci, self.bottoni)):
            righe = [f"{v['misura'][0]} × {v['misura'][1]}" + (("  ·  " + tr("in uso")) if v["misura"] == self.ora else "")]
            p = viste[i]
            if i == migliore:
                righe.append("✓ " + tr("consigliata"))
            elif p is not None and p < camera_misure.TUTTO:
                righe.append("⚠ " + tr("inquadra il {0}% in meno", int(round((1 - p) * 100))))
            else:
                righe.append(" ")
            b.setText("\n".join(righe))
        self.viste = viste

    def _fine(self):
        self.cerca = False
        self.barra.hide()
        self.b_basta.hide()
        if not self.voci:
            self.stato.setText(tr("La telecamera non ha dato nessuna immagine. Controlla il cavo e la luce, poi riprova."))
            return
        viste = camera_misure.confronta([v["foto"] for v in self.voci])
        for v in self.voci:
            v.pop("foto", None)
        mig = camera_misure.consigliata([(v["misura"], p) for v, p in zip(self.voci, viste)], self.testa)
        self._scritte(viste, mig)
        if len(self.voci) == 1:
            self.stato.setText(tr("Questa telecamera dà una sola risoluzione."))
        elif mig is None:
            self.stato.setText(tr("Non riesco a dire da solo quale inquadra di più: guarda i bordi delle foto e scegli."))
        else:
            self.stato.setText(tr("Finito: guarda le foto e scegli."))
        if not self.toccata:
            i = mig if mig is not None else next((n for n, v in enumerate(self.voci) if v["misura"] == self.ora), None)
            if i is not None:
                self.bottoni[i].setChecked(True)
                self._segna(i)

    def _tocca(self, i):
        self.toccata = True
        self._segna(i)

    def _segna(self, i):
        self.b_si.setEnabled(True)
        m = self.voci[i]["misura"]
        self.avviso.setVisible(self.calibrata is not None and m != self.calibrata)
        if self.calibrata is not None and m != self.calibrata:
            self.avviso.setText(tr("Con {0} × {1} la calibrazione va rifatta. Quella di adesso resta salvata e torna "
                                   "buona se rimetti {2} × {3}.", *m, *self.calibrata))

    def scelta(self):
        i = self.gruppo.checkedId()
        return self.voci[i] if 0 <= i < len(self.voci) else None


def chiedi(parent, index, ora, calibrata=None, testa=False):
    """-> {"modo", "chiedi", "misura"} o None. La camera dev'essere chiusa; al ritorno è di nuovo libera."""
    dlg = RisoluzioneDialog(parent, index, ora, calibrata, testa)
    try:
        ok = dlg.exec() == QDialog.Accepted
    finally:
        dlg.aspetta()
    v = dlg.scelta() if ok else None
    dlg.deleteLater()
    return v
