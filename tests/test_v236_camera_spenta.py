# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (Ale, 28/11/2026, dopo la domanda di Schivo): su un'installazione nuova si parte con «Nessuna
telecamera», così all'avvio non si accende la webcam del PC. Chi usava già FreeLaserCut non cambia niente.

Prove: (A) PC nuovo: scelta «nessuna», nessuna camera aperta all'avvio, scritta che spiega cosa fare; ⟳ cerca lo
stesso; scegliere una voce toglie il segno «di partenza»; (B) chi lo usava già (avviso di sicurezza letto, o camera
già scelta, o configurazione guidata già proposta): niente cambia; (C) traduzioni; (D) difetto rimesso apposta.
Uso: python tests/test_v236_camera_spenta.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ.pop("FLC_NO_FIRST_RUN", None)  # qui serve proprio il comportamento del primo avvio
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def casa_nuova():
    tmp = tempfile.mkdtemp()
    os.environ["APPDATA"] = tmp
    os.environ["XDG_CONFIG_HOME"] = tmp
    os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
    return tmp


casa_nuova()
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))

import cv2  # noqa: E402

from freelasercut import camera as camera_mod  # noqa: E402
from freelasercut.i18n import LANGUAGES, SOURCE  # noqa: E402
from freelasercut.profile import FIRST_RUN_FLAG, config_dir  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.MainWindow._real_screen = staticmethod(lambda: True)  # le prove girano senza schermo: qui faccio finta che ci sia
aperte = []
vera_cap = cv2.VideoCapture


class FintaCap:
    """Nessuna camera vera nelle prove: conto solo le aperture."""
    def __init__(self, *a, **k):
        aperte.append(a)

    def isOpened(self):
        return False

    def release(self):
        pass


cv2.VideoCapture = FintaCap
camera_mod.cv2.VideoCapture = FintaCap


def spin(t=0.05):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def avvia(prima=None):
    """Una finestra su un PC «nuovo»; prima(qs_path, cartella) prepara quello che c'era già."""
    casa_nuova()
    if prima:
        prima()
    aperte.clear()
    w = mw.MainWindow()
    w.show()
    spin(1.2)
    return w


def chiudi(w):
    w.editor.dirty = False
    w.close()
    spin(0.3)


# ------------------------------------------------------------------ A. PC nuovo
w = avvia()
cam = w.camera
check("A0 installazione nuova: la scelta salvata è «Nessuna telecamera»", cam.choice() == "none", cam.choice())
check("A1 …e all'avvio non si apre nessuna camera (la webcam del PC resta spenta)", not aperte, aperte[:3])
check("A2 nell'elenco c'è «Nessuna telecamera», scelta", cam.combo.currentData() is None and cam.combo.count() >= 1)
check("A3 la scritta dice cosa fare, senza «scelta tua»", "premi ⟳" in cam.state.text()
      and "scelta tua" not in cam.state.text(), cam.state.text())
cam.search(manual=True)
spin(2.5)
check("A4 con ⟳ la ricerca parte lo stesso (prova ad aprire le camere)", len(aperte) > 0)
check("A5 il segno «di partenza» c'è finché nessuno sceglie", w.qs.value("camera_none_default") in (True, "true"))
cam._remember_choice(0)
check("A6 scelta una voce dall'elenco: il segno sparisce (da qui è una scelta della persona)",
      w.qs.value("camera_none_default") in (None, ""), w.qs.value("camera_none_default"))
chiudi(w)

# ------------------------------------------------------------------ B. chi lo usava già
def avviso_letto():
    with open(os.path.join(config_dir(), FIRST_RUN_FLAG), "w", encoding="utf-8") as fh:
        fh.write("avviso letto\n")


w = avvia(avviso_letto)
check("B0 avviso di sicurezza già letto (PC già usato): nessuna scelta imposta, come prima", w.camera.choice() is None
      and w.qs.value("camera_none_default") in (None, ""), w.camera.choice())
check("B1 …e la ricerca delle camere all'avvio si fa come prima", len(aperte) > 0)
chiudi(w)


def camera_scelta():
    from PySide6.QtCore import QSettings
    QSettings(os.environ["FLC_SETTINGS_INI"], QSettings.IniFormat).setValue("camera_choice", 1)


w = avvia(camera_scelta)
check("B2 camera già scelta (senza avviso letto): la scelta resta quella", w.camera.choice() == 1, w.camera.choice())
chiudi(w)


def guidata_proposta():
    from PySide6.QtCore import QSettings
    QSettings(os.environ["FLC_SETTINGS_INI"], QSettings.IniFormat).setValue("setup_wizard_offered", True)


w = avvia(guidata_proposta)
check("B3 configurazione guidata già proposta: niente cambia", w.camera.choice() is None, w.camera.choice())
chiudi(w)

os.environ["FLC_NO_FIRST_RUN"] = "1"
w = avvia()
check("B4 nelle prove automatiche (FLC_NO_FIRST_RUN) resta tutto come prima", w.camera.choice() is None)
chiudi(w)
os.environ.pop("FLC_NO_FIRST_RUN")
mw.MainWindow._real_screen = staticmethod(lambda: False)
w = avvia()
check("B5 …e anche senza schermo (tutte le altre prove): niente scelta imposta, la ricerca parte come prima",
      w.camera.choice() is None and len(aperte) > 0)
chiudi(w)
mw.MainWindow._real_screen = staticmethod(lambda: True)

# ------------------------------------------------------------------ C. traduzioni
K = "Nessuna telecamera in uso. Se ne hai una sul piano o sulla testa del laser, premi ⟳ e sceglila."
manca = []
for lang in [x for x in LANGUAGES if x != SOURCE]:
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    if not cat.get(K) or cat[K] == K or "⟳" not in cat[K]:
        manca.append(lang)
check("C0 la scritta nuova è tradotta in tutte le lingue", not manca, manca)

# ------------------------------------------------------------------ D. difetto rimesso apposta
vero = mw.MainWindow._camera_default_first_install
mw.MainWindow._camera_default_first_install = lambda self: None
w = avvia()
check("D0 senza la modifica, su un PC nuovo la ricerca apre le camere all'avvio: la prova A1 lo vedrebbe",
      len(aperte) > 0 and w.camera.choice() is None)
chiudi(w)
mw.MainWindow._camera_default_first_install = vero
w = avvia()
check("D1 rimessa a posto: di nuovo nessuna camera aperta", not aperte and w.camera.choice() == "none")
chiudi(w)

cv2.VideoCapture = vera_cap
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
