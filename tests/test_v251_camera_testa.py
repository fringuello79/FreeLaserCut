# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.1: camera della testa.

A. Telecamera USB che smette di mandare fotogrammi (rapporto B02E): si riapre da sola, poche volte, solo se è ancora
   lei e con la stessa inquadratura; lo si legge nel registro.
B. Foto a mosaico con la telecamera ferma: la testa non parte, o si ferma; mai un'immagine di sole righe.
C. Vista della testa: avviso e «Riapri la telecamera»; mai durante una calibrazione.
D. «Mostra il disegno»: stesse linee di prima, ma lette una volta sola.
E. Conti dell'autocalibrazione con un lavoro, su foto finte con una lente misurata su una camera vera.
F. Procedura intera sul simulatore: laser mai acceso, testa nella zona sicura e di nuovo al suo posto, la calibrazione
   cambia solo se la persona dice di sì e si può tornare indietro.
X. Guasti messi apposta: ogni protezione tolta deve far fallire il suo controllo.
Uso: python tests/test_v251_camera_testa.py [banco]"""
import math
import os
import sys
import tempfile
import threading
import time

BANCO = "banco" in sys.argv[1:]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["FLC_UI"] = "banco" if BANCO else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE", "FLC_NO_CAMERA_SEARCH"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import admin, camera, head_autocal as HA, head_camera as hc, head_grid as hg  # noqa: E402
from freelasercut import head_camera_ui as hcu  # noqa: E402
from freelasercut.core import autocal_camera_testa as AT  # noqa: E402
from freelasercut.ui import autocal_testa_ui as ATU, main_window  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)
    return bool(cond)


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def until(f, s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        if f():
            return True
        time.sleep(0.01)
    return bool(f())


# ------------------------------------------------------------------ A. telecamera che si ferma
class Cap:
    """Una cattura finta: manda fotogrammi finché «viva»; poi la lettura fallisce, come cap.read() su Linux."""

    tutte = []

    def __init__(self, size=(640, 480)):
        self.size, self.viva, self.chiusa, self.letture_dopo = size, True, False, 0
        Cap.tutte.append(self)

    def read(self):
        time.sleep(0.01)
        if self.chiusa:
            self.letture_dopo += 1
            return False, None
        if not self.viva:
            return False, None
        f = np.random.default_rng(int(time.time() * 1000) % 9999).integers(60, 200, (self.size[1], self.size[0], 3))
        return True, f.astype(np.uint8)

    def set(self, *_a):
        return True

    def get(self, *_a):
        return -1

    def isOpened(self):
        return not self.chiusa

    def release(self):
        self.chiusa = True


apri = {"size": (640, 480), "ok": True, "modo": "any", "n": 0}
chi = {"id": "porta 1|camera A"}


def finta_apertura(index, **kw):
    apri["n"] += 1
    if not apri["ok"]:
        return None, None, None, True
    c = Cap(apri["size"])
    return c, apri["modo"], c.read()[1], False


vero = {k: getattr(camera, k) for k in ("open_capture", "open_patient", "device_identity", "cam_log", "REOPEN_AFTER",
                                        "REOPEN_WAITS", "REOPEN_AGAIN", "STALL_S", "IDLE_AFTER", "REOPEN_GOOD")}
righe = []
camera.open_capture = finta_apertura
camera.open_patient = lambda i, **kw: finta_apertura(i, **kw)
camera.device_identity = lambda i: chi["id"]
camera.cam_log = lambda t, *a, **k: righe.append(t)
camera.REOPEN_AFTER, camera.REOPEN_WAITS, camera.STALL_S, camera.REOPEN_GOOD = 0.3, (0.0, 0.3, 0.6), 0.5, 5


def nuova():
    apri.update(size=(640, 480), ok=True, modo="any", n=0)
    chi["id"] = "porta 1|camera A"
    camera.NAMES[3] = chi["id"]  # su Windows, all'apertura, vale il nome già letto dalla ricerca
    righe.clear()
    Cap.tutte.clear()
    return camera.CameraSource(3, size=(640, 480))


def chiedi(src, s):
    end = time.time() + s
    while time.time() < end:
        src.get(after=0, timeout=0.02)
        time.sleep(0.03)


s = nuova()
chiedi(s, 0.3)
prima = Cap.tutte[-1]
prima.viva = False
chiedi(s, 1.2)
check("A1 la lettura si ferma: la telecamera si chiude e si riapre da sola, e i fotogrammi tornano", s.n_reopen == 1
      and prima.chiusa and s.get(after=time.time(), timeout=1.0) is not None and s.stalled() == 0.0, (s.n_reopen, righe))
check("A2 nel registro: quanti fotogrammi, da quando è ferma, e che è stata riaperta",
      any("letture fallite" in r and "ferma da" in r for r in righe) and any("riaperta da sola" in r for r in righe), righe)
s.close()

camera.IDLE_AFTER = 0.3
s = nuova()
chiedi(s, 0.2)
time.sleep(0.9)
riposo = s.idle
Cap.tutte[-1].viva = False  # il caso di B02E: letta all'apertura, poi a riposo, e al risveglio non risponde più
chiedi(s, 1.5)
check("A3 ferma al risveglio dal riposo: si riapre lo stesso e il registro dice che è successo lì", riposo
      and s.n_reopen == 1 and any("dopo un riposo" in r for r in righe), (riposo, s.n_reopen, righe))
n = apri["n"]
time.sleep(1.0)
check("A4 a riposo, senza nessuno che la guarda, non si riapre niente", apri["n"] == n)
s.close()
camera.IDLE_AFTER = vero["IDLE_AFTER"]

s = nuova()
chiedi(s, 0.2)
chi["id"] = "porta 2|camera B"
Cap.tutte[-1].viva = False
chiedi(s, 1.6)
check("A5 con quel numero ora c'è un'altra telecamera: non si apre", s.n_reopen == 0 and apri["n"] == 1
      and any("un'altra telecamera" in r for r in righe), (apri["n"], righe))
s.close()

s = nuova()
chiedi(s, 0.2)
apri["size"] = (320, 240)
Cap.tutte[-1].viva = False
chiedi(s, 2.0)
check("A6 si riapre con un'altra risoluzione: la calibrazione non varrebbe, quindi si richiude", s.n_reopen == 0
      and all(c.chiusa for c in Cap.tutte) and any("altra inquadratura" in r for r in righe), righe)
s.close()

s = nuova()
chiedi(s, 0.2)
apri["ok"] = False
Cap.tutte[-1].viva = False
chiedi(s, 2.6)
check("A7 non si apre più: tre tentativi, poi basta, e resta segnata come ferma", apri["n"] == 4 and s.stalled() > 0,
      (apri["n"], s.stalled()))
apri["ok"] = True
camera.REOPEN_AGAIN = 0.5
chiedi(s, 1.0)
check("A8 dopo un po', se qualcuno la chiede ancora, si riprova", s.n_reopen == 1, s.n_reopen)
camera.REOPEN_AGAIN = vero["REOPEN_AGAIN"]
s.close()

s = nuova()
chiedi(s, 0.2)
Cap.tutte[-1].viva = False
lenta = threading.Event()
veloce = camera.open_capture
camera.open_capture = lambda i, **kw: (lenta.set(), time.sleep(0.6), finta_apertura(i, **kw))[2]
chiedi(s, 0.6)
lenta.wait(2.0)
s.close()  # chiusa proprio mentre si sta riaprendo
time.sleep(1.0)
camera.open_capture = veloce
check("A9 chiusa mentre si riapre: nessuna telecamera resta accesa", all(c.chiusa for c in Cap.tutte), len(Cap.tutte))
check("A10 il numero non resta segnato come «in apertura»", 3 not in camera.OPENING)
for k, v in vero.items():
    if k not in ("cam_log",):
        setattr(camera, k, v)
camera.NAMES.pop(3, None)

# ------------------------------------------------------------------ finestra e simulatore
from freelasercut.grbl import SIM_PORT  # noqa: E402

w = main_window.MainWindow()
w.resize(1300, 850)
w.show()
admin.set_unlocked(w.qs, True)
spin(0.3)
panel = w.camera
panel._watch_devices = lambda: None
card = panel.head
w.ctl.connect_port(SIM_PORT)
spin(3.0)
w.ctl.home()
until(lambda: w.ctl.homed, 20)
spin(0.5)
w.ctl.sim.speedup = 40
prof = w.profile

# una lente grandangolare misurata su una camera vera (1280 × 720, circa 0,1 mm per pixel)
SIZE = (1280, 720)
PAR = {"A": np.array([[-76.57892, -1.827811], [-1.270894, 77.491983]]), "t": np.array([3.803268, -25.092789]),
       "g": np.array([-0.017026, -0.039872]), "k1": 0.181509, "k2": 0.135874, "q": np.array([0.052928, 0.002746])}
VERO = hg.params_model(PAR, SIZE)
VERO.method, VERO.moves_with_head, VERO.quality = "grid", True, {"p95_mm": 0.27}
VERO = VERO.copy()


def urtata(gradi, dx, dy):
    m = AT._modello(AT._posa(AT._v(hg.model_params(VERO)), np.array([dx, dy, math.radians(gradi), 0.0])), VERO)
    return m


def poli(c, r, n, rot=0.0):
    a = np.linspace(0, 2 * np.pi, n + 1) + rot
    return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], 1)


def seg(*pp):
    return np.vstack([np.hstack([p[:-1], p[1:]]) for p in pp])


def targa(c):
    c = np.array(c, float)
    q = np.array([[-20, -20], [20, -20], [20, 20], [-20, 20], [-20, -20]])
    return seg(poli(c, 18, 60), poli(c + [3, 2], 9, 3, .3), poli(c + [-8, -6], 4, 5, .2), c + q, poli(c + [9, -9], 3, 40))


def sbaglio(m):
    g = np.stack([a.ravel() for a in np.meshgrid(np.linspace(60, 1220, 11), np.linspace(50, 670, 7))], 1)
    return float(np.percentile(np.hypot(*(m.img_to_bed(np.zeros(2), g) - VERO.img_to_bed(np.zeros(2), g)).T), 95))


# ------------------------------------------------------------------ B. foto a mosaico
class Foto:
    """Telecamera finta per il mosaico: dopo «buone» richieste non arriva più niente."""

    def __init__(self, buone):
        self.buone, self.chieste = buone, 0

    def frames(self, n=3, after=0.0):
        self.chieste += 1
        if self.chieste > self.buone:
            return []
        return [np.full((720, 1280, 3), 150, np.uint8)] * n


def mosaico(buone):
    pos = []
    j = hc.HeadMosaicJob(w.ctl, Foto(buone), prof, VERO, (100, 100, 330, 260))
    vai = w.ctl.goto_machine
    w.ctl.goto_machine = lambda *a, **k: (pos.append(a[:2]), vai(*a, **k))[1]
    out = {}
    j.finished.connect(lambda img, msg: out.update(img=img, msg=msg))
    j.start()
    until(lambda: "msg" in out, 90)
    w.ctl.goto_machine = vai
    return out, len(pos), j


out, mosse, j = mosaico(0)
check("B1 telecamera ferma: la testa non parte, nessuna immagine, e si dice che cosa fare", mosse == 0
      and out["img"] is None and "Riapri la telecamera" in out["msg"], (mosse, out.get("msg")))
out, mosse, j = mosaico(4)
tot = len(j.positions())
check("B2 si ferma a metà: dopo due foto mancanti la testa non continua; restano le foto fatte, con l'avviso",
      out["img"] is not None and j.mosaic.count == 3 and mosse == 2 * 5 and tot > 5 and "incompleta" in out["msg"],
      (j.mosaic.count, mosse, tot, out["msg"]))
out, mosse, j = mosaico(10 ** 6)
check("B3 telecamera a posto: tutte le foto, come prima", j.mosaic.count == tot and "incompleta" not in out["msg"]
      and out["img"] is not None, (j.mosaic.count, out["msg"]))


# ------------------------------------------------------------------ C. avviso nella vista
class Viva(camera.CameraSource):
    def __init__(self):
        self.index, self.black, self.mode, self.cap, self.autofocus = 5, False, "finta", None, ""
        self.viva, self.via = True, False
        self._dark_since, self._checked = None, 0.0
        camera._FrameSource.__init__(self)

    def _grab(self):
        time.sleep(0.02)
        return np.full((720, 1280, 3), 120, np.uint8) if self.viva else None

    def close(self):
        self.via = True
        camera._FrameSource.close(self)


camera.STALL_S = 0.5
viva = Viva()
card.set_source(viva)
card.model = VERO.copy()
card._check_model_size()
win = card.open_window()
spin(0.8)
check("C1 la telecamera va: nessun avviso", not win.avviso.isVisible() and not win.b_riapri.isVisible())
check("C2 ⟳ con la telecamera che va non la chiude", card.riapri_se_ferma() is False and not viva.via)
viva.viva = False
spin(1.6)
check("C3 si ferma: l'avviso compare, con il pulsante per riaprirla (⟳ in questa finestra gira la vista)",
      win.avviso.isVisible() and win.b_riapri.isVisible() and "Riapri la telecamera" in win.avviso.text())
card.cal = object()
check("C4 durante una calibrazione non si tocca", card.riapri_se_ferma() is False and not viva.via)
card.cal = None
check("C5 ⟳ la chiude, così la ricerca la riapre", card.riapri_se_ferma() is True and viva.via and card.src is None)
camera.STALL_S = vero["STALL_S"]


# ------------------------------------------------------------------ D. disegno sul video
def come_prima(m, head):
    """Il conto della 0.25.0."""
    vw, vh = m.view_mm()
    cx, cy = m.center(head)
    R = math.hypot(vw, vh) / 2 + 2
    out = []
    for s_ in w.editor.doc.shapes:
        b = s_.bounds()
        if b.right() < cx - R or b.left() > cx + R or b.bottom() < cy - R or b.top() > cy + R:
            continue
        for poly in s_.path().toSubpathPolygons():
            pts = np.array([(q.x(), q.y()) for q in poly], float)
            if len(pts) >= 2:
                out.append(m.bed_to_img(head, pts))
    return out


def segmenti(polis):
    """I segmenti che passano nell'immagine, arrotondati: il confronto non dipende da come sono spezzati."""
    out = set()
    for p in polis:
        p = np.asarray(p, float)
        for a, b in zip(p[:-1], p[1:]):
            if np.isfinite([a, b]).all() and max(a[0], b[0]) >= 0 and min(a[0], b[0]) <= 1280 \
                    and max(a[1], b[1]) >= 0 and min(a[1], b[1]) <= 720:
                out.add(tuple(np.round(np.concatenate([a, b]), 3)))
    return out


from PySide6.QtGui import QPainterPath, QTransform  # noqa: E402
from freelasercut.core import document as DOC  # noqa: E402

import inspect  # noqa: E402

classe = next(c for n_, c in inspect.getmembers(DOC, inspect.isclass) if n_ in ("PathShape", "Path", "FreePath"))


def forma(punti):
    qp = QPainterPath()
    qp.moveTo(*punti[0])
    for q in punti[1:]:
        qp.lineTo(*q)
    return classe(qp)


rng = np.random.default_rng(4)
giro = np.stack([200 + 140 * np.cos(np.linspace(0, 60, 9000)) * np.linspace(.05, 1, 9000),
                 200 + 140 * np.sin(np.linspace(0, 60, 9000)) * np.linspace(.05, 1, 9000)], 1)
for sh in (forma(giro), forma(poli((210, 190), 12, 30)), forma(poli((20, 20), 8, 30))):
    w.editor.doc.shapes.append(sh)
head = np.array([200.0, 215.0])
a1, b1 = segmenti(win._design(VERO, head)), segmenti(come_prima(VERO, head))
check("D1 sul video le stesse linee di prima", a1 == b1 and len(a1) > 300, (len(a1), len(b1), len(a1 ^ b1)))
t0 = time.time()
for _ in range(20):
    win._design(VERO, head)
fermo_ms = (time.time() - t0) / 20 * 1000
check("D2 testa ferma e disegno uguale: niente conti da rifare", fermo_ms < 1.0, fermo_ms)
head2 = head + [3, -2]
check("D3 la testa si sposta: linee nuove, giuste", segmenti(win._design(VERO, head2)) == segmenti(come_prima(VERO, head2)))
sh = w.editor.doc.shapes[-2]
sh.tf = sh.tf * QTransform.fromTranslate(4, 0)
sh.invalidate()
check("D4 una forma si sposta: si vede subito", segmenti(win._design(VERO, head2)) == segmenti(come_prima(VERO, head2)))
# camera che non sale con il laser: cambia solo lo spessore del materiale, a testa ferma
alta = VERO.copy()
alta.moves_with_head, alta.height_mm, alta.nadir = False, 60.0, [0.0, 0.0]
alta.set_thickness(0.0)
prima = segmenti(win._design(alta, head2))
alta.set_thickness(12.0)
dopo = segmenti(win._design(alta, head2))
check("D5 cambia lo spessore: le linee si spostano subito", dopo == segmenti(come_prima(alta, head2)) and dopo != prima)
del w.editor.doc.shapes[-3:]


# ------------------------------------------------------------------ E. conti
def scatta(inciso, Ls, vena=0.0, contrasto=0.5, seme=1, ppm=14, bordo=60.0, err=0.03):
    """Foto finte del piano (0…130 mm) con la camera VERA: venatura, luce storta, rumore, un pezzo della macchina."""
    r = np.random.default_rng(seme)
    n_ = int((130 + 2 * bordo) * ppm)
    img = 185 + 22 * (cv2.resize(r.uniform(0, 1, (n_ // 40, n_ // 40)).astype(np.float32), (n_, n_)) - .5)
    if vena:
        y = np.arange(n_, dtype=np.float32)[:, None]
        x = np.arange(n_, dtype=np.float32)[None]
        img = img - vena * 70 * np.clip(np.sin(y / (1.1 * ppm) + .9 * np.sin(x / (30 * ppm))) ** 9, 0, 1)
    if len(inciso):
        m = np.zeros((n_, n_), np.uint8)
        for a, b, c, d in np.round((np.asarray(inciso) + bordo) * ppm * 16).astype(int):
            cv2.line(m, (int(a), int(b)), (int(c), int(d)), 255, 4, cv2.LINE_AA, 4)
        img = img * (1 - contrasto * m.astype(np.float32) / 255)
    img = img.astype(np.float32)
    px = np.stack([a.ravel() for a in np.meshgrid(np.arange(1280.), np.arange(720.))], 1)
    R = VERO.img_to_bed(np.zeros(2), px)
    out = []
    for L in Ls:
        X = (R + np.asarray(L) + r.normal(0, err, 2) + bordo) * ppm
        f = cv2.remap(img, X[:, 0].reshape(720, 1280).astype(np.float32), X[:, 1].reshape(720, 1280).astype(np.float32),
                      cv2.INTER_LINEAR, borderValue=40)
        f = cv2.GaussianBlur(f, (0, 0), .9) * (1 + .25 * np.linspace(-1, 1, 1280)[None])
        f[560:, 520:860] = 60
        f = np.clip(f + r.normal(0, 2, f.shape), 0, 255).astype(np.uint8)
        out.append((L, cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)))
    return out


ZONA = (2, 2, 128, 138)
TR = targa((65, 70))


def prova(partenza, inciso=None, tr_=TR, **kw):
    Ls = AT.posizioni(partenza, tr_, ZONA)
    return AT.misura(scatta(tr_ if inciso is None else inciso, Ls, **kw), tr_, partenza)


Ls = AT.posizioni(VERO, TR, ZONA)
check("E1 posizioni: 9, tutte nella zona sicura, e il disegno cade in zone diverse dell'immagine", len(Ls) == 9
      and all(ZONA[0] <= x <= ZONA[2] and ZONA[1] <= y <= ZONA[3] for x, y in Ls)
      and np.ptp([VERO.bed_to_img(L, [[65, 70]])[0] for L in Ls], axis=0).min() > 350, Ls)
es = prova(VERO)
check("E2 calibrazione giusta: «va già bene», nessuna proposta", es.bene and not es.ok and es.modello is None,
      es.per_registro())
U = urtata(1.5, 1.6, -1.2)
es = prova(U)
check("E3 camera urtata di 1,5° e 2 mm: da 4 mm a meno di 0,15 mm su tutta l'immagine, senza toccare la lente", es.ok
      and sbaglio(U) > 3 and sbaglio(es.modello) < 0.15 and es.modello.k1 == VERO.k1 and not es.dati["lente"],
      (sbaglio(U), es.ok and sbaglio(es.modello), es.per_registro()))
check("E4 lo sbaglio dichiarato non è più piccolo di quello vero di oltre un decimo di mm", es.ok
      and es.dopo_mm > sbaglio(es.modello) - 0.1, (es.dopo_mm, es.ok and sbaglio(es.modello)))
dot = hg.params_model({**PAR, "A": np.array([[-75.04, -1.50], [-1.64, 74.69]]), "t": np.array([4.26, -24.97]),
                       "g": np.zeros(2), "q": np.zeros(2), "k1": 0.3037, "k2": 0.0}, SIZE)
dot.method = "dot"
es = prova(dot)
check("E5 lente poco precisa (un coefficiente solo): si corregge anche la lente", es.ok and es.dati["lente"]
      and sbaglio(dot) > 1.0 and sbaglio(es.modello) < 0.2, (sbaglio(dot), es.ok and sbaglio(es.modello), es.dati))
es = prova(U, vena=0.6, contrasto=0.35)
check("E6 legno venato e segno debole: giusto lo stesso, o nessuna proposta", (es.ok and sbaglio(es.modello) < 0.3)
      or (not es.ok and es.motivo), (es.ok and sbaglio(es.modello), es.per_registro()))
VUOTO = np.zeros((0, 4))
for nome, inc, kw in (("niente di inciso, cartone", VUOTO, {}), ("niente di inciso, legno venato", VUOTO, {"vena": 1.0}),
                      ("un altro disegno", seg(poli((60, 66), 7, 6), poli((74, 76), 12, 4, .4), poli((55, 80), 5, 3)), {})):
    es = prova(U, inc, **kw)
    check(f"E7 {nome}: nessuna proposta, con il motivo", not es.ok and not es.bene and es.motivo, es.per_registro())


def girato(g, c=(30, 30)):
    a = math.radians(g)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return np.hstack([(TR[:, :2] - c) @ R.T + c, (TR[:, 2:] - c) @ R.T + c])


es = prova(VERO, girato(1.0))
check("E8 pezzo girato di 1° dopo il lavoro: si capisce che è il pezzo, nessuna proposta", not es.ok
      and es.dati.get("motivo") == "mosso", es.per_registro())
es = prova(U, TR[:len(TR) // 3])
check("E9 si vede solo un pezzo del disegno: nessuna proposta sbagliata", not es.ok or sbaglio(es.modello) < 0.3,
      es.per_registro())
es = AT.misura(scatta(TR, Ls[:2]), TR, U)
check("E10 due foto sole: non bastano", not es.ok and es.dati["motivo"] == "foto")
import json  # noqa: E402

check("E11 i numeri per il rapporto si scrivono sempre", json.dumps(prova(U, VUOTO).per_registro(), allow_nan=False))

# ------------------------------------------------------------------ F. procedura intera
sim = w.ctl.sim
cam = hc.SimHeadCamera(sim, profile=prof, model=VERO, size=SIZE)
C = np.array([200.0, 180.0])
TRF = targa(C)
th = cam.material.shape[0]
for a, b, c, d in TRF:
    cv2.line(cam.material, (int(round(a * cam.PPM)), int(round(th - b * cam.PPM))),
             (int(round(c * cam.PPM)), int(round(th - d * cam.PPM))), (60, 64, 70), 3, cv2.LINE_AA)
card.set_source(cam)
U.save()
card.model = hc.HeadModel.load()
card._check_model_size()
card.update_state()
spin(0.3)
check("F1 funzioni in prova sbloccate: il pulsante c'è", win.b_affina.isVisible() and win.b_affina.isEnabled())
check("F2 senza un lavoro appena finito non parte, e dice perché", ATU.avvia(card, chiedi=False) is None
      and "Prima incidi un lavoro" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
segs = np.hstack([TRF, np.full((len(TRF), 1), 300.0), np.ones((len(TRF), 1)), np.full((len(TRF), 1), 1000.0)])


def lavoro():
    w._testa_lavoro = {"segs": segs, "off": (0.0, 0.0), "macchina": ATU._macchina(w),
                       "riavvii": getattr(w.ctl, "reboots", 0), "quando": time.time()}


lavoro()
w.goto_bed(120, 90)
until(lambda: abs(hc.head_on_bed(w.ctl, prof)[0] - 120) < 0.02 and w.ctl.last_status.get("state") == "Idle", 20)
spin(0.5)
visti, acceso = [], []
marks0 = len(sim.burn_marks)
torna_a = hc.head_on_bed(w.ctl, prof)
ATU._accetta = lambda *_a: True
vecchio_file = open(hc.head_file(), encoding="utf-8").read()
j = ATU.avvia(card, chiedi=False)
check("F3 parte, e intanto la testa è occupata", j is not None and card.busy())


def guarda():
    visti.append(tuple(hc.head_on_bed(w.ctl, prof)))
    acceso.append(sim.power if sim.state == "Run" else 0)
    return card.job is None


fatto = until(guarda, 180)
es = card.ultimo_affina
box = hc.safe_box(prof, w.ctl)
check("F4 finita: correzione trovata, la camera ora sbaglia meno di 0,2 mm (prima 4)", fatto and es is not None and es.ok
      and sbaglio(card.model) < 0.2, (es and es.per_registro(), sbaglio(card.model), win.cal_text.text()))
check("F5 il laser non si è mai acceso", max(acceso) == 0 and len(sim.burn_marks) == marks0, max(acceso))
check("F6 la testa è rimasta nella zona sicura ed è tornata dov'era", all(box[0] - .02 <= x <= box[2] + .02
      and box[1] - .02 <= y <= box[3] + .02 for x, y in visti) and np.hypot(*(np.array(visti[-1]) - torna_a)) < 0.05,
      (visti[-1], tuple(torna_a)))
check("F7 «Usa questa»: salvata; quella di prima è da parte", hc.HeadModel.load() is not None
      and sbaglio(hc.HeadModel.load()) < 0.2 and open(HA._file(HA.PRIMA), encoding="utf-8").read() == vecchio_file)
check("F8 la vista lo dice", "affinata con un lavoro" in win.cal_state.text(), win.cal_state.text())
check("F9 «Torna alla precedente» la rimette, e un altro clic torna indietro", win.b_torna.isVisible()
      and ATU.torna(card) is not None and sbaglio(card.model) > 3 and ATU.torna(card) is not None
      and sbaglio(card.model) < 0.2)
check("F10 numeri per il rapporto; foto solo su questo computer", "prima_mm" in HA.testo_misura()
      and len([f for f in os.listdir(HA._file(HA.CARTELLA)) if f.endswith(".png")]) == es.n_foto)
ATU.torna(card)
ATU._accetta = lambda *_a: False
lavoro()
j = ATU.avvia(card, chiedi=False)
until(lambda: card.job is None, 180)
check("F11 «Lascia com'è»: la calibrazione non cambia", card.ultimo_affina.ok and sbaglio(card.model) > 3
      and sbaglio(hc.HeadModel.load()) > 3)
lavoro()
w._testa_lavoro["riavvii"] -= 1
check("F12 scheda riavviata dopo il lavoro: non parte", ATU.avvia(card, chiedi=False) is None)
lavoro()
w._testa_lavoro["quando"] -= 2 * ATU.SCADE_S
check("F13 lavoro vecchio: non parte", ATU.avvia(card, chiedi=False) is None)
lavoro()
card.model.moves_with_head = False
check("F14 camera che non sale con il laser: non parte", ATU.avvia(card, chiedi=False) is None)
card.model.moves_with_head = True
j = ATU.avvia(card, chiedi=False)
spin(1.5)
card.cancel()
until(lambda: card.job is None, 20)
check("F15 «Annulla» ferma tutto e non cambia niente", "annullata" in win.cal_text.text() and sbaglio(card.model) > 3,
      win.cal_text.text())
# un lavoro vero, preparato e avviato dal programma
from freelasercut.core.document import RectShape  # noqa: E402

pezzo = RectShape(30, 20)
pezzo.set_transform(QTransform.fromTranslate(180, 170))
w.editor.add([pezzo])
spin(0.2)
w.laser.verify_first.setChecked(False)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
righe_con = list(w.build_job().lines)
admin.set_unlocked(w.qs, False)
righe_senza = list(w.build_job().lines)
admin.set_unlocked(w.qs, True)
from PySide6.QtWidgets import QMessageBox  # noqa: E402

QMessageBox.exec = lambda self: (setattr(self, "_auto", self.buttons()[0] if self.buttons() else None), 0)[1]
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)  # «Avvia» alla domanda sugli occhiali
main_window.CheckResultDialog.exec = lambda self: 0
esiti = []
w.ctl.job_finished.connect(lambda ok, msg: esiti.append(ok))
w.start_job()
until(lambda: w._testa_in_corso is not None or bool(esiti), 5)
in_corso = w._testa_in_corso is not None
until(lambda: bool(esiti), 120)
spin(0.5)
lav = w._testa_lavoro
tr_ = ATU.AL.tratti_accesi(lav["segs"], *lav["off"]) if lav else np.zeros((0, 4))
b_ = pezzo.bounds()
check("F16 un lavoro vero finito bene diventa «l'ultimo lavoro», con i tratti dove sono sul piano", in_corso
      and esiti[-1:] == [True] and len(tr_) >= 4
      and np.allclose([tr_[:, ::2].min(), tr_[:, ::2].max(), tr_[:, 1::2].min(), tr_[:, 1::2].max()],
                      [b_.left(), b_.right(), b_.top(), b_.bottom()], atol=0.05),
      (in_corso, esiti, tr_[:4].tolist(), (b_.left(), b_.right(), b_.top(), b_.bottom())))
check("F16b il G-code è identico con la funzione sbloccata o no", righe_con == righe_senza and len(righe_con) > 5)
ATU.inizio(w, ["G0 X0"])
check("F16c parte un altro lavoro: quello di prima non si può più usare", w._testa_lavoro is None)
admin.set_unlocked(w.qs, False)
win.update_state()
check("F17a 1.0, per tutti: senza le funzioni in prova il pulsante c'è lo stesso", win.b_affina.isVisible()
      and ATU.attiva(w))
ATU.PER_TUTTI = False
win.update_state()
check("F17 rimessa in prova: senza le funzioni in prova i pulsanti non ci sono e i lavori non si segnano", not win.b_affina.isVisible()
      and not win.b_torna.isVisible() and (ATU.inizio(w, []), w._testa_in_corso)[1] is None)
ATU.PER_TUTTI = True
admin.set_unlocked(w.qs, True)

# ------------------------------------------------------------------ X. guasti messi apposta
presi = []


def guasto(nome, ogg, attr, valore, fallisce):
    v = getattr(ogg, attr)
    setattr(ogg, attr, valore)
    try:
        presi.append(bool(fallisce()))
    finally:
        setattr(ogg, attr, v)
    print(("  OK  " if presi[-1] else "  KO  ") + "X " + nome, flush=True)


guasto("senza il controllo del pezzo mosso, un pezzo girato diventa «camera urtata»", AT, "_pezzo_mosso",
       lambda *a: 1e9, lambda: prova(VERO, girato(1.0)).ok)
guasto("senza la soglia «va già bene» una calibrazione giusta verrebbe toccata o rifiutata", AT, "GIA_BENE_PX", -1.0,
       lambda: (setattr(AT, "GIA_BENE_MM", -1.0), prova(VERO).bene, setattr(AT, "GIA_BENE_MM", 0.15))[1] is False)
guasto("con la lente bloccata la calibrazione a un coefficiente resta sbagliata", AT, "LENTE_MEGLIO", 0.0,
       lambda: not ((e := prova(dot)).ok and sbaglio(e.modello) < 0.2))
guasto("cercando segni chiari invece che scuri il lavoro non si ritrova", AT, "_grigio",
       lambda f: 255 - cv2.cvtColor(np.asarray(f), cv2.COLOR_BGR2GRAY), lambda: not prova(U).ok)
guasto("posizione letta sbagliata di 1 mm a caso: nessuna proposta «precisa»", AT, "RESTO_MAX_MM", AT.RESTO_MAX_MM,
       lambda: not (e := prova(U, err=1.0)).ok or e.dopo_mm > 0.3)
vecchia = hc.HeadMosaicJob.FERMA_DOPO
guasto("mosaico che non si ferma: la testa percorre tutto il piano", hc.HeadMosaicJob, "FERMA_DOPO", 10 ** 6,
       lambda: mosaico(4)[1] == 2 * tot)
results.append(all(presi))

card.close_src()
w.ctl.disconnect_port() if hasattr(w.ctl, "disconnect_port") else None
print(f"\n{sum(results)}/{len(results)} superati")
sys.stdout.flush()
os._exit(0 if all(results) else 1)
