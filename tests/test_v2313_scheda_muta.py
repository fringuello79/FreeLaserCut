# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.13 (rapporto FLC-20261207-1220-9955, iKier X5 Pro su COM5): porta aperta ma la scheda non manda niente, nemmeno
dopo il Ctrl+X e il riavvio dalle linee della porta. La finestra mostrava insieme «Pronta» (in verde) e «Laser non
connesso» accanto al pulsante «Disconnetti»: due cose false. E nel registro della comunicazione i tentativi di
risveglio non c'erano, si dovevano indovinare dai tempi.
Ora: finché la scheda non ha mandato niente la pastiglia dice «In attesa» (poi «Non risponde» insieme all'avviso), la
riga del pannello Laser dice che la porta è aperta e si aspetta la scheda; il registro scrive il Ctrl+X, il riavvio
dalle linee e che dopo i riavvii la scheda è ancora muta. Con una scheda che risponde tutto è come prima.
Uso: python tests/test_v2313_scheda_muta.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import diag, grbl  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.sim import SimSerial  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def until(fn, t=12.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.01)
    return fn()


class Muta:
    """Scheda che non manda niente, qualunque cosa si faccia (anche il riavvio dalle linee DTR/RTS)."""

    def __init__(self, *a, **k):
        self.dtr = True
        self.rts = True
        self.scritto = b""
        self.is_open = True

    def write(self, data):
        self.scritto += bytes(data)
        return len(data)

    def readline(self):
        time.sleep(0.05)
        return b""

    def flush(self):
        pass

    def reset_input_buffer(self):
        pass

    def reset_output_buffer(self):
        pass

    def close(self):
        self.is_open = False

    @property
    def in_waiting(self):
        return 0


class Sveglia(SimSerial):
    """Scheda muta finché non arriva il riavvio dalle linee (RTS acceso e poi spento con DTR spento): poi GRBL."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        with self._cv:
            self._out.clear()
        self.awake = False
        self._dtr = self._rts = True

    @property
    def dtr(self):
        return self._dtr

    @dtr.setter
    def dtr(self, v):
        self._dtr = bool(v)

    @property
    def rts(self):
        return self._rts

    @rts.setter
    def rts(self, v):
        v = bool(v)
        if self._rts and not v and not self._dtr:
            self.awake = True
            self._emit("\r\nGrbl 1.1h ['$' for help]\r\n")
        self._rts = v

    def write(self, data):
        if not self.awake:
            return len(data)
        return super().write(data)

    def readline(self):
        if not self.awake:
            time.sleep(0.05)
            return b""
        return super().readline()


SCHEDA = {"cls": Muta}


class Modulo:
    @staticmethod
    def Serial(*a, **k):
        return SCHEDA["cls"]()


grbl.serial = Modulo
w = main_window.MainWindow()
w.resize(1300, 850)
w.show()
spin(0.3)
ctl = w.ctl
# tempi accorciati (sono gli stessi passi: Ctrl+X, riavvio dalle linee, attesa dell'avvio, avviso della finestra)
ctl.WAKE_AFTER_S = 0.4
ctl.BOOT_WAIT_S = 0.4
w.SILENT_MS = 2600
log = diag.CommLog(ctl)


def pill():
    return w.pill.text()


def banco_pill():
    b = getattr(w, "banco", None)
    return b.pill.text() if b is not None and hasattr(b, "pill") else ""


# ------------------------------------------------------------------ M: scheda muta
check("M0 la porta si apre", ctl.connect_port("COM7", 115200))
spin(0.15)
check("M1 appena collegati la scheda non ha ancora mandato niente: board_silent", ctl.board_silent())
check("M2 la pastiglia dice «In attesa», non «Pronta»", pill() == "In attesa", pill())
check("M3 la riga del pannello Laser dice che la porta è aperta e si aspetta la scheda (non «Laser non connesso»)",
      w.laser.state.text().startswith("Porta aperta") and "non connesso" not in w.laser.state.text(),
      w.laser.state.text())
if UI == "banco":
    check("M4 Banco: la pastiglia in alto dice «In attesa»", "In attesa" in banco_pill() and "Pronta" not in banco_pill(),
          banco_pill())
until(lambda: any("ancora mandato niente" in t for _, _k, t in log.lines), 6.0)
note = [t for _t, k, t in log.lines if k == "#"]
check("M5 nel registro della comunicazione: il Ctrl+X, il riavvio dalle linee DTR/RTS e che la scheda resta muta",
      any("Ctrl+X" in t and "reset" in t for t in note) and any("DTR/RTS" in t for t in note)
      and any("ancora mandato niente" in t for t in note), note)
until(lambda: pill() == "Non risponde", 4.0)
check("M6 quando compare l'avviso la pastiglia dice «Non risponde»", pill() == "Non risponde"
      and w.banner.isVisible(), (pill(), w.banner.isVisible()))
if UI == "banco":
    check("M7 Banco: anche la pastiglia in alto dice «Non risponde»", "Non risponde" in banco_pill(), banco_pill())
testo_log = log.text()
check("M8 il registro salvato nel rapporto contiene i tentativi", "DTR/RTS" in testo_log and "Ctrl+X" in testo_log)
ctl.disconnect_port()
spin(0.3)
check("M9 scollegati: «Disconnessa» e «Laser non connesso» come prima",
      pill() == "Disconnessa" and "non connesso" in w.laser.state.text(), (pill(), w.laser.state.text()))

# ------------------------------------------------------------------ S: scheda che si sveglia con il riavvio
SCHEDA["cls"] = Sveglia
log.lines.clear()
ctl.connect_port("COM7", 115200)
spin(0.1)
prima = pill()
ok = until(lambda: ctl.status_time > ctl.connected_t, 8.0)
spin(0.3)
check("S1 scheda che riparte dopo il riavvio dalle linee: prima «In attesa», poi «Pronta»",
      prima == "In attesa" and ok and pill() == "Pronta" and not ctl.board_silent(), (prima, pill()))
check("S2 …e la riga del pannello Laser diventa lo stato della scheda", w.laser.state.text().startswith("●"),
      w.laser.state.text())
check("S3 …nel registro il riavvio, ma non «ancora muta»",
      any("DTR/RTS" in t for _a, _b, t in log.lines) and not any("ancora mandato niente" in t for _a, _b, t in log.lines))
ctl.disconnect_port()
spin(0.3)

# ------------------------------------------------------------------ N: scheda normale (simulatore)
log.lines.clear()
ctl.connect_port(SIM_PORT)
ok = until(lambda: ctl.status_time > ctl.connected_t, 5.0)
spin(0.3)
check("N1 con una scheda che risponde subito: «Pronta» come prima, nessun riavvio nel registro",
      ok and "Pronta" in pill() and not any("Ctrl+X" in t for _a, _b, t in log.lines), (pill(), list(log.lines)[:3]))
ctl.disconnect_port()
spin(0.3)

# ------------------------------------------------------------------ T: traduzioni
FRASI = ["In attesa", "Non risponde", "Porta aperta: aspetto che la scheda risponda…"]
manca = []
for lang in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8"))
    manca += [(lang, f) for f in FRASI if not cat.get(f) or cat.get(f) == f]
check("T le tre frasi nuove sono tradotte nelle cinque lingue", not manca, manca)

# ------------------------------------------------------------------ X: guasti voluti
SCHEDA["cls"] = Muta
vero = GrblController.board_silent
GrblController.board_silent = lambda self: False  # come la 0.23.12: «Pronta» subito
ctl.connect_port("COM7", 115200)
spin(0.15)
check("X1 guasto voluto «nessuna attesa»: M2 se ne accorge (la pastiglia direbbe «Pronta»)", pill() == "Pronta",
      pill())
ctl.disconnect_port()
spin(0.3)
GrblController.board_silent = vero
log.lines.clear()
ctl.note.disconnect(log._note)  # i fatti non arrivano più al registro
ctl.connect_port("COM7", 115200)
spin(2.5)
check("X2 guasto voluto «niente nel registro»: M5 se ne accorge",
      not any("DTR/RTS" in t for _a, _b, t in log.lines))
ctl.disconnect_port()
spin(0.3)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
