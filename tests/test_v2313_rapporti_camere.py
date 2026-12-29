# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.13 — Rapporti del 6/12/2026: foto intatte nei rapporti (con il consenso), misure complete della calibrazione della camera della testa, calibrazioni del piano sbagliate rifiutate, camera non montata sulla testa, apertura della camera senza fermare la finestra, motivo degli aggiornamenti che non arrivano

A. Rapporto: le immagini della diagnostica entrano byte per byte (prima arrivavano rovinate), solo se la persona lo
   sceglie; i registri non perdono il posto; elenco con le impronte; foto scelte dalla persona, rimpicciolite.
B. Camera della testa: le misure di una calibrazione che si ferma presto restano nel file; miniature delle foto.
C. Camera del piano: una calibrazione «puntino laser» con un errore enorme non si tiene; una già salvata si segnala.
D. Camera non montata sulla testa: spostando la testa l'immagine non si muove → nota nel messaggio di errore.
E. Apertura lunga di una camera: la finestra continua a girare, clic e tasti aspettano, una sola apertura per camera.
F. Aggiornamenti: tipo di errore di rete, messaggi diversi, nuovi tentativi, riga di stato nel rapporto.
G. Avvio: nel registro dei crash l'interfaccia e la disposizione salvata con cui si apre la finestra.
H. Traduzioni nuove in cinque lingue, con gli stessi segnaposto.
X. Guasti messi apposta.
Uso: python tests/test_v2313_rapporti_camere.py [classica|banco]
"""
import hashlib
import io
import json
import os
import re
import socket
import ssl
import sys
import tempfile
import threading
import time
import types
import urllib.error
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_UPDATE_MODE"] = "installer"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication([])
from freelasercut import camera as cam  # noqa: E402
from freelasercut import camera_calib as cc  # noqa: E402
from freelasercut import diag, startup_guard, updater  # noqa: E402
from freelasercut import head_camera as hc  # noqa: E402
from freelasercut import head_grid as hg  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402

DIAG = diag.diag_dir()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def clean_diag():
    for f in os.listdir(DIAG):
        os.remove(os.path.join(DIAG, f))


def put(name, data, age=0.0):
    p = os.path.join(DIAG, name)
    with open(p, "wb") as fh:
        fh.write(data)
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def report(**kw):
    path = os.path.join(TMP, f"r{len(results)}.zip")
    names = diag.make_report(path, **kw)
    z = zipfile.ZipFile(path)
    return names, {n: z.read(n) for n in z.namelist()}


def jpg(w=64, h=48, seed=1):
    rng = np.random.default_rng(seed)
    ok, buf = cv2.imencode(".jpg", rng.integers(0, 255, (h, w, 3), dtype=np.uint8))
    return buf.tobytes()


# ------------------------------------------------------------ A. il rapporto
ALL = bytes(range(256)) * 8  # tutti i valori di byte: letti come testo si rovinano
J1, P1 = b"\xff\xd8\xff\xe0" + ALL, b"\x89PNG\r\n\x1a\n" + ALL


def a_images(make=report):
    clean_diag()
    put("fiamma-20261206-161210.jpg", J1)
    put("prova.png", P1)
    put("comunicazione-1-errore.log", "riga é\n".encode())
    names, files = make(images=True)
    return (files.get("diagnostica/fiamma-20261206-161210.jpg") == J1 and files.get("diagnostica/prova.png") == P1
            and files.get("diagnostica/comunicazione-1-errore.log") == "riga é\n".encode()), files


ok, files = a_images()
check("A1 jpg e png della diagnostica nel rapporto identici byte per byte", ok)
names, files = report()
check("A2 senza la scelta della persona le foto non entrano, e l'elenco lo dice",
      not any(n.endswith((".jpg", ".png")) for n in files)
      and b"fiamma-20261206-161210.jpg" in files["contenuto.txt"] and b"non richieste" in files["contenuto.txt"])
lines = files["contenuto.txt"].decode().splitlines()
rows = [ln.split(" · ") for ln in lines[1:] if ln.count(" · ") == 2]
check("A3 contenuto.txt: nome, byte e SHA-256 giusti per ogni file",
      len(rows) == len(files) - 1 and all(int(b) == len(files[n]) and h == sha(files[n]) for n, b, h in rows),
      str(len(rows)))

clean_diag()
for i in range(14):
    put(f"comunicazione-202612{i:02d}-errore.log", f"registro {i}\n".encode(), age=1000 - i)
for i in range(6):
    put(f"fiamma-{i}.jpg", jpg(seed=i), age=100 - i)
names, files = report(images=True)
logs = sorted(n for n in files if n.endswith(".log") and n.startswith("diagnostica/"))
check("A4 i registri non perdono il posto per le foto: gli ultimi 10 registri e le 6 foto",
      len(logs) == diag.KEEP_FILES and logs[-1].endswith("20261213-errore.log") and logs[0].endswith("20261204-errore.log")
      and sum(n.endswith(".jpg") for n in files) == 6, str(logs))

clean_diag()
big = os.urandom(1024 * 1024)
for i in range(5):
    put(f"grande-{i}.jpg", b"\xff\xd8" + big, age=50 - i)  # la più nuova è grande-4
names, files = report(images=True)
got = sorted(n for n in files if n.endswith(".jpg"))
tot = sum(len(files[n]) for n in got)
txt = files["contenuto.txt"].decode()
check("A5 limite di 3 MB: entrano le più nuove, le altre sono elencate come non allegate",
      got == ["diagnostica/grande-3.jpg", "diagnostica/grande-4.jpg"] and tot <= diag.IMAGES_MAX_BYTES
      and all(f"grande-{i}.jpg · non allegata" in txt for i in range(3)), f"{got} {tot}")

clean_diag()
put("strano.bin", b"\x00\x01")
put("ok.jpg", J1)
os.chmod(os.path.join(DIAG, "ok.jpg"), 0o644)
names, files = report(images=True)
check("A6 un file di un tipo non previsto resta fuori ed è elencato",
      "diagnostica/strano.bin" not in files and b"strano.bin" in files["contenuto.txt"] and "diagnostica/ok.jpg" in files)

ph = os.path.join(TMP, "telefono.jpg")
cv2.imwrite(ph, np.full((3000, 4000, 3), 120, np.uint8))
txtfile = os.path.join(TMP, "non-foto.jpg")
open(txtfile, "w").write("non sono una foto")
shots = diag.user_photos([ph, txtfile, ph, ph, ph])
dec = [cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR) for b in shots]
check("A7 foto della persona: al più 3, rimpicciolite a 1600 px, un file che non è una foto si salta",
      len(shots) == 2 and all(d is not None and max(d.shape[:2]) == diag.PHOTO_SIDE for d in dec),
      str([None if d is None else d.shape for d in dec]))
small = os.path.join(TMP, "piccola.png")
cv2.imwrite(small, np.full((300, 400, 3), 50, np.uint8))
d0 = cv2.imdecode(np.frombuffer(diag.user_photos([small])[0], np.uint8), cv2.IMREAD_COLOR)
check("A8 una foto piccola non si ingrandisce", d0.shape[:2] == (300, 400))
names, files = report(attach=[ph, small])
check("A9 le foto scelte entrano come foto-1.jpg, foto-2.jpg", "foto-1.jpg" in files and "foto-2.jpg" in files
      and "foto-3.jpg" not in files)

qs = QSettings(os.environ["FLC_SETTINGS_INI"], QSettings.IniFormat)
qs.setValue("update_check", "true")
qs.setValue("update_fail_time", time.time())
qs.setValue("update_fail_text", "Non riesco a collegarmi a GitHub (prova)")
qs.sync()
line = updater.status_text(qs)
check("A10 riga degli aggiornamenti: modo, automatico, ultimo esito non riuscito con il motivo",
      "modo installer" in line and "automatico sì" in line and "ultimo non riuscito" in line and "(prova)" in line, line)
names, files = report()
check("A11 la riga degli aggiornamenti è in sistema.txt", b"Aggiornamenti: modo installer" in files["sistema.txt"])

from freelasercut.ui import dialogs_report as dr  # noqa: E402

Dlg = [c for c in vars(dr).values() if isinstance(c, type) and hasattr(c, "build") and hasattr(c, "add_photos")][0]
win = types.SimpleNamespace(comm_log=None, crumbs=[], profile=None)


def dialog():
    try:
        return Dlg(None)
    except TypeError:
        return Dlg(win)


try:
    clean_diag()
    d1 = dialog()
    hidden = d1.with_images.isHidden()
    put("fiamma-x.jpg", J1)
    d2 = dialog()
    shown, unchecked = not d2.with_images.isHidden(), not d2.with_images.isChecked()
    z0 = zipfile.ZipFile(d2.build(os.path.join(TMP, "d0.zip"))).namelist()
    d2.with_images.setChecked(True)
    d2.add_photos([ph, small, ph, small, txtfile])
    z1 = zipfile.ZipFile(d2.build(os.path.join(TMP, "d1.zip")))
    check("A12 finestra del rapporto: casella delle foto solo se ce ne sono, non spuntata; spuntata le allega",
          hidden and shown and unchecked and "diagnostica/fiamma-x.jpg" not in z0
          and z1.read("diagnostica/fiamma-x.jpg") == J1, f"{hidden} {shown} {unchecked}")
    check("A13 «Aggiungi foto…»: al più 3, poi il pulsante si spegne",
          len(d2.photos) == 3 and not d2.b_photo.isEnabled() and "foto-1.jpg" in z1.namelist())
except Exception as exc:  # noqa: BLE001
    check("A12-A13 finestra del rapporto", False, repr(exc))

# ------------------------------------------------------------ B. misure della camera della testa
mf = os.path.join(TMP, "misure.json")
early = {"mm_per_px": np.float64(0.114), "frame_size": (1280, 720), "bed": (130.0, 140.0), "mark": (64.2, 60.6),
         "phase": "cartone", "view_mm": (145.7, 82.0), "plan_size": (120.0, 62.4), "grid_dots": 72, "pitch": 12.0,
         "heads": [(np.float64(60.1), np.float64(85.6))], "usable": [0, 1, 2],
         "cover": [[4.2, 29.4, "fuori"], [124.2, 29.4, "scoperto", 80.0, 30.0, 120.0, 4.0]],
         "provisional": object()}
hg.save_measures(early, "il cartone non copre", kept=False, path=mf)
m = json.load(open(mf, encoding="utf-8"))
check("B1 calibrazione fermata al controllo del cartone: misura dell'immagine, fase, posizioni e angoli nel file",
      m.get("immagine") == [1280, 720] and m.get("phase") == "cartone" and m.get("bed") == [130.0, 140.0]
      and m.get("cover", [[]])[1][2] == "scoperto" and m.get("usable") == [0, 1, 2] and "provisional" not in m, str(m))
late = dict(early, phase="calcolo", seen=[0.9, 0.9, 0.9, 0.6, 0.62, 0.85, 0.85, 0.9], seen_before_occluded=[0.7] * 8,
            occluded=[(288.0, 0.0, 992.0, 324.0)], detected=[60] * 8, shot_kinds=["first"] * 8,
            shot_heads=[(1.0, 2.0)] * 8, photos=8)
hg.save_measures(late, "in troppe foto mancano puntini", path=mf)
m = json.load(open(mf, encoding="utf-8"))
check("B2 calibrazione fallita al conteggio: visti per foto (prima e dopo le zone coperte), zone coperte, posizioni",
      m.get("seen", [])[3] == 0.6 and m.get("occluded") == [[288.0, 0.0, 992.0, 324.0]]
      and len(m.get("shot_heads", [])) == 8 and m.get("seen_before_occluded") == [0.7] * 8)
src = open(os.path.join(ROOT, "freelasercut", "head_grid.py"), encoding="utf-8").read()
cal = src[src.index("    def _calibrate(self):"):src.index("    def _p(self, i, n, text):")]
check("B3 la misura dell'immagine si segna prima del controllo della luce (prima: solo a calcolo finito)",
      cal.index("frame_size=tuple(size)") < cal.index("light_check("))
model = hc.HeadModel(np.eye(2) * 0.1, (0.0, 0.0), (640, 360))
X = np.array([[0.0, 0.0], [5.0, 0.0], [0.0, 5.0]])
frame = np.full((360, 640, 3), 200, np.uint8)
dets = [np.array([[320.0, 180.0, 5.0], [370.0, 180.0, 5.0]])] * 2
shots2 = [((0.0, 0.0), frame, "first"), ((1.0, 0.0), frame[:, :, 0], "zone")]
pd = os.path.join(TMP, "mini")
os.makedirs(pd)
open(os.path.join(pd, "testa-griglia-9-vecchia.jpg"), "wb").write(b"x")
out = hg.save_shot_pictures(shots2, dets, [{0: 0, 1: 1}, {0: 0}], model, X, [(0, 0, 64, 64)], folder=pd)
imgs = [cv2.imread(p) for p in out]
check("B4 miniature delle foto della griglia: una per foto, larghe 480, leggibili; via quelle di prima",
      len(out) == 2 and all(i is not None and i.shape[1] == 480 for i in imgs)
      and sorted(os.listdir(pd)) == ["testa-griglia-1-first.jpg", "testa-griglia-2-zone.jpg"], str(os.listdir(pd)))
check("B5 nelle miniature i puntini riconosciuti sono segnati in rosso",
      imgs[0] is not None and int(imgs[0][135, 240, 2]) > 180 and int(imgs[0][135, 240, 1]) < 90,
      str(None if imgs[0] is None else imgs[0][135, 240]))
check("B6 un errore nelle miniature non ferma niente", hg.save_shot_pictures(None, None, None, None, None, folder=pd) == [])


# ------------------------------------------------------------ C. calibrazione del piano
class Mdl:
    def __init__(self, rms):
        self.rms_mm, self.max_mm, self.created = rms, rms * 3, "2026-12-05 18:32"


check("C1 errore sensato: 0, 1,5 e 5 mm sì; 5,1, 1653, NaN, infinito, negativo e non numerico no",
      all(cam.spot_usable(Mdl(v)) for v in (0.0, 1.5, 5.0))
      and not any(cam.spot_usable(Mdl(v)) for v in (5.1, 1653.0, float("nan"), float("inf"), -1.0))
      and not cam.spot_usable(types.SimpleNamespace(rms_mm="x")) and not cam.spot_usable(None))
check("C2 il numero scritto nei messaggi è sempre finito", cam.shown_error_mm(Mdl(float("nan"))) == 9999.0
      and cam.shown_error_mm(Mdl(1653.4)) == 1653.4 and cam.shown_error_mm(Mdl(1e9)) == 9999.0)


def spot_cal(rms, method="spot"):
    notes = []
    ac = types.SimpleNamespace()
    ac._result_text = lambda *a: cam.AutoCam._result_text(ac, *a)
    ac._note = lambda t: cam.AutoCam._note(ac, t)
    ac.profile = types.SimpleNamespace(bed_x=410.0, bed_y=380.0)
    ac.grid_n, ac.method, ac.used_method, ac.visible = 5, method, None, None
    ac.cam = types.SimpleNamespace(size=(1280, 960))
    ac.ctl = types.SimpleNamespace(note=types.SimpleNamespace(emit=notes.append))
    ac._spot_method = lambda grid: [((i, i), (i, i)) for i in range(25)]
    ac._sequential_method = lambda: (_ for _ in ()).throw(KeyboardInterrupt("bersaglio"))
    real = cc.fit_with_validation
    cc.fit_with_validation = lambda *a, **k: Mdl(rms)
    try:
        model, msg = cam.AutoCam._calibrate(ac)
    except KeyboardInterrupt:
        model, msg = "bersaglio", ""
    finally:
        cc.fit_with_validation = real
    return model, msg, notes


def c_spot():
    m1, t1, n1 = spot_cal(1653.0)
    m2, t2, _n = spot_cal(3.0)
    m3, _t, _n = spot_cal(1.0)
    m4, _t, _n = spot_cal(3.0, "auto")
    return (m1 is None and "1653 mm" in t1 and "bersaglio inciso" in t1 and len(n1) == 1
            and isinstance(m2, Mdl) and isinstance(m3, Mdl) and m4 == "bersaglio"), t1


ok, t1 = c_spot()
check("C3 «puntino laser» scelto a mano: 1653 mm rifiutato con il motivo, 3 mm e 1 mm tenuti; in automatico 3 mm "
      "passa al bersaglio come prima", ok, t1)
psrc = open(os.path.join(ROOT, "freelasercut", "camera_panel.py"), encoding="utf-8").read()
st = psrc[psrc.index("    def update_state(self):"):psrc.index("    def _target_load(self):")]
check("C4 pannello: una calibrazione salvata non affidabile non è mostrata come «✓ Calibrata»",
      st.index("spot_usable(m)") < st.index("✓ Calibrata il") and "non è affidabile" in st)

# ------------------------------------------------------------ D. camera non montata sulla testa
rng = np.random.default_rng(7)
TEX = cv2.GaussianBlur(rng.integers(0, 255, (2000, 2600), dtype=np.uint8), (0, 0), 3)
TEX = cv2.normalize(TEX, None, 0, 255, cv2.NORM_MINMAX)


def head_cal(kind, px_per_mm=8.0):
    """kind: «testa» l'immagine segue la testa; «fissa» non si muove; «liscio» materiale senza trama."""
    h = types.SimpleNamespace()
    h.still_hint = lambda: hc.HeadCalibration.still_hint(h)
    h._still, h.pos = False, np.array([60.0, 60.0])
    h.profile = types.SimpleNamespace(bed_x=130.0, bed_y=140.0)

    def go(x, y):
        h.pos = np.array([float(x), float(y)])
        return h.pos.copy()

    def shot(n=3, settle=4.0):
        if kind == "liscio":
            f = np.full((720, 1280), 128, np.uint8)
        else:
            d = (h.pos - 60.0) * px_per_mm if kind == "testa" else np.zeros(2)
            x0, y0 = int(round(600 + d[0])), int(round(600 + d[1]))
            f = TEX[y0:y0 + 720, x0:x0 + 1280]
        return [f.copy() for _ in range(n)]

    h._go_to, h._shot = go, shot
    h._inside = lambda L, dx, dy: (dx, dy)
    M = hc.HeadCalibration._texture_matrix(h, np.array([60.0, 60.0]), (1280, 720))
    return h, M


def d_still():
    a, Ma = head_cal("testa")
    b, _Mb = head_cal("fissa")
    c, Mc = head_cal("liscio")
    scale = None if Ma is None else float(np.sqrt(abs(np.linalg.det(Ma))))
    return (not a._still and scale is not None and abs(scale - 0.125) < 0.01 and b._still and not c._still
            and Mc is None), (a._still, scale, b._still, c._still)


ok, info = d_still()
check("D1 immagine che segue la testa: scala 0,125 mm/pixel e nessuna nota; immagine ferma: riconosciuta; materiale "
      "liscio: nessun giudizio", ok, str(info))
slow, _M = head_cal("testa", px_per_mm=1.0)  # 1 mm per pixel: la più larga che si possa immaginare su una testa
check("D2 una camera della testa molto larga (1 mm per pixel) non è scambiata per fissa", not slow._still)
fixed, _M = head_cal("fissa")
ended = []
fixed._safe_off = lambda: None
fixed._note = lambda t: ended.append(("nota", t))
fixed._fine = lambda model, msg: ended.append(("fine", model, msg))
fixed._calibrate = lambda: (_ for _ in ()).throw(RuntimeError("l'immagine è troppo scura"))
hc.HeadCalibration._run(fixed)
moving, _M = head_cal("testa")
ended2 = []
moving._safe_off = lambda: None
moving._note = lambda t: None
moving._fine = lambda model, msg: ended2.append(msg)
moving._calibrate = lambda: (_ for _ in ()).throw(RuntimeError("l'immagine è troppo scura"))
hc.HeadCalibration._run(moving)
msg = ended[-1][2]
check("D3 calibrazione fallita con l'immagine ferma: il messaggio spiega che non è una camera della testa",
      "troppo scura" in msg and "Telecamera del piano" in msg and "6 mm" in msg
      and "immagine ferma" in ended[-2][1], msg)
check("D4 calibrazione fallita con una vera camera della testa: messaggio come prima, senza la nota",
      ended2 == ["Calibrazione interrotta: l'immagine è troppo scura"], str(ended2))
check("D5 una calibrazione che non ha fatto la prova della trama non aggiunge note",
      hg.HeadGridCalibration.still_hint(types.SimpleNamespace()) == "")

# ------------------------------------------------------------ E. apertura lunga di una camera
REAL_OPEN = cam.open_capture


def slow_open(seconds, fail=False, log=None):
    def f(index, **kw):
        if log is not None:
            log.append((index, threading.current_thread().name, set(cam.OPENING)))
        time.sleep(seconds)
        if fail:
            raise OSError("camera rotta")
        return ("cap", "modo", None, False)
    return f


def e_patient(seconds=1.2, inline=False):
    """-> (risultato, intervallo più lungo fra due giri della finestra, clic arrivati durante l'apertura, registro)"""
    log, ticks, clicks = [], [], []
    btn = QPushButton("x")
    btn.resize(80, 30)
    btn.show()
    btn.clicked.connect(lambda: clicks.append(time.time()))
    t = QTimer()
    t.setInterval(10)
    t.timeout.connect(lambda: ticks.append(time.time()))
    t.start()
    for _ in range(5):
        app.processEvents()
        time.sleep(0.01)
    cam.open_capture = slow_open(seconds, log=log)
    if inline:
        os.environ["FLC_CAMERA_OPEN_INLINE"] = "1"

    def click():
        for typ in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            app.postEvent(btn, QMouseEvent(typ, QPoint(10, 10), btn.mapToGlobal(QPoint(10, 10)), Qt.LeftButton,
                                           Qt.LeftButton, Qt.NoModifier))

    QTimer.singleShot(300, click)
    t0 = time.time()
    try:
        res = cam.open_patient(0, warm=1.0)
    finally:
        cam.open_capture = REAL_OPEN
        os.environ.pop("FLC_CAMERA_OPEN_INLINE", None)
    t1 = time.time()
    during = [x for x in ticks if t0 <= x <= t1]
    gaps = np.diff([t0] + during + [t1])
    clicks_during = len(clicks)
    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)
    t.stop()
    btn.close()
    return res, float(gaps.max()), clicks_during, len(clicks), log


res, gap, cd, ca, log = e_patient()
check("E1 apertura di 1,2 s chiesta dal filo della finestra: la finestra gira (mai ferma più di 0,4 s) e il "
      "risultato torna a chi l'ha chiesta", res == ("cap", "modo", None, False) and gap < 0.4, f"{gap:.2f}")
check("E2 l'apertura avviene in un filo a parte, con la camera segnata «in apertura»",
      log and log[0][1] == "flc-apre-camera" and log[0][2] == {0} and not cam.OPENING, str(log))
flags = []
real_pe = app.processEvents
app.processEvents = lambda *a: (flags.append(a), real_pe(*a))[1]
cam.open_capture = slow_open(0.5)
cam.open_patient(5)
cam.open_capture = REAL_OPEN
app.processEvents = real_pe
from PySide6.QtCore import QEventLoop  # noqa: E402
check("E3 durante l'apertura la finestra si ridisegna ma clic e tasti aspettano (ExcludeUserInputEvents)",
      flags and all(a and a[0] == QEventLoop.ExcludeUserInputEvents for a in flags), str(flags[:2]))
ticks = []
tq = QTimer()
tq.setInterval(5)
tq.timeout.connect(lambda: ticks.append(1))
tq.start()
cam.open_capture = slow_open(0.05)
r = cam.open_patient(3, warm=1.0)
cam.open_capture = REAL_OPEN
n_quick = len(ticks)
tq.stop()
check("E4 un'apertura veloce resta com'era: nessun giro della finestra in mezzo", r[0] == "cap" and n_quick == 0,
      str(n_quick))
cam.open_capture = slow_open(0.4, fail=True)
try:
    cam.open_patient(1, warm=1.0)
    err = None
except OSError as exc:
    err = str(exc)
cam.open_capture = REAL_OPEN
check("E5 l'errore dell'apertura torna a chi l'ha chiesta e la camera non resta «in apertura»",
      err == "camera rotta" and not cam.OPENING, str(err))
cam.OPENING.add(2)
try:
    cam.open_patient(2)
    twice = False
except RuntimeError:
    twice = True
opened = []
cam.open_capture = lambda i, **kw: (opened.append(i), (None, "", None, True))[1]
cam.list_cameras(max_index=4)
cam.open_capture = REAL_OPEN
cam.OPENING.discard(2)
check("E6 la stessa camera non si apre due volte: richiesta doppia rifiutata, la ricerca la salta",
      twice and 2 not in opened and 0 in opened, str(opened))
box = {}
cam.open_capture = slow_open(0.3, log=(lg := []))
th = threading.Thread(target=lambda: box.update(r=cam.open_patient(4)), name="altro-filo")
th.start()
th.join()
cam.open_capture = REAL_OPEN
check("E7 chiesta da un altro filo l'apertura resta dov'è", lg and lg[0][1] == "altro-filo" and box.get("r"))
csrc = open(os.path.join(ROOT, "freelasercut", "camera.py"), encoding="utf-8").read()
body = csrc[csrc.index("class CameraSource("):csrc.index("    def _lock_focus(")]  # 1.0: con _apri_testa
check("E8 la camera USB si apre sempre con open_patient (pannello, finestra della testa, calibrazione)",
      body.count("open_patient(") >= 5 and "open_capture(" not in body.replace("(vedi open_capture)", ""))

# ------------------------------------------------------------ F. aggiornamenti
U = urllib.error.URLError
kinds = {"nome": U(socket.gaierror(11001, "getaddrinfo failed")),
         "certificato": U(ssl.SSLCertVerificationError(1, "certificate verify failed")),
         "tempo": U(TimeoutError("timed out")), "rifiutato": U(ConnectionRefusedError(111, "refused")),
         "altro": U("boh")}
check("F1 tipo dell'errore di rete riconosciuto", all(updater.net_kind(e) == k for k, e in kinds.items())
      and updater.net_kind(TimeoutError()) == "tempo" and updater.net_kind(U("ssl: certificate")) == "certificato",
      str({k: updater.net_kind(e) for k, e in kinds.items()}))
msgs = {k: str(updater._net_error(e)) for k, e in kinds.items()}
check("F2 un messaggio diverso per ogni tipo, sempre con che cosa fare",
      len(set(msgs.values())) == 5 and "antivirus" in msgs["certificato"] and "data e ora" in msgs["certificato"]
      and "indirizzo" in msgs["nome"] and "in tempo" in msgs["tempo"] and "rifiutato" in msgs["rifiutato"]
      and all("sito" in msgs[k] for k in ("certificato", "nome", "tempo", "rifiutato"))
      and "connessione a internet" in msgs["altro"], str(msgs))
REL = {"tag_name": "v9.9.9", "name": "v9.9.9", "body": "", "assets": [
    {"name": "FreeLaserCut-9.9.9-Setup.exe", "browser_download_url": updater.DOWNLOAD_PREFIX + "v9.9.9/a.exe", "size": 5},
    {"name": "SHA256SUMS.txt", "browser_download_url": updater.DOWNLOAD_PREFIX + "v9.9.9/SHA256SUMS.txt", "size": 5}]}


def fetch(fails, exc=None):
    calls, waits = [], []

    def req(url, timeout, accept="x"):
        calls.append(url)
        if len(calls) <= fails:
            raise exc or urllib.error.HTTPError(url, 503, "occupato", None, None)
        return io.BytesIO(json.dumps(REL).encode())

    real = updater._request
    updater._request = req
    try:
        rel = updater.fetch_latest(1.0, wait=waits.append)
        return rel, len(calls), waits, None
    except updater.UpdateError as e:
        return None, len(calls), waits, str(e)
    finally:
        updater._request = real


def f_retry():
    r0 = fetch(0)
    r2 = fetch(2)
    r3 = fetch(3)
    r404 = fetch(3, urllib.error.HTTPError("u", 404, "no", None, None))
    rdns = fetch(1, kinds["nome"])
    return (r0[0] is not None and r0[1] == 1 and r0[2] == [] and r2[0] is not None and r2[0].version == "9.9.9"
            and r2[1] == 3 and r2[2] == [2, 5] and r3[0] is None and r3[1] == 3 and "503" in r3[3]
            and r404[1] == 1 and rdns[0] is not None and rdns[1] == 2), (r0[1:], r2[1:], r3[1:], r404[1:], rdns[1:])


ok, info = f_retry()
check("F3 controllo: un errore passeggero si riprova (3 volte in tutto, con le attese), uno definitivo no", ok, str(info))
from freelasercut.ui import update_ui  # noqa: E402

q2 = QSettings(os.path.join(TMP, "agg.ini"), QSettings.IniFormat)
um = types.SimpleNamespace(busy=True, qs=q2, mode="installer", _error=lambda *a: None, release=None)
update_ui.UpdateManager._on_checked(um, None, "GitHub non ha risposto in tempo (prova)", False)
s1 = updater.status_text(q2)
update_ui.UpdateManager._on_checked(um, None, None, False)
s2 = updater.status_text(q2)
check("F4 l'esito del controllo resta nelle impostazioni: il fallimento con il motivo, poi cancellato da uno riuscito",
      "ultimo non riuscito" in s1 and "in tempo (prova)" in s1 and "non riuscito" not in s2 and "ultimo riuscito" in s2,
      s1 + " | " + s2)
os.environ["FLC_UPDATE_MODE"] = "manual"
s3 = updater.status_text(q2)
os.environ["FLC_UPDATE_MODE"] = "installer"
check("F5 la riga dice quando la copia non può aggiornarsi da sola (modo manual)", "modo manual" in s3, s3)
check("F6 un errore nella lettura dello stato non ferma il rapporto",
      updater.status_text(types.SimpleNamespace(value=lambda *a: 1 / 0)).startswith("Aggiornamenti: stato non letto"))

# ------------------------------------------------------------ G. avvio
import freelasercut.ui.banco  # noqa: E402,F401

qs.setValue("win_geom", b"x" * 66)
qs.setValue("win_state_v5", b"y" * 300)
qs.sync()
wl = startup_guard.window_line()
check("G1 riga dell'apertura della finestra: interfaccia, misure della disposizione salvata (non il contenuto), schermi",
      f"interfaccia {UI}" in wl and "win_geom=66" in wl and "win_state_v5=300" in wl and "schermi:" in wl
      and "xxxx" not in wl, wl)
fake = io.StringIO()
old_f = startup_guard._state["fault"]
startup_guard._state["fault"] = fake
startup_guard.note_window()
startup_guard._state["fault"] = None
startup_guard.note_window()  # senza registro: niente errore
closed = io.StringIO()
closed.close()
startup_guard._state["fault"] = closed
startup_guard.note_window()
startup_guard._state["fault"] = old_f
check("G2 la riga finisce nel registro dei crash; senza registro o con il registro chiuso non succede niente",
      fake.getvalue().startswith("apertura della finestra: interfaccia") and fake.getvalue().endswith("\n"))
gsrc = open(os.path.join(ROOT, "freelasercut", "startup_guard.py"), encoding="utf-8").read()
stg = gsrc[gsrc.index("def stage(key):"):gsrc.index("def window_line():")]
check("G3 si scrive nella fase «apri», subito prima di aprire la finestra", 'if key == "apri":' in stg
      and "note_window()" in stg)

# ------------------------------------------------------------ H. traduzioni
NEW = ["Aggiungi foto…", "Immagini", "Apro la telecamera…", "la camera {0} si sta già aprendo",
       "Aggiungi le foto della camera salvate da FreeLaserCut (guardia fiamme, calibrazioni): {0}",
       "Fino a 3 foto tue (per esempio del pezzo o della macchina): entrano nel rapporto rimpicciolite"]
for path in ("camera.py", "camera_panel.py", "head_camera.py", "updater.py", os.path.join("ui", "dialogs_report.py")):
    text = open(os.path.join(ROOT, "freelasercut", path), encoding="utf-8").read()
    for m_ in re.finditer(r'tr\(\s*((?:"(?:[^"\\]|\\.)*"\s*)+)', text):
        key = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m_.group(1))).replace('\\n', "\n").replace('\\"', '"')
        if any(w in key for w in ("puntino laser l'errore", "sbaglia di circa", "l'immagine della camera non si è mossa",
                                  "in modo sicuro", "non trova l'indirizzo", "non ha risposto in tempo",
                                  "è stato rifiutato", "salvo le immagini che scegli tu")):
            NEW.append(key)
NEW = sorted(set(NEW))
miss = []
for lang in ("en", "es", "fr", "pt", "de"):
    d = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    for k in NEW:
        v = d.get(k)
        if not v or v == k and k != "Images" or sorted(re.findall(r"\{[^}]*\}", v)) != sorted(re.findall(r"\{[^}]*\}", k)):
            miss.append((lang, k[:40]))
check("H1 le 14 frasi nuove sono tradotte in inglese, spagnolo, francese, portoghese e tedesco, con gli stessi "
      "segnaposto", len(NEW) == 14 and not miss, f"{len(NEW)} {miss[:4]}")

# ------------------------------------------------------------ X. guasti messi apposta
real = diag.diag_images


def as_text(folder, names_, **kw):  # com'era prima: le immagini lette come testo
    return [(n, open(os.path.join(folder, n), encoding="utf-8", errors="replace").read().encode()) for n in names_], {}


diag.diag_images = as_text
bad, _f = a_images()
diag.diag_images = real
check("X1 guasto: immagini lette come testo → la prova A1 se ne accorge", not bad)
real = cam.spot_usable
cam.spot_usable = lambda m_: True
bad, _t = c_spot()
cam.spot_usable = real
check("X2 guasto: errore mai controllato → la prova C3 se ne accorge", not bad)
real = hc.STILL_PX
hc.STILL_PX = 0.0
bad, _i = d_still()
hc.STILL_PX = real
check("X3 guasto: soglia dell'immagine ferma azzerata → la prova D1 se ne accorge", not bad)
hc.STILL_PX = 1e9
wide, _M = head_cal("testa", px_per_mm=1.0)
hc.STILL_PX = real
check("X4 guasto: tutte le camere giudicate ferme → la prova D2 se ne accorge", wide._still)
res, gap, cd, ca, log = e_patient(inline=True)
check("X5 guasto: apertura rimessa nel filo della finestra → le prove E1 ed E2 se ne accorgono",
      gap > 0.9 and log[0][1] != "flc-apre-camera", f"{gap:.2f}")
real = updater.RETRIES
updater.RETRIES = 1
bad, _i = f_retry()
updater.RETRIES = real
check("X6 guasto: nessun nuovo tentativo → la prova F3 se ne accorge", not bad)

print(f"\n{sum(results)}/{len(results)} verifiche superate")
sys.exit(0 if all(results) else 1)
