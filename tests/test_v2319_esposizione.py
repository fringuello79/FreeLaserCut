# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 22/12), in prova: luce troppo forte sul piano, l'esposizione della telecamera si abbassa da sola.

Telecamera finta con una risposta nota (luce × 2^esposizione, saturazione a 255), nei modi in cui le telecamere vere
rispondono: obbedisce con il primo o con il secondo modo di chiederlo, non obbedisce affatto. A si abbassa finché la foto
non è più bruciata, poi sta ferma; B un riflesso che passa non conta; C la luce cala: si torna indietro; D non obbedisce:
si rimette com'era e non si riprova; E solo il piano conta (maschera); F l'incisione torna visibile; X guasto voluto.
Uso: python tests/test_v2319_esposizione.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut import esposizione as E  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


class Camera:
    """scena: luminosità vera (1 = bianco pieno con l'esposizione automatica)."""

    def __init__(self, scena, modo=0, sorda=False):
        self.scena, self.modo, self.sorda = scena, modo, sorda
        self.auto, self.esp, self.comandi = True, -5.0, []

    def get(self, _p):
        return -5.0

    def set(self, p, v):
        self.comandi.append((p, v))
        if self.sorda:
            return False
        if p == cv2.CAP_PROP_AUTO_EXPOSURE:
            if v == E.MODI[self.modo][0]:
                self.auto = False
            elif v == E.MODI[self.modo][1]:
                self.auto = True
            return True
        if not self.auto:
            self.esp = v
        return True

    def foto(self):
        k = 1.0 if self.auto else 2.0 ** (self.esp + 5.0)
        return np.repeat(np.clip(self.scena * k * 255, 0, 255).astype(np.uint8)[:, :, None], 3, 2)


def scena(forte=2.6, incisa=True):
    s = np.full((270, 480), 0.35)
    s[40:230, 80:400] = forte  # il legno chiaro sotto la luce
    if incisa:
        s[100:104, 120:360] = forte * 0.8  # l'incisione: un quinto più scura
    return s


def gira(cam, esp, secondi, t0=0.0, maschera=None):
    fatti = []
    for i in range(int(secondi / 0.8)):
        r = esp.passo(cam.foto(), t0 + 100 + i * 0.8, maschera)
        if r:
            fatti.append(r)
    return fatti


for modo in (0, 1):
    c = Camera(scena(), modo)
    e = E.Esposizione(lambda fn, c=c: fn(c))
    f = gira(c, e, 40)
    br, media, _ch = E.osserva(c.foto())
    n = len(c.comandi)
    gira(c, e, 40, 1000)
    check(f"A{modo + 1} luce forte ({'primo' if modo == 0 else 'secondo'} modo di chiederlo): abbassata, bianco pieno sotto il 2 %, foto "
          "non scura, poi sta ferma", f == ["abbassata"] and br <= E.BASTA and media > E.SCURA and e.nostra and len(c.comandi) == n,
          (f, br, media, len(c.comandi) - n))
c = Camera(scena())
prima = c.foto()
e = E.Esposizione(lambda fn: fn(c))
gira(c, e, 40)
dopo = c.foto()
check("F1 l'incisione, invisibile prima, dopo si vede (≥ 15 livelli)", int(prima[102, 200, 0]) == int(prima[60, 200, 0]) == 255
      and int(dopo[60, 200, 0]) - int(dopo[102, 200, 0]) >= 15, (prima[102, 200, 0], dopo[60, 200, 0], dopo[102, 200, 0]))
c.scena = scena(0.4)
f = gira(c, e, 60, 2000)
check("C1 la luce cala: l'esposizione torna automatica", c.auto and not e.nostra and "rimessa" in f, (f, c.esp, c.auto))
c = Camera(scena(0.8))
e = E.Esposizione(lambda fn: fn(c))
gira(c, e, 40)
check("A3 luce giusta: nessun comando alla telecamera", not c.comandi)
c.scena = scena()
r = [e.passo(c.foto(), 500), e.passo(c.foto(), 502)]
c.scena = scena(0.8)
gira(c, e, 20, 1000)
check("B1 un riflesso che passa non conta", not c.comandi and r == ["", ""])
c = Camera(scena(), sorda=True)
e = E.Esposizione(lambda fn: fn(c))
f = gira(c, e, 40)
n = len(c.comandi)
gira(c, e, 60, 3000)
check("D1 telecamera che non obbedisce: provati i due modi, rimessa automatica, non si riprova più", f == ["sorda"]
      and c.comandi[-1] == (cv2.CAP_PROP_AUTO_EXPOSURE, E.MODI[0][1]) and len(c.comandi) == n and not e.nostra, (f, c.comandi[-3:]))
s = scena(0.7)
s[:, 420:] = 3.0  # una finestra accanto al piano
m = np.zeros((270, 480), np.uint8)
m[40:230, 80:400] = 255
c = Camera(s)
e = E.Esposizione(lambda fn: fn(c))
gira(c, e, 40, maschera=m)
check("E1 bianco pieno fuori dal piano: non interessa", not c.comandi)
mod = CC.CameraModel(np.array([[1.0, 0, 80], [0, -1.0, 230], [0, 0, 1]]), None, 0, (160, 95), (160, 95), (320, 190), (480, 270))
mm = E.maschera_piano(mod, c.foto())
check("E2 il piano nella foto si ricava dalla calibrazione", mm is not None and mm[100, 200] and not mm[10, 10] and not mm[100, 450]
      and E.maschera_piano(None, c.foto()) is None)
c = Camera(scena())
e = E.Esposizione(lambda fn: fn(c))
gira(c, e, 40)
e.rimetti()
check("G1 «rimetti»: automatica", c.auto and not e.nostra)


class Falsa(Camera):
    """In automatico dice un'esposizione molto più bassa di quella vera: abbassandola la foto diventa nera."""

    def get(self, _p):
        return -9.0


c = Falsa(scena())
e = E.Esposizione(lambda fn: fn(c))
f = gira(c, e, 300)
check("D2 telecamera che dice un'esposizione falsa: dopo due va e vieni si lascia automatica, niente oscillazione",
      f.count("abbassata") <= 2 and c.auto and not e.nostra, f)
c = Camera(scena(), sorda=True)
e = E.Esposizione(lambda fn: fn(c))
vera, n = E.osserva, [0]


def bugiarda(foto, maschera=None):
    n[0] += 1
    b, me, ch = vera(foto, maschera)
    return b * 0.9 ** n[0], me * 0.9 ** n[0], ch


E.osserva = bugiarda
f = gira(c, e, 20)
E.osserva = vera
check("X1 guasto: se l'osservazione dicesse sempre «è migliorata» la telecamera sorda sembrerebbe obbedire (D1 se ne accorge)",
      f != ["sorda"], f)
import threading  # noqa: E402
import time  # noqa: E402

from freelasercut.camera import CameraSource, _FrameSource  # noqa: E402


class Presa(CameraSource):
    """La sorgente vera (lettura, coda dei comandi, chiusura) con una telecamera finta al posto di quella di OpenCV."""

    def __init__(self, cap):
        self.cap, self.fili = cap, []
        self.esposizione = E.Esposizione(self.comando)
        _FrameSource.__init__(self)

    def _grab(self):
        time.sleep(0.05)
        return self.cap.foto()


for caso in ("tenuta bassa", "appena rimessa"):
    c = Camera(scena())
    c.release = lambda: None
    fili = []
    metti = c.set
    c.set = lambda p, v, metti=metti, fili=fili: (fili.append(threading.current_thread()), metti(p, v))[1]
    s = Presa(c)
    s.esposizione.stato = "manuale"
    s.comando(lambda cap: cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, E.MODI[0][0]))
    time.sleep(0.3)
    era_manuale = not c.auto
    if caso == "appena rimessa":
        s.esposizione.rimetti()
    s.close()
    check(f"G2 telecamera chiusa con l'esposizione {caso}: torna automatica, comandata solo dal filo che la legge",
          era_manuale and c.auto and set(fili) == {s._thread}, (era_manuale, c.auto, len(set(fili))))
print(f"\n{sum(results)}/{len(results)} prove passate")
sys.exit(0 if all(results) else 1)
