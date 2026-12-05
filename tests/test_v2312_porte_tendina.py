# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — la tendina delle porte è sempre aggiornata (Francesco, email del 4/12/2026).

Segnalazione: la COM5 si vedeva in «Riconosci la macchina» ma non nella scheda Laser. Causa: le due parti leggono lo
stesso elenco (machines.describe_ports), ma la finestra lo legge quando si apre, la tendina solo all'avvio e con
«Cerca di nuovo le porte USB». Una macchina collegata dopo l'avvio c'era da una parte e non dall'altra.
Ora: la tendina rilegge l'elenco quando la si apre e quando si chiude «Riconosci la macchina».
Casi: A apertura della tendina (porta nuova, porta tolta, scelta che resta, simulatore, collegati non si tocca,
errore di lettura); B dopo «Riconosci la macchina»; C il pulsante resta com'era; X guasti voluti.
Uso: python tests/test_v2312_porte_tendina.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from freelasercut import machines  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import dialogs_machine  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def porta(dev, laser=True):
    if laser:
        return machines.PortInfo(dev, "USB-SERIAL CH340", 0x1A86, 0x7523, chip="CH340", driver="wch", likely=True)
    return machines.PortInfo(dev, "Porta di comunicazione")


FINTE = []
letture = []


def finte(*a, **k):
    letture.append(1)
    return list(FINTE)


machines.describe_ports = finte
w = mw.MainWindow()
mw.apply_look(app) if hasattr(mw, "apply_look") else None
w.k40_seen = lambda: False
w.show()
app.processEvents()
pc = w.port_combo
_apri = QComboBox.showPopup
aperte = []
QComboBox.showPopup = lambda self: aperte.append(self)  # la tendina vera, senza schermo, non serve: basta sapere che si apre


def voci():
    return [pc.itemData(i) for i in range(pc.count())]


def apri():
    n = len(aperte)
    pc.showPopup()
    app.processEvents()
    return len(aperte) == n + 1


# ------------------------------------------------------------------ A: aprendo la tendina
print("A. Aprendo la tendina")
check("A1 all'avvio senza macchine: simulatore e «Scrivi la porta a mano…», niente COM5",
      "COM5" not in voci() and SIM_PORT in voci() and voci()[-1] == mw.MANUAL_PORT, voci())
FINTE.append(porta("COM5"))
check("A2 collegata la macchina dopo l'avvio, senza fare niente la tendina non lo sa ancora (era il difetto)",
      "COM5" not in voci())
n = len(letture)
check("A3 aprendo la tendina l'elenco si rilegge: la COM5 c'è, con la stella, e la tendina si apre davvero",
      apri() and len(letture) == n + 1 and "COM5" in voci() and pc.itemText(pc.findData("COM5")).startswith("★"), voci())
check("A4 …ed è la porta proposta (prima c'era il simulatore: una porta con un laser passa davanti)",
      pc.currentData() == "COM5", pc.currentData())
check("A5 l'ultima voce resta «Scrivi la porta a mano…», una volta sola; nessuna porta doppia",
      voci()[-1] == mw.MANUAL_PORT and len(voci()) == len(set(voci())), voci())
FINTE.append(porta("COM7"))
FINTE.append(porta("COM1", laser=False))
apri()
check("A6 altre due porte: compaiono; la COM5 scelta resta scelta",
      {"COM5", "COM7", "COM1"} <= set(voci()) and pc.currentData() == "COM5", (voci(), pc.currentData()))
pc.setCurrentIndex(pc.findData("COM7"))
w._port_idx = pc.currentIndex()
w.qs.setValue("port", "COM5")
apri()
check("A7 scelta a mano la COM7 (l'ultima usata è la COM5): riaprendo la tendina resta la COM7",
      pc.currentData() == "COM7", pc.currentData())
FINTE[:] = [p for p in FINTE if p.device != "COM7"]
apri()
check("A8 staccata la COM7: sparisce dall'elenco e si torna all'ultima porta usata (COM5)",
      "COM7" not in voci() and pc.currentData() == "COM5", (voci(), pc.currentData()))
pc.setCurrentIndex(pc.findData(SIM_PORT))
w.qs.setValue("port", "")
apri()
check("A9 scelto il simulatore con un laser collegato: aprendo la tendina passa davanti il laser, come con il "
      "pulsante (regola della 0.23.11)", pc.currentData() == "COM5", pc.currentData())
FINTE[:] = [porta("COM1", laser=False)]
pc.setCurrentIndex(pc.findData(SIM_PORT))
apri()
check("A10 senza laser collegati il simulatore scelto resta: nessun salto su una porta che non è un laser",
      pc.currentData() == SIM_PORT and "COM5" not in voci(), (pc.currentData(), voci()))


def rotta(*a, **k):
    raise OSError("elenco delle porte non leggibile")


prima = voci()
machines.describe_ports = rotta
ok_aperta = apri()
machines.describe_ports = finte
check("A11 se leggere le porte dà errore la tendina si apre lo stesso",
      ok_aperta, (prima, voci()))
apri()
check("A12 …e alla lettura dopo l'elenco torna giusto", SIM_PORT in voci() and voci()[-1] == mw.MANUAL_PORT, voci())
# collegati: la tendina è spenta e non si rilegge niente
FINTE[:] = [porta("COM5")]
apri()
pc.setCurrentIndex(pc.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected, 8)
FINTE.append(porta("COM9"))
n = len(letture)
w._ports_before_popup()
check("A13 collegati (qui al simulatore): la tendina è spenta e l'elenco non si tocca",
      w.ctl.connected and not pc.isEnabled() and len(letture) == n and "COM9" not in voci()
      and pc.currentData() == SIM_PORT, (w.ctl.connected, pc.isEnabled(), voci()))
w.toggle_connection()
until(lambda: not w.ctl.connected, 8)
apri()
check("A14 scollegati: la tendina torna a rileggere (COM9 c'è)", "COM9" in voci())

# ------------------------------------------------------------------ B: dopo «Riconosci la macchina»
print("B. Dopo «Riconosci la macchina»")


class FintaFinestra:
    fai = None

    def __init__(self, main):
        self.main = main

    def exec(self):
        if FintaFinestra.fai:
            FintaFinestra.fai(self.main)
        return 0


_vera = dialogs_machine.MachineWizard
dialogs_machine.MachineWizard = FintaFinestra
FINTE[:] = [porta("COM5")]
w.qs.setValue("port", "")
w.refresh_ports()
FINTE.append(porta("COM6"))
pc.setCurrentIndex(pc.findData("COM5"))
FintaFinestra.fai = None
w.identify_machine()
check("B1 una porta comparsa mentre la finestra era aperta c'è anche nella scheda Laser; la scelta di prima resta",
      "COM6" in voci() and pc.currentData() == "COM5", (voci(), pc.currentData()))
FintaFinestra.fai = lambda m: m.qs.setValue("port", "COM6")  # «Salva profilo» senza collegarsi: la finestra scrive la porta
w.identify_machine()
check("B2 se nella finestra si è scelta e salvata la COM6, la scheda Laser propone la COM6",
      pc.currentData() == "COM6", pc.currentData())
pc.setCurrentIndex(pc.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected, 8)
FINTE.append(porta("COM8"))
n = len(letture)
FintaFinestra.fai = None
w.identify_machine()
check("B3 aperta da collegati: chiudendola l'elenco non si tocca", len(letture) == n and "COM8" not in voci()
      and pc.currentData() == SIM_PORT)
w.toggle_connection()
until(lambda: not w.ctl.connected, 8)
dialogs_machine.MachineWizard = _vera

# ------------------------------------------------------------------ C: il pulsante resta com'era
print("C. Il pulsante «Cerca di nuovo le porte USB»")
FINTE[:] = [porta("COM5"), porta("COM7")]
w.qs.setValue("port", "COM5")
w.refresh_ports()
pc.setCurrentIndex(pc.findData("COM7"))
w.btn_refresh.click()
app.processEvents()
check("C1 il pulsante riparte dall'ultima porta usata (COM5), come prima", pc.currentData() == "COM5", pc.currentData())
FINTE[:] = []
w.qs.setValue("port", SIM_PORT)
w.refresh_ports()
check("C2 senza porte: simulatore (ultimo usato) e porta a mano", pc.currentData() == SIM_PORT
      and voci() == [SIM_PORT, mw.MANUAL_PORT], voci())

# ------------------------------------------------------------------ X: guasti voluti
print("X. Guasti voluti")
FINTE[:] = []
w.refresh_ports()
FINTE.append(porta("COM5"))
vero = pc.before_popup
pc.before_popup = None
apri()
check("X1 guasto «la tendina non rilegge»: la COM5 non compare (A3 lo vede)", "COM5" not in voci())
pc.before_popup = vero
apri()
check("X2 rimessa a posto, compare", "COM5" in voci())
FINTE.append(porta("COM7"))
pc.setCurrentIndex(pc.findData("COM5"))
w.qs.setValue("port", "COM7")
vera_rp = w.refresh_ports
w.refresh_ports = lambda *a, **k: vera_rp()
apri()
check("X3 guasto «la scelta non resta»: aprendo la tendina si salta all'ultima usata (A7 lo vede)",
      pc.currentData() == "COM7")
del w.refresh_ports
pc.setCurrentIndex(pc.findData("COM5"))
apri()
check("X4 rimessa a posto, la COM5 scelta resta", pc.currentData() == "COM5")
QComboBox.showPopup = _apri

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
w.close()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
