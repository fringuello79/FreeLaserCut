# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18, rapporto FLC-20261215-1012-BCCA (Atomstack Hurricane, camera nel coperchio).

La telecamera si apriva in un modo che dava un'immagine di 160 × 120 (non nera): open_capture la teneva, ricordava
quel modo e non provava più gli altri. Con un'immagine così il puntino della calibrazione non si vede.
Ora un'immagine sotto MIN_USABLE non ferma la ricerca e non si ricorda: si provano gli altri modi e, se nessuno dà di
meglio, si tiene la più grande. Vale anche quando si apre «solo il primo modo» (quello ricordato).
Uso: python tests/test_v2318_camera_piccola.py
"""
import os
import sys
import tempfile
import types

_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = _T
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import camera  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK   " if cond else "FALLITO ") + name + (f"  → {info}" if info and not cond else ""))


def scena(w, h):
    img = np.full((h, w, 3), 150, np.uint8)
    cv2.rectangle(img, (w // 8, h // 8), (w // 2, h // 2), (30, 60, 200), -1)
    cv2.circle(img, (w * 3 // 4, h * 3 // 4), max(4, h // 6), (240, 240, 240), -1)
    return img


OPENED = []  # (indice, modo) di ogni apertura
# che cosa dà ogni camera finta, modo per modo: (larghezza, altezza), "nera" o None (non si apre)
CAMERE = {
    0: {"dshow": "nera", "msmf": (1920, 1080), "dshow-mjpg": (160, 120)},  # il caso del rapporto
    1: {"dshow": (160, 120), "msmf": (176, 144), "dshow-mjpg": (160, 120)},  # solo immagini minuscole
    2: {"dshow": (1280, 720), "msmf": (1280, 720), "dshow-mjpg": (1280, 720)},  # camera buona
    3: {"dshow": "nera", "msmf": "nera", "dshow-mjpg": "nera"},  # solo nero
    4: {"dshow": "nera", "msmf": "nera", "dshow-mjpg": (160, 120)},  # nero o minuscola
    5: {"dshow": (320, 240), "msmf": (1920, 1080), "dshow-mjpg": (319, 240)},  # proprio sulla soglia
}


class FakeCap:
    def __init__(self, index, api):
        self.index, self.mjpg, self.opened = index, False, True
        self.api = "msmf" if api == cv2.CAP_MSMF else "dshow"
        self._logged = False

    def _mode(self):
        return "dshow-mjpg" if self.api == "dshow" and self.mjpg else self.api

    def isOpened(self):
        return self.index in CAMERE

    def set(self, prop, value):
        if prop == cv2.CAP_PROP_FOURCC:
            self.mjpg = True
        return True

    def read(self):
        if not self._logged:
            OPENED.append((self.index, self._mode()))
            self._logged = True
        what = CAMERE[self.index].get(self._mode())
        if what is None:
            return False, None
        if what == "nera":
            return True, np.zeros((480, 640, 3), np.uint8)
        return True, scena(*what)

    def release(self):
        self.opened = False


cv2.VideoCapture = FakeCap
camera.sys = types.SimpleNamespace(platform="win32")


def pulisci():
    OPENED.clear()
    try:
        os.remove(camera._modes_path())
    except OSError:
        pass


def log_ultimo():
    return "\n".join(camera.CAMERA_LOG[-8:])


# ---------------------------------------------------------------- A  la soglia
check("A1 160 × 120 è troppo piccola", camera.too_small(scena(160, 120)))
check("A2 320 × 240 no (è la soglia)", not camera.too_small(scena(320, 240)))
check("A3 319 × 240 e 320 × 239 sì", camera.too_small(scena(319, 240)) and camera.too_small(scena(320, 239)))
check("A4 nessun fotogramma: non è «piccola» (è un altro caso)", not camera.too_small(None))
check("A5 la soglia è quella della calibrazione del piano", camera.MIN_USABLE == (320, 240))

# ---------------------------------------------------------------- B  il caso del rapporto
pulisci()
camera.remember_mode(0, "dshow-mjpg")  # come sul PC del rapporto: modo ricordato che dà 160 × 120
cap, mode, frame, black = camera.open_capture(0, warm=0.2)
check("B1 modo ricordato minuscolo: si passa a quello che dà l'immagine grande", mode == "msmf" and not black
      and frame.shape[:2] == (1080, 1920), (mode, black, frame.shape, OPENED))
check("B2 il modo ricordato è stato provato per primo", OPENED[0] == (0, "dshow-mjpg"), OPENED)
check("B3 ora si ricorda il modo buono, non più quello minuscolo", camera.remembered_mode(0) == "msmf",
      camera.remembered_mode(0))
check("B4 il registro delle telecamere dice «TROPPO PICCOLA» con la misura",
      "160×120" in log_ultimo() and "TROPPO PICCOLA" in log_ultimo(), log_ultimo())
OPENED.clear()
cap, mode, frame, black = camera.open_capture(0, warm=0.2)
check("B5 la volta dopo si apre subito nel modo buono", OPENED == [(0, "msmf")], OPENED)

# solo il primo modo (come fa CameraSource quando riapre la camera scelta)
pulisci()
camera.remember_mode(0, "dshow-mjpg")
cap, mode, frame, black = camera.open_capture(0, warm=0.2, only_first=True)
check("B6 «solo il primo modo» con il primo minuscolo: si provano anche gli altri", mode == "msmf"
      and frame.shape[:2] == (1080, 1920), (mode, frame.shape, OPENED))
pulisci()
cap, mode, frame, black = camera.open_capture(0, warm=0.2, first="dshow-mjpg", only_first=True)
check("B7 lo stesso quando il primo modo viene dalla ricerca", mode == "msmf", (mode, OPENED))

# ---------------------------------------------------------------- C  nessun modo dà di meglio
pulisci()
cap, mode, frame, black = camera.open_capture(1, warm=0.2)
check("C1 solo immagini minuscole: si tiene la più grande (176 × 144), non nera", cap is not None and not black
      and frame.shape[:2] == (144, 176) and mode == "msmf", (mode, black, None if frame is None else frame.shape))
check("C2 …e quel modo non si ricorda", camera.remembered_mode(1) is None, camera.remembered_mode(1))
check("C3 …tutti i modi sono stati provati", len({m for _i, m in OPENED}) >= 3, OPENED)
check("C4 …il registro dice che nessun modo dà di più", "nessun modo dà più di 176×144" in log_ultimo(), log_ultimo())
pulisci()
cap, mode, frame, black = camera.open_capture(4, warm=0.2)
check("C5 nero in due modi e minuscola nel terzo: meglio la minuscola della nera", not black
      and frame.shape[:2] == (120, 160) and mode == "dshow-mjpg", (mode, black))

# ---------------------------------------------------------------- D  quello che c'era non cambia
pulisci()
cap, mode, frame, black = camera.open_capture(2, warm=0.2)
check("D1 camera buona: primo modo, come prima", mode == "dshow" and not black and OPENED == [(2, "dshow")], OPENED)
check("D2 …e si ricorda", camera.remembered_mode(2) == "dshow")
pulisci()
cap, mode, frame, black = camera.open_capture(3, warm=0.2)
check("D3 solo nero: si apre lo stesso, segnata nera, come prima", cap is not None and black, (mode, black))
check("D4 …e non si ricorda niente", camera.remembered_mode(3) is None)
pulisci()
cap, mode, frame, black = camera.open_capture(3, warm=0.2, only_first=True)
check("D5 «solo il primo modo» con il primo nero: non si provano gli altri (come prima)",
      black and OPENED == [(3, "dshow")], OPENED)
pulisci()
cap, mode, frame, black = camera.open_capture(2, warm=0.2, only_first=True)
check("D6 «solo il primo modo» con il primo buono: uno solo", OPENED == [(2, "dshow")], OPENED)
check("D7 camera che non c'è: nessuna apertura", camera.open_capture(9, warm=0.1)[0] is None)
pulisci()
cap, mode, frame, black = camera.open_capture(5, warm=0.2)
# 0.25.1: prima bastava; ora si guarda una volta se un altro modo dà un'immagine più grande (rapporti EF96, 0649)
check("D8 320 × 240 giusti: si usa il modo più grande che c'è", mode == "msmf" and frame.shape[:2] == (1080, 1920),
      (mode, OPENED))
pulisci()
camera.remember_mode(5, "dshow-mjpg")
cap, mode, frame, black = camera.open_capture(5, warm=0.2)
check("D9 319 × 240 ricordato: un punto sotto la soglia, si passa a un altro modo", mode != "dshow-mjpg", mode)

# ---------------------------------------------------------------- X  guasti messi apposta
vera, vera_soglia = camera.too_small, camera.POCHI_PUNTI
camera.too_small = lambda frame: False  # la misura non si guarda (il comportamento di prima)
camera.POCHI_PUNTI = 0
pulisci()
camera.remember_mode(0, "dshow-mjpg")
cap, mode, frame, black = camera.open_capture(0, warm=0.2)
check("X1 guasto voluto (misura ignorata): torna l'immagine di 160 × 120 — B1 lo coglie",
      mode == "dshow-mjpg" and frame.shape[:2] == (120, 160), (mode, frame.shape))
camera.too_small, camera.POCHI_PUNTI = vera, vera_soglia

vero_ricorda = camera.remember_mode
ricordati = []
camera.remember_mode = lambda i, m: (ricordati.append((i, m)), vero_ricorda(i, m))[1]
pulisci()
camera.open_capture(1, warm=0.2)
check("X2 controllo: con solo immagini minuscole remember_mode non viene mai chiamata — C2 coglierebbe il guasto",
      ricordati == [], ricordati)
camera.remember_mode = vero_ricorda

print(f"\n{sum(results)}/{len(results)} superati")
sys.exit(0 if all(results) else 1)
