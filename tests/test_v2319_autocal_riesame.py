# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 22/12): riesame delle strade della prima calibrazione nella finestra Autocalibrazione
(«Calibra adesso» / «Rifai da capo» e «Calibra con i clic…») e dei loro imprevisti.

Fatti da cui nasce (B1 del 22/12): «Rifai da capo» faceva partire il metodo con il bersaglio inciso, che restava ad
aspettare una conferma che in questa finestra non c'è; il programma si è chiuso di colpo tre volte con finestre del
clic già chiuse lasciate al riordino automatico della memoria, partito da un filo secondario.

Casi: G pulsanti veri e metodi ammessi; H il giro è noto a tutto il programma (una procedura per volta, niente conto
delle telecamere, niente lavoro né Contorno, niente seconda calibrazione); I «Ferma» frena subito e la finestra chiusa ferma il
giro; J imprevisti (telecamera che smette di dare foto, macchina scollegata); K le finestre del clic vere si
distruggono subito, nel filo della finestra; X guasti voluti.
Uso: python tests/test_v2319_autocal_riesame.py [classica|banco]
"""
import json
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
os.environ.setdefault("FLC_SIM_GLITCH", "0")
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


import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: (setattr(self, "_auto", self.buttons()[0] if self.buttons() else None), 0)[1]
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)

from freelasercut import admin  # noqa: E402
from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.camera import SIM_CAMERA, SimCamera, camera_file  # noqa: E402
from freelasercut.core import autocal_lavori as AL  # noqa: E402
from freelasercut.core.document import EllipseShape, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402
from freelasercut.ui import autocal_ui  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

main_window.apply_look(app)
main_window.CheckResultDialog.exec = lambda self: 0


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
ed, ctl = w.editor, w.ctl
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
check("0a connessione al simulatore", until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8))
ctl.sim.speedup = 20
ctl.home()
check("0b homing", until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20))

# camera virtuale del piano (scelta come la sceglie la persona) e calibrazione «urtata»: quella giusta spostata di
# 12 e −7 pixel
vera = SimCamera(ctl.sim)  # solo per la geometria vera della camera virtuale (stessa di quella del pannello)
bed = (float(w.profile.bed_x), float(w.profile.bed_y))
xs, ys = np.linspace(15, bed[0] - 15, 7), np.linspace(15, bed[1] - 15, 7)
griglia = np.array([(x, y) for x in xs for y in ys])
giusta = CC.fit(griglia, vera.true_img(griglia), bed, (vera.W, vera.H))
vera.close()
T = np.array([[1, 0, 12.0], [0, 1, -7.0], [0, 0, 1]])
urtata = CC.CameraModel(T @ giusta.H, giusta.coef, giusta.order, giusta.center, giusta.scale, bed, (vera.W, vera.H),
                        k=giusta.k)
urtata.save(camera_file(), {"camera_index": SIM_CAMERA, "method": "punti a mano"})
autocal_ui.ricarica(w)
scatti = []  # stato della scheda e posizione a ogni foto chiesta «da adesso in poi» (le foto di dopo)
get_vero = SimCamera.get


def get_spia(self, after=0.0, timeout=4.0):
    if after > 0:
        scatti.append((ctl.last_status.get("state"), tuple(ctl.last_status.get("MPos") or ())[:2], ctl.job_active))
    return get_vero(self, after=after, timeout=timeout)


SimCamera.get = get_spia


def camera_nuova(braccio=False):
    """La camera virtuale scelta dal pannello come la sceglie la persona, con il cartone pulito (il pannello la
    riapre a ogni scelta). braccio: disegna anche il braccio dell'asse X all'altezza della testa."""
    until(lambda: not getattr(w.camera, "_searching", False), 60)
    ctl.sim.burn_marks.clear()
    w.camera.combo.setCurrentIndex(0)
    spin(0.3)
    until(lambda: w.camera.combo.findData(SIM_CAMERA) >= 0, 10)
    w.camera.combo.setCurrentIndex(w.camera.combo.findData(SIM_CAMERA))
    until(lambda: w.camera.src is not None and w.camera.src.get(after=0, timeout=0.2) is not None, 10)
    w.camera.src.gantry = bool(braccio)
    spin(0.8)
    return w.camera.src
w.camera.search(manual=True)
cam = camera_nuova()
check("0c camera del piano scelta e calibrata", w.camera.model is not None)

import gc  # noqa: E402
import threading  # noqa: E402
import weakref  # noqa: E402

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QDialog  # noqa: E402
from shiboken6 import isValid  # noqa: E402

from freelasercut import camera as camera_mod  # noqa: E402
from freelasercut import motori_fermi  # noqa: E402
from freelasercut.core.document import RectShape as _Rect  # noqa: E402

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
admin.set_unlocked(w.qs, True)
w._apply_admin()
inviate, tempo_reale = [], []
ctl.line_sent.connect(lambda l: inviate.append(l))
_rt = ctl.realtime
ctl.realtime = lambda b, *a, **k: (tempo_reale.append(b), _rt(b, *a, **k))[1]
SCOSTA = np.array([9.0, -14.0])
piano = {"cosa": "giusto"}
chiedi_vero = autocal_ui.ClicDialog.chiedi


def risposta_finta(self):
    r = self.rich
    cosa = piano["cosa"](r) if callable(piano["cosa"]) else piano["cosa"]
    if cosa == "ferma":
        return None
    u, v = cam.true_img(np.array([r["punto"]], float))[0] + SCOSTA
    return (float(u), float(v))


autocal_ui.ClicDialog.chiedi = risposta_finta


def finestra():
    w._autocal_dlg = w._calibra_dlg = None
    d_ = w.calibra_piano_dialog()
    spin(0.2)
    return d_


def fine(d_, t=300):
    ok = until(lambda: getattr(d_, "_giro", None) is None, t)
    spin(0.4)
    until(lambda: ctl.last_status.get("state") == "Idle", 60)
    spin(0.3)
    return ok


def acceso():
    return [l for l in inviate if l.startswith(("M3", "M4"))]


def pos():
    return np.array(tuple(ctl.last_status.get("MPos") or (0, 0))[:2], float)


# ------------------------------------------------------------------ G: i pulsanti veri, premuti come li preme la persona
d = finestra()
inviate.clear()
d.b_adesso.click()
ac = getattr(d, "_giro", None)
check("G1 «Rifai da capo» premuto davvero: parte il giro della testa (non un altro metodo)",
      ac is not None and ac.method == "testa", getattr(ac, "method", None))
# ------------------------------------------------------------------ H: il giro è noto a tutto il programma
ctl.sim.speedup = 4
check("H1 il pannello Camera sa del giro: stessa procedura, pulsanti di calibrazione spenti",
      w.camera.autocam is ac and not w.camera.btn_cal.isEnabled() and w.camera._devices_busy())
conti = []
conta_vera = camera_mod.device_count
camera_mod.device_count = lambda: (conti.append(1), 1)[1]
for _ in range(3):
    w.camera._dev_t = 0.0
    w.camera._watch_devices()
    spin(0.15)
check("H2 durante il giro le telecamere del sistema non si contano (nessun filo in più)", not conti, len(conti))
d.calibra_adesso("clic")
d.b_clic.click()
check("H3 secondo avvio durante il giro: resta il giro di prima", d._giro is ac and w.camera.autocam is ac)
check("H3b durante il giro la telecamera non si può cambiare", not w.camera.combo.isEnabled())
w.camera.calibrate()
spin(0.2)
d2 = w.calibra_piano_dialog()
spin(0.2)
check("H4b Autocalibrazione riaperta dal menu durante il giro: resta la finestra del giro, il giro continua",
      d2 is d and d._giro is ac and d.isVisible())
check("H4 calibrazione dal pannello Camera durante il giro: non parte", w.camera.autocam is ac)
ed.add([_Rect(40, 30)])
spin(0.2)
w.laser.verify_first.setChecked(False)
avvisi_h5 = []
avviso_vero = QMessageBox.warning
QMessageBox.warning = staticmethod(lambda _p, _t, testo="", *a, **k: (avvisi_h5.append(str(testo)), QMessageBox.Ok)[1])


def avvia_da_ferma(fai):
    """Fra uno spostamento e l'altro del giro la macchina è ferma (Idle): è lì che un lavoro potrebbe partire."""
    visto = until(lambda: ctl.last_status.get("state") == "Idle" and d._giro is ac, 30)
    fai()
    spin(0.5)
    return visto


ferma = avvia_da_ferma(w.start_job)
check("H5 «Avvia» durante il giro, a macchina ferma fra due spostamenti: il lavoro non parte e si dice perché; laser "
      "mai acceso", ferma and d._giro is ac and not ctl.job_active and not acceso()
      and any("calibrazione in corso" in t for t in avvisi_h5), (ferma, ctl.job_active, acceso()[:2], avvisi_h5))
ferma = avvia_da_ferma(lambda: w.frame_job("box"))
check("H5b «Contorno» durante il giro: non parte", ferma and d._giro is ac and getattr(ctl, "_frame_kind", None) in (None, "")
      and not ctl.job_active and not acceso(), (ferma, getattr(ctl, "_frame_kind", None)))
lavoro_h5 = w.build_job()
w._interrupted = (list(lavoro_h5.lines), len(lavoro_h5.lines) // 2)
file_h5 = os.path.join(TMP, "prova.gcode")
with open(file_h5, "w", encoding="utf-8") as fh_:
    fh_.write("\n".join(lavoro_h5.lines))
strade = {"Riprendi": w.resume_job, "Parti da qui": lambda: w.start_from_line(lavoro_h5, len(lavoro_h5.lines) // 2),
          "file G-code": lambda: w.run_gcode_file(file_h5), "dopo la verifica": lambda: w._run_after_check(lavoro_h5.lines, None)}
partite = []
for nome_, fai_ in strade.items():
    ferma = avvia_da_ferma(fai_)
    if not ferma or d._giro is not ac or ctl.job_active or acceso():
        partite.append(nome_)
check("H5c le altre strade di un lavoro (ripresa, «Parti da qui», file G-code, fine della verifica) durante il giro: non "
      "parte niente, laser mai acceso, il giro continua", not partite, partite)
check("H5d il lavoro da riprendere resta da riprendere", w._interrupted is not None)
vera_cic = w.calibrazione_in_corso
volte = []
w.calibrazione_in_corso = lambda: (volte.append(1), len(volte) > 1)[1]  # parte mentre la domanda è aperta
w.resume_job()
check("H5e calibrazione partita mentre la domanda della ripresa era aperta: non parte e il lavoro resta da riprendere",
      not ctl.job_active and w._interrupted is not None and len(volte) == 2, (ctl.job_active, len(volte)))
w.calibrazione_in_corso = lambda: False
ferma = avvia_da_ferma(w.resume_job)
partito = ctl.job_active or bool(acceso())
if ctl.job_active:
    ctl.stop_job()
w._interrupted = None
check("X6 guasto: senza il controllo la ripresa parte in mezzo al giro (H5c se ne accorge)", ferma and partito, (ferma, partito))
w.calibrazione_in_corso = vera_cic
fine(d, 60)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 60)
inviate.clear()
d = finestra()
d.b_adesso.click()
ac = d._giro
ctl.sim.speedup = 4
w.calibrazione_in_corso = lambda: False
avvisi_h5.clear()
ferma = avvia_da_ferma(w.start_job)
partito = ctl.job_active or bool(acceso())
if ctl.job_active:
    ctl.stop_job()
w.calibrazione_in_corso = vera_cic
QMessageBox.warning = avviso_vero
check("X5 guasto: senza il controllo il lavoro parte in mezzo al giro (H5 se ne accorge)", ferma and partito, (ferma, partito))
fine(d, 60)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 60)
inviate.clear()
d = finestra()
d.b_adesso.click()
ac = d._giro
ctl.sim.speedup = 4
# ------------------------------------------------------------------ I: «Ferma» frena subito
def meta():
    """Dove stava andando la testa: l'ultimo spostamento mandato (coordinate macchina)."""
    riga = [l for l in inviate if l.startswith("$J=")][-1]
    return np.array([float(next(p_[1:] for p_ in riga.split() if p_.startswith(a))) for a in "XY"])


def ferma_in_corsa(d_):
    ctl.sim.speedup = 1
    until(lambda: ctl.last_status.get("state") == "Idle", 20)
    n0 = len([l for l in inviate if l.startswith("$J=")])
    until(lambda: len([l for l in inviate if l.startswith("$J=")]) > n0 and ctl.last_status.get("state") == "Jog", 20)
    tempo_reale.clear()
    d_.b_ferma.click()
    ok_ = fine(d_, 30)
    return ok_, float(np.hypot(*(pos() - meta())))


finito, manca = ferma_in_corsa(d)
check("I1 «Ferma»: il giro finisce", finito)
check("I2 «Ferma» manda l'arresto dello spostamento (0x85): la testa frena prima di arrivare", 0x85 in tempo_reale
      and manca > 5.0, (tempo_reale[:3], manca))
check("I3b finito il giro la telecamera si può di nuovo scegliere", w.camera.combo.isEnabled())
w.camera.head.job = object()
check("H9 anche la foto a mosaico e l'allineamento della camera della testa fermano Avvio e Contorno", w.calibrazione_in_corso())
w.camera.head.job = None
check("I3 dopo «Ferma»: nessuna procedura in corso, pulsanti di nuovo accesi, laser mai acceso",
      w.camera.autocam is None and d.b_adesso.isEnabled() and motori_fermi.occupate() == 0 and not acceso())
d = finestra()
d.b_adesso.click()
ferma_vera = ctl.jog_cancel
ctl.jog_cancel = lambda *a, **k: None
finito, manca = ferma_in_corsa(d)
ctl.jog_cancel = ferma_vera
check("X4 guasto: senza l'arresto la testa finisce lo spostamento (la prova se ne accorge)", finito and manca < 1.0,
      manca)
ctl.sim.speedup = 4
w.camera._dev_t = 0.0
w.camera._watch_devices()
until(lambda: bool(conti), 5)
check("H6 finito il giro il conto delle telecamere riprende", bool(conti))
mod = QDialog(w)
mod.setModal(True)
mod.show()
spin(0.2)
check("H7 con una finestra a domanda aperta il conto non si fa", w.camera._devices_busy())
mod.close()
autocal_ui.butta(mod)
spin(0.3)
until(lambda: not w.camera._searching, 60)  # il conto finto ha fatto ripartire la ricerca: su un PC lento dura secondi
check("H8 chiusa la finestra a domanda si torna liberi", not w.camera._devices_busy())
camera_mod.device_count = conta_vera
# la finestra chiusa durante il giro ferma il giro
d = finestra()
d.b_clic.click()
ac = d._giro
check("G2 «Calibra con i clic…» premuto davvero: metodo dei clic", ac is not None and ac.method == "clic")
until(lambda: ctl.last_status.get("state") == "Jog", 20)
d.close()
check("I4 finestra chiusa durante il giro: il giro si ferma da solo", fine(d, 30) and w.camera.autocam is None)
d = finestra()
d.b_adesso.click()
until(lambda: ctl.last_status.get("state") == "Jog", 20)
w.camera.cancel_calibration()
check("I5 l'annullamento del pannello Camera (e della chiusura del programma) ferma anche il giro",
      fine(d, 30) and w.camera.autocam is None)
# ------------------------------------------------------------------ X: metodi che non esistono, domande impreviste
visti = {"domande": 0, "fine": []}
ac = camera_mod.AutoCam(ctl, w.camera.src, w.profile, method=False)
ac.need_user.connect(lambda t: visti.__setitem__("domande", visti["domande"] + 1))
ac.finished.connect(lambda m, msg: visti["fine"].append((m, msg)))
inviate.clear()
ac.start()
until(lambda: bool(visti["fine"]), 10)
check("X1 guasto: un metodo che non esiste non fa partire niente (prima: il bersaglio inciso, in attesa per sempre)",
      visti["fine"] and visti["fine"][0][0] is None and visti["domande"] == 0 and not acceso()
      and motori_fermi.occupate() == 0, visti)
d = finestra()
d.b_adesso.click()
ac = d._giro
spin(0.3)
ac.need_user.emit("domanda che questa finestra non sa fare")
check("X2 guasto: una procedura che fa una domanda in questa finestra si ferma, non resta in attesa", fine(d, 30))
# ------------------------------------------------------------------ J: imprevisti
d = finestra()
run_vero = camera_mod.AutoCam._run


def run_rotto(self):
    raise ValueError("guasto di prova")


camera_mod.AutoCam._run = run_rotto
d.b_adesso.click()
ok = fine(d, 20)
camera_mod.AutoCam._run = run_vero
check("J0 errore imprevisto nel filo della calibrazione: l'esito arriva lo stesso e «Avvia» non resta bloccato",
      ok and not w.calibrazione_in_corso() and motori_fermi.occupate() == 0 and "guasto di prova" in d.giro.text(),
      d.giro.text()[:120])
sost_vera = AL.sostituisci
AL.sostituisci = lambda *a, **k: (_ for _ in ()).throw(OSError("disco pieno"))
finto = camera_mod.AutoCam(ctl, w.camera.src, w.profile, method="testa")
from types import SimpleNamespace  # noqa: E402

finto.esito_testa = SimpleNamespace(ok=True, extra=dict, avvisi=[])
d._giro = finto
d.aggiorna()
d._finito(w.camera.model or urtata, "")
AL.sostituisci = sost_vera
check("J0b calibrazione non salvata (disco pieno): lo dice e i pulsanti tornano accesi", d.b_adesso.isEnabled()
      and "disco pieno" in d.giro.text(), d.giro.text()[:120])
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 60)
check_vero = type(ctl).checking
type(ctl).checking = property(lambda self: True)
d = finestra()
d.b_adesso.click()
partita = d._giro is not None
type(ctl).checking = check_vero
check("J0c durante la verifica di un lavoro la calibrazione non parte (finita la verifica parte il lavoro)", not partita)
ctl.sim.speedup = 20
get_buono = SimCamera.get
d = finestra()
d.b_adesso.click()
spin(1.0)
SimCamera.get = lambda self, after=0.0, timeout=4.0: None if after > 0 else get_buono(self, after=after, timeout=0.2)
ok = fine(d, 60)
SimCamera.get = get_buono
check("J1 la telecamera smette di dare foto a metà giro: il giro finisce con un messaggio, niente resta appeso",
      ok and w.camera.autocam is None and "non riuscita" in d.giro.text(), d.giro.text()[:120])
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 60)  # l'homing di fine giro deve essere finito
d = finestra()
d.b_adesso.click()
until(lambda: ctl.last_status.get("state") == "Jog", 20)
w.toggle_connection(quiet=True)
ok = fine(d, 60)
check("J2 macchina scollegata a metà giro: il giro finisce con un messaggio, niente resta appeso",
      ok and w.camera.autocam is None and motori_fermi.occupate() == 0 and "non riuscita" in d.giro.text(),
      d.giro.text()[:120])
w.toggle_connection(quiet=True)
until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
ctl.sim.speedup = 20
ctl.home()
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20)
# ------------------------------------------------------------------ K: le finestre del clic vere
autocal_ui.ClicDialog.chiedi = chiedi_vero
nate = []
init_vero = autocal_ui.ClicDialog.__init__


def init_spia(self, parent, rich, esempio=None):
    init_vero(self, parent, rich, esempio)
    nate.append(self)
    u, v = cam.true_img(np.array([rich["punto"]], float))[0] + SCOSTA
    QTimer.singleShot(60, lambda s=self: (s.foto.metti(float(u), float(v)), s._avanti()))


autocal_ui.ClicDialog.__init__ = init_spia


cam = camera_nuova()  # ricollegata la macchina riparte la ricerca delle telecamere: si aspetta e si risceglie
dette = []
info_vera = QMessageBox.information
QMessageBox.information = staticmethod(lambda _p, _t, testo, *a, **k: (dette.append(testo), QMessageBox.Ok)[1])
w.camera._searching = True
dr = finestra()
dr.b_adesso.click()
w.camera._searching = False
QMessageBox.information = info_vera
check("J3 mentre si cercano le telecamere il giro non parte (la telecamera potrebbe cambiare a metà) e lo si dice",
      getattr(dr, "_giro", None) is None and dette and "cercando le telecamere" in dette[-1], dette)
dr.close()


def giro_vero():
    nate.clear()
    for f_ in (camera_file(), AL.file_prima(camera_file())):
        if os.path.exists(f_):
            os.remove(f_)
    autocal_ui.ricarica(w)
    d_ = finestra()
    d_.b_clic.click()
    fine(d_, 120)
    return d_


d = giro_vero()
check("K1 giro con le finestre del clic vere: cinque finestre, calibrazione salvata", len(nate) == 5
      and os.path.exists(camera_file()), len(nate))
check("K2 ogni finestra del clic è già distrutta (nel filo della finestra) appena data la risposta",
      all(not isValid(x) for x in nate) and not d.findChildren(autocal_ui.ClicDialog),
      [isValid(x) for x in nate])
deboli = [weakref.ref(x) for x in nate]
nate.clear()
figli = len(d.findChildren(QDialog))
t = threading.Thread(target=gc.collect)
t.start()
t.join()
spin(0.3)
check("K3 il riordino della memoria da un filo secondario non trova finestre da distruggere",
      len(d.findChildren(QDialog)) == figli and w.isVisible())
butta_vera = autocal_ui.butta
autocal_ui.butta = lambda dlg: None
d = giro_vero()
check("X3 guasto: senza la distruzione immediata le finestre restano in attesa del riordino (la prova se ne accorge)",
      len(nate) == 5 and any(isValid(x) for x in nate), [isValid(x) for x in nate])
autocal_ui.butta = butta_vera
for x in nate:
    butta_vera(x)
autocal_ui.ClicDialog.__init__ = init_vero
vecchia = finestra()
nuova = w.calibra_piano_dialog()
spin(0.2)
# fuori da app.exec() le distruzioni rimandate di Qt vanno fatte passare a mano (nel programma le fa il giro degli eventi)
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402

QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
spin(0.2)
check("K5 riaperta senza giri in corso: la finestra di prima è distrutta subito da Qt, non lasciata al riordino",
      nuova is not vecchia and not isValid(vecchia) and not autocal_ui._IN_USCITA, len(autocal_ui._IN_USCITA))
T = camera_mod._mf_tipi()
check("K4 i tipi per contare le telecamere di Windows nascono una volta sola", all(camera_mod._mf_tipi() is T
                                                                             for _ in range(20)))

print(f"\n[{UI}] {sum(results)}/{len(results)} prove passate")
w.close()
sys.exit(0 if all(results) else 1)
