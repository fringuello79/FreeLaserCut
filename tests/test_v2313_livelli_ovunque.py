# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.13 — I livelli a portata di mano dappertutto, e la freccetta delle misure che funziona (Ale, 6/12/2026:
«non appare niente premendo quella freccetta», «rendi intuitivo e facile da raggiungere ovunque la gestione dei livelli»).

Nel Banco la barra delle misure della selezione, quando è stretta, nascondeva le caselle dietro una freccetta «›» che
non faceva niente (il pulsante di Qt non lavora fuori dalla finestra principale); fra quelle c'era la casella del livello,
l'unico modo di cambiare livello a un oggetto. Ora:
D. barra della selezione: il livello è un pulsante sempre in vista; la freccetta allarga davvero la barra;
E. colonna degli strati: «+ Nuovo strato…» e lo strato scelto che si vede subito, anche vuoto;
G. menu del tasto destro: al centro il livello della selezione;
H. comando «Cambia livello (colore)…» nel menu Modifica, nella ricerca dei comandi e nell'interfaccia Classica;
I. traduzioni, schede d'aiuto, Lucio;
F. guasti messi apposta.
Uso: python tests/test_v2313_livelli_ovunque.py [classica|banco]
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


from PySide6.QtCore import QEvent, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core.document import Document, EllipseShape, RectShape, default_layer  # noqa: E402
from freelasercut.ui import banco as B  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402
from freelasercut.ui.editor import TOOL_LAYER  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402

main_window.apply_look(app)
w = main_window.MainWindow()
w.resize(1400, 860)
w.show()
ed = w.editor


def pump(n=40):
    for _ in range(n):
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


def nuovo():
    ed.set_document(Document())
    ed.current_layer = 1
    pump()
    return ed.doc


def metti(shape, x, y, layer):
    shape.layer = layer
    b = shape.bounds()
    shape.apply(QTransform.fromTranslate(x - b.x(), y - b.y()))
    ed.doc.add(shape)
    ed.doc.layer(layer)
    return shape


def prepara(sel=None):
    d = nuovo()
    x = metti(EllipseShape(110, 80), 150, 280, 1)
    y = metti(EllipseShape(150, 120), 150, 80, 1)
    z = metti(RectShape(60, 40), 300, 80, 3)
    ed.select([])
    ed.changed.emit()
    pump(60)
    if sel is not None:
        ed.select([(x, y, z)[k] for k in sel])
        pump(80)
    return d, x, y, z


def livelli():
    return [s.layer for s in ed.doc.shapes]


def titolo(pop):
    return pop.findChildren(QLabel)[0].text()


def finestrella():
    pop = getattr(w, "_layer_pop", None)
    return pop if pop is not None and pop.isVisible() else None


def chiudi():
    pop = finestrella()
    if pop is not None:
        pop.close()
    pump()


# ====================================================================== H. il comando (tutte e due le interfacce)
print("--- H. Il comando «Cambia livello (colore)…»")
act = w.acts.get("change_layer")
check("H1 il comando c'è, con il nome giusto e la sua scheda d'aiuto", act is not None
      and act.text().replace("&", "") == "Cambia livello (colore)…" and "change_layer" in HELP
      and HELP["change_layer"][0] == "Cambia livello (colore)")
from freelasercut.ui import lucio_ui  # noqa: E402

percorso = lucio_ui.percorsi_menu(w).get(id(act)) if act is not None else None
check("H2 sta nel menu Modifica, accanto a Blocca", percorso is not None and "Modifica" in str(percorso), percorso)
doc, x, y, z = prepara()
act.trigger()
pump()
pop = finestrella()
scr = (pop.screen() or app.primaryScreen()).availableGeometry() if pop is not None else None
check("H3 senza selezione: la finestrella parla dei prossimi disegni, segna il livello di adesso e sta nello schermo",
      pop is not None and titolo(pop) == "Colore per i prossimi disegni" and pop.swatches[1].current
      and scr.contains(pop.frameGeometry()), titolo(pop) if pop else None)
n0 = len(ed.undo_stack)
QTest.mouseClick(pop.swatches[7], Qt.LeftButton)
pump(60)
check("H4 scelto il 7: i prossimi disegni nascono lì, niente in Annulla, e la barra in basso lo dice",
      ed.current_layer == 7 and len(ed.undo_stack) == n0 and livelli() == [1, 1, 3]
      and w.statusBar().currentMessage() == "I prossimi disegni nascono sullo strato C07", w.statusBar().currentMessage())
nuova = RectShape(20, 20, layer=ed.current_layer)
ed.add(nuova)
pump(40)
check("H5 la forma disegnata dopo nasce sul livello scelto", ed.doc.shapes[-1].layer == 7)
ed.select([ed.doc.shapes[0]])
pump(60)
act.trigger()
pump()
pop = finestrella()
check("H6 con un oggetto selezionato la finestrella vale per quello", pop is not None
      and titolo(pop) == "Colore per l'oggetto selezionato" and pop.swatches[1].current)
QTest.mouseClick(pop.swatches[9], Qt.LeftButton)
pump(60)
check("H7 scelto il 9: si sposta solo l'oggetto selezionato, con il passo «Cambia livello» in Annulla",
      livelli() == [9, 1, 3, 7] and ed.undo_label() == "Cambia livello", livelli())
ed.select([])
pump(30)
act.trigger()
pump()
pop = finestrella()
QTest.mouseClick(pop.swatches[TOOL_LAYER], Qt.LeftButton)
pump(60)
check("H8 livello strumenti per i prossimi disegni: lo dice («non verranno incisi»)", ed.current_layer == TOOL_LAYER
      and "T1" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
L = getattr(w, "lucio", None)
if L is not None:
    m = L._pronto()
    m.prima = None
    esito, ss = m.rispondi("dove è il comando cambia livello")
    check("H9 Lucio sa dov'è il comando", esito != "non_so" and any(s["id"] in ("cmd:change_layer", "livello_nuovo")
                                                                    for s in ss), [s["id"] for s in ss][:4])
    male = []
    for q in ("come aggiungo un livello", "non riesco a vedere e creare nuovi livelli con colori diversi",
              "come metto una forma su un altro colore"):
        m.prima = None
        esito, ss = m.rispondi(q)
        if esito == "non_so" or not ({"livello_nuovo", "colori", "cmd:change_layer"} & {s["id"] for s in ss}):
            male.append((q, esito, [s["id"] for s in ss][:4]))
    check("H10 Lucio risponde a chi non trova i livelli", not male, male)

# ---- traduzioni (uguali nelle due interfacce)
NUOVE = ["+ Nuovo strato…",
         "Scegli un colore: gli oggetti selezionati passano su quello strato; senza selezione ci nascono i prossimi disegni",
         "Colore per i prossimi disegni", "I prossimi disegni vanno sul livello strumenti T1: non verranno incisi",
         "I prossimi disegni nascono sullo strato {0}", "Vuoto · i prossimi disegni", "Riduci la barra delle misure",
         "Livello della selezione: {0}. Clic per cambiare colore", "Più livelli",
         "La selezione sta su più livelli. Clic per metterla tutta su un colore", "Cambia livello (colore)…",
         HELP["banco:strato_nuovo"][0], HELP["banco:strato_nuovo"][1], HELP["change_layer"][0], HELP["change_layer"][1]]
manca = []
for lingua in ("en", "es", "fr", "pt", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8") as f:
        cat = json.load(f)
    for k in NUOVE:
        t = cat.get(k)
        if not t or t == k or sorted(re.findall(r"\{[^}]*\}", t)) != sorted(re.findall(r"\{[^}]*\}", k)):
            manca.append((lingua, k[:40]))
check("I1 i 15 testi nuovi sono tradotti in cinque lingue, con gli stessi segnaposto", not manca, manca[:5])

if UI == "classica":
    print("--- C. Interfaccia Classica")
    doc, x, y, z = prepara()
    w.acts["change_layer"].trigger()
    pump()
    pop = finestrella()
    QTest.mouseClick(pop.swatches[5], Qt.LeftButton)
    pump(60)
    check("C1 nella Classica il comando sceglie il livello dei prossimi disegni e la barra dei colori in basso lo segna",
          ed.current_layer == 5 and w.palette.swatches[5].current and not w.palette.swatches[1].current)
    check("C2 la barra delle misure della Classica ha ancora la sua casella del livello", w.numeric.layer_combo.isVisibleTo(w))
    ok = sum(results)
    print(f"\n{ok}/{len(results)} superati")
    from _uscita import esci

    esci(0 if ok == len(results) else 1)

# ====================================================================== D. la barra della selezione
print("--- D. La barra della selezione")
ctx = w.banco.ctx
rail = w.banco.rail
num = w.numeric
CAMPI = {"X": num.fx, "Y": num.fy, "L": num.fw, "A": num.fh, "%": num.fpct, "↻": num.fr, "centra": num.btn_center}


def dentro(wdg):
    """Il pulsante si vede davvero: visibile, dentro la barra e dentro il piano."""
    if not wdg.isVisibleTo(w):
        return False
    r = QRect(wdg.mapTo(w.canvas, QPoint(0, 0)), wdg.size())
    return w.canvas.rect().contains(r) and ctx.geometry().contains(r)


def in_cima(wdg):
    """Sopra gli altri pannelli: il clic al centro del pulsante arriva a lui."""
    c = wdg.mapTo(w.canvas, wdg.rect().center())
    sotto = w.canvas.childAt(c)
    while sotto is not None and sotto is not wdg:
        sotto = sotto.parentWidget()
    return sotto is wdg


male, viste = [], []
for larg in (1100, 1280, 1400, 1760):
    for officina in (False, True):
        w.resize(larg, 860)
        pump(30)
        doc, x, y, z = prepara(sel=[1])
        if officina:
            w.banco.officina_show("layers")
        else:
            w.banco.officina.hide_drawer() if w.banco.officina.isVisible() else None
        pump(80)
        ok_chip = dentro(ctx.chip) and in_cima(ctx.chip) and ctx.chip.text() == "C01 ▾"
        stretta = ctx._ext.isVisible()
        nascosti = [k for k, f in CAMPI.items() if not dentro(f)]
        if stretta:
            QTest.mouseClick(ctx._ext, Qt.LeftButton)
            pump(80)
        dopo = [k for k, f in CAMPI.items() if not (dentro(f) and in_cima(f))]
        chip_dopo = dentro(ctx.chip) and in_cima(ctx.chip)
        fuori = not w.canvas.rect().contains(ctx.geometry())
        viste.append((larg, officina, stretta, len(nascosti), len(dopo)))
        if not ok_chip or dopo or not chip_dopo or fuori or (stretta and not ctx.expanded) or (nascosti and not stretta):
            male.append((larg, officina, ok_chip, nascosti, dopo, chip_dopo, fuori, ctx.expanded))
        ctx.set_expanded(False)
        pump(30)
check("D1 a 1100, 1280, 1400 e 1760 px, con l'Officina aperta e chiusa: il pulsante del livello è sempre in vista e, "
      "con un clic sulla freccetta, si raggiungono tutte le misure", not male, male)
check("D2 il caso c'era davvero: in qualche misura della finestra le caselle non entravano", any(v[2] and v[3] for v in viste),
      viste)
w.banco.officina.hide_drawer() if w.banco.officina.isVisible() else None
w.resize(1400, 860)
pump(40)
doc, x, y, z = prepara(sel=[1])
check("D3 nel Banco la vecchia casella del livello non c'è più nella barra (c'è il pulsante)",
      not num.layer_combo.isVisibleTo(w) and ctx.chip.isVisibleTo(w) and ctx.chip.property("help_key") in HELP)
g0 = ctx.geometry()
banda = w.canvas.width() - 300 - 14 - 12 - (B.RULER + 10 + rail.width_hint() + 12)
check("D4 barra stretta di partenza: mai più larga dello spazio fra gli strati e la colonna destra",
      not ctx.expanded and g0.width() <= max(banda, 320) and ctx._ext.isVisible() and not ctx.b_less.isVisibleTo(w),
      (g0, banda))
QTest.mouseClick(ctx._ext, Qt.LeftButton)
pump(80)
check("D5 clic vero sulla freccetta: la barra si allarga, compaiono rotazione e «centra», e c'è il pulsante per ridurla",
      ctx.expanded and ctx.geometry().width() > g0.width() and dentro(num.fr) and dentro(num.btn_center)
      and ctx.b_less.isVisibleTo(w) and not ctx._ext.isVisible(), ctx.geometry())
QTest.mouseClick(ctx.b_less, Qt.LeftButton)
pump(80)
check("D6 «riduci»: la barra torna com'era", not ctx.expanded and ctx.geometry() == g0, (ctx.geometry(), g0))
ctx._ext.setFocus()
QTest.keyClick(ctx._ext, Qt.Key_Space)
pump(80)
check("D7 anche con la tastiera (Spazio sulla freccetta)", ctx.expanded)
ed.select([])
pump(60)
ed.select([ed.doc.shapes[0]])
pump(80)
check("D8 tolta la selezione, la prossima riparte dalla barra stretta", not ctx.expanded and ctx.geometry().width() <= max(banda, 320))
w.resize(1760, 900)
pump(40)
doc, x, y, z = prepara(sel=[1])
ctx.set_expanded(True)
pump(60)
check("D9 finestra larga: entra tutto, niente freccetta e niente da allargare", not ctx._ext.isVisible() and not ctx.expanded
      and all(dentro(f) for f in CAMPI.values()))
w.resize(1400, 860)
pump(40)
doc, x, y, z = prepara(sel=[1])
QTest.mouseClick(ctx.chip, Qt.LeftButton)
pump()
pop = finestrella()
check("D10 clic sul pulsante del livello: la finestrella dei colori per l'oggetto selezionato", pop is not None
      and titolo(pop) == "Colore per l'oggetto selezionato")
QTest.mouseClick(pop.swatches[2], Qt.LeftButton)
pump(80)
check("D11 scelto il rosso: l'oggetto cambia livello e il pulsante lo mostra subito", livelli() == [1, 2, 3]
      and ctx.chip.text() == "C02 ▾", (livelli(), ctx.chip.text()))
ed.select(list(ed.doc.shapes))
pump(80)
check("D12 oggetti di livelli diversi: il pulsante dice «Più livelli»", ctx.chip.text() == "Più livelli ▾", ctx.chip.text())
ed.select([ed.doc.shapes[0]])
pump(40)
B.apply_layer(w, None, TOOL_LAYER)
pump(80)
check("D13 oggetto sul livello strumenti: il pulsante dice «T1»", ctx.chip.text() == "T1 ▾", ctx.chip.text())
ed.doc.layer(3).name = "Taglio esterno lungo"
ed.select([ed.doc.shapes[2]])
ed.changed.emit()
pump(80)
check("D14 nome lungo: accorciato nel pulsante, intero nel suggerimento", ctx.chip.text().endswith("… ▾")
      and len(ctx.chip.text()) <= 13 and "Taglio esterno lungo" in ctx.chip.toolTip(), ctx.chip.text())

# ====================================================================== E. «Nuovo strato»
print("--- E. «+ Nuovo strato…»")


def carte():
    out = {}
    for c in rail.inner.findChildren(B.QFrame):
        if c.objectName() in ("bcCard", "bcCardOn") and c.property("strato_vuoto") is not None:
            bar = c.findChild(B._ColorBar)
            if bar is not None:
                out.setdefault(bar.property("layer_index"), []).append(bool(c.property("strato_vuoto")))
    return out


doc, x, y, z = prepara()
check("E1 in fondo agli strati c'è il pulsante «+ Nuovo strato…», con la sua scheda d'aiuto",
      rail.b_new.isVisibleTo(w) and rail.b_new.text() == "+ Nuovo strato…" and rail.b_new.property("help_key") in HELP)
QTest.mouseClick(rail.b_new, Qt.LeftButton)
pump()
pop = finestrella()
check("E2 senza selezione: la finestrella è per i prossimi disegni", pop is not None
      and titolo(pop) == "Colore per i prossimi disegni" and pop.swatches[1].current)
n0 = len(ed.undo_stack)
QTest.mouseClick(pop.swatches[4], Qt.LeftButton)
pump(80)
check("E3 scelto il 4: lo strato nuovo compare subito nella colonna, segnato come vuoto",
      ed.current_layer == 4 and rail.pending == 4 and carte() == {1: [False], 3: [False], 4: [True]}
      and len(ed.undo_stack) == n0 and 4 not in doc.layers, (carte(), rail.pending))
vuota = [c for c in rail.inner.findChildren(B.QFrame) if c.property("strato_vuoto") is True][0]
testi = [lab.fulltext for lab in vuota.findChildren(B._ElideLabel)]
check("E4 la scheda dello strato vuoto lo dice a parole", "Vuoto · i prossimi disegni" in testi, testi)
ed.add(RectShape(20, 20, layer=ed.current_layer))
pump(80)
check("E5 disegnata una forma: nasce su quello strato, che diventa uno strato vero (una scheda sola, non vuota)",
      ed.doc.shapes[-1].layer == 4 and carte() == {1: [False], 3: [False], 4: [False]} and rail.pending is None, carte())
ed.select([])
pump(30)
rail.pick_color(None)
pump()
QTest.mouseClick(finestrella().swatches[6], Qt.LeftButton)
pump(80)
QTest.mouseClick(rail._color_bar(6), Qt.LeftButton)
pump()
pop = finestrella()
check("E6 clic sul colore dello strato vuoto: si sceglie di nuovo il colore dei prossimi disegni", pop is not None
      and titolo(pop) == "Colore per i prossimi disegni")
QTest.mouseClick(pop.swatches[8], Qt.LeftButton)
pump(80)
check("E7 lo strato vuoto cambia colore, senza toccare gli altri", rail.pending == 8 and ed.current_layer == 8
      and carte().get(8) == [True] and 6 not in carte(), carte())
rail._toggle_open(8)
pump(60)
rail._apply(8, {"speed": 2750.0}, "Velocità livello")
pump(80)
ed.add(RectShape(20, 20, layer=ed.current_layer))
pump(80)
check("E8 lo strato vuoto si può aprire e regolare prima di disegnare: la forma nuova ne prende la velocità",
      ed.doc.shapes[-1].layer == 8 and doc.layers[8].speed == 2750.0)
ed.select([])
pump(30)
B.apply_layer(w, None, 1)
pump(80)
check("E9 scelto un colore già usato per i prossimi disegni: nessuna scheda vuota in più", rail.pending is None
      and ed.current_layer == 1 and all(v == [False] for v in carte().values()), carte())
B.apply_layer(w, None, TOOL_LAYER)
pump(80)
check("E10 livello strumenti per i prossimi disegni: nessuna scheda vuota", rail.pending is None and TOOL_LAYER not in carte())
doc, x, y, z = prepara(sel=[0])
QTest.mouseClick(rail.b_new, Qt.LeftButton)
pump()
pop = finestrella()
check("E11 con un oggetto selezionato «Nuovo strato» vale per quello", pop is not None
      and titolo(pop) == "Colore per l'oggetto selezionato")
QTest.mouseClick(pop.swatches[5], Qt.LeftButton)
pump(80)
check("E12 l'oggetto passa sullo strato nuovo, che si apre da solo", livelli() == [5, 1, 3] and rail.open_index == 5
      and carte().get(5) == [False], (livelli(), carte()))
ed.select([])
pump(30)
B.apply_layer(w, None, 11)
pump(60)
ed.select([ed.doc.shapes[1]])
pump(40)
B.apply_layer(w, None, 3)
pump(80)
check("E13 spostato un oggetto su un altro strato: lo strato vuoto scelto prima sparisce (i prossimi disegni non vanno "
      "più lì)", rail.pending is None and 11 not in carte() and ed.current_layer == 3, (rail.pending, carte()))
ed.select([])
pump(30)
B.apply_layer(w, None, 12)
pump(60)
rail.toggle_compact()
pump(60)
check("E14 colonna ridotta ai soli colori: niente pulsante e niente scheda vuota, senza errori",
      not rail.b_new.isVisibleTo(w) and not rail.inner.findChildren(B._ColorBar))
rail.toggle_compact()
pump(60)
check("E15 riallargata: lo strato vuoto c'è ancora", carte().get(12) == [True], carte())
nuovo()
pump(60)
check("E16 progetto nuovo: nessun errore, lo strato scelto per i prossimi disegni resta proposto",
      ed.current_layer == 1 or rail.pending in (None, ed.current_layer))

# ====================================================================== G. menu del tasto destro
print("--- G. Il menu del tasto destro")
doc, x, y, z = prepara(sel=[1])
tit, voci = w.banco.radial_items()
check("G1 le otto voci intorno sono quelle di prima",
      [v[0] for v in voci] == ["Duplica", "Separa", "Offset", "Serie", "In tracciato", "Rifletti", "Elimina", "Inquadra"],
      [v[0] for v in voci])
m = w.banco.open_radial(None, w.mapToGlobal(QPoint(700, 400)))
pump()
check("G2 con una selezione, al centro c'è «Livello»", m.center is not None and m.center.text() == "Livello"
      and len(m.buttons) == 8 and "Cambia livello" in m.center.toolTip())
QTest.mouseClick(m.center, Qt.LeftButton)
pump(60)
pop = finestrella()


def chiuso(menu):
    try:
        return not menu.isVisible()
    except RuntimeError:  # il menu si distrugge quando si chiude
        return True


check("G3 clic al centro: il menu si chiude e si apre la scelta dei colori per l'oggetto", pop is not None
      and titolo(pop) == "Colore per l'oggetto selezionato" and chiuso(m))
QTest.mouseClick(pop.swatches[10], Qt.LeftButton)
pump(80)
check("G4 e il colore scelto vale", livelli() == [1, 10, 3], livelli())
ed.select([])
pump(40)
m = w.banco.open_radial(None, w.mapToGlobal(QPoint(700, 400)))
pump()
check("G5 senza selezione il menu del piano è quello di prima, senza pulsante al centro", m.center is None
      and len(m.buttons) == 8)
m.close()
pump()

# ====================================================================== F. guasti messi apposta
print("--- F. Guasti messi apposta")
w.resize(1400, 860)
pump(40)
doc, x, y, z = prepara(sel=[1])
ctx._ext.removeEventFilter(ctx)  # guasto: la freccetta torna quella di Qt, che qui non fa niente
QTest.mouseClick(ctx._ext, Qt.LeftButton)
pump(80)
f1 = not ctx.expanded and not dentro(num.fr)
ctx._ext.installEventFilter(ctx)
chiudi()
check("F1 freccetta lasciata a Qt: la barra non si allarga e la rotazione resta nascosta (lo vedono D1 e D5)", f1)

doc, x, y, z = prepara()
vera_used = type(doc).used_layer_indices
B.apply_layer(w, None, 4)
pump(60)
type(doc).used_layer_indices = lambda self: set()  # guasto: lo strato vuoto non si accorge di essere stato usato
ed.add(RectShape(20, 20, layer=ed.current_layer))
pump(80)
f2 = carte().get(4) != [False]
type(doc).used_layer_indices = vera_used
rail.pending = None
rail.schedule()
pump(60)
check("F2 strato vuoto che resta anche dopo averci disegnato: due schede per lo stesso strato (lo vede E5)", f2, carte())

doc, x, y, z = prepara()
vera_set = ed.set_layer
ed.set_layer = lambda j: None  # guasto: la scelta per i prossimi disegni ignorata
B.apply_layer(w, None, 4)
pump(60)
f3 = ed.current_layer != 4
ed.set_layer = vera_set
check("F3 scelta ignorata: i prossimi disegni restano sul livello di prima (lo vedono H4 ed E3)", f3)

doc, x, y, z = prepara(sel=[1])
ctx.chip.hide()  # guasto: il pulsante del livello tolto dalla barra
pump(40)
f4 = not dentro(ctx.chip)
ctx.chip.show()
pump(40)
check("F4 pulsante del livello tolto: nel Banco non resta nessun modo in vista (lo vedono D1 e D3)", f4)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
