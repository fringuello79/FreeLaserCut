# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (Ale, 3/12/2026): schermata d'avvio.

- un clic sulla schermata, Esc o Invio fanno andare avanti senza aspettare i 4 secondi; il clic vale solo a finestra
  principale pronta (durante il caricamento la schermata non sparisce più, ma il clic viene ricordato); la scritta
  piccola «Clic per continuare» compare solo durante l'attesa, quando il clic ha effetto subito;
- dopo autore e versione la pastiglia «Verso la 1.0» (sotto la 1.0); dalla 1.0 «Anteprima» solo nel canale anteprima,
  niente nelle stabili. Ferma, non copre i nomi né il raggio, sta nella fascia in tutte e 6 le lingue, il messaggio
  dell'avvio non arriva mai all'autore.

Casi: A pastiglia secondo numero e canale; B testi nelle 6 lingue; C posizioni (6 lingue × messaggi × versioni, testi
finti lunghi); D disegno vero (colori, raggio e nomi intatti, niente lampeggio, 1.0 stabile e anteprima finte);
E clic e tasti (subito, a metà attesa, mai, PC lento, senza schermo, schermata nascosta, altri tasti); F guasti voluti.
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
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import numpy as np  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF, QImage, QKeyEvent, QMouseEvent, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QSplashScreen  # noqa: E402

app = QApplication([])

import freelasercut  # noqa: E402
from freelasercut import i18n, splash  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def arr(img):
    img = img.convertToFormat(QImage.Format_RGBA8888)
    return np.frombuffer(bytes(img.constBits()), np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width()].copy()


LANGS = ("it", "en", "es", "fr", "pt", "de")
ROAD = {"it": "Verso la 1.0", "en": "Road to 1.0", "es": "Camino a la 1.0", "fr": "En route vers la 1.0",
        "pt": "Rumo à 1.0", "de": "Auf dem Weg zu 1.0"}
HINT = {"it": "Clic per continuare", "en": "Click to continue", "es": "Haz clic para continuar",
        "fr": "Cliquez pour continuer", "pt": "Clique para continuar", "de": "Klicken zum Fortfahren"}
MSGS = ("Avvio in corso…", "Preparo il motore delle immagini…", "Apro il piano di lavoro…")

# ------------------------------------------------------------------ A. pastiglia secondo numero e canale
print("A. Pastiglia secondo numero e canale")
cases = [("0.23.11", False, "road"), ("0.23.11", True, "road"), ("0.99.99", False, "road"), ("0.1", False, "road"),
         ("1.0", False, ""), ("1.0.0", True, "preview"), ("1.2.3", False, ""), ("2.0.1", True, "preview"),
         ("v1.0.0", False, ""), ("", False, ""), ("senza numero", True, "")]
bad = [(v, p, splash.stage_kind(v, p), k) for v, p, k in cases if splash.stage_kind(v, p) != k]
check("A1 sotto la 1.0 «Verso la 1.0»; dalla 1.0 «Anteprima» solo nel canale anteprima, niente nella stabile o "
      "con un numero illeggibile (11 casi)", not bad, bad)
check("A2 la versione di adesso (dalla 1.0, stabile, nessun canale anteprima dichiarato) non ha nessuna pastiglia",
      not freelasercut.__version__.startswith("0.") and not getattr(freelasercut, "__preview__", False)
      and splash.stage_kind() == "" and splash.band_layout()["stage"] is None)
# 1.0: da qui in poi la prova disegna la schermata come la vede una versione sotto la 1.0, l'unica con la pastiglia
# arancione: posizioni e colori restano controllati anche se la versione pubblicata non la mostra più
splash.__version__ = "0.25.1"
splash.display_version = lambda: "0.25.1"  # anche il numero scritto: la sua larghezza sposta autore e messaggio
freelasercut.__preview__ = True
k_pre = splash.stage_kind("1.0.0")
del freelasercut.__preview__
check("A3 il canale si legge da freelasercut.__preview__ (per la 0.23.12: canali di pubblicazione)",
      k_pre == "preview" and splash.stage_kind("1.0.0") == "")

# ------------------------------------------------------------------ B. testi nelle 6 lingue
print("B. Testi nelle 6 lingue")
bad = []
for lang in LANGS:
    i18n.set_language(lang)
    if splash.stage_text("road") != ROAD[lang] or splash.hint_text() != HINT[lang]:
        bad.append((lang, splash.stage_text("road"), splash.hint_text()))
check("B1 «Verso la 1.0» e «Clic per continuare» tradotti come deciso, in tutte e 6 le lingue", not bad, bad)
i18n.set_language("en")
check("B2 «Anteprima» (dopo la 1.0) usa la traduzione che c'è già", splash.stage_text("preview") == "Preview"
      and splash.stage_text("") == "")

# ------------------------------------------------------------------ C. posizioni
print("C. Posizioni nella fascia in basso")
BAND_TOP, RAY_Y1 = splash.BAND_TOP, 252.0
bad, worst = [], {}
versions = ("v0.23.11", "v0.23.XI", "v0.99.99")
for lang in LANGS:
    i18n.set_language(lang)
    for vt in versions:
        lay = splash.band_layout(version_text=vt)
        st, pill, au = lay["stage"], lay["version"], lay["author"]
        f, tw = splash.stage_font(lay["stage_text"])
        problems = []
        if st is None:
            problems.append("niente pastiglia")
        else:
            if abs(st.right() - (splash.W - splash.BAND_RIGHT)) > 0.01:
                problems.append("non al margine destro")
            if st.width() > splash.STAGE_W_MAX + 0.01 or tw > st.width() - 2 * splash.STAGE_PAD + 0.5:
                problems.append(f"testo fuori dalla pastiglia {tw:.1f}/{st.width():.1f}")
            if f.pixelSize() < 8:
                problems.append(f"carattere {f.pixelSize()} px")
            if st.top() < RAY_Y1 + 2 or st.top() < BAND_TOP or st.bottom() > splash.BAND_Y + splash.BAND_H:
                problems.append("fuori dalla fascia")
            if st.left() < pill.right() + splash.STAGE_GAP - 0.01:
                problems.append("tocca la versione")
        if au.right() > pill.left() - 10 + 0.01 or au.left() < 0:
            problems.append("autore fuori posto")
        for m in MSGS:
            mf = splash.QFont("Segoe UI")
            mf.setPixelSize(13)
            el = QFontMetricsF(mf).elidedText(i18n.tr(m), Qt.ElideRight, lay["msg_w"])
            if splash.MSG_X + QFontMetricsF(mf).horizontalAdvance(el) > au.left() - splash.MSG_GAP + 0.5:
                problems.append("messaggio sull'autore")
        worst[lang] = min(worst.get(lang, 1e9), au.left() - (splash.MSG_X + max(
            QFontMetricsF(splash.QFont("Segoe UI")).horizontalAdvance(i18n.tr(m)) for m in MSGS)))
        if problems:
            bad.append((lang, vt, problems))
check("C1 6 lingue × 3 versioni: pastiglia al margine destro, dentro la fascia (sotto il raggio), testo dentro, "
      "carattere ≥ 8 px, staccata dalla versione, autore al suo posto, messaggi mai sull'autore", not bad, bad)
i18n.set_language("de")
lay = splash.band_layout(version_text="v0.23.XXVIII")
mf = splash.QFont("Segoe UI")
mf.setPixelSize(13)
long_msg = "Un messaggio dell'avvio lunghissimo che da solo occuperebbe tutta la riga e anche di più"
el = QFontMetricsF(mf).elidedText(long_msg, Qt.ElideRight, lay["msg_w"])
check("C2 messaggio lunghissimo, versione con un nome lungo, tedesco: il messaggio si accorcia con «…» e non tocca "
      "l'autore", el.endswith("…") and len(el) > 10 and splash.MSG_X + QFontMetricsF(mf).horizontalAdvance(el)
      <= lay["author"].left() - splash.MSG_GAP + 0.5, (lay["msg_w"], el))
lay = splash.band_layout(version_text="v0.23.11-una-versione-lunghissima-di-prova", author="un-autore-molto-lungo-davvero")
check("C2b caso estremo (versione e autore lunghissimi, finti): il messaggio non ha posto e non si scrive, mai sopra",
      lay["msg_w"] == 0.0 and lay["author"].left() < splash.MSG_X + splash.MSG_GAP)
lay0 = splash.band_layout(kind="")
check("C3 senza pastiglia (1.0 stabile) la versione torna al margine destro e il messaggio ha i 300 px di prima",
      lay0["stage"] is None and abs(lay0["version"].right() - (splash.W - 24)) < 0.01 and lay0["msg_w"] == 300.0)
i18n.set_language("de")
st = splash.stage_font("X" * 80)[0]
check("C4 una traduzione lunghissima rimpicciolisce fino a 8 px e non oltre", st.pixelSize() == 8)
check("C5 «Clic per continuare» in 6 lingue: carattere 10 px, sotto la versione e dentro il cartoncino",
      all((i18n.set_language(lg) or True) and splash.hint_font(splash.hint_text()).pixelSize() == 10 for lg in LANGS)
      and splash.HINT_Y >= splash.BAND_Y + splash.BAND_H and splash.HINT_Y + splash.HINT_H <= splash.H - 1)

# ------------------------------------------------------------------ D. disegno vero
print("D. Disegno vero")
i18n.set_language("it")
f4, f9 = arr(splash.render(4.0)), arr(splash.render(9.0))
band = slice(249, 300)
check("D1 la fascia in basso (con la pastiglia) è ferma: niente lampeggio fra 4 e 9 secondi", np.array_equal(f4[band], f9[band]))
lay = splash.band_layout()
st = lay["stage"]


def color_px(a, rect, rgb, tol=60):
    y0, y1, x0, x1 = int(rect.top()), int(rect.bottom()) + 1, int(rect.left()), int(rect.right()) + 1
    sub = a[y0:y1, x0:x1, :3].astype(int)
    return int((np.abs(sub - np.array(rgb)).sum(axis=2) < tol).sum())


check("D2 la pastiglia è disegnata con il bordo arancio del raggio (#FF8A1E) e il testo arancio chiaro",
      color_px(f4, st, (255, 138, 30), 90) > 20 and color_px(f4, st, (255, 197, 138), 60) > 5,
      (color_px(f4, st, (255, 138, 30), 90), color_px(f4, st, (255, 197, 138), 60)))
# senza pastiglia, stessa schermata: il raggio e i nomi non cambiano
real_kind = splash.stage_kind
splash.stage_kind = lambda version=None, preview=None: ""
g4 = arr(splash.render(4.0))
splash.stage_kind = real_kind
check("D3 la pastiglia non tocca il raggio né i nomi (sopra la riga 253 tutto identico con e senza)",
      np.array_equal(f4[:253], g4[:253]))
diff = np.nonzero((f4 != g4).any(axis=2))
check("D4 con o senza pastiglia cambia solo la parte destra della fascia (autore, versione, pastiglia)",
      diff[0].size > 0 and diff[0].min() >= splash.BAND_Y - 1 and diff[0].max() <= splash.BAND_Y + splash.BAND_H + 1
      and diff[1].min() >= lay["author"].left() - 120, (diff[0].min(), diff[0].max(), diff[1].min()))
# 1.0 finta, stabile e anteprima
real_v = splash.__version__
splash.__version__ = "1.0.0"
s_st = arr(splash.render(4.0))
freelasercut.__preview__ = True
s_pre = arr(splash.render(4.0))
lay_pre = splash.band_layout()
del freelasercut.__preview__
splash.__version__ = real_v
check("D5 1.0 stabile finta: nessuna pastiglia (fascia uguale a quella senza pastiglia)",
      np.array_equal(s_st[band], g4[band]))
# 1.0: l'edizione in grande accanto al nome
ed = splash.QRectF(*splash.EDITION_RECT)
ed_cases = [("0.25.1", False, ""), ("0.99.99", True, ""), ("1.0", False, "1.0"), ("1.0.0", False, "1.0"),
            ("v1.0.3", False, "1.0"), ("1.0.0", True, ""), ("1.2.3", False, "1.2"), ("2.0.1", False, "2.0"),
            ("2", False, "2.0"), ("", False, ""), ("senza numero", False, "")]
ed_bad = [(v, pr, splash.edition_text(v, pr), k) for v, pr, k in ed_cases if splash.edition_text(v, pr) != k]
check("D7 edizione: «1.0» dalla prima stabile (numero maggiore.minore), niente sotto la 1.0, in anteprima o con un "
      "numero illeggibile (11 casi)", not ed_bad, ed_bad)
ed_px = [color_px(a, ed, (255, 150, 50), 110) for a in (s_st, g4, s_pre)]
check("D8 1.0 stabile: l'edizione è disegnata in arancio pieno nel suo rettangolo; sotto la 1.0 e in anteprima lì "
      "non c'è niente di arancio", ed_px[0] > 0.5 * ed.width() * ed.height() and ed_px[1] == 0 and ed_px[2] == 0, ed_px)
ed_diff = np.nonzero((s_st != g4).any(axis=2))
check("D9 l'edizione cambia solo il suo angolo: resta sopra la scritta del nome con il suo alone, lontana dalla fascia "
      "e dentro il cartoncino", ed_diff[0].size > 0 and ed_diff[0].min() >= ed.top() - 8 and ed_diff[0].max() <= ed.bottom() + 8
      and ed_diff[1].min() >= ed.left() - 8 and ed_diff[1].max() <= ed.right() + 8 and ed.right() + 8 < splash.W - 8
      and ed.bottom() + 8 < BAND_TOP and ed.top() - 8 > 8,
      (ed_diff[0].min(), ed_diff[0].max(), ed_diff[1].min(), ed_diff[1].max()) if ed_diff[0].size else None)
dark = int((s_st[int(ed.top()):int(ed.bottom()), int(ed.left()):int(ed.right()), :3].astype(int).sum(axis=2) < 200).sum())
check("D10 dentro l'edizione il numero è scritto scuro e grande (si legge)", dark > 150, dark)
check("D6 1.0 anteprima finta: pastiglia «Anteprima» azzurra (#29AAFF), niente arancio del «Verso la 1.0»",
      lay_pre["stage_text"] == "Anteprima" and color_px(s_pre, lay_pre["stage"], (41, 170, 255), 90) > 20
      and color_px(s_pre, lay_pre["stage"], (255, 138, 30), 60) == 0)
# messaggio: mai sopra l'autore, in tutte le lingue
bad = []
for lang in LANGS:
    i18n.set_language(lang)
    base = arr(splash.render(4.0, msg=""))
    lay = splash.band_layout()
    for m in MSGS:
        im = arr(splash.render(4.0, msg=i18n.tr(m)))
        cols = np.nonzero((im != base).any(axis=2).any(axis=0))[0]
        if cols.size and cols.max() >= lay["author"].left() - 2:
            bad.append((lang, m, int(cols.max()), lay["author"].left()))
check("D7 6 lingue × 3 messaggi d'avvio, disegnati davvero: il messaggio non arriva mai all'autore", not bad, bad)
i18n.set_language("it")

# ------------------------------------------------------------------ E. clic e tasti
print("E. Clic e tasti")


class Clock:
    def __init__(self, step=0.05):
        self.t, self.step = 100.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def click(w, how="mouse"):
    if how == "mouse":
        p = QPointF(100, 100)
        ev = QMouseEvent(QEvent.MouseButtonPress, p, w.mapToGlobal(p), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(w, ev)
    else:
        QApplication.sendEvent(w, QKeyEvent(QEvent.KeyPress, how, Qt.NoModifier))


def grab(sp):
    img = QImage(splash.W, splash.H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    q = QPainter(img)
    q.drawPixmap(0, 0, splash._pixmap(1.0))
    sp.drawContents(q)
    q.end()
    return arr(img)


hint_rows = slice(int(splash.HINT_Y), int(splash.HINT_Y + splash.HINT_H) + 1)
# E1 clic subito, durante il caricamento
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
click(sp)
check("E1 clic durante il caricamento: la schermata NON sparisce (prima QSplashScreen la nascondeva)…", sp.isVisible())
t0 = time.time()
w = sp.wait_min()
check("E2 …ma il clic è ricordato: a finestra pronta l'attesa non si fa", sp.skipped() and w < 0.2 and time.time() - t0 < 0.3)
sp.close()
# E3 nessun clic: attesa intera, con la scritta «Clic per continuare» durante l'attesa
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
before = grab(sp)
seen = {"ready": [], "hint": False}
_pulse = sp.pulse


def spy():
    seen["ready"].append(sp._ready)
    if sp._ready and not seen["hint"]:
        g = grab(sp)
        seen["hint"] = bool((g[hint_rows] != before[hint_rows]).any())
        seen["cols"] = np.nonzero((g[hint_rows] != before[hint_rows]).any(axis=2).any(axis=0))[0]
    return _pulse()


sp.pulse = spy
w = sp.wait_min()
check("E3 senza clic l'attesa si fa tutta (almeno 4 s dall'apertura)", sp.elapsed() >= 4.0 and not sp.skipped(), sp.elapsed())
check("E4 durante l'attesa compare «Clic per continuare», a destra e sotto la versione",
      seen["ready"] and all(seen["ready"]) and seen["hint"] and seen["cols"].max() <= splash.W - 24
      and seen["cols"].min() > splash.W / 2, list(seen.get("cols", [])[:3]))
check("E5 finita l'attesa la scritta non c'è più (e non c'è mai nelle immagini di render)",
      not sp._ready and np.array_equal(grab(sp)[hint_rows], before[hint_rows]))
sp.close()
# E6 clic a metà attesa, con l'orologio vero
for how, label in (("mouse", "clic"), (Qt.Key_Escape, "Esc"), (Qt.Key_Return, "Invio"), (Qt.Key_Enter, "Invio del tastierino")):
    sp = splash.Splash(splash._pixmap(1.0), min_show=4.0)
    sp.show()
    state = {}
    QTimer.singleShot(300, lambda sp=sp, how=how: (state.setdefault("ready", sp._ready), click(sp, how)))
    t0 = time.time()
    sp.wait_min()
    dt = time.time() - t0
    check(f"E6 {label} a metà attesa: si va avanti subito (pronta: {state.get('ready')}, {dt:.2f} s invece di 4)",
          state.get("ready") is True and dt < 1.2 and sp.isVisible() and not sp._ready, dt)
    sp.close()
# E7 altri tasti no
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
for k in (Qt.Key_A, Qt.Key_Space, Qt.Key_F1, Qt.Key_Tab):
    click(sp, k)
check("E7 altri tasti (A, spazio, F1, Tab) non fanno niente", not sp.skipped())
# E8 Esc arrivato a un'altra parte dell'applicazione (la schermata senza fuoco)
other = QLabel("altro")
sp.install_keys(app)
sp.hide()
click(other, Qt.Key_Escape)
check("E8 a schermata nascosta (scelta dell'interfaccia, errori) Esc non conta", not sp.skipped())
sp.show()
click(other, Qt.Key_Escape)
check("E9 a schermata visibile Esc conta anche se arriva a un'altra finestra del programma", sp.skipped())
sp.finish(other)
check("E10 alla fine la schermata non guarda più i tasti del programma (e il cercatore è tolto)",
      sp._filtering is None and sp._hook is None)
sp2 = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp2.show()
sp2.install_keys(app)
sp2.close()
check("E11 anche chiudendola (errore d'avvio) smette di guardare i tasti", sp2._filtering is None)
# E12 PC lento e senza schermo
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
sp._final = True
w = sp.wait_min()
check("E12 PC troppo lento (stato finale): nessuna attesa e nessuna scritta", w < 0.2 and not sp._ready)
sp.close()
sp = splash.Splash(splash._pixmap(1.0))
sp.show()
w = sp.wait_min()
check("E13 senza schermo (prove automatiche) nessuna attesa e nessuna scritta", sp.min_show == 0.0 and w < 0.2 and not sp._ready)
sp.close()
# E14 la vera apertura installa i tasti
sp = splash.show_splash()
check("E14 la schermata vera ascolta Esc e Invio da subito", sp._filtering is app)
sp.close()
check("E15 l'ordine dell'avvio non cambia: costruzione, attesa, finestra",
      (lambda s: s.index("win = build_main_window()") < s.index("splash.wait_min()") < s.index("win.show()"))(
          open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read()))

# ------------------------------------------------------------------ F. guasti voluti
print("F. Guasti voluti")
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
click_ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
QSplashScreen.mousePressEvent(sp, click_ev)  # il comportamento di Qt di prima
check("F1 guasto: il clic di Qt di prima nasconde la schermata: la prova E1 lo vede", not sp.isVisible())
sp.close()
sp = splash.Splash(splash._pixmap(1.0), min_show=4.0, clock=Clock())
sp.show()
sp.skip = lambda: None  # guasto: il clic non toglie l'attesa
click(sp)
sp.wait_min()
check("F2 guasto: un clic che non toglie l'attesa fa aspettare tutto: la prova E2 lo vede", sp.elapsed() >= 4.0)
sp.close()
splash.stage_kind = lambda version=None, preview=None: "road"  # guasto: pastiglia sempre
splash.__version__ = "1.0.0"
bad_img = arr(splash.render(4.0))
splash.stage_kind, splash.__version__ = real_kind, real_v
check("F3 guasto: pastiglia anche nella 1.0 stabile: la prova D5 lo vede", not np.array_equal(bad_img, g4))
real_edition = splash.edition_text
splash.edition_text = lambda version=None, preview=None: ""  # guasto: l'edizione non si scrive
splash.__version__ = "1.0.0"
no_ed = arr(splash.render(4.0))
splash.edition_text, splash.__version__ = real_edition, real_v
check("F3b guasto: nella 1.0 stabile l'edizione non viene scritta: la prova D8 lo vede",
      color_px(no_ed, ed, (255, 150, 50), 110) == 0)
real_layout = splash.band_layout


def no_room(*a, **k):
    d = real_layout(*a, **k)
    d["msg_w"] = 300.0
    return d


splash.band_layout = no_room
sp = splash.Splash(splash._pixmap(1.0), min_show=0.0, clock=lambda: 4.0)
sp._t0 = 0.0
sp._msg = long_msg
bad_grab = grab(sp)
sp._msg = ""
base_grab = grab(sp)
splash.band_layout = real_layout
cols = np.nonzero((bad_grab != base_grab).any(axis=2).any(axis=0))[0]
check("F4 guasto: messaggio largo 300 px come prima: con un messaggio lungo arriva sull'autore e la prova lo vede",
      cols.size and cols.max() >= splash.band_layout()["author"].left() - 2, cols.max() if cols.size else None)
real_stage_font = splash.stage_font
splash.stage_font = lambda text, room=0: (lambda f: (f.setPixelSize(6) or f, 10.0))(splash.QFont("Segoe UI"))
check("F5 guasto: carattere della pastiglia a 6 px: la prova C1 lo vede", splash.stage_font("x")[0].pixelSize() < 8)
splash.stage_font = real_stage_font

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
