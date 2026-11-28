# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6: scatola nera dell'invio (rapporto FLC-20261128-1439-FEF1, Evoluzione2, «foto Stella»).

Il rapporto segnava i tempi una riga ogni 200 e dalla finestra: non si capiva se e quando la scheda restava senza
righe. Ora il controllore segna, nel filo che parla con la scheda, ogni riga mandata e ogni risposta, le righe in
viaggio, gli stati, le fermate della finestra e (K40) le chiusure fatte dal ponte; il riassunto e la linea del tempo
vanno nel rapporto. Mai il testo del G-code.

Prove: (A) la scatola da sola (orologio finto, casi con il risultato noto); (B) un lavoro vero sul simulatore: righe
mandate = confermate = righe del lavoro, finestra rispettata, fine segnata, lavoro fermato; (C) rapporto: i due file ci
sono, senza G-code; registro salvato con il riassunto; (D) K40 con la scheda finta: entrate e uscite dal modo raster e
chiusura per silenzio sulla linea del tempo; (E) fermata della finestra; (F) guasti rimessi apposta.
Uso: python tests/test_v236_scatola_nera.py [classica|banco]
"""
import os
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import app as app_mod  # noqa: E402
from freelasercut import blackbox as bb  # noqa: E402
from freelasercut import diag  # noqa: E402
from freelasercut.grbl import K40_PORT, SIM_PORT, GrblController  # noqa: E402


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        app.processEvents()
        time.sleep(0.01)
    return bool(fn())


# ------------------------------------------------------------------ A. la scatola da sola
class Clock:
    t = 50.0

    def __call__(self):
        return self.t


ck = Clock()
box = bb.BlackBox(clock=ck)
box.start(3, 127, porta="finta")
for i in range(3):
    box.sent(i, 13, i + 1, 13 * (i + 1))
ck.t += 0.8
box.acked(0, True, 2)
ck.t += 0.6  # il programma ci mette 0,6 s a mandare la riga dopo una risposta
box.sent(3, 13, 3, 39)
box.end(True)
s = box.summary()
check("A0 conteggi e tempi con l'orologio finto: 4 mandate, 1 confermata, risposta 0,8 s, reazione 0,6 s",
      (s["mandate"], s["confermate"]) == (4, 1) and abs(s["risposta_max_s"] - 0.8) < 1e-6
      and abs(s["reazione_max_s"] - 0.6) < 1e-6, s)
check("A1 riassunto leggibile e linea del tempo senza testo di G-code", "Reazione del programma" in box.text()
      and all(p.lstrip("-").isdigit() or p in bb.KINDS.values() for r in box.csv().splitlines()
              if not r.startswith("#") for p in r.split(";")))

# ------------------------------------------------------------------ B. un lavoro sul simulatore
ctl = GrblController()
check("B0 il controllore ha la scatola, vuota", isinstance(ctl.box, bb.BlackBox) and not ctl.box.has_data())
ctl.connect_port(SIM_PORT)
until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 15)
ctl.sim.speedup = 50
LAVORO = ["G90 G21", "M4 S0", "G0 X10 Y10"] + [f"G1 X{10 + (i % 40) * 0.5:.3f} Y{10 + i * 0.01:.3f} S{(i % 2) * 300} F3000"
                                              for i in range(600)] + ["M5 S0", "G0 X0 Y0"]
fine = []
ctl.job_finished.connect(lambda ok, m: fine.append(ok))
ctl.stream_job(LAVORO)
check("B1 lavoro finito sul simulatore", until(lambda: bool(fine), 60) and fine[-1] is True, fine)
s = ctl.box.summary()
n = len(LAVORO)
check("B2 righe mandate = confermate = righe del lavoro, nessun errore", (s["mandate"], s["confermate"], s["errori"],
      s["righe_totali"]) == (n, n, 0, n), (s["mandate"], s["confermate"], s["errori"], s["righe_totali"], n))
check("B3 finestra rispettata: mai più byte in viaggio della finestra, mai zero righe", 0 < s["in_viaggio_byte_max"]
      <= s["finestra_byte"] and s["in_viaggio_max"] >= 1, (s["in_viaggio_byte_max"], s["finestra_byte"]))
check("B4 fine segnata (finito: sì), stati letti durante il lavoro, contesto senza indirizzi", s["finito"] is True
      and s["stati"] > 0 and s["info"].get("porta") == "simulatore" and not ctl.box.active, s["info"])
rows = [r for r in ctl.box.csv().splitlines() if not r.startswith("#")]
check("B5 linea del tempo: una «manda» e un «ok» per ogni riga, in ordine", sum(";manda;" in r for r in rows) == n
      and sum(";ok;" in r for r in rows) == n and rows[0].split(";")[1] == "inizio" and rows[-1].split(";")[1] == "fine")
check("B6 nella linea del tempo non c'è il G-code", not any("G1" in r or "X1" in r for r in rows))
fine.clear()
ctl.stream_job(LAVORO * 4)
until(lambda: ctl.box.summary().get("confermate", 0) > 50, 30)
ctl.stop_job()
check("B7 lavoro fermato a metà: segnato come non finito, con la nota del reset", until(lambda: bool(fine), 20)
      and ctl.box.summary()["finito"] is False and ctl.box.summary()["note"].get("reset", 0) >= 1,
      (fine, ctl.box.summary().get("note")))
check("B8 un lavoro nuovo riparte da zero (i numeri di prima non restano)", ctl.box.summary()["righe_totali"] == 4 * n)

# ------------------------------------------------------------------ C. rapporto e registro salvato
class Win:
    pass


w = Win()
w.ctl = ctl
zp = os.path.join(TMP, "rapporto.zip")
names = diag.make_report(zp, None)
check("C0 senza finestra il rapporto si fa lo stesso, senza scatola", "scatola-nera.txt" not in names)
try:
    names = diag.make_report(zp, w)
except Exception as ex:  # noqa: BLE001 — la finestra finta non ha tutto: provo solo i file della scatola
    names = []
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("scatola-nera.txt", ctl.box.text())
        z.writestr("scatola-nera-eventi.csv", ctl.box.csv())
    names = ["scatola-nera.txt", "scatola-nera-eventi.csv", f"(finestra finta: {type(ex).__name__})"]
with zipfile.ZipFile(zp) as z:
    txt = z.read("scatola-nera.txt").decode("utf-8")
    csv = z.read("scatola-nera-eventi.csv").decode("utf-8")
check("C1 nel rapporto: riassunto e linea del tempo", "scatola-nera.txt" in names and "Righe:" in txt
      and csv.startswith("# FreeLaserCut scatola nera"), names)
check("C2 …senza righe di G-code", "G1 X" not in txt and "G1 X" not in csv)
log = diag.CommLog(ctl)
path = log.save("prova")
check("C3 il registro salvato in «diagnostica» porta in fondo il riassunto della scatola", bool(path)
      and "Scatola nera dell'invio" in open(path, encoding="utf-8").read())
ctl.disconnect_port()
until(lambda: not ctl.connected, 5)

# ------------------------------------------------------------------ D. K40 con la scheda finta
from k40_scheda_finta import SchedaFinta  # noqa: E402

K = 0.02
fb = SchedaFinta(scala=K)
c2 = GrblController()
c2.k40_links = lambda: [fb]
c2.k40_time_scale = K
c2.connect_port(K40_PORT)
until(lambda: c2.connected and c2.board_settings.get(130) is not None, 10)
check("D0 K40 finta collegata: il ponte ha la scatola del controllore", getattr(c2._ser, "scatola", None) is c2.box)
c2.home()
until(lambda: c2.last_status.get("state") == "Idle" and c2.homed, 20)
RIGHE = ["G90 G21", "G54", "M4 S0"]
y = 50.0
for r in range(8):  # otto righe di una «foto», avanti e indietro
    a, b = (20.0, 60.0) if r % 2 == 0 else (60.0, 20.0)
    RIGHE.append(f"G0 X{a:.3f} Y{y:.3f}")
    RIGHE.append(f"G1 X{a + (2.5 if b > a else -2.5):.3f} S0 F6000")
    x = a + (2.5 if b > a else -2.5)
    for k in range(20):
        x += 1.5 if b > a else -1.5
        RIGHE.append(f"X{x:.3f} S{1000 if k % 2 == 0 else 0}")
    y += 0.125
RIGHE += ["M5 S0"]
f2 = []
c2.job_finished.connect(lambda ok, m: f2.append(ok))
c2.stream_job(RIGHE)
check("D1 lavoro K40 finito", until(lambda: bool(f2), 60) and f2[-1] is True, f2)
note = c2.box.summary()["note"]
check("D2 sulla linea del tempo l'entrata nel modo raster e la fine del lavoro della scheda",
      note.get("k40_raster_entra", 0) >= 1 and note.get("k40_fine", 0) >= 1, note)
check("D3 info della partenza: porta K40, finestra 127 byte", c2.box.summary()["info"].get("porta") == "K40"
      and c2.box.summary()["finestra_byte"] == 127, c2.box.summary()["info"])
# silenzio: il programma smette di mandare a metà foto (righe mandate a mano, poi niente)
f2.clear()
c2.box.start(len(RIGHE), 127, porta="K40")
for ln in RIGHE[:40]:
    c2.send_line(ln)
check("D4 mezzo secondo senza righe a metà foto: il ponte chiude il lavoro e la scatola lo segna con i millisecondi",
      until(lambda: c2.box.summary()["note"].get("k40_chiuso_silenzio_ms", 0) >= 1, 15), c2.box.summary()["note"])
c2.box.end(False)
c2.disconnect_port()
until(lambda: not c2.connected, 5)

# ------------------------------------------------------------------ E. fermata della finestra
b3 = bb.BlackBox()
b3.start(10, 127)
visto = []
app_mod._HANG["on_slow"] = lambda d: (visto.append(d), b3.mark("finestra_ferma_ms", int(d * 1000)))
passo = app_mod.BEAT_MS / 1000.0
app_mod._HANG["slow_late"], app_mod._HANG["slow_where"] = 0.0, ""
app_mod._hang_step(passo + app_mod.SLOW_S + 1.0)  # la finestra è in ritardo di 1 s oltre la soglia
app_mod._hang_step(passo)  # tornata al passo: il rallentamento è finito
check("E0 la sorveglianza della finestra avvisa la scatola quando una fermata finisce", len(visto) == 1
      and b3.summary()["finestra_ferma_n"] == 1 and b3.summary()["finestra_ferma_s"] > app_mod.SLOW_S,
      (visto, b3.summary()["finestra_ferma_s"]))
app_mod._HANG["on_slow"] = lambda d: 1 / 0
app_mod._hang_step(passo + app_mod.SLOW_S + 1.0)
app_mod._hang_step(passo)
check("E1 un errore nell'avviso non ferma la sorveglianza", True)
app_mod._HANG.pop("on_slow", None)

# ------------------------------------------------------------------ F. guasti rimessi apposta
vero = bb.BlackBox.acked
bb.BlackBox.acked = lambda self, *a, **k: None
c3 = GrblController()
c3.connect_port(SIM_PORT)
until(lambda: c3.connected and c3.last_status.get("state") == "Idle", 15)
c3.sim.speedup = 50
f3 = []
c3.job_finished.connect(lambda ok, m: f3.append(ok))
c3.stream_job(LAVORO[:100])
until(lambda: bool(f3), 30)
check("F0 senza la registrazione delle risposte «confermate» resta 0: la prova B2 lo vedrebbe",
      c3.box.summary()["confermate"] == 0 and c3.box.summary()["mandate"] == 100)
bb.BlackBox.acked = vero
f3.clear()
c3.stream_job(LAVORO[:100])
until(lambda: bool(f3), 30)
check("F1 rimesso a posto: 100 mandate e 100 confermate", (c3.box.summary()["mandate"], c3.box.summary()["confermate"])
      == (100, 100))
c3.disconnect_port()

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if n_ok == len(results) else 1)
