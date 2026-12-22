# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: rapporti del 17 e 18/12/2026.

R. FLC-20261217-1823-1BAA: angolo scritto nella barra con un gruppo selezionato, Invio, poi trascinamento: il gruppo
   girava una seconda volta. Dopo Invio la casella torna a 0 (per un gruppo l'angolo è relativo), ma con il campo ancora a
   fuoco il testo restava il numero scritto: uscendo dal campo veniva applicato di nuovo.
C. FLC-20261218-1051-4C49: il Contorno accende l'anteprima arancione del lavoro; finito il giro restava accesa fino alla
   modifica successiva. Ora si spegne, se prima del Contorno non c'era e sta sopra il disegno; quella già accesa prima
   resta, e resta anche quella lontana dal disegno («qui verrà inciso», partenza dalla testa: decisione della 0.23.9).
W. FLC-20261217-1526-EF6B: calibrazione del piano con la webcam del portatile («Integrated Camera»): prima di muovere la
   macchina FreeLaserCut lo dice e propone l'altra camera.
S. «QLocalSocket already deleted» (ultimo errore nei rapporti 1BAA e 4C49): la seconda copia del programma se ne va mentre
   la prima apre il file chiesto; la risposta non si può più mandare e non deve diventare un errore.

Uso: python tests/test_v2319_rapporti.py [classica|banco]"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ["FLC_NO_UPDATE"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import camera as camera_mod  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import widgets  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []
UI = os.environ["FLC_UI"]


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        spin(0.02)
    return bool(fn())


# ------------------------------------------------------------------------------------------------ R. campo numerico
print("R. Angolo scritto nella barra, con un gruppo")


def campo_a_fuoco():
    f = widgets.NumField(0.0, decimals=2, suffix="°")
    f.hasFocus = lambda: True  # offscreen il fuoco vero non c'è: il campo «crede» di averlo
    got = []
    f.committed.connect(got.append)
    return f, got


def scrivi(f, txt):
    f.setText(txt)
    f.setModified(True)  # come quando la persona scrive


f, got = campo_a_fuoco()
scrivi(f, "45")
f.editingFinished.emit()  # Invio
f.setValue(0.0)  # il programma: per un gruppo la casella torna a 0
check("R1 dopo Invio il testo segue il valore messo dal programma, anche con il campo a fuoco", f.text() == "0.00°",
      f.text())
f.editingFinished.emit()  # uscita dal campo
check("R2 uscendo dal campo non si applica una seconda volta", got == [45.0], got)
f, got = campo_a_fuoco()
scrivi(f, "12")
f.setValue(5.0)  # aggiornamento mentre la persona sta scrivendo
check("R3 mentre la persona scrive, il testo non viene sovrascritto", f.text() == "12", f.text())
f.editingFinished.emit()
check("R4 …e con Invio vale quello che ha scritto", got == [12.0] and f.value() == 12.0, (got, f.value()))

f, got = campo_a_fuoco()
f.selectAll()
f.setValue(0.0)  # aggiornamento con lo stesso valore: il testo non si tocca
check("R4b campo a fuoco, tutto selezionato, stesso valore: la selezione resta", f.selectedText() == f.text() != "")
f.setValue(7.0)  # valore nuovo: testo nuovo, ancora tutto selezionato (chi scrive lo sostituisce, non scrive in coda)
check("R4c …e con un valore nuovo il testo cambia e resta tutto selezionato", f.text() == "7.00°"
      and f.selectedText() == f.text(), (f.text(), f.selectedText()))

w = MainWindow()
ed = w.editor
fr = w.numeric.fr
fr.hasFocus = lambda: True


def gruppo():
    ed.doc.shapes.clear()
    ed.selection = []
    a, b = RectShape(40, 10), RectShape(10, 30)
    a.apply(QTransform.fromTranslate(50, 50))
    b.apply(QTransform.fromTranslate(100, 60))
    ed.add([a, b])
    ed.select([a, b])
    ed.group()
    spin(0.05)


def misura():
    b = ed.selection_bounds()
    return round(b.width(), 3), round(b.height(), 3)


gruppo()
m0 = misura()
scrivi(fr, "90")
fr.editingFinished.emit()
spin(0.05)
m1 = misura()
fr.editingFinished.emit()  # la persona clicca sul piano per trascinare
spin(0.05)
m2 = misura()
check("R5 gruppo: 90° con Invio girano il gruppo (larghezza e altezza scambiate)", m1 == (m0[1], m0[0]), (m0, m1))
check("R6 gruppo: uscendo dal campo resta a 90° (prima arrivava a 180°, cioè «all'angolo di prima»)", m2 == m1,
      (m1, m2))
n_ruota = sum(1 for u in ed.undo_stack[-3:] if "Ruota" in str(u))
check("R7 una sola «Ruota» nella cronologia", n_ruota == 1, [str(u)[:30] for u in ed.undo_stack[-3:]])

# guasto messo apposta: il campo come nella 0.23.18 (testo tenuto finché il campo ha il fuoco)
_sv = widgets.NumField.setValue


def vecchio_setValue(self, v, emit=False):
    self._value = float(v)
    if not self.hasFocus():
        self._show()
    if emit:
        self.committed.emit(self._value)


widgets.NumField.setValue = vecchio_setValue
gruppo()
scrivi(fr, "90")
fr.editingFinished.emit()
spin(0.05)
g1 = misura()
fr.editingFinished.emit()
spin(0.05)
g2 = misura()
widgets.NumField.setValue = _sv
check("R8 guasto: con il campo di prima il gruppo gira di nuovo uscendo dal campo (la prova R6 se ne accorge)", g2 != g1,
      (g1, g2))

# ------------------------------------------------------------------------------------------------ C. Contorno
print("C. Anteprima del Contorno")
gruppo()
ed.select([])
w.ctl.connect_port(SIM_PORT)
until(lambda: w.ctl.board_settings.get(130) is not None)
w.ctl.sim.speedup = 20
w.ctl.home()
until(lambda: w.ctl.homed and w.ctl.last_status.get("state") == "Idle", 15)
spin(0.2)
w.canvas.clear_preview()
w.frame_job("box")
acceso = w.canvas.has_preview()
fine = until(lambda: getattr(w.ctl, "_frame_kind", None) is None and w.ctl.last_status.get("state") == "Idle", 20)
spin(0.6)
check("C1 durante il Contorno l'anteprima arancione si vede", acceso)
check("C2 a giro finito si spegne (prima non c'era)", fine and not w.canvas.has_preview(), (fine, w.canvas.has_preview()))
w.build_job()  # anteprima sul piano accesa prima del Contorno (come dopo «Anteprima», senza la sua finestra)
spin(0.1)
w.frame_job("box")
until(lambda: getattr(w.ctl, "_frame_kind", None) is None and w.ctl.last_status.get("state") == "Idle", 20)
spin(0.6)
check("C3 un'anteprima già accesa prima del Contorno resta", w.canvas.has_preview())
w.canvas.clear_preview()
w.frame_job("box")
spin(0.1)
w.ctl.stop_job()
until(lambda: getattr(w.ctl, "_frame_kind", None) is None, 20)
spin(0.6)
check("C4 Contorno fermato con Stop: l'anteprima si spegne lo stesso", not w.canvas.has_preview())
# guasto: senza il controllo di fine giro l'anteprima resta (la prova C2 se ne accorge)
_fc = w._fine_contorno
w._fine_contorno = lambda: None
until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.job_active, 15)
if w.ctl.last_status.get("state") == "Alarm":
    w.ctl.home()
    until(lambda: w.ctl.last_status.get("state") == "Idle", 15)
w.canvas.clear_preview()
w.frame_job("box")
until(lambda: getattr(w.ctl, "_frame_kind", None) is None and w.ctl.last_status.get("state") == "Idle", 20)
spin(0.6)
check("C5 guasto: senza la fine del giro l'anteprima resta accesa", w.canvas.has_preview())
w._fine_contorno = _fc
w.canvas.clear_preview()
sl = w.laser.start_from
sl.setCurrentIndex(sl.findData("current"))
w.ctl.jog(-60, -40, 6000)  # la testa lontana dal disegno: il lavoro partirà da lì
until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.busy, 20)
spin(0.4)
w.frame_job("box")
until(lambda: getattr(w.ctl, "_frame_kind", None) is None and w.ctl.last_status.get("state") == "Idle", 20)
spin(0.6)
check("C6 partenza dalla testa: l'anteprima lontana dal disegno («qui verrà inciso») resta, come dalla 0.23.9",
      w.canvas.has_preview() and w.canvas.preview_note != "", (w.canvas.has_preview(), w.canvas.preview_note))
sl.setCurrentIndex(sl.findData("absolute"))
w.canvas.clear_preview()
w.ctl.disconnect_port()
spin(0.2)

# ------------------------------------------------------------------------------------------------ W. webcam integrata
print("W. Webcam del portatile")
casi = {"Integrated Camera": True, "Integrated Webcam": True, "HP TrueVision HD Camera": False, "FaceTime HD Camera": True,
        "Sculpfun iCAM": False, "Creality Falcon Camera": False, "USB Camera": False, "Встроенная камера": True,
        "Fotocamera integrata": True, "": False, None: False}
sbagli = {k: v for k, v in casi.items() if camera_mod.sembra_integrata(k) != v}
check("W1 i nomi delle webcam integrate si riconoscono, quelle esterne no", not sbagli, sbagli)
camera_mod.NAMES.clear()
camera_mod.NAMES.update({0: "Sculpfun iCAM", 1: "Integrated Camera"})
check("W2 aperta la webcam del portatile e c'è la camera del laser: propone quella",
      camera_mod.altra_camera_esterna(1) == (0, "Sculpfun iCAM"), camera_mod.altra_camera_esterna(1))
check("W3 aperta la camera del laser: niente da dire", camera_mod.altra_camera_esterna(0) is None)
camera_mod.NAMES.clear()
camera_mod.NAMES.update({0: "Integrated Camera"})
check("W4 c'è solo la webcam del portatile: non blocca (si va avanti come prima)", camera_mod.altra_camera_esterna(0) is None)
check("W5 camera di rete o senza numero: niente da dire", camera_mod.altra_camera_esterna("http://x") is None
      and camera_mod.altra_camera_esterna(None) is None)
src = open(os.path.join(ROOT, "freelasercut", "camera_panel.py"), encoding="utf-8").read()
i = src.index("    def _start_autocam(self, method):")
check("W6 il controllo sta all'inizio di ogni calibrazione del piano, prima di muovere la macchina",
      0 < src.find("if not self._camera_del_piano_ok():", i) < src.index("self.autocam = AutoCam(", i))
camera_mod.NAMES.clear()

# ------------------------------------------------------------------------------------------------ S. seconda copia
print("S. Richiesta di una seconda copia del programma")
from freelasercut import single  # noqa: E402


class SockSparito:
    """Collegamento che Qt ha già cancellato mentre si apriva il file (come nei rapporti 1BAA e 4C49)."""

    def __init__(self):
        self.dati = f"{single.MAGIC}\nprogetto.flcut\n{single.END}\n".encode("utf-8")

    def readAll(self):
        d, self.dati = self.dati, b""

        class _B:
            def __init__(s, x):
                s.x = x

            def data(s):
                return s.x
        return _B(d)

    def write(self, _b):
        raise RuntimeError("libshiboken: Internal C++ object (PySide6.QtNetwork.QLocalSocket) already deleted.")

    flush = disconnectFromServer = write


aperti = []
lis = single.Listener(name=f"flc-prova-{os.getpid()}", on_request=aperti.append)
s = SockSparito()
lis._buf[s] = b""
try:
    lis._read(s)
    errore = None
except RuntimeError as exc:
    errore = exc
check("S1 l'altra copia se ne va mentre si apre il file: nessun errore del programma, il file si apre lo stesso",
      errore is None and aperti == [["progetto.flcut"]], (errore, aperti))
lis.close()

ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
sys.stdout.flush()
os._exit(0 if ok == len(results) else 1)
