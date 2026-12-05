# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — foto enormi e memoria (rapporto di Marcello, FLC-20261204-1758-1306).

Nel rapporto: «ArrayMemoryError: Unable to allocate 850 MiB for an array with shape (8251, 13501) and data type
float64». La traccia nel registro del rapporto (flc.log, 1/12/2026 11:40) dice dove: «Contorno» (frame_job) →
build_job → gcode._image_lines → imaging.sample_to_grid → np.meshgrid. È la griglia del laser di una foto:
13501 × 8251 punti, cioè 111 milioni. Tre minuti prima lo stesso registro ha un altro errore di memoria, nel calcolo
dei tempi di un lavoro da 39 milioni di movimenti (gcode_preview.plan_time_arrays): stessa foto, stessa causa. Le
coordinate di tutta la griglia stavano in memoria in otto tabelle a 64 bit (quasi 7 GB) e il programma si fermava con
un errore che non diceva cosa fare.
Ora: A la griglia si calcola a fasce di righe, con gli stessi conti punto per punto; B il G-code delle foto è quello
della 0.23.11 (impronte prese dalla versione pubblicata); C la memoria usata oltre al risultato è quella di una
fascia; D se la memoria non basta lo stesso, «Prepara il lavoro» lo dice e dice cosa fare, e il lavoro di prima
resta; X guasti voluti.
Uso: python tests/test_v2312_foto_memoria.py [classica|banco]
"""
import hashlib
import json
import os
import sys
import tempfile
import tracemalloc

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
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
avvisi = []
QMessageBox.warning = staticmethod(lambda *a, **k: (avvisi.append(a[1:3]), QMessageBox.Ok)[1])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut.core import gcode, imaging  # noqa: E402
from freelasercut.core.document import Document, ImageShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

FASCIA = imaging.GRID_STRIP_CELLS


# ------------------------------------------------------------------ i conti di prima (0.23.11), per il confronto
def prima_campiona(dark, t, shape_w, shape_h, x0, y0, nx, ny, step):
    H, W = dark.shape
    jj, ii = np.meshgrid(np.arange(nx, dtype=np.float64), np.arange(ny, dtype=np.float64))
    bx = x0 + jj * step
    by = y0 + ii * step
    lx = t.m11() * bx + t.m21() * by + t.m31()
    ly = t.m12() * bx + t.m22() * by + t.m32()
    px = (lx / shape_w) * W - 0.5
    py = (1.0 - ly / shape_h) * H - 0.5
    out = cv2.remap(dark.astype(np.float32), px.astype(np.float32), py.astype(np.float32),
                    cv2.INTER_AREA if step * W / shape_w < 1 else cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
    out[~((lx >= 0) & (lx <= shape_w) & (ly >= 0) & (ly <= shape_h))] = 0.0
    return out


def prima_dentro(t, shape_w, shape_h, x0, y0, nx, ny, step):
    jj, ii = np.meshgrid(np.arange(nx, dtype=np.float64), np.arange(ny, dtype=np.float64))
    bx = x0 + jj * step
    by = y0 + ii * step
    lx = t.m11() * bx + t.m21() * by + t.m31()
    ly = t.m12() * bx + t.m22() * by + t.m32()
    return (lx >= 0) & (lx <= shape_w) & (ly >= 0) & (ly <= shape_h)


def casi(n, seme):
    """Foto e griglie a caso (seme fisso): dritte, ruotate, specchiate, in parte o del tutto fuori dalla foto."""
    rng = np.random.default_rng(seme)
    for _ in range(n):
        H, W = int(rng.integers(5, 300)), int(rng.integers(5, 300))
        dark = rng.random((H, W)).astype(np.float32)
        w, h = float(rng.uniform(5, 200)), float(rng.uniform(5, 200))
        step = float(rng.choice([0.03, 0.05, 0.08, 0.1, 0.2, 0.5]))
        t = QTransform()
        t.translate(float(rng.uniform(0, 100)), float(rng.uniform(0, 100)))
        t.rotate(float(rng.choice([0, 0, 13.7, 90, 180, -45])))
        t.scale(float(rng.choice([1, 1, -1, 0.5, 2.3])), float(rng.choice([1, 1, -1, 1.7])))
        inv, _ok = t.inverted()
        r = t.mapRect(__import__("PySide6.QtCore", fromlist=["QRectF"]).QRectF(0, 0, w, h))
        x0, y0 = r.left() + float(rng.uniform(-3, 3)), r.top() + float(rng.uniform(-3, 3))
        nx, ny = int(rng.integers(1, 500)), int(rng.integers(1, 500))
        yield dark, inv, w, h, x0, y0, nx, ny, step


# ------------------------------------------------------------------ A: stessi conti, punto per punto
print("A. La griglia a fasce dà gli stessi numeri")
for fascia, nome in ((FASCIA, "fasce di serie"), (5000, "fasce da 5000 celle"), (37, "fasce più strette di una riga")):
    imaging.GRID_STRIP_CELLS = fascia
    diversi, accesi, n = [], 0, 0
    for k, (dark, inv, w, h, x0, y0, nx, ny, step) in enumerate(casi(60, 2312)):
        a = prima_campiona(dark, inv, w, h, x0, y0, nx, ny, step)
        b = imaging.sample_to_grid(dark, inv, w, h, x0, y0, nx, ny, step)
        c = prima_dentro(inv, w, h, x0, y0, nx, ny, step)
        d = imaging.grid_inside(inv, w, h, x0, y0, nx, ny, step)
        n += 1
        accesi += bool((b > 0).any())
        if not (a.shape == b.shape == (ny, nx) and a.dtype == b.dtype == np.float32 and np.array_equal(a, b)
                and c.dtype == d.dtype == np.bool_ and np.array_equal(c, d)):
            diversi.append(k)
    check(f"A {nome}: 60 foto a caso, campionamento e «dentro la foto» identici a prima, bit per bit "
          f"({accesi} con punti accesi)", not diversi and accesi >= 40, (diversi, accesi))
imaging.GRID_STRIP_CELLS = FASCIA
fasce = list(imaging._grid_strips(13501, 8251))
check("A4 la griglia del rapporto (13501 × 8251): fasce contigue che coprono tutte le righe, nessuna oltre le "
      "2 milioni di celle", fasce[0][0] == 0 and fasce[-1][1] == 8251
      and all(a[1] == b[0] for a, b in zip(fasce, fasce[1:])) and max((b - a) * 13501 for a, b in fasce) <= FASCIA,
      (len(fasce), fasce[:2]))
check("A5 casi al limite: una sola riga, una sola colonna, griglia più larga di una fascia",
      list(imaging._grid_strips(10, 1)) == [(0, 1)] and list(imaging._grid_strips(1, 3)) == [(0, 3)]
      and list(imaging._grid_strips(FASCIA * 3, 2)) == [(0, 1), (1, 2)])

# ------------------------------------------------------------------ B: il G-code è quello della 0.23.11
print("B. Il G-code delle foto non cambia")
ATTESE = {"dritta": (28760, "756043940ae43634cfc0"), "ruotata": (12899, "8f4a8f0a3eaa03a04bb9"),
          "trasparente": (38152, "002d671a16bdd7053753")}  # prese dalla 0.23.11 pubblicata (commit fbe47c2)


def lavori():
    out = {}
    for nome, modo, dpi, rot, alpha in (("dritta", "floyd", 254, 0, False), ("ruotata", "grayscale", 127, 17.5, False),
                                         ("trasparente", "floyd", 318, -30, True)):
        doc = Document()
        yy, xx = np.mgrid[0:90, 0:140]
        im = Image.fromarray(((xx * 13 + yy * 7 + (xx * yy) // 5) % 256).astype(np.uint8), "L")
        if alpha:
            al = np.full((90, 140), 255, np.uint8)
            al[:30, :50] = 0
            im = Image.merge("LA", (im, Image.fromarray(al, "L"))).convert("RGBA")
        doc.images["f"] = im
        s = ImageShape("f", 28, 18, layer=0)
        t = QTransform()
        t.translate(120, 150)
        t.rotate(rot)
        s.apply(t)
        doc.add(s)
        if alpha:
            s.brightness = 20
        cs = doc.layer(0)
        cs.mode, cs.dither, cs.dpi, cs.power_max, cs.speed = "image", modo, dpi, 60, 6000
        job = gcode.generate(doc, MachineProfile())
        out[nome] = (len(job.lines), hashlib.sha256("\n".join(job.lines).encode()).hexdigest()[:20])
    return out


ora = lavori()
check("B1 tre foto (dritta a punti, ruotata in scala di grigi, con trasparenza e luminosità): G-code identico alla "
      "0.23.11", ora == ATTESE, ora)
imaging.GRID_STRIP_CELLS = 50
strette = lavori()
imaging.GRID_STRIP_CELLS = FASCIA
check("B2 lo stesso con fasce da 50 celle (centinaia di fasce per foto)", strette == ATTESE, strette)

# ------------------------------------------------------------------ C: memoria
print("C. Memoria")


def picco(nx, ny):
    dark = np.linspace(0, 1, 200 * 300, dtype=np.float32).reshape(200, 300)
    inv, _ok = QTransform.fromTranslate(10, 10).inverted()
    tracemalloc.start()
    out = imaging.sample_to_grid(dark, inv, nx * 0.1, ny * 0.1, 10.05, 10.05, nx, ny, 0.1)
    keep = imaging.grid_inside(inv, nx * 0.1, ny * 0.1, 10.05, 10.05, nx, ny, 0.1)
    _now, top = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return top, out.nbytes + keep.nbytes, float(out.mean()), bool(keep.all())


imaging.GRID_STRIP_CELLS = 200_000
top, utile, media, tutto = picco(4000, 3000)  # 12 milioni di punti
imaging.GRID_STRIP_CELLS = FASCIA
check("C1 12 milioni di punti con fasce da 200 mila celle: memoria al massimo il risultato più 25 MB (prima: otto "
      "tabelle a 64 bit, 768 MB)", top < utile + 25e6 and utile == 12_000_000 * 5 and 0.3 < media < 0.7 and tutto,
      (round(top / 1e6), round(utile / 1e6), media, tutto))
top2, utile2, _m, _t = picco(3000, 2000)  # 6 milioni di punti, fasce di serie
check("C2 con le fasce di serie (2 milioni di celle) il di più non supera 160 MB, qualunque sia la foto",
      top2 < utile2 + 160e6, (round(top2 / 1e6), round(utile2 / 1e6)))

# ------------------------------------------------------------------ D: se la memoria non basta, il programma lo dice
print("D. «Prepara il lavoro» senza memoria")
from freelasercut.ui import main_window as mw  # noqa: E402

w = mw.MainWindow()
w.show()
app.processEvents()
doc = w.editor.doc
yy, xx = np.mgrid[0:60, 0:80]
doc.images["grande"] = Image.fromarray(((xx * 3 + yy * 2) % 256).astype(np.uint8), "L")
foto = ImageShape("grande", 300, 200, layer=0)
foto.apply(QTransform.fromTranslate(20, 20))
doc.add(foto)
cs = doc.layer(0)
cs.mode, cs.dpi = "image", 254
punti = w._photo_dots()
check("D0 la foto di prova: 300 × 200 mm a 254 punti per pollice, 6 milioni di punti", 5.9e6 < punti < 6.1e6, punti)
ERR = np._core._exceptions._ArrayMemoryError((8251, 13501), np.dtype("float64"))  # l'errore del rapporto
check("D1 l'errore del rapporto è un MemoryError («Unable to allocate 850. MiB…»)",
      isinstance(ERR, MemoryError) and "850. MiB" in str(ERR) and "(8251, 13501)" in str(ERR), str(ERR))
vero_campiona = imaging.sample_to_grid


def senza_memoria(*a, **k):
    raise ERR


sentinella = object()
w.job = sentinella
imaging.sample_to_grid = senza_memoria
avvisi.clear()
os.environ.pop("FLC_NO_DIALOGS", None)
esito, errore = "?", None
try:
    esito = w.build_job()
except BaseException as ex:  # noqa: BLE001
    errore = ex
os.environ["FLC_NO_DIALOGS"] = "1"
imaging.sample_to_grid = vero_campiona
check("D2 la memoria finisce mentre si campiona la foto: nessun errore del programma, il lavoro non c'è",
      errore is None and esito is None, (errore, esito))
check("D3 il lavoro di prima resta com'era", w.job is sentinella)
testo = avvisi[0][1] if avvisi else ""
check("D4 un solo avviso «Memoria insufficiente» che dice quanti punti sono e cosa fare",
      len(avvisi) == 1 and avvisi[0][0] == "Memoria insufficiente" and "6.0 milioni di punti" in testo
      and "Rimpicciolisci la foto" in testo and "punti per pollice" in testo, avvisi)
check("D5 il cursore di attesa è tolto e la barra di stato lo dice",
      QApplication.overrideCursor() is None and "memoria insufficiente" in w.statusBar().currentMessage(),
      w.statusBar().currentMessage())
check("D6 la conferma «Foto molto grande» verrà richiesta di nuovo", getattr(w, "_big_photo_ok", None) is False)
doc.remove([foto])
vero_genera = gcode.generate


def genera_senza_memoria(*a, **k):
    raise MemoryError()


gcode.generate = genera_senza_memoria
avvisi.clear()
os.environ.pop("FLC_NO_DIALOGS", None)
try:
    esito, errore = w.build_job(), None
except BaseException as ex:  # noqa: BLE001
    esito, errore = "?", ex
os.environ["FLC_NO_DIALOGS"] = "1"
gcode.generate = vero_genera
testo = avvisi[0][1] if avvisi else ""
check("D7 senza foto (memoria finita per altro): avviso senza numeri di punti, con il consiglio giusto",
      errore is None and esito is None and len(avvisi) == 1 and "milioni" not in testo
      and "Chiudi gli altri programmi" in testo, (errore, avvisi))
doc.add(foto)
w._big_photo_ok = False
lavoro = w.build_job()
check("D8 con la memoria che basta il lavoro si prepara come sempre", lavoro is not None and w.job is lavoro
      and len(lavoro.lines) > 1000, type(lavoro))
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    c = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    for chiave in (w.last_no_memory, "Lavoro non preparato: memoria insufficiente", "Memoria insufficiente"):
        if not c.get(chiave) or c[chiave] == chiave:
            mancano.append((lingua, chiave[:30]))
check("D9 i messaggi sono tradotti nelle cinque lingue", not mancano, mancano)

# ------------------------------------------------------------------ X: guasti voluti
print("X. Guasti voluti")
imaging.GRID_STRIP_CELLS = 10 ** 12  # una fascia sola: come prima
top, utile, _m, _t = picco(4000, 3000)
imaging.GRID_STRIP_CELLS = FASCIA
check("X1 guasto «niente fasce»: la memoria torna a essere molte volte il risultato (C1 lo vede)", top > utile * 5,
      (round(top / 1e6), round(utile / 1e6)))
vero_local = imaging._grid_local
imaging._grid_local = lambda t, x0, y0, nx, a, b, step: vero_local(t, x0, y0, nx, 0, b - a, step)
rotte = lavori()
imaging._grid_local = vero_local
check("X2 guasto «ogni fascia riparte dalla riga 0»: con le fasce di serie le foto piccole stanno in una fascia e "
      "non cambiano…", rotte == ATTESE)
imaging.GRID_STRIP_CELLS = 50
imaging._grid_local = lambda t, x0, y0, nx, a, b, step: vero_local(t, x0, y0, nx, 0, b - a, step)
rotte = lavori()
imaging._grid_local = vero_local
imaging.GRID_STRIP_CELLS = FASCIA
check("X3 …ma con fasce strette il G-code cambia: B2 lo vede", all(rotte[k] != ATTESE[k] for k in ATTESE), rotte)
vero_bj = mw.MainWindow._job_no_memory
mw.MainWindow._job_no_memory = lambda self, dots: (_ for _ in ()).throw(ERR)
gcode.generate = genera_senza_memoria
try:
    w.build_job()
    passa = True
except MemoryError:
    passa = False
gcode.generate = vero_genera
mw.MainWindow._job_no_memory = vero_bj
check("X4 guasto «l'errore di memoria non viene raccolto»: il programma si ferma con l'errore (D2 lo vede)", not passa)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
w._dirty = False if hasattr(w, "_dirty") else None
w.close()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
