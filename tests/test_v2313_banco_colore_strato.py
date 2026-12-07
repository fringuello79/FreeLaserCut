# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.13 — Banco: il colore accanto al nome dello strato è un pulsante (Ale, 6/12/2026).

Una persona alle prime armi non trovava come mettere una forma su un livello nuovo: nel Banco l'unico modo era la
casella «Livello» della barra delle misure, che sugli schermi stretti finisce dietro una freccetta. Ora un clic sul
colore dello strato apre la scelta dei colori: con degli oggetti selezionati cambia livello a quelli (così nasce uno
strato nuovo), senza selezione cambia colore a tutto lo strato, che tiene le sue impostazioni.

A. Il calcolo (Editor.recolor_layer): colore libero, colore usato, Annulla e Ripeti, gruppi, forme bloccate, livello
   strumenti, altri piani di lavoro, foto, livello nascosto, G-code uguale dopo il cambio di colore.
B. La finestra del Banco: il pulsante, la finestrella dei colori, selezione e niente selezione, messaggi, tastiera,
   misure della colonna, traduzioni, scheda d'aiuto, Lucio.
C. Interfaccia Classica: niente cambia (la barra dei colori in basso c'è e funziona come prima).
F. Guasti messi apposta.
Uso: python tests/test_v2313_banco_colore_strato.py [classica|banco]
"""
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "classica" if "classica" in sys.argv else "banco"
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


from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import machines  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import (  # noqa: E402
    CutSettings, EllipseShape, GroupShape, ImageShape, RectShape, default_layer,
)
from freelasercut.ui import main_window  # noqa: E402
from freelasercut.ui.editor import TOOL_LAYER  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402

main_window.apply_look(app)
w = main_window.MainWindow()
w.resize(1400, 860)
w.show()
ed = w.editor


def pump(n=30):
    for _ in range(n):
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)  # le schede tolte dalla colonna spariscono davvero


def nuovo():
    w.new_project() if hasattr(w, "new_project") else None
    from freelasercut.core.document import Document

    ed.set_document(Document())
    pump()
    return ed.doc


def metti(shape, x, y, layer):
    shape.layer = layer
    b = shape.bounds()
    shape.apply(QTransform.fromTranslate(x - b.x(), y - b.y()))
    ed.doc.add(shape)
    ed.doc.layer(layer)
    return shape


def livelli():
    return [s.layer for s in ed.doc.shapes]


def campi(cs):
    d = cs.to_dict()
    d.pop("index", None)
    return d


# ====================================================================== A. il calcolo
print("--- A. Editor.recolor_layer")
doc = nuovo()
a = metti(RectShape(40, 30), 20, 20, 1)
b = metti(EllipseShape(30, 30), 80, 20, 1)
c = metti(RectShape(20, 20), 20, 80, 3)
cs1 = doc.layer(1)
cs1.speed, cs1.power_max, cs1.passes, cs1.mode, cs1.name = 4200.0, 47.0, 3, "fill", "Scritta"
prima1 = campi(cs1)
prima5_default = campi(default_layer(5, user=True))
ed.changed.emit()
pump()
n0 = len(ed.undo_stack)
r = ed.recolor_layer(1, 5)
check("A1 colore libero: tutte le forme dello strato passano al livello nuovo, le altre no",
      r == (2, "colore", 0) and livelli() == [5, 5, 3], (r, livelli()))
check("A2 colore libero: lo strato si porta dietro velocità, potenza, passate, modalità e nome",
      campi(doc.layers[5]) == prima1 and doc.layers[5].index == 5 and doc.layers[5].speed == 4200.0
      and doc.layers[5].power_max == 47.0 and doc.layers[5].passes == 3 and doc.layers[5].label() == "Scritta",
      campi(doc.layers[5]))
check("A3 un'azione sola per Annulla, con il suo nome", len(ed.undo_stack) == n0 + 1
      and ed.undo_label() == "Cambia colore dello strato", ed.undo_label())
ed.undo()
pump()
check("A4 Annulla: forme sul livello di prima, il livello 5 nato con il passo non c'è più, l'1 è intatto",
      livelli() == [1, 1, 3] and 5 not in doc.layers and campi(doc.layer(1)) == prima1
      and campi(default_layer(5, user=True)) == prima5_default, (livelli(), 5 in doc.layers))
ed.redo()
pump()
check("A5 Ripeti: di nuovo sul 5 con le impostazioni dello strato", livelli() == [5, 5, 3]
      and campi(doc.layers[5]) == prima1)
# colore già usato: si unisce, valgono le impostazioni di quello
prima3 = campi(doc.layer(3))
r = ed.recolor_layer(5, 3)
check("A6 colore già usato: le forme si uniscono e le impostazioni di quello strato non cambiano",
      r == (2, "unito", 0) and livelli() == [3, 3, 3] and campi(doc.layers[3]) == prima3, (r, livelli()))
n1 = len(ed.undo_stack)
check("A7 stesso colore o strato vuoto: niente da fare, niente in Annulla",
      ed.recolor_layer(3, 3) == (0, "", 0) and ed.recolor_layer(9, 4) == (0, "", 0)
      and ed.recolor_layer(TOOL_LAYER, 4) == (0, "", 0) and len(ed.undo_stack) == n1 and livelli() == [3, 3, 3])

doc = nuovo()
g1, g2 = RectShape(10, 10), RectShape(10, 10)
g1.layer, g2.layer = 1, 2
grp = GroupShape([g1, g2])
grp.layer = 1
doc.add(grp)
solo = metti(RectShape(10, 10), 60, 60, 1)
r = ed.recolor_layer(1, 7)
check("A8 gruppo con pezzi di due strati: cambia solo il pezzo dello strato scelto",
      r[0] == 2 and r[1] == "colore" and [leaf.layer for leaf, _ in grp.leaves()] == [7, 2] and grp.layer == 7
      and solo.layer == 7, (r, [leaf.layer for leaf, _ in grp.leaves()], grp.layer))

doc = nuovo()
la = metti(RectShape(10, 10), 10, 10, 1)
lb = metti(RectShape(10, 10), 40, 10, 1)
lb.locked = True
r = ed.recolor_layer(1, 6)
check("A9 le forme bloccate restano dov'erano e vengono contate", r == (1, "colore", 1) and livelli() == [6, 1], (r, livelli()))
la.locked = True
n2 = len(ed.undo_stack)
r = ed.recolor_layer(6, 8)
check("A10 strato tutto bloccato: non si muove niente", r == (0, "", 1) and livelli() == [6, 1]
      and len(ed.undo_stack) == n2, (r, livelli()))

doc = nuovo()
ta = metti(RectShape(10, 10), 10, 10, 2)
doc.layer(TOOL_LAYER)
t_prima = campi(doc.layers[TOOL_LAYER])
doc.layer(2).speed = 777.0
r = ed.recolor_layer(2, TOOL_LAYER)
check("A11 verso il livello strumenti T1: le forme ci vanno, le impostazioni di T1 non si toccano",
      r == (1, "unito", 0) and ta.layer == TOOL_LAYER and campi(doc.layers[TOOL_LAYER]) == t_prima, (r, ta.layer))

doc = nuovo()
p0 = metti(RectShape(10, 10), 10, 10, 1)
doc.layer(1).speed = 3333.0
ed.add_plate()
pump()
p1a = metti(RectShape(10, 10), 10, 10, 1)
p1b = metti(RectShape(10, 10), 40, 10, 4)
doc.layer(4).speed = 999.0
ed.set_plate(0)
pump()
r = ed.recolor_layer(1, 4)
check("A12 il colore usato in un altro piano non è «libero»: si unisce e le sue impostazioni restano",
      r == (1, "unito", 0) and p0.layer == 4 and doc.layers[4].speed == 999.0, (r, doc.layers[4].speed))
check("A13 le forme dello stesso strato negli altri piani non si toccano", p1a.layer == 1 and p1b.layer == 4)

doc = nuovo()
foto = ImageShape(None, 40, 30, layer=0)
doc.add(foto)
doc.layer(0).mode = "image"
vett = metti(RectShape(10, 10), 80, 10, 1)
r = ed.recolor_layer(0, 9)
check("A14 strato di foto su un colore libero: resta in modalità Immagine", r[:2] == (1, "colore")
      and foto.layer == 9 and doc.layers[9].mode == "image", (r, foto.layer, doc.layers[9].mode))
r = ed.recolor_layer(1, 9)
check("A15 disegni mandati su uno strato di foto: non si mescolano (foto e disegni su livelli diversi)",
      vett.layer != foto.layer and doc.layer(foto.layer).mode == "image", (vett.layer, foto.layer))

doc = nuovo()
h1 = metti(RectShape(10, 10), 10, 10, 1)
h2 = metti(RectShape(10, 10), 40, 10, 2)
doc.layer(2).show = False
ed.recolor_layer(1, 2)
check("A16 colore di uno strato nascosto: torna visibile, se no le forme sparirebbero", doc.layers[2].show is True
      and h1.layer == 2)

prof = machines.preset_profile("Longer B1 40W")


def righe(d):
    job = gcode.generate(d, prof, gcode.JobOptions())
    return [ln for ln in job.lines if ln and not ln.lstrip().startswith((";", "("))]


doc = nuovo()
metti(RectShape(40, 30), 20, 20, 1)
metti(EllipseShape(30, 30), 80, 20, 1)
doc.layer(1).speed, doc.layer(1).power_max, doc.layer(1).mode = 2600.0, 41.0, "fill"
g_prima = righe(doc)
ed.recolor_layer(1, 12)
g_dopo = righe(doc)
check("A17 dopo il cambio di colore il G-code è identico riga per riga (stesse impostazioni)",
      len(g_prima) > 50 and g_prima == g_dopo, (len(g_prima), len(g_dopo)))

# ====================================================================== C. Classica
if UI == "classica":
    print("--- C. Interfaccia Classica")
    from freelasercut.ui.panels_design import PaletteBar

    doc = nuovo()
    s1 = metti(RectShape(10, 10), 10, 10, 1)
    ed.changed.emit()
    pump()
    check("C1 la barra dei colori in basso c'è, con 31 caselle", isinstance(w.palette, PaletteBar)
          and len(w.palette.swatches) == 31 and w.palette.isVisibleTo(w))
    ed.select([s1])
    w.palette.pick(4)
    pump()
    check("C2 clic su un colore: la selezione passa su quel livello, come prima", s1.layer == 4
          and ed.undo_label() == "Cambia livello")
    check("C3 nella Classica non c'è la colonna degli strati del Banco", getattr(w, "banco", None) is None)
    doc = nuovo()
    metti(RectShape(10, 10), 10, 10, 1)
    doc.layer(1).speed = 2100.0
    ed.changed.emit()
    pump()
    ed.recolor_layer(1, 5)
    pump(40)
    ed.undo()
    pump(40)
    ed.redo()
    pump(40)
    check("C4 cambio di colore, Annulla e Ripeti con la finestra Classica che si ridisegna: le impostazioni seguono",
          livelli() == [5] and doc.layers[5].speed == 2100.0, (livelli(), doc.layers[5].speed if 5 in doc.layers else None))
    ok = sum(results)
    print(f"\n{ok}/{len(results)} superati")
    from _uscita import esci

    esci(0 if ok == len(results) else 1)

# ====================================================================== B. il Banco
print("--- B. La colonna degli strati")
from freelasercut.ui import banco as B  # noqa: E402

rail = w.banco.rail


def schede():
    return {b.property("layer_index"): b for b in rail.inner.findChildren(B._ColorBar)}


def prepara():
    d = nuovo()
    x = metti(EllipseShape(110, 80), 150, 280, 1)
    y = metti(EllipseShape(150, 120), 150, 80, 1)
    z = metti(RectShape(60, 40), 300, 80, 3)
    d.layer(1).speed, d.layer(1).power_max = 2100.0, 55.0
    ed.select([])
    ed.changed.emit()
    pump(60)
    return d, x, y, z


def chiudi():
    pop = getattr(rail, "_color_pop", None)
    if pop is not None and pop.isVisible():
        pop.close()
    pump()


doc, x, y, z = prepara()
bars = schede()
bar = bars.get(1)
check("B1 ogni strato ha il suo pulsante del colore, largo almeno 24 px e alto 34",
      set(bars) == {1, 3} and bar.width() >= 24 and bar.height() >= 34 and bar.isVisibleTo(w), (set(bars),))
check("B2 il pulsante si capisce: manina, suggerimento, nome per chi usa lo schermo parlante, scheda d'aiuto",
      bar.cursor().shape() == Qt.PointingHandCursor and "colore" in bar.toolTip().lower()
      and bar.accessibleName() == "Cambia colore" and bar.property("help_key") in HELP
      and HELP[bar.property("help_key")][0] == "Colore dello strato")
check("B3 sotto gli strati una riga dice che il colore si clicca", rail.color_hint.isVisibleTo(w)
      and "Clic sul colore" in rail.color_hint.text())
aperto = rail.open_index
QTest.mouseClick(bar, Qt.LeftButton, Qt.NoModifier, QPoint(bar.width() // 2, bar.height() // 2))
pump(40)
pop = getattr(rail, "_color_pop", None)
check("B4 clic vero sul colore: si apre la scelta dei colori e la scheda dello strato non si apre né si chiude",
      pop is not None and pop.isVisible() and rail.open_index == aperto, (pop, rail.open_index))
tit = pop.findChildren(B.QLabel)[0].text()
check("B5 senza selezione il titolo dice «tutto lo strato» e segna il colore di adesso e quelli usati",
      tit == "Colore per tutto lo strato C01" and len(pop.swatches) == 31 and pop.swatches[1].current
      and not pop.swatches[3].current and pop.swatches[1].used and pop.swatches[3].used and not pop.swatches[5].used,
      tit)
scr = (pop.screen() or app.primaryScreen()).availableGeometry()
check("B6 la finestrella sta tutta nello schermo, sotto il pulsante", scr.contains(pop.frameGeometry())
      and pop.y() >= bar.mapToGlobal(QPoint(0, 0)).y())
n0 = len(ed.undo_stack)
QTest.mouseClick(pop.swatches[5], Qt.LeftButton)
pump(60)
check("B7 scelto un colore libero senza selezione: tutto lo strato cambia colore e tiene le impostazioni",
      not pop.isVisible() and livelli() == [5, 5, 3] and doc.layers[5].speed == 2100.0
      and doc.layers[5].power_max == 55.0 and len(ed.undo_stack) == n0 + 1
      and "ha cambiato colore" in w.statusBar().currentMessage(), (livelli(), w.statusBar().currentMessage()))
check("B8 la colonna si aggiorna: gli strati sono 03 e 05", set(schede()) == {3, 5}, set(schede()))
ed.undo()
pump(60)
check("B9 Annulla rimette lo strato com'era", livelli() == [1, 1, 3] and set(schede()) == {1, 3})
ed.redo()
pump(60)
check("B9b Ripeti, dopo che la finestra si è ridisegnata: di nuovo sul 5 con velocità e potenza dello strato",
      livelli() == [5, 5, 3] and doc.layers[5].speed == 2100.0 and doc.layers[5].power_max == 55.0,
      (livelli(), doc.layers[5].speed if 5 in doc.layers else None))
ed.undo()
pump(60)
x, y, z = ed.doc.shapes  # Annulla ricrea le forme: quelle di prima non sono più nel progetto

# con una selezione: solo quegli oggetti (così nasce lo strato nuovo)
ed.select([y])
pump(40)
pop = rail.pick_color(1)
pump()
tit = pop.findChildren(B.QLabel)[0].text()
check("B10 con un oggetto selezionato il titolo dice «l'oggetto selezionato»", tit == "Colore per l'oggetto selezionato", tit)
n0 = len(ed.undo_stack)
QTest.mouseClick(pop.swatches[2], Qt.LeftButton)
pump(60)
check("B11 colore libero con la selezione: si sposta solo l'oggetto scelto e nasce lo strato nuovo",
      livelli() == [1, 2, 3] and set(schede()) == {1, 2, 3} and len(ed.undo_stack) == n0 + 1
      and ed.undo_label() == "Cambia livello", (livelli(), set(schede())))
check("B12 lo strato nuovo si apre da solo e la barra in basso dice dove regolarlo", rail.open_index == 2
      and w.statusBar().currentMessage().startswith("Nuovo strato C02"), (rail.open_index, w.statusBar().currentMessage()))
check("B13 lo strato nuovo parte dalle sue impostazioni, non da quelle dello strato di prima",
      doc.layers[2].speed == default_layer(2, user=True).speed and doc.layers[1].speed == 2100.0)
# selezione su uno strato, clic sul colore di un altro: vale la selezione
ed.select([x, y])
pump(40)
pop = rail.pick_color(3)
pump()
tit = pop.findChildren(B.QLabel)[0].text()
check("B14 due oggetti di strati diversi: il titolo li conta e nessun colore è segnato come «di adesso»",
      tit == "Colore per i 2 oggetti selezionati" and not any(s.current for s in pop.swatches.values()), tit)
QTest.mouseClick(pop.swatches[3], Qt.LeftButton)
pump(60)
check("B15 clic sul colore di un altro strato con la selezione: si spostano gli oggetti selezionati, non lo strato",
      livelli() == [3, 3, 3] and "spostati sullo strato C03" in w.statusBar().currentMessage(),
      (livelli(), w.statusBar().currentMessage()))
# stesso colore: niente
n0 = len(ed.undo_stack)
rail.apply_color(3, 3)
pump()
check("B16 scelto lo stesso colore: non succede niente e Annulla non guadagna passi", len(ed.undo_stack) == n0
      and livelli() == [3, 3, 3])

doc, x, y, z = prepara()
rail.apply_color(1, 3)
pump(60)
check("B17 senza selezione su un colore già usato: gli strati si uniscono e il messaggio dice quali impostazioni valgono",
      livelli() == [3, 3, 3] and w.statusBar().currentMessage().startswith("Strato unito a C03"),
      w.statusBar().currentMessage())

doc, x, y, z = prepara()
y.locked = True
ed.select([y])
pump(40)
pop = rail.pick_color(1)
pump()
check("B18 selezione bloccata: nessuna finestrella, un messaggio chiaro, e lo strato non viene spostato per sbaglio",
      pop is None and "bloccati" in w.statusBar().currentMessage() and livelli() == [1, 1, 3])
rail.apply_color(1, 6)
pump()
check("B19 anche chiamando la scelta a mano, con la selezione bloccata non si muove niente", livelli() == [1, 1, 3])
y.locked = False

doc, x, y, z = prepara()
rail.open_index = 1
rail.rebuild()
pump(40)
rail.apply_color(1, 8)
pump(60)
check("B20 lo strato aperto resta aperto dopo il cambio di colore", rail.open_index == 8 and livelli() == [8, 8, 3])
ed.select([x])
pump(30)
rail.apply_color(8, TOOL_LAYER)
pump(60)
check("B21 oggetto selezionato sul livello strumenti T1: lo dice («non verranno incisi»)",
      x.layer == TOOL_LAYER and "T1" in w.statusBar().currentMessage(), w.statusBar().currentMessage())

doc, x, y, z = prepara()
bar = schede()[1]
bar.setFocus(Qt.TabFocusReason)
pump()
QTest.keyClick(bar, Qt.Key_Space)
pump(40)
pop = getattr(rail, "_color_pop", None)
check("B22 con la tastiera: il pulsante prende il fuoco con Tab e Spazio apre i colori",
      bar.focusPolicy() & Qt.TabFocus and pop is not None and pop.isVisible())
QTest.keyClick(pop, Qt.Key_Escape)
pump()
check("B23 Esc chiude la finestrella senza cambiare niente", not pop.isVisible() and livelli() == [1, 1, 3])

larg = rail.width_hint()
carte = [c for c in rail.inner.findChildren(B.QFrame) if c.objectName() in ("bcCard", "bcCardOn")]
check("B24 il pulsante non allarga le schede: stanno nella colonna", carte
      and all(c.minimumSizeHint().width() <= larg for c in carte), [c.minimumSizeHint().width() for c in carte])
check("B25 la colonna chiede l'altezza che serve anche con la riga nuova", rail.desired_height() >= rail.foot.sizeHint().height()
      and rail.height() >= 0)
rail.toggle_compact()
pump(40)
check("B26 colonna ridotta ai soli colori: come prima (niente pulsanti del colore, niente riga)",
      not schede() and not rail.color_hint.isVisibleTo(w))
rail.toggle_compact()
pump(40)

# ---- traduzioni, aiuto, Lucio
NUOVE = ["Cambia colore dello strato", "Cambia colore",
         "Cambia colore: con degli oggetti selezionati sposta quelli su un altro livello, senza selezione tutto lo strato",
         "Livello {0:02d}: già usato, gli oggetti si uniscono a questo strato", "Livello {0:02d}: libero",
         "Strumenti: non viene mai inciso",
         "Clic sul colore di uno strato per cambiarlo. Con degli oggetti selezionati cambia solo quelli: così nasce uno "
         "strato nuovo.",
         "Gli oggetti selezionati sono bloccati: sbloccali per cambiare loro il livello",
         "Colore per i {0} oggetti selezionati", "Colore per l'oggetto selezionato", "Colore per tutto lo strato {0}",
         "Ogni colore è un livello, con la sua velocità e la sua potenza. Il pallino bianco segna i colori già usati.",
         "Oggetti selezionati sul livello strumenti T1: non verranno incisi",
         "Nuovo strato {0}: regola qui a sinistra velocità e potenza", "Oggetti selezionati spostati sullo strato {0}",
         "Gli oggetti di questo strato sono bloccati: sbloccali per cambiare colore",
         "Strato spostato sul livello strumenti T1: non verrà inciso",
         "Lo strato ha cambiato colore: ora è {0}, con le stesse impostazioni",
         "Strato unito a {0}: valgono velocità e potenza di {0}", "{0} oggetti bloccati sono rimasti dov'erano",
         HELP["banco:strato_colore"][0], HELP["banco:strato_colore"][1]]
manca = []
for lingua in ("en", "es", "fr", "pt", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8") as f:
        cat = json.load(f)
    for k in NUOVE:
        t = cat.get(k)
        if not t or t == k or sorted(re.findall(r"\{[^}]*\}", t)) != sorted(re.findall(r"\{[^}]*\}", k)):
            manca.append((lingua, k[:40]))
check("B27 i 22 testi nuovi sono tradotti in cinque lingue, con gli stessi segnaposto", not manca, manca[:5])

from freelasercut.lucio import schede_de, schede_en, schede_it  # noqa: E402

ids = [[s for s in mod.SCHEDE if s["id"] == "livello_nuovo"] for mod in (schede_it, schede_en, schede_de)]
check("B28 Lucio ha la scheda «livello nuovo» in italiano, inglese e tedesco, con almeno 8 domande",
      all(len(i) == 1 and len(i[0]["domande"]) >= 8 for i in ids))
L = getattr(w, "lucio", None)
if L is not None:
    m = L._pronto()
    male = []
    for q in ("come aggiungo un livello", "non riesco a vedere e creare nuovi livelli con colori diversi",
              "nel banco come cambio colore a uno strato"):
        m.prima = None
        esito, ss = m.rispondi(q)
        if esito == "non_so" or "livello_nuovo" not in [s["id"] for s in ss]:
            male.append((q, esito, [s["id"] for s in ss][:4]))
    check("B29 Lucio, alle domande di chi non trova i livelli, propone la scheda giusta", not male, male)
    m.prima = None
    esito, ss = m.rispondi("a cosa servono i colori in basso")
    check("B30 la scheda dei colori in basso risponde ancora alla sua domanda", "colori" in [s["id"] for s in ss][:2],
          [s["id"] for s in ss][:4])

# ====================================================================== F. guasti messi apposta
print("--- F. Guasti messi apposta")
vero = CutSettings.from_dict
CutSettings.from_dict = classmethod(lambda cls, d: default_layer(d["index"]))  # guasto: le impostazioni non seguono
doc = nuovo()
metti(RectShape(10, 10), 10, 10, 1)
doc.layer(1).speed = 4200.0
ed.recolor_layer(1, 5)
f1 = doc.layers[5].speed != 4200.0
CutSettings.from_dict = vero
check("F1 impostazioni non portate sul colore nuovo: la prova A2 lo vede", f1)

doc, x, y, z = prepara()
ed.select([y])
pump(30)
vera_ed = ed.editable
ed.editable = lambda: []  # guasto: la selezione ignorata
ed.selection, tenuta = [], ed.selection
rail.apply_color(1, 2)
pump(40)
ed.editable = vera_ed
check("F2 selezione ignorata: si sposta tutto lo strato, la prova B11 lo vede", livelli() != [1, 2, 3], livelli())

doc, x, y, z = prepara()
bar = schede()[1]
bar.setAttribute(Qt.WA_TransparentForMouseEvents, True)  # guasto: il colore torna a essere un disegno e basta
rail._color_pop = None
aperto = rail.open_index
QTest.mouseClick(rail.inner.childAt(bar.mapTo(rail.inner, QPoint(5, 5))) or bar.parentWidget(), Qt.LeftButton)
pump(60)
check("F3 pulsante sordo al clic: nessuna finestrella (e si apre la scheda), la prova B4 lo vede",
      getattr(rail, "_color_pop", None) is None and rail.open_index != aperto, rail.open_index)

doc = nuovo()
q0 = metti(RectShape(10, 10), 10, 10, 1)
ed.add_plate()
pump()
metti(RectShape(10, 10), 40, 10, 4)
doc.layer(4).speed = 999.0
ed.set_plate(0)
pump()
vera_used = type(doc).used_layer_indices
type(doc).used_layer_indices = lambda self: {leaf.layer for s in self.shapes for leaf, _ in s.leaves()}  # solo questo piano
ed.recolor_layer(1, 4)
type(doc).used_layer_indices = vera_used
check("F4 «libero» guardato solo nel piano aperto: le impostazioni dell'altro piano vengono sovrascritte, la prova A12 "
      "lo vede", doc.layers[4].speed != 999.0, doc.layers[4].speed)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
