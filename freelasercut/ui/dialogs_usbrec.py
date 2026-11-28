# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.6, funzione in prova: finestra del registratore USB dell'incisore (vedi usbrec.py).

Si apre solo con le funzioni in prova sbloccate. Avvia e ferma la registrazione, tiene solo i pacchetti
dell'incisore, mostra il riassunto e, se la persona lo chiede, manda il file all'assistenza."""
import os
import time
import zipfile

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import diag, support, usbrec
from ..profile import config_dir
from freelasercut.i18n import tr  # noqa: E402

USBPCAP_URL = "https://desowin.org/usbpcap/"


def records_dir():
    p = os.path.join(config_dir(), "registrazioni-usb")
    os.makedirs(p, exist_ok=True)
    return p


def safe_name(text):
    """Il nome scritto dalla persona -> nome di file senza caratteri strani (mai un percorso)."""
    keep = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in str(text or "").strip())
    return keep.strip("-")[:40] or "registrazione"


class UsbRecorderDialog(QDialog):
    def __init__(self, parent=None, exe=None, recorder_cls=usbrec.Recorder):
        super().__init__(parent)
        self.setWindowTitle(tr("Registratore USB dell'incisore (in prova)"))
        self.exe = exe if exe is not None else usbrec.find_usbpcapcmd()
        self._recorder_cls = recorder_cls
        self.rec = None
        self.last_file = None
        self.last_text = ""
        v = QVBoxLayout(self)
        self.intro = QLabel(tr(
            "Registra che cosa passa sul cavo USB fra il PC e l'incisore, con i tempi, mentre lavora un programma "
            "qualsiasi. Per confrontare due programmi: registra lo stesso lavoro una volta con ognuno, con due nomi "
            "diversi. Se il lavoro lo manda un altro programma, prima scollega l'incisore da FreeLaserCut.\n\n"
            "Durante la registrazione Windows chiede il permesso una volta per ogni radice USB. Alla fine si tengono "
            "solo i pacchetti dell'incisore: quelli di tastiera, mouse e altri apparecchi vengono buttati subito e i "
            "file di lavoro cancellati."))
        self.intro.setWordWrap(True)
        v.addWidget(self.intro)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Nome della registrazione:")))
        self.name = QLineEdit("stella-freelasercut")
        row.addWidget(self.name)
        v.addLayout(row)
        row = QHBoxLayout()
        self.b_start = QPushButton(tr("Avvia la registrazione"))
        self.b_stop = QPushButton(tr("Ferma e tieni solo l'incisore"))
        self.b_site = QPushButton(tr("Apri il sito di USBPcap"))
        for b in (self.b_start, self.b_stop, self.b_site):
            row.addWidget(b)
        v.addLayout(row)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        v.addWidget(self.out)
        row = QHBoxLayout()
        self.b_folder = QPushButton(tr("Apri la cartella"))
        self.b_send = QPushButton(tr("Manda all'assistenza"))
        row.addWidget(self.b_folder)
        row.addWidget(self.b_send)
        v.addLayout(row)
        self.b_start.clicked.connect(self.start)
        self.b_stop.clicked.connect(self.stop)
        self.b_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(USBPCAP_URL)))
        self.b_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(records_dir())))
        # il pulsante passa «premuto sì/no»: senza la lambda finiva al posto di «sender» (chiusura 0.23.6)
        self.b_send.clicked.connect(lambda *_: self.send())
        self.resize(640, 520)
        self._refresh()

    def _refresh(self):
        running = self.rec is not None
        ok = bool(self.exe)
        self.b_start.setEnabled(ok and not running)
        self.b_stop.setEnabled(running)
        self.b_site.setVisible(not ok)
        self.b_send.setEnabled(bool(self.last_file) and not running)
        if not ok:
            self.status.setText(tr("USBPcap non è installato su questo PC. È un programma libero che va installato a "
                                   "parte (FreeLaserCut non lo contiene): installalo dal suo sito, riavvia il PC e "
                                   "riapri questa finestra."))

    def start(self):
        if self.rec is not None or not self.exe:
            return False
        rec = self._recorder_cls(self.exe, os.path.join(records_dir(), "lavoro"))
        try:
            rec.start(safe_name(self.name.text()))
        except Exception as ex:  # noqa: BLE001 — USBPcap assente, permesso negato, radici non trovate
            try:
                rec.stop()
                rec.finish(os.path.join(records_dir(), "scartato.pcap"), keep=[])
            except Exception:  # noqa: BLE001
                pass
            self.status.setText(tr("La registrazione non è partita: {0}", ex))
            return False
        self.rec = rec
        self._t0 = time.time()
        self.status.setText(tr("Registrazione in corso. Fai il lavoro, poi premi «Ferma e tieni solo l'incisore»."))
        self._refresh()
        return True

    def stop(self):
        rec, self.rec = self.rec, None
        if rec is None:
            return None
        name = safe_name(self.name.text()) + time.strftime("-%Y%m%d-%H%M%S") + ".pcap"
        path = os.path.join(records_dir(), name)
        try:
            rec.stop()
            written, text = rec.finish(path)
        except Exception as ex:  # noqa: BLE001
            written, text = None, tr("La registrazione non si è potuta leggere: {0}", ex)
        self.last_file, self.last_text = written, text
        self.out.setPlainText(text)
        self.status.setText(tr("Salvata: {0}", os.path.basename(written)) if written else
                            tr("Niente da salvare."))
        self._refresh()
        return written

    def send(self, sender=None):
        """Manda la registrazione filtrata e il suo riassunto con lo stesso canale dei rapporti."""
        sender = sender or support.send
        if not self.last_file or not os.path.isfile(self.last_file):
            return False
        code = diag.new_code()
        zp = os.path.join(records_dir(), code + ".zip")
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(self.last_file, os.path.basename(self.last_file))
            z.writestr("registrazione-usb.txt", self.last_text)
        ok, why = sender(zp, code, summary="Registrazione USB · " + os.path.basename(self.last_file))
        self.status.setText(tr("Mandata all'assistenza: {0}", code) if ok else
                            tr("Non mandata ({0}). Il file è nella cartella delle registrazioni: {1}", why,
                               os.path.basename(zp)))
        return ok

    def closeEvent(self, ev):
        if self.rec is not None:  # mai lasciare una registrazione accesa (né i file grezzi sul disco)
            self.stop()
        super().closeEvent(ev)
