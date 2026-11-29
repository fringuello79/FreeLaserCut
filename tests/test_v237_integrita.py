# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.7: verifica di integrità (Ale, 29/11/2026). Otto difetti trovati con prove a caso e riletture mirate
delle parti che comandano il laser, ognuno riprodotto prima di correggerlo.

(A) «Il lavoro esce dall'area di lavoro» blocca l'avvio in ogni lingua. Prima il blocco cercava le parole italiane
    dentro l'avviso, che è tradotto: in inglese (la lingua di partenza), tedesco, spagnolo, francese e portoghese
    restava un avviso e, con i limiti software della scheda spenti, il lavoro partiva.
(B) I numeri dei livelli hanno limiti in un punto solo (CutSettings.clean). Un progetto con intervallo 0 o negativo
    bloccava il programma o ripassava 2000 volte lo stesso contorno; velocità 0 dava «F0»; passate non intere davano
    errore. Vale per i progetti aperti, per quelli importati e per il collegamento con l'assistente.
(C) Salvare non può più rovinare il progetto che c'è sul disco: prima un errore a metà lasciava un file vuoto o senza
    foto.
(D) Un allarme a metà lavoro chiude il lavoro: prima restava «in corso» e Sblocca e Homing non arrivavano alla scheda.
(E) Dopo Stop non parte più nessuna riga del lavoro già tolta dalla coda.
(F) Ripresa e «Parti da qui»: lo stato si rimette com'era (niente «G1» forzato): uno spostamento veloce non diventa un
    tratto inciso, e ripartendo dalle prime righe non esce «G1 S0» senza velocità (error:22).
(G) Un disegno enormemente più grande del piano viene rifiutato subito, e il calcolo delle righe di un riempimento
    grande si può annullare.
(H) Il nome di un livello o del progetto con un «a capo» non spezza più il commento nel G-code salvato.
(I) I valori validi non cambiano: un progetto normale dà lo stesso G-code di prima, riga per riga.
(J) Guasti messi apposta: tolta la correzione, la prova se ne accorge.
Uso: python tests/test_v237_integrita.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import threading
import time
import types
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PIL import Image  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from freelasercut import i18n  # noqa: E402

app = QApplication.instance() or QApplication([])
SAID = []
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: (SAID.append(a[2] if len(a) > 2 else ""), QMessageBox.Ok)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: (SAID.append(a[2] if len(a) > 2 else ""), QMessageBox.Ok)[1])
from freelasercut import grbl, safe_write  # noqa: E402
from freelasercut.core import gcode, resume  # noqa: E402
from freelasercut.core.document import CutSettings, Document, ImageShape, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController, _clean_lines  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.remote import RemoteError  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def rect_doc(layer_values=None, at=(50.0, 50.0), size=(20.0, 10.0)):
    doc = Document()
    r = RectShape(*size)
    r.tf = QTransform.fromTranslate(*at)
    doc.add(r)
    for k, v in (layer_values or {}).items():
        setattr(doc.layer(1), k, v)
    return doc


def code_lines(job):
    return [l for l in job.lines if not l.startswith(";")]


def within(seconds, fn):
    """Il risultato di fn(), oppure "FERMO" se non finisce in tempo (il calcolo gira in un altro filo)."""
    box = {}

    def run():
        try:
            box["r"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["r"] = exc
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    return box.get("r", "FERMO")


# ============================================================ (A) fuori area: blocco in ogni lingua
print("(A) fuori dall'area di lavoro, in ogni lingua")
win = MainWindow()
spin(0.3)
win.ctl.connect_port(SIM_PORT)
spin(2.5)
win.ctl.soft_limits = lambda: None  # scheda con i limiti software spenti ($20=0): nessun altro blocco aiuta
out = RectShape(100, 100)
out.tf = QTransform.fromTranslate(win.profile.bed_x - 30, 50)  # 70 mm oltre il bordo destro
win.editor.doc.add(out)
for lang in ("it", "en", "de", "es", "fr", "pt"):
    i18n.set_language(lang)
    job = win.build_job(show=False)
    block, warn = win.preflight(job)
    check(f"{lang}: il lavoro fuori area non si avvia", bool(job.out_of_area) and job.out_of_area in block
          and job.out_of_area not in warn, f"bloccanti {block}, avvisi {warn}")
i18n.set_language("en")
job = win.build_job(show=False)
SAID.clear()
check("en: «Parti da qui» su un lavoro fuori area non parte", win.start_from_line(job, 8) is None
      and not win.ctl.job_active and SAID and SAID[-1] == job.out_of_area, str(SAID[-1:]))
win.editor.doc.remove([out])
ok_rect = RectShape(20, 10)
ok_rect.tf = QTransform.fromTranslate(60, 60)
win.editor.doc.add(ok_rect)
job = win.build_job(show=False)
block, warn = win.preflight(job)
check("en: un lavoro dentro il piano non è bloccato", not job.out_of_area and not block, str(block))
i18n.set_language("it")
from freelasercut.core import material_test, scan_test  # noqa: E402

for name, mod in (("test materiale", material_test), ("prova della scansione", scan_test)):
    src = open(mod.__file__, encoding="utf-8").read()
    check(f"{name}: fuori area segnato sul lavoro", "job.out_of_area = job.warnings[-1]" in src)

# ============================================================ (B) numeri dei livelli dentro i limiti
print("(B) numeri dei livelli")
prof = MachineProfile()
same = CutSettings(index=1, speed=3000, power_max=55.5, power_min=3, passes=7, kerf=-0.12, tab_size=0.3, tab_count=6,
                   interval=0.01, angle=-135, overscan=30, dpi=1000, dot_correction=0.02, halftone_cell=0.2)
before = same.to_dict()
check("i valori che il pannello accetta non cambiano", same.cleaned().to_dict() == before and same.clean().to_dict() == before)
whole = CutSettings(speed=1500, power_max=30, interval=1, angle=0, overscan=2, dpi=254).clean()
check("…nemmeno nel tipo (un numero intero resta intero: il progetto riaperto si risalva identico)",
      all(type(getattr(whole, k)) is int for k in ("speed", "power_max", "interval", "angle", "overscan", "dpi")))
with zipfile.ZipFile(os.path.join(_T, "tipi.flcut"), "w") as z0:
    lay = CutSettings(index=1).to_dict()
    lay.update(speed=1500, power_max=30, passes=2)
    z0.writestr("project.json", json.dumps({"format": "freelasercut", "version": 1, "name": "tipi", "shapes": [],
                                            "layers": {"1": lay}, "variables": {}}))
d0 = Document.load(os.path.join(_T, "tipi.flcut"))
check("progetto riaperto: i livelli tornano nel file identici", d0.layer(1).to_dict() == lay, str(d0.layer(1).to_dict()))
nan = float("nan")
c = CutSettings(speed=0, interval=0, passes=2.9, power_max=500, power_min=-3, overscan=-5, dpi=nan, kerf="x",
                tab_count=7.0, angle=float("inf")).clean()
check("velocità 0 → valore di partenza (non 1 mm/min)", c.speed == 1500.0, c.speed)
check("intervallo 0 → valore di partenza (non il più fitto)", c.interval == 0.1, c.interval)
check("passate 2,9 → 2 (intero)", c.passes == 2 and isinstance(c.passes, int), c.passes)
check("potenza 500 % → 100, minima −3 → 0", c.power_max == 100.0 and c.power_min == 0.0)
check("overscan negativo → 0, «non numero» → partenza, testo → partenza, 7.0 passate-ponticelli → 7",
      c.overscan == 0.0 and c.dpi == 254.0 and c.kerf == 0.0 and c.tab_count == 7 and type(c.tab_count) is int
      and c.angle == 36000.0)
check("passate oltre il massimo → 1", CutSettings(passes=10 ** 8).clean().passes == 1)
check("intervallo negativo → partenza", CutSettings(interval=-0.5).clean().interval == 0.1)
check("from_dict passa dai limiti", CutSettings.from_dict({"index": 2, "interval": 0, "speed": nan}).interval == 0.1
      and CutSettings.from_dict({"index": 2, "speed": nan}).speed == 1500.0)
CASES = [("riempimento, intervallo 0", {"mode": "fill", "interval": 0}),
         ("riempimento, intervallo negativo", {"mode": "fill", "interval": -0.1}),
         ("riempimento offset, intervallo 0", {"mode": "offset_fill", "interval": 0}),
         ("riempimento offset, intervallo negativo", {"mode": "offset_fill", "interval": -0.5}),
         ("velocità 0", {"speed": 0}), ("velocità «non numero»", {"speed": nan}), ("potenza 500 %", {"power_max": 500}),
         ("passate 2,5", {"passes": 2.5}), ("passate scritte come testo", {"passes": "3"}),
         ("cento milioni di passate", {"passes": 10 ** 8})]
ref_fill = len(code_lines(gcode.generate(rect_doc({"mode": "fill"}), prof)))
for name, values in CASES:
    doc = rect_doc(values)
    snap = json.dumps(doc.layer(1).to_dict(), default=str)
    got = within(20, lambda d=doc: gcode.generate(d, prof))
    if not isinstance(got, gcode.GcodeJob):
        check(f"{name}: il lavoro si prepara", False, repr(got))
        continue
    g = code_lines(got)
    s_max = max([float(w[1:]) for l in g for w in l.split() if w[0] == "S"] + [0.0])
    f_bad = [l for l in g for w in l.split() if w[0] == "F" and not float(w[1:]) > 0]
    check(f"{name}: lavoro normale (righe {len(g)}, S max {s_max:g})",
          len(g) <= max(ref_fill, 300) + 10 and s_max <= prof.s_max and not f_bad
          and not any(t in l.lower() for l in g for t in ("nan", "inf")), str(f_bad[:1]))
    check(f"{name}: il progetto non viene toccato", json.dumps(doc.layer(1).to_dict(), default=str) == snap)
# dal file: quello che arriva da un progetto scaricato
path = os.path.join(_T, "base.flcut")
rect_doc().save(path)
with zipfile.ZipFile(path) as z:
    meta = json.loads(z.read("project.json"))
meta["layers"]["1"].update({"mode": "offset_fill", "interval": 0, "speed": 0, "passes": 2.5})
bad_path = os.path.join(_T, "scaricato.flcut")
with zipfile.ZipFile(bad_path, "w") as z:
    z.writestr("project.json", json.dumps(meta))
d = Document.load(bad_path)
cs = d.layer(1)
check("progetto con valori impossibili: aperto con i valori di partenza",
      cs.interval == 0.1 and cs.speed == 1500.0 and cs.passes == 2, (cs.interval, cs.speed, cs.passes))
# collegamento con l'assistente
rem = getattr(win, "remote", None)
if rem is not None and hasattr(rem, "c_set_layer"):
    for kw in ({"interval_mm": 0}, {"speed_mm_min": 0}, {"passes": 0}, {"passes": 2.5}, {"power_min_pct": 300},
               {"interval_mm": nan}, {"dpi": 1}):
        try:
            rem.c_set_layer(1, **kw)
            refused = False
        except RemoteError:
            refused = True
        check(f"assistente: {kw} rifiutato con un messaggio", refused)
    got = rem.c_set_layer(1, speed_mm_min=2400, passes=3, interval_mm=0.2)
    cs = rem.doc.layer(1)
    check("assistente: i valori buoni passano come prima", cs.speed == 2400 and cs.passes == 3 and cs.interval == 0.2, str(got))
else:
    check("assistente: comando dei livelli trovato", False, "Remote non costruito")

# ============================================================ (C) salvataggio che non rovina il file di prima
print("(C) salvataggio")
proj = os.path.join(_T, "lavoro.flcut")
doc = rect_doc()
doc.images["foto1"] = Image.new("L", (64, 64), 128)
doc.add(ImageShape("foto1", 30, 30))
doc.save(proj)
good = open(proj, "rb").read()
real_save = Image.Image.save


def no_space(self, *a, **k):
    raise OSError(28, "No space left on device")


Image.Image.save = no_space
try:
    doc.save(proj)
    failed = False
except OSError:
    failed = True
Image.Image.save = real_save
check("disco pieno a metà: il salvataggio dà errore", failed)
check("disco pieno a metà: il file di prima è identico", open(proj, "rb").read() == good)
check("disco pieno a metà: nessun file provvisorio lasciato", [f for f in os.listdir(_T) if f.endswith(".tmp")] == [])
import numpy as np  # noqa: E402

doc.layer(1).speed = np.float32(1500)  # un valore che il file non sa scrivere
try:
    doc.save(proj)
    err = None
except Exception as exc:  # noqa: BLE001
    err = exc
check("valore non scrivibile: errore, e il file di prima è identico", err is not None and open(proj, "rb").read() == good,
      repr(err))
doc.layer(1).speed = 1500.0
doc.save(proj)
back = Document.load(proj)
check("salvataggio normale: tutto come prima (forme, foto, percorso)", len(back.shapes) == 2 and "foto1" in back.images
      and doc.path == proj and [f for f in os.listdir(_T) if f.endswith(".tmp")] == [])
# Windows: il file è tenuto aperto da un altro programma (cartella sincronizzata, antivirus) e lo scambio è rifiutato
real_replace = safe_write.os.replace
real_wait, safe_write.WAIT = safe_write.WAIT, 0.0
tries = [0]


def locked(src, dst):
    tries[0] += 1
    raise PermissionError(13, "file in uso")


safe_write.os.replace = locked
three = rect_doc()
three.add(RectShape(5, 5))
three.add(RectShape(6, 6))
three.save(proj)
safe_write.os.replace = real_replace
safe_write.WAIT = real_wait
check("file tenuto aperto da un altro programma: si riprova, poi il progetto è salvato lo stesso",
      tries[0] == safe_write.TRIES and len(Document.load(proj).shapes) == 3
      and [f for f in os.listdir(_T) if f.endswith(".tmp")] == [], str(tries))
real_can = safe_write.can_create
safe_write.can_create = lambda tmp: False  # cartella dove non si possono aggiungere file
rect_doc().save(proj)
safe_write.can_create = real_can
check("cartella dove non si creano file: si salva direttamente, come prima", len(Document.load(proj).shapes) == 1)
doc.layer(1).speed = 1500.0
doc.save(proj)
# libreria dei materiali, profilo della macchina
from freelasercut.core import materials  # noqa: E402

mats = [materials.Material("Prova A", "incisione"), materials.Material("Prova B", "taglio")]
materials.save_user(mats)
mpath = materials.user_path()
good_m = open(mpath, "rb").read()
mats[0].note = {1, 2}  # un valore che il file non sa scrivere
try:
    materials.save_user(mats)
    err = None
except Exception as exc:  # noqa: BLE001
    err = exc
check("materiali: un errore nel salvare non azzera la libreria", err is not None and open(mpath, "rb").read() == good_m
      and len(materials.load_user()) == 2, repr(err))
p1 = MachineProfile()
p1.name = "Prova integrita"
ppath = p1.save()
good_p = open(ppath, "rb").read()
real_swap = safe_write.swap_in
safe_write.swap_in = lambda tmp, path: (_ for _ in ()).throw(OSError(28, "No space left on device"))
try:
    p1.bed_x = 123.0
    p1.save()
    err = None
except OSError as exc:
    err = exc
safe_write.swap_in = real_swap
check("profilo della macchina: scrittura interrotta, il profilo di prima è intatto",
      err is not None and open(ppath, "rb").read() == good_p and MachineProfile.load(ppath).bed_x != 123.0, repr(err))
p1.save()
check("profilo della macchina: salvataggio normale come prima", MachineProfile.load(ppath).bed_x == 123.0
      and [f for f in os.listdir(os.path.dirname(ppath)) if f.endswith(".tmp")] == [])
win.editor.set_document(doc)
doc.layer(1).speed = np.float32(1500)
SAID.clear()
check("File → Salva con un errore: lo dice e non segna salvato", win.file_save() is False and len(SAID) == 1, str(SAID))
check("File → Salva con un errore: il file di prima è ancora buono", len(Document.load(proj).shapes) == 2)
doc.layer(1).speed = 1500.0

# ============================================================ (D) allarme a metà lavoro
print("(D) allarme a metà lavoro")
JOB = ["G90 G21", "M4 S0"] + [f"G1 X{10 + (i % 2) * 20} Y{10 + i * 0.2:.1f} S300 F3000" for i in range(300)] + ["M5 S0"]
for poe in (True, False):
    c = GrblController()
    c.pause_on_error = poe
    ev = []
    c.job_finished.connect(lambda ok, m, ev=ev: ev.append((ok, m)))
    c.connect_port(SIM_PORT)
    spin(2.5)
    c.home()
    spin(1.5)
    c.stream_job(JOB)
    spin(1.2)
    c._ser._soft_limit_alarm()  # la scheda va in allarme e non risponde più finché non viene sbloccata
    spin(1.5)
    check(f"allarme (pausa agli errori {'sì' if poe else 'no'}): il lavoro è chiuso, una volta sola",
          not c.job_active and len(ev) == 1 and ev[0][0] is False and "2" in ev[0][1], str(ev))
    check("allarme: niente più righe del lavoro in coda", not c._pending and not c._inflight)
    c.unlock()
    with c._lock:
        waiting = [x.line for x in list(c._inflight) + list(c._pending)]
    check("allarme: «Sblocca» parte subito (non in fondo alla coda del lavoro)", waiting[:1] == ["$X"] or not waiting,
          str(waiting[:3]))
    c.disconnect_port()
    spin(0.3)

# ============================================================ (E) nessuna riga dopo Stop
print("(E) Stop mentre una riga sta partendo")


def stop_race(broken=False):
    """Stop nel punto esatto fra «riga tolta dalla coda» e «riga scritta» (in _pump: la lettura dell'ora)."""
    c = GrblController()
    c.connect_port(SIM_PORT)
    spin(2.5)
    c.home()
    spin(1.2)
    if broken:  # guasto messo apposta: il reset non segna più le righe già prese
        real_clear = c._clear_queues

        def clear_old():
            real_clear()
            c._epoch -= 1
        c._clear_queues = clear_old
    late, st = [], {"reset": False, "n": 0}
    real_write = c._write_raw

    def spy(data):
        if st["reset"] and data[:1] in (b"G", b"X", b"Y", b"M"):
            late.append(data.decode(errors="replace").strip())
        real_write(data)
    c._write_raw = spy
    real_time = grbl.time

    class Clock(types.SimpleNamespace):
        def time(self):
            if not st["reset"] and sys._getframe(1).f_code.co_name == "_pump":
                st["n"] += 1
                if st["n"] == 8:  # a lavoro avviato: il buffer della scheda è pieno, parte una riga per ogni risposta
                    t = threading.Thread(target=lambda: (st.__setitem__("reset", True), c.soft_reset()))
                    t.start()
                    t.join()
            return real_time.time()
    grbl.time = Clock(**{k: getattr(real_time, k) for k in dir(real_time) if not k.startswith("_") and k != "time"})
    try:
        c.stream_job(JOB)
        spin(2.0)
    finally:
        grbl.time = real_time
    c.disconnect_port()
    spin(0.3)
    return late, st["reset"]


late, fired = stop_race()
check("lo Stop è arrivato nel punto voluto", fired)
check("dopo il reset non parte nessuna riga del lavoro", late == [], str(late))

# ============================================================ (F) ripresa: lo stato com'era
print("(F) ripresa e «Parti da qui»")


def burned(lines):
    """Tratti incisi [(x0, y0, x1, y1, S)] secondo le regole di GRBL in modalità laser."""
    x = y = 0.0
    mode, laser, s, out = None, None, 0.0, []
    for raw in _clean_lines(lines):
        words = raw.replace("G90 G21", "").split()
        nx, ny, moved = x, y, False
        for w in words:
            k, v = w[0], w[1:]
            if k == "G" and v in ("0", "1"):
                mode = int(v)
            elif k == "M" and v in ("3", "4"):
                laser = w
            elif k == "M" and v == "5":
                laser = None
            elif k == "S":
                s = float(v)
            elif k == "X":
                nx, moved = float(v), True
            elif k == "Y":
                ny, moved = float(v), True
        if moved and mode == 1 and laser and s > 0:
            out.append((x, y, nx, ny, s))
        x, y = nx, ny
    return out


EXT = ["G90", "M4 S0", "G0 X10 Y10", "G1 X20 S300 F1000", "G0 X50 Y50", "X60 Y60", "G1 X70 S300", "M5"]
prog = resume.resume_program(EXT, 5, 0)
check("G-code esterno: lo spostamento veloce senza G0 resta uno spostamento",
      burned(prog) == [(60.0, 60.0, 70.0, 60.0, 300.0)], str(burned(prog)))
flc = gcode.generate(rect_doc({"mode": "fill", "interval": 0.5}), prof).lines
clean = _clean_lines(flc)
full = burned(clean)
ok_all, n_pts = True, 0
for at in range(1, len(clean) - 1):
    if not resume.can_resume(clean, at)[0]:
        continue
    n_pts += 1
    prog = _clean_lines(resume.resume_program(clean, at, 0))
    exp = full[len(burned(clean[:at])):]
    if burned(prog) != exp:
        ok_all = False
        break
    head = prog[:prog.index(clean[at])] if clean[at] in prog else prog[:8]
    if any(l.split()[0] == "G1" and not any(w[0] == "F" for w in l.split()) and not any(
            w[0] in "XY" for w in l.split()) for l in head):
        ok_all = False  # «G1 S…» senza velocità: error:22 su una scheda appena ripartita
        break
check(f"lavoro di FreeLaserCut: ripartendo da ognuna delle {n_pts} righe si incide solo quello che mancava", ok_all and n_pts > 50)
early = _clean_lines(resume.resume_program(clean, 3, 3))
check("ripresa dalle prime righe: nessun «G1» senza velocità", not any(l.startswith("G1 S") and "F" not in l for l in early[:8]),
      str(early[:8]))
M5 = ["G90", "M3 S0", "G1 X10 S300 F1000", "M5", "G1 X50", "M3", "G1 X60"]
prog = resume.resume_program(M5, 4, 0)
check("laser spento con M5 nel punto di ripresa: resta spento finché il lavoro non lo riaccende",
      burned(prog) == burned(M5)[1:] and not any(l.startswith(("M3", "M4")) for l in prog[:prog.index("G1 X50")]),
      str(prog))

# ============================================================ (G) disegno smisurato
print("(G) disegno molto più grande del piano")
huge = rect_doc({"mode": "fill"}, size=(1e9, 1e9))
got = within(15, lambda: gcode.generate(huge, prof))
check("disegno di un milione di metri: rifiutato subito, non fermo", isinstance(got, gcode.GcodeJob) and bool(got.refused)
      and got.refused == got.out_of_area and not code_lines(got), repr(got)[:80])
big = rect_doc({"mode": "fill"}, size=(prof.bed_x * 3, prof.bed_y * 3))
got = gcode.generate(big, prof)
check("disegno tre volte il piano: preparato come prima, segnato fuori area", not got.refused and bool(got.out_of_area)
      and len(code_lines(got)) > 1000)
ticks = [0]


class Stop(Exception):
    pass


def tick():
    ticks[0] += 1
    if ticks[0] > 3:
        raise Stop()


real_emit = gcode._emit_scan
gcode._emit_scan = lambda *a, **k: None  # conta solo il calcolo delle righe
try:
    gcode.generate(rect_doc({"mode": "fill", "interval": 0.01}, size=(300, 300)), prof, tick=tick)
    cancelled = False
except Stop:
    cancelled = True
finally:
    gcode._emit_scan = real_emit
check("Annulla arriva anche mentre si calcolano le righe del riempimento", cancelled)

# ============================================================ (H) «a capo» nei nomi
print("(H) nomi con un «a capo»")
doc = rect_doc()
doc.layer(1).name = "taglio\nM3 S1000"
doc.name = "progetto\r\nG1 X0 S1000 F100"
job = gcode.generate(doc, prof)
gpath = os.path.join(_T, "nome.gcode")
gcode.write_file(gpath, job.lines)
text = open(gpath, encoding="utf-8").read().splitlines()
check("ogni riga del lavoro è una riga sola", all("\n" not in l and "\r" not in l for l in job.lines))
check("nel file salvato il nome non diventa un comando", not any(l.startswith(("M3 S1000", "G1 X0 S1000")) for l in text)
      and any(l.startswith("; livello taglio M3 S1000") for l in text))

# ============================================================ (I) i lavori normali non cambiano
print("(I) nessun cambiamento sui lavori normali")
REF = ["G90 G21", "M5 S0", "M9", "G10 L2 P2 X0 Y0", "G55", "M4 S0", "M8", "G0 X50 Y50", "G1 X70 S300 F1500", "Y60", "X50",
       "Y50", "M5 S0", "M9", "G0 X10 Y10", "G54"]
check("rettangolo in Linea: stesso G-code della 0.23.6, riga per riga", code_lines(gcode.generate(rect_doc(), prof)) == REF,
      str(code_lines(gcode.generate(rect_doc(), prof))))
job = gcode.generate(rect_doc(), prof)
check("lavoro dentro il piano: nessun segno di fuori area, nessun rifiuto", job.out_of_area == "" and job.refused == "")

# ============================================================ (J) guasti messi apposta
print("(J) guasti messi apposta")
real_clean = CutSettings.clean
CutSettings.clean = lambda self: self
got = within(6, lambda: gcode.generate(rect_doc({"speed": 0}), prof))
CutSettings.clean = real_clean
check("senza i limiti dei livelli: torna «F0»", isinstance(got, gcode.GcodeJob) and any(l.endswith("F0") for l in code_lines(got)))
late, fired = stop_race(broken=True)
check("senza il segno sulle righe già prese: una riga parte dopo il reset", fired and len(late) >= 1, str(late))
real_replace = safe_write.os.replace


def torn(src, dst):
    raise OSError("scambio fallito")


safe_write.os.replace = torn
try:
    rect_doc().save(proj)
    swapped = True
except OSError:
    swapped = False
safe_write.os.replace = real_replace
check("se lo scambio finale fallisce: errore, file di prima intatto, niente file provvisori",
      not swapped and len(Document.load(proj).shapes) == 2 and [f for f in os.listdir(_T) if f.endswith(".tmp")] == [])

n_ok = sum(results)
print(f"\n[{UI}] {n_ok}/{len(results)} prove superate")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _uscita import esci  # noqa: E402  su Windows os._exit con Qt in piedi può finire con «access violation»
esci(0 if n_ok == len(results) else 1)
