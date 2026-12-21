# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 21/12): barra in basso più stretta a destra e messaggi lunghi che non si tagliano.

Il dato: i tre gruppi di numeri (velocità e potenza, testa e lavoro, puntatore) sono scritte su due righe
«nome<TAB>valore» (`RigheLabel`), larghe quanto i numeri più lunghi che possono comparire; i messaggi della barra
(`BarraStato`) vanno a capo su due righe e, se non bastano, scorrono a ciclo una riga alla volta.
Strade che lo cambiano: lo stato della macchina (posizione, velocità), il movimento del mouse, la larghezza della
finestra, ogni showMessage.
Invarianti: i numeri più lunghi si leggono interi e non si sovrappongono a niente; i numeri che cambiano non spostano
niente; da scollegato i numeri della macchina non occupano spazio; il testo di un messaggio (currentMessage) non
cambia; un messaggio non finisce mai sopra i pezzi a destra; un messaggio che scorre resta per almeno un giro intero.
Uso: python tests/test_v2319_barra_compatta.py [classica|banco]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.ui import barra_stato as BS  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402
from freelasercut.ui.main_window import MainWindow, RigheLabel  # noqa: E402

main_window.apply_look(app)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def spin(t=0.15):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = MainWindow()
w.resize(1366, 800)
w.show()
spin(0.3)
sb = w.statusBar()
gruppi = (w.lbl_fs, w.lbl_head, w.lbl_cursor)


def gx(x):
    return x.mapTo(sb, QPoint(0, 0)).x()


def peggiori():
    w._barra_posizione(-9999.99, -9999.99, -9999.99, -9999.99)
    w._barra_velocita(60000, 100)
    w._barra_cursore(-9999.99, -9999.99)
    w.lbl_zoom.setText("12800%")
    spin()


def normali():
    w._barra_posizione(48.0, 240.8, 48.0, 240.8)
    w._barra_velocita(0, 0)
    w._barra_cursore(-140.0, -12.8)
    w.lbl_zoom.setText("   33%")
    spin()


def intera(lab):
    return lab.isVisible() and lab.text() == lab.fullText() and lab.width() >= lab._larga(lab.fullText()) + 2 * lab.PAD - 1


def in_fila(pezzi):
    """I pezzi visibili della barra, da sinistra a destra, non si toccano."""
    vis = sorted((gx(p), gx(p) + p.width()) for p in pezzi if p.isVisible() and p.width() > 0)
    return all(a[1] <= b[0] for a, b in zip(vis, vis[1:])), vis


# ====================================================================== A. i numeri su due righe
print("--- A. numeri su due righe")
check("A1 da scollegato velocità e posizione non occupano spazio; il puntatore c'è sempre",
      w.lbl_fs.width() == 0 and w.lbl_head.width() == 0 and w.lbl_cursor.width() > 0 and
      all(isinstance(x, RigheLabel) for x in gruppi), [x.width() for x in gruppi])
peggiori()
check("A2 finestra 1366 con i numeri più lunghi possibili (−9999.99, 60000 mm/min, 100 %): si leggono tutti interi",
      all(intera(x) for x in gruppi), [(x.width(), x._larga(x.fullText())) for x in gruppi])
ok, vis = in_fila(list(gruppi) + [w.lbl_zoom])
check("A3 …e non si sovrappongono fra loro né allo zoom", ok and len(vis) == 4, vis)
tutti = [c for c in sb.children() if hasattr(c, "isVisible") and hasattr(c, "width") and c.parent() is sb
         and not c.inherits("QSizeGrip") and c is not getattr(getattr(w, "cmd_palette", None), "edit", None)]
ok, vis = in_fila(tutti)
check("A4 nessun pezzo della barra sopra un altro (agganci, lente, Lucio, numeri)", ok, vis)
destra = sb.width() - gx(w.lbl_fs)
check("A5 i numeri, con lo zoom, occupano meno di 520 px (prima 810 su questa finestra)", 300 < destra < 520, destra)
pos = [(gx(x), x.width()) for x in list(gruppi) + [w.lbl_zoom]]
normali()
pos2 = [(gx(x), x.width()) for x in list(gruppi) + [w.lbl_zoom]]
check("A6 con numeri corti niente si sposta e niente cambia larghezza", pos == pos2 and all(intera(x) for x in gruppi),
      (pos, pos2))
righe = w.lbl_head._righe(w.lbl_head.fullText())
check("A7 due righe, ognuna con il suo nome e il suo valore (testa / lavoro)", len(righe) == 2 and
      all(len(r) == 2 and r[0] and r[1] for r in righe) and righe[0][1].split(",")[0].strip() == "48.00"
      and righe[1][1].split(",")[1].strip() == "240.80", righe)
check("A8 la virgola fra X e Y cade nello stesso punto nelle due righe (numeri incolonnati)",
      righe[0][1].index(",") == righe[1][1].index(",") and len(righe[0][1]) == len(righe[1][1]), righe)
w._barra_posizione(-1300.0, 5.0, 2.5, -1300.0)
r2 = w.lbl_head._righe(w.lbl_head.fullText())
check("A9 …anche con numeri di lunghezza diversa", r2[0][1].index(",") == r2[1][1].index(",")
      and len(r2[0][1]) == len(r2[1][1]), r2)
alta = sb.height()
check("A10 la barra resta bassa (al massimo 34 px con i caratteri normali)", alta <= 34, alta)
if os.environ["FLC_UI"] == "classica":
    lucio = getattr(getattr(w, "lucio", None), "bottone", None)
    check("A11 Classica: Lucio c'è, sta prima dei numeri e dopo «Griglia»", lucio is not None and lucio.isVisible()
          and gx(lucio) + lucio.width() <= gx(w.lbl_fs), None if lucio is None else (gx(lucio), gx(w.lbl_fs)))
w.resize(1, 800)
spin()
peggiori()
ok, vis = in_fila(tutti)
check("A12 finestra alla larghezza minima: niente si sovrappone e la finestra non si allarga", ok
      and sb.minimumSizeHint().width() <= w.width(), (vis, sb.minimumSizeHint().width(), w.width()))
w.resize(1366, 800)
spin()
w.lbl_head.setText("")
w.lbl_fs.setText("")
spin()
check("A13 svuotate (laser scollegato) tornano a larghezza 0", w.lbl_fs.width() == 0 and w.lbl_head.width() == 0)

# ====================================================================== B. i messaggi lunghi
print("--- B. messaggi lunghi")
fm = sb.fontMetrics()
testo = ("Autocalibrazione: la calibrazione della telecamera è stata corretta nella zona di questo lavoro; il resto del "
         "piano non è stato toccato. Parolalunghissimasenzaspazichenonentrainunariganemmenopersbaglioeoltreancoraancoraancora fine")
for larga in (90, 240, 397, 951):
    rr = BS.a_capo(testo, fm, larga)
    if not (all(fm.horizontalAdvance(r) <= larga for r in rr) and "".join(rr).replace(" ", "") == testo.replace(" ", "")):
        check(f"B1 a capo a {larga} px", False, rr)
        break
else:
    check("B1 a capo: ogni riga sta nella larghezza e non si perde né si aggiunge una lettera (4 larghezze, con una "
          "parola più lunga della riga)", True)
check("B2 a capo: testo vuoto e «a capo» nel testo", BS.a_capo("", fm, 100) == [] and
      BS.a_capo("uno\ndue", fm, 500) == ["uno due"])
peggiori()
spazio = sb.spazio_messaggio()
primo = min(gx(p) for p in sb._fissi if p.isVisible() and p.width() > 0)
check("B3 lo spazio dei messaggi finisce prima del primo pezzo a destra", 0 < spazio.right() < primo, (spazio, primo))
corto = "Fatto."
sb.showMessage(corto, 3000)
spin()
check("B4 messaggio corto: una riga, come sempre", sb._righe == [] and not sb.scorre() and sb.currentMessage() == corto)
parola = "parola "
medio = (parola * 400).strip()
n = 1
while fm.horizontalAdvance((parola * (n + 1)).strip()) <= spazio.width():
    n += 1
medio = (parola * int(n * 1.6)).strip()   # più di una riga, meno di due
sb.showMessage(medio, 3000)
spin()
check("B5 messaggio da una riga e mezza: va a capo su due righe e sta fermo", len(sb._righe) == 2 and not sb.scorre()
      and not sb._pausa.isActive() and sb.currentMessage() == medio, (len(sb._righe), sb.scorre()))
lungo = (parola * int(n * 4.5)).strip()   # circa cinque righe (lo spazio cambia un poco quando c'è un messaggio)
tempi = []
vero_show = BS.QStatusBar.showMessage
BS.QStatusBar.showMessage = lambda self, t, ms=0: (tempi.append(ms), vero_show(self, t, ms))[1]
sb.showMessage(lungo, 4000)
BS.QStatusBar.showMessage = vero_show
spin()
nr = len(sb._righe)
check("B6 messaggio da circa cinque righe: scorre, e il testo del messaggio resta quello intero", 4 <= nr <= 7 and sb.scorre()
      and sb._pausa.isActive() and sb.currentMessage() == lungo, (nr, sb.scorre()))
check("B7 …e resta almeno per un giro intero (4 s chiesti → tempo allungato)", tempi and tempi[0] >= sb.durata_giro(nr)
      and tempi[0] > 4000, (tempi, sb.durata_giro(nr)))
viste, giri = [], 0
sb._pausa.stop()
for _ in range(nr + 1):
    viste.append(sb._riga)
    sb._scorri()
    for _k in range(40):
        if not sb._passo.isActive():
            break
        sb._avanza()
    sb._pausa.stop()
check("B8 il rullo passa da tutte le righe, una alla volta, e torna alla prima", viste == list(range(nr + 1))
      and sb._riga == 0, (viste, sb._riga))
sb.grab()  # il disegno non deve dare errori in nessun punto del giro
sb._frazione = 0.5
sb.grab()
sb._frazione = 0.0
sb.clearMessage()
spin()
check("B9 tolto il messaggio il rullo si ferma", sb._righe == [] and not sb._pausa.isActive() and not sb._passo.isActive())
sb.showMessage(lungo)
spin()
w.resize(1900, 800)
spin(0.3)
check("B10 allargando la finestra le righe si rifanno (meno righe)", 0 < len(sb._righe) < nr, (len(sb._righe), nr))
w.resize(1366, 800)
spin(0.3)
sb.showMessage(corto, 1500)
t0 = time.time()
while sb.currentMessage() and time.time() - t0 < 4:
    spin(0.05)
check("B11 un messaggio corto a tempo se ne va quando deve (tempo non allungato)", not sb.currentMessage()
      and 1.2 <= time.time() - t0 <= 2.5, time.time() - t0)

# ====================================================================== X. guasti messi apposta
print("--- X. guasti voluti")
vera = RigheLabel.riserva
RigheLabel.riserva = lambda self, campione: vera(self, campione.replace("9999", "9"))  # larghezza per numeri corti
w2 = MainWindow()
w2.resize(1366, 800)
w2.show()
spin(0.3)
RigheLabel.riserva = vera
w2._barra_posizione(-9999.99, -9999.99, -9999.99, -9999.99)
w2._barra_cursore(-9999.99, -9999.99)
spin()
l2 = w2.lbl_cursor
check("X1 guasto «larghezza riservata per numeri corti»: il puntatore lungo non entra più (A2 se ne accorge)",
      not (l2.text() == l2.fullText() and l2.width() >= l2._larga(l2.fullText()) + 2 * l2.PAD - 1))
w2.close()
vero_avanza = BS.BarraStato._avanza
BS.BarraStato._avanza = lambda self: self._passo.stop()  # il rullo non avanza mai
sb.showMessage(lungo)
spin()
sb._pausa.stop()
viste = []
for _ in range(3):
    viste.append(sb._riga)
    sb._scorri()
    sb._avanza()
BS.BarraStato._avanza = vero_avanza
check("X2 guasto «il rullo non avanza»: B8 se ne accorge", viste == [0, 0, 0])
sb.clearMessage()

w.editor.dirty = False
w.qs.setValue("autosave_pending", False)
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
