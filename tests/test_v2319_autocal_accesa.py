# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 22/12): l'Autocalibrazione può restare sempre accesa, e la telecamera si calibra anche a mano.

Simulatore della scheda e camera virtuale. A cosa si fa dopo una misura, caso per caso (entra, va già bene, non
misurato, zero non certo, spessore, decidi) e che cosa si vede: una riga in basso, o una finestra solo se c'è da
decidere; B maniglie con il mouse vero: il file cambia solo con «Usa questa», poi il primo lavoro la perfeziona;
C «Che spessore stai usando?»: altezza ricavata, foto adattata, calibrazione della zona non toccata; D spunta accesa
dopo una calibrazione di precisione, ma non se la persona l'ha tolta; E precisione e ultime misure; X guasti voluti.
Uso: python tests/test_v2319_autocal_accesa.py [classica|banco]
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

from shiboken6 import isValid  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from freelasercut.core import autocal_spessore as AS  # noqa: E402
from freelasercut.ui import autocal_mano_ui, autocal_precisione  # noqa: E402

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
admin.set_unlocked(w.qs, True)
w._apply_admin()
RIF = np.array([(x, y) for x in np.linspace(120, 300, 6) for y in np.linspace(120, 300, 6)], float)


def misura_finta(ok=True, scarto=(1.0, 0.5), massimo=1.4, fiducia="alta", reticolo="aggiornato", q_prima=5.0, zone=None):
    e = AL.Esito()
    e.ok, e.scarto, e.scarto_max, e.fiducia = ok, scarto, massimo, fiducia
    e.proposta = w.camera.model if ok else None
    e.motivo = "" if ok else "nella foto non si vedono abbastanza segni del lavoro"
    e.dati = {"reticolo": reticolo, "zona_q_prima": q_prima, "data": "2026-12-22 10:00"}
    e.zone = zone if zone is not None else [(x, y, scarto[0], scarto[1]) for x, y in RIF]
    e.spessore = autocal_ui.spessore_ora(w)
    return e


ASPETTA = (autocal_ui.ATTESA_MS + autocal_ui.FERMA_MS) / 1000 + 2.0
STATO = {"prima": np.zeros((8, 8, 3), np.uint8), "dopo": np.zeros((8, 8, 3), np.uint8), "tratti": np.zeros((1, 4)), "teste": []}
fare = lambda e, g=False: autocal_ui.cosa_fare(w, e, g)  # noqa: E731
# ------------------------------------------------------------------ A: cosa si fa dopo una misura
check("A1 correzione sicura in una zona mai misurata: entra da sola", fare(misura_finta()) == "entra")
check("A2 scarto sotto 0,3 mm (niente da proporre): va già bene", fare(misura_finta(ok=False, scarto=(0.1, 0.1), massimo=0.2)) == "bene")
check("A3 misura non riuscita: solo una riga, niente finestra", fare(misura_finta(ok=False)) == "niente")
check("A4 …ma se la calibrazione è ancora approssimata la persona deve saperlo", fare(misura_finta(ok=False), {"nadir": (1, 1)}) == "decidi")
check("A5 zona già precisa spostata di molto: decide la persona", fare(misura_finta(reticolo="conflitto", scarto=(6, 1), massimo=6.5)) == "decidi")
omo = ctl.homed
fin_ = w.profile.homing
w.profile.homing = False
check("A6 macchina senza finecorsa: misura e avvisa, non corregge da sola; con uno scarto piccolo va bene così",
      fare(misura_finta(scarto=(2, 1), massimo=2.5)) == "zero" and fare(misura_finta(scarto=(0.4, 0.2), massimo=0.8)) == "bene")
check("A6b …salvo la prima correzione di una calibrazione approssimata (centimetri)", fare(misura_finta(), {"nadir": (1, 1)}) == "entra")
w._autocal_dlg = None
file0 = open(camera_file(), "rb").read()
autocal_ui.concludi(w, misura_finta(scarto=(2, 1), massimo=2.5), STATO)
check("A7 …calibrazione non toccata, nessuna finestra, e la riga dice perché", open(camera_file(), "rb").read() == file0
      and w._autocal_dlg is None and "zero della macchina" in w._autocal_nota, w._autocal_nota)
w.profile.homing = fin_
autocal_ui.concludi(w, misura_finta(ok=False), STATO)
check("A8 non misurato: riga con il motivo, nessuna finestra", w._autocal_dlg is None and "non è servito a misurare" in w._autocal_nota)
autocal_ui.concludi(w, misura_finta(ok=False, scarto=(0.1, 0.1), massimo=0.2), STATO)
check("A9 va già bene: riga con lo scarto, nessuna finestra", w._autocal_dlg is None and "va bene" in w._autocal_nota, w._autocal_nota)
autocal_ui.concludi(w, misura_finta(reticolo="conflitto", scarto=(6, 1), massimo=6.5), STATO)
check("A10 c'è da decidere: la finestra si apre, con «Usa questa»", w._autocal_dlg is not None and w._autocal_dlg.isVisible()
      and w._autocal_dlg.b_usa.isEnabled())
autocal_ui.concludi(w, misura_finta(ok=False), STATO)
check("A11 finestra già aperta: si aggiorna, non se ne apre un'altra", w._autocal_dlg.isVisible()
      and "Nessuna proposta" in w._autocal_dlg.testo.text())
w._autocal_dlg.close()
w._autocal_dlg = None

# ------------------------------------------------------------------ F: cose che cambiano fra l'avvio e la misura
chieste = []
misura_vera, concludi_vera = AL.misura, autocal_ui.concludi


def misura_spia(*a, **k):
    chieste.append((a[5], a[6]))
    return misura_finta(ok=False)


AL.misura = misura_spia
fatte = []
autocal_ui.concludi = lambda *a, **k: fatte.append(a)


def stato_f(t=3.0):
    return {"prima": np.zeros((8, 8, 3), np.uint8), "tratti": np.zeros((1, 4)), "teste": [], "t": 0.0, "spessore": t,
            "impronta": autocal_ui._impronta_ora()}


autocal_ui.cambia_spessore(w, 18.0)  # il materiale del lavoro dopo, scelto mentre questo incideva
autocal_ui._dopo(w, stato_f(3.0))
until(lambda: bool(fatte), 15)
check("F1 la misura usa lo spessore di quando il lavoro è partito, non quello scelto dopo", fatte and chieste[-1][1] == 3.0
      and fatte[-1][1].spessore == 3.0, chieste)
autocal_ui.cambia_spessore(w, 3.0)
fatte.clear()
st_f = stato_f()
testo_file = open(camera_file(), encoding="utf-8").read()
with open(camera_file(), "w", encoding="utf-8") as fh:
    fh.write(testo_file + " ")
autocal_ui._dopo(w, st_f)
spin(1.0)
check("F2 calibrazione cambiata durante il lavoro: la misura non si fa e non tocca quella nuova", not fatte
      and "cambiata nel frattempo" in w._autocal_nota and not w._autocal_misura, w._autocal_nota)
st_f = stato_f()
autocal_ui._dopo(w, st_f)
with open(camera_file(), "w", encoding="utf-8") as fh:  # …e mentre la misura gira in sottofondo
    fh.write(testo_file)
spin(2.0)
until(lambda: "cambiata nel frattempo" in w._autocal_nota, 10)
check("F3 …o cambiata durante la misura: la correzione non entra", not fatte, len(fatte))
AL.misura, autocal_ui.concludi = misura_vera, concludi_vera
w._autocal_nota = ""
dopo_vero = autocal_ui._dopo
chiamate = []
autocal_ui._dopo = lambda *a: chiamate.append(a)
ctl._job_active = True
autocal_ui._aspetta_ferma(w, stato_f())
spin(0.6)
ctl._job_active = False
spin(ASPETTA)
autocal_ui._dopo = dopo_vero
check("F4 un altro lavoro parte subito dopo: la foto «dopo» non si fa (mostrerebbe anche quello)", not chiamate
      and "altro lavoro" in w._autocal_nota, (len(chiamate), w._autocal_nota))

# ------------------------------------------------------------------ C: spessore
cal = w.camera.model
ALT = 700.0
n0 = AS.nadir_di(cal)


def zone_di(t, t0, alt=ALT):
    k = AS.fattore(alt, t0, t) - 1.0
    return [(x, y, (x - n0[0]) * k, (y - n0[1]) * k) for x, y in RIF]


def scarto_di(z):
    d = np.array(z)[:, 2:]
    return tuple(d.mean(axis=0)), float(np.hypot(*d.T).max())


z18 = zone_di(18.0, 3.0)
sc, mx = scarto_di(z18)
e18 = misura_finta(scarto=sc, massimo=mx, reticolo="nuovo", q_prima=None, zone=z18)
check("C1 scarto a raggiera in una zona già precisa: si chiede lo spessore", fare(e18) == "spessore", (fare(e18), sc, mx))
risposte = []
chiedi_vera = autocal_precisione.SpessoreDialog.chiedi
autocal_precisione.SpessoreDialog.chiedi = lambda self, fatto: (risposte.append((self.ora.value(), self.ref.value())),
                                                                fatto(RISPOSTA[0]))
RISPOSTA = [None]
autocal_ui.concludi(w, e18, STATO)
check("C2 «Non ora»: niente cambia", open(camera_file(), "rb").read() == file0 and len(risposte) == 1 and w._autocal_dlg is None)
w.camera.update_state()
check("C2b senza altezza nota la casella dello spessore non compare nel pannello Camera", w.camera.riga_spessore.isHidden())
RISPOSTA = [(18.0, 3.0)]
autocal_ui.concludi(w, misura_finta(scarto=sc, massimo=mx, reticolo="nuovo", q_prima=None, zone=z18), STATO)
salvato = json.load(open(camera_file(), encoding="utf-8"))
check("C3 detti gli spessori: ricavata l'altezza (±2 mm), calibrazione della zona non toccata", abs(salvato.get("altezza_mm", 0) - ALT) <= 2
      and salvato.get("spessore_ref") == 3.0 and np.allclose(w.camera.model.H, cal.H) and w.camera.model.campo is None,
      {k: salvato.get(k) for k in ("altezza_mm", "spessore_ref", "nadir_mm")})
visto = w.camera.modello_ora().bed_to_img(RIF)
atteso = cal.bed_to_img(np.array(n0) + (RIF - n0) * AS.fattore(ALT, 3.0, 18.0))
check("C4 la foto sotto il piano è adattata al pezzo da 18 mm; la casella compare nel pannello Camera", np.abs(visto - atteso).max() <= 0.5
      and not w.camera.riga_spessore.isHidden() and w.camera.spessore.value() == 18.0, np.abs(visto - atteso).max())
w.camera.spessore.setValue(3.0)
check("C5 rimesso 3 mm dalla casella: la calibrazione di sempre", w.camera.modello_ora() is w.camera.model
      or np.allclose(w.camera.modello_ora().bed_to_img(RIF), cal.bed_to_img(RIF)))
w.apply_material(None, None)
mat = SimpleNamespace(thickness=9.0, name="x", summary=lambda: "x", defocus=0)
run = ed.run
ed.run = lambda *a, **k: None
w.apply_material(ed.doc.layer(0), mat)
ed.run = run
check("C6 scelto un materiale con lo spessore scritto: la foto segue", autocal_ui.spessore_ora(w) == 9.0 and w.camera.spessore.value() == 9.0)
sc_h, mx_h = scarto_di(zone_di(3.0, 20.0))
eh = misura_finta(scarto=sc_h, massimo=mx_h, reticolo="nuovo", q_prima=None, zone=zone_di(3.0, 20.0))
eh.spessore = 20.0
primo_h, file_h = fare(eh), open(camera_file(), "rb").read()
RISPOSTA = [(3.0, 3.0)]
autocal_ui.concludi(w, eh, STATO)
w.autocal_dialog()
check("C6b altezza nota, spessore dichiarato sbagliato (20 invece di 3): la proposta fatta per 20 mm non si può più usare",
      primo_h == "spessore" and not w._autocal_dlg.b_usa.isEnabled() and open(camera_file(), "rb").read() == file_h, primo_h)
w._autocal_dlg.close()
w._autocal_dlg = None
autocal_ui.cambia_spessore(w, 9.0)
# altezza nota: una correzione misurata con il pezzo da 9 si riporta allo spessore della calibrazione
e9 = misura_finta(scarto=(0.8, 0.4), massimo=1.0)
base9 = w.camera.modello_ora()
T_ = np.array([[1, 0, 0.8], [0, 1, 0.4], [0, 0, 1.0]])
e9.proposta = CC.CameraModel(base9.H @ T_, base9.coef, base9.order, base9.center, base9.scale, base9.bed, base9.frame_size, k=base9.k)
voluto = e9.proposta.bed_to_img(RIF)
autocal_ui.concludi(w, e9, STATO)
d9 = json.load(open(camera_file(), encoding="utf-8"))
check("C7 altezza nota, corretto un pezzo da 9 mm: a 9 mm la foto torna (≤ 0,1 px), nel file resta lo spessore di "
      "riferimento e l'altezza", getattr(e9, "da_sola", False) and np.abs(w.camera.modello_ora().bed_to_img(RIF) - voluto).max() <= 0.1
      and d9.get("spessore_ref") == 3.0 and d9.get("altezza_mm") == salvato["altezza_mm"],
      (np.abs(w.camera.modello_ora().bed_to_img(RIF) - voluto).max(), d9.get("spessore_ref"), d9.get("altezza_mm")))
RISPOSTA = [(9.0, 9.0)]
z12 = zone_di(20.0, 9.0)
sc, mx = scarto_di(z12)
ec = misura_finta(scarto=sc, massimo=mx, q_prima=0.3, zone=z12)
primo = fare(ec)
autocal_ui.concludi(w, ec, STATO)
check("C8 stesso spessore di prima: non è il pezzo, decide la persona; e per quello spessore non si richiede più", primo == "spessore"
      and w._autocal_dlg is not None and w._autocal_dlg.isVisible() and fare(ec) != "spessore", (primo, fare(ec)))
w._autocal_dlg.close()
w._autocal_dlg = None
w._spessore_confermato = None
# ------------------------------------------------------------------ G: riesame incrociato del 22/12
autocal_precisione.SpessoreDialog.chiedi = chiedi_vera
buono_g = open(camera_file(), encoding="utf-8").read()
senza_h = {k: v for k, v in json.loads(buono_g).items() if k not in ("altezza_mm", "nadir_mm")}
with open(camera_file(), "w", encoding="utf-8") as fh:
    json.dump(senza_h, fh)
autocal_ui.ricarica(w)
autocal_ui.cambia_spessore(w, 3.0)
sc, mx = scarto_di(z18)
eg = misura_finta(scarto=sc, massimo=mx, q_prima=0.3, zone=z18)
autocal_ui.concludi(w, eg, STATO)
ds = w._spessore_dlg
check("G1 la domanda sullo spessore non blocca il programma: se è partito un altro lavoro «Stop» risponde", ds is not None
      and ds.isVisible() and not ds.isModal() and QApplication.activeModalWidget() is None)
autocal_ui.concludi(w, eg, STATO)
check("G1b due domande di fila: ne resta una sola", w._spessore_dlg is not ds and not (isValid(ds) and ds.isVisible()))
w._spessore_dlg.ora.setValue(18.0)
w._spessore_dlg.ref.setValue(18.0)
w._spessore_dlg.accept()
spin(0.2)
check("G2 «era 18 anche prima»: il programma e la misura usano 18, non il 3 sbagliato", autocal_ui.spessore_ora(w) == 18.0
      and eg.spessore == 18.0 and w._spessore_dlg is None, (autocal_ui.spessore_ora(w), eg.spessore))
w._autocal_dlg.close()
w._autocal_dlg = None
w._spessore_confermato = None
eg = misura_finta(scarto=sc, massimo=mx, q_prima=0.3, zone=z18)
autocal_ui.concludi(w, eg, STATO)
w._spessore_dlg.ora.setValue(4.0)
w._spessore_dlg.ref.setValue(3.0)
w._spessore_dlg.accept()
spin(0.2)
check("G3 spessori vicini (3 e 4 mm): niente altezza tirata a caso, e per quello spessore non si richiede più",
      autocal_ui.altezza(w.camera) is None and "troppo vicini" in w._autocal_nota and w._spessore_confermato == 4.0, w._autocal_nota)
w._spessore_confermato = None
autocal_ui.cambia_spessore(w, 3.0)
fg = lambda mm: fare(misura_finta(scarto=(mm, 0.0), massimo=mm, reticolo="nuovo", q_prima=None))  # noqa: E731
check("G4 calibrazione di precisione: uno spostamento di 4 mm di tutto il piano lo decide la persona; 1,5 mm entra", fg(4.0) == "decidi"
      and fg(1.5) == "entra", (fg(4.0), fg(1.5)))
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, False)
w.qs.remove(autocal_ui.CHIAVE_SPENTA_APPOSTA)
check("G5 spenta con una versione di prima: dopo una calibrazione di precisione resta spenta",
      not autocal_ui.accendi(w, solo_se_mai_tolta=True) and not autocal_ui.accesa(w))
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, True)
prima_g = open(camera_file(), encoding="utf-8").read()
w.camera._salva_calibrazione(cal, {"camera_index": SIM_CAMERA, "method": "AutoCam"})
check("G6 calibrazione di precisione: quella di prima resta da parte", open(AL.file_prima(camera_file()), encoding="utf-8").read() == prima_g)
with open(camera_file(), "w", encoding="utf-8") as fh:
    fh.write("{rovinato")
AL.sostituisci(camera_file(), cal, {"camera_index": SIM_CAMERA})
check("G7 file della calibrazione rovinato: quella nuova si salva lo stesso, quella buona da parte non si perde",
      CC.CameraModel.load(camera_file())[0] is not None and open(AL.file_prima(camera_file()), encoding="utf-8").read() == prima_g)
with open(camera_file(), "w", encoding="utf-8") as fh:
    fh.write(buono_g)
autocal_ui.ricarica(w)
w.camera.align = object()
autocal_ui.cambia_spessore(w, 12.0)
check("G8 cambiato lo spessore: la correzione della camera della testa, misurata sul pezzo di prima, si toglie", w.camera.align is None)
from freelasercut.ui import lucio_ui  # noqa: E402

c_si = {v["chiave"] for v in lucio_ui.catalogo(w)}
w.acts["calibra_piano"].setVisible(False)
c_no = {v["chiave"] for v in lucio_ui.catalogo(w)}
w.acts["calibra_piano"].setVisible(True)
check("G9 Lucio non manda a una voce in prova chi non ce l'ha", "calibra_piano" in c_si and "calibra_piano" not in c_no)
# l'elenco che segue vuole come ultima una misura «spessore diverso»
RISPOSTA = [None]
autocal_precisione.SpessoreDialog.chiedi = lambda self, fatto: fatto(None)
autocal_ui.concludi(w, misura_finta(scarto=sc, massimo=mx, q_prima=0.3, zone=z18), STATO)
ultima = autocal_precisione.ultime_misure()
testi = [autocal_precisione.testo_misura(d) for d in ultima]
check("E1 elenco delle ultime misure: più recente in cima, con scarto ed esito a parole", len(testi) >= 6
      and testi[0][2] == "spessore diverso" and any(t[2] == "zona corretta" for t in testi)
      and any(t[2] == "andava già bene" for t in testi) and any(t[2].startswith("non misurato") for t in testi), testi)
with open(os.path.join(config_dir(), "autocal_lavori.jsonl"), "a", encoding="utf-8") as fh:
    fh.write("riga rovinata\n[1]\n{\"scarto\": \"x\"}\n")
dp = autocal_precisione.PrecisioneDialog(w)
dp.show()
spin(0.2)
check("E2 finestra della precisione: mappa ed elenco, anche con righe rovinate nel registro", dp.mappa is not None
      and dp.mappa.isVisible() and dp.tab.rowCount() >= 6 and not dp.grab().isNull())
dp.close()
autocal_ui.butta(dp)

# ------------------------------------------------------------------ B: a mano, con il mouse vero
autocal_ui.cambia_spessore(w, 3.0)
for f_ in (camera_file(), AL.file_prima(camera_file())):
    if os.path.exists(f_):
        os.remove(f_)
autocal_ui.ricarica(w)
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, False)
cam = camera_nuova()
senza_file = not os.path.exists(camera_file())
G4 = []


def con_il_mouse(self):
    """Al posto di exec(): trascina le quattro maniglie dove la camera vera vede quei punti, con 2 px di imprecisione."""
    self.show()
    spin(0.3)
    G4.append(self)
    p = self.piano
    if AZIONE[0] == "annulla":
        c = p.a_schermo(*self.mano.c[0]).toPoint()
        QTest.mousePress(p, Qt.LeftButton, Qt.NoModifier, c)
        QTest.mouseMove(p, c + QPoint(15, -10))
        spin(0.05)
        VISTO.append((self.mano.c.copy(), os.path.exists(camera_file()), p._presa))
        QTest.mouseRelease(p, Qt.LeftButton, Qt.NoModifier, c + QPoint(15, -10))
        spin(0.05)
        self.b_no.click()
        return self.result()
    for _giro in range(3):
        for i in range(4):
            giusto = giusta.img_to_bed(self.mano.p[i:i + 1])[0]
            a, b = p.a_schermo(*self.mano.c[i]).toPoint(), p.a_schermo(*giusto).toPoint() + QPoint(2, -2)
            QTest.mousePress(p, Qt.LeftButton, Qt.NoModifier, a)
            for t in (0.25, 0.5, 0.75, 1.0):
                QTest.mouseMove(p, a + (b - a) * t)
                spin(0.02)
            QTest.mouseRelease(p, Qt.LeftButton, Qt.NoModifier, b)
    spin(0.8)
    VISTO.append(os.path.exists(camera_file()))
    self.b_usa.click()
    return self.result()


VISTO, AZIONE = [], ["annulla"]
autocal_mano_ui.ManoDialog.exec = con_il_mouse
dlg = w.calibra_piano_dialog()
dlg.b_mano.click()
spin(0.2)
check("B1 trascinata una maniglia la foto si muove e il file no; «Annulla» lascia tutto com'era", senza_file and VISTO
      and not np.allclose(VISTO[0][0], G4[0].mano.c0) and VISTO[0][1] is False and VISTO[0][2] == 0 and not os.path.exists(camera_file())
      and w.camera.model is None, VISTO)
check("B1b la finestra a mano è distrutta appena chiusa", not isValid(G4[0]))
AZIONE[0] = "usa"
VISTO.clear()
dlg.b_mano.click()
spin(0.3)
s_ = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
griglia_ = np.array([(x, y) for x in np.linspace(30, bed[0] - 30, 6) for y in np.linspace(30, bed[1] - 30, 6)])
e_m = np.hypot(*(w.camera.model.img_to_bed(cam.true_img(griglia_)) - griglia_).T) if w.camera.model else np.array([999.0])
check("B2 «Usa questa»: salvata come approssimata, metodo «a mano», errore di millimetri; il file prima non c'era",
      VISTO == [False] and s_.get("method") == "a mano" and "grossolana" in s_ and float(e_m.max()) <= 12.0, (VISTO, s_.get("method"), float(e_m.max())))
check("B3 l'Autocalibrazione si è accesa e la finestra lo spiega", autocal_ui.accesa(w) and "approssimata" in dlg.stato.text()
      and "Prima calibrazione fatta" in dlg.giro.text())
dlg.close()
pezzi = [RectShape(110, 70), RectShape(30, 30), EllipseShape(36, 24)]
for p_, (px, py) in zip(pezzi, ((150, 160), (165, 175), (215, 190))):
    p_.set_transform(QTransform.fromTranslate(px, py))
ed.add(pezzi)
spin(0.2)
check("B4 il disegno del piano si vede nella finestra a mano", autocal_mano_ui.disegno_del_piano(w) is not None)
w.laser.verify_first.setChecked(False)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
prec = w._autocal_ultima[0]
w._autocal_dlg = None
ctl.home()
spin(1.0)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 30)
w.start_job()
until(lambda: bool(fin), 120)
until(lambda: w._autocal_ultima[0] is not prec, ASPETTA + 150)  # la misura gira in sottofondo: su una macchina carica dura molto di più
spin(0.3)
z_ = np.array([(x, y) for x in np.linspace(150, 260, 8) for y in np.linspace(160, 230, 6)])
e_z = np.hypot(*(w.camera.model.img_to_bed(cam.true_img(z_)) - z_).T)
check("B5 primo lavoro dopo la calibrazione a mano: la correzione entra da sola (≤ 1 mm), nessuna finestra",
      fin and fin[-1][0] and float(e_z.max()) <= 1.0 and w._autocal_dlg is None and w.camera.saved.get("method") == "dai lavori",
      (fin, float(e_z.max()), w._autocal_nota))
check("B6 nel file resta lo spessore per cui vale", w.camera.saved.get("spessore_ref") == 3.0, w.camera.saved.get("spessore_ref"))

# ------------------------------------------------------------------ D: la spunta dopo una calibrazione di precisione
w.qs.remove(autocal_ui.CHIAVE_ACCESA)  # mai accesa né spenta
w.qs.setValue(autocal_ui.CHIAVE_SPENTA_APPOSTA, False)
w.camera.autocam = SimpleNamespace(method="spot", last_photo=None, used_method="puntino laser", park=None)
w.camera.on_finished(giusta, "fatta")
check("D1 calibrazione di precisione riuscita: l'Autocalibrazione si accende", autocal_ui.accesa(w))
d = w.autocal_dialog()
d.chk.setChecked(False)
d.close()
w.camera.autocam = SimpleNamespace(method="spot", last_photo=None, used_method="puntino laser", park=None)
w.camera.on_finished(giusta, "fatta")
check("D2 …ma se la persona ha tolto la spunta, resta tolta", not autocal_ui.accesa(w))
w.camera.saved["grossolana"] = {"nadir": [1, 2]}
w.camera.saved["camera_index"] = 77
suoi = w.camera.model.to_dict()
check("D3 numero della camera cambiato: il file tiene tutto il resto (anche «approssimata»)",
      "grossolana" in {k for k in w.camera.saved if k not in suoi} and "method" in {k for k in w.camera.saved if k not in suoi})

# ------------------------------------------------------------------ X: guasti voluti
vero_sz = autocal_ui.zero_sicuro
w.profile.homing = False
autocal_ui.zero_sicuro = lambda _w: True
check("X1 guasto: senza il controllo dello zero entrerebbe da sola (A6 se ne accorge)", fare(misura_finta(scarto=(2, 1), massimo=2.5)) == "entra")
autocal_ui.zero_sicuro = vero_sz
w.profile.homing = fin_
vera_s = AS.sembra_spessore
AS.sembra_spessore = lambda *a: False
z18 = zone_di(18.0, 3.0)
sc, mx = scarto_di(z18)
w.camera.saved = {k: v for k, v in w.camera.saved.items() if k not in ("grossolana", "altezza_mm")}
check("X2 guasto: senza riconoscere la raggiera la correzione sbagliata non farebbe la domanda (C1 se ne accorge)",
      fare(misura_finta(scarto=sc, massimo=mx, reticolo="nuovo", q_prima=None, zone=z18)) != "spessore")
AS.sembra_spessore = vera_s

print(f"\n[{UI}] {sum(results)}/{len(results)} prove passate")
w.close()
sys.exit(0 if all(results) else 1)
