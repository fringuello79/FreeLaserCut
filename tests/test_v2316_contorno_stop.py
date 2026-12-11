# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16 (Stefano Modena, Falcon): il Contorno si deve poter fermare quando si vuole.

Il Contorno non è un «lavoro»: prima lo Stop del pannello Laser restava grigio mentre la testa girava (funzionavano solo
lo Stop in alto e Maiusc+Esc), e nel Banco lo Stop sta nella cabina, che si apre solo con un lavoro.
Ora:
- Classica: Stop attivo quando la scheda dice che la testa si muove o è ferma a metà (Jog, Run, Home, Hold, Door);
  Avvia, Contorno, Verifica ed Esegui grigi finché si muove; Puntino e Lucciola restano usabili;
- Banco: «Contorno» diventa «Ferma» mentre la testa gira fuori da un lavoro e fa lo stesso Stop.
Stop = lo stesso di sempre (`stop_job`: pausa immediata e reset, laser spento, righe in coda tolte).
Con guasti messi apposta: senza la correzione le prove principali devono fallire.
"""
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
os.environ.pop("FLC_SIM_NEGATIVE", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import panels_machine  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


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


w = MainWindow()
ctl = w.ctl
lp = w.laser
ctl.connect_port(SIM_PORT)
until(lambda: ctl.board_settings.get(130) is not None)
ctl.sim.speedup = 20
ctl.sim.reset_alarm = True  # come GRBL: reset con la testa in movimento = allarme 3 (riesame dell'11/12)
ctl.home()
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 15)
spin(0.3)
r = RectShape(300, 250)
r.apply(QTransform.fromTranslate(20, 20))
w.editor.add([r])
lp.fire_pct.setValue(1.0)


def state():
    return panels_machine.board_state(ctl)


def mpos():
    m = ctl.last_status.get("MPos") or (0, 0, 0)
    return (round(m[0], 2), round(m[1], 2))


def settle(t=30.0):
    """Ferma davvero: nessuna riga in coda, stato Idle e stessa posizione per 0,4 s."""
    end = time.time() + t
    last, since = None, time.time()
    while time.time() < end:
        spin(0.05)
        p = mpos()
        if p != last:
            last, since = p, time.time()
        if not ctl.busy and state() == "Idle" and time.time() - since > 0.4:
            return True
    return False


def unlock_if_alarm():
    if state() == "Alarm":
        ctl.send_line("$X")
        until(lambda: state() == "Idle", 5)


def go_slow():
    ctl.sim.speedup = 1.0  # il giro dura qualche secondo: c'è tempo di guardare e di fermarlo


def go_fast():
    ctl.sim.speedup = 20


def flow():
    return getattr(getattr(w, "banco", None), "flow", None)


def classica_moving():
    return lp.b_stop.isEnabled() and not lp.b_start.isEnabled() and not lp.b_frame.isEnabled() \
        and not lp.b_verify.isEnabled() and lp.b_fire.isEnabled()


def classica_idle():
    return not lp.b_stop.isEnabled() and lp.b_start.isEnabled() and lp.b_frame.isEnabled() and lp.b_fire.isEnabled()


def frame_and_stop(kind, label):
    """Contorno lento; a metà Stop (dal pannello nella Classica, da «Ferma» nel Banco). -> esito."""
    settle()
    go_slow()
    start = mpos()
    w.frame_job(kind)
    moving = until(lambda: state() in ("Jog", "Run"), 5)
    spin(0.4)  # un pezzo di giro
    ui_ok = classica_moving() if UI == "classica" else (flow() is not None and flow().b_frame.text().endswith("Ferma"))
    p_mid = mpos()
    if UI == "classica":
        lp.b_stop.click()
    else:
        flow().b_frame.click()
    until(lambda: state() not in ("Jog", "Run"), 5)
    spin(0.6)
    p1 = mpos()
    spin(1.0)
    p2 = mpos()
    stopped = p1 == p2 and not ctl.busy and not ctl.sim.laser
    alarm = state() == "Alarm"
    go_fast()
    unlock_if_alarm()
    settle()
    back = classica_idle() if UI == "classica" else flow().b_frame.text() == "Contorno"
    return dict(moving=moving, ui=ui_ok, moved=p_mid != start, stopped=stopped, back=back, alarm=alarm,
                p=(start, p_mid, p1, p2))


# ---- 1 fermo e collegato
settle()
if UI == "classica":
    check("1 da fermo: Stop grigio, Avvia/Contorno/Puntino attivi", classica_idle())
else:
    check("1 da fermo: il Banco mostra «Contorno»", flow() is not None and flow().b_frame.text() == "Contorno")

# ---- 2/3 contorno a laser spento (jog): Stop attivo e lo ferma davvero
res = frame_and_stop("box", "spento")
check("2 contorno a laser spento: la testa si muove e lo Stop è raggiungibile", res["moving"] and res["moved"] and res["ui"], res)
check("3 …Stop a metà: la testa si ferma, niente righe rimaste, laser spento, e NESSUN allarme (arresto del jog)",
      res["stopped"] and not res["alarm"], res)
check("4 …poi i tasti tornano come prima", res["back"], res)

# ---- 5 contorno con il filo di laser (G1 con M3)
res = frame_and_stop("box_laser", "laser")
check("5 contorno con il laser: Stop raggiungibile e lo ferma con il laser spento (qui GRBL chiede lo sblocco)",
      res["moving"] and res["ui"] and res["stopped"], res)
check("6 …poi i tasti tornano come prima", res["back"], res)

# ---- 7 contorno lasciato finire
settle()
go_slow()
ctl.sim.speedup = 6
w.frame_job("box")
until(lambda: state() in ("Jog", "Run"), 5)
check("7 contorno che finisce da solo: alla fine Stop di nuovo grigio / «Contorno»",
      settle(60) and (classica_idle() if UI == "classica" else flow().b_frame.text() == "Contorno"))
go_fast()

# ---- 8 stati simulati (solo la logica dei tasti)
def fake(st):
    """Stato finto: i collegamenti del segnale sono diretti, i tasti cambiano subito (senza aspettare: lo stato
    vero del simulatore arriverebbe a sovrascriverlo)."""
    ctl.last_status = dict(ctl.last_status, state=st)
    ctl.status_changed.emit(dict(ctl.last_status))


settle()
cases = {"Hold:0": (True, True), "Door:1": (True, True), "Home": (True, False), "Jog": (True, False),
         "Run": (True, False), "Alarm": (False, True), "Idle": (False, True), "Check": (False, True)}
bad = []
for st, (stop_on, start_on) in cases.items():
    fake(st)
    if UI == "classica":
        got = (lp.b_stop.isEnabled(), lp.b_start.isEnabled())
    else:
        got = (flow().b_frame.text().endswith("Ferma"), flow().b_frame.text() == "Contorno")
    if UI == "classica":
        want = (stop_on, start_on)
    else:  # Banco: un pulsante solo, e con il coperchio aperto a macchina ferma resta «Contorno»
        b_stop = stop_on and not st.startswith("Door")
        want = (b_stop, not b_stop)
    if got != want:
        bad.append((st, got))
check("8 stati della scheda (Hold:0, Door:1, Home, Jog, Run, Alarm, Idle, Check): Stop e Avvia giusti", not bad, bad)
settle()

# ---- 8b (riesame 2, punto 1) l'arresto dolce solo se in coda c'è soltanto il contorno e la scheda fa un jog
from freelasercut.grbl import _Cmd  # noqa: E402


def decide(state, extra):
    """-> True se _stop_frame userebbe l'arresto dolce (le righe finte non vengono mandate)."""
    with ctl._lock:
        saved = list(ctl._pending)
        ctl._pending.clear()
        ctl._pending.append(_Cmd("$J=G53 G21 X10 Y10 F3000", "frame"))
        if extra:
            ctl._pending.append(_Cmd("G91 G0 Y3", None))
    ctl._frame_kind = "jog"
    old = dict(ctl.last_status)
    ctl.last_status = dict(old, state=state)
    vero_rt = ctl.realtime
    ctl.realtime = lambda b: None
    try:
        r = ctl._stop_frame()
    finally:
        ctl.realtime = vero_rt
        ctl.last_status = old
        with ctl._lock:
            ctl._pending.clear()
            ctl._pending.extend(saved)
        ctl._frame_kind = None
    return r


settle()
d_ok, d_extra, d_run = decide("Jog", False), decide("Jog", True), decide("Run", False)
check("8b Stop del contorno: arresto dolce solo con il solo contorno in coda e la scheda in jog; con un comando della "
      "console in coda, o con un movimento che non è un jog, lo Stop di sempre", d_ok and not d_extra and not d_run,
      (d_ok, d_extra, d_run))

# ---- 9 jog con le frecce: Puntino e Lucciola restano usabili (si devono poter spegnere)
if UI == "classica":
    go_slow()
    ctl.jog(dx=80 if mpos()[0] < 150 else -80, dy=0)  # verso il centro: mai contro il bordo
    seen = until(lambda: state() == "Jog", 5)
    spin(0.15)  # lo stato si legge dal filo della porta; il segnale al pannello arriva un attimo dopo
    info = (seen, state(), mpos(), lp.b_fire.isEnabled(), lp.b_glow.isEnabled(), lp.b_start.isEnabled(),
            lp.b_stop.isEnabled())
    check("9 jog: Puntino e Lucciola attivi, Avvia grigio, Stop attivo",
          seen and lp.b_fire.isEnabled() and lp.b_glow.isEnabled() and not lp.b_start.isEnabled()
          and lp.b_stop.isEnabled(), info)
    ctl.jog_cancel()
    go_fast()
    settle()

# ---- 10 un lavoro vero: come prima
settle()
job = w.build_job(show=False)
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append(ok))
w._run(job.lines)
until(lambda: ctl.job_active, 5)
spin(0.2)
if UI == "classica":
    check("10 durante un lavoro: Stop e Pausa attivi, Avvia grigio", lp.b_stop.isEnabled() and lp.b_pause.isEnabled()
          and not lp.b_start.isEnabled())
else:
    check("10 durante un lavoro: nel Banco resta «Contorno» (lo Stop è quello della cabina)",
          flow().b_frame.text() == "Contorno" and w.banco.cockpit.b_stop.isEnabled())
ctl.stop_job()
until(lambda: fin, 10)
unlock_if_alarm()
settle()

# ---- 11 scollegato: tutto grigio
ctl.disconnect_port()
until(lambda: not ctl.connected, 5)
spin(0.2)
if UI == "classica":
    check("11 scollegato: Stop e Avvia grigi", not lp.b_stop.isEnabled() and not lp.b_start.isEnabled())
else:
    check("11 scollegato: il Banco mostra «Contorno»", flow().b_frame.text() == "Contorno")

# ---- guasti messi apposta: la logica vecchia deve far fallire le prove 2 e 8
ok_now = all(results)
fails = []
old_update = panels_machine.LaserPanel.update_running


def update_vecchio(self):
    busy = self.ctl.job_active or self.ctl.checking
    ok = self.ctl.connected
    self._moto = None
    self.b_pause.setEnabled(ok and self.ctl.job_active)
    self.b_stop.setEnabled(ok and busy)
    for b in (self.b_start, self.b_frame, self.b_frame_more, self.b_verify, self.b_run, self.b_fire, self.b_glow):
        b.setEnabled(ok and not busy)


ctl.connect_port(SIM_PORT)
until(lambda: ctl.connected and ctl.last_status.get("state") in ("Idle", "Alarm"), 10)
unlock_if_alarm()
settle()
if UI == "classica":
    # K1: lo Stop segue solo il «lavoro» (com'era): con «Jog» deve restare grigio -> la prova lo vede
    panels_machine.LaserPanel.update_running = update_vecchio
    fake("Jog")
    lp.update_running()
    fails.append(("K1 Stop come prima", lp.b_stop.isEnabled()))
    panels_machine.LaserPanel.update_running = old_update
    fake("Idle")
    # K2: Puntino spento anche con la testa in movimento -> la prova 9 lo vede
    orig = panels_machine.LaserPanel.update_running

    def k2(self):
        orig(self)
        if self._board_state() in panels_machine.MOVING:
            self.b_fire.setEnabled(False)

    panels_machine.LaserPanel.update_running = k2
    fake("Jog")
    lp.update_running()
    fails.append(("K2 Puntino grigio in movimento", lp.b_fire.isEnabled()))
    panels_machine.LaserPanel.update_running = orig
    fake("Idle")
    # K3: il pannello non si aggiorna con lo stato della scheda -> lo Stop resta grigio
    ctl.status_changed.disconnect(lp._status)
    ctl.last_status = dict(ctl.last_status, state="Jog")
    lp._moto = (False, False)
    lp.b_stop.setEnabled(False)
    ctl.status_changed.emit(dict(ctl.last_status))
    spin(0.05)
    fails.append(("K3 nessun aggiornamento dallo stato", lp.b_stop.isEnabled()))
    ctl.status_changed.connect(lp._status)
    fake("Idle")
else:
    fl = flow()
    # K1: «Ferma» che rilancia il contorno invece di fermare
    calls = []
    orig_stop = ctl.stop_job
    ctl.stop_job = lambda: calls.append("stop")
    orig_frame = w.frame_job
    w.frame_job = lambda kind="box", **k: calls.append("frame")
    fake("Jog")
    fl._frame_or_stop()
    fake("Idle")
    fl._frame_or_stop()
    ctl.stop_job, w.frame_job = orig_stop, orig_frame
    fails.append(("K1 il clic su «Ferma» chiama lo Stop, su «Contorno» il contorno", calls != ["stop", "frame"]))
    # K2: dentro un lavoro «Contorno» non deve diventare «Ferma» (lo Stop è nella cabina)
    ctl._job_active = True
    fake("Run")
    k2 = fl.b_frame.text().endswith("Ferma")
    ctl._job_active = False
    fake("Idle")
    fails.append(("K2 dentro un lavoro resta «Contorno»", k2))
# K9: Stop del contorno come prima (pausa + reset dopo 0,15 s): allarme anche a laser spento — la 3 lo vede
ctl.connect_port(SIM_PORT) if not ctl.connected else None
until(lambda: ctl.connected and ctl.last_status.get("state") in ("Idle", "Alarm"), 10)
ctl.sim.reset_alarm = True
unlock_if_alarm()
vero_sf = ctl._stop_frame
ctl._stop_frame = lambda: False
res9 = frame_and_stop("box", "spento")
ctl._stop_frame = vero_sf
fails.append(("K9 Stop del contorno come prima: allarme", not res9["alarm"]))
check("guasti messi apposta: ognuno sarebbe visto dalle prove", ok_now and not any(f for _, f in fails), fails)

ctl.disconnect_port()
n_ok = sum(results)
print(f"{n_ok}/{len(results)} prove superate")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
