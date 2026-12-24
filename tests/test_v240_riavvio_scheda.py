# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.24.0 (rapporto 625F, Acmer S2 PRO con scheda MKS DLC32): il riavvio della scheda si riconosce anche quando
non saluta con «Grbl …» («SimpleLaser 1.1h ['$' for help]») e quando va in errore mezzo secondo dopo il nostro Stop.

A saluti e testi veri riconosciuti, testi che non sono un saluto no;
B riavvio da sola: fermo, durante un lavoro, a righe tutte mandate (prima: «Lavoro completato»);
C Stop con la scheda che va in errore: posizione persa, Contorno e Avvio chiedono l'homing, la ripresa pure;
D dopo l'homing si riparte e la ripresa va; Stop senza errore: come prima;
E catalogo;  X guasti voluti.
Uso: python tests/test_v240_riavvio_scheda.py [banco]
"""
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
detti = []
QMessageBox.question = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Yes)[1])
QMessageBox.information = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: (detti.append(a[2]), QMessageBox.Ok)[1])


def _exec(self):
    for b in self.buttons():
        if self.buttonRole(b) == QMessageBox.AcceptRole:
            b.click()
            break
    return 0


QMessageBox.exec = _exec
from freelasercut import grbl, machines  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from _uscita import esci  # noqa: E402

UI = os.environ["FLC_UI"]
SIMPLE = "SimpleLaser 1.1h ['$' for help]"
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(cond, t=15.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        spin(0.02)
    return bool(cond())


print("--- A testi")
for t in ("Grbl 1.1f ['$' for help]", "GrblHAL 1.1f ['$' or '$HELP' for help]", SIMPLE, "Grbl 3.7 [FluidNC v3.7]"):
    check("A1 saluto: " + t, grbl._GREET_RE.search(t))
for t in ("[MSG:'$H'|'$X' to unlock]", "ok", "[HLP:$$ $# $G $I]", "<Idle|MPos:0.000,0.000,0.000|FS:0,0>", "ALARM:1",
          "[MSG:Using machine:ACMER S2 PRO]", "[MSG:Caution: Unlocked]", "[VER:1.1h.20251114:]", "$32=1"):
    check("A2 non è un saluto: " + t, not grbl._GREET_RE.search(t) and not grbl._CRASH_RE.match(t))
check("A3 errore interno", grbl._CRASH_RE.match("Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception"))

w = MainWindow()
w.resize(1400, 900)
w.show()
spin(0.3)
w.set_active_profile(MachineProfile(name="S2", model="S2", bed_x=400.0, bed_y=400.0, homing=True, negative_space=False,
                                    origin_corner="fl"))
w.laser.verify_first.setChecked(False)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
for k in range(6):
    r = RectShape(200 + 8 * k, 160)
    w.editor.add([r])
ctl = w.ctl
fini, riavvii, contorni = [], [], []
ctl.job_finished.connect(lambda ok, m: fini.append((ok, m)))
ctl.board_rebooted.connect(lambda: riavvii.append(1))
vero_frame = ctl.frame_path
ctl.frame_path = lambda *a, **k: (contorni.append(1), vero_frame(*a, **k))[1]


def collega(greeting=SIMPLE, crash=False):
    if ctl.connected:
        ctl.disconnect_port()
        spin(0.3)
    ctl.connect_port(SIM_PORT)
    until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle")
    ctl.sim.greeting, ctl.sim.crash_on_reset, ctl.sim.speedup = greeting, crash, 20
    homing()
    ctl._reset_asked_t = 0.0  # il saluto della connessione è passato da un pezzo
    fini.clear(), riavvii.clear(), detti.clear()


def homing():
    ctl.home()
    ok = until(lambda: ctl.homed)
    until(lambda: ctl.last_status.get("state") == "Idle")
    spin(0.4)
    return ok


def lavoro(velocita=3):
    w._interrupted = None
    ctl.sim.speedup = velocita
    w.start_job()
    ok = until(lambda: ctl.job_active and ctl.last_status.get("state") == "Run")
    spin(0.6)
    return ok


print("--- B riavvio da sola")
for saluto in (SIMPLE, "Grbl 1.1f ['$' for help]"):
    chi = saluto.split()[0]
    collega(saluto)
    ctl.sim.reboot(saluto)
    check(f"B1 {chi}: a macchina ferma, posizione persa", until(lambda: riavvii == [1] and not ctl.homed and ctl.lost_after_reboot, 4))
    collega(saluto)
    check(f"B2 {chi}: lavoro partito", lavoro())
    ctl.sim.reboot(saluto)
    check(f"B3 {chi}: lavoro interrotto, non «completato»", until(lambda: fini, 4) and not fini[-1][0] and not ctl.homed, fini)
    collega(saluto)
    lavoro(1)
    with ctl._lock:  # tutte le righe confermate, la testa ancora in movimento (coda della scheda)
        ctl._pending.clear(), ctl._inflight.clear()
    ctl._job_done = ctl._job_total
    ctl.sim.reboot(saluto)
    until(lambda: fini, 4)
    spin(0.6)
    check(f"B4 {chi}: riavvio con tutte le righe già mandate: non è «completato»", len(fini) == 1 and not fini[0][0], fini)

print("--- C Stop e la scheda va in errore")
collega(crash=True)
lavoro()
prima = ctl.last_status.get("MPos")
ctl.stop_job()
check("C1 lo Stop chiude il lavoro una volta sola", until(lambda: fini, 3) and len(fini) == 1 and not fini[0][0], fini)
check("C2 all'errore la posizione è persa, anche se il reset l'avevamo chiesto noi",
      until(lambda: ctl.lost_after_reboot and not ctl.homed, 4), (ctl.homed, prima))
spin(1.5)
check("C3 un riavvio solo, non due (errore e saluto)", riavvii == [1] and ctl.lost_after_reboot and not ctl.homed, riavvii)
until(lambda: ctl.last_status.get("state") == "Idle")
n, f0 = len(contorni), len(fini)
w.frame_job("box")
spin(0.3)
check("C4 il Contorno non parte: chiede l'homing", len(contorni) == n)
check("C5 la ripresa c'è", w._interrupted is not None)
ripresa = w._interrupted
detti.clear()
w.resume_job()
spin(0.3)
check("C6 «Riprendi» prima dell'homing: non parte e lo dice", not ctl.job_active and any("homing" in d for d in detti), detti)
w.banner.hide()
check("C7 homing: posizione ritrovata", homing() and not ctl.lost_after_reboot)
ctl.sim.speedup = 20
w._interrupted = ripresa
w.resume_job()
check("C8 e adesso la ripresa parte", until(lambda: ctl.job_active, 4), detti[-2:])
check("C9 e finisce", until(lambda: fini[-1][0], 90), fini[-1:])

print("--- D Stop senza errore")
collega(crash=False)
lavoro()
ctl.stop_job()
until(lambda: fini, 3)
spin(1.5)
check("D1 come prima: posizione buona, nessun riavvio contato", ctl.homed and not ctl.lost_after_reboot and not riavvii, riavvii)
n = len(contorni)
until(lambda: ctl.last_status.get("state") == "Idle")
w.frame_job("box")
spin(0.3)
check("D2 il Contorno parte", len(contorni) == n + 1)
ctl.stop_job()
collega(crash=True)
ctl.soft_reset()  # testa ferma: la scheda vera non va in errore
spin(1.6)
check("D3 reset a testa ferma: nessun errore, posizione buona", ctl.homed and not riavvii)

print("--- E catalogo")
VOCI = [("Acmer S2 Pro 36W", "Acmer", 400, 400, "36 W", 24000), ("Acmer S2 Pro 48W", "Acmer", 400, 400, "48 W", 24000),
        ("AlgoLaser Pixi (3W / 5W / 10W)", "AlgoLaser", 100, 100, "3–10 W", 6000)]
for v in VOCI:
    check(f"E1 {v[0]}: una voce, con fonte, solo dall'elenco", [c for c in machines.CATALOG if c[0] == v[0]] == [v]
          and machines.SOURCES[v[0]].startswith("https://") and v[0] in machines.SOLO_ELENCO)
i = machines.identify(banner=(SIMPLE,), info=["[PRODUCER:MKS DLC32]", "[VER:1.1h.20251114:]", "[OPT:VPH,63,254]"],
                      settings={130: "400", 131: "400", 110: "10000", 111: "10000", 32: "1", 30: "1000", 22: "1"})
check("E2 la scheda del rapporto: area 400 × 400 letta dalla scheda", i.model not in ("AlgoLaser Pixi (3W / 5W / 10W)",), i.model)

print("--- X guasti voluti")
saluti, errori = grbl._GREET_RE, grbl._CRASH_RE
grbl._GREET_RE = re.compile(r"^grbl", re.I)
collega()
ctl.sim.reboot(SIMPLE)
spin(1.0)
check("X1 solo «Grbl» come saluto (com'era): il riavvio passa inosservato, la prova B se ne accorge", ctl.homed and not riavvii)
grbl._GREET_RE, grbl._CRASH_RE = saluti, re.compile("^mai$")
collega(crash=True)
lavoro()
ctl.stop_job()
spin(2.0)
check("X2 errore dopo lo Stop non riconosciuto: posizione creduta buona, la prova C se ne accorge", ctl.homed)
grbl._CRASH_RE = errori
w.editor.dirty = False
ctl.disconnect_port()
spin(0.2)
print(f"{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
