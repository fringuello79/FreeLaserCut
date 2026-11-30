# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Ale, 30/11 19:25–19:28: anteprime della Galleria «bruttine», disordinate, ogni lavoro occupa
troppo). Con il servizio finto della Galleria (tests/galleria_finta.py) e anteprime larghe, alte, con tanto bianco,
tutte bianche e rovinate:
- caselle quadrate tutte uguali, senza il bianco intorno e tagliate al centro per riempire il quadrato;
- titolo su una riga (tagliato con «…»), stelle sotto;
- anteprima intera fermandosi con il mouse (mezzo secondo) e cliccando (scheda a destra);
- cursore della grandezza, ricordato fra un'apertura e l'altra;
- chi condivide: linee più spesse nell'anteprima e la casella d'esempio nella finestra.
Uso: python tests/test_v2310_galleria_caselle.py [classica|banco]
"""
import io
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="flc_test_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ["FLC_NO_MODULI"] = "1"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
UI = os.environ["FLC_UI"]

from galleria_finta import Finta  # noqa: E402

finta = Finta()
os.environ["FLC_GALLERIA_URL"] = finta.url

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


app = QApplication([])
from freelasercut import galleria as G  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.ui import dialogs_galleria as DG  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(cond=None, secondi=15.0):
    fine = time.time() + secondi
    while time.time() < fine:
        app.processEvents()
        if cond is not None and cond():
            return True
        time.sleep(0.01)
    return cond() if cond is not None else True


def png(w, h, disegna):
    im = Image.new("RGB", (w, h), "white")
    disegna(ImageDraw.Draw(im))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


ANTEPRIME = {
    "largaaaaaa": png(800, 200, lambda d: d.rectangle((0, 0, 799, 199), fill="black")),
    "altaaaaaaa": png(200, 800, lambda d: d.rectangle((0, 0, 199, 799), fill="black")),
    "biancaaaaa": png(800, 800, lambda d: d.rectangle((350, 350, 449, 449), fill="black")),
    "tuttabianc": png(600, 400, lambda d: None),
    "rovinataaa": b"\x89PNG\r\n\x1a\n" + b"\x00" * 40,
}
for n, (ident, dati) in enumerate(ANTEPRIME.items()):
    finta.lavori[ident] = {
        "id": ident, "n": n + 1, "titolo": "Lavoro " + ident + " con un titolo molto lungo che non sta in una riga",
        "descrizione": "", "categoria": "altro", "materiale": "Compensato", "spessore_mm": 3, "laser_famiglia": "",
        "potenza_w": 10, "tipo": "incisione", "larghezza_mm": 120, "altezza_mm": 30, "tempo_s": 60, "licenza": "cc-by",
        "autore_nome": "", "versione_flc": "0.23.10", "foto_n": 0, "stato": "pubblico", "motivo": "",
        "parti": {"anteprima": dati}, "voti": {}, "fatti": set(), "segnalazioni": {}, "scaricati": 0, "inst": "x",
        "chiave": "k", "impronta": "0" * 64}

w = MainWindow()
w.show()
spin(secondi=0.3)
dlg = DG.GalleryDialog(w)
dlg.show()
spin(lambda: len(dlg._img) >= 4 and not dlg.in_corso, 20)
lato = dlg.lato()


def item(ident):
    for i in range(dlg.lista.count()):
        if dlg.lista.item(i).data(Qt.UserRole) == ident:
            return dlg.lista.item(i)
    return None


def icona(ident, lt=None):
    it = item(ident)
    lt = lt or dlg.lato()
    return it.icon().pixmap(lt, lt).toImage() if it is not None and not it.icon().isNull() else None


def scuro(img, x, y):
    return QColor(img.pixel(x, y)).lightness() < 80


def quota_scura(img):
    n = tot = 0
    for y in range(0, img.height(), 3):
        for x in range(0, img.width(), 3):
            tot += 1
            n += QColor(img.pixel(x, y)).lightness() < 80
    return n / max(tot, 1)


check("A0 cinque lavori in elenco, quattro anteprime arrivate (quella rovinata no)",
      dlg.lista.count() == 5 and len(dlg._img) == 4 and "rovinataaa" not in dlg._img, (dlg.lista.count(), list(dlg._img)))
check("A1 grandezza di partenza 110 e caselle quadrate tutte uguali",
      lato == 110 and all(item(i).icon().availableSizes() == [dlg.lista.iconSize()]
                          for i in dlg._img) and dlg.lista.iconSize().width() == dlg.lista.iconSize().height() == 110,
      [item(i).icon().availableSizes() for i in dlg._img])
a = icona("largaaaaaa")
b = icona("altaaaaaaa")
check("A2 anteprima larga e anteprima alta: il quadrato è pieno (tagliato al centro, niente bande bianche)",
      quota_scura(a) > 0.97 and quota_scura(b) > 0.97, (quota_scura(a), quota_scura(b)))
c = icona("biancaaaaa")
check("A3 anteprima con tanto bianco intorno: il bianco va via, il disegno riempie la casella",
      quota_scura(c) > 0.85 and scuro(c, 12, 12) and scuro(c, lato - 12, lato - 12), quota_scura(c))
check("A4 anteprima tutta bianca: casella bianca, niente errori", icona("tuttabianc") is not None
      and quota_scura(icona("tuttabianc")) == 0)
fm = dlg.lista.fontMetrics()
testi = [dlg.lista.item(i).text().split("\n") for i in range(dlg.lista.count())]
check("A5 sotto la casella due righe: titolo tagliato con «…» che sta nella larghezza, poi le stelle",
      all(len(t) == 2 and fm.horizontalAdvance(t[0]) <= lato + 8 and t[0].endswith("…") for t in testi), testi[:2])
g = dlg.lista.gridSize()
check("A6 griglia uniforme appena più grande della casella", g.width() == lato + 16 and g.height() > lato, g)
dlg.resize(1040, 680)
spin(secondi=0.3)
rs = [dlg.lista.visualItemRect(dlg.lista.item(i)) for i in range(dlg.lista.count())]
check("A7 sul video ogni casella ha posto per l'immagine intera e le due righe (nessuna tagliata)",
      all(r.height() >= lato + 2 * fm.height() and r.width() >= lato for r in rs), [(r.width(), r.height()) for r in rs])

# ------------------------------------------------------------------ anteprima intera al passaggio
it = item("largaaaaaa")
dlg.lista.itemEntered.emit(it)
spin(secondi=0.2)
check("B1 appena arrivati sopra la casella: ancora niente", not dlg.fumetto.isVisible())
spin(lambda: dlg.fumetto.isVisible(), 2)
check("B2 dopo mezzo secondo: l'anteprima intera con titolo, materiale e misure",
      dlg.fumetto.isVisible() and "largaaaaaa" in dlg.fumetto.testo.text() and "Compensato 3 mm" in dlg.fumetto.testo.text()
      and "120 × 30" in dlg.fumetto.testo.text(), dlg.fumetto.testo.text())
pm = dlg.fumetto.img.pixmap()
check("B3 l'anteprima del passaggio è intera, non tagliata (proporzione 4:1)",
      pm is not None and abs(pm.width() / pm.height() - 4.0) < 0.2, pm.size() if pm else None)
vuoto = dlg.lista.viewport().rect().bottomRight() - type(dlg.lista.viewport().rect().bottomRight())(5, 5)
ev = QMouseEvent(QEvent.MouseMove, QPointF(vuoto), QPointF(dlg.lista.viewport().mapToGlobal(vuoto)), Qt.NoButton,
                 Qt.NoButton, Qt.NoModifier)
QApplication.sendEvent(dlg.lista.viewport(), ev)
check("B4 il mouse va dove non ci sono caselle: l'anteprima sparisce", not dlg.fumetto.isVisible())
dlg.lista.itemEntered.emit(it)
spin(secondi=0.6)
QApplication.sendEvent(dlg.lista.viewport(), QEvent(QEvent.Leave))
check("B5 il mouse esce dall'elenco: sparisce", not dlg.fumetto.isVisible())

# ------------------------------------------------------------------ clic
dlg.lista.setCurrentItem(item("biancaaaaa"))
spin(secondi=0.1)
gp = dlg.grande.pixmap()
check("C1 clic: nella scheda a destra l'anteprima intera senza il bianco intorno",
      gp is not None and not gp.isNull() and quota_scura(gp.toImage()) > 0.8, quota_scura(gp.toImage()) if gp else None)

# ------------------------------------------------------------------ cursore
dlg.grandezza.setValue(180)
spin(secondi=0.1)
check("D1 cursore a 180: caselle da 180", dlg.lista.iconSize().width() == 180
      and item("largaaaaaa").icon().availableSizes()[0].width() == 180)
check("D2 grandezza ricordata", int(w.qs.value(DG.KEY_LATO)) == 180)
dlg.grandezza.setValue(10)
check("D3 non sotto il minimo né sopra il massimo", dlg.lato() == DG.LATO_MIN)
dlg.grandezza.setValue(180)
dlg.reject()
spin(secondi=0.1)
d2 = DG.GalleryDialog(w)
check("D4 riaperta la Galleria: il cursore è dove era rimasto", d2.lato() == 180 and d2.lista.iconSize().width() == 180)
d2.reject()
w.qs.setValue(DG.KEY_LATO, "rovinato")
d3 = DG.GalleryDialog(w)
check("D5 valore salvato rovinato: grandezza di partenza", d3.lato() == DG.LATO_DI_SOLITO)
d3.reject()

# ------------------------------------------------------------------ chi condivide
doc = w.editor.doc
r = RectShape(100, 100)
w.editor.add([r])
dati, wmm, hmm = G.disegna_anteprima(doc, 800)
from PySide6.QtGui import QImage  # noqa: E402

im = QImage.fromData(dati, "PNG")
col = im.width() // 2
spesse = sum(1 for y in range(im.height() // 3) if QColor(im.pixel(col, y)).lightness() < 235)
check("E1 anteprima condivisa: il bordo è spesso almeno 2 pixel (prima 1,5: spariva nelle caselle)", spesse >= 2, spesse)
mini = DG.casella(im, 110).toImage()
check("E2 anche ridotta a casella il disegno si vede", sum(1 for x in range(110) for y in range(110)
                                                            if QColor(mini.pixel(x, y)).lightness() < 235) > 100)
sd = DG.ShareDialog(w)
check("E3 la finestra Condividi mostra la casella come si vedrà", sd.casella.pixmap() is not None
      and not sd.casella.pixmap().isNull() and sd.casella.pixmap().width() == DG.LATO_DI_SOLITO)
sd.reject()

# ------------------------------------------------------------------ guasti voluti
vero = DG.senza_bianco
DG.senza_bianco = lambda img: img  # guasto: il bianco intorno resta
q = DG.casella(QImage.fromData(ANTEPRIME["biancaaaaa"], "PNG"), 110).toImage()
check("F1 guasto voluto «bianco non tolto»: A3 se ne accorgerebbe", quota_scura(q) < 0.85, quota_scura(q))
DG.senza_bianco = vero

finta.chiudi()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
