# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16 (riesame dell'11/12): durante una pausa del lavoro (pausa prima del livello, M0) nessuna riga del lavoro
parte senza Riprendi.

Prima: un comando mandato in pausa («Z su» del pannello Movimenti, «Imposta origine», console, macro…) finiva in fondo
alla coda; per mandarlo partivano tutte le righe del livello dopo, con il laser, e il comando arrivava alla fine.
Ora: il comando passa davanti e parte subito; le righe del lavoro restano ferme; a Riprendi, se la testa è stata
spostata in X o Y, prima torna dov'era (laser spento) e il movimento in vigore del lavoro torna quello di prima; la Z
resta dove l'ha messa la persona. Guasti voluti: l'invio e la coda di prima.
Uso: python tests/test_v2316_pausa_ferma.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ.pop("FLC_SIM_NEGATIVE", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))
from freelasercut import grbl  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def until(f, t=10.0):
    e = time.time() + t
    while time.time() < e and not f():
        spin(0.02)
    return f()


w = MainWindow()
ctl = w.ctl
w._user_pause = lambda msg: None  # la finestra della pausa non serve qui
ctl.connect_port(SIM_PORT)
until(lambda: ctl.board_settings.get(130) is not None)
ctl.sim.speedup = 20
ctl.home()
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 15)
spin(0.3)
sent = []
_raw = ctl._write_raw


def wr(b):
    if len(b) > 1:
        sent.append(b.decode(errors="replace").strip())
    return _raw(b)


ctl._write_raw = wr
# il livello dopo la pausa non riscrive la Y (come il G-code di FreeLaserCut quando non cambia)
JOB = ["G90 G21", "M4 S0", "G0 X10 Y10", "G1 X20 S300 F3000", "M5 S0", "M0", "M4 S0", "G0 X30",
       "G1 X40 S300", "M5 S0"]
SECOND = ("G0 X30", "G1 X40 S300")  # righe che ci sono solo dopo la pausa


def mpos():
    m = ctl.last_status.get("MPos") or (0, 0, 0)
    return tuple(round(float(v), 2) for v in m[:3])


def settle():
    end = time.time() + 20
    last, since = None, time.time()
    while time.time() < end:
        spin(0.05)
        p = mpos()
        if p != last:
            last, since = p, time.time()
        if not ctl.busy and ctl.last_status.get("state") == "Idle" and time.time() - since > 0.4:
            return True
    return False


def start():
    settle()
    sent.clear()
    fin = []
    ctl.job_finished.connect(lambda ok, msg: fin.append(ok))
    ctl.stream_job(JOB)
    paused = until(lambda: ctl.user_paused, 10)
    spin(0.4)
    return paused, fin


def job_lines_after(n0):
    return [l for l in sent[n0:] if l in SECOND]


# ---- 1 Z su durante la pausa
paused, fin = start()
check("1 il lavoro si ferma alla pausa prima del livello", paused and ctl.job_active)
z0 = mpos()[2]
n0 = len(sent)
w.move.b_zup.click()
spin(1.2)
check("2 «Z su» in pausa: la Z si muove subito", mpos()[2] > z0 + 0.5, (z0, mpos()))
check("3 …e nessuna riga del livello dopo parte senza Riprendi; la pausa resta", not job_lines_after(n0)
      and ctl.user_paused and ctl.job_active, sent[n0:])
# ---- 4 console durante la pausa
n0 = len(sent)
ctl.send_line("G91 G0 X5 Y7")
ctl.send_line("G90")
spin(1.0)
check("4 un comando scritto nella console parte subito, le righe del lavoro no",
      "G91 G0 X5 Y7" in sent[n0:] and not job_lines_after(n0) and ctl.user_paused, sent[n0:])
moved = mpos()
# ---- 5 Riprendi: la testa torna in X e Y, la Z resta, il lavoro finisce come senza spostamento
n0 = len(sent)
zp = mpos()[2]
ctl.resume_user_pause()
until(lambda: fin, 20)
settle()
after = sent[n0:]
back = [l for l in after if l.startswith("G53 G0")]
check("5 Riprendi: prima laser spento e ritorno in X/Y al punto della pausa, poi le righe del lavoro",
      after[:2] == ["M5 S0", back[0] if back else "?"] and back and "X20.000 Y10.000" in back[0]
      and after.index("M4 S0") > after.index(back[0]), after[:6])
i_b = after.index(back[0]) if back else 0
check("6 …subito dopo il ritorno torna lo stato del laser di prima, nell'ordine che non accende a testa ferma: G0, "
      "modo a S0, G1 con la sua velocità (era in M5 S0 dopo un tratto inciso)",
      back and after[i_b + 1:i_b + 4] == ["G0", "M5 S0", "G1 F3000"], after[:9])
check("7 fine del lavoro dove deve essere (X40 Y10: la Y non è riscritta) e la Z dove l'ha messa la persona",
      fin == [True] and mpos()[:2] == (40.0, 10.0) and abs(mpos()[2] - zp) < 0.01, (fin, mpos(), zp))
# ---- 8 pausa senza toccare niente: nessuna riga in più
paused, fin = start()
n0 = len(sent)
ctl.resume_user_pause()
until(lambda: fin, 20)
check("8 pausa senza spostamenti: alla ripresa nessuna riga in più", paused and not any(
      l.startswith("G53") for l in sent[n0:]) and sent[n0:n0 + 1] == ["M4 S0"], sent[n0:n0 + 3])
# ---- 9 Stop in pausa
paused, fin = start()
ctl.stop_job()
until(lambda: fin, 10)
spin(0.5)
check("9 Stop in pausa: il lavoro è annullato, nessuna riga del livello dopo", fin == [False]
      and not job_lines_after(0) and not ctl.user_paused, sent)
if ctl.last_status.get("state") == "Alarm":
    ctl.send_line("$X")
    until(lambda: ctl.last_status.get("state") == "Idle", 5)

# ---- 10 (riesame 2, punto 6) una domanda alla scheda in pausa non rende «toccata» la pausa; un comando sì
paused, fin = start()
ctl.send_line("$$", tag="settings")
spin(0.5)
t_query = ctl._pause_touched
ctl.send_line("G4 P0")
spin(0.3)
check("10 in pausa: una domanda alla scheda ($$) non conta come comando, un comando sì", not t_query
      and ctl._pause_touched, (t_query, ctl._pause_touched))
# ---- 11 (riesame 2, punto 3) una riga della ripresa rifiutata ferma il lavoro in pausa
errs = []
ctl.job_error.disconnect(w._job_error)  # la finestra dell'errore è bloccante: qui basta sapere che arriva
ctl.error_raised.disconnect()
ctl.job_error.connect(lambda i, line, code, text: errs.append(line))
ctl.send_line("G91 G0 X3")
ctl.send_line("G90")
spin(1.0)
vero_proc = ctl.sim._process


def rifiuta(line, gen):
    if line.strip().startswith("G53 G0"):
        raise ValueError("riga rifiutata apposta")
    return vero_proc(line, gen)


ctl.sim._process = rifiuta
n0 = len(sent)
ctl.resume_user_pause()
spin(1.5)
ctl.sim._process = vero_proc
check("11 la riga di ritorno rifiutata dalla scheda: il lavoro si ferma in pausa e lo dice (riga della pausa)",
      errs and "pausa" in errs[-1] and ctl.user_paused and not fin, (errs, ctl.user_paused, fin))
ctl.stop_job()
until(lambda: fin, 10)
if ctl.last_status.get("state") == "Alarm":
    ctl.send_line("$X")
    until(lambda: ctl.last_status.get("state") == "Idle", 5)
# ---- 12 (riesame 2, punto 5) testa mandata da parte: il ritorno si fa sempre, anche con la posizione non aggiornata
from freelasercut.raffreddamento import LaserState  # noqa: E402

vero_pos = ctl.head_mpos
ctl.head_mpos = lambda: (20.0, 10.0)  # la posizione letta è ancora quella di prima
ctl._job_state = LaserState()
ctl._pause_pos, ctl._pause_parked = (20.0, 10.0), True
lines_p = ctl._resume_lines()
ctl._pause_parked = False
lines_n = ctl._resume_lines()
ctl.head_mpos = vero_pos
check("12 testa andata da parte e «Riprendi» subito (posizione non ancora aggiornata): il ritorno c'è lo stesso; "
      "senza parcheggio e senza spostamento, niente righe", lines_p and any(x.startswith("G53 G0 X20.000 Y10.000")
                                                                            for x in lines_p) and lines_n == [],
      (lines_p, lines_n))

# ---- guasti voluti: invio e coda di prima
vero_send, vero_pump = grbl.GrblController.send_line, grbl.GrblController._pump
src = open(grbl.__file__, encoding="utf-8").read()
paused, fin = start()
orig_insert_guard = grbl.JOB_TAGS
grbl.JOB_TAGS = ()  # senza distinguere le righe del lavoro: il comando va in fondo e _pump le manda
n0 = len(sent)
ctl.send_line("G91 G0 Z1")
ctl.send_line("G90")
spin(1.2)
rotto = bool(job_lines_after(n0))
grbl.JOB_TAGS = orig_insert_guard
check("X1 guasto voluto (coda e invio di prima): le righe del lavoro ripartono da sole — 3 lo coglie", rotto,
      sent[n0:])
ctl.stop_job()
until(lambda: fin, 10)
if ctl.last_status.get("state") == "Alarm":
    ctl.send_line("$X")
    until(lambda: ctl.last_status.get("state") == "Idle", 5)
paused, fin = start()
vero_ret = ctl._resume_lines
ctl._resume_lines = lambda: []
ctl.send_line("G91 G0 Y7")
ctl.send_line("G90")
spin(1.0)
ctl.resume_user_pause()
until(lambda: fin, 20)
settle()
check("X2 guasto voluto (niente ritorno): il lavoro finisce spostato — 7 lo coglie", mpos()[:2] == (40.0, 17.0),
      mpos())
ctl._resume_lines = vero_ret
ctl.disconnect_port()
print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
