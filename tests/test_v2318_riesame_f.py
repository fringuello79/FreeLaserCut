# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: riesame della F (pareri/2026-12-14-riesame-0.23.17-F.md), punti 5–11, rimandati dalla 0.23.17.

Il dato: il punto del laser sul piano (mm) nei movimenti che il programma decide da solo. Invariante: restano nella zona
sicura delle calibrazioni (head_camera.safe_box: margine dai bordi, corsa che la scheda accetta, area di targa del
modello). Con un profilo giusto niente cambia rispetto alla 0.23.17.

 5. Foto a mosaico di tutto il piano: la testa non supera la zona sicura (prima: fino al bordo del profilo).
 6. Allarme 1 mentre si incide un disco: esce la spiegazione dell'area, non «lavoro interrotto».
 7. Scheda che si riavvia da sola dopo l'allarme 1: esce la spiegazione dell'area, non «controlla il cavo».
 8. Partenza della calibrazione completa: punto scelto e spostamento dentro la zona sicura.
 9. Parcheggio salvato: ci si va solo dentro la zona sicura di adesso.
(10. «Usa X × Y» che abbassa soltanto: non fatto, aspetta la decisione di Ale.)
11. Messaggio dell'allarme 1 senza i «dischi incisi» nelle procedure che non incidono.
X. Guasti messi apposta.
Uso: python tests/test_v2318_riesame_f.py
"""
import math
import os
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["FLC_UI"] = "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import camera as CAM  # noqa: E402
from freelasercut import head_camera as HC  # noqa: E402
from freelasercut import head_grid as HG  # noqa: E402
from freelasercut import machines  # noqa: E402

results = []
FALCON = "Creality Falcon A1 Pro 20W"


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def falcon(tx=358.0, ty=268.0, kept=None):
    p = machines.preset_profile(FALCON)
    p.set_travel(tx, ty)
    p.area_kept = list(kept or [])
    return p


class Scheda:
    """Controllo finto: ricorda dove viene mandata la testa (coordinate macchina)."""

    def __init__(self):
        self.connected, self.negative_space, self.reboots = True, False, 0
        self.last_status = {"state": "Idle"}
        self._last_alarm = (0, 0.0)
        self.andate = []
        self.wco = (0.0, 0.0)

    def soft_limits(self):
        return None

    def goto_machine(self, mx, my, feed=3000):
        self.andate.append((float(mx), float(my)))

    def send_line(self, *a, **k):
        pass


class Modello:
    """Camera della testa 60 mm a destra del laser, vista 40 × 30 mm (i numeri del riesame)."""

    def view_mm(self):
        return (40.0, 30.0)

    def head_for_camera(self, P):
        return (P[0] - 60.0, P[1])

    def center(self, head):
        return (head[0] + 60.0, head[1])


class Camera:
    def frames(self, n, after=None):
        return []


class CameraViva(Camera):  # 0.25.1: senza nessuna foto il mosaico non fa partire la testa (test_v251_camera_testa.py)
    def frames(self, n, after=None):
        import numpy as np

        return [np.zeros((4, 4, 3), np.uint8)] * n


def sul_piano(p, andate):
    return [p.to_bed(mx, my) for mx, my in andate]


# ================================================================== 5. mosaico
print("5. Foto a mosaico")


def mosaico(p, zona=None):
    ctl = Scheda()
    job = HC.HeadMosaicJob(ctl, CameraViva(), p, Modello(), zona or (0.0, 0.0, p.bed_x, p.bed_y))
    job._check = lambda: None
    job._wait_idle = lambda *a, **k: None
    esito = {}
    job._fine = lambda img, msg: esito.update(msg=msg)
    vero = HC.head_on_bed
    HC.head_on_bed = lambda c, pr: None
    try:
        job._run()
    finally:
        HC.head_on_bed = vero
    return sul_piano(p, ctl.andate), esito


def dentro(pts, box, tol=1e-6):
    return all(box[0] - tol <= x <= box[2] + tol and box[1] - tol <= y <= box[3] + tol for x, y in pts)


p300 = falcon(300, 300)  # il caso di Stefano Modena: profilo 300 × 300, targa 358 × 268
pts, _ = mosaico(p300)
box = HC.safe_box(p300, Scheda())
my = max(y for _, y in pts)
check("5a A1 Pro con il profilo a 300 × 300 (targa 358 × 268): la testa non supera Y 266,5 (prima 288)",
      len(pts) >= 20 and dentro(pts, box) and my <= 268.0 - HC.SAFE_MIN + 1e-6 and abs(box[3] - 266.5) < 1e-6, (my, box))
p_ok = falcon()
pts_ok, _ = mosaico(p_ok)
box_ok = HC.safe_box(p_ok, Scheda())
m = HC.safe_margin(p_ok)
check("5b profilo giusto: la testa arriva fino al margine di sicurezza e non oltre (prima: fino al bordo)",
      dentro(pts_ok, box_ok) and max(y for _, y in pts_ok) <= 268.0 - m + 1e-6
      and min(x for x, _ in pts_ok) >= m - 1e-6, (box_ok,))
attesi = [HC.clamp_safe(p_ok, *Modello().head_for_camera(P), Scheda())
          for P in HC.mosaic_positions((0.0, 0.0, p_ok.bed_x, p_ok.bed_y), (40.0, 30.0), 0.3)]
fatti = pts_ok[1::2]  # ogni foto: avvicinamento, poi il punto
check("5c i punti delle foto sono quelli di prima, solo tagliati sulla zona sicura; l'avvicinamento arriva sempre "
      "dalla stessa parte", len(fatti) == len(attesi)
      and all(math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-6 for a, b in zip(fatti, attesi))
      and all(a[0] <= b[0] + 1e-9 and a[1] <= b[1] + 1e-9 for a, b in zip(pts_ok[0::2], pts_ok[1::2])))
p_rot = falcon(300, 300)
p_rot.set_view_rot(1)
pts_r, _ = mosaico(p_rot)
mac = [p_rot.to_machine(x, y) for x, y in pts_r]
check("5d con il piano ruotato di un quarto di giro la testa resta dentro la targa sull'asse giusto della macchina",
      dentro(pts_r, HC.safe_box(p_rot, Scheda())) and max(abs(v[1]) for v in mac) <= 268.0 + 1e-6,
      max(abs(v[1]) for v in mac))

# ================================================================== 8. partenza della calibrazione completa
print("8. Partenza della calibrazione completa")
ray = machines.preset_profile("Longer Ray5 Mini")
nx, ny = ray.nominal_area()
ray.set_travel(nx + 4.0, ny)  # 4 mm in più: passa senza domande
area = HC.start_area(ray, Scheda())
sb = HC.safe_box(ray, Scheda())
start, why = HC.calibration_start((nx + 3.0, 60.0), (nx - 10.0, 0.0), (ray.bed_x, ray.bed_y),
                                  margin=HC.START_MARGIN + 60, safe=HC.safe_margin(ray), area=area)
vecchia, _ = HC.calibration_start((nx + 3.0, 60.0), (nx - 10.0, 0.0), (ray.bed_x, ray.bed_y),
                                  margin=HC.START_MARGIN + 60, safe=HC.safe_margin(ray))
check("8a Ray5 Mini con 4 mm di area in più e la camera lontana: la partenza sta nella zona sicura (prima usciva "
      "dalla targa)", start is not None and sb[0] - 1e-6 <= start[0] <= sb[2] + 1e-6 and vecchia is not None
      and vecchia[0] > sb[2] + 1e-6, (start, vecchia, sb, why))
giusto = machines.preset_profile(FALCON)
casi = [((100.0, 100.0), (60.0, 0.0)), ((5.0, 5.0), (-60.0, 10.0)), ((350.0, 260.0), None), ((180.0, 130.0), (0.0, -40.0))]
uguali = all(HC.calibration_start(h, g, (giusto.bed_x, giusto.bed_y), margin=HC.START_MARGIN + 60,
                                  safe=HC.safe_margin(giusto), area=HC.start_area(giusto, Scheda()))
             == HC.calibration_start(h, g, (giusto.bed_x, giusto.bed_y), margin=HC.START_MARGIN + 60,
                                     safe=HC.safe_margin(giusto)) for h, g in casi)
check("8b con un profilo giusto l'area ammessa è il piano intero e la partenza è identica a prima (4 casi)",
      uguali and HC.start_area(giusto, Scheda()) == (0.0, 0.0, giusto.bed_x, giusto.bed_y),
      HC.start_area(giusto, Scheda()))
from freelasercut import head_camera_ui as HU  # noqa: E402

card = types.SimpleNamespace(win=types.SimpleNamespace(profile=p300), ctl=Scheda(), _say=lambda *a, **k: None)
reached = HU.HeadCameraCard._go(card, (295.0, 290.0), "prova", safe=True)
mano = HU.HeadCameraCard._go(card, (295.0, 290.0), "prova")
check("8c lo spostamento deciso dal programma si ferma nella zona sicura; «Laser qui» dato dalla persona resta fino "
      "al bordo del piano, come sempre", dentro([reached], HC.safe_box(p300, card.ctl)) and mano == (295.0, 290.0),
      (reached, mano))

# ================================================================== 9. parcheggio salvato
print("9. Parcheggio salvato")
ac = CAM.AutoCam(Scheda(), Camera(), p300, grid_n=5, method="photo")
ac.park_hint = (285.0, 285.0)  # salvato quando l'area era 300 × 300 «tenuta», o da un altro profilo
ac._check = lambda: None
ac._wait_idle = lambda *a, **k: None
ac.cam = types.SimpleNamespace(frames=lambda n, after=None: (_ for _ in ()).throw(RuntimeError("basta")))
esito = {}
ac._fine = lambda mdl, msg: esito.update(msg=msg)
try:
    ac._run()
except Exception:  # noqa: BLE001
    pass
andato = sul_piano(p300, ac.ctl.andate)
check("9a parcheggio salvato a (285, 285) con l'area di targa 358 × 268: la testa va al punto più vicino dentro la "
      "zona sicura (Y 266,5), non a Y 285", len(andato) == 1 and abs(andato[0][1] - 266.5) < 1e-6
      and abs(andato[0][0] - 285.0) < 1e-6, andato)
ac2 = CAM.AutoCam(Scheda(), Camera(), p_ok, grid_n=5, method="photo")
check("9b con un profilo giusto un parcheggio dentro l'area resta dov'è", ac2._sicuro(343.0, 15.0) == (343.0, 15.0))
bx, by = p300.bed_x, p300.bed_y
cands = [ac._sicuro(x, y) for x, y in ((15.0, 15.0), (bx - 15.0, by - 15.0), (bx / 2, by - 15.0))]
cands_ok = [ac2._sicuro(x, y) for x, y in ((15.0, 15.0), (343.0, 253.0), (179.0, 253.0))]
check("9c anche i parcheggi cercati dalla calibrazione (15 mm dai bordi) restano nella zona sicura; con un profilo "
      "giusto sono quelli di sempre", dentro(cands, HC.safe_box(p300, ac.ctl))
      and cands_ok == [(15.0, 15.0), (343.0, 253.0), (179.0, 253.0)], (cands, cands_ok))

# ================================================================== 6, 7, 11. messaggi dell'allarme 1
print("6-7-11. Messaggi")


def messaggio(job, stato="Alarm", allarme=(1, None), riavvii=0):
    job._reboots0 = 0
    job._t_start = time.time() - 5.0
    job.ctl.reboots = riavvii
    job.ctl.last_status = {"state": stato}
    job.ctl._last_alarm = (allarme[0], time.time() if allarme[1] is None else allarme[1])
    try:
        CAM.AutoCam._check(job)
        return None
    except CAM.BoardRebooted:
        return "RIAVVIO"
    except CAM.CalibrationCancelled:
        return "ANNULLATA"
    except RuntimeError as exc:
        return str(exc)


seq = CAM.AutoCam(Scheda(), Camera(), p300, grid_n=5, method="target")
m_seq = messaggio(seq)
check("7a allarme 1 nato durante la calibrazione: spiegazione dell'area con i dischi da rifare",
      "allarme 1" in m_seq and "300 × 300" in m_seq and "dischi" in m_seq, m_seq)
m_riav = messaggio(seq, stato="Idle", riavvii=1)
check("7b la scheda si riavvia da sola dopo l'allarme 1 (stato non più «Alarm»): esce la spiegazione dell'area, non "
      "«controlla il cavo»", m_riav is not None and "allarme 1" in m_riav and "scheda Macchina" in m_riav, m_riav)
check("7c riavvio senza allarme 1, o con un allarme 1 di prima della calibrazione: resta l'avviso del riavvio",
      messaggio(seq, stato="Idle", allarme=(0, None), riavvii=1) == "RIAVVIO"
      and messaggio(seq, stato="Idle", allarme=(1, time.time() - 600.0), riavvii=1) == "RIAVVIO"
      and messaggio(seq, stato="Idle", allarme=(2, None), riavvii=1) == "RIAVVIO")
check("7d allarme di prima della calibrazione (o un altro allarme): messaggio generico; macchina a posto: niente",
      "sblocca o fai l'homing" in messaggio(seq, allarme=(1, time.time() - 600.0))
      and "sblocca o fai l'homing" in messaggio(seq, allarme=(2, None))
      and messaggio(seq, stato="Idle", allarme=(0, None)) is None
      # 1.0: un allarme 1 di questa procedura la ferma sempre, anche se lo stato non dice (ancora, o più) «Alarm»
      and "allarme 1" in messaggio(seq, stato="Idle", allarme=(1, None)))
mos = HC.HeadMosaicJob(Scheda(), Camera(), p300, Modello(), (0, 0, 300, 300))
foto = CAM.AutoCam(Scheda(), Camera(), p300, grid_n=5, method="photo")
senza = [messaggio(mos), messaggio(foto)]
check("11a foto a mosaico e sola foto dei dischi: il messaggio dell'allarme 1 non parla di dischi da rifare",
      all("allarme 1" in t and "dischi" not in t and "riprova" in t for t in senza), senza)
check("11b «Controlla» e «Allinea con la camera della testa» sono segnate come procedure che non incidono; le "
      "calibrazioni che incidono no", HG.HeadCheckJob.incide is False and HG.BedAlignJob.incide is False
      and HC.HeadMosaicJob.incide is False and CAM.AutoCam.incide is True and HC.HeadCalibration.incide is True)


# 6: allarme 1 mentre si incide un disco
class SchedaLavoro(Scheda):
    def __init__(self):
        super().__init__()
        self.job_finished = types.SimpleNamespace(connect=self._c, disconnect=lambda f: None)
        self._fn = None

    def _c(self, fn):
        self._fn = fn

    def stream_job(self, job):
        self.last_status = {"state": "Alarm"}
        self._last_alarm = (1, time.time())
        self._fn(False, "Lavoro interrotto dall'allarme 1: Finecorsa attivato durante il movimento")


def disco(con_allarme=True):
    ctl = SchedaLavoro()
    job = CAM.AutoCam(ctl, Camera(), p300, grid_n=5, method="target")
    job._reboots0, job._t_start = 0, time.time() - 5.0
    job._wait_idle = lambda *a, **k: None
    if not con_allarme:
        ctl.stream_job = lambda j: ctl._fn(False, "Lavoro interrotto dall'utente")
    try:
        job._burn_disc(280.0, 285.0)
        return None
    except RuntimeError as exc:
        return str(exc)


m6 = disco()
check("6a allarme 1 mentre si incide un disco: esce la spiegazione dell'area (prima: «Lavoro interrotto dall'allarme "
      "1»)", m6 is not None and "area di lavoro del profilo" in m6 and "Lavoro interrotto" not in m6, m6)
check("6b disco interrotto per un altro motivo: resta il messaggio del lavoro", disco(False) == "Lavoro interrotto "
      "dall'utente")

# (Il punto 10, «Usa X × Y» che abbassa soltanto, cambia un comportamento già pubblicato: aspetta la decisione di Ale.)

# ================================================================== X. guasti messi apposta
print("X. Guasti messi apposta")
vero_cs = HC.clamp_safe
HC.clamp_safe = lambda prof, x, y, ctl=None: HC.clamp_to_bed(prof, x, y)
pts_g, _ = mosaico(p300)
ac_g = CAM.AutoCam(Scheda(), Camera(), p300, grid_n=5, method="photo")
g9 = ac_g._sicuro(285.0, 285.0)
g8 = HU.HeadCameraCard._go(card, (295.0, 290.0), "prova", safe=True)
HC.clamp_safe = vero_cs
check("X1 guasto «si taglia sul bordo del piano invece che sulla zona sicura»: 5a, 9a e 8c se ne accorgono",
      max(y for _, y in pts_g) > 268.0 and g9[1] > 268.0 and g8[1] > 268.0, (max(y for _, y in pts_g), g9, g8))
vera_sa = HC.start_area
HC.start_area = lambda prof, ctl=None: (0.0, 0.0, prof.bed_x, prof.bed_y)
s_g, _ = HC.calibration_start((nx + 3.0, 60.0), (nx - 10.0, 0.0), (ray.bed_x, ray.bed_y),
                              margin=HC.START_MARGIN + 60, safe=HC.safe_margin(ray), area=HC.start_area(ray, Scheda()))
HC.start_area = vera_sa
check("X2 guasto «area ammessa = piano intero»: 8a se ne accorge", s_g is not None and s_g[0] > sb[2] + 1e-6, s_g)
vero_check = CAM.AutoCam._check


def check_vecchio(self):
    if getattr(self.ctl, "reboots", 0) != self._reboots0:
        raise CAM.BoardRebooted()
    return vero_check(self)


CAM.AutoCam._check = check_vecchio
try:
    CAM.AutoCam._check(seq)
    g7 = None
except CAM.BoardRebooted:
    g7 = "RIAVVIO"
except RuntimeError as exc:
    g7 = str(exc)
CAM.AutoCam._check = vero_check
seq.ctl.reboots, seq.ctl.last_status = 1, {"state": "Idle"}
seq.ctl._last_alarm = (1, time.time())
seq._t_start = time.time() - 5
CAM.AutoCam._check = check_vecchio
try:
    CAM.AutoCam._check(seq)
    g7 = None
except CAM.BoardRebooted:
    g7 = "RIAVVIO"
except RuntimeError as exc:
    g7 = str(exc)
CAM.AutoCam._check = vero_check
check("X3 guasto «prima il riavvio, poi l'allarme»: 7b se ne accorge", g7 == "RIAVVIO", g7)
HC.HeadMosaicJob.incide = True
g11 = messaggio(mos)
HC.HeadMosaicJob.incide = False
check("X4 guasto «il mosaico segnato come procedura che incide»: 11a se ne accorge", "dischi" in g11, g11)
print(f"\n{sum(results)}/{len(results)} superati", flush=True)
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
