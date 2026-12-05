# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — la calibrazione a dischi con i motori che mollano da fermi (Jens, Ortur R2; M2).

La scheda simulata fa come l'R2 di Jens: con $1 sotto 255, ogni volta che la testa resta ferma più del ritardo $1 i
motori si spengono e la testa vera scende di 0,12 mm senza che la scheda lo sappia (sim.idle_slip).
K1 con «Tieni alimentati i motori» la calibrazione riesce: $1=255 prima del primo movimento, nessuno spostamento, e
   quando arriva l'esito la scheda ha già di nuovo $1=25;
K2 senza, stessa macchina: i dischi finiscono fuori posto, il disco di controllo se ne accorge e il messaggio manda
   alla casella; sulla scheda non è stato scritto niente;
K3 Annulla a metà e K4 allarme a metà: $1 torna 25 lo stesso;
K5 tutte le procedure con la telecamera finiscono dallo stesso punto; X guasto «ripristino dimenticato».
Uso: python tests/test_v2312_motori_calibrazione.py
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from freelasercut import camera as CAM  # noqa: E402
from freelasercut import head_camera, head_grid  # noqa: E402
from freelasercut import motori_fermi as MF  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

SCIVOLA = (0.0, -0.12)


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def file_voci():
    try:
        with open(MF.percorso(), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def calibra(tieni, zona=None, a_meta=None, timeout=200):
    """a_meta(c, ac): chiamata una volta dopo il quarto disco inciso."""
    c = GrblController()
    c.connect_port(SIM_PORT)
    until(lambda: c.board_settings.get(130) is not None and c.board_info, 8)
    c.home()
    until(lambda: c.homed and c.last_status.get("state") == "Idle", 20)
    c.sim.speedup = 60
    c.sim.idle_slip, c.sim.idle_slip_zone = SCIVOLA, zona
    c.sim.setting_writes.clear()
    cam = CAM.SimCamera(c.sim, occlude=True)
    spin(0.5)
    prof = MachineProfile()
    prof.negative_space = False
    ac = CAM.AutoCam(c, cam, prof, grid_n=5, method="target")
    ac.keep_motors = tieni
    res = {}
    lavori = [0]
    primo_movimento = {}

    def finito_lavoro(*_a):
        lavori[0] += 1
        if lavori[0] == 1:
            primo_movimento["s1"] = c.sim.settings[1]

    c.job_finished.connect(finito_lavoro)
    ac.need_user.connect(lambda _m: ac.continue_())
    ac.finished.connect(lambda mdl, msg: res.update(model=mdl, msg=msg, s1=c.sim.settings[1], voci=file_voci(),
                                                    occupate=MF.occupate(), testa=tuple(c.sim.pos[:2])))
    ac.start()
    fatto = False
    t = time.time()
    while "msg" not in res and time.time() - t < timeout:
        spin(0.05)
        if a_meta is not None and not fatto and lavori[0] >= 4:
            fatto = True
            a_meta(c, ac)
    res["primo"] = primo_movimento.get("s1")
    res["scritture"] = [w[:2] for w in c.sim.setting_writes]
    res["spostamenti"] = c.sim.slips
    return c, cam, ac, res


def chiudi(c, cam):
    cam.close()
    c.disconnect_port()
    spin(0.3)


print("K. Calibrazione a dischi sulla macchina che molla")
t0 = time.time()
c, cam, ac, r = calibra(True)
check("K1 con la casella: calibrazione riuscita, disco di controllo al suo posto (scarto sotto 0,3 mm)",
      r.get("model") is not None and ac.perso_mm is not None and ac.perso_mm < 0.3, (r.get("msg"), ac.perso_mm))
check("K1b $1 era già 255 mentre si incideva il primo disco e la testa non si è mai spostata da ferma",
      r["primo"] == "255" and r["spostamenti"] == 0, (r["primo"], r["spostamenti"]))
check("K1c quando arriva l'esito la scheda ha già di nuovo $1=25, la voce su disco è tolta e la finestra è libera",
      r.get("s1") == "25" and r.get("voci") is None and r.get("occupate") == 0, (r.get("s1"), r.get("voci"), r.get("occupate")))
check("K1d sulla scheda sono arrivate due sole scritture: $1=255 e $1=25", r["scritture"] == [(1, "255"), (1, "25")],
      r["scritture"])
check("K1e nessun avviso sui motori nell'esito", "$1" not in (r.get("msg") or ""), r.get("msg"))
park = ac.park  # dove la testa aspetta ogni foto (qui piano e scheda hanno le stesse coordinate)
print(f"   (una calibrazione: {time.time() - t0:.0f} s)")
chiudi(c, cam)

zona = (park[0] - 6, park[1] - 6, park[0] + 6, park[1] + 6)  # il tubo spinge solo al parcheggio, come sull'R2
c, cam, ac, r = calibra(False, zona)
msg = r.get("msg") or ""
check("K2 senza la casella la testa si sposta a ogni attesa al parcheggio: la calibrazione si ferma («perso la "
      "posizione») e manda alla casella", r.get("model") is None and "perso la posizione" in msg
      and "Tieni alimentati i motori durante la calibrazione" in msg and r["spostamenti"] > 10,
      (msg[-300:], r["spostamenti"]))
check("K2b senza la casella sulla scheda non è stato scritto niente", r["scritture"] == [] and r.get("s1") == "25"
      and file_voci() is None, r["scritture"])
chiudi(c, cam)

c, cam, ac, r = calibra(True, a_meta=lambda c_, ac_: ac_.cancel())
check("K3 Annulla a metà: esito «annullata», e la scheda ha già $1=25 quando l'esito arriva; voce tolta",
      r.get("model") is None and "annullata" in (r.get("msg") or "").lower() and r.get("s1") == "25"
      and r.get("voci") is None and r["scritture"] == [(1, "255"), (1, "25")] and r.get("occupate") == 0,
      (r.get("msg"), r.get("s1"), r["scritture"]))
chiudi(c, cam)


def allarme(c_, _ac):
    c_.sim.state = "Alarm"


c, cam, ac, r = calibra(True, a_meta=allarme)
check("K4 allarme a metà: la calibrazione si interrompe e $1 torna 25 lo stesso (anche in allarme)",
      r.get("model") is None and r.get("s1") == "25" and r.get("voci") is None
      and r["scritture"] == [(1, "255"), (1, "25")], (r.get("msg"), r.get("s1"), r["scritture"]))
chiudi(c, cam)

sorgenti = {n: open(os.path.join(ROOT, "freelasercut", n), encoding="utf-8").read()
            for n in ("camera.py", "head_camera.py", "head_grid.py")}
check("K5 tutte le procedure con la telecamera dicono l'esito da un punto solo (_fine), che prima rimette la scheda",
      sum(s.count("self.finished.emit(") for s in sorgenti.values()) == 1
      and sum(s.count("self._fine(") for s in sorgenti.values()) >= 20
      and all(k.start is CAM.AutoCam.start and k._fine is CAM.AutoCam._fine for k in (
          head_camera.HeadCalibration, head_camera.HeadMosaicJob, head_grid.HeadGridCalibration,
          head_grid.HeadCheckJob, head_grid.BedAlignJob)))
check("K6 di serie nessuna procedura tocca $1: serve la scelta della persona", CAM.AutoCam.keep_motors is False
      and head_grid.HeadGridCalibration.keep_motors is False)

print("X. Guasti voluti")
vero = CAM.AutoCam._motori_fine


def dimenticato(self):
    self._finita = True
    if self._occupata:
        self._occupata = False
        MF.libera()
    return ""


CAM.AutoCam._motori_fine = dimenticato
c, cam, ac, r = calibra(True, a_meta=lambda c_, ac_: ac_.cancel())
CAM.AutoCam._motori_fine = vero
check("X1 guasto «ripristino dimenticato dopo l'Annulla»: la scheda resta a 255 (K3 lo vede)…", r.get("s1") == "255"
      and r["scritture"] == [(1, "255")], (r.get("s1"), r["scritture"]))
check("X1b …ma il valore di prima è rimasto su disco: alla prossima lettura il programma lo rimette",
      (file_voci() or {}).get(MF.impronta(c), {}).get("prima") == 25, file_voci())
chiudi(c, cam)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
