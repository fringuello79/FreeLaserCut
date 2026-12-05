# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Roberto C., Creality Falcon A1, rapporto FLC-20261130-2307-7A1E): coperchio aperto durante il
lavoro. Il Falcon scrive «ERROR:24.», «The machine is in an unsealed state.», «Please close the protective cover and
drawer…» e si mette in Hold, senza riavviarsi. Prima FreeLaserCut mostrava solo «In pausa» con il pulsante ancora su
«Pausa» (servivano due clic per riprendere) e nessuna spiegazione. Ora:
- un avviso «Coperchio o cassetto aperti…» con «Riprendi», una volta sola per apertura;
- il pulsante Pausa/Riprendi (Classica e Banco) segue la pausa decisa dalla macchina e la ripresa dal suo pulsante;
- «ERROR:24.» non conta come riga rifiutata: il lavoro continua e finisce;
- la pausa chiesta con il pulsante non viene annullata dal primo stato «Run» che arriva prima che la scheda la esegua.
Uso: python tests/test_v2310_coperchio_falcon.py [classica|banco]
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


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut import grbl as G  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.1):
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


FALCON = ("ERROR:24.\r\nThe machine is in an unsealed state.\r\nPlease close the protective cover and drawer, and then "
          "press the start button of the device to continue working.\r\n")

w = MainWindow()
w.show()
c, lp = w.ctl, w.laser
c.connect_port(SIM_PORT)
t_conn = time.time()
c.sim.speedup = 4
until(lambda: c.board_settings.get(130) is not None and c.last_status.get("state") in ("Idle", "Alarm"))
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle")
fin, errs, lids = [], [], []
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
c.job_error.connect(lambda *a: errs.append(a))
c.lid_paused.connect(lambda: lids.append(1))
job = ["G90 G21", "M5 S0"] + [f"G1 X{10 + (i % 2) * 60} Y{10 + i} F1500 S0" for i in range(24)] + ["M5 S0"]


def banner_text():
    return w.banner_text.text() if w.banner.isVisible() else ""


def bottoni():
    return [w.banner_buttons.itemAt(i).widget() for i in range(w.banner_buttons.count())]


c.stream_job(job)
until(lambda: c.last_status.get("state") == "Run", 10)
check("A0 lavoro partito sul simulatore", c.job_active and c.last_status.get("state") == "Run")
# il Falcon: le tre righe e la pausa della scheda
c.sim._emit(FALCON)
c.sim.write(b"!")
until(lambda: str(c.last_status.get("state", "")).startswith("Hold") and lids, 5)
spin(0.4)
check("A1 coperchio aperto: avviso che dice che cosa è successo e che cosa fare",
      "Coperchio o cassetto aperti" in banner_text() and "Riprendi" in banner_text(), banner_text())
check("A2 …una volta sola anche se la scheda lo ripete", len(lids) == 1)
c.sim._emit(FALCON)
spin(0.4)
check("A3 ripetuto mentre è ancora in pausa: niente avvisi in più", len(lids) == 1)
check("A4 il pulsante è già su «Riprendi» (un clic basta)", lp.b_pause.isChecked() and lp.b_pause.text() == "Riprendi",
      lp.b_pause.text())
if w.banco is not None:
    check("A5 Banco: anche il suo pulsante dice «Riprendi»", w.banco.cockpit.b_pause.text() == "Riprendi",
          w.banco.cockpit.b_pause.text())
check("A6 «ERROR:24.» non è una riga rifiutata: nessun errore del lavoro, lavoro ancora attivo",
      not errs and c.job_active, errs)
b = [x for x in bottoni() if x.text() == "Riprendi"]
check("A7 nell'avviso c'è «Riprendi»", len(b) == 1)
b[0].click()
until(lambda: c.last_status.get("state") == "Run", 5)
spin(0.3)
check("B1 «Riprendi» dell'avviso: la macchina riparte, pulsante di nuovo «Pausa», avviso chiuso",
      c.last_status.get("state") == "Run" and not lp.b_pause.isChecked() and lp.b_pause.text() == "Pausa"
      and not w.banner.isVisible(), (c.last_status.get("state"), lp.b_pause.text()))
# 0.23.12: il suggerimento «Fai l'homing» parte 2,5 s dopo il collegamento. Con un lavoro già partito compariva sopra
# il lavoro appena l'avviso del coperchio era chiuso (a seconda dei tempi: su GitHub B1 diventava rosso). Ora no.
until(lambda: time.time() - t_conn > 3.3, 6)
spin(0.1)
check("B1b a lavoro partito non compare il suggerimento «Fai l'homing»", c.job_active and not w.banner.isVisible(),
      w.banner_text.text())
# seconda apertura, ripresa con il pulsante della macchina
c.sim._emit(FALCON)
c.sim.write(b"!")
until(lambda: len(lids) == 2 and lp.b_pause.isChecked(), 5)
check("B2 riaperto dopo la ripresa: di nuovo l'avviso", len(lids) == 2 and "Coperchio" in banner_text())
c.sim.write(b"~")  # il pulsante di avvio sulla macchina
until(lambda: c.last_status.get("state") == "Run" and not lp.b_pause.isChecked(), 5)
check("B3 ripresa dal pulsante della macchina: il pulsante torna «Pausa» da solo",
      not lp.b_pause.isChecked() and lp.b_pause.text() == "Pausa", lp.b_pause.text())
# pausa chiesta dalla persona: non la annulla uno stato Run arrivato prima che la scheda la esegua
lp.b_pause.setChecked(True)
st = dict(c.last_status, state="Run")
c.status_changed.emit(st)
spin(0.05)
check("C1 pausa appena premuta: uno stato «Run» arrivato prima non la annulla", lp.b_pause.isChecked()
      and lp.b_pause.text() == "Riprendi")
until(lambda: str(c.last_status.get("state", "")).startswith("Hold"), 5)
check("C2 nessun avviso del coperchio per una pausa della persona", len(lids) == 2)
lp.b_pause.setChecked(False)
until(lambda: fin, 90)
check("D1 il lavoro finisce bene", fin and fin[-1][0], fin)

# ------------------------------------------------------------------ guasti voluti
vero = G._lid_text
G._lid_text = lambda line: False
lids.clear()
c.stream_job(job)
until(lambda: c.last_status.get("state") == "Run", 10)
c.sim._emit(FALCON)
c.sim.write(b"!")
spin(1.0)
check("E1 guasto voluto «testo del coperchio non riconosciuto»: A1 se ne accorgerebbe", not lids)
G._lid_text = vero
c.stop_job() if hasattr(c, "stop_job") else None
spin(0.5)
check("E2 il riconoscimento: le righe del Falcon sì, una riga qualsiasi no",
      G._lid_text("The machine is in an unsealed state.") and G._lid_text("Please close the protective cover")
      and not G._lid_text("ok") and not G._lid_text("[MSG:Pgm End]"))

until(lambda: c.last_status.get("state") in ("Idle", "Alarm") and not c.job_active, 10)
w.banner.hide()
w._interrupted = None  # il lavoro fermato qui sopra: il suo avviso è un altro
c.homed = False
w._after_connect()
check("F1 senza un lavoro il suggerimento dell'homing c'è (B1b non è un controllo vuoto)",
      banner_text().startswith("Fai l'homing"), banner_text())
w.banner.hide()
c._job_active = True
w._after_connect()
visto = banner_text()
c._job_active = False
check("F2 …con un lavoro attivo no", visto == "", visto)
w.banner.hide()

c.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
