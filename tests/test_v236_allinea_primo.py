# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (Schivo, 28/11/2026): in Allinea e Centra la forma selezionata per prima resta ferma.

Prima l'ordine della selezione non contava (tutte sull'ingombro della selezione) e, con una forma bloccata e una
libera, il comando non faceva niente. Ora: la prima forma scelta con un clic resta ferma e le altre si allineano a lei;
una forma bloccata fa da riferimento comunque; una selezione presa con il riquadro o con «Seleziona tutto» si comporta
come sempre.

Prove: (A) clic veri sulla tela: prima A poi Maiusc+B, e al contrario, per i sette comandi; (B) forma bloccata;
(C) riquadro e Seleziona tutto come prima; (D) tre forme, togliere la prima, Annulla e di nuovo, Incolla; (E) dal
menu, messaggi, guida e traduzioni; (G) Stessa larghezza / Stessa altezza: la misura la dà la prima; (F) difetti
rimessi apposta.
Uso: python tests/test_v236_allinea_primo.py [classica|banco]
"""
import json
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
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))

from freelasercut.core import ops  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.i18n import LANGUAGES, SOURCE  # noqa: E402
from freelasercut.ui import editor as editor_mod  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

HELP_IT_W = "Dà a tutte la larghezza della prima forma selezionata (clic sulla prima, Maiusc+clic sulle altre)."
HELP_IT_H = "Dà a tutte l'altezza della prima forma selezionata (clic sulla prima, Maiusc+clic sulle altre)."


def spin(t=0.05):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


w = MainWindow()
w.resize(1400, 900)
w.show()
spin(0.4)
ed, cv = w.editor, w.canvas
msgs = []
ed.message.connect(msgs.append)


def scena():
    """A grande a sinistra in basso, B piccola a destra in alto, C media più in là: nessuna dentro l'altra."""
    ed.clear_selection()
    for s in list(ed.doc.shapes):
        ed.doc.shapes.remove(s)
    out = []
    for x, y, lw, lh in ((20, 20, 60, 40), (120, 90, 20, 10), (200, 40, 30, 30)):
        s = RectShape(lw, lh)
        s.apply(QTransform.fromTranslate(x, y))
        ed.doc.shapes.append(s)
        out.append(s)
    ed.changed.emit()
    w.acts["fit"].trigger()
    spin(0.15)
    return out


def box(s):
    b = s.bounds()
    return (round(b.left(), 3), round(b.top(), 3), round(b.right(), 3), round(b.bottom(), 3))


def centro(s):
    c = s.bounds().center()
    return (round(c.x(), 3), round(c.y(), 3))


def clic(s, mod=Qt.NoModifier):
    p = cv.to_view(QPointF(s.bounds().left() + 0.01, s.bounds().center().y()))  # sul bordo: le forme sono contorni
    QTest.mouseClick(cv.viewport(), Qt.LeftButton, mod, p.toPoint())
    spin(0.05)


def riquadro(shapes, da_destra=False):
    """da_destra: si parte dall'angolo lontano da A, per non prendere una maniglia di A quando è già selezionata."""
    r = ops.union_bounds(shapes).adjusted(-5, -5, 5, 5)
    a, b = cv.to_view(QPointF(r.left(), r.top())).toPoint(), cv.to_view(QPointF(r.right(), r.bottom())).toPoint()
    if da_destra:
        a, b = b, a
    vp = cv.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
    for k in range(1, 6):
        QTest.mouseMove(vp, a + (b - a) * k / 5)
        spin(0.01)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
    spin(0.05)


w.tool_actions["select"].trigger()
spin(0.05)

# ------------------------------------------------------------------ A. clic veri
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
check("A0 clic su A e Maiusc+clic su B: selezionate tutte e due, A per prima", ed.selection == [A, B]
      and ed.first_selected() is A, [box(s) for s in ed.selection])
a0, b0 = box(A), box(B)
ed.align("center")
check("A1 Centra i centri: A (la prima) resta ferma", box(A) == a0, box(A))
check("A2 …e B va con il centro su quello di A", centro(B) == centro(A) and box(B) != b0, (centro(A), centro(B)))
check("A3 …e la barra di stato lo dice", any("prima forma selezionata" in m for m in msgs), msgs[-2:])

A, B, C = scena()
clic(B)
clic(A, Qt.ShiftModifier)
a0, b0 = box(A), box(B)
ed.align("center")
check("A4 al contrario (prima B, poi A): resta ferma B e si sposta A", box(B) == b0 and centro(A) == centro(B)
      and box(A) != a0, (box(A), box(B)))

ATTESI = {"left": lambda m, r: m[0] == r[0], "right": lambda m, r: m[2] == r[2],
          "bottom": lambda m, r: m[1] == r[1], "top": lambda m, r: m[3] == r[3],
          "hcenter": lambda m, r: round(m[0] + m[2], 3) == round(r[0] + r[2], 3),
          "vcenter": lambda m, r: round(m[1] + m[3], 3) == round(r[1] + r[3], 3),
          "center": lambda m, r: round(m[0] + m[2], 3) == round(r[0] + r[2], 3)
          and round(m[1] + m[3], 3) == round(r[1] + r[3], 3)}
tutti = []
for kind, giusto in ATTESI.items():
    A, B, C = scena()
    clic(B)
    clic(A, Qt.ShiftModifier)
    b0 = box(B)
    ed.align(kind)
    tutti.append((kind, box(B) == b0 and giusto(box(A), box(B))))
check("A5 tutti e sette i comandi di Allinea: la prima (B) ferma, l'altra allineata a lei", all(ok for _, ok in tutti),
      [k for k, ok in tutti if not ok])

# ------------------------------------------------------------------ B. forma bloccata
A, B, C = scena()
ed.select([A])
ed.lock(True)
clic(A)
clic(B, Qt.ShiftModifier)
check("B0 una forma bloccata si può selezionare insieme a una libera", A in ed.selection and B in ed.selection)
a0, b0 = box(A), box(B)
msgs.clear()
ed.align("center")
check("B1 bloccata + libera: la libera si centra sulla bloccata (prima non succedeva niente)", box(A) == a0
      and centro(B) == centro(A) and box(B) != b0, (box(A), box(B), msgs))
check("B2 …e il messaggio parla della forma bloccata", any("forma bloccata" in m for m in msgs), msgs)

A, B, C = scena()
ed.select([B])
ed.lock(True)
clic(A)
clic(B, Qt.ShiftModifier)
a0, b0 = box(A), box(B)
ed.align("left")
check("B3 prima la libera, poi la bloccata: la bloccata non si muove e fa lei da riferimento", box(B) == b0
      and box(A)[0] == b0[0], (box(A), box(B)))
A, B, C = scena()
ed.select([A])
ed.lock(True)
ed.select([A])
msgs.clear()
ed.align("left")
check("B4 una forma sola (bloccata): niente da allineare, lo dice e non tocca niente", box(A) == (20, 20, 80, 60)
      and any("almeno due" in m for m in msgs), msgs)

# ------------------------------------------------------------------ C. senza ordine: come sempre
A, B, C = scena()
riquadro([A, B])
check("C0 riquadro attorno ad A e B: selezionate, senza una «prima»", set(ed.selection) == {A, B}
      and ed.first_selected() is None, [box(s) for s in ed.selection])
u = ops.union_bounds([A, B])
uc = (round(u.center().x(), 3), round(u.center().y(), 3))
msgs.clear()
ed.align("center")
check("C1 Centra i centri: tutte e due sul centro dell'ingombro, come prima", centro(A) == uc and centro(B) == uc,
      (centro(A), centro(B), uc))
check("C2 …senza il messaggio della prima forma", not any("prima forma" in m for m in msgs), msgs)
A, B, C = scena()
ed.select_all()
ed.align("left")
check("C3 Seleziona tutto + Allinea a sinistra: tutte sul bordo più a sinistra, come prima",
      [box(s)[0] for s in (A, B, C)] == [20, 20, 20], [box(s) for s in (A, B, C)])
A, B, C = scena()
clic(A)
riquadro([A, B, C], da_destra=True)
check("C4 un clic e poi un riquadro nuovo: la «prima» di prima non vale più", set(ed.selection) == {A, B, C}
      and ed.first_selected() is None, [box(s) for s in ed.selection])

# ------------------------------------------------------------------ D. casi di ogni giorno
A, B, C = scena()
clic(C)
clic(A, Qt.ShiftModifier)
clic(B, Qt.ShiftModifier)
c0 = box(C)
ed.align("bottom")
check("D0 tre forme (C per prima): A e B si appoggiano sul bordo in basso di C, che resta ferma", box(C) == c0
      and box(A)[1] == c0[1] and box(B)[1] == c0[1], [box(s) for s in (A, B, C)])
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
clic(C, Qt.ShiftModifier)
clic(A, Qt.ControlModifier)
check("D1 tolta la prima con Ctrl+clic: la «prima» diventa la seconda scelta (B)", ed.selection == [B, C]
      and ed.first_selected() is B, [box(s) for s in ed.selection])
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
a0, b0 = box(A), box(B)
ed.align("hcenter")
ed.undo()
check("D2 Annulla: B torna dov'era", [box(s) for s in ed.selection][1] == b0 and box(ed.selection[0]) == a0,
      [box(s) for s in ed.selection])
ed.align("vcenter")
s0, s1 = ed.selection
check("D3 …e Allinea di nuovo: la prima è ancora A", box(s0) == a0 and centro(s1)[1] == centro(s0)[1]
      and box(s1)[0] == b0[0], (box(s0), box(s1)))
ed.copy()
ed.paste()
spin(0.05)
check("D4 dopo Incolla le copie non hanno una «prima» (scelta fatta dal programma, non dalla persona)",
      len(ed.selection) == 2 and ed.first_selected() is None)
A, B, C = scena()
riquadro([A, B])
clic(C, Qt.ShiftModifier)
check("D5 riquadro e poi Maiusc+clic: ancora senza una «prima» (l'ordine non l'ha scelto la persona)",
      len(ed.selection) == 3 and ed.first_selected() is None)

# ------------------------------------------------------------------ E. menu, guida, traduzioni
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
a0 = box(A)
w.acts["align_hcenter"].trigger()
spin(0.05)
check("E0 dal comando «Centra in orizzontale»: A ferma, B centrata su A in orizzontale", box(A) == a0
      and centro(B)[0] == centro(A)[0] and centro(B)[1] != centro(A)[1], (box(A), box(B)))
frase = "La forma che selezioni per prima resta ferma"
check("E1 le sette schede della guida di Allinea lo spiegano", all(
    frase in HELP[k][1] for k in ("align_left", "align_right", "align_top", "align_bottom", "align_hcenter",
                                  "align_vcenter", "align_center")))
check("E2 …e le schede di Distribuisci non sono cambiate", frase not in HELP["dist_h"][1])
TESTI = ["Allineate alla prima forma selezionata, che resta ferma", "Allineate alla forma bloccata, che resta ferma"]
mancano = []
for lang in [x for x in LANGUAGES if x != SOURCE]:
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    lunga = [k for k in cat if k.startswith(frase)]
    for k in TESTI + (lunga or [frase]):
        if not cat.get(k) or cat[k] == k:
            mancano.append((lang, k[:40]))
check("E3 i testi nuovi sono tradotti in tutte le lingue", not mancano, mancano)

# ------------------------------------------------------------------ G. Stessa larghezza / Stessa altezza
def lato(s, which):
    return round(s.bounds().width() if which == "w" else s.bounds().height(), 3)


A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
clic(C, Qt.ShiftModifier)
a0 = box(A)
ed.same_size("w")
check("G0 Stessa larghezza: la dà la prima selezionata (A, 60 mm), che non cambia", box(A) == a0
      and [lato(s, "w") for s in (A, B, C)] == [60, 60, 60] and [lato(s, "h") for s in (B, C)] == [10, 30],
      [box(s) for s in (A, B, C)])
A, B, C = scena()
clic(B)
clic(A, Qt.ShiftModifier)
b0 = box(B)
w.acts["same_h"].trigger()
spin(0.05)
check("G1 Stessa altezza dal comando, prima B: A prende i 10 mm di B", box(B) == b0 and lato(A, "h") == 10
      and lato(A, "w") == 60, (box(A), box(B)))
check("G2 il comando si chiama «…della prima selezionata» e la guida dice lo stesso",
      w.acts["same_w"].text().replace("&", "") == "Stessa larghezza della prima selezionata"
      and "prima forma selezionata" in HELP["same_w"][1] and "prima forma selezionata" in HELP["same_h"][1])
A, B, C = scena()
riquadro([A, B])
ultima = ed.selection[-1]
ed.same_size("w")
check("G3 col riquadro (nessuna «prima»): la misura la dà l'ultima dell'elenco, come prima",
      lato(A, "w") == lato(B, "w") == lato(ultima, "w") and ed.first_selected() is None, (box(A), box(B)))
A, B, C = scena()
ed.select([A])
ed.lock(True)
clic(B)
clic(A, Qt.ShiftModifier)
a0 = box(A)
ed.same_size("w")
check("G4 una forma bloccata dà la misura comunque e non cambia", box(A) == a0 and lato(B, "w") == 60, (box(A), box(B)))
A, B, C = scena()
clic(A)
msgs.clear()
ed.same_size("w")
check("G5 una forma sola: lo dice e non tocca niente", box(A) == (20, 20, 80, 60)
      and any("la prima dà la misura" in m for m in msgs), msgs)
clic(B, Qt.ShiftModifier)
ed.same_size("h")
ed.undo()
check("G6 un solo passo di Annulla rimette l'altezza di B", lato(ed.selection[1], "h") == 10)
manca_g = []
for lang in [x for x in LANGUAGES if x != SOURCE]:
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    for k in ("Stessa larghezza della prima selezionata", "Stessa altezza della prima selezionata",
              "Seleziona almeno due forme: la prima dà la misura", HELP_IT_W, HELP_IT_H):
        if not cat.get(k) or cat[k] == k:
            manca_g.append((lang, k[:30]))
check("G7 testi di «Stessa misura» tradotti in tutte le lingue", not manca_g, manca_g)

# ------------------------------------------------------------------ F. difetti rimessi apposta
vero_same = editor_mod.Editor.same_size
editor_mod.Editor.same_size = lambda self, which: self.run("Stessa misura", ops.same_size, self.editable(),
                                                           self.editable()[-1], which)
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
ed.same_size("w")
check("F  con «Stessa misura» di prima comanda l'ultima (A diventa 20 mm): la prova G0 lo vedrebbe", lato(A, "w") == 20)
editor_mod.Editor.same_size = vero_same

vero_align = editor_mod.Editor.align


def align_di_prima(self, kind):
    sel = self.editable()
    if len(sel) < 2:
        self.message.emit("Seleziona almeno due forme da allineare")
        return
    locked = [s for s in self.selection if s.locked]
    self.run("Allinea", ops.align, sel, kind, locked[0].bounds() if locked else None)


editor_mod.Editor.align = align_di_prima
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
a0 = box(A)
ed.align("center")
check("F0 con il comando di prima A si sposta: la prova A1 lo vedrebbe", box(A) != a0, box(A))
A, B, C = scena()
ed.select([A])
ed.lock(True)
clic(A)
clic(B, Qt.ShiftModifier)
b0 = box(B)
ed.align("center")
check("F1 …e con una bloccata non succede niente: la prova B1 lo vedrebbe", box(B) == b0)
editor_mod.Editor.align = vero_align

vero_first = editor_mod.Editor.first_selected
editor_mod.Editor.first_selected = lambda self: self.selection[0] if self.selection else None
A, B, C = scena()
riquadro([A, B])
a0, b0 = box(A), box(B)
ed.align("center")
check("F2 se la «prima» valesse anche col riquadro, una delle due resterebbe ferma: la prova C1 lo vedrebbe",
      box(A) == a0 or box(B) == b0)
editor_mod.Editor.first_selected = vero_first
A, B, C = scena()
clic(A)
clic(B, Qt.ShiftModifier)
a0 = box(A)
ed.align("center")
check("F3 rimesso tutto a posto: A ferma e B centrata", box(A) == a0 and centro(B) == centro(A))

ed.dirty = False
w.close()
spin(0.2)
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
