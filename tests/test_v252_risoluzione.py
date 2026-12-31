# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: risoluzione delle telecamere e sensore di fiamma.

A confronto dell'inquadratura fra due foto; B ricerca automatica che non taglia il piano (2CDA, 41F1); C elenco delle
misure (EA2A); D scelta ricordata; E camera della testa; F finestra e pannello; G allarme del sensore di fiamma (5570);
X guasti voluti.
Uso: python tests/test_v252_risoluzione.py [banco]
"""
import json
import os
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
from _uscita import esci  # noqa: E402
from freelasercut import camera, camera_calib as cc, camera_misure as cm, grbl_codes as gc, head_camera as hc  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import risoluzione_ui as RU  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK   " if cond else "KO   ") + name + (f"  → {info}" if info != "" and not cond else ""))


def pompa(s=0.1):
    t = time.time() + s
    while time.time() < t:
        app.processEvents()
        time.sleep(0.005)


def finche(cond, s=20.0):
    t = time.time() + s
    while time.time() < t:
        if cond():
            return True
        pompa(0.03)
    return bool(cond())


# ---------------------------------------------------------------- scena vista da un sensore 4:3 di 2592 × 1944
rng = np.random.default_rng(7)
SENSORE = np.full((1944, 2592, 3), 120, np.uint8)
for _ in range(420):
    x, y, r = int(rng.integers(0, 2592)), int(rng.integers(0, 1944)), int(rng.integers(8, 90))
    col = tuple(int(c) for c in rng.integers(20, 235, 3))
    if rng.random() < 0.5:
        cv2.circle(SENSORE, (x, y), r, col, -1)
    else:
        cv2.rectangle(SENSORE, (x, y), (x + r, y + int(rng.integers(8, 90))), col, -1)
SENSORE = cv2.GaussianBlur(SENSORE, (5, 5), 0)
LISCIA = np.full((1944, 2592, 3), 140, np.uint8)
cv2.rectangle(LISCIA, (300, 300), (1500, 1200), (40, 60, 200), -1)


def scatto(misura, scena=None, tutto=False):
    """Come fa una telecamera vera: 4:3 tutto il sensore, 16:9 una fascia al centro. tutto=True: sensore 16:9 che nelle
    misure 4:3 schiaccia l'immagine senza togliere niente."""
    s = SENSORE if scena is None else scena
    w, h = misura
    if not tutto and w * 3 > h * 4 * 1.02:
        alto = int(round(s.shape[1] * h / w))
        y0 = (s.shape[0] - alto) // 2
        s = s[y0:y0 + alto]
    img = cv2.resize(s, (w, h), interpolation=cv2.INTER_AREA)
    rumore = rng.normal(0, 3, img.shape[:2])[..., None]
    return np.clip(img + rumore, 0, 255).astype(np.uint8)


# ================================================================ A  confronto
vga, hd, xga = scatto((640, 480)), scatto((1920, 1080)), scatto((1600, 1200))
v = cm.quanto_vede(vga, hd)
check("A1 il 1920 × 1080 tagliato mostra il 75% di quello che vede il 640 × 480", v is not None and abs(v - 0.75) < 0.02, v)
check("A2 …e il 640 × 480 vede tutto quello che vede il 1920 × 1080", (cm.quanto_vede(hd, vga) or 0) > 0.98, cm.quanto_vede(hd, vga))
check("A3 due misure 4:3: stessa inquadratura", (cm.quanto_vede(vga, xga) or 0) > 0.98)
p1, p2 = scatto((640, 480), tutto=True), scatto((1920, 1080), tutto=True)
check("A4 sensore 16:9 schiacciato in 4:3: non perde niente", (cm.quanto_vede(p1, p2) or 0) > 0.98, cm.quanto_vede(p1, p2))
check("A5 piano liscio: non si sa, e lo dice", cm.quanto_vede(scatto((640, 480), LISCIA), scatto((1920, 1080), LISCIA)) is None)
altra = cv2.flip(SENSORE, 1)
check("A6 scene diverse: non si sa", cm.quanto_vede(vga, scatto((1920, 1080), altra)) is None)
storta = cv2.warpAffine(vga, cv2.getRotationMatrix2D((320, 240), 12, 1), (640, 480))
check("A7 camera girata nel frattempo: non si sa", cm.quanto_vede(storta, hd) is None)
for strano in (None, np.zeros((10, 10, 3), np.uint8), np.zeros((480, 640, 3), np.uint8), np.zeros((480, 640), np.uint8)):
    check(f"A8 foto che non serve ({None if strano is None else strano.shape}): nessun errore", cm.quanto_vede(strano, hd) is None)
r = cm.confronta([hd, vga, xga])
check("A9 tre foto insieme: 75%, tutto, tutto", r[0] is not None and abs(r[0] - 0.75) < 0.03 and min(r[1], r[2]) > 0.97, r)
check("A10 consigliata: fra quelle che vedono tutto la più nitida",
      cm.consigliata([((1920, 1080), r[0]), ((640, 480), r[1]), ((1600, 1200), r[2])]) == 2)
check("A11 se non si sa non si consiglia", cm.consigliata([((1920, 1080), None), ((640, 480), None)]) is None)
check("A11b testa: la più nitida, ma non oltre 1920 × 1080", cm.consigliata(
    [((640, 480), 1.0), ((1920, 1080), 0.75), ((2592, 1944), 1.0)], testa=True) == 1 and cm.consigliata([], testa=True) is None)
check("A12 una foto sola o nessuna", cm.confronta([vga]) == [None] and cm.confronta([]) == [])

# ================================================================ telecamere finte
# modo → misure che sa dare; alle altre risponde con la prima. "nera" = immagine nera; assente = non si apre
CAMERE = {
    # Falcon A1 (2CDA): in DirectShow nera; in Media Foundation 640 × 480 da sola, e le altre se chieste
    0: {"msmf": [(640, 480), (1920, 1080)], "dshow": "nera"},
    # la stessa con una 4:3 grande
    1: {"msmf": [(640, 480), (1920, 1080), (1600, 1200)], "dshow": "nera"},
    # UCB Camera (EA2A): 1920 × 1080 subito, e molte 4:3
    2: {"dshow": [(1920, 1080), (640, 480), (1600, 1200), (2592, 1944), (1280, 720)], "msmf": [(640, 480)]},
    # U20CAM (testa): da sola 640 × 480, e le altre se chieste
    3: {"msmf": [(640, 480), (1280, 720), (1920, 1080)], "dshow": [(640, 480), (1280, 720), (1920, 1080)]},
    # sensore 16:9 che schiaccia
    4: {"msmf": [(640, 480), (1920, 1080)], "dshow": "nera", "tutto": True},
    # piano liscio: non confrontabile
    5: {"msmf": [(640, 480), (1920, 1080)], "dshow": "nera", "scena": LISCIA},
    # una misura sola
    6: {"msmf": [(640, 480)], "dshow": [(640, 480)]},
}
APERTE = []
_vive = set()
INSIEME = []
LENTA = [0.0]


class FintaCap:
    def __init__(self, index, api):
        self.index, self.api, self.vuole = index, "msmf" if api == cv2.CAP_MSMF else "dshow", [None, None]
        self.img = None
        if self.isOpened():
            _vive.add(self)
            APERTE.append(index)
            INSIEME.append(sum(1 for c in _vive if c.index == index))

    def isOpened(self):
        return self.index in CAMERE and self.api in CAMERE[self.index]

    def set(self, prop, value):
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            self.vuole[0] = int(value)
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            self.vuole[1] = int(value)
        return True

    def get(self, prop):
        return -1.0

    def read(self):
        if LENTA[0]:
            time.sleep(LENTA[0])
        c = CAMERE[self.index]
        da = c[self.api]
        if da == "nera":
            return True, np.zeros((480, 640, 3), np.uint8)
        if self.img is None:
            m = tuple(self.vuole) if tuple(self.vuole) in da else da[0]
            self.img = scatto(m, c.get("scena"), c.get("tutto", False))
        time.sleep(0.002)
        return True, self.img

    def release(self):
        _vive.discard(self)


VERA_CAP, VERO_SYS = cv2.VideoCapture, camera.sys
cv2.VideoCapture = FintaCap
camera.sys = types.SimpleNamespace(platform="win32")


def da_capo():
    camera.TIENI.clear()
    camera.LAST_PROBE.clear()
    del APERTE[:], INSIEME[:]
    try:
        os.remove(camera._modes_path())
    except OSError:
        pass


def apri(i, **kw):
    r = camera.open_capture(i, warm=0.02, **kw)
    m = None if r[2] is None else (r[2].shape[1], r[2].shape[0])
    if r[0] is not None:
        r[0].release()
    return r[1], m, r[3]


# ================================================================ B  ricerca automatica
da_capo()
check("B1 Falcon con solo 640 × 480 e 1920 × 1080: resta quella che vede tutto il piano", apri(0)[1] == (640, 480), camera.CAMERA_LOG[-6:])
check("B2 …ricordata, e la volta dopo una sola apertura", (APERTE.clear(), apri(0)[1])[1] == (640, 480) and len(APERTE) <= 2, APERTE)
da_capo()
check("B3 Falcon con una 4:3 grande: usa quella", apri(1) == ("msmf-1080", (1600, 1200), False), camera.CAMERA_LOG[-6:])
check("B4 …e la volta dopo subito", (APERTE.clear(), apri(1, only_first=True)[1])[1] == (1600, 1200) and len(APERTE) == 1, APERTE)
da_capo()
check("B5 sensore 16:9 che schiaccia: passa a 1920 × 1080", apri(4)[1] == (1920, 1080), camera.CAMERA_LOG[-6:])
da_capo()
check("B6 non si riesce a confrontare: come prima, la più nitida", apri(5)[1] == (1920, 1080), camera.CAMERA_LOG[-6:])
for m in ((640, 480), (1920, 1080)):
    da_capo()
    camera.remember_mode(0, "msmf" if m[0] == 640 else "msmf-1080")
    camera.tieni_misura({"frame_size": list(m)})
    check(f"B7 piano calibrato a {m[0]} × {m[1]}: non cambia", apri(0)[1] == m)
check("B8 la stessa camera mai aperta due volte insieme, niente resta aperto", max(INSIEME) == 1 and not _vive)

# ================================================================ C  elenco delle misure
da_capo()
lista = list(camera.misure_possibili(2, warm=0.02))
mis = [x["misura"] for x in lista]
check("C1 UCB: tutte le misure vere, ognuna una volta", sorted(mis) == sorted(CAMERE[2]["dshow"]), mis)
check("C2 niente resta aperto", not _vive)
check("C3 la misura ottenuta è quella della foto", all((x["foto"].shape[1], x["foto"].shape[0]) == x["misura"] for x in lista))
check("C4 Falcon: due misure, senza le nere", sorted(x["misura"] for x in camera.misure_possibili(0, warm=0.02)) == [(640, 480), (1920, 1080)])
APERTE.clear()
check("C5 fermata subito: non apre niente", list(camera.misure_possibili(2, warm=0.02, basta=lambda: True)) == [] and not APERTE)
check("C6 camera che non c'è: elenco vuoto", list(camera.misure_possibili(99, warm=0.02)) == [])

# ================================================================ D  scelta ricordata
for i, attese in ((0, 2), (2, 5), (3, 3)):
    bene = []
    for x in camera.misure_possibili(i, warm=0.02):
        da_capo()
        camera.scegli_misura(i, x["modo"], x["chiedi"], x["misura"])
        bene.append(apri(i)[1] == x["misura"] and apri(i, only_first=True)[1] == x["misura"])
    check(f"D1 camera {i}: ogni misura scelta si ritrova uguale", len(bene) == attese and all(bene), bene)
da_capo()
camera.scegli_misura(2, "dshow-mjpg", (1600, 1200), (1600, 1200))
camera.tieni_misura({"frame_size": [1920, 1080]})
check("D2 la scelta vale anche con una calibrazione fatta a un'altra misura", apri(2)[1] == (1600, 1200))
camera.scegli_misura(2, "dshow-mjpg", (3000, 2000), (3000, 2000))
check("D3 la camera non dà più quella misura: si apre come sempre", apri(2)[1] == (1920, 1080))
for rotto in ("ciao", {}, {"modo": "boh", "chiedi": None, "misura": [1, 1]}, {"modo": "msmf", "chiedi": 3, "misura": None},
              {"modo": "msmf", "chiedi": None, "misura": [0, 0]}):
    da_capo()
    camera._write_modes({"scelta:#2": rotto})
    check(f"D4 file rovinato {str(rotto)[:30]}: nessun errore", camera.misura_scelta(2) is None and apri(2)[1] == (1920, 1080))
da_capo()
camera.NAMES[2] = "UCB Camera"
camera.scegli_misura(2, "dshow-mjpg", (1600, 1200), (1600, 1200))
camera.NAMES[2] = "Altra"
check("D5 un'altra telecamera con lo stesso numero non prende la scelta", camera.misura_scelta(2) is None)
camera.NAMES.clear()
# la ricerca «più nitida» prima della calibrazione, poi non finita: si torna indietro anche con la 4:3 trovata
da_capo()
camera.remember_mode(1, "msmf")
camera.ricorda_prima(1, (640, 480))
check("D6 cercata per calibrare: 1600 × 1200", apri(1)[1] == (1600, 1200))
camera.tieni_misura({"frame_size": [640, 480]})
check("D7 calibrazione non finita: al riavvio torna 640 × 480", apri(1)[1] == (640, 480) and camera.misura_scelta(1) is None)

# ================================================================ E  camera della testa
def testa(i, tieni=None):
    s = camera.CameraSource(i, size=hc.HEAD_SIZE, prefer="dshow-mjpg", tieni=tieni)
    out = (s.mode, tuple(s.size))
    s.close()
    return out


da_capo()
camera.remember_mode(3, "msmf")
check("E1 modo nativo ricordato e nessuna calibrazione: 1280 × 720, non più 640 × 480", testa(3) == ("dshow-mjpg", (1280, 720)), testa(3))
da_capo()
camera.remember_mode(3, "msmf")
check("E2 calibrata a 640 × 480: resta com'è", testa(3, ("msmf", (640, 480))) == ("msmf", (640, 480)))
check("E3 calibrazione vecchia senza il modo scritto: come prima", testa(3, ("", (640, 480))) == ("msmf", (640, 480)))
da_capo()
camera.remember_mode(3, "dshow")
check("E4 il modo ricordato è cambiato: si ritrova quello della calibrazione", testa(3, ("msmf", (640, 480))) == ("msmf", (640, 480)))
camera.scegli_misura(3, "dshow-mjpg", (1920, 1080), (1920, 1080))
check("E5 misura scelta con le foto: vale anche per la testa", testa(3, ("msmf", (640, 480))) == ("dshow-mjpg", (1920, 1080)))
check("E6 niente resta aperto", not _vive and max(INSIEME) == 1, INSIEME)

# ================================================================ F  finestra e pannello
da_capo()
w = MainWindow()
w.show()
pompa(0.3)
cam = w.camera
finche(lambda: not cam._searching)


def modello(misura):
    H = np.array([[2.0 * misura[0] / 1920, 0, 50], [0, -2.0 * misura[1] / 1080, 440], [0, 0, 1]])
    m = cc.CameraModel(H, None, 0, (0, 0), (1, 1), (400, 400), misura, n_points=25)
    m.rms_mm, m.max_mm = 0.3, 0.5
    return m


def guarda(fai, attesa=15.0):
    """Esegue `fai(dialogo)` quando la ricerca della finestra è finita. -> il dialogo"""
    preso = []

    def giro():
        d = next((x for x in app.topLevelWidgets() if isinstance(x, RU.RisoluzioneDialog) and x.isVisible()), None)
        if d is None or (d.cerca and time.time() < fine):
            QTimer.singleShot(30, giro)
            return
        preso.append(d)
        fai(d)

    fine = time.time() + attesa
    QTimer.singleShot(30, giro)
    return preso


foto_dei_pulsanti = {}


def scegli(misura):
    def fai(d):
        foto_dei_pulsanti["testi"] = [b.text() for b in d.bottoni]
        foto_dei_pulsanti["proposta"] = d.scelta() and d.scelta()["misura"]
        i = next(n for n, x in enumerate(d.voci) if x["misura"] == misura)
        d.bottoni[i].click()
        foto_dei_pulsanti["avviso"] = d.avviso.isVisible() and d.avviso.text()
        if os.environ.get("FLC_FOTO"):
            pompa(0.2)
            d.grab().save(os.environ["FLC_FOTO"])
        d.b_si.click()
    return fai


camera.LAST_PROBE.clear()
cam.src = camera.CameraSource(2)
cam.update_state()
check("F1 con una telecamera USB la riga «Cambia risoluzione» c'è", not cam.res_link.isHidden())
cam.model = modello((1920, 1080))
guarda(scegli((1600, 1200)))
cam.scegli_risoluzione()
t = foto_dei_pulsanti["testi"]
check("F2 una foto per ogni misura", len(t) == 5, t)
check("F3 proposta la più nitida che vede tutto", foto_dei_pulsanti["proposta"] == (2592, 1944), foto_dei_pulsanti)
check("F4 quelle tagliate lo dicono", all(("25%" in x or "24%" in x or "26%" in x) == x.startswith(("1920", "1280")) for x in t), t)
check("F5 quella in uso è segnata", sum("in uso" in x for x in t) == 1 and "in uso" in next(x for x in t if x.startswith("1920")), t)
check("F6 avvisa che la calibrazione va rifatta", "va rifatta" in str(foto_dei_pulsanti["avviso"]), foto_dei_pulsanti)
check("F7 la telecamera è alla misura scelta", tuple(cam.src.size) == (1600, 1200), cam.src.size)
check("F8 con la calibrazione dell'altra misura la foto non va sotto il piano", cam.misura_diversa() and not cam.can_show())
check("F9 …e il pannello spiega perché", "1920 × 1080" in cam.state.text() and "1600 × 1200" in cam.state.text(), cam.state.text())
from freelasercut import remote  # noqa: E402
from freelasercut.ui import autocal_ui as AU  # noqa: E402

try:
    remote.RemoteServer.c_camera(types.SimpleNamespace(win=w), action="snapshot", rectified=True)
    rifiuta = False
except remote.RemoteError as exc:
    rifiuta = "risoluzione" in str(exc)
righe = ["G0 X1"]
finta = types.SimpleNamespace(camera=cam, job_preview=object(), job=types.SimpleNamespace(lines=righe))
perche_no = AU._prepara(finta, righe)
check("F9a chi usa la foto raddrizzata si ferma: comandi, allineamento con la testa, autocalibrazione", rifiuta
      and bool(cam.can_align()) and "calibrata" in perche_no, (rifiuta, cam.can_align(), perche_no))
pompa(1.2)
check("F9b …e la scritta resta", "1600 × 1200" in cam.state.text(), cam.state.text())
guarda(scegli((1920, 1080)))
cam.scegli_risoluzione()
check("F10 tornando alla misura di prima la calibrazione vale di nuovo", tuple(cam.src.size) == (1920, 1080) and cam.can_show()
      and "va rifatta" not in str(foto_dei_pulsanti["avviso"]), (cam.src.size, foto_dei_pulsanti["avviso"]))
prima = json.dumps(camera._read_modes(), sort_keys=True)
guarda(lambda d: d.b_no.click())
cam.scegli_risoluzione()
check("F11 Annulla: tutto come prima", tuple(cam.src.size) == (1920, 1080) and json.dumps(camera._read_modes(), sort_keys=True) == prima)
LENTA[0] = 0.05
APERTE.clear()


def presto(d):
    d.b_basta.click()
    QTimer.singleShot(1500, d.reject)


guarda(presto, attesa=0.0)
cam.scegli_risoluzione()
LENTA[0] = 0.0
check("F12 «Basta così»: smette di cercare e la camera si riapre una volta sola", len(APERTE) < 6 and max(INSIEME) == 1
      and cam.src is not None and cam.src.size[0] == 1920, (APERTE, INSIEME))
guarda(lambda d: d.reject(), attesa=0.0)
cam.scegli_risoluzione()
check("F13 chiusa a metà ricerca: nessuna doppia apertura", max(INSIEME) == 1 and tuple(cam.src.size) == (1920, 1080), INSIEME)
cam._searching = True
aperte = len(APERTE)
cam.scegli_risoluzione()
cam._searching = False
check("F14 durante la ricerca delle telecamere non parte", len(APERTE) == aperte)
camera.scegli_misura(2, "dshow-mjpg", (640, 480), (640, 480))
cam._close_src()
cam.src = camera.CameraSource(2)
aperte = len(APERTE)
check("F15 640 × 480 scelto apposta: calibrando non si richiede di cambiarlo", cam._piu_nitida() and len(APERTE) == aperte)
cam.model = None
cam._close_src()
cam.update_state()
check("F16 senza telecamera la riga sparisce", cam.res_link.isHidden())

# testa
da_capo()
del INSIEME[:]
hd_ = cam.head
hd_.model = None
hd_._open(3)
hd_.update_state()
check("F17 testa: aperta a 1280 × 720 e riga visibile", tuple(hd_.src.size) == (1280, 720) and not hd_.res_link.isHidden(), hd_.src and hd_.src.size)
guarda(scegli((1920, 1080)))
hd_.scegli_risoluzione()
check("F17b testa: proposta la più nitida", foto_dei_pulsanti["proposta"] == (1920, 1080), foto_dei_pulsanti)
check("F18 testa: misura scelta usata e ricordata", tuple(hd_.src.size) == (1920, 1080)
      and camera.misura_scelta(3)["misura"] == (1920, 1080), hd_.src.size)
hd_.close_src()
hd_.update_state()
check("F19 niente resta aperto", not _vive and max(INSIEME) == 1, INSIEME)

# Mac: le aperture dal filo della finestra
import threading  # noqa: E402

fili = set()
vera_init = FintaCap.__init__


def init_spia(self, *a):
    fili.add(threading.current_thread() is threading.main_thread())
    vera_init(self, *a)


FintaCap.__init__ = init_spia
vero_ru = RU.sys
RU.sys = types.SimpleNamespace(platform="darwin")
visti = []
guarda(lambda d: (visti.append(len(d.voci)), d.reject()))
RU.chiedi(cam, 2, (1920, 1080))
RU.sys = vero_ru
FintaCap.__init__ = vera_init
check("F20 Mac: le telecamere si aprono solo dal filo della finestra", fili == {True} and visti == [5], (fili, visti))

# ================================================================ G  sensore di fiamma
a = gc.alarm_text
FIAMMA = "[MSG:!!!Warning!!! --------Flame sensor]"
check("G1 riconosce le due righe vere", gc.fiamma_nel_testo(FIAMMA) and gc.fiamma_nel_testo("[WARNING]flaeme sensor on\ufffd\ufffd"))
check("G2 non la riga dell'accensione né altri avvisi", not any(gc.fiamma_nel_testo(x) for x in (
    "[MSG:FlameSensor on pin GPIO(34)]", "[MSG:!!!Warning!!! Check the machine state!!]", "", None)))
check("G3 12 e 3 con la fiamma vista", "sensore di fiamma" in a("ALARM:12", flame_seen=True) and "sensore di fiamma" in a("ALARM:3", flame_seen=True))
check("G4 senza fiamma i testi di prima", a("ALARM:12") == "Allarme sconosciuto" and "Reset" in a("ALARM:3")
      and "finecorsa" in a("ALARM:12", fw=gc.GRBLHAL).lower())
check("G5 gli altri allarmi non cambiano", "Finecorsa" in a("ALARM:1", flame_seen=True))
check("G6 prima di tutto il fuoco, e non dice mai di spegnere il sensore", gc.FLAME_ALARM.index("fuoco") < gc.FLAME_ALARM.index("luce")
      and not any(x in gc.FLAME_ALARM.lower() for x in ("disattiva", "spegni il sensore", "$42")))
ctl = w.ctl
arrivati = []
ctl.alarm_raised.connect(lambda c, t: arrivati.append((c, t)))
ctl.connect_port(SIM_PORT) if hasattr(ctl, "connect_port") else ctl.connect(SIM_PORT)
finche(lambda: ctl.connected and (ctl.last_status or {}).get("state") == "Idle")
ctl.homed = True
for riga in (FIAMMA, "ALARM:3", "[MSG:Laser spindle on Pin:GPIO(32), Enbl:None, Freq:1000Hz, Res:16bits Laser mode:On]",
             "[WARNING]flaeme sensor on\ufffd\ufffd\ufffd", "ALARM:12"):
    ctl._handle(riga)
pompa(0.2)
check("G7 sequenza vera del B1: i due allarmi spiegati, homing da rifare", [c for c, _t in arrivati] == [3, 12]
      and all(t == gc.FLAME_ALARM for _c, t in arrivati) and not ctl.homed, arrivati)
ctl._fiamma_t = time.time() - 60
arrivati.clear()
ctl._handle("ALARM:3")
check("G8 un minuto dopo ALARM:3 torna quello di sempre", arrivati and "Reset" in arrivati[-1][1], arrivati)

# ================================================================ X  guasti voluti
da_capo()
vero = camera._confronto
camera._confronto = lambda *a_: True
check("X1 senza il confronto il Falcon torna tagliato e B1 se ne accorge", apri(0)[1] == (1920, 1080))
camera._confronto = vero
vera_diversa = type(cam).misura_diversa
type(cam).misura_diversa = lambda self: False
cam.src = camera.CameraSource(2)
cam.model = modello((640, 480))
check("X2 senza il controllo della misura la foto falsa andrebbe sotto il piano", cam.can_show())
type(cam).misura_diversa = vera_diversa
cam.model = None
cam._close_src()

cv2.VideoCapture, camera.sys = VERA_CAP, VERO_SYS
print(f"\n{sum(results)}/{len(results)}")
esci(0 if all(results) else 1)
