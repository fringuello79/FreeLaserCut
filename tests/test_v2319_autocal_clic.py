# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 21/12): «Calibra con i clic» — prima calibrazione della telecamera dall'alto: la testa va
al centro e ai quattro angoli a laser spento, la persona la indica in ogni foto; poi il primo lavoro la affina.

Il dato: coppie (punto del piano in mm, clic nella foto in px) → prospettiva (core.autocal_clic), salvata come
calibrazione approssimata («grossolana», ricerca della scala fino a 0,45 nel primo lavoro).
Simulatore della scheda e camera virtuale; il clic lo dà la camera virtuale (punto vero + scostamento fisso, come un
clic in alto sulla testa). Casi: K pulsante solo con le funzioni in prova; A tutto bene (cinque punti, laser mai
acceso, homing, file, primo lavoro preciso); B «Qui non si vede»; C «Ferma» a metà; D clic che non tornano fra loro;
E conti con i clic veri del B1; X guasti voluti.
Uso: python tests/test_v2319_autocal_clic.py [classica|banco]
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
ASPETTA = (autocal_ui.ATTESA_MS + autocal_ui.FERMA_MS) / 1000 + 2.0
originale = open(camera_file(), "rb").read()
check("0c camera del piano con la calibrazione «urtata» caricata", w.camera.model is not None
      and np.allclose(w.camera.model.H, urtata.H))


# ======================================================================================================================
# «Calibra con i clic»: la testa va in cinque punti a laser spento, la persona la indica nella foto (qui la risposta
# la dà la camera virtuale: punto vero del piano + uno scostamento fisso, come un clic in alto sulla testa)
# ======================================================================================================================
from freelasercut.core import autocal_clic as AK  # noqa: E402
from freelasercut.core import autocal_testa as AT  # noqa: E402

pezzi = [RectShape(110, 70), RectShape(30, 30), EllipseShape(36, 24)]
from PySide6.QtGui import QTransform  # noqa: E402

for p_, (px, py) in zip(pezzi, ((150, 160), (165, 175), (215, 190))):
    p_.set_transform(QTransform.fromTranslate(px, py))
ed.add(pezzi)
spin(0.2)
w.laser.verify_first.setChecked(False)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
inviate = []
ctl.line_sent.connect(lambda l: inviate.append(l))
SCOSTA = np.array([9.0, -14.0])  # il clic sta in alto sulla testa, non sul piano
richieste = []
piano = {"cosa": "giusto", "rng": np.random.default_rng(5)}


def risposta_finta(self):
    """Al posto della persona: dove la testa si vede nella foto, o «non si vede», o Ferma."""
    r = self.rich
    richieste.append({k: v for k, v in r.items() if k != "foto"} | {"foto_forma": np.asarray(r["foto"]).shape})
    cosa = piano["cosa"]
    if callable(cosa):
        cosa = cosa(r)
    if cosa == "ferma":
        return None
    if cosa == "non si vede":
        return self.NON_SI_VEDE
    u, v = cam_c.true_img(np.array([r["punto"]], float))[0] + SCOSTA + piano["rng"].normal(0, 1.5, 2)
    if cosa == "storto":
        u, v = u + 300.0, v
    return (float(u), float(v))


autocal_ui.ClicDialog.chiedi = risposta_finta


def zona_errore(mod, pts):
    return np.hypot(*(mod.img_to_bed(cam_c.true_img(pts)) - pts).T)


def nuova_partenza():
    for f_ in (camera_file(), AL.file_prima(camera_file())):
        if os.path.exists(f_):
            os.remove(f_)
    autocal_ui.ricarica(w)


def giro(cosa):
    piano["cosa"] = cosa
    richieste.clear()
    inviate.clear()
    w._autocal_dlg = w._calibra_dlg = None
    d_ = w.calibra_piano_dialog()
    d_.calibra_adesso("clic")
    partito_ = getattr(d_, "_giro", None) is not None
    until(lambda: getattr(d_, "_giro", None) is None, 300)
    spin(0.5)
    until(lambda: ctl.last_status.get("state") == "Idle", 40)
    return d_, partito_


QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
nuova_partenza()
cam_c = camera_nuova()
admin.set_unlocked(w.qs, False)
w._apply_admin()
check("K1 funzioni in prova bloccate: la voce «Calibra la telecamera del piano…» non c'è",
      not w.acts["calibra_piano"].isVisible())
admin.set_unlocked(w.qs, True)
w._apply_admin()
d = w.calibra_piano_dialog()
check("K2 funzioni in prova sbloccate: «Calibra con i clic…» c'è, accanto a «Calibra adesso»",
      d.b_clic.isVisible() and d.b_clic.isEnabled() and d.b_clic.text() == main_window.tr("Con cinque clic…"))
d.close()

# ------------------------------------------------------------------ A: tutto bene
d, partito = giro("giusto")
salvata = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
accese = [l for l in inviate if l.startswith(("M3", "M4")) or any(
    p_.startswith("S") and p_[1:].replace(".", "", 1).isdigit() and float(p_[1:]) > 0 for p_ in l.split())]
punti_visti = [r["punto"] for r in richieste]
check("A1 parte, chiede cinque clic (centro e quattro angoli) con una foto vera della telecamera, e salva la "
      "calibrazione «clic sulla testa» con il segno «approssimata»", partito and len(richieste) == 5
      and all(r["foto_forma"][:2] == (cam_c.H, cam_c.W) for r in richieste)
      and salvata.get("method") == AK.METODO and (salvata.get("grossolana") or {}).get("scala_max") == AK.SCALA_MAX,
      (partito, len(richieste), salvata.get("method"), d.giro.text()[:200]))
check("A2 il primo punto è il centro, poi gli angoli; tutti ad almeno 40 mm dai bordi",
      len(punti_visti) == 5 and abs(punti_visti[0][0] - bed[0] / 2) < 1 and abs(punti_visti[0][1] - bed[1] / 2) < 1
      and min(min(x, y, bed[0] - x, bed[1] - y) for x, y in punti_visti) >= AT.MARGINE_BORDI - 1e-6, punti_visti)
check("A3 laser mai acceso: solo spostamenti, e a fine giro l'homing", not accese
      and sum(l.startswith("$J=") for l in inviate) >= 5 and any(l.strip() == "$H" for l in inviate),
      (accese[:4], [l for l in inviate if l.startswith(("$J", "$H"))][:8]))
xs_, ys_ = np.linspace(40, bed[0] - 40, 6), np.linspace(40, bed[1] - 40, 6)
tutto = np.array([(x, y) for x in xs_ for y in ys_])
e_a = zona_errore(w.camera.model, tutto) if w.camera.model is not None else np.array([999.0])
check("A4 calibrazione approssimata: sbaglia al massimo di qualche centimetro (≤ 40 mm; la camera virtuale ha anche "
      "la lente a occhio di pesce, che qui non si stima)", float(e_a.max()) <= 40.0, float(e_a.max()))
check("A5 la spunta si accende da sola, la finestra dice «approssimata», l'elenco dice «con i clic»",
      autocal_ui.accesa(w) and "Prima calibrazione fatta" in d.giro.text()
      and any("con i clic" in autocal_ui.testo_voce(v) for v in AL.storia(camera_file())),
      [autocal_ui.testo_voce(v) for v in AL.storia(camera_file())])
cart = os.path.join(config_dir(), "autocal_clic_ultimo")
try:
    cj = json.load(open(os.path.join(cart, "clic.json"), encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    cj = {"errore": repr(exc)}
check("A6 foto e clic restano su questo PC (cartella «autocal_clic_ultimo»), leggibili",
      len(cj.get("clic") or []) == 5 and all(cv2.imread(os.path.join(cart, n)) is not None for n in cj.get("foto") or [])
      and cj.get("riuscito") is True, cj)
d.close()
fin.clear()
w._autocal_dlg = w._calibra_dlg = None
w.start_job()
until(lambda: bool(fin), 120)
until(lambda: getattr(w, "_autocal_ultima", (None, None))[0] is not None, ASPETTA + 150)  # la misura gira in sottofondo: su una macchina carica dura molto di più
es_c = getattr(w, "_autocal_ultima", (None, None))[0]
zona = np.array([(x, y) for x in np.linspace(150, 260, 8) for y in np.linspace(160, 230, 6)])
e_c = zona_errore(w.camera.model, zona) if w.camera.model is not None else np.array([99.0])
salvata2 = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
check("A7 primo lavoro dopo i clic: la correzione entra da sola ed è precisa (≤ 1 mm nella zona del lavoro)",
      es_c is not None and es_c.ok and salvata2.get("method") == "dai lavori" and float(e_c.max()) <= 1.0,
      None if es_c is None else (es_c.ok, es_c.motivo, es_c.fiducia, float(e_c.max()), es_c.dati.get("scala")))
if w._autocal_dlg is not None:
    w._autocal_dlg.close()

# ------------------------------------------------------------------ B: la testa non si vede
nuova_partenza()
visti_b = []


def angolo_nascosto(r):
    visti_b.append((r["indice"], tuple(r["punto"]), r["tentativo"]))
    if r["indice"] == 1 and r["tentativo"] < 2:  # il primo angolo: non si vede due volte, poi sì
        return "non si vede"
    if r["indice"] == 3:  # il terzo angolo non si vede mai
        return "non si vede"
    return "giusto"


d, _ = giro(angolo_nascosto)
p1 = [p for i, p, t in visti_b if i == 1]
p3 = [p for i, p, t in visti_b if i == 3]
cj = json.load(open(os.path.join(cart, "clic.json"), encoding="utf-8"))
check("B1 «Qui non si vede»: la testa rientra verso il centro e si riprova (punto diverso ogni volta)",
      len(p1) == 3 and len(set(p1)) == 3 and math.dist(p1[-1], (bed[0] / 2, bed[1] / 2)) < math.dist(
          p1[0], (bed[0] / 2, bed[1] / 2)), p1)
check("B2 …dopo quattro tentativi il punto si salta; con quattro clic la calibrazione si fa lo stesso, con l'avviso",
      len(p3) == 4 and cj.get("clic", [None] * 5)[3] is None and os.path.exists(camera_file())
      and "solo in 4 punti" in d.giro.text(), (len(p3), cj.get("clic"), d.giro.text()[-200:]))
d.close()

# ------------------------------------------------------------------ C: Ferma a metà
nuova_partenza()
contati = []


def ferma_al_terzo(r):
    contati.append(r["indice"])
    return "ferma" if r["indice"] == 2 else "giusto"


d, _ = giro(ferma_al_terzo)
check("C1 «Ferma» a metà: niente calibrazione salvata, la finestra lo dice, nessun altro punto chiesto",
      not os.path.exists(camera_file()) and contati == [0, 1, 2] and "non riuscita" in d.giro.text().lower(),
      (contati, d.giro.text()[:160]))
d.close()

# ------------------------------------------------------------------ D: clic che non tornano fra loro
nuova_partenza()
giri_d = []


def uno_storto(r):
    giri_d.append((r["indice"], r["rifai"]))
    return "storto" if (r["indice"] == 2 and not r["rifai"]) else "giusto"


d, _ = giro(uno_storto)
mov_d = [l for l in inviate if l.startswith("$J=")]
check("D1 un clic sbagliato di 300 px: i clic si rifanno sulle stesse foto (senza muovere la testa), poi la "
      "calibrazione si salva", [g for g in giri_d if g[1]] == [(i, True) for i in range(5)]
      and os.path.exists(camera_file()), (giri_d, d.giro.text()[:200]))
check("D2 …durante i clic rifatti la testa non si muove (solo i cinque punti e il ritorno)", len(mov_d) <= 7, len(mov_d))
d.close()

# ------------------------------------------------------------------ E: i conti, con i clic veri del B1 (21/12)
P_B1 = [(225, 220), (44, 132), (406, 132), (406, 396), (44, 396)]
I_B1 = [(886, 324), (1408, 68), (316, 81), (274, 905), (1527, 869)]
e1 = AK.calibra(P_B1, I_B1, (450.0, 440.0), (1920, 1080))
check("E1 clic veri del B1 (centro della ventola, camera capovolta e inclinata): calibrazione fatta, i clic tornano "
      "entro 5 px, inclinazione credibile", e1.ok and max(e1.scarti_px) <= 5.0
      and max(AT.lati_opposti(e1.modello.H, (450.0, 440.0))) <= AK.LATI_MAX, (e1.ok, e1.motivo, e1.scarti_px))
storto = list(I_B1)
storto[2] = (316, 231)
e2 = AK.calibra(P_B1, storto, (450.0, 440.0), (1920, 1080))
check("E2 un clic spostato di 150 px: «rifalli»", not e2.ok and e2.rifare, (e2.ok, e2.motivo))
e3 = AK.calibra(P_B1, [I_B1[0], None, None, None, I_B1[4]], (450.0, 440.0), (1920, 1080))
check("E3 due clic soli: niente calibrazione, e dice quanti ne servono", not e3.ok and e3.valori == (3, 2), e3.motivo)
ribaltati = [I_B1[0], I_B1[2], I_B1[1], I_B1[3], I_B1[4]]
e4 = AK.calibra(P_B1, ribaltati, (450.0, 440.0), (1920, 1080))
check("E4 clic scambiati fra due angoli: non è un piano visto dall'alto", not e4.ok, (e4.ok, e4.motivo, e4.rifare))
check("E5 rientra: verso il centro di un decimo del piano, mai oltre il centro",
      np.allclose(AK.rientra((40, 40), (240, 240), 0.1, (400, 400)), (40 + 40 / math.sqrt(2), 40 + 40 / math.sqrt(2)))
      and AK.rientra((235, 238), (240, 240), 0.1, (400, 400)) == (240.0, 240.0))

# ------------------------------------------------------------------ X: guasti voluti
vero_fuori = AK.CLIC_FUORI
AK.CLIC_FUORI = 10.0
gx = AK.calibra(P_B1, storto, (450.0, 440.0), (1920, 1080))
AK.CLIC_FUORI = vero_fuori
check("X1 guasto «controllo dei clic spento»: il clic storto passerebbe (E2 se ne accorge)", gx.ok)
vero_lati = AK.LATI_MAX
AK.LATI_MAX = 99.0
gl = AK.calibra(P_B1, ribaltati, (450.0, 440.0), (1920, 1080))
AK.LATI_MAX = vero_lati
check("X2 guasto «limiti spenti»: i clic scambiati darebbero una calibrazione (E4 se ne accorge, per la forma del "
      "piano)", gl.ok or not AK._convesso(gl.modello.H, (450.0, 440.0)) if gl.modello is not None else True)

ctl.disconnect_port()
spin(0.3)
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
os._exit(0 if all(results) else 1)
