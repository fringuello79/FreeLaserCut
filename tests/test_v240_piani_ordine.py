# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0: i piani di lavoro si spostano trascinandoli, dalle linguette e nella vista d'insieme (un solo ordine).

A  documento: ogni spostamento con 1, 2, 5 e 12 piani; piano aperto, oggetti, uid e livelli non cambiano; nomi;
B  editor: Annulla e Ripeti, anche con piani aggiunti o tolti dopo; salva e riapri; G-code identico;
C  vista d'insieme con il mouse vero: trascinare un piano, il vuoto, clic, Esc, tasto destro, stesso posto;
D  linguette con il mouse vero e dal tasto destro;
E  piano in incisione: ▶ e percentuale lo seguono, il lavoro non si ferma;
X  guasti voluti.
Uso: python tests/test_v240_piani_ordine.py [banco]
"""
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)


def _exec(self):
    for b in self.buttons():
        if self.buttonRole(b) == QMessageBox.AcceptRole:
            b.click()
            break
    return 0


QMessageBox.exec = _exec
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.core.gcode import generate  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from _uscita import esci  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, "" if cond else info, flush=True)


def spin(t=0.15):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=15.0):
    e = time.time() + t
    while time.time() < e and not fn():
        app.processEvents()
        time.sleep(0.005)
    return bool(fn())


def documento(n):
    d = Document()
    while len(d.plates) < n:
        d.add_plate()
    for i in range(n):
        d.current = i
        for k in range(i + 1):
            r = RectShape(10 + i, 8, layer=1 + i % 3)
            r.apply(QTransform.fromTranslate(15 + 12 * k, 20 + 5 * i))
            d.add(r)
    d.current = 0
    return d


def foto(d):
    return {p.uid: [s.to_dict() for s in p.shapes] for p in d.plates}


def nomi(d):
    return [d.plate_name(i) for i in range(len(d.plates))]


print("--- A documento")
tutto = True
for n in (1, 2, 5, 12):
    casi = [(i, j) for i in range(-1, n + 1) for j in range(-1, n + 1)]
    for i, j in casi if n < 12 else random.Random(7).sample(casi, 40):
        for cur in {0, n // 2, n - 1}:
            d = documento(n)
            d.current = cur
            uids, prima, nn = [p.uid for p in d.plates], foto(d), nomi(d)
            ok = d.move_plate(i, j)
            att = list(range(n))
            if 0 <= i < n and 0 <= j < n and i != j:
                att.insert(j, att.pop(i))
                tutto &= ok
            else:
                tutto &= not ok
            tutto &= [p.uid for p in d.plates] == [uids[k] for k in att] and d.plate.uid == uids[cur]
            tutto &= foto(d) == prima and nomi(d) == [nn[k] for k in att]
check("A1 ogni spostamento: ordine giusto, piano aperto, oggetti, uid e nomi seguono", tutto)
d = documento(3)
d.move_plate(2, 0)
d.add_plate()
check("A2 un piano nuovo non prende un nome già usato", nomi(d) == ["Piano 3", "Piano 1", "Piano 2", "Piano 4"], nomi(d))
d.remove_plate(1)
d.add_plate()
check("A3 neanche dopo averne tolto uno", len(set(nomi(d))) == 4, nomi(d))

print("--- B editor")
w = MainWindow()
w.resize(1300, 850)
w.show()
spin(0.6)
ed, bar, ov = w.editor, w.plate_bar, w.plate_overview


def nuovo(n):
    ed.set_document(documento(n))
    spin(0.1)
    return [p.uid for p in ed.doc.plates]


def ordine():
    return [p.uid for p in ed.doc.plates]


u = nuovo(4)
g = {k: None for k in u}


def gcode():
    out = {}
    cur = ed.doc.current
    for i, p in enumerate(ed.doc.plates):
        ed.doc.current = i
        out[p.uid] = [x for x in generate(ed.doc, w.profile).lines if not x.startswith(";")]
    ed.doc.current = cur
    return out


g0, f0 = gcode(), foto(ed.doc)
cambi = []
ed.changed.connect(lambda: cambi.append(1))
ed.move_plate(0, 2)
check("B1 spostato, senza segnalare un disegno cambiato; progetto da salvare", ordine() == [u[1], u[2], u[0], u[3]]
      and not cambi and ed.dirty)
check("B2 G-code di ogni piano identico", gcode() == g0)
ed.undo()
check("B3 Annulla rimette ordine e nomi", ordine() == u and nomi(ed.doc)[0] == "Piano 1" and foto(ed.doc) == f0
      and not any(p.name for p in ed.doc.plates))
ed.redo()
check("B4 Ripeti", ordine() == [u[1], u[2], u[0], u[3]] and foto(ed.doc) == f0)
fp = os.path.join(tempfile.mkdtemp(), "ordine.flcut")
ed.doc.save(fp)
d2 = Document.load(fp)
check("B5 salvato e riaperto: stesso ordine, nomi e piano aperto", nomi(d2) == nomi(ed.doc) and d2.current == ed.doc.current
      and [len(p.shapes) for p in d2.plates] == [2, 3, 1, 4], nomi(d2))
ed.move_plate(3, 0)
ed.doc.add_plate("In più")
ed.doc.remove_plate(ed.doc.plate_index(u[1]))
ed.undo()
check("B6 Annulla con un piano aggiunto e uno tolto: nessuno perso né doppio", ordine()[:3] == [u[2], u[0], u[3]]
      and nomi(ed.doc)[-1] == "In più" and len(ordine()) == 4, nomi(ed.doc))
u = nuovo(3)
f7 = foto(ed.doc)
ed.run("sposta", lambda: ed.doc.shapes[0].apply(QTransform.fromTranslate(5, 0)))
ed.move_plate(0, 2)
ed.undo()
ed.undo()
check("B7 dopo l'ordine si annulla anche il disegno", ordine() == u and foto(ed.doc) == f7)

u = nuovo(3)
ed.move_plate(0, 2)
ed.rename_plate(2, "Coperchio")
ed.undo()
check("B8 rinominato dopo lo spostamento: annullando l'ordine il nome scelto resta", ordine() == u
      and nomi(ed.doc) == ["Coperchio", "Piano 2", "Piano 3"], nomi(ed.doc))
ed.redo()
check("B9 …e anche ripetendo", nomi(ed.doc) == ["Piano 2", "Piano 3", "Coperchio"], nomi(ed.doc))

print("--- C vista d'insieme")


def mouse(wid, tipo, p, tasto=Qt.LeftButton, giu=Qt.LeftButton):
    p = QPointF(p)
    ev = QMouseEvent(tipo, p, QPointF(wid.mapToGlobal(p.toPoint())), Qt.NoButton if tipo == QEvent.MouseMove else tasto,
                     Qt.NoButton if tipo == QEvent.MouseButtonRelease else giu, Qt.NoModifier)
    QApplication.sendEvent(wid, ev)


def trascina(wid, a, b, lascia=True, tasto=Qt.LeftButton):
    mouse(wid, QEvent.MouseButtonPress, a, tasto, tasto)
    for k in range(1, 9):
        mouse(wid, QEvent.MouseMove, QPointF(a) + (QPointF(b) - QPointF(a)) * k / 8, tasto, tasto)
        app.processEvents()
    if lascia:
        mouse(wid, QEvent.MouseButtonRelease, b, tasto, tasto)
    app.processEvents()


def cen(i):
    return ov.plate_rect(i).center()


u = nuovo(5)
ed.set_plate(1)
ov.open()
spin(0.2)
trascina(ov, cen(0), cen(3), lascia=False)
check("C1 mentre si trascina: gli altri si stringono, il progetto non cambia ancora", ov.carry_order() == [1, 2, 3, 0, 4]
      and ordine() == u)
img = ov.grab().toImage()
check("C2 si disegna (piano sotto il mouse, posto tratteggiato)", not img.isNull())
if os.environ.get("FLC_FOTO"):
    img.save(os.path.join(os.environ["FLC_FOTO"], f"trascina_{UI}.png"))
mouse(ov, QEvent.MouseButtonRelease, cen(3))
check("C3 lasciato: ordine nuovo, la vista resta aperta, il piano aperto è lo stesso", ordine() == [u[1], u[2], u[3], u[0], u[4]]
      and ov.isVisible() and ed.doc.plate.uid == u[1])
check("C4 le linguette hanno lo stesso ordine", [bar.tabs.tabData(i) for i in range(5)] == ordine()
      and [bar.tabs.tabText(i) for i in range(5)] == nomi(ed.doc) and bar.tabs.currentIndex() == ed.doc.current)
trascina(ov, cen(4), cen(0))
check("C5 dall'ultimo al primo, anche su un'altra riga", ordine()[0] == u[4])
o = ordine()
QTest.keyClick(ov, Qt.Key_Z, Qt.ControlModifier)
check("C6 Ctrl+Z qui annulla l'ordine", ordine() == [u[1], u[2], u[3], u[0], u[4]] and ov.isVisible())
QTest.keyClick(ov, Qt.Key_Y, Qt.ControlModifier) if ordine() != o else None
ed.redo() if ordine() != o else None
check("C7 e si ripete", ordine() == o)
trascina(ov, cen(1), cen(3), lascia=False)
QTest.keyClick(ov, Qt.Key_Escape)
check("C8 Esc mentre si trascina: tutto come prima, vista ancora aperta", ov._carry is None and ordine() == o and ov.isVisible())
mouse(ov, QEvent.MouseButtonRelease, cen(3))
check("C9 e il rilascio non apre il piano", ov.isVisible() and ordine() == o)
trascina(ov, cen(2), cen(2) + QPointF(12, 5))
check("C10 lasciato sullo stesso posto: niente cambia, niente si apre", ordine() == o and ov.isVisible())
trascina(ov, cen(4), cen(0), lascia=False)
tolto = ed.doc.plates[4]
ed.remove_plate(4)
ov.grab()
mouse(ov, QEvent.MouseButtonRelease, cen(0))
check("C10b piano tolto da fuori mentre lo si trascina: si rinuncia, nessun errore", ov._carry is None and ordine() == o[:4])
ed.doc.plates.append(tolto)
ed.plates_changed.emit()
off = QPointF(ov._off)
vuoto = QPointF(ov.plate_rect(4).right() + 60, ov.plate_rect(4).center().y())
check("C11 (il punto scelto è vuoto)", ov.plate_at(vuoto) is None)
trascina(ov, vuoto, vuoto + QPointF(40, 25))
check("C12 trascinare il vuoto sposta la vista", ov._off == off + QPointF(40, 25) and ordine() == o)
trascina(ov, cen(1), cen(1) + QPointF(-30, 10), tasto=Qt.MiddleButton)
check("C13 con il tasto centrale si sposta la vista anche sopra un piano", ov._off == off + QPointF(10, 35) and ordine() == o)
n0 = len(ed.undo_stack)
mouse(ov, QEvent.MouseButtonPress, cen(2))
mouse(ov, QEvent.MouseMove, cen(2) + QPointF(3, 3))
mouse(ov, QEvent.MouseButtonRelease, cen(2) + QPointF(3, 3))
check("C14 clic, anche con la mano che trema: apre il piano", not ov.isVisible() and ed.doc.plate.uid == o[2] and ordine() == o)
spin(0.6)
u = nuovo(1)
ov.open()
trascina(ov, cen(0), cen(0) + QPointF(50, 20))
check("C15 con un piano solo si sposta la vista", ordine() == u and ov.isVisible())
ov.close_view()

print("--- D linguette")


def cl(i):
    return QPointF(bar.tabs.tabRect(i).center())


u = nuovo(4)
spin(0.2)
trascina(bar.tabs, cl(0), QPointF(bar.tabs.tabRect(2).right() - 2, cl(2).y()))
spin(0.5)
check("D1 linguetta trascinata due posti più in là", ordine() == [u[1], u[2], u[0], u[3]] and ed.doc.plate.uid == u[0], nomi(ed.doc))
check("D2 testi, piano aperto e dati in ordine", [bar.tabs.tabText(i) for i in range(4)] == nomi(ed.doc)
      and bar.tabs.currentIndex() == ed.doc.current)
trascina(bar.tabs, cl(3), QPointF(bar.tabs.tabRect(0).left() + 2, cl(0).y()))
spin(0.5)
check("D3 un piano non aperto: si apre e va al primo posto", ordine() == [u[3], u[1], u[2], u[0]] and ed.doc.plate.uid == u[3],
      nomi(ed.doc))
ed.undo()
check("D4 un solo Annulla per il trascinamento", ordine() == [u[1], u[2], u[0], u[3]])
trascina(bar.tabs, cl(1), cl(1) + QPointF(2, 0))
check("D5 clic su una linguetta: cambia solo il piano aperto", ordine() == [u[1], u[2], u[0], u[3]] and ed.doc.plate.uid == u[2])


def voce(i, testo):
    m = bar.tab_menu(i, QPoint(0, 0))
    a = next((x for x in m.actions() if x.text() == testo), None)
    if a is None:
        m.close()
        return None
    acceso = a.isEnabled()
    if acceso:
        a.trigger()
    m.close()
    return acceso


o = ordine()
check("D6 tasto destro: sul primo «prima» è spento, sull'ultimo «dopo»", voce(0, "Sposta il piano prima") is False
      and voce(3, "Sposta il piano dopo") is False and ordine() == o)
check("D7 «Sposta il piano dopo» e poi «prima»", voce(1, "Sposta il piano dopo") and ordine() == [o[0], o[2], o[1], o[3]]
      and voce(2, "Sposta il piano prima") and ordine() == o)
nuovo(1)
check("D8 con un piano solo le due voci non ci sono", voce(0, "Sposta il piano prima") is None)

print("--- E piano in incisione")
u = nuovo(3)
c = w.ctl
c.connect_port(SIM_PORT)
until(lambda: c.connected)
c.home()
until(lambda: c.homed, 20)
spin(0.5)
c.sim.speedup = 2
w.start_job()
check("E1 lavoro partito", until(lambda: c.job_active, 10))
righe = list(c.job_lines)
ed.move_plate(0, 2)
bar.refresh()
check("E2 il ▶ segue il piano, il lavoro continua con le stesse righe", bar._job_index() == 2 and c.job_active
      and "▶" in bar.tabs.tabText(2) and "▶" not in bar.tabs.tabText(0) and list(c.job_lines) == righe)
ed.set_plate(0)
ov.open()
trascina(ov, cen(2), cen(1))
check("E3 anche dalla vista d'insieme", bar._job_index() == 1 and c.job_active and ordine() == [u[1], u[0], u[2]])
ov.close_view()
c.sim.speedup = 60
check("E4 e finisce regolarmente", until(lambda: not c.job_active, 60))

print("--- X guasti voluti")


def rotto(sost):
    d = documento(4)
    d.current = 1
    uids, cur = [p.uid for p in d.plates], d.plate.uid
    sost(d)
    return sorted(p.uid for p in d.plates) == sorted(uids) and d.plate.uid == cur and len(d.plates) == 4


def senza_current(d):
    d.plates.insert(3, d.plates.pop(1))


def doppio(d):
    d.plates.insert(3, d.plates[1])


check("X0 lo spostamento vero passa il controllo", rotto(lambda d: d.move_plate(1, 3)))
check("X1 piano aperto non aggiornato: scoperto", not rotto(senza_current))
check("X2 piano doppio: scoperto", not rotto(doppio))
u = nuovo(3)
vero = bar._dropped
bar.tabs.dropped.disconnect()
trascina(bar.tabs, cl(0), QPointF(bar.tabs.tabRect(2).right() - 2, cl(2).y()))
spin(0.4)
check("X3 linguetta mossa ma progetto no: scoperto", [bar.tabs.tabData(i) for i in range(3)] != ordine())

ed.dirty = False
c.disconnect_port()
spin(0.2)
print(f"{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
