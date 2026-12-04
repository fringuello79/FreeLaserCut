# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 (rapporto 87C5, Creality Falcon A1: «appena inciso un quadrato di prova… mi rimane questa
sovrapposizione arancione che non mi libera quello che ho inciso»).

A lavoro finito bene l'anteprima e la scia arancioni restavano sul piano finché non si toccava il disegno: con la foto
della camera sotto coprivano proprio l'incisione appena fatta. Ora a lavoro FINITO BENE il piano si libera da solo.
Casi:
- A lavoro vero sul simulatore: durante il lavoro anteprima e scia si vedono, alla fine spariscono (anche il
  cartellino, le strade delle zone e il rombo della partenza); il lavoro preparato resta; con Avvia si rivedono;
- B Stop a metà: restano (mostrano fin dove è arrivato);
- C lavoro interrotto (connessione chiusa): restano;
- D sola Verifica: l'anteprima resta (si sta per avviare);
- E anteprima a immagine dei lavori grandi (foto): sparisce anche quella;
- F lavoro di un altro piano finito mentre se ne guarda un altro: piano libero, niente resta nascosto;
- G la scelta «Scia dell'incisione sul piano» non cambia;
- X guasti voluti.
Uso: python tests/test_v2312_fine_lavoro.py [classica|banco]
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


from PySide6.QtWidgets import QApplication, QGraphicsPixmapItem, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: (setattr(self, "_auto", self.buttons()[0] if self.buttons() else None), 0)[1]
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

main_window.apply_look(app)
main_window.CheckResultDialog.exec = lambda self: 0  # l'esito della verifica: la finestra non aspetta nessuno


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
cv, ed, ctl = w.canvas, w.editor, w.ctl


def libero():
    """Sul piano non resta niente del lavoro: né anteprima, né scia, né cartellino, né strade, né rombo."""
    return (len(cv._preview_items) == 0 and cv._trail_path.isEmpty() and cv._trail_item.path().isEmpty()
            and cv.preview_note == "" and cv.zone_path == [] and not cv._anchor.isVisible())


def stato():
    return (len(cv._preview_items), cv._trail_path.elementCount(), cv.preview_note, len(cv.zone_path),
            cv._anchor.isVisible())


w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
check("0a connessione al simulatore", until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8))
ctl.sim.speedup = 20
ctl.home()
check("0b homing", until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20))

a = RectShape(40, 30)
a.x, a.y = 60, 60
ed.add([a])
spin(0.2)
w.laser.verify_first.setChecked(False)
ctl.sim.speedup = 3  # abbastanza lento da vedere la scia (i punti arrivano con gli stati della scheda)
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))

# ------------------------------------------------------------------ A: lavoro vero finito bene
visti = {"anteprima": False, "scia": False, "job": False}


def guarda():
    if ctl.job_active:
        visti["job"] = True
        visti["anteprima"] |= bool(cv._preview_items) and all(it.isVisible() for it in cv._preview_items)
        visti["scia"] |= not cv._trail_path.isEmpty()
    return bool(fin)


w.start_job()
until(guarda, 90)
spin(0.3)
check("A1 il lavoro finisce bene", fin and fin[-1][0], fin)
check("A2 durante il lavoro anteprima e scia si vedevano", visti["job"] and visti["anteprima"] and visti["scia"], visti)
check("A3 a lavoro finito il piano è libero (il rapporto 87C5)", libero(), stato())
check("A4 il lavoro preparato resta (non va rifatto) e la forma è al suo posto", w.job is not None
      and len(ed.doc.shapes) == 1 and len(cv.items_by_id) == 1)
check("A5 Avvia è di nuovo acceso", w.laser.b_start.isEnabled() and not w.laser.b_stop.isEnabled())
w.build_job()
spin(0.1)
check("A6 preparando di nuovo il lavoro l'anteprima torna", len(cv._preview_items) > 0)
fin.clear()
visti.update(anteprima=False, scia=False, job=False)
w.start_job()
until(guarda, 90)
spin(0.3)
check("A7 secondo lavoro di fila: durante si vedono, alla fine il piano è di nuovo libero",
      fin and fin[-1][0] and visti["anteprima"] and visti["scia"] and libero(), (fin, visti, stato()))

# con la partenza dalla testa: cartellino «qui verrà inciso» e rombo della partenza
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("current"))
spin(0.1)
w.build_job()
spin(0.1)
check("A8 partenza dalla testa: cartellino e rombo prima del lavoro", cv.preview_note != "" and cv._anchor.isVisible(),
      stato())
fin.clear()
w.start_job()
until(lambda: bool(fin), 90)
spin(0.3)
check("A9 …e a lavoro finito spariscono anche loro", fin and fin[-1][0] and libero(), (fin, stato()))
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
spin(0.1)

# ------------------------------------------------------------------ B: Stop a metà
ctl.sim.speedup = 2
fin.clear()
w.start_job()
until(lambda: ctl.job_active and not cv._trail_path.isEmpty(), 30)
n_prima = len(cv._preview_items)
w.stop_job() if hasattr(w, "stop_job") else ctl.stop_job()
until(lambda: bool(fin), 20)
spin(0.3)
check("B1 Stop a metà: il lavoro risulta non finito", fin and not fin[-1][0], fin)
check("B2 dopo lo Stop anteprima e scia restano (fin dove è arrivato)", n_prima > 0
      and len(cv._preview_items) == n_prima and not cv._trail_path.isEmpty(), stato())
until(lambda: ctl.last_status.get("state") == "Idle" and not ctl.job_active, 20)
ctl.sim.speedup = 20
if not ctl.homed:
    ctl.home()
    until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20)

# ------------------------------------------------------------------ C: lavoro interrotto
ctl.sim.speedup = 20
w.build_job()
spin(0.1)
n = len(cv._preview_items)
w._job_finished(False, "Connessione chiusa durante il lavoro")
spin(0.1)
check("C1 lavoro interrotto: l'anteprima resta", n > 0 and len(cv._preview_items) == n, stato())

# ------------------------------------------------------------------ D: sola Verifica
w.build_job()
spin(0.1)
n = len(cv._preview_items)
esiti = []
ctl.check_finished.connect(esiti.append)
fin.clear()
w.verify_job()
until(lambda: bool(esiti), 60)
spin(0.3)
check("D1 dopo la sola Verifica l'anteprima resta (si sta per avviare)", esiti and n > 0
      and len(cv._preview_items) == n and not fin, (esiti, stato(), fin))

# ------------------------------------------------------------------ E: anteprima a immagine (lavori grandi)
pv = w.job_preview
vero_big = gcode_preview.BIG
gcode_preview.BIG = 1
cv.set_preview(pv, w.job_preview_off, "")
gcode_preview.BIG = vero_big
check("E1 anteprima a immagine sul piano", len(cv._preview_items) == 1
      and isinstance(cv._preview_items[0], QGraphicsPixmapItem))
w._job_finished(True, "Lavoro completato")
spin(0.1)
check("E2 a lavoro finito sparisce anche l'anteprima a immagine", libero(), stato())
vis = [it for it in cv.scene().items() if it.isVisible() and it.zValue() >= 800
       and (isinstance(it, QGraphicsPixmapItem) or (hasattr(it, "path") and not it.path().isEmpty()))]
check("E3 nella scena non resta nessun oggetto del lavoro sopra il disegno", not vis, len(vis))

# ------------------------------------------------------------------ F: un altro piano
if hasattr(ed, "add_plate"):
    uid_a = ed.doc.plate.uid
    w.build_job()
    cv._trail_path.moveTo(1, 1)
    cv._trail_path.lineTo(2, 2)
    w._job_plate = uid_a
    ed.add_plate()
    spin(0.2)
    w._job_finished(True, "Lavoro completato")
    spin(0.1)
    check("F1 lavoro del piano A finito guardando il piano B: piano libero e niente nascosto", libero()
          and cv.job_overlay_shown(), stato())
    ed.set_plate(ed.doc.plate_index(uid_a))
    spin(0.2)
    check("F2 tornando sul piano A non ricompare niente", libero(), stato())
else:
    check("F1 piani di lavoro presenti", False, "manca Editor.add_plate")

# ------------------------------------------------------------------ G: la scelta della scia non cambia
act = w.acts["show_trail"]
check("G1 «Scia dell'incisione sul piano» resta accesa", act.isChecked() and cv.show_trail)

# ------------------------------------------------------------------ X: guasti voluti
w.build_job()
spin(0.1)
vera_cp, vera_ct = cv.clear_preview, cv.clear_trail
cv.clear_preview = lambda: None
w._job_finished(True, "Lavoro completato")
check("X1 guasto voluto «l'anteprima non si toglie»: A3 se ne accorgerebbe", not libero())
cv.clear_preview = vera_cp
cv.clear_preview()
cv._trail_path.moveTo(1, 1)
cv._trail_path.lineTo(2, 2)
cv.clear_trail = lambda: None
w._job_finished(True, "Lavoro completato")
check("X2 guasto voluto «la scia non si toglie»: A3 se ne accorgerebbe", not libero())
cv.clear_trail = vera_ct
cv.clear_trail()
w.build_job()
spin(0.1)
vera_jf = main_window.MainWindow._job_finished
w._job_finished(False, "fermato")
check("X3 guasto voluto al contrario (si toglie anche dopo uno Stop): B2 e C1 se ne accorgerebbero",
      len(cv._preview_items) > 0)
src = open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read()
corpo = src[src.index("    def _job_finished("):src.index("\n    # ----", src.index("    def _job_finished("))]
ramo_ok = corpo[corpo.index("        if ok:"):corpo.index("        elif ")]
check("X4 nel codice: si libera il piano solo nel ramo del lavoro finito bene",
      "clear_preview()" in ramo_ok and "clear_trail()" in ramo_ok and corpo.count("clear_preview()") == 1)

ctl.disconnect_port()
spin(0.3)
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
