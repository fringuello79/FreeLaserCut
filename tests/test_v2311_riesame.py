# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11, riesame prima della pubblicazione (4/12/2026): due difetti nati in questa versione.

P. Profili condivisi (.flcprofile) e righe di inizio/fine lavoro. Le righe job_start/job_end del profilo vanno alla
   macchina così come sono, a ogni lavoro; l'importazione le accettava come un testo qualsiasi: il profilo di uno
   sconosciuto poteva finire ogni lavoro con «M3 S1000» (laser acceso a testa ferma) o cominciarlo con «$RST=*».
   Ora in un profilo condiviso passano solo le righe che servono ai laser del catalogo (M98, M99, G4 Pn), su righe
   separate come nel profilo di partenza; con qualunque altra il profilo non si importa, come per i comandi dell'aria.
H. Parcheggio dopo l'homing. La richiesta «dopo questo homing parcheggia» restava in sospeso se l'homing non partiva
   (guardia) o falliva (allarme): l'homing successivo, anche quello di un'altra procedura (calibrazione della camera,
   configurazione guidata), mandava la testa al parcheggio senza che nessuno l'avesse chiesto.
F. Guasti voluti.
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
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from freelasercut import machines, profile_share  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def condiviso(**campi):
    """Un profilo esportato, con i campi cambiati a mano nel file (come farebbe chi lo prepara apposta)."""
    p = os.path.join(TMP, "x.flcprofile")
    profile_share.export_profile(MachineProfile(), p)
    d = json.load(open(p, encoding="utf-8"))
    d["profile"].update(campi)
    json.dump(d, open(p, "w", encoding="utf-8"))
    return p


def importa(**campi):
    try:
        return profile_share.read_any(condiviso(**campi)), ""
    except ValueError as ex:
        return None, str(ex)


def righe(profilo):
    d = Document()
    d.add(RectShape(20, 10))
    return [ln for ln in gcode.generate(d, profilo, gcode.JobOptions(start_from="absolute")).lines
            if not ln.startswith(";")]


# ------------------------------------------------------------------ P
print("P. Profili condivisi: righe di inizio e fine lavoro")
RIFIUTATI = ["M3 S1000", "M4 S500", "$RST=*", "$H", "$X", "G0 X0 Y0", "G92 X0", "M98\nM3 S1000", "G4 P1 M3 S1000",
             "M98 M3", "G4 P999", "$32=0", "G10 L2 P1 X5", "M8", "S1000", "M98;ok\nG1 X5 S1000", "\x18",
             "M98\nM98\nM98\nM98\nM98"]
bad = []
for campo in ("job_start", "job_end"):
    for r in RIFIUTATI:
        p, err = importa(**{campo: r})
        if p is not None or "non ammesso" not in err:
            bad.append((campo, r, err[:40]))
check(f"P1 {len(RIFIUTATI)} righe non ammesse × inizio e fine lavoro: il profilo non si importa e il motivo lo dice",
      not bad, bad[:4])
p, err = importa(job_start="M98\nG4 P1", job_end="M99")
check("P2 le righe del Nano Duo (M98, G4 P1, M99) passano, su righe separate come nel profilo di partenza",
      p is not None and p.job_start == "M98\nG4 P1" and p.job_end == "M99", (err, getattr(p, "job_start", None)))
L = righe(p)
check("P3 …e nel lavoro sono le prime e l'ultima riga, una per riga", L[:3] == ["M98", "G4 P1", "G90 G21"]
      and L[-1] == "M99", (L[:3], L[-1]))
p, err = importa(job_start="m98\r\n  g4 p0.5  ; attesa\n\n", job_end="")
check("P4 minuscole, spazi, commenti e righe vuote: accettate e pulite", p is not None
      and p.job_start == "m98\ng4 p0.5" and p.job_end == "", (err, getattr(p, "job_start", None)))
p, err = importa()
check("P5 un profilo normale (senza righe) si importa come prima e il lavoro comincia con G90 G21",
      p is not None and p.job_start == "" and p.job_end == "" and righe(p)[0] == "G90 G21", err)
nd = machines.preset_profile("Longer Nano Duo (galvo)")
pth = os.path.join(TMP, "nd.flcprofile")
profile_share.export_profile(nd, pth)
back = profile_share.read_any(pth)
check("P6 il Nano Duo del catalogo, esportato e reimportato, tiene le sue righe identiche (M98, G4 P1 e M99)",
      nd.job_start == "M98\nG4 P1" and back.job_start == nd.job_start and back.job_end == nd.job_end == "M99",
      (back.job_start, nd.job_start))
check("P6b …e anche velocità e accelerazione da galvo (300 000 mm/min, 800 000 mm/s²), che prima lo facevano rifiutare",
      back.galvo and back.max_rate_x == nd.max_rate_x == 300000 and back.accel_x == nd.accel_x)
p, err = importa(max_rate_x=300000)
check("P6c una macchina a carrello con 300 000 mm/min resta rifiutata (il massimo più alto vale solo per i galvo)",
      p is None and "limiti" in err, err)
p, err = importa(galvo=True, max_rate_x=5000000)
check("P6d anche per un galvo c'è un massimo", p is None and "limiti" in err, err)
p, err = importa(air_on="M3")
check("P7 i comandi dell'aria restano controllati come prima", p is None and "aria" in err, err)
proprio = MachineProfile()
proprio.job_start = "M3 S1"  # il profilo proprio, salvato dal programma, non passa dall'importazione
check("P8 il profilo proprio dell'utente non cambia: le sue righe restano sue", righe(proprio)[0] == "M3 S1")

# ------------------------------------------------------------------ H
print("H. Parcheggio dopo l'homing")


def spin(s, cond=None):
    e = time.time() + s
    while time.time() < e:
        app.processEvents()
        if cond is not None and cond():
            return True
        time.sleep(0.005)
    return cond() if cond is not None else True


w = mw.build_main_window()
w.show()
spin(0.3)
w.ctl.connect_port(SIM_PORT)
spin(1.5)
w.ctl.sim.speedup = 30
w.profile.park_after_home = "bl"
mosse = []
_goto = w.ctl.goto_machine
w.ctl.goto_machine = lambda x, y, f=6000: (mosse.append((round(x, 1), round(y, 1))), _goto(x, y, f))[1]


def homing_di_un_altra_procedura():
    w.ctl.home()
    ok = spin(40.0, lambda: w.ctl.homed and w.ctl.last_status.get("state") == "Idle")
    spin(1.0)
    return ok


# caso normale
w.home_user()
ok = spin(40.0, lambda: bool(mosse))
spin(1.5, lambda: w.ctl.last_status.get("state") == "Idle")
atteso = tuple(round(v, 1) for v in w.profile.to_machine(*w.profile.park_point()))
check("H1 homing chiesto dall'utente: alla fine la testa va al parcheggio del profilo (una mossa sola)",
      ok and mosse == [atteso], (mosse, atteso))
mosse.clear()
check("H2 un homing fatto subito dopo da un'altra procedura non parcheggia", homing_di_un_altra_procedura()
      and mosse == [], mosse)
# la guardia rifiuta l'homing dell'utente
guardia = w.ctl.home_guard
w.ctl.home_guard = lambda: False
w.home_user()
spin(0.3)
w.ctl.home_guard = guardia
check("H3 homing dell'utente rifiutato dalla guardia: la richiesta di parcheggio non resta in sospeso…",
      not w._park_dopo_homing)
check("H4 …e l'homing successivo di un'altra procedura non parcheggia", homing_di_un_altra_procedura()
      and mosse == [], mosse)
# allarme durante l'homing dell'utente
w._park_dopo_homing = time.monotonic()
w.ctl.alarm_raised.emit(9, "homing fallito")
spin(0.1)
check("H5 allarme (homing fallito): la richiesta di parcheggio è annullata", not w._park_dopo_homing)
check("H6 …e l'homing successivo di un'altra procedura non parcheggia", homing_di_un_altra_procedura()
      and mosse == [], mosse)
# richiesta vecchia
w._park_dopo_homing = time.monotonic() - mw.PARK_VALE_S - 5
check("H7 una richiesta più vecchia di PARK_VALE_S non vale più", homing_di_un_altra_procedura() and mosse == [],
      mosse)
# stacco
w._park_dopo_homing = time.monotonic()
w.ctl.disconnect_port()
spin(0.2)
check("H8 lo stacco annulla la richiesta", not w._park_dopo_homing)
check("H9 il controllore dice se l'homing è partito (True) o è stato rifiutato (False)",
      (lambda src: "return False" in src and "return True" in src)(
          open(os.path.join(ROOT, "freelasercut", "grbl.py"), encoding="utf-8").read().split("    def home(self):")[1]
          .split("    def unlock")[0]))

# ------------------------------------------------------------------ F
print("F. Guasti voluti")
vero = profile_share.JOB_LINE_OK
import re  # noqa: E402

profile_share.JOB_LINE_OK = re.compile(r".*")  # guasto: tutto ammesso, come prima
p, err = importa(job_end="M3 S1000")
profile_share.JOB_LINE_OK = vero
check("F1 guasto: righe non controllate: il profilo con «M3 S1000» alla fine si importa e il lavoro finisce con il "
      "laser acceso (P1 lo vede)", p is not None and righe(p)[-1] == "M3 S1000")
w.ctl.connect_port(SIM_PORT)
spin(1.5)
w.ctl.sim.speedup = 30
w.profile.park_after_home = "bl"
w.ctl.goto_machine = lambda x, y, f=6000: (mosse.append((round(x, 1), round(y, 1))), _goto(x, y, f))[1]
mosse.clear()
w._park_dopo_homing = True  # guasto: la bandierina di prima, senza scadenza (True vale 1.0: «chiesto» da sempre…)
vale = mw.PARK_VALE_S
mw.PARK_VALE_S = float("inf")
homing_di_un_altra_procedura()
mw.PARK_VALE_S = vale
check("F2 guasto: richiesta senza scadenza rimasta in sospeso: l'homing di un'altra procedura parcheggia "
      "(H4 e H7 lo vedono)", len(mosse) == 1, mosse)
w.ctl.disconnect_port()

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
