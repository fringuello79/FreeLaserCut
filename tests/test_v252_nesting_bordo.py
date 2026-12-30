# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0 (Michele): nesting automatico per tentativi: il rettangolo su misura si ricorda, se ne può disegnare il bordo, e
«Disponi di nuovo» riparte dai pezzi originali.

A misure e materiale ricordati (anche rovinati); B bordo: dove, su che livello, mai doppio, mai nel G-code; C un altro
«Disponi»: stesso risultato di una prova da zero, un solo Ctrl+Z, niente doppioni con più pannelli o linee comuni; D casi
limite; E nesting manuale come prima; X guasti voluti.
Uso: python tests/test_v252_nesting_bordo.py [banco]
"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))
from _uscita import esci  # noqa: E402
from freelasercut.core.document import Document, RectShape, TextShape  # noqa: E402
from freelasercut.ui.dialogs_nest import NestDialog  # noqa: E402
from freelasercut.ui.editor import TOOL_LAYER  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK   " if cond else "KO   ") + name + (f"  → {info}" if info != "" and not cond else ""))


w = MainWindow()
w.show()
app.processEvents()
ed, qs = w.editor, w.qs
CHIAVI = ("nest_area", "nest_cx", "nest_cy", "nest_cw", "nest_ch", "nest_border", "nest_multi", "nest_gap", "nest_margin", "nest_rot")


def pulisci():
    for k in CHIAVI:
        qs.remove(k)
    w._nest_border = None


def disegno(n=6, bw=40.0, bh=30.0):
    doc = Document()
    for i in range(n):
        s = RectShape(bw, bh, layer=1)
        s.apply(QTransform.fromTranslate(150 + 45 * (i % 4), 200 + 35 * (i // 4)))
        doc.add(s)
    ed.set_document(doc)
    app.processEvents()


def finestra(cw=None, ch=None, bordo=None, cx=None, cy=None, multi=None):
    d = NestDialog(w)
    if cw is not None:
        d.area.setCurrentIndex(d.area.findData("custom"))
        d.cw.setValue(cw)
        d.ch.setValue(ch)
    if cx is not None:
        d.cx.setValue(cx)
        d.cy.setValue(cy)
    if bordo is not None:
        d.border.setChecked(bordo)
    if multi is not None:
        d.multi.setChecked(multi)
    return d


def riq(s):
    r = s.path().boundingRect()
    return tuple(round(v, 2) for v in (r.left(), r.top(), r.width(), r.height()))


def posti():
    return sorted(riq(s) for s in ed.doc.shapes if s.layer != TOOL_LAYER)


def bordi():
    return [s for s in ed.doc.shapes if s.layer == TOOL_LAYER and isinstance(s, RectShape)]


# ================================================================ A  si ricorda
pulisci()
disegno()
d = NestDialog(w)
check("A1 la prima volta: piano intero, bordo spento e nascosto", d.area.currentData() == "bed" and d.border.isHidden() and not d.border.isChecked())
d.accept()
d = finestra(120.0, 90.0, True, 10.0, 20.0)
check("A2 con il rettangolo su misura la spunta si vede", not d.border.isHidden() and not d.custom.isHidden())
d.run()
d.accept()
d = NestDialog(w)
check("A3 riaperta: rettangolo, misure, posizione e spunta di prima", d.area.currentData() == "custom" and d.border.isChecked()
      and (d.cx.value(), d.cy.value(), d.cw.value(), d.ch.value()) == (10.0, 20.0, 120.0, 90.0))
d.cw.setValue(133.0)
d.reject()
d = NestDialog(w)
check("A4 anche chiudendo senza «Disponi»", d.cw.value() == 133.0)
d.area.setCurrentIndex(d.area.findData("bed"))
d.accept()
check("A5 tornati al piano intero, resta il piano intero", NestDialog(w).area.currentData() == "bed")
for rotto in ("ciao", "nan", "inf", "", "-9e99"):
    for k in ("nest_cx", "nest_cy", "nest_cw", "nest_ch"):
        qs.setValue(k, rotto)
    qs.setValue("nest_area", rotto)
    d = NestDialog(w)
    check(f"A6 impostazioni rovinate ({rotto!r}): si apre con valori buoni", d.area.currentData() == "bed" and d.cw.value() >= 1 and abs(d.cx.value()) <= 5000)

# ================================================================ B  bordo
pulisci()
disegno()
d = finestra(150.0, 100.0, True, 5.0, 7.0)
d.run()
b = bordi()
check("B1 un bordo con le misure del rettangolo, su T1", len(b) == 1 and riq(b[0]) == (5.0, 7.0, 150.0, 100.0), [riq(x) for x in b])
check("B2 tutti i pezzi dentro il bordo", all(x >= 5 and y >= 7 and x + a <= 155 and y + h <= 107 for x, y, a, h in posti()), posti())
job = w.build_job()
xs = [float(t[1:]) for ln in job.lines for t in ln.split() if t[:1] == "X" and "S0" not in ln]
check("B3 il bordo non entra nel lavoro", job is not None and max(xs) < 154.0 and not any(s.name.startswith("T1") for s in job.layers), max(xs))
d.run()
check("B4 «Disponi di nuovo» non fa un secondo bordo", len(bordi()) == 1)
d.cw.setValue(180.0)
d.run()
check("B5 misura cambiata: il bordo è quello nuovo, uno solo", [riq(x)[2] for x in bordi()] == [180.0], [riq(x) for x in bordi()])
d.border.setChecked(False)
d.run()
check("B6 spunta tolta: il bordo sparisce", not bordi())
d.border.setChecked(True)
d.run()
d.accept()
d = NestDialog(w)
d.run()
check("B7 chiusa e riaperta, stesse misure: resta uno", len(bordi()) == 1)
d.accept()
d = NestDialog(w)
d.ch.setValue(120.0)
d.run()
check("B8 riaperta con un'altra misura: il bordo prende la misura nuova", [riq(x) for x in bordi()] == [(5.0, 7.0, 180.0, 120.0)], [riq(x) for x in bordi()])
d.accept()
mio = RectShape(60, 60, layer=TOOL_LAYER)
mio.apply(QTransform.fromTranslate(5, 7))
ed.run("mio", lambda: ed.doc.add(mio))
d = NestDialog(w)
d.ch.setValue(130.0)
d.run()
check("B9 un rettangolo su T1 disegnato dalla persona non si tocca", sorted(riq(x)[2:] for x in bordi()) == [(60.0, 60.0), (180.0, 130.0)], [riq(x) for x in bordi()])
d.accept()
pulisci()
disegno()
d = finestra(150.0, 100.0, True)
d.area.setCurrentIndex(d.area.findData("bed"))
d.run()
check("B10 piano intero: nessun bordo, anche con la spunta rimasta", not bordi() and d.border.isHidden())
d.accept()

# ================================================================ C  tentativi
pulisci()
disegno()
inizio = posti()
passi = len(ed.undo_stack)
d = finestra(200.0, 100.0, True)
d.run()
for cw in (90.0, 300.0, 130.0):
    d.cw.setValue(cw)
    d.run()
fine = posti()
check("C1 quattro tentativi, un solo passo da annullare", len(ed.undo_stack) == passi + 1)
check("C2 il pulsante dice «Disponi di nuovo»", d.b_run.text() == "Disponi di nuovo" and d.b_run.isEnabled())
d.accept()
ed.undo()
check("C3 un solo Ctrl+Z rimette i pezzi com'erano e toglie il bordo", posti() == inizio and not bordi())
ed.redo()
check("C4 …e il ripeti li rimette", posti() == fine and len(bordi()) == 1)
disegno()
d = finestra(130.0, 100.0, True)
d.run()
check("C5 l'ultimo tentativo è uguale a farlo da zero", posti() == fine, (posti(), fine))
d.accept()
# più pannelli
pulisci()
disegno(8)
d = finestra(90.0, 70.0, True, multi=True)
d.run()
n1 = (len(bordi()), sum(isinstance(s, TextShape) for s in ed.doc.shapes))
d.run()
n2 = (len(bordi()), sum(isinstance(s, TextShape) for s in ed.doc.shapes))
check("C6 più pannelli: ognuno il suo bordo, e rifacendo non raddoppiano", n1 == n2 and n1[0] == n1[1] == len(d.results) > 1, (n1, n2))
d.accept()
# linee comuni
pulisci()
disegno(4)
ed.doc.layer(1).mode = "line"
d = finestra(200.0, 200.0, False)
d.common.setChecked(True)
d.run()
c1 = len(ed.doc.shapes)
d.common.setChecked(False)
d.run()
check("C7 dopo le linee comuni si può riprovare senza: tornano i quattro pezzi", c1 < 4 and len(ed.doc.shapes) == 4 and len(d.last.placements) == 4, (c1, len(ed.doc.shapes)))
d.accept()
# solo i selezionati
pulisci()
disegno(6)
ed.select(ed.doc.shapes[:3])
fermi = [riq(s) for s in ed.doc.shapes[3:]]
d = finestra(130.0, 100.0, True)
d.run()
d.cw.setValue(95.0)
d.run()
check("C8 solo i pezzi selezionati, anche al secondo tentativo", len(d.parts) == 3 and all(f in posti() for f in fermi) and len(d.last.placements) == 3)
d.accept()

# ================================================================ D  casi limite
pulisci()
disegno(3)
inizio = posti()
d = finestra(130.0, 100.0, True)
d.run()
d.cw.setValue(20.0)
d.ch.setValue(20.0)
d.run()
check("D1 non entra più niente: i pezzi tornano dov'erano, niente bordo, e lo dice", posti() == inizio and not bordi() and "non entrano: 3" in d.result.text(), (posti(), d.result.text()))
d.cw.setValue(130.0)
d.ch.setValue(100.0)
d.run()
check("D2 …e si può riprovare", len(d.last.placements) == 3 and len(bordi()) == 1)
altro = RectShape(5, 5, layer=1)
altro.apply(QTransform.fromTranslate(300, 300))
ed.run("altro", lambda: ed.doc.add(altro))
passi = len(ed.undo_stack)
for _k in range(3):  # la prima volta i pezzi sono già al loro posto: nessun passo nuovo
    d.run()
check("D3 modificato qualcos'altro nel frattempo: quella modifica non si annulla", altro.id in [s.id for s in ed.doc.shapes]
      and len(ed.undo_stack) == passi, (len(ed.undo_stack), passi))
d.cw.setValue(80.0)
d.run()
d.run()
check("D3b …e un tentativo diverso fa un passo solo", altro.id in [s.id for s in ed.doc.shapes] and len(ed.undo_stack) == passi + 1)
d.accept()
foglio = RectShape(140, 110, layer=TOOL_LAYER)
ed.run("foglio", lambda: ed.doc.add(foglio))
ed.select([s for s in ed.doc.shapes if s.layer == 1] + [foglio])
d = NestDialog(w)
check("D4 un foglio selezionato su T1 vale più del rettangolo ricordato", d.area.currentData() == "sheet" and d.border.isHidden())
d.run()
d.run()
check("D5 …e si può riprovare anche lì", len(d.last.placements) == len(d.parts) and foglio.id in [s.id for s in ed.doc.shapes])
d.accept()
check("D6 …senza dimenticare il rettangolo", qs.value("nest_area") == "custom")

# ================================================================ E  manuale
pulisci()
disegno(3)
area = RectShape(200, 150, layer=TOOL_LAYER)
ed.run("area", lambda: ed.doc.add(area))
ed.select([s for s in ed.doc.shapes if s.layer == 1])
d = NestDialog(w, manual=area)
d.run()
d.run()
check("E1 nesting manuale: come prima, senza bordo e senza cambiare le misure ricordate", d.border.isHidden() and qs.value("nest_area") is None
      and len(d.last.placements) == 3 and d.b_close.text() == "Fatto")
d.accept()
check("E2 …e niente resta scritto", qs.value("nest_cw") is None and qs.value("nest_border") is None)

# ================================================================ X  guasti voluti
pulisci()
disegno(8)
vero = NestDialog._da_capo
NestDialog._da_capo = lambda self: None
d = finestra(90.0, 70.0, True, multi=True)
d.run()
prima = len(ed.doc.shapes)
d.run()
check("X1 senza ripartire da capo i pannelli raddoppiano, e C6 se ne accorge", len(ed.doc.shapes) > prima)
NestDialog._da_capo = vero
d.accept()

print(f"\n{sum(results)}/{len(results)}")
esci(0 if all(results) else 1)
