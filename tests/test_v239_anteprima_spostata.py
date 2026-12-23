# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9, rapporti FLC-20261129-1829-750D e -1834-202D (Atomstack A5 Pro, 0.23.6): «ho inviato il comando
laser contorno e gli oggetti sul piano di lavoro vengono mostrati con un offset, succede anche per qualche secondo
quando lo sposto con il mouse ma poi il "doppio" sparisce, in questo caso resta».

Il «doppio» è l'anteprima arancione del lavoro, che il Contorno prepara e lascia sul piano:
- con la partenza «dalla posizione della testa» (o dall'origine utente) l'anteprima sta dove il laser inciderà, cioè
  lontano dal disegno: senza una scritta sembra una copia sbagliata degli oggetti. Ora ha il cartellino «qui verrà
  inciso»;
- trascinando le forme, l'anteprima di prima restava ferma fino al rilascio del mouse («per qualche secondo»): ora
  sparisce al primo movimento. Durante un lavoro resta (è quello che il laser sta facendo).

(A) si riproduce il rapporto: partenza dalla testa, Contorno, anteprima spostata; (B) il cartellino c'è solo quando
l'anteprima non sta sul disegno, e si vede; (C) il trascinamento toglie l'anteprima, non durante un lavoro;
(D) guasti messi apposta.
Uso: python tests/test_v239_anteprima_spostata.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_LANG"] = "it"
os.environ.pop("FLC_SIM_NEGATIVE", None)
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def arancioni(img, rect=None):
    """Quanti pixel del colore del cartellino (255, 138, 61) ci sono nell'immagine (o nel riquadro)."""
    n = 0
    x0, y0, x1, y1 = (0, 0, img.width(), img.height()) if rect is None else rect
    for y in range(max(0, y0), min(img.height(), y1)):
        for x in range(max(0, x0), min(img.width(), x1)):
            c = img.pixelColor(x, y)
            if abs(c.red() - 255) < 12 and abs(c.green() - 138) < 14 and abs(c.blue() - 61) < 16:
                n += 1
    return n


w = mw.MainWindow()
w.resize(1300, 850)
w.show()
spin(0.5)
cv = w.canvas
sh = RectShape(60, 40)
sh.apply(QTransform.fromTranslate(200, 150))
w.editor.add([sh], "prova")
spin(0.2)
w.ctl.connect_port(SIM_PORT)
w.ctl.sim.speedup = 50
until(lambda: w.ctl.board_settings.get(130) is not None)
w.ctl.home()
until(lambda: w.ctl.homed_once and w.ctl.last_status.get("state") == "Idle", 30)
spin(0.3)


def partenza(k):
    w.laser.start_from.setCurrentIndex(w.laser.start_from.findData(k))
    spin(0.1)


def contorno():
    w.frame_job("box")
    spin(0.3)
    until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.busy, 30)
    spin(0.4)


def riquadro_anteprima():
    r = cv.preview_view_rect()
    return None if r is None else (r.left(), r.top(), r.right(), r.bottom())


def riquadro_disegno():
    tf = cv.bed_to_view_tf()
    r = tf.mapRect(sh.path().boundingRect())
    return (r.left(), r.top(), r.right(), r.bottom())


# ------------------------------------------------------------------------------------------------ (A) il rapporto
partenza("absolute")
w.frame_job("box")  # 0.23.19 (rapporto 4C49): sopra il disegno l'anteprima si guarda durante il giro
spin(0.05)
ra, rd = riquadro_anteprima(), riquadro_disegno()
check("A1 partenza assoluta: durante il Contorno l'anteprima sta esattamente sopra il disegno",
      ra is not None and all(abs(a - b) < 3 for a, b in zip(ra, rd)), (ra, rd))
check("A2 …e non ha cartellino: non c'è niente da spiegare", cv.preview_note == "")
until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.busy, 30)
spin(0.4)
check("A2b (0.23.19, rapporto 4C49) a giro finito sopra il disegno non resta: copriva i colori dei livelli",
      riquadro_anteprima() is None)
w.ctl.jog(-90, -70, 6000)  # la testa da un'altra parte, come capita lavorando «dalla posizione della testa»
until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.busy, 20)
spin(0.5)
partenza("current")
contorno()
ra, rd = riquadro_anteprima(), riquadro_disegno()
check("A3 il rapporto 750D: partenza dalla testa, Contorno → l'anteprima (gli stessi oggetti, in arancione) resta sul "
      "piano lontano dal disegno. È giusto così: è dove il laser inciderà",
      ra is not None and (abs(ra[0] - rd[0]) > 30 or abs(ra[1] - rd[1]) > 30)
      and abs((ra[2] - ra[0]) - (rd[2] - rd[0])) < 3, (ra, rd))

# ------------------------------------------------------------------------------------------------ (B) il cartellino
check("B1 l'anteprima spostata ha il cartellino «qui verrà inciso»", cv.preview_note == "qui verrà inciso")
img = cv.viewport().grab().toImage()
zona = (int(ra[0]) - 4, int(ra[1]) - 26, int(ra[0]) + 140, int(ra[1]) + 2)
con = arancioni(img, zona)
nota = cv.preview_note
cv.preview_note = ""
cv.viewport().update()
spin(0.1)
senza = arancioni(cv.viewport().grab().toImage(), zona)
cv.preview_note = nota
check("B2 il cartellino si vede davvero sul piano, sopra l'angolo dell'anteprima (pixel arancioni: con e senza)",
      con > senza + 300, (con, senza))
partenza("origin")
contorno()
check("B3 anche con la partenza dall'origine utente", cv.preview_note == "qui verrà inciso"
      and riquadro_anteprima() is not None)
partenza("current")
contorno()
before = riquadro_anteprima()
w.ctl.jog(30, 0, 6000)
until(lambda: w.ctl.last_status.get("state") == "Idle" and not w.ctl.busy, 20)
spin(0.6)
after = riquadro_anteprima()
check("B4 spostando la testa l'anteprima (e il cartellino con lei) la segue, come prima",
      after is not None and after[0] - before[0] > 10 and cv.preview_note, (before, after))
cv.clear_preview()
check("B5 tolta l'anteprima, tolto il cartellino", cv.preview_note == "" and riquadro_anteprima() is None)

# ------------------------------------------------------------------------------------------------ (C) trascinamento
partenza("absolute")


def anteprima_sul_piano():
    """0.23.19: dopo il Contorno l'anteprima sopra il disegno si spegne (rapporto 4C49); qui serve accesa, come dopo
    «Anteprima» o mentre il Contorno gira: la si prepara direttamente."""
    w.build_job()
    spin(0.3)


anteprima_sul_piano()
check("C0 anteprima di nuovo sul piano", riquadro_anteprima() is not None)
sh.apply(QTransform.fromTranslate(15, 0))  # il mouse sposta la forma: solo la tela si aggiorna (refresh_live)
cv.refresh_live([sh])
spin(0.1)
check("C1 al primo movimento del trascinamento l'anteprima di prima sparisce (prima restava ferma fino al rilascio: "
      "era il «doppio per qualche secondo»)", riquadro_anteprima() is None and not cv._preview_items)
sh.apply(QTransform.fromTranslate(-15, 0))
cv.refresh_live([sh])
spin(0.1)
check("C2 senza anteprima il trascinamento non fa altro (nessun errore, nessun segnale a vuoto)",
      riquadro_anteprima() is None)
anteprima_sul_piano()
vero_attivo = type(w.ctl).job_active
type(w.ctl).job_active = property(lambda self: True)
cv.refresh_live([sh])
spin(0.1)
tiene = riquadro_anteprima() is not None
type(w.ctl).job_active = vero_attivo
check("C3 durante un lavoro l'anteprima resta: è il percorso che il laser sta facendo", tiene)

# ------------------------------------------------------------------------------------------------ (D) guasti voluti
vero = mw.MainWindow._live_moved
mw.MainWindow._live_moved = lambda self: None
try:
    w.canvas.live_moved.disconnect()
except (RuntimeError, TypeError):
    pass
w.canvas.live_moved.connect(lambda: mw.MainWindow._live_moved(w))
anteprima_sul_piano()
cv.refresh_live([sh])
spin(0.1)
check("D1 senza la correzione l'anteprima resterebbe durante il trascinamento: C1 lo vede",
      riquadro_anteprima() is not None)
mw.MainWindow._live_moved = vero
cv.refresh_live([sh])
spin(0.1)
check("D2 rimesso a posto", riquadro_anteprima() is None)
vero_set = cv.set_preview
cv.set_preview = lambda pv, offset=(0.0, 0.0), note="": vero_set(pv, offset, "")  # guasto: cartellino mai messo
partenza("current")
anteprima_sul_piano()
check("D3 senza il cartellino B1 lo vedrebbe", cv.preview_note == "")
cv.set_preview = vero_set
anteprima_sul_piano()
check("D4 rimesso a posto", cv.preview_note == "qui verrà inciso")

w.ctl.disconnect_port()
w.editor.dirty = False
w.close()
spin(0.2)
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
