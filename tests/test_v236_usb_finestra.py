# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6: finestra del registratore USB dell'incisore (funzione in prova).

Prove: (A) il comando non si vede e non si apre senza le funzioni in prova sbloccate; sbloccate, si vede nel menu
Strumenti; (B) senza USBPcap: spiegazione e pulsante del sito, niente avvio; (C) con un registratore finto: avvia,
ferma, resta solo il file dell'incisore con il riassunto, i file grezzi spariscono; nome di file pulito; (D) invio con
lo stesso canale dei rapporti (finto): dentro lo zip solo la registrazione filtrata e il riassunto; (E) chiudere la
finestra a registrazione accesa la ferma.
Uso: python tests/test_v236_usb_finestra.py [classica|banco]
"""
import os
import struct
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import admin, usbrec  # noqa: E402
from freelasercut.ui import dialogs_usbrec as du  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.05):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def rec(t, dev, ep, transfer, completion, data=b""):
    hlen = 28 if transfer == usbrec.CONTROL else 27
    body = struct.pack("<HQIHBHHBBI", hlen, 1, 0, 9, 1 if completion else 0, 1, dev, ep, transfer, len(data))
    body += (b"\x01" if transfer == usbrec.CONTROL else b"") + data
    return struct.pack("<IIII", int(t), int((t % 1) * 1e6), len(body), len(body)) + body


HEAD = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, usbrec.LINKTYPE_USBPCAP)
DESCR = bytes([0x12, 0x01, 0x10, 0x01, 0xFF, 0, 0, 8]) + struct.pack("<HH", 0x1A86, 0x7523) + bytes([0x64, 0x02, 0, 2, 0, 1])
TASTO = b"\x00\x00\x15\x00\x00\x00\x00\x00"
FINTA = HEAD + rec(1.0, 5, 0x80, usbrec.CONTROL, True, DESCR)
for i in range(30):
    FINTA += rec(2.0 + i * 0.01, 5, 0x02, usbrec.BULK, False, b"X%d.5 S1000\n" % i)
    FINTA += rec(2.004 + i * 0.01, 5, 0x82, usbrec.BULK, True, b"ok\r\n")
    FINTA += rec(2.005 + i * 0.01, 3, 0x81, 1, True, TASTO)


class FintoRec(usbrec.Recorder):
    """USBPcap finto: una radice USB, e alla partenza scrive il file grezzo come farebbe il programma vero."""
    creati = []

    def __init__(self, exe, folder):
        class P:
            def __init__(self, args):
                self.args = args
                open(args[4], "wb").write(FINTA)

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

        super().__init__(exe, folder, popen=P,
                         run=lambda *a, **k: type("R", (), {"stdout": "interface {value=\\\\.\\USBPcap1}{display=x}\n"})())
        FintoRec.creati.append(self)


# ------------------------------------------------------------------ A. sotto password
w = MainWindow()
w.show()
spin(0.3)
admin.set_unlocked(w.qs, False)
w._apply_admin() if hasattr(w, "_apply_admin") else None
check("A0 funzioni in prova chiuse: il comando non si apre", w.usb_recorder_dialog() is None)
check("A1 …e nel menu non si vede", not w.acts["usb_recorder"].isVisible())
admin.set_unlocked(w.qs, True)
check("A2 sbloccate: la finestra si apre (ed è una sola)", w.usb_recorder_dialog() is not None
      and w.usb_recorder_dialog() is w._usbrec_dlg)
w._usbrec_dlg.close()
spin(0.1)

# ------------------------------------------------------------------ B. senza USBPcap
d0 = du.UsbRecorderDialog(w, exe="")
check("B0 senza USBPcap: avvio spento, spiegazione, pulsante del sito", not d0.b_start.isEnabled()
      and "USBPcap" in d0.status.text() and not d0.b_site.isHidden() and d0.start() is False)
d0.close()

# ------------------------------------------------------------------ C. registrazione con il registratore finto
d = du.UsbRecorderDialog(w, exe="C:/finto/USBPcapCMD.exe", recorder_cls=FintoRec)
check("C0 con USBPcap: avvio acceso, ferma e invio spenti, sito nascosto", d.b_start.isEnabled()
      and not d.b_stop.isEnabled() and not d.b_send.isEnabled() and d.b_site.isHidden())
d.name.setText("../../stella flc:1")
check("C1 il nome scritto diventa un nome di file pulito (mai un percorso)", du.safe_name(d.name.text()) == "stella-flc-1"
      and du.safe_name("") == "registrazione", du.safe_name(d.name.text()))
check("C2 avvia: registrazione accesa", d.start() is True and d.rec is not None and d.b_stop.isEnabled()
      and not d.b_start.isEnabled())
grezzi = list(FintoRec.creati[-1].raw)
scritto = d.stop()
check("C3 ferma: resta un file nella cartella delle registrazioni, con il nome pulito", bool(scritto)
      and os.path.dirname(scritto) == du.records_dir() and os.path.basename(scritto).startswith("stella-flc-1-"), scritto)
_h, pk = usbrec.read_pcap(scritto)
check("C4 nel file solo l'incisore: niente pacchetti della tastiera", {p["device"] for p in pk} == {5}
      and TASTO not in open(scritto, "rb").read())
check("C5 i file grezzi sono cancellati", grezzi and not any(os.path.exists(p) for p in grezzi), grezzi)
check("C6 riassunto mostrato: 30 righe mandate e confermate, senza G-code", "righe mandate 30" in d.out.toPlainText()
      and "confermate 30" in d.out.toPlainText() and "S1000" not in d.out.toPlainText(), d.out.toPlainText())

# ------------------------------------------------------------------ D. invio
mandati = []
ok = d.send(sender=lambda zp, code, **k: (mandati.append((zp, code, k)), (True, code))[1])
with zipfile.ZipFile(mandati[0][0]) as z:
    nomi = sorted(z.namelist())
    dentro = z.read(os.path.basename(scritto))
check("D0 mandata: nello zip la registrazione filtrata e il riassunto, nient'altro", ok and len(nomi) == 2
      and "registrazione-usb.txt" in nomi and dentro == open(scritto, "rb").read(), nomi)
check("D1 la finestra dice il codice", mandati[0][1] in d.status.text())
check("D2 invio non riuscito: lo dice e dice dov'è il file", d.send(sender=lambda *a, **k: (False, "senza rete")) is False
      and "senza rete" in d.status.text())
# chiusura della 0.23.6: il pulsante vero (prima il «premuto sì/no» del clic finiva al posto del canale di invio)
from freelasercut import support  # noqa: E402

premuti = []
vero_send = support.send
support.send = lambda zp, code, **k: (premuti.append((zp, code, k)), (True, code))[1]
errori = []
vecchio_hook = sys.excepthook
sys.excepthook = lambda *a: errori.append(a[1])
d.b_send.click()
spin(0.1)
sys.excepthook = vecchio_hook
support.send = vero_send
check("D3 premendo davvero «Manda all'assistenza» parte l'invio con il canale dei rapporti, senza errori",
      len(premuti) == 1 and not errori and premuti[0][1] in d.status.text(), (len(premuti), errori))

# ------------------------------------------------------------------ E. chiusura a registrazione accesa
check("E0 seconda registrazione avviata", d.start() is True)
grezzi2 = list(FintoRec.creati[-1].raw)
d.close()
spin(0.1)
check("E1 chiudendo la finestra la registrazione si ferma e i grezzi spariscono", d.rec is None
      and not any(os.path.exists(p) for p in grezzi2))

w.editor.dirty = False
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
