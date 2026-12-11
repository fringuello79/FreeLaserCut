# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (funzione in prova): «Tara il materiale…», la finestra, con la macchina simulata.

La macchina simulata esegue davvero i lavori dei giri; la camera è finta: restituisce la tessera vista dall'alto con
le celle incise dai giri FINITI (risposta del materiale nota, tests/sintetica_taratura.py). Si controlla:
A. il comando c'è solo con le funzioni in prova; i quattro modi;
B. i casi che non partono, con il motivo: niente camera, PVC, livello in Linea, senza homing, tessera fuori;
C. due giri completi: le righe partite sono quelle del lavoro del giro, i segni della macchina simulata cadono nelle
   celle, il risultato è entro ±10 % del punto vero, Applica (con Annulla) e Salva;
D. Stop a metà giro: il giro non conta e lo si dice; la finestra non si chiude con un giro in corso.
Uso: python tests/test_v2311_taratura_ui.py [classica|banco]
"""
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


import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
DOMANDE = []
QMessageBox.question = staticmethod(lambda *a, **k: (DOMANDE.append(a[2] if len(a) > 2 else ""), QMessageBox.Yes)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
INFO = []
QMessageBox.information = staticmethod(lambda *a, **k: (INFO.append(a[2] if len(a) > 2 else ""), QMessageBox.Ok)[1])
QMessageBox.exec = lambda self: 0
QMessageBox.clickedButton = lambda self: next(b for b in self.buttons() if self.buttonRole(b) == QMessageBox.AcceptRole)

import sintetica_taratura as S  # noqa: E402

from freelasercut import admin  # noqa: E402
from freelasercut.core import materials as mats, taratura as T  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def until(fn, t=30.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


w = mw.MainWindow()
w.resize(1300, 850)
w.show()
until(lambda: False, 0.3)

# ------------------------------------------------------------------ A. comando in prova
print("A. Comando e modi")
admin.set_unlocked(w.qs, False)
w._apply_admin()
check("A1 senza le funzioni in prova il comando non si vede", not w.acts["taratura"].isVisible())
admin.set_unlocked(w.qs, True)
w._apply_admin()
check("A2 con le funzioni in prova «Tara il materiale…» c'è nel menu Laser", w.acts["taratura"].isVisible()
      and w.acts["taratura"] in w.laser_menu_actions())
dlg = w.taratura_dialog()
check("A3 una finestra sola", w.taratura_dialog() is dlg)
mt = dlg.a_occhio()
check("A4 «A occhio» apre il test materiale di sempre", mt is not None and mt is w._mt_dlg)
mt.close()
until(lambda: getattr(w, "_mt_dlg", None) is None, 3)
mt = dlg.con_telefono()
check("A5 «Con il telefono» apre il test con i riferimenti per la foto", mt is not None and mt.markers.isChecked())
mt.close()
until(lambda: getattr(w, "_mt_dlg", None) is None, 3)
dlg.mostra_colpo()
# 0.23.11 (Ale, 2/12 05:53, dal programma vero): progetto vuoto, elenco dei livelli vuoto senza spiegazione e
# «Mostra sul piano» che non faceva niente
dlg.aggiorna()
check("A6 progetto vuoto: l'elenco dice che non ci sono livelli, la riga di stato spiega che cosa fare, "
      "nessun pulsante finto", dlg.livello.count() == 0 and dlg.livello.placeholderText() != ""
      and ("nessuno strato" if UI == "banco" else "nessun livello") in dlg.stato.text() and "Riempimento" in dlg.cond_lbl.text()
      and not dlg.b_mostra.isEnabled() and not dlg.b_giro.isEnabled(), dlg.stato.text())
until(lambda: False, 0.3)
larg = [b.width() for b in dlg.modi]
check("A7 i quattro modi sono larghi uguali e la finestra resta stretta (le scritte vanno a capo)",
      max(larg) - min(larg) <= 2 and dlg.width() <= 640, (larg, dlg.width()))

# ------------------------------------------------------------------ camera finta
PPM = 4.0
MAT = S.Materiale(seme=3)


class FintoModello:
    """Camera calibrata finta: 4 pixel per mm del piano, tutta la zona vista."""

    frame_size = (1280, 720)
    created, rms_mm, max_mm, n_points, order = "2026-12-02 03:00", 0.2, 0.4, 25, 2

    def __init__(self, bed):
        self.bed, self.valid = bed, None

    def bed_to_img(self, pts):
        return np.asarray(pts, float) * PPM



cam = w.camera
vera_src, vero_model = cam.src, cam.model
INCISI = set()  # blocchi della tessera già incisi davvero dalla macchina simulata


def fotografa(zona, ppm):
    """La tessera vista dall'alto, con le celle dei giri finiti."""
    t = dlg.tessera
    H, W = int(round(zona[3] * ppm)), int(round(zona[2] * ppm))
    rng = np.random.default_rng(7)
    img = S.fondo((H, W), MAT, ppm, np.random.default_rng(11))
    for b in sorted(INCISI):
        img = S.incidi(img, MAT, t, zona, ppm, [c for c in t.blocco(b) if c.tipo in ("scala", "ripetuta")])
    return S.foto(img, rng)


class FintaSorgente:
    index = 0
    size = (1280, 720)

    def get(self, after=0.0, timeout=0.0):
        return None

    def frames(self, n=3, after=0.0):
        return []

    def close(self):
        pass


FINTA = (FintoModello((w.profile.bed_x, w.profile.bed_y)), FintaSorgente())


def accendi_camera():
    """La camera finta per la finestra della taratura (il pannello Camera resta com'è)."""
    dlg.camera = lambda: FINTA


# ------------------------------------------------------------------ B. casi che non partono
print("B. Casi esclusi")
a = RectShape(40, 30)
a.tf.translate(200, 200)
w.editor.add([a])
cs = w.editor.doc.layer(a.layer)
cs.mode, cs.speed, cs.power_max, cs.interval = "fill", 3000.0, 40.0, 0.1
# 0.23.12: la scala ha un tetto in energia. Il materiale finto di queste prove è definito in % di potenza (pieno al
# 52 %): con un laser da 5 W a 3000 mm/min il 100 % è 1 J/mm², dentro il limite del legno, e la scala torna 3,3–100 %.
# Sul B1 da 48 W del profilo il tetto sarebbe il 30 %: i limiti veri si provano in test_v2312_taratura_energia.py
w.set_material_watts(5.0)
cam.src = None
dlg.riempi_livelli()
dlg.aggiorna()
check("B1 senza camera del piano: non parte e rimanda al telefono", not dlg.b_giro.isEnabled()
      and "telefono" in dlg.stato.text(), dlg.stato.text())
job = dlg.mostra_sul_piano() if dlg.b_mostra.isEnabled() else None
check("B1b senza camera «Mostra sul piano» funziona lo stesso: tessera con le celle più piccole (4 mm) sul piano",
      job is not None and dlg.tessera is not None and dlg.tessera.h == 4.0 and w.canvas.has_preview(),
      (dlg.b_mostra.isEnabled(), dlg.tessera and dlg.tessera.h))
check("B1c il motivo del livello si legge una volta sola (non anche sotto l'elenco)",
      dlg.cond_lbl.text() != dlg.stato.text())
accendi_camera()
dlg.aggiorna()
check("B2 la tessera si propone in un posto libero, fuori dal disegno", dlg.proponi() and dlg.tessera is not None
      and not any(s.bounds().intersects(__import__("PySide6.QtCore", fromlist=["QRectF"]).QRectF(*dlg.tessera.rect))
                  for s in w.editor.doc.shapes))
dlg.nome.setText("PVC espanso")
dlg.aggiorna()
check("B3 PVC: non parte, con il motivo", not dlg.b_giro.isEnabled() and "PVC" in dlg.stato.text())
dlg.nome.setText("tiglio 3 mm")
cs.mode = "line"
w.editor.changed.emit()  # come quando la persona cambia il livello nel pannello, con la finestra aperta
until(lambda: "Linea" in dlg.livello.currentText(), 3)
check("B4 livello in Linea: lo dice, l'elenco lo mostra, non parte", not dlg.b_giro.isEnabled()
      and "Linea" in dlg.stato.text() and "Linea" in dlg.livello.currentText() and not dlg.b_mostra.isEnabled())
# 0.23.11 (Ale, 2/12 07:58): chi capita qui per caso deve sapere che cosa fare, con i nomi della sua interfaccia
DOVE = "Strati a sinistra" if UI == "banco" else "Impostazioni rapide"
check("B4b dice che serve Riempimento e dove si cambia, con i nomi dell'interfaccia in uso",
      "Riempimento" in dlg.cond_lbl.text() and DOVE in dlg.cond_lbl.text() and "Riempimento" in dlg.stato.text(),
      dlg.cond_lbl.text())
from PySide6.QtWidgets import QComboBox  # noqa: E402
from freelasercut.core.document import MODE_LABELS  # noqa: E402
seguita = False
if UI == "banco":  # si seguono le istruzioni come farebbe la persona: clic sullo strato, primo menu, «Riempimento»
    rail = w.banco.rail
    rail.open_index = None
    rail._toggle_open(cs.index)
    until(lambda: False, 0.3)
    menu = [c for c in rail.findChildren(QComboBox) if c.isVisible() and c.findData("fill") >= 0]
    if menu:
        menu[0].setCurrentIndex(menu[0].findData("fill"))
        menu[0].activated.emit(menu[0].currentIndex())
        seguita = True
else:  # pannello Livelli, livello selezionato, «Impostazioni rapide» → Modalità «Riempimento»
    seguita = w.layers.show_layer(cs.index) and w.layers.q_mode.findText(MODE_LABELS["fill"]) >= 0
    w.layers.q_mode.setCurrentIndex(w.layers.q_mode.findData("fill"))
until(lambda: w.editor.doc.layer(cs.index).mode == "fill" and "Riempimento" in dlg.livello.currentText(), 5)
check("B4c seguendo le istruzioni il livello passa in Riempimento e la finestra si aggiorna da sola",
      seguita and w.editor.doc.layer(cs.index).mode == "fill" and "Riempimento" in dlg.livello.currentText()
      and dlg.b_mostra.isEnabled(), (seguita, w.editor.doc.layer(cs.index).mode, dlg.livello.currentText()))
cs = w.editor.doc.layer(cs.index)
cs.mode = "fill"
dlg.aggiorna()
INFO.clear()
dlg.avvia_giro()
check("B5 macchina non collegata: lo dice e non parte", INFO and "Collega" in INFO[-1] and dlg.giro == 0, INFO[-1:])

c = w.ctl
c.connect_port(SIM_PORT)
c.sim.speedup = 400
until(lambda: c.board_settings.get(130) is not None)
INFO.clear()
dlg.avvia_giro()
check("B6 senza homing: lo dice e non parte", INFO and "homing" in INFO[-1] and dlg.giro == 0, INFO[-1:])
c.home()
until(lambda: c.homed_once and c.homed and c.last_status.get("state") == "Idle", 60)

# ------------------------------------------------------------------ C. due giri completi
print("C. Giri")
dlg.fotografa = fotografa
INVIATE = []
_vero_stream = c.stream_job
c.stream_job = lambda lines: (INVIATE.append(list(lines)), _vero_stream(lines))[1]


def segna(ok, _m):
    if ok:
        INCISI.add(dlg._aspetta if dlg._aspetta is not None else dlg.giro)


c.job_finished.connect(segna)
c.job_finished.disconnect(dlg._fine_lavoro)  # la finestra deve sentirlo DOPO la camera finta
c.job_finished.connect(dlg._fine_lavoro)
dlg.aggiorna()
marks0 = len(c.sim.burn_marks)
check("C0 tutto pronto: si può partire", dlg.b_giro.isEnabled(), dlg.stato.text())
dlg.avvia_giro()
check("C1 il giro 1 parte dopo la foto di prima", until(lambda: c.job_active or dlg.misure, 30), dlg.stato.text())
until(lambda: len(dlg.misure) == 1, 120)
check("C2 giro 1 letto: analisi e grafico", dlg.analisi is not None and dlg.grafico.an is dlg.analisi,
      dlg.stato.text())
t = dlg.tessera
segni = [c.sim.to_bed(*p) for p in c.sim.burn_marks[marks0:]]
celle = [x for x in t.blocco(0) if x.tipo in ("scala", "ripetuta")]
fuori = [p for p in segni if not any(x.x - 0.3 <= p[0] <= x.x + x.w + 0.3 and x.y - 0.3 <= p[1] <= x.y + x.h + 0.3
                                     for x in celle)]
check("C3 la macchina simulata ha inciso solo dentro le celle del giro 1", segni and not fuori,
      (len(segni), fuori[:3]))
zero = next(x for x in t.blocco(0) if x.tipo == "zero")
check("C4 la cella «zero» non è stata incisa", not any(zero.x <= p[0] <= zero.x + zero.w and zero.y <= p[1] <=
                                                       zero.y + zero.h for p in segni))
check("C5 righe partite: M4, velocità del livello, potenze delle celle", INVIATE and any(r.startswith("M4") for r in
      INVIATE[-1]) and any("F3000" in r for r in INVIATE[-1]))
check("C6 c'è un giro 2 (scala fine)", dlg.piano and dlg.b_giro.isEnabled() and "2" in dlg.b_giro.text(),
      (dlg.piano, dlg.b_giro.text()))
dlg.avvia_giro()
until(lambda: len(dlg.misure) == 2, 120)
an = dlg.analisi
vero = MAT.ginocchio_vero(0.5, 100)
err = abs(an.ginocchio / vero - 1) * 100 if an.ginocchio else 99
check(f"C7 dopo due giri: punto pieno entro ±10 % del vero ({err:.1f} %), fiducia alta", err <= 10
      and an.fiducia == "alta", (an.ginocchio, vero, an.fiducia, an.motivi))
check("C8 finita: niente terzo giro", not dlg.piano and not dlg.b_giro.isEnabled())
ris = T.risultato(an, dlg._cond())
check("C9 Applica: il livello prende la potenza trovata", dlg.applica() and abs(cs.power_max - ris.potenza) < 1e-9)
w.editor.undo()
check("C10 Annulla rimette la potenza di prima", abs(w.editor.doc.layer(a.layer).power_max - 40.0) < 1e-9)
v = dlg.salva()
check("C11 Salva: nell'archivio delle tarature e nella libreria dei materiali (con le condizioni nella nota)",
      v is not None and T.carica()[0]["uid"] == v["uid"]
      and any(m.name == "tiglio 3 mm" and "3000" in m.note.replace(".", "") for m in mats.load_user()),
      [m.note for m in mats.load_user()][:2])

# ------------------------------------------------------------------ D. Stop a metà giro, chiusura
print("D. Stop e chiusura")
dlg.close()
until(lambda: getattr(w, "_tar_dlg", None) is None, 3)
dlg = w.taratura_dialog()
dlg.mostra_colpo()
accendi_camera()
dlg.fotografa = fotografa
c.job_finished.disconnect(dlg._fine_lavoro)
c.job_finished.connect(dlg._fine_lavoro)
dlg.nome.setText("pioppo")
dlg.x0.setValue(30)
dlg.y0.setValue(260)
dlg.aggiorna()
c.sim.speedup = 3
dlg.avvia_giro()
until(lambda: c.job_active, 30)
INFO.clear()
dlg.close()
check("D1 con un giro in corso la finestra non si chiude e lo dice", dlg.isVisible() and INFO
      and "giro in corso" in INFO[-1])
c.stop_job()
until(lambda: not c.job_active, 30)
until(lambda: "fermato" in dlg.stato.text(), 10)
check("D2 Stop: il giro non conta, lo dice, e il prossimo usa il blocco dopo", "fermato" in dlg.stato.text()
      and dlg.giro == 1 and not dlg.misure, dlg.stato.text())
c.sim.speedup = 400
c.disconnect_port()
dlg.close()
admin.set_unlocked(w.qs, False)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
