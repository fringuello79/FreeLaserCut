# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16, lotto dei rapporti dell'11/12/2026.

A  FLC-20261210-2000-A2DF: «Testo variabile» non si apriva con un codice QR variabile («TypeError: expected string or
   bytes-like object, got 'bool'»): l'anteprima prendeva `text` del codice, che lì è il sì/no della scritta sotto.
B  LUCIO-20261210-1824-051E: «Personalizza la barra» sembrava non aggiungere niente: con la finestra stretta i comandi
   scelti finivano sotto la «»» della barra. Ora, se non ci stanno, vanno su una riga loro, sotto.
C  FLC-20261210-1453-3C97: la calibrazione partiva con una camera che dava un'immagine nera di 160 × 120: ora lo dice.
D  FLC-20261210-2003-8E92: striscia scura sotto la foto del piano = zona fuori dalla calibrazione: ora lo scrive.
E  FLC-20261210-2156-AB59: «Vettorizza immagine» con zoom, spostamento e «Solo una zona».
F  FLC-20261210-1035-C49E: «QTcpSocket already deleted»: le connessioni chiuse non si toccano più.
G  Catalogo: TOOCAA L2, Longer Ray5 MiniS, Laservii M1s (dalle pagine dei produttori).
X  guasti voluti.
Uso: python tests/test_v2316_lotto_1112.py [classica|banco]
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))
from freelasercut import machines  # noqa: E402
from freelasercut.core import trace, variables  # noqa: E402
from freelasercut.core.document import CodeShape, TextShape  # noqa: E402
from freelasercut.ui import dialogs_vars  # noqa: E402
from freelasercut.ui.dialogs_vars import VariablesDialog  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(n=20):
    for _ in range(n):
        app.processEvents()


w = MainWindow()
w.show()
spin()

# ---------------------------------------------------------------- A  testo variabile con un codice QR
qr = CodeShape("qr", "https://esempio.it/{N:3}", text=True)
qr_plain = CodeShape("qr", "SN{N}", text=False)
txt = TextShape("Ciao {N}") if "text" in TextShape.__init__.__code__.co_varnames else None
variables.STATE.update({"serial": 7, "step": 1, "pad": 0})
texts = [qr, qr_plain] + ([txt] if txt is not None else [])
try:
    d = VariablesDialog(texts, w)
    prev = d.preview.text()
    ok_a = True
except Exception as ex:  # noqa: BLE001
    prev, ok_a = repr(ex), False
check("A1 la finestra si apre con un codice QR variabile che stampa la scritta sotto (text=True)", ok_a, prev)
check("A2 l'anteprima mostra i dati del codice con il numero al posto della variabile",
      ok_a and "https://esempio.it/007" in prev and "SN7" in prev, prev)
if txt is not None:
    check("A3 e un testo variabile normale come prima", "Ciao 7" in prev, prev)
check("A4 _source: codice → dati, testo → testo, valore strano → niente errore",
      dialogs_vars._source(qr) == "https://esempio.it/{N:3}" and dialogs_vars._source(qr_plain) == "SN{N}"
      and isinstance(dialogs_vars._source(type("X", (), {"text": True, "data": None})()), str))
if ok_a:
    d.reject()
vero_src = dialogs_vars._source
dialogs_vars._source = lambda t: getattr(t, "text", None) or getattr(t, "data", "")  # come nella 0.23.15
try:
    VariablesDialog(texts, w).reject()
    rotto = False
except TypeError:
    rotto = True
finally:
    dialogs_vars._source = vero_src
check("X2 guasto voluto (la lettura di prima): la finestra torna a non aprirsi — A1 lo coglie", rotto)

# ---------------------------------------------------------------- B  barra personalizzata
if UI == "banco":
    check("B0 Banco: la riga dei comandi scelti non si vede", not w.fav_row.isVisible())
else:
    favs = ["photo", "variables"]
    w.resize(1920, 900)
    spin()
    w.set_fav_bar(favs)
    spin()
    in_main = all(w.main_bar.widgetForAction(w.acts[k]) is not None for k in favs)
    check("B1 finestra larga: i comandi scelti stanno nella barra in alto, come prima, e la riga sotto non c'è",
          in_main and not w._fav_in_row and not w.fav_row.isVisible())
    w.resize(860, 700)
    spin(40)
    vis = [w.fav_row.widgetForAction(w.acts[k]) for k in favs]
    check("B2 finestra stretta (1280 px a scala 1,5): i comandi scelti vanno nella riga sotto, visibili, in ordine",
          w._fav_in_row and w.fav_row.isVisible() and all(v is not None and v.isVisible() for v in vis)
          and [a for a in w.fav_row.actions()] == [w.acts[k] for k in favs], (w._fav_in_row, w.fav_row.isVisible()))
    check("B3 …e non restano anche nella barra in alto (niente doppioni)",
          all(w.main_bar.widgetForAction(w.acts[k]) is None for k in favs))
    check("B4 la riga sta sopra la barra delle misure", w.fav_row.geometry().bottom() <= w.numeric.geometry().top() + 1,
          (w.fav_row.geometry(), w.numeric.geometry()))
    w.resize(1920, 900)
    spin(40)
    check("B5 allargata di nuovo: tornano nella barra in alto e la riga sparisce",
          not w._fav_in_row and not w.fav_row.isVisible()
          and all(w.main_bar.widgetForAction(w.acts[k]) is not None for k in favs))
    w.resize(860, 700)
    spin(40)
    w.set_fav_bar([])
    spin()
    check("B6 lista vuota con la finestra stretta: nessuna riga vuota", not w.fav_row.isVisible() and not w.fav_row.actions())
    pm = w.createPopupMenu()
    check("B7 la riga non compare fra le barre da mostrare o nascondere",
          w.fav_row.toggleViewAction() not in pm.actions() or not w.fav_row.toggleViewAction().isVisible())
    w.set_fav_bar(favs)
    spin()
    # X1 guasto voluto: senza la riga, nella finestra stretta i comandi restano sotto la «»»
    vero = w._fav_fit
    w._fav_fit = lambda: True
    w.apply_fav_bar(favs)
    spin(40)
    hidden = [not w.main_bar.widgetForAction(w.acts[k]).isVisible() for k in favs]
    check("X1 guasto voluto (comandi sempre nella barra): con la finestra stretta non si vedono — B2 lo coglie",
          all(hidden), hidden)
    w._fav_fit = vero
    w.set_fav_bar([])
    w.resize(1280, 800)
    spin()

# ---------------------------------------------------------------- C, D  camera del piano
cam = w.camera


class FintaCamera:
    index = 1
    mode = "msmf"

    def __init__(self, black=False, size=(1280, 960)):
        self.black, self.size = black, size


vera_src = cam.src
cam.src = FintaCamera(black=True, size=(160, 120))
m1 = cam._cal_missing()
cam.src = FintaCamera(black=False, size=(160, 120))
m2 = cam._cal_missing()
cam.src = FintaCamera(black=False, size=(1280, 960))
m3 = cam._cal_missing()
cam.src = FintaCamera(black=False, size=(0, 0))
m4 = cam._cal_missing()
check("C1 camera nera: la calibrazione non parte e il messaggio dice di scegliere l'altra con ⟳",
      "nera" in m1 and "⟳" in m1, m1)
check("C2 immagine di 160 × 120: non parte e il messaggio scrive la misura", "160 × 120" in m2 and "⟳" in m2, m2)
check("C3 camera buona: si passa al controllo di prima (macchina da collegare)", "Connetti" in m3, m3)
check("C4 misura non ancora nota: nessun blocco in più", "Connetti" in m4, m4)
cam.src = FintaCamera(black=False, size=(1280, 960))
cam.calibrate()
check("C5 «Calibra» con la camera nera… (qui buona ma scollegata): il testo sotto il pulsante spiega",
      "Connetti" in cam.cal_text.text())
cam.src = FintaCamera(black=True, size=(1280, 960))
cam.calibrate()
check("C6 «Calibra» con la camera nera: il testo sotto il pulsante lo dice", "nera" in cam.cal_text.text(),
      cam.cal_text.text())
cam.src = vera_src

from freelasercut.camera_calib import CameraModel  # noqa: E402

mod = CameraModel(np.eye(3), None, 0, (0, 0), (1, 1), (410, 380), (1280, 960), rms_mm=0.98, max_mm=1.5, n_points=9)
mod.valid = (0.0, 62.0, 410.0, 318.0)
vecchio = (cam.model, cam.src)
cam.src = FintaCamera()
cam.model = mod
cam.update_state()
st = cam.state.text()
check("D1 calibrazione che copre solo una parte del piano: lo stato dice quale parte e perché il resto è scuro",
      "✓ Calibrata" in st and "Y 62–380" in st and "scura" in st, st)
mod.valid = None
cam.update_state()
check("D2 calibrazione su tutto il piano: lo stato è come prima, senza la riga in più", "scura" not in cam.state.text())
cam.model, cam.src = vecchio
cam.update_state()

# ---------------------------------------------------------------- E  vettorizza: zona e zoom
H, W = 200, 400  # 40 × 20 mm a 10 px/mm
dark = np.zeros((H, W), np.float32)
dark[40:80, 40:80] = 1.0  # quadrato in alto a sinistra: x 4–8 mm, y 12–16 mm
dark[120:180, 300:360] = 1.0  # quadrato in basso a destra: x 30–36 mm, y 2–8 mm
p_all, i_all = trace.trace(dark, 40.0, 20.0, detail=1.0, smooth=0.0, min_size_mm=0.0)
p_zone, i_zone = trace.trace(dark, 40.0, 20.0, detail=1.0, smooth=0.0, min_size_mm=0.0, area=(25, 0, 40, 10))
r = p_zone.boundingRect()
check("E1 tutta l'immagine: due forme", i_all["curves"] == 2, i_all)
check("E2 solo la zona in basso a destra: una forma sola, al suo posto (x 30–36, y 2–8 mm, entro 0,2 mm)",
      i_zone["curves"] == 1 and abs(r.left() - 30) < 0.2 and abs(r.right() - 36) < 0.2 and abs(r.top() - 2) < 0.2
      and abs(r.bottom() - 8) < 0.2, (i_zone, r))
p_rev, _ = trace.trace(dark, 40.0, 20.0, area=(40, 10, 25, 0), detail=1.0, smooth=0.0, min_size_mm=0.0)
check("E3 la zona scritta al contrario (angoli scambiati) dà lo stesso risultato",
      p_rev.boundingRect() == p_zone.boundingRect())
p_out, i_out = trace.trace(dark, 40.0, 20.0, area=(50, 30, 60, 40))
check("E4 zona fuori dall'immagine o vuota: nessuna forma e nessun errore", p_out.isEmpty() and i_out["curves"] == 0)
vero_crop = trace.crop_area
trace.crop_area = lambda d_, w_, h_, a_: (d_, 0.0, 0.0, w_, h_)  # guasto voluto: la zona non conta
try:
    _, i_bad = trace.trace(dark, 40.0, 20.0, detail=1.0, smooth=0.0, min_size_mm=0.0, area=(25, 0, 40, 10))
finally:
    trace.crop_area = vero_crop
check("X4 guasto voluto (zona ignorata): tornano due forme — E2 lo coglie", i_bad["curves"] == 2, i_bad)
cut = trace.crop_area(dark, 40.0, 20.0, (25, 0, 40, 10))
check("E5 il ritaglio è allineato ai pixel e misura quanto la zona", cut is not None and cut[0].shape == (100, 150)
      and abs(cut[1] - 25) < 1e-6 and abs(cut[2]) < 1e-6, None if cut is None else (cut[0].shape, cut[1:]))

from PIL import Image  # noqa: E402

from freelasercut.core.document import ImageShape  # noqa: E402
from freelasercut.ui.dialogs_trace import TraceDialog  # noqa: E402

pil = Image.fromarray(((1.0 - dark) * 255).astype(np.uint8), "L")
try:
    img = ImageShape("prova", 40.0, 20.0)
except TypeError:
    img = type("Img", (), {"w": 40.0, "h": 20.0, "brightness": 0, "contrast": 0, "gamma": 1.0})()
td = TraceDialog(img, pil, 1, w)
td.show()
spin()
check("E6 la finestra ha «Solo una zona», «Tutta l'immagine» (spento finché non c'è una zona) e «Vedi tutto»",
      td.b_zone.isCheckable() and not td.b_all.isEnabled() and td.b_fit is not None)
v = td.view
c0 = v.to_mm(QPointF(v.width() / 2, v.height() / 2))
ev = QWheelEvent(QPointF(v.width() / 2, v.height() / 2), v.mapToGlobal(QPointF(v.width() / 2, v.height() / 2)),
                 QPoint(0, 0), QPoint(0, 240), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
app.sendEvent(v, ev)
c1 = v.to_mm(QPointF(v.width() / 2, v.height() / 2))
check("E7 la rotella ingrandisce (due scatti = ×1,56) tenendo fermo il punto sotto il mouse",
      abs(v.zoom - 1.5625) < 1e-6 and abs(c0[0] - c1[0]) < 1e-6 and abs(c0[1] - c1[1]) < 1e-6, (v.zoom, c0, c1))
td.b_fit.click()
check("E8 «Vedi tutto» torna all'immagine intera", v.zoom == 1.0 and v.center is None)
td.b_zone.setChecked(True)
check("E9 «Solo una zona»: il trascinamento sceglie il rettangolo", v.picking)
a = v.to_screen(25, 10)
b = v.to_screen(40, 0)
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402


def mouse(kind, pt, btn=Qt.LeftButton):
    app.sendEvent(v, QMouseEvent(kind, pt, v.mapToGlobal(pt), btn, btn if kind != QEvent.MouseButtonRelease else
                                 Qt.NoButton, Qt.NoModifier))


mouse(QEvent.MouseButtonPress, a)
mouse(QEvent.MouseMove, b)
mouse(QEvent.MouseButtonRelease, b)
td.timer.stop()
td._run()
rz = td.result.boundingRect() if td.result is not None else None
check("E10 dopo il rettangolo si vettorizza solo quella zona; il pulsante torna normale e «Tutta l'immagine» si accende",
      v.zone is not None and not td.b_zone.isChecked() and td.b_all.isEnabled() and rz is not None
      and rz.left() > 25 and "zona" in td.info.text(), (v.zone, rz, td.info.text()))
td.b_all.click()
td.timer.stop()
td._run()
check("E11 «Tutta l'immagine»: di nuovo tutte e due le forme", v.zone is None and "2 tracciati" in td.info.text(),
      td.info.text())
pan0 = v.center
v.set_zoom(4.0)
mouse(QEvent.MouseButtonPress, QPointF(100, 100))
mouse(QEvent.MouseMove, QPointF(140, 100))
mouse(QEvent.MouseButtonRelease, QPointF(140, 100))
check("E12 ingrandita, il trascinamento sposta la vista (senza scegliere una zona)", v.center is not None
      and v.center != pan0 and v.zone is None, v.center)
td.reject()

# ---------------------------------------------------------------- F  connessioni chiuse
from PySide6.QtNetwork import QTcpSocket  # noqa: E402
from shiboken6 import delete  # noqa: E402

from freelasercut import makerhub_link  # noqa: E402

rx = makerhub_link.Receiver(lambda *a, **k: None, "0.23.16", port=0)
s = QTcpSocket()
rx.socks[s] = None
delete(s)
try:
    rx._read(s)
    rx._idle(s)
    rx._reply(s, b"x")
    ok_f = True
    why = ""
except RuntimeError as ex:
    ok_f, why = False, str(ex)
check("F1 lettura, attesa e risposta su una connessione già distrutta: nessun errore e la connessione esce dall'elenco",
      ok_f and s not in rx.socks, why)
check("F2 _alive: vero per una connessione viva, falso per una distrutta",
      makerhub_link._alive(QTcpSocket()) and not makerhub_link._alive(s))
vero_alive = makerhub_link._alive
makerhub_link._alive = lambda o: True
s3 = QTcpSocket()
rx.socks[s3] = None
delete(s3)
try:
    rx._read(s3)
    rotto = False
except RuntimeError:
    rotto = True
finally:
    makerhub_link._alive = vero_alive
check("X3 guasto voluto (senza il controllo): torna «already deleted» — F1 lo coglie", rotto)
from freelasercut import remote  # noqa: E402

srv = getattr(w, "remote", None) or getattr(w, "_remote", None)
if srv is None:
    try:
        srv = remote.RemoteServer(w)
    except Exception:  # noqa: BLE001
        srv = None
if srv is not None:
    s2 = QTcpSocket()
    delete(s2)
    try:
        srv._read(s2)
        ok_r = True
    except RuntimeError:
        ok_r = False
    check("F3 collegamento con Claude: un segnale arrivato dopo la chiusura non dà errore", ok_r)

# ---------------------------------------------------------------- G  catalogo
CAT = {c[0]: c for c in machines.CATALOG}
ATTESE = {"TOOCAA L2 10W": ("TOOCAA", 395, 395, "10 W", 24000), "TOOCAA L2 20W": ("TOOCAA", 395, 395, "20 W", 24000),
          "Longer Ray5 MiniS 10W": ("Longer", 130, 120, "10 W", 12000),
          "Longer Ray5 MiniS 5,5W": ("Longer", 130, 120, "5,5 W", 12000),
          "Laservii M1s 12W": ("Laservii", 305, 205, "12 W", 36000),
          "Laservii M1s 24W": ("Laservii", 285, 205, "24 W", 36000)}
check("G1 le sei voci con i valori delle pagine dei produttori",
      all(n in CAT and tuple(CAT[n][1:6]) == v for n, v in ATTESE.items()), [CAT.get(n) for n in ATTESE])
names = machines.catalog_names()
check("G2 sceglibili dall'elenco, senza doppioni", all(n in names for n in ATTESE) and len(names) == len(set(names)))
check("G3 fonte di ogni voce: la pagina del produttore",
      all(str(machines.SOURCES.get(n, "")).startswith("https://") for n in ATTESE)
      and all(dom in machines.SOURCES[n] for n, dom in (("TOOCAA L2 20W", "toocaa.com"),
                                                          ("Longer Ray5 MiniS 10W", "longer.net"),
                                                          ("Laservii M1s 12W", "laservii.com"))))
check("G4 punto del laser dichiarato", machines.SPOTS["TOOCAA L2 20W"] == (0.15, 0.27)
      and machines.SPOTS["Longer Ray5 MiniS 10W"] == (0.06, 0.06) and machines.SPOTS["Laservii M1s 12W"] == (0.05, 0.08))
check("G5 TOOCAA: 400 × 395 senza dire quale lato è X → 395 × 395 e la nota lo dice",
      machines.AREA_NOTE.get("TOOCAA L2 20W") == (400, 395) and "400" in machines.NOTES.get("TOOCAA L2 20W", ""))
check("G6 tutte «solo dall'elenco» (nessuna scheda vera vista)", set(ATTESE) <= machines.SOLO_ELENCO)
IMP = {k: str(v) for k, v in {20: 1, 21: 1, 22: 1, 30: 1000, 31: 0, 32: 1, 100: 80, 101: 80, 110: 12000,
                              111: 12000, 120: 500, 121: 500, 130: 130, 131: 130}.items()}
lgt = machines.identify(banner=("Grbl 1.1f ['$' for help]",), info=["[VER:1.1f.20230101:LONGER]", "[OPT:V,15,128]"],
                        settings=IMP)
check("G7 una scheda Longer 130 × 130 resta la «Longer Ray5 Mini» di prima", lgt.model == "Longer Ray5 Mini",
      (lgt.model, lgt.candidates))
manca = []
for lg in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
    for k in ("Solo una zona", "Tutta l'immagine", "Vedi tutto", "I tuoi comandi",
              "Rotella: ingrandisci · trascina: sposta · doppio clic: vedi tutto",
              "Trascina un rettangolo sulla parte da vettorizzare", "solo la zona scelta"):
        if not cat.get(k) or (cat[k] == k and (lg, k) != ("es", "Solo una zona")):  # in spagnolo si dice uguale
            manca.append((lg, k))
    for k in [k for k in cat if k.startswith("La telecamera scelta dà un'immagine nera") or
              k.startswith("La telecamera scelta manda immagini troppo piccole") or k.startswith("La foto copre X")]:
        if not cat[k] or cat[k] == k:
            manca.append((lg, k[:30]))
    trovate = sum(1 for k in cat if k.startswith(("La telecamera scelta dà", "La telecamera scelta manda",
                                                  "La foto copre X")))
    if trovate != 3:
        manca.append((lg, "frasi della camera", trovate))
check("T1 frasi nuove tradotte nelle cinque lingue", not manca, manca[:5])

w.editor.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.stdout.flush()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
