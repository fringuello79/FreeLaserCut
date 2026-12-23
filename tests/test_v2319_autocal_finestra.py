# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: Autocalibrazione della telecamera dall'alto dai lavori fatti, nel programma vero (per tutti,
spenta di serie, si accende dalla sua finestra).

Simulatore della scheda e camera virtuale che inquadra il piano e vede i segni che il simulatore brucia. La
calibrazione salvata è quella giusta spostata di qualche pixel (camera urtata dopo la calibrazione).
Casi: A lavoro vero finito bene → finestra con lo scarto e la proposta, più precisa di quella salvata, file della
calibrazione intatto finché non si preme; B «Usa questa» e «Riprendi la calibrazione di prima» (avanti e indietro);
C registro locale e foto dell'ultima misura; D G-code identico con la funzione accesa e spenta; E spunta tolta:
niente foto né misura, voce sempre nel menu; K finestra (spunta, telecamera mai calibrata, «va già bene»);
C «Calibra adesso» da zero (testa a laser spento), poi il primo lavoro che affina da solo, e il ritorno; F lavoro fermato: niente misura; H foto «dopo» solo a macchina ferma e avviso
all'avvio; I braccio dell'asse X sopra il disegno nella foto di prima; X guasti voluti (un errore della misura non
ferma il lavoro).
Uso: python tests/test_v2319_autocal_finestra.py [classica|banco]
"""
import json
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

admin.set_unlocked(w.qs, False)
w._apply_admin()
gruppo = [a for a in w.m_laser_groups[main_window.tr("Telecamere")].actions() if a.isVisible()]
check("0d «Autocalibrazione…» c'è per tutti (funzioni in prova bloccate), prima voce di Laser → Telecamere",
      w.acts["autocal"].isVisible() and gruppo and gruppo[0] is w.acts["autocal"]
      and w.acts["autocal"].text() == main_window.tr("Autocalibrazione…"), [a.text() for a in gruppo])
check("0e spenta di serie", not autocal_ui.accesa(w))
d0 = w.autocal_dialog()
check("K1 dal menu si apre la sua finestra: in cima la spunta «Attiva l'autocalibrazione», non spuntata, poi la "
      "spiegazione; «Usa questa» spento, niente da riprendere",
      d0 is not None and d0.isVisible() and d0.chk.text() == main_window.tr("Attiva l'autocalibrazione")
      and not d0.chk.isChecked() and d0.esito.isHidden() and d0.layout().itemAt(1).widget() is d0.chk and d0.spiega.isVisible() and not d0.b_usa.isEnabled()
      and not d0.b_prima.isEnabled() and d0.b_calibra.isVisible())
d0.chk.setChecked(True)
check("K2 la spunta accende la funzione (ricordata)", autocal_ui.accesa(w)
      and w.qs.value(autocal_ui.CHIAVE_ACCESA) in (True, "true"))
d0.close()

from PySide6.QtGui import QTransform  # noqa: E402

pezzi = [RectShape(110, 70), RectShape(30, 30), EllipseShape(36, 24)]
for p_, (px, py) in zip(pezzi, ((150, 160), (165, 175), (215, 190))):  # un disegno non simmetrico al centro
    p_.set_transform(QTransform.fromTranslate(px, py))
ed.add(pezzi)
spin(0.2)
w.laser.verify_first.setChecked(False)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))  # il lavoro dove sta nel disegno

# ------------------------------------------------------------------ D: G-code identico accesa / spenta
righe_on = list(w.build_job().lines)
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, False)
righe_off = list(w.build_job().lines)
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, True)
check("D1 il lavoro (G-code) è identico con la funzione accesa e spenta", righe_on == righe_off and len(righe_on) > 10)

from freelasercut.ui import autocal_precisione, calibra_piano  # noqa: E402

DA_SOLA = []  # per ogni misura: la finestra si è aperta da sola?
domande_sp = []
autocal_precisione.SpessoreDialog.chiedi = lambda self, fatto: (domande_sp.append((self.ora.value(), self.ref.value())), fatto(None))


def misura_finita(t=10):
    """Aspetta la fine della misura; se la finestra non si è aperta da sola (0.23.19: solo quando c'è da decidere) la
    apre dal menu, per leggere l'esito."""
    vecchia = getattr(w, "_autocal_vista", None)
    ok = until(lambda: getattr(w, "_autocal_ultima", (None, None))[0] not in (None, vecchia), ASPETTA + max(t, 150))
    spin(0.3)
    DA_SOLA.append(w._autocal_dlg is not None)
    w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
    if ok and w._autocal_dlg is None:
        w.autocal_dialog()
        spin(0.2)
    return ok


fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
inviate = []
ctl.line_sent.connect(lambda l: inviate.append(l))

# ------------------------------------------------------------------ A: lavoro vero finito bene
inviate.clear()
scatti.clear()
w.start_job()
check("A1 all'avvio c'è la foto «prima» e ci sono i tratti del lavoro sul piano",
      until(lambda: getattr(w, "_autocal", None) is not None or bool(fin), 5) and w._autocal is not None
      and w._autocal["prima"].shape == (vera.H, vera.W, 3) and len(w._autocal["tratti"]) > 4)
check("A1b la barra in basso dice che questo lavoro verrà misurato", "foto di prima fatta" in getattr(
    w, "_autocal_nota", ""), getattr(w, "_autocal_nota", None))
until(lambda: bool(fin), 120)
check("A2 il lavoro finisce bene", fin and fin[-1][0], fin)
inviate_on = [l for l in inviate if l.startswith(("G", "M", "S"))]
lavoro_on = list(ctl.job_lines or [])
check("A4 a lavoro finito, con uno scarto grande su cui decidere, la finestra si apre da sola con la misura", until(
    lambda: getattr(w, "_autocal_dlg", None) is not None and w._autocal_dlg.isVisible(), 60))
dlg = w._autocal_dlg
es = dlg.es
w._autocal_vista = es
spin(0.5)
check("H1 la foto di dopo è stata chiesta a scheda a riposo, lavoro chiuso e testa ferma dov'è adesso",
      len(scatti) >= 1 and scatti[-1][0] == "Idle" and not scatti[-1][2]
      and scatti[-1][1] == tuple(ctl.last_status.get("MPos") or ())[:2], (scatti, ctl.last_status))
check("A5 proposta pronta, modo «posizione», «Usa questa» acceso",
      es is not None and es.ok and es.modo == "posizione" and dlg.b_usa.isEnabled(),
      None if es is None else (es.ok, es.motivo, es.fiducia, es.dopo_mm, es.frasi()))
zx, zy, zw, zh = es.zona if es is not None and es.zona else (60, 60, 100, 60)
zona = np.array([(x, y) for x in np.linspace(zx, zx + zw, 8) for y in np.linspace(zy, zy + zh, 6)])


def errore(mod):
    return np.hypot(*(mod.img_to_bed(cam.true_img(zona)) - zona).T)


e_prop = errore(es.proposta) if es is not None and es.proposta is not None else np.array([99.0])
e_vec = errore(urtata)
check("A6 sulla zona del lavoro la proposta sbaglia al massimo 0,5 mm (quella salvata più di 3)",
      float(e_prop.max()) <= 0.5 and float(e_vec.min()) > 3.0, (float(e_prop.max()), float(e_vec.min())))
check("A7 lo scarto mostrato è scritto nella finestra (X e Y in mm)", "Scarto" in dlg.testo.text()
      and "X " in dlg.testo.text(), dlg.testo.text()[:200])
check("A8 la foto con il disegno sopra (arancio = adesso, verde = proposta) si vede", dlg.foto.isVisible()
      and not dlg.foto.pixmap().isNull())
check("A9 finché non si preme niente, la calibrazione salvata è quella di prima, byte per byte",
      open(camera_file(), "rb").read() == originale and np.allclose(w.camera.model.H, urtata.H))

# ------------------------------------------------------------------ B: Usa questa / Riprendi
dlg.b_usa.click()
spin(0.3)
nuovo, extra = CC.CameraModel.load(camera_file())
check("B1 «Usa questa»: la proposta è in uso nel pannello della camera e nel file", np.allclose(nuovo.H, es.proposta.H)
      and np.allclose(w.camera.model.H, es.proposta.H) and extra.get("method") == "dai lavori")
check("B2 nel file restano numero della camera, metodo e i dati della misura (spessore, zona, fiducia)",
      extra.get("camera_index") == SIM_CAMERA and extra.get("dai_lavori", {}).get("fiducia") == es.fiducia
      and "spessore_mm" in extra.get("dai_lavori", {}), extra)
check("B3 quella di prima è da parte, identica", open(AL.file_prima(camera_file()), "rb").read() == originale)
check("B4 «Usa questa» non si preme due volte; «Riprendi» è acceso", not dlg.b_usa.isEnabled()
      and dlg.b_prima.isEnabled())
dlg.b_prima.click()
spin(0.3)
check("B5 «Riprendi la calibrazione di prima»: file e pannello tornano a quella di prima",
      open(camera_file(), "rb").read() == originale and np.allclose(w.camera.model.H, urtata.H))
dlg.b_prima.click()
spin(0.3)
check("B6 un secondo clic rimette quella dai lavori", np.allclose(w.camera.model.H, es.proposta.H))
dlg.close()
d2 = w.autocal_dialog()
spin(0.2)
check("B7 dal menu la finestra riapre l'ultima misura, con «Riprendi»", d2 is not None and d2.es is es
      and d2.b_prima.isEnabled())
d2.close()

# ------------------------------------------------------------------ C: registro e foto dell'ultima misura
reg = os.path.join(config_dir(), "autocal_lavori.jsonl")
righe_reg = [json.loads(r) for r in open(reg, encoding="utf-8")] if os.path.exists(reg) else []
testo_reg = open(reg, encoding="utf-8").read() if os.path.exists(reg) else ""
check("C1 registro locale: una riga per misura, solo numeri (niente percorsi, niente foto)",
      len(righe_reg) == 1 and righe_reg[0]["ok"] and TMP not in testo_reg and "png" not in testo_reg, testo_reg[:200])
cart = os.path.join(config_dir(), "autocal_ultimo")
check("C2 le due foto dell'ultima misura restano solo su questo PC (per i rapporti)",
      all(os.path.exists(os.path.join(cart, f)) for f in ("prima.png", "dopo.png", "tratti.npy", "misura.json")))

# ------------------------------------------------------------------ F: lavoro fermato
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w.start_job()
until(lambda: ctl.job_active and ctl.job_acked > 5, 20)
ctl.stop_job()
until(lambda: bool(fin), 30)
spin(ASPETTA)
check("F1 lavoro fermato con Stop: niente misura e niente finestra", fin and not fin[-1][0]
      and w._autocal_dlg is None and len(open(reg, encoding="utf-8").readlines()) == 1, fin)
ctl.home()
spin(1.0)  # l'homing deve prima partire: «homed» è ancora vero da prima
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle" and not ctl.job_active, 30)
spin(0.5)

# ------------------------------------------------------------------ E: spunta tolta
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, False)
fin.clear()
inviate.clear()
w.start_job()
spin(0.3)
check("E1 spunta tolta: nessuna foto all'avvio, la voce del menu resta", w._autocal is None
      and w.acts["autocal"].isVisible())
until(lambda: bool(fin), 120)
spin(ASPETTA)
check("E2 …e a fine lavoro nessuna misura", fin and fin[-1][0] and w._autocal_dlg is None, (fin, w._autocal_dlg))
inviate_off = [l for l in inviate if l.startswith(("G", "M", "S"))]
lavoro_off = list(ctl.job_lines or [])
check("A3 lavoro mandato e comandi fuori dal lavoro identici con la funzione accesa (A) e spenta (E): nessun "
      "movimento o accensione in più", lavoro_on == lavoro_off and len(lavoro_on) > 10 and inviate_on == inviate_off,
      (len(lavoro_on), len(lavoro_off), inviate_on, inviate_off))

# ------------------------------------------------------------------ K: telecamera mai calibrata, «va già bene»
modello_vero = w.camera.model
w.camera.model = None
motivo_k = autocal_ui._prepara(w, list(w.job.lines) if getattr(w, "job", None) is not None else [])
admin.set_unlocked(w.qs, True)
dk = w.autocal_dialog()
dk.b_calibra.click()
spin(0.2)
dcp = getattr(w, "_calibra_dlg", None)
admin.set_unlocked(w.qs, False)
check("K3 telecamera dall'alto mai calibrata: il lavoro non viene misurato e «Calibra la telecamera…» apre la finestra "
      "con tutti i modi", motivo_k == "la telecamera dall'alto non è ancora calibrata" and dcp is not None
      and dcp.isVisible() and all(b.isVisible() and b.isEnabled() for b in (dcp.b_adesso, dcp.b_clic, dcp.b_mano, dcp.b_calibra))
      and "non è ancora calibrata" in dk.testo.text(), (motivo_k, dk.testo.text()[:200]))
dcp.close()
dk.close()
w.camera.model = modello_vero
debole = AL.Esito()
debole.scarto, debole.scarto_max, debole.fiducia = (0.05, 0.2), 2.0, "bassa"
debole.motivo = "il disegno non si sovrappone bene a ciò che vede la camera (pezzo mosso, testa davanti o segni poco " \
                "visibili?)"
dk = autocal_ui.mostra(w, debole, {})
check("K4 scarto medio 0,2 mm con una misura poco sicura: dice che la calibrazione va già bene, non «non si "
      "sovrappone»", main_window.tr("La calibrazione di adesso va già bene su questo lavoro") in dk.testo.text()
      and main_window.tr("Nessuna proposta") not in dk.testo.text() and not dk.b_usa.isEnabled(), dk.testo.text())
debole.scarto = (1.5, -2.0)
dk = autocal_ui.mostra(w, debole, {})
check("K5 …con uno scarto di 2,5 mm invece niente «va già bene»", main_window.tr("Nessuna proposta") in dk.testo.text()
      and main_window.tr("La calibrazione di adesso va già bene su questo lavoro") not in dk.testo.text())
dk.close()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]

# ------------------------------------------------------------------ X: guasti voluti
w.qs.setValue(autocal_ui.CHIAVE_ACCESA, True)
vero = AL.tratti_accesi
AL.tratti_accesi = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("guasto voluto"))
fin.clear()
w.start_job()
until(lambda: bool(fin), 120)
AL.tratti_accesi = vero
check("X1 guasto nella foto «prima» (errore voluto): il lavoro parte e finisce lo stesso", fin and fin[-1][0], fin)
vera_misura = AL.misura
AL.misura = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("guasto voluto"))
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w.start_job()
until(lambda: bool(fin), 120)
misura_finita(10)
AL.misura = vera_misura
check("X2 guasto nella misura: il lavoro finisce bene e la finestra dice che non c'è proposta",
      fin and fin[-1][0] and w._autocal_dlg is not None and not w._autocal_dlg.b_usa.isEnabled()
      and "Nessuna proposta" in w._autocal_dlg.testo.text())
w._autocal_dlg.close()

# ------------------------------------------------------------------ H: si aspetta la macchina ferma (scheda finta)
from types import SimpleNamespace  # noqa: E402

from PySide6.QtCore import QObject  # noqa: E402


class FintaFinestra(QObject):
    def __init__(self):
        super().__init__()
        self.ctl = SimpleNamespace(last_status={"state": "Run", "MPos": [50.0, 50.0, 0.0]})

    def statusBar(self):
        return w.statusBar()


def prova_attesa():
    """La scheda finta: in corsa, poi a riposo ma con la testa che ancora si sposta (ritorno all'origine a scatti),
    poi ferma da 0,9 s in poi. Ritorna dopo quanti secondi parte la foto di dopo (None = mai)."""
    ff = FintaFinestra()
    chiamata = []
    vero_dopo = autocal_ui._dopo
    autocal_ui._dopo = lambda win, stato: chiamata.append(time.monotonic())
    t0 = time.monotonic()
    autocal_ui._aspetta_ferma(ff, {})
    while time.monotonic() - t0 < 6.0 and not chiamata:
        dt = time.monotonic() - t0
        if dt < 0.4:
            ff.ctl.last_status = {"state": "Run", "MPos": [50.0, 50.0, 0.0]}
        elif dt < 0.9:
            ff.ctl.last_status = {"state": "Idle", "MPos": [50.0 - 80.0 * dt, 50.0, 0.0]}
        else:
            ff.ctl.last_status = {"state": "Idle", "MPos": [0.0, 0.0, 0.0]}
        spin(0.02)
    autocal_ui._dopo = vero_dopo
    return (chiamata[0] - t0) if chiamata else None


dopo_s = prova_attesa()
minimo = 0.9 + (autocal_ui.FERMA_MS + autocal_ui.ATTESA_MS) / 1000.0
check("H2 la foto di dopo parte solo quando la testa è ferma da un secondo (non appena la scheda dice «a riposo»)",
      dopo_s is not None and minimo - 0.25 <= dopo_s <= minimo + 1.0, (dopo_s, minimo))
ferma_vera = autocal_ui.FERMA_MS
autocal_ui.FERMA_MS = 0
presto_s = prova_attesa()
autocal_ui.FERMA_MS = ferma_vera
check("H3 guasto voluto: senza l'attesa della testa ferma la foto partirebbe prima (H2 lo vede)",
      presto_s is not None and presto_s < minimo - 0.25, (presto_s, minimo))

# ------------------------------------------------------------------ I: braccio sopra il disegno nella foto di prima
if not np.allclose(w.camera.model.H, urtata.H):  # si riparte dalla calibrazione urtata
    AL.riprendi(camera_file())
    autocal_ui.ricarica(w)
ctl.jog_to(200.0, 150.0)  # la testa sopra il pezzo: il braccio (visto più in su) copre la parte alta del disegno
until(lambda: ctl.last_status.get("state") == "Idle"
      and abs((ctl.last_status.get("MPos") or [0, 0])[1] - 150.0) < 0.5, 30)
cam_i = camera_nuova(braccio=True)
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w.start_job()
until(lambda: bool(fin), 120)
misura_finita(30)
es_i = w._autocal_dlg.es if w._autocal_dlg is not None else None
e_i = errore(es_i.proposta) if es_i is not None and es_i.proposta is not None else np.array([99.0])
check("I1 braccio e testa sopra il disegno nella foto di prima (poi la testa torna all'origine): calibrazione di "
      "partenza quella urtata, proposta con errore ≤ 0,6 mm (più di metà del disegno è coperta; un pixel della "
      "foto è 0,5 mm), e dice quanta parte era coperta",
      np.allclose(w.camera.model.H, urtata.H) and es_i is not None and es_i.ok and float(e_i.max()) <= 0.6
      and (es_i.dati.get("coperto") or 0) > 0.05 and any("coprono" in a for a in es_i.frasi()),
      None if es_i is None else (es_i.ok, es_i.motivo, float(e_i.max()), es_i.dati.get("coperto"), es_i.frasi()))
check("I2 durante la prova la camera aveva davvero il braccio", w.camera.src is cam_i and cam_i.gantry)
if w._autocal_dlg is not None:
    w._autocal_dlg.close()

# ------------------------------------------------------------------ C: «Calibra adesso» da zero, poi il primo lavoro
for f_ in (camera_file(), AL.file_prima(camera_file())):
    if os.path.exists(f_):
        os.remove(f_)
autocal_ui.ricarica(w)
cam_c = camera_nuova()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w.acts["calibra_piano"].setVisible(True)
w._apply_admin()
d = w.autocal_dialog()
aperte = []
cal_vera = w.camera_calibration
w.camera_calibration = lambda area=None: aperte.append(area)
d.b_calibra.click()
w.camera_calibration = cal_vera
check("C00 funzioni in prova bloccate: la voce «Calibra la telecamera del piano…» non c'è (muove la testa: prima va "
      "provata su macchine vere) e «Calibra la telecamera…» apre la calibrazione di sempre",
      not w.acts["calibra_piano"].isVisible() and aperte == ["alto"]
      and "Prima calibra la telecamera" in d.testo.text(), (aperte, d.testo.text()[:160]))
d.close()
admin.set_unlocked(w.qs, True)
w._apply_admin()
d = w.calibra_piano_dialog()
check("C0 funzioni in prova sbloccate, telecamera mai calibrata: voce nel menu e finestra con i quattro modi",
      w.acts["calibra_piano"].isVisible() and w.camera.model is None and d.b_adesso.isVisible() and d.b_adesso.isEnabled()
      and d.b_clic.isVisible() and d.b_mano.isVisible() and d.b_calibra.isVisible()
      and "non è ancora calibrata" in d.stato.text(), d.stato.text()[:160])
domande = []
QMessageBox.question = staticmethod(lambda _p, _t, testo, *a, **k: (domande.append(testo), QMessageBox.Yes)[1])
vero_homing = w.profile.homing
w.profile.homing = False  # macchina senza finecorsa: la spiegazione giusta, e qui si risponde «No»
QMessageBox.question = staticmethod(lambda _p, _t, testo, *a, **k: (domande.append(testo), QMessageBox.No)[1])
d.calibra_adesso()
w.profile.homing = vero_homing
check("C1 macchina senza finecorsa: prima di muovere dice in parole semplici di portare la testa nello 0 prima di "
      "accenderla e di controllare l'area, poi chiede; con «No» non si muove niente",
      domande and "non ha i finecorsa" in domande[-1] and "angolo dello 0" in domande[-1] and "mm" in domande[-1]
      and getattr(d, "_giro", None) is None, domande[-1:] if domande else None)
QMessageBox.question = staticmethod(lambda _p, _t, testo, *a, **k: (domande.append(testo), QMessageBox.Yes)[1])
inviate.clear()
from freelasercut.core import autocal_testa as AT  # noqa: E402

giro_punti = []
vera_griglia = AT.griglia
AT.griglia = lambda box, *a, **k: (lambda r: (giro_punti.extend(r[0]), r)[1])(vera_griglia(box, *a, **k))
w.camera.method.setCurrentIndex(w.camera.method.findData("raw"))  # come sul B1: «Mostra senza calibrazione»
era_cosi_come_e = w.camera.is_raw()
d.calibra_adesso()
partito = getattr(d, "_giro", None) is not None
until(lambda: getattr(d, "_giro", None) is None, 300)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
salvata = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
accese = [l for l in inviate if l.startswith(("M3", "M4")) or any(
    p_.startswith("S") and p_[1:].replace(".", "", 1).isdigit() and float(p_[1:]) > 0 for p_ in l.split())]
check("C2 «Calibra adesso»: il giro parte e finisce, nel file la calibrazione con metodo «testa» e il segno "
      "«grossolana»", partito and salvata.get("method") == "testa" and "grossolana" in salvata
      and w.camera.model is not None, (partito, d.giro.text()[:200], sorted(salvata)[:12]))
check("C3 laser mai acceso durante il giro (nessun M3/M4, nessuna potenza): solo spostamenti",
      not accese and sum(l.startswith("$J=") for l in inviate) >= 20, (accese[:5], len(inviate)))
spin(1.0)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 40)
check("C3c a giro finito la macchina rifà l'homing da sola (B1 del 20/12: dopo il giro la posizione poteva non "
      "essere più giusta) e la finestra lo dice", any(l.strip() == "$H" for l in inviate)
      and "homing" in d.giro.text().lower(), ([l for l in inviate if l.startswith("$H")], d.giro.text()[-120:]))
AT.griglia = vera_griglia
vicino = min([min(x, y, bed[0] - x, bed[1] - y) for x, y in giro_punti] or [0.0])
check("C3b la testa non va mai a meno di 40 mm dai bordi del piano (sul B1 vero, con il solo margine della zona "
      "sicura, ha toccato un finecorsa)", giro_punti and vicino >= AT.MARGINE_BORDI - 1e-6, (len(giro_punti), vicino))
e_g = np.hypot(*(w.camera.model.img_to_bed(cam_c.true_img(griglia)) - griglia).T) if w.camera.model else [999]
check("C4 la calibrazione grossolana sbaglia di centimetri, non di più (≤ 10 cm)", float(np.max(e_g)) <= 100.0,
      float(np.max(e_g)))
check("C5 la spunta si è accesa da sola e la finestra dice «approssimata, si sistema dal primo lavoro»",
      autocal_ui.accesa(w) and "Prima calibrazione fatta" in d.giro.text()
      and "primo lavoro" in d.giro.text() and "approssimata" in d.stato.text(), (d.giro.text(), d.stato.text()))
check("C5a con «Mostra senza calibrazione» scelto prima del giro, a calibrazione fatta la vista passa a quella "
      "calibrata (sul B1 la foto restava capovolta e sembrava non cambiato niente) e la scelta resta salvata",
      era_cosi_come_e and not w.camera.is_raw() and w.qs.value("camera_raw", "false") in (False, "false"),
      (era_cosi_come_e, w.camera.method.currentData(), w.qs.value("camera_raw")))
cart_giro = os.path.join(config_dir(), "autocal_testa_ultimo")
try:
    giro_json = json.load(open(os.path.join(cart_giro, "giro.json"), encoding="utf-8"))
except Exception as exc:  # noqa: BLE001
    giro_json = {"errore": repr(exc)}
foto_giro = giro_json.get("foto") or []
check("C5b le foto del giro restano su questo PC: una per punto più le due del punto di controllo (prima e dopo "
      "il giro), tutte leggibili, e i numeri del giro (punti, testa vista, riuscito, ritorno entro 3 mm)",
      len(foto_giro) == len(giro_json.get("punti") or []) + 2
      and foto_giro[-2:] == ["ancora_prima.jpg", "ancora_dopo.jpg"] and len(foto_giro) >= 8
      and giro_json.get("ritorno_mm") is not None and giro_json["ritorno_mm"] <= 3.0
      and all(cv2.imread(os.path.join(cart_giro, n)) is not None for n in foto_giro)
      and giro_json.get("riuscito") is True and giro_json.get("viste", 0) >= 8
      and len(giro_json.get("teste") or []) == len(giro_json["punti"]), {k: v for k, v in giro_json.items()
                                                                          if k not in ("punti", "teste")})
d.close()
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
avvisi_foto = []
banner_vero = w.show_banner
w.show_banner = lambda testo, *a, **k: (avvisi_foto.append(testo), banner_vero(testo, *a, **k))[1]
w.start_job()
until(lambda: bool(fin), 120)
misura_finita(30)
w.show_banner = banner_vero
check("C6z finito il lavoro compare l'avviso «non toccare il pezzo… fotografo il lavoro», e a foto fatta sparisce "
      "(resta solo finché serve: poi il pezzo si può togliere)",
      avvisi_foto.count(autocal_ui._testo_avviso_foto()) == 1
      and not (w.banner.isVisible() and w.banner_text.text() == autocal_ui._testo_avviso_foto()),
      (avvisi_foto, w.banner.isVisible()))
check("C6y con la correzione entrata da sola la finestra non si apre: solo una riga in basso", DA_SOLA[-1] is False
      and "corretta la zona" in getattr(w, "_autocal_nota", ""), (DA_SOLA[-1], getattr(w, "_autocal_nota", "")))
dc = w._autocal_dlg
es_c = dc.es if dc is not None else None
salvata2 = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
e_c = np.hypot(*(w.camera.model.img_to_bed(cam_c.true_img(zona)) - zona).T) if w.camera.model else [99.0]
check("C6 primo lavoro dopo la calibrazione grossolana: la correzione entra da sola, errore ≤ 1 mm sulla zona del "
      "lavoro (prima centimetri)", es_c is not None and getattr(es_c, "da_sola", False)
      and salvata2.get("method") == "dai lavori" and (salvata2.get("dai_lavori") or {}).get("come") == "da sola"
      and "grossolana" not in salvata2 and float(np.max(e_c)) <= 1.0,
      None if es_c is None else (es_c.ok, es_c.motivo, es_c.fiducia, float(np.max(e_c)), es_c.dati.get("scala")))
check("C7 …la finestra dice che l'ha affinata da sola, «Usa questa» spento, «Torna alla calibrazione precedente» "
      "acceso", dc is not None and "affinata" in dc.testo.text() and not dc.b_usa.isEnabled()
      and dc.b_prima.isEnabled(), None if dc is None else dc.testo.text()[:300])
if dc is not None:
    dc.b_prima.click()
    spin(0.2)
tornata = json.load(open(camera_file(), encoding="utf-8")) if os.path.exists(camera_file()) else {}
check("C8 «Torna alla calibrazione precedente» rimette quella grossolana (e un altro clic quella affinata)",
      tornata.get("method") == "testa" and "grossolana" in tornata, tornata.get("method"))
check("C8b …e il pulsante ora si chiama «Recupera la calibrazione successiva», con la riga che dice che si sta "
      "usando una calibrazione precedente (Ale, 20/12: premuto per errore, non era chiaro come tornare)",
      dc is not None and dc.b_prima.text() == "Recupera la calibrazione successiva" and dc.b_prima.isEnabled()
      and "Stai usando una calibrazione precedente" in dc.testo.text(),
      None if dc is None else (dc.b_prima.text(), dc.testo.text()[-200:]))
if dc is not None:
    dc.b_prima.click()
    spin(0.2)
check("C9 …e di nuovo quella affinata; il pulsante torna «Torna alla calibrazione precedente»",
      json.load(open(camera_file(), encoding="utf-8")).get("method") == "dai lavori"
      and dc is not None and dc.b_prima.text() == "Torna alla calibrazione precedente", dc and dc.b_prima.text())
# «Scegli una calibrazione…»: l'elenco, e la scelta della più vecchia
voci_s = AL.storia(camera_file())
ds = autocal_ui.StoriaDialog(dc, voci_s)
righe_s = [ds.elenco.item(i).text() for i in range(ds.elenco.count())]
ds.elenco.setCurrentRow(0)
ok_in_uso = ds.b_ok.isEnabled()
ds.elenco.setCurrentRow(ds.elenco.count() - 1)
check("C9b «Scegli una calibrazione…»: elenco con la più recente in cima segnata «in uso» (non sceglibile), le "
      "altre sceglibili, con data e come sono nate", dc.b_scegli.isEnabled() and len(righe_s) >= 3
      and "in uso" in righe_s[0] and "affinata con i lavori" in righe_s[0] and not ok_in_uso and ds.b_ok.isEnabled()
      and any("prima calibrazione automatica" in r_ for r_ in righe_s), righe_s)
ds.close()
exec_vero = autocal_ui.StoriaDialog.exec
autocal_ui.StoriaDialog.exec = lambda self: (self.elenco.setCurrentRow(self.elenco.count() - 1), self._ok(),
                                             self.result())[2]
affinata_t = open(camera_file(), encoding="utf-8").read()
dc.scegli()
spin(0.2)
scelta_t = json.load(open(camera_file(), encoding="utf-8"))
check("C9c scelta la più vecchia dell'elenco: è lei in uso (la calibrazione «urtata» dell'inizio), il pannello la "
      "usa, quella affinata è da parte e il pulsante dice «Recupera la calibrazione successiva»",
      scelta_t.get("method") == "punti a mano" and open(AL.file_prima(camera_file()), encoding="utf-8").read()
      == affinata_t and dc.b_prima.text() == "Recupera la calibrazione successiva"
      and w.camera.saved.get("method") == "punti a mano", (scelta_t.get("method"), dc.b_prima.text()))
dc.b_prima.click()
spin(0.2)
autocal_ui.StoriaDialog.exec = exec_vero
check("C9d …e lo stesso pulsante rimette quella affinata, identica", open(camera_file(), encoding="utf-8").read()
      == affinata_t and dc.b_prima.text() == "Torna alla calibrazione precedente")
dc.close()

# C9e–C9g (0.23.19, Ale 20/12 21:22): un lavoro piccolo lontano non sposta la zona già precisa del lavoro grande
prima_9e = w.camera.model
e_prima = np.hypot(*(prima_9e.img_to_bed(cam_c.true_img(zona)) - zona).T)
ed.doc.shapes = []
ed.changed.emit()
piccolo = RectShape(40, 30)
px9, py9 = bed[0] - 100.0, 50.0
piccolo.set_transform(QTransform.fromTranslate(px9, py9))
ed.add([piccolo])
spin(0.2)
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w.start_job()
until(lambda: bool(fin), 120)
misura_finita(30)
d9 = w._autocal_dlg
es9 = d9.es if d9 is not None else None
dopo_9e = w.camera.model
e_dopo = np.hypot(*(dopo_9e.img_to_bed(cam_c.true_img(zona)) - zona).T)
z9 = np.array([(x, y) for x in np.linspace(px9, px9 + 40, 5) for y in np.linspace(py9, py9 + 30, 4)])
e9 = np.hypot(*(dopo_9e.img_to_bed(cam_c.true_img(z9)) - z9).T)
check("C9e secondo lavoro, piccolo e lontano: la correzione entra da sola (fiducia buona) e il reticolato viene "
      "aggiornato solo nella sua zona", es9 is not None and getattr(es9, "da_sola", False)
      and (es9.dati or {}).get("reticolo") == "aggiornato" and float(np.max(e9)) <= 1.0,
      None if es9 is None else (es9.ok, es9.fiducia, es9.dati, getattr(es9, "scarto_max", None), float(np.max(e9))))
spost_zona = np.hypot(*(dopo_9e.img_to_bed(cam_c.true_img(zona)) - prima_9e.img_to_bed(cam_c.true_img(zona))).T)
check("C9f …la zona del primo lavoro, già precisa, resta dov'era: si sposta di 0,3 mm al massimo e l'errore resta "
      "≤ 1 mm (prima un lavoro piccolo spostava tutto il piano)", float(np.max(spost_zona)) <= 0.3
      and float(np.max(e_dopo)) <= max(1.0, float(np.max(e_prima)) + 0.1),
      (float(np.max(spost_zona)), float(np.max(e_prima)), float(np.max(e_dopo))))
check("C9g …e la finestra lo dice in una riga: corretta la zona di questo lavoro, il resto del piano non toccato",
      d9 is not None and "il resto del piano non è stato toccato" in d9.testo.text(),
      None if d9 is None else d9.testo.text()[:300])
if d9 is not None:
    d9.close()
ed.doc.shapes = []
ed.changed.emit()
ed.add(pezzi)
spin(0.2)

# ------------------------------------------------------------------ C10–C12: finecorsa toccato nel giro (prova sul B1)
# La corsa vera a destra finisce 60 mm prima del bordo del piano del profilo: lì scatta il finecorsa (allarme 1), con
# la testa ferma sul finecorsa come su una macchina vera
LIMITE = bed[0] - 60.0  # dentro il margine del giro (40 mm): il finecorsa vero arriva prima del bordo del profilo
vero_muovi = ctl.sim._move_to


def muovi_corto(target, feed, gen):
    s0 = list(ctl.sim.pos)
    bx0 = w.profile.to_bed(s0[0], s0[1])[0]
    bx1 = w.profile.to_bed(target[0], target[1])[0]
    if bx1 > LIMITE + 1e-6:
        t = 0.0 if bx0 >= LIMITE else (LIMITE - bx0) / (bx1 - bx0)
        ctl.sim.pos[0] = s0[0] + t * (target[0] - s0[0])
        ctl.sim.pos[1] = s0[1] + t * (target[1] - s0[1])
        ctl.sim.state = "Alarm"
        ctl.sim._emit("ALARM:1\r\n[MSG:Reset to continue]\r\n")
        return None
    return vero_muovi(target, feed, gen)


w.profile.bordi_toccati = {}
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
ctl.sim._move_to = muovi_corto
dl = w.calibra_piano_dialog()
dl.calibra_adesso()
until(lambda: getattr(dl, "_giro", None) is None, 300)
ctl.sim._move_to = vero_muovi
x0_imp = (w.profile.bordi_toccati or {}).get("x1")
check("C10 finecorsa toccato a destra durante il giro: si ferma, dice il bordo e che ne ha preso nota, e il "
      "profilo ricorda il bordo vero (± 2 mm)", "Ho preso nota del bordo" in dl.giro.text() and "destro" in dl.giro.text()
      and x0_imp is not None and abs(float(x0_imp) - LIMITE) <= 2.0, (dl.giro.text()[:300], w.profile.bordi_toccati))
from freelasercut import profile as profile_mod  # noqa: E402

try:
    riletto = profile_mod.MachineProfile.load(w.profile.path()).bordi_toccati
except Exception as exc:  # noqa: BLE001
    riletto = repr(exc)
check("C11 …il bordo è salvato nel profilo su disco", isinstance(riletto, dict) and "x1" in riletto, riletto)
ctl.home()
spin(1.0)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 30)
giro_punti.clear()
AT.griglia = lambda box, *a, **k: (lambda r: (giro_punti.extend(r[0]), r)[1])(vera_griglia(box, *a, **k))
ctl.sim._move_to = muovi_corto  # il finecorsa è ancora lì: il giro nuovo non deve toccarlo
vero_imwrite = cv2.imwrite
scritture = []


def imwrite_rotto(nome, *a, **k):  # guasto: il disco non accetta le foto del giro
    if "autocal_testa_ultimo" in str(nome):
        scritture.append(nome)
        raise OSError("disco pieno")
    return vero_imwrite(nome, *a, **k)


cv2.imwrite = imwrite_rotto
dl.calibra_adesso()
until(lambda: getattr(dl, "_giro", None) is None, 300)
cv2.imwrite = vero_imwrite
ctl.sim._move_to = vero_muovi
AT.griglia = vera_griglia
check("C12 …rifatto il giro, la testa resta lontana da quel bordo e la calibrazione riesce",
      "Prima calibrazione fatta" in dl.giro.text() and giro_punti
      and max(x for x, _ in giro_punti) <= LIMITE - AT.MARGINE_BORDI + 1e-6, (dl.giro.text()[:200], max(x for x, _ in giro_punti)
                                                           if giro_punti else None))
check("C12b …anche se le foto del giro non si possono salvare (guasto messo apposta): il giro non se ne accorge",
      len(scritture) >= 1 and "Prima calibrazione fatta" in dl.giro.text(), (len(scritture), dl.giro.text()[:120]))
dl.close()
spin(1.0)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 40)

# ------------------------------------------------------------------ D: la macchina perde la posizione durante il giro
# B1 del 20/12: a ogni giro l'asse X perdeva 15 mm senza nessun allarme (testa trattenuta tutta a destra). La scheda
# continua a dire la posizione comandata, la testa vera è 15 mm più a sinistra
perso = {"mm": 0.0}
vero_to_bed = ctl.sim.to_bed
x_max_giro = max(x for x, _ in giro_punti)


def to_bed_che_perde(mx, my):
    x, y = vero_to_bed(mx, my)
    if x >= x_max_giro - 1.0:
        perso["mm"] = 15.0  # arrivata tutta a destra: da qui in poi la testa vera è indietro di 15 mm
    return x - perso["mm"], y


prima_del_guasto = open(camera_file(), "rb").read()
ctl.sim.to_bed = to_bed_che_perde
inviate.clear()
dp = w.calibra_piano_dialog()
dp.calibra_adesso()
until(lambda: getattr(dp, "_giro", None) is None, 300)
ctl.sim.to_bed = vero_to_bed
spin(1.0)
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 40)
check("D1 guasto: l'asse X perde 15 mm durante il giro, senza allarmi: niente calibrazione, la finestra dice che la "
      "macchina ha perso la posizione e di quanto (15 ± 6 mm)", "ha perso la posizione" in dp.giro.text()
      and "Prima calibrazione fatta" not in dp.giro.text()
      and any(str(n) + " mm" in dp.giro.text() for n in range(9, 22)), dp.giro.text()[:260])
check("D2 …la calibrazione di prima resta com'era nel file", open(camera_file(), "rb").read() == prima_del_guasto)
check("D3 …e la macchina rifà l'homing da sola, così il lavoro dopo non parte da una posizione sbagliata",
      any(l.strip() == "$H" for l in inviate) and ctl.homed, [l for l in inviate if l.startswith("$H")])
dp.close()
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
w.profile.bordi_toccati = {}
admin.set_unlocked(w.qs, False)
w._apply_admin()

# ------------------------------------------------------------------ N: camera spenta, lo dice all'avvio
w.camera.combo.setCurrentIndex(0)
spin(0.5)
fin.clear()
w._autocal_dlg = None
w._autocal_vista = getattr(w, "_autocal_ultima", (None, None))[0]
w._autocal_nota = ""
w.start_job()
spin(0.3)
check("N1 camera del piano spenta: la barra in basso dice che il lavoro non viene misurato e perché",
      w._autocal is None and "non viene misurato" in w._autocal_nota and "spenta" in w._autocal_nota, w._autocal_nota)
until(lambda: bool(fin), 120)
spin(ASPETTA)
check("N2 …il lavoro finisce bene e non si apre niente", fin and fin[-1][0] and w._autocal_dlg is None)

ctl.disconnect_port()
spin(0.3)
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
os._exit(0 if all(results) else 1)
