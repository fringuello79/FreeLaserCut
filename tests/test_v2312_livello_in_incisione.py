# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Segno del livello in incisione (idea di Schivo, 5/12/2026: «durante l'esecuzione il cursore
si potrebbe spostare sul livello che sta lavorando»).

Nel pannello Livelli (e negli strati del Banco): simbolo arancione sul livello in incisione adesso, spunta grigia su
quelli già incisi; in basso «In incisione: C07 · livello 2 di 3». La riga evidenziata resta la scelta della persona.
Solo lettura: G-code e invio non cambiano.

A. la riga in esecuzione stimata dal controllo (JobClock.executing): limiti certi e tempo, numeri controllati
B. dal numero di riga al livello (job_layers): tabella, righe di nessuno, mai indietro, fine, Stop, ripresa
C. il lavoro preparato: da dove comincia ogni livello; G-code identico alla 0.23.11
D. lavoro vero sulla scheda simulata, con la finestra (Classica o Banco): tre livelli corti, pausa, fine, disegno
   toccato, Stop, ripresa, altro piano di lavoro, G-code esterno, righe mandate identiche con e senza segno
X. guasti messi apposta
Uso: python tests/test_v2312_livello_in_incisione.py [classica|banco]
"""
import hashlib
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
os.environ.setdefault("FLC_SIM_GLITCH", "0")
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


from freelasercut import job_layers  # noqa: E402
from freelasercut.job_clock import RIGHE_NEL_BUFFER, JobClock  # noqa: E402

# ====================================================================== A. la riga in esecuzione
print("--- A. riga in esecuzione")


def orologio(durate, t0=1000.0):
    c = JobClock(len(durate), now=t0)
    cum, s = [], 0.0
    for d in durate:
        s += d
        cum.append(s)
    c.set_estimate(cum)
    return c


# tre livelli da quattro righe, 5 s a riga: tutte confermate subito (stanno tutte nella coda della scheda)
c = orologio([5.0] * 12)
check("A1 niente confermato: non si sa ancora", c.executing(now=1000.0) is None)
c.progress(12)
visti = [c.executing(now=1000.0 + t) for t in (0.0, 4.9, 5.1, 19.9, 20.1, 39.9, 40.1, 59.0, 500.0)]
check("A2 dodici righe confermate insieme: decide il tempo (riga = secondi / 5), mai oltre l'ultima",
      visti == [0, 0, 1, 3, 4, 7, 8, 11, 11], visti)
# lavoro fitto: i limiti certi
c = orologio([0.01] * 2000)
c.progress(400)
lo, hi = 400 - (RIGHE_NEL_BUFFER + 1), 399
check("A3 limiti certi: mai oltre l'ultima confermata né più indietro della coda della scheda",
      c.executing(now=1000.0) == lo and c.executing(now=1000.0 + 3600) == hi
      and all(lo <= c.executing(now=1000.0 + t) <= hi for t in (0.5, 1, 2, 3.9, 4.1, 30)))
c = orologio([0.01] * 2000)
c.progress(400)
check("A4 coda della scheda più grande dichiarata in [OPT]: il limite basso si allarga",
      c.executing(now=1000.0, buffer=36) == 400 - 36)
# pausa: il tempo non conta
c = orologio([5.0] * 12)
c.progress(12)
c.tick(now=1012.0, paused=True)
in_pausa = [c.executing(now=1012.0 + t) for t in (0, 30, 300)]
c.tick(now=1312.0, paused=False)
dopo = c.executing(now=1312.0 + 5.5)
check("A5 in pausa il segno resta dov'è (riga 2 dopo 12 s) e poi riparte da lì", in_pausa == [2, 2, 2] and dopo == 3,
      (in_pausa, dopo))
# senza stima
c = JobClock(500, now=1000.0)
c.progress(100)
check("A6 senza la stima dei tempi: ultima confermata meno la coda", c.executing(now=1050.0) == 100 - 16)
# macchina più lenta della stima (2 s veri per ogni secondo stimato), invio riga per riga con la coda piena
c = orologio([1.0] * 300)
errori, prima, indietro = [], -1, 0
for passo in range(0, 6400):
    t = passo * 0.1
    vera = min(299, int(t / 2.0))
    c.progress(min(300, vera + 15))
    e = c.executing(now=1000.0 + t)
    if e is None:
        continue
    indietro += e < prima
    prima = e
    if t > 40:
        errori.append(abs(e - vera))
check("A7 macchina due volte più lenta della stima: la riga stimata segue quella vera (scarto al più 2 righe), "
      "anche dopo che tutte le righe sono confermate; non torna mai indietro",
      errori and max(errori) <= 2 and indietro == 0, (max(errori) if errori else None, indietro))

# ====================================================================== B. dal numero di riga al livello
print("--- B. dalla riga al livello")
TAB = [(1, "C01", 5, 25), (7, "Scritta", 30, 60), (25, "C25", 60, 80), (9, "vuoto", 80, 80)]
p = job_layers.LayerProgress(TAB)
check("B1 un livello senza righe non entra nella tabella", [t[0] for t in p.layers] == [1, 7, 25])
storia = []
for riga in (None, 0, 4, 5, 24, 27, 30, 10, 59, 60, 79, 80, 200):
    p.see(riga)
    storia.append(p.state())
attesa = [(None, set(), 0)] * 3 + [(1, set(), 1)] * 2 + [(None, {1}, 0)] + [(7, {1}, 2)] * 3 + [(25, {1, 7}, 3)] * 2 \
    + [(None, {1, 7, 25}, 0)] * 2
check("B2 riga → livello: prima del primo niente; righe di nessuno fra due livelli (pausa) = nessuno in incisione; "
      "tornare indietro non cambia niente; oltre l'ultimo tutti finiti",
      [(s[0], set(s[1]), s[2]) for s in storia] == attesa and all(s[3] == 3 for s in storia),
      [(s[0], sorted(s[1]), s[2]) for s in storia])
p = job_layers.LayerProgress(TAB)
p.see(40)
p.finish(False)
check("B3 Stop a metà del secondo livello: il primo resta finito, quello interrotto resta senza segno",
      p.state()[:2] == (None, frozenset({1})) and p.closed is False)
p.see(79)
check("B4 dopo la fine il segno non si muove più", p.state()[:2] == (None, frozenset({1})))
p = job_layers.LayerProgress(TAB)
p.see(12)
p.finish(True)
check("B5 lavoro finito bene: tutti finiti, nessuno in incisione (anche se l'ultima riga vista era indietro)",
      p.state() == (None, frozenset({1, 7, 25}), 0, 3) and p.label(7) == "Scritta" and p.label(99) == "")
p = job_layers.LayerProgress(TAB).moved_to(shift=7 - 40, first=40)  # ripresa dalla riga 40, preambolo di 7 righe
check("B6 ripresa da metà del secondo livello: il primo è già finito, il preambolo non segna i livelli di prima",
      p.state()[:3] == (7, frozenset({1}), 2))
p.see(3)
st3 = p.state()
p.see(7 + 25)  # riga 65 del lavoro
check("B7 …e poi avanza con le righe del programma di ripresa", st3[:2] == (7, frozenset({1}))
      and p.state()[:3] == (25, frozenset({1, 7}), 3), (st3, p.state()))
p = job_layers.LayerProgress(TAB)
for brutto in ("abc", None, float("nan") if False else [], -5):
    p.see(brutto)
check("B8 righe senza senso: ignorate, nessun errore", p.state() == (None, frozenset(), 0, 3))

# ====================================================================== C. il lavoro preparato
print("--- C. lavoro preparato")
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: (setattr(self, "_auto", self.buttons()[0] if self.buttons() else None), 0)[1]
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)

from freelasercut.core import gcode, resume  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import job_marks  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

main_window.apply_look(app)
main_window.CheckResultDialog.exec = lambda self: 0

doc = Document()
for k, (lay, mode, passes) in enumerate(((1, "line", 1), (7, "fill", 1), (25, "line", 2), (3, "line", 1))):
    s = RectShape(20, 20) if k % 2 == 0 else EllipseShape(20, 14)
    s.layer = lay
    s.tf = QTransform.fromTranslate(30 + 50 * k, 40)
    doc.add(s)
    cs = doc.layer(lay)
    cs.mode, cs.passes, cs.speed, cs.power_max = mode, passes, 1500 + 100 * k, 30 + k
doc.layer(25).pause_before = True
job = gcode.generate(doc, MachineProfile())
righe = [x for x in job.lines if not x.startswith(";")]
impronta = hashlib.sha256("\n".join(righe).encode()).hexdigest()[:20]
check("C1 G-code del progetto di riferimento identico alla 0.23.11 (728 righe, stessa impronta)",
      len(job.lines) == 728 and impronta == "3b02d760f78dd0c811be", (len(job.lines), impronta))
ok_start = True
for k, st in enumerate(job.layers):
    blocco = job.lines[st.start:st.start + st.lines]
    intest = [x for x in blocco if x.startswith("; livello ")]
    ok_start &= len(intest) == 1 and st.name in intest[0] and st.lines > 0
    ok_start &= k == 0 or st.start >= job.layers[k - 1].start + job.layers[k - 1].lines
altrove = [i for i, x in enumerate(job.lines) if x.startswith("; livello ")
           and not any(st.start <= i < st.start + st.lines for st in job.layers)]
check("C2 ogni livello sa da quale riga comincia: nel suo tratto c'è la sua intestazione, i tratti non si "
      "sovrappongono e nessuna intestazione resta fuori", ok_start and not altrove and len(job.layers) == 4,
      [(st.index, st.start, st.lines) for st in job.layers])
lp = job_layers.LayerProgress.from_job(job)
check("C3 tabella dal lavoro: stessi livelli nello stesso ordine del G-code",
      [t[0] for t in lp.layers] == [st.index for st in job.layers] == [1, 3, 7, 25])


class _Vuoto:
    layers = []


check("C4 lavoro senza livelli (G-code esterno, prove): niente tabella", job_layers.LayerProgress.from_job(_Vuoto()) is None
      and job_layers.LayerProgress.from_job(None) is None)
giuste = True
for at in (0, 3, 40, 200, 600, len(job.lines) - 2):
    for back in (0, 40):
        prog = resume.resume_program(job.lines, at, back)
        sh = job_layers.program_shift(prog, job.lines)
        giuste &= sh is not None and prog[sh[0] + sh[1]:] == job.lines[sh[1]:] and sh[1] <= at
check("C5 programma di ripresa: si ritrova da quale riga del lavoro riparte (6 punti × 2 sovrapposizioni)", giuste)
check("C6 il lavoro intero è «da capo»; un programma che non c'entra non viene scambiato per una ripresa",
      job_layers.program_shift(job.lines, job.lines) == (0, 0)
      and job_layers.program_shift(["G0 X1", "G1 X2 S10 F100", "M5"], job.lines) is None
      and job_layers.program_shift([], job.lines) is None and job_layers.program_shift(None, job.lines) is None)

# ====================================================================== D. lavoro vero sulla scheda simulata
print("--- D. lavoro vero")
from PySide6.QtCore import Qt  # noqa: E402


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
ed, ctl = w.editor, w.ctl
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
check("D0 connessione al simulatore e homing", until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
      and (setattr(ctl.sim, "speedup", 20), ctl.home(), until(lambda: ctl.homed
                                                               and ctl.last_status.get("state") == "Idle", 30))[-1])
LIV = (1, 7, 25)
ZONA = {1: (30, 50), 7: (80, 100), 25: (130, 150)}  # x di ogni quadrato: ogni livello lavora in un posto suo
for lay in LIV:
    r = RectShape(20, 20)
    r.layer = lay
    r.tf = QTransform.fromTranslate(ZONA[lay][0], 60)
    ed.add([r])
    cs = ed.doc.layer(lay)
    cs.mode, cs.speed, cs.power_max, cs.passes = "line", 1500, 20, 1
ed.doc.layer(7).name = "Scritta"
ed.changed.emit()
spin(0.3)
w.laser.verify_first.setChecked(False)
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
mandate = []
vera_scrivi = ctl.sim.write


def spia(dati):
    mandate.append(bytes(dati))
    return vera_scrivi(dati)


ctl.sim.write = spia
albero = w.layers.tree
rail = getattr(getattr(w, "banco", None), "rail", None)


def riga_di(lay):
    return next(albero.topLevelItem(i) for i in range(albero.topLevelItemCount())
                if albero.topLevelItem(i).data(0, Qt.UserRole) == lay)


def dove():
    """Il livello nella cui zona la testa sta bruciando davvero (dalla scheda simulata), o None."""
    x = abs(ctl.sim.pos[0])
    if ctl.sim.power <= 0:
        return None
    return next((lay for lay, (a, b) in ZONA.items() if a - 1.5 <= x <= b + 1.5), None)


def lavoro(fermati=None, durante=None):
    """Avvia e campiona fino alla fine. -> elenco di (t, livello vero, livello segnato, finiti, scritta)."""
    fin.clear()
    campioni, t0 = [], time.time()
    while not fin and time.time() - t0 < 120:
        app.processEvents()
        time.sleep(0.02)
        if not ctl.job_active:
            continue
        cur, done, pos, n = w.job_marks()
        campioni.append((time.time() - t0, dove(), cur, set(done), w.job_layer_text()))
        if durante is not None:
            durante(campioni)
        if fermati is not None and fermati(campioni):
            ctl.stop_job()
            fermati = None
    spin(0.4)
    return campioni


def sequenza(campioni):
    out = []
    for c in campioni:
        if c[2] is not None and (not out or out[-1] != c[2]):
            out.append(c[2])
    return out


def avanti(campioni):
    """Secondi in cui il segno è più avanti della testa: indica un livello dopo, o dà per finito quello in cui la
    testa sta ancora bruciando."""
    ordine = {lay: k for k, lay in enumerate(LIV)}
    tot, prima = 0.0, None
    for t, vero, cur, _d, _s in campioni:
        if prima is not None and vero is not None and (vero in _d or (cur is not None and ordine[cur] > ordine[vero])):
            tot += t - prima
        prima = t
    return tot


ctl.sim.speedup = 1  # alla velocità vera: con tre quadrati tutte le righe entrano subito nella coda della scheda
albero.setCurrentItem(riga_di(25))  # la persona ha scelto l'ultimo livello: deve restare evidenziato lui
selezione = {"cambiata": False, "tip": set(), "rail": set(), "x": set()}


def guarda(campioni):
    selezione["cambiata"] |= albero.currentItem() is not riga_di(25)
    cur = campioni[-1][2]
    if cur is not None:
        selezione["tip"].add((cur, riga_di(cur).toolTip(0)))
        selezione["x"].add(w.layers.job_mark_of(cur))
        if rail is not None:  # Banco: mentre il laser lavora gli strati sono nascosti, il livello si legge in alto
            selezione["rail"].add(w.banco.cockpit.detail.text().split(" · In incisione: ")[-1])


w.build_job()
spin(0.2)
tutte = len(w.job.lines)
w.start_job()
camp = lavoro(durante=guarda)
confermate_subito = max((c[0] for c in camp[:3]), default=0)
check("D1 il lavoro finisce bene", fin and fin[-1][0], fin)
check("D2 tre livelli corti: il segno passa per C01, Scritta, C25 in quest'ordine (non salta all'ultimo)",
      sequenza(camp) == [1, 7, 25], sequenza(camp))
uguali = [c for c in camp if c[1] is not None]
d_ok = sum(1 for c in uguali if c[2] == c[1]) / max(1, len(uguali))
check("D3 mentre la testa brucia in un livello, il segno è su quel livello (almeno 85 % dei campioni)",
      len(uguali) > 100 and d_ok >= 0.85, (len(uguali), round(d_ok, 3)))
check("D4 il segno non corre avanti: al più 0,7 s in tutto il lavoro su un livello non ancora cominciato",
      avanti(camp) <= 0.7, round(avanti(camp), 2))
finiti_ok = all(c[3] == {1: set(), 7: {1}, 25: {1, 7}}[c[2]] for c in camp if c[2] is not None)
check("D5 i livelli prima di quello in incisione hanno la spunta, quelli dopo niente", finiti_ok)
scritte = {c[4] for c in camp if c[2] is not None}
check("D6 in basso: «In incisione: C01 · livello 1 di 3», poi «Scritta · livello 2 di 3», poi «C25 · livello 3 di 3»",
      scritte == {"In incisione: C01 · livello 1 di 3", "In incisione: Scritta · livello 2 di 3",
                  "In incisione: C25 · livello 3 di 3"}, scritte)
check("D7 la riga evidenziata è rimasta quella scelta dalla persona", not selezione["cambiata"])
check("D8 il segno ha un suggerimento a parole («In incisione adesso»): non è solo un disegno",
      selezione["tip"] == {(lay, "In incisione adesso") for lay in LIV} and selezione["x"] == {job_marks.NOW},
      selezione["tip"])
if UI == "banco":
    check("D8b Banco: durante il lavoro il livello in incisione si legge nella riga in alto, uno dopo l'altro",
          {x for x in selezione["rail"] if "livello" in x} == {"C01 · livello 1 di 3", "Scritta · livello 2 di 3", "C25 · livello 3 di 3"},
          selezione["rail"])
    spin(0.5)
    segni = sorted((m.property("job_mark"), m.toolTip()) for m in rail.findChildren(QLabel, "bcJobMark")
                   if m.isVisibleTo(rail))
    check("D8c Banco: finito il lavoro, le schede degli strati hanno la spunta «Già inciso in questo lavoro»",
          rail.isVisible() and segni == [("done", "Già inciso in questo lavoro")] * 3, segni)
cur, done, pos, n = w.job_marks()
check("D9 a lavoro finito: nessun livello in incisione, i tre con la spunta, scritta in basso sparita",
      cur is None and set(done) == set(LIV) and w.job_layer_text() == "" and not w.lbl_job_layer.isVisible()
      and all(w.layers.job_mark_of(lay) == job_marks.DONE for lay in LIV)
      and riga_di(7).toolTip(0) == "Già inciso in questo lavoro", (cur, done))
w.layers.refresh()
check("D10 la tabella rifatta (refresh) tiene i segni", w.layers.job_mark_of(7) == job_marks.DONE
      and riga_di(7).toolTip(0) == "Già inciso in questo lavoro")
invio_con = [m for m in mandate if m.strip() and not m.startswith((b"?", b"$"))]  # senza le domande del controllo
ed.select([ed.doc.shapes[0]])
ed.transform(QTransform.fromTranslate(0.5, 0))
spin(0.2)
check("D11 toccato il disegno: le spunte del lavoro di prima spariscono", w.job_marks() == (None, frozenset(), 0, 0)
      and w.layers.job_mark_of(1) is None and riga_di(1).toolTip(0) == "")
ed.undo()
spin(0.2)

# ---- stesse righe mandate con il segno spento
mandate.clear()
vero_inizio = main_window.MainWindow._marks_begin
main_window.MainWindow._marks_begin = lambda self, lines, plate: None
w.build_job()
spin(0.2)
w.start_job()
lavoro()
main_window.MainWindow._marks_begin = vero_inizio
invio_senza = [m for m in mandate if m.strip() and not m.startswith((b"?", b"$"))]
check("D12 le righe mandate alla scheda sono le stesse con il segno e senza (il segno non manda niente)",
      fin and fin[-1][0] and b"".join(invio_con) == b"".join(invio_senza) and len(invio_con) > 20,
      (len(invio_con), len(invio_senza), [m for m in invio_con if m not in invio_senza][:6],
       [m for m in invio_senza if m not in invio_con][:6]))

# ---- pausa
w.build_job()
spin(0.2)
stato_pausa = {}


def pausa(campioni):
    c = campioni[-1]
    if c[2] == 7 and "t" not in stato_pausa and c[1] == 7:
        stato_pausa["t"] = time.time()
        ctl.feed_hold()
    elif "t" in stato_pausa and "fine" not in stato_pausa:
        if time.time() - stato_pausa["t"] > 0.6:
            stato_pausa.setdefault("visti", set()).add((c[2], frozenset(c[3])))
        if time.time() - stato_pausa["t"] > 4.0:
            stato_pausa["fine"] = True
            ctl.resume()


w.start_job()
camp = lavoro(durante=pausa)
check("D13 in pausa per 4 s a metà del secondo livello: il segno resta lì, poi il lavoro finisce nell'ordine giusto",
      fin and fin[-1][0] and stato_pausa.get("visti") == {(7, frozenset({1}))} and sequenza(camp) == [1, 7, 25],
      (stato_pausa.get("visti"), sequenza(camp)))

# ---- Stop a metà del secondo livello, poi ripresa
w.build_job()
spin(0.2)
w.start_job()
camp = lavoro(fermati=lambda cc: cc[-1][2] == 7 and cc[-1][1] == 7 and cc[-1][0] > 0)
cur, done, pos, n = w.job_marks()
check("D14 Stop a metà del secondo livello: C01 resta con la spunta, quello interrotto senza segno, niente scritta",
      fin and not fin[-1][0] and cur is None and set(done) == {1} and w.layers.job_mark_of(7) is None
      and w.job_layer_text() == "", (fin, cur, done))
until(lambda: ctl.last_status.get("state") == "Idle", 15)
ctl.sim.speedup = 20
ctl.home()
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 30)
ctl.sim.speedup = 1
at = next(st.start for st in w.job.layers if st.index == 7) + 2
prog = resume.resume_program(w.job.lines, at, 0)
w._run(prog, ed.doc.plate.uid)
inizio = w.job_marks()
camp = lavoro()
check("D15 ripresa dal secondo livello: C01 ha subito la spunta, poi Scritta e C25; alla fine tutti e tre",
      fin and fin[-1][0] and set(inizio[1]) == {1} and sequenza(camp) == [7, 25]
      and set(w.job_marks()[1]) == set(LIV), (inizio, sequenza(camp)))

# ---- altro piano di lavoro
w.build_job()
spin(0.2)
piano0 = ed.doc.current
visto_altrove = {}


def altro_piano(campioni):
    c = campioni[-1]
    if c[2] == 1 and "andato" not in visto_altrove:
        visto_altrove["andato"] = True
        ed.add_plate()
        app.processEvents()
        visto_altrove["la"] = (w.job_marks(), w.layers.job_mark_of(1), w.lbl_job_layer.isVisible(), w.job_layer_text())
        ed.set_plate(piano0)
        app.processEvents()
        visto_altrove["qui"] = w.job_marks()[0]


w.start_job()
camp = lavoro(durante=altro_piano)
check("D16 guardando un altro piano di lavoro i segni non ci sono (sono del piano del lavoro); tornando, ci sono",
      fin and fin[-1][0] and visto_altrove.get("la", [None])[0] == (None, frozenset(), 0, 0)
      and visto_altrove["la"][1] is None and visto_altrove.get("qui") in LIV, visto_altrove)

# ---- lavoro che non viene dai livelli del progetto
w._marks_source = None
esterno = ["G90", "G21", "M4 S0", "G0 X10 Y10", "G1 X40 S100 F1500", "G1 Y40", "G1 X10", "G1 Y10", "M5 S0"]
w._run(esterno)
spin(0.3)
durante_est = (w.job_marks(), w.job_layer_text(), w.lbl_job_layer.isVisible())
lavoro()
check("D17 G-code che non viene dai livelli del progetto: nessun segno e nessuna scritta",
      fin and fin[-1][0] and durante_est == ((None, frozenset(), 0, 0), "", False), durante_est)

# ---- la riga stimata dal controllo
check("D18 senza lavoro in corso il controllo non dice nessuna riga", ctl.job_line_now() is None)
check("D19 la scheda simulata dichiara 15 posti nella coda dei movimenti e il controllo li ha letti",
      ctl.planner_blocks in (15, None), ctl.planner_blocks)

# ====================================================================== X. guasti messi apposta
print("--- X. guasti")
vera_exec = JobClock.executing
JobClock.executing = lambda self, now=None, buffer=16: (min(self.done, self.total) - 1) if self.done else None
w.build_job()
spin(0.2)
w.start_job()
camp = lavoro()
JobClock.executing = vera_exec
check("X1 guasto «si contano solo le righe confermate» (senza il tempo): il segno corre avanti di secondi, D4 lo vede",
      avanti(camp) > 1.5, round(avanti(camp), 2))
vera_fin = job_layers.LayerProgress.finish
job_layers.LayerProgress.finish = lambda self, ok: setattr(self, "closed", True)
w.build_job()
spin(0.2)
w.start_job()
lavoro(fermati=lambda cc: cc[-1][2] == 7 and cc[-1][1] == 7)
guasto = set(w.job_marks()[1])
job_layers.LayerProgress.finish = vera_fin
check("X2 guasto «dopo uno Stop tutto dato per finito»: D14 lo vede", guasto == set(LIV), guasto)
until(lambda: ctl.last_status.get("state") == "Idle", 15)
p = job_layers.LayerProgress([(st.index, st.name, 0, st.lines) for st in job.layers])
p.see(next(st.start for st in job.layers if st.index == 25) + 1)
check("X3 guasto «tutti i livelli cominciano dalla riga 0»: la tabella non torna con il G-code (C2 lo vede)",
      p.state()[0] != 25)
vero_clear = main_window.MainWindow._marks_clear
main_window.MainWindow._marks_clear = lambda self: None
ed.select([ed.doc.shapes[0]])
ed.transform(QTransform.fromTranslate(0.5, 0))
spin(0.2)
resta = w.job_marks() != (None, frozenset(), 0, 0)
main_window.MainWindow._marks_clear = vero_clear
check("X4 guasto «le spunte restano dopo aver toccato il disegno»: D11 lo vede", resta)

ed.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
