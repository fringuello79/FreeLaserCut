# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10: piccole reazioni di Lucio (lucio/reazioni.py, ui/lucio_ui.Pannello.arrossisci).

Le parole che le fanno scattare non sono scritte né nel programma né qui: la prova usa una parola inventata, aggiunta
alle impronte solo per la durata della prova. (A) regole sulla parola; (B) la faccia nel pannello: rosa solo sulle
guance e solo sulla figura, che sale e se ne va, la risposta non cambia; (C) guasti voluti.
Uso: python tests/test_v2310_lucio_reazioni.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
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


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.lucio import reazioni as R  # noqa: E402
from freelasercut.ui import lucio_ui  # noqa: E402

PROVA = "Zorbetta"  # parola inventata, solo per la prova
VERE = set(R._IMPRONTE)

# ------------------------------------------------------------------ A
check("A1 le impronte ci sono (31), ma nessuna parola in chiaro nel file",
      len(VERE) == 31 and all(len(h) == 16 for h in VERE))
check("A3 una parola qualunque non fa arrossire", not R.arrossisce(f"come faccio un cerchio, {PROVA}?"))
R._IMPRONTE = frozenset(VERE | {R.impronta(PROVA)})
check("A4 la parola, con la maiuscola, in mezzo alla frase", R.arrossisce(f"ciao {PROVA}, come stai?"))
check("A5 anche da sola, anche tutta maiuscola", R.arrossisce(PROVA) and R.arrossisce(PROVA.upper()))
check("A6 con l'apostrofo davanti", R.arrossisce(f"l'{PROVA}"))
check("A7 in minuscolo no (può essere una parola comune)", not R.arrossisce(f"la linea {PROVA.lower()}"))
check("A8 dentro un'altra parola no", not R.arrossisce(f"{PROVA}ccio") and not R.arrossisce(f"Super{PROVA.lower()}"))
check("A9 testo vuoto o strano: niente", not R.arrossisce("") and not R.arrossisce(None) and not R.arrossisce("1234 !!"))

# ------------------------------------------------------------------ B
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1280, 800)
w.show()
L = w.lucio
L.chiedi("come faccio un cerchio")
p = L.pannello
app.processEvents()
base = p.faccia.pixmap().toImage()
risposta = p.fumetto.text()


def pixel(img, x, y):
    c = img.pixelColor(x, y)
    return c.red(), c.green(), c.blue(), c.alpha()


def guancia_rosa(img):
    """Quanto è più rossa delle altre del pannello la guancia sinistra della posa attuale (in pixel della faccia)."""
    g = lucio_ui.GUANCE[p._posa]
    k = img.width() / 192.0
    d = 0
    for cx, cy in g:
        r, gr, b, a = pixel(img, int(cx * k), int(cy * k))
        r0, g0, b0, _ = pixel(base, int(cx * k), int(cy * k))
        d += (r - gr) - (r0 - g0)
    return d / len(g)


R._IMPRONTE = frozenset(VERE)
L.chiedi(f"come faccio un cerchio, {PROVA}?")
risposta = p.fumetto.text()
t0 = time.time()
while time.time() - t0 < 3.2:  # lascia finire un eventuale rossore
    app.processEvents()
    time.sleep(0.02)
base = p.faccia.pixmap().toImage()  # stessa domanda, stessa posa, senza rossore
R._IMPRONTE = frozenset(VERE | {R.impronta(PROVA)})
L.chiedi(f"come faccio un cerchio, {PROVA}?")
check("B1 il rossore non cambia la risposta", p.fumetto.text() == risposta)
t0 = time.time()
picco = 0.0
while time.time() - t0 < 1.2:
    app.processEvents()
    picco = max(picco, guancia_rosa(p.faccia.pixmap().toImage()))
    time.sleep(0.02)
check("B2 le guance diventano rosa", picco > 25, f"{picco:.0f}")
img = p.faccia.pixmap().toImage()
diverso_fuori = 0
for y in range(img.height()):
    for x in range(img.width()):
        if pixel(base, x, y)[3] == 0 and pixel(img, x, y) != pixel(base, x, y):
            diverso_fuori += 1
check("B3 il rosa sta solo sulla figura, mai sullo sfondo", diverso_fuori == 0, diverso_fuori)
cambiati = [(x, y) for y in range(img.height()) for x in range(img.width()) if pixel(img, x, y) != pixel(base, x, y)]
k = img.width() / 192.0
vicini = all(min(((x / k - cx) ** 2 + (y / k - cy) ** 2) ** 0.5 for cx, cy in lucio_ui.GUANCE[p._posa]) < 16
             for x, y in cambiati)
check("B4 cambiano solo i pixel delle guance", cambiati and vicini, len(cambiati))
t0 = time.time()
while time.time() - t0 < 3.0:
    app.processEvents()
    time.sleep(0.02)
check("B5 poi il rosa se ne va del tutto", p.faccia.pixmap().toImage() == base)
L.chiedi(f"come faccio un cerchio, {PROVA.lower()}?")
t0, picco = time.time(), 0.0
while time.time() - t0 < 1.0:
    app.processEvents()
    picco = max(picco, guancia_rosa(p.faccia.pixmap().toImage()))
    time.sleep(0.02)
check("B6 in minuscolo nessun rossore", picco < 3, f"{picco:.0f}")
check("B7 ogni posa che si vede nel pannello ha le sue guance",
      set(lucio_ui.GUANCE) == {"evviva", "fermo", "non_so", "saluta"} | {n for n in lucio_ui.GUANCE if n.startswith("indica")}
      and all(lucio_ui.posa(n, 84) is not None for n in lucio_ui.GUANCE))
for n, ((x1, y1), (x2, y2)) in lucio_ui.GUANCE.items():
    pm = lucio_ui.posa(n, 192).toImage()
    ok = all(pm.pixelColor(int(x), int(y)).alpha() > 200 for x, y in ((x1, y1), (x2, y2)))
    if not ok:
        check(f"B8 guance della posa {n} sopra la figura", False)
        break
else:
    check("B8 le guance di tutte le pose cadono sulla figura", True)

# ------------------------------------------------------------------ D domanda del rapporto LUCIO-5E9D (30/11)
m = L._pronto()
for q in ("selezionare solo 1 linea da laserare, escludendo il resto delle linee del disegni",
          "voglio laserare solo una parte", "escludere alcune linee dal lavoro"):
    esito, ss = m.rispondi(q)
    check(f"D1 «{q[:40]}…»: Lucio porta a «Solo gli oggetti selezionati»",
          esito == "risposta" and ss and ss[0]["id"] == "solo_una_parte", (esito, [x["id"] for x in ss][:3]))
esito, ss = m.rispondi("ho figure fuori dal piano e non parte")
check("D2 le forme fuori dal piano restano alla loro scheda", ss and ss[0]["id"] == "fuori_piano")

# ------------------------------------------------------------------ C guasti voluti
R._IMPRONTE = frozenset(VERE | {R.impronta(PROVA.lower())})
orig = R.arrossisce


def senza_maiuscola(testo):  # guasto: anche in minuscolo
    return any(R.impronta(x) in R._IMPRONTE for x in R._PAROLA.findall(str(testo or "")))


R.arrossisce = senza_maiuscola
check("C1 guasto voluto «anche in minuscolo»: A7 se ne accorge", R.arrossisce(f"la linea {PROVA.lower()}"))
R.arrossisce = orig
R._IMPRONTE = frozenset(VERE)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
