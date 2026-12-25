# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0 (#46, bullestock): macchine con un asse che conta in positivo e l'altro in negativo (X da 0 a +1224,
Y da 0 a -615; grblHAL con lo zero dove finisce l'homing).

A riconoscimento da $I, $22 e $23; schede di prima invariate; B conti: 4 angoli × 4 modi di contare × 4 orientamenti;
C simulatore: homing, spostamenti, contorno e lavoro restano nella corsa; D profili vecchi e file; E limiti software;
X guasti voluti.
Uso: python tests/test_v240_assi_segno.py [banco]
"""
import json
import os
import sys
import tempfile
import time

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
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)


def _exec(self):
    for b in self.buttons():
        if self.buttonRole(b) == QMessageBox.AcceptRole:
            b.click()
            break
    return 0


QMessageBox.exec = _exec
from _uscita import esci  # noqa: E402
from freelasercut import profile as pm, sim  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile, neg_axes, neg_from_board, neg_value  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


# ---------------------------------------------------------------- A
HAL = ["[VER:1.1f.20250307:]", "[OPT:VNMZHS,100,1024,3,0]", "[FIRMWARE:grblHAL]", "[BOARD:MKS DLC32 2.x]"]
check("A la scheda della segnalazione ($22=15, $23=1): solo la Y è negativa",
      neg_from_board(HAL, {22: "15", 23: "1"}, (0, 0)) == "y")
check("A $23=2: solo la X", neg_from_board(HAL, {22: "15", 23: "2"}, (0, 0)) == "x")
check("A $23=0: tutte e due", neg_from_board(HAL, {22: "15", 23: "0"}, (0, 0)) is True)
check("A Falcon A1 Pro ($22=43, $23=3): positive, come prima", neg_from_board(HAL, {22: "43", 23: "3"}, (0, 0)) is False)
check("A numeri come testo", neg_from_board(HAL, {"22": "15.0", "23": "1"}, (0.0, 0.0)) == "y")
for nome, a in (("GRBL classico", (["[VER:1.1h.20190825:]"], {22: "15", 23: "1"}, (0, 0))),
                ("grblHAL senza lo zero all'homing ($22=7)", (HAL, {22: "7", 23: "1"}, (0, 0))),
                ("$23 non letto", (HAL, {22: "15"}, (0, 0))), ("$$ non letto", (HAL, None, (0, 0))),
                ("posizione lontana dallo zero", (HAL, {22: "15", 23: "1"}, (-1220, -3))), ("niente $I", (None, {}, (0, 0)))):
    check(f"A {nome}: decide la posizione, come prima", neg_from_board(*a) is None)
check("A valore e assi sono uno il contrario dell'altro",
      all(neg_axes(neg_value(x, y)) == (x, y) for x in (False, True) for y in (False, True)) and neg_axes(None) == (False, False))

# ---------------------------------------------------------------- B
TX, TY = 1224.0, 615.0
male = []
for corner in ("fl", "fr", "bl", "br"):
    for ns in (False, True, "x", "y"):
        for rot in range(4):
            p = MachineProfile(bed_x=TX, bed_y=TY, negative_space=ns, origin_corner=corner)
            p.invert_x, p.invert_y = p.corner_inversion(corner, ns)
            p.set_view_rot(rot)
            nx, ny = neg_axes(ns)
            zero = p.plane_to_frame(*p.to_bed(0.0, 0.0))  # nel telaio della macchina, visto di fronte
            atteso = (0.0 if corner[1] == "l" else TX, 0.0 if corner[0] == "f" else TY)
            if max(abs(zero[0] - atteso[0]), abs(zero[1] - atteso[1])) > 1e-9 or p.corner_now() != corner:
                male.append((corner, ns, rot, "zero", zero))
            for u in (0.0, 13.0, p.bed_x):
                for v in (0.0, 7.0, p.bed_y):
                    mx, my = p.to_machine(u, v)
                    if not ((-TX if nx else 0) - 1e-9 <= mx <= (0 if nx else TX) + 1e-9
                            and (-TY if ny else 0) - 1e-9 <= my <= (0 if ny else TY) + 1e-9):
                        male.append((corner, ns, rot, "fuori dalla corsa", (u, v, mx, my)))
                    b = p.to_bed(mx, my)
                    if abs(b[0] - u) + abs(b[1] - v) > 1e-9:
                        male.append((corner, ns, rot, "andata e ritorno", (u, v, b)))
            d = p.to_machine_delta(5.0, 3.0)
            m0, m1 = p.to_machine(20.0, 20.0), p.to_machine(25.0, 23.0)
            if abs(m1[0] - m0[0] - d[0]) + abs(m1[1] - m0[1] - d[1]) > 1e-9:
                male.append((corner, ns, rot, "frecce", d))
            box = p.reach_box((TX, TY))
            if max(abs(a - b) for a, b in zip(box, (0, 0, p.bed_x, p.bed_y))) > 1e-9:
                male.append((corner, ns, rot, "zona raggiungibile", box))
            box = p.reach_box((TX - 100, TY - 50))
            if abs((box[2] - box[0]) * (box[3] - box[1]) - (TX - 100) * (TY - 50)) > 1e-6:
                male.append((corner, ns, rot, "scheda più piccola", box))
check("B 64 casi: zero nel suo angolo, corsa, andata e ritorno, frecce e zona raggiungibile", not male, male[:4])
p = MachineProfile(bed_x=TX, bed_y=TY, negative_space="y", origin_corner="bl", invert_x=False, invert_y=False)
p.raw_settings = {"23": "1"}
check("B la macchina della segnalazione: casa dietro a sinistra", p.home_corner() == (0.0, TY) and p.home_machine() == (0, 0),
      (p.home_corner(), p.home_machine()))
check("B «avanti di 10 mm» manda Y -10", p.to_machine_delta(0, -10) == (0, -10))
check("B la scheda del profilo dice come conta", any("X positive, Y negative" in m for _l, m, _f in p.checks()))
p.recompute_untested_axes()
check("B assi non provati ricalcolati dall'angolo", (p.invert_x, p.invert_y) == (False, False))

# ---------------------------------------------------------------- C
fatto = {}


def prepara(s):
    s.negative = "y"
    s.info_text = "\r\n".join(HAL) + "\r\n"
    s.settings.update({22: "15", 23: "1", 130: "1224.000", 131: "615.000", 20: "1"})
    s.speedup = 20.0
    fatto["s"] = s


sim.SimSerial.preset = prepara


def finche(fn, t=30):
    t0 = time.time()
    while time.time() - t0 < t and not fn():
        app.processEvents()
        time.sleep(0.01)
    return bool(fn())


w = MainWindow()
w.show()
w.set_active_profile(MachineProfile(name="Prova", model="Prova", bed_x=TX, bed_y=TY, origin_corner="bl", invert_y=True))
w.ctl.connect_port(SIM_PORT)
errori = []
w.ctl.line_received.connect(lambda l: errori.append(l) if l.startswith(("error", "ALARM")) else None)
finche(lambda: w.ctl.connected and w.ctl.board_info and w.ctl.board_settings)
prof = w.profile
prof.bed_x, prof.bed_y, prof.origin_corner, prof.negative_space = TX, TY, "bl", None
prof.tested_x = prof.tested_y = prof.axes_tested = False
prof.invert_x, prof.invert_y = prof.corner_inversion("bl", None)
w.ctl.home()
check("C homing: la scheda è riconosciuta con la sola Y negativa", finche(lambda: w.ctl.homed and prof.negative_space is not None)
      and w.ctl.negative_space == "y" and prof.negative_space == "y", (w.ctl.negative_space, prof.negative_space))
check("C gli assi seguono l'angolo scelto", (prof.invert_x, prof.invert_y) == (False, False), (prof.invert_x, prof.invert_y))
s = fatto["s"]
for u, v in ((30.0, 30.0), (1200.0, 600.0), (612.0, 300.0)):
    w.goto_bed(u, v)
    ok = finche(lambda: abs(s.pos[0] - u) < 0.05 and abs(s.pos[1] - (v - TY)) < 0.05 and s.state == "Idle")
    check(f"C vai a X {u:g} Y {v:g} del piano: la macchina va a X {u:g} Y {v - TY:g}", ok, s.pos)
    finche(lambda: False, 0.3)
    h = w.canvas.head_pos()
    check("C la testa si vede dov'è", h is not None and abs(h.x() - u) < 0.2 and abs(h.y() - v) < 0.2, h)
r = RectShape(40, 20, layer=1)
from PySide6.QtGui import QTransform  # noqa: E402

r.set_transform(QTransform.fromTranslate(500, 400))
w.editor.doc.shapes.append(r)
i = w.laser.start_from.findData("absolute")
if i >= 0:
    w.laser.start_from.setCurrentIndex(i)
job = w.build_job(show=False)
check("C lavoro dentro la corsa: nessun avviso sui limiti", job is not None and w._soft_limit_problem(job) is None,
      job and w._soft_limit_problem(job))
prof.bed_y = TY + 200  # profilo più grande della scheda: il lavoro in fondo esce davvero
r.apply(QTransform.fromTranslate(0, 390))
job2 = w.build_job(show=False)
check("C lavoro oltre la corsa: l'avviso c'è", job2 is not None and w._soft_limit_problem(job2) is not None)
r.apply(QTransform.fromTranslate(0, -390))
prof.bed_y = TY
job = w.build_job(show=False)
s.burn_marks.clear()
fine = []
w.ctl.job_finished.connect(lambda ok, m: fine.append((ok, m)))
w.ctl.stream_job(job.lines)
check("C lavoro finito senza errori", finche(lambda: fine) and fine[0][0] and not errori, (fine, errori[:5]))
xs = [m[0] for m in s.burn_marks]
ys = [m[1] for m in s.burn_marks]
b = r.bounds()
check("C i segni sono dove c'è il disegno", xs and abs(min(xs) - b.left()) < 0.5 and abs(max(xs) - b.right()) < 0.5
      and abs(min(ys) - (b.top())) < 0.5 and abs(max(ys) - b.bottom()) < 0.5
      or xs and abs(min(ys) - (b.top() - TY)) < 0.5 and abs(max(ys) - (b.bottom() - TY)) < 0.5
      and abs(min(xs) - b.left()) < 0.5 and abs(max(xs) - b.right()) < 0.5,
      (xs and (min(xs), max(xs), min(ys), max(ys)), (b.left(), b.right(), b.top(), b.bottom())))

# ---------------------------------------------------------------- D
q = MachineProfile(name="xy", negative_space="y")
d = json.loads(json.dumps(q.file_dict()))
check("D il valore per asse passa dal file", d["negative_space"] == "y")
for v in (True, False, None):
    q = MachineProfile(negative_space=v)
    check(f"D profilo vecchio con {v}: stessi conti per i due assi", q.bed_offset() == ((q.bed_x, q.bed_y) if v else (0, 0)))

# ---------------------------------------------------------------- X
vero = pm.neg_axes
pm.neg_axes = lambda v: (bool(v), bool(v))
q = MachineProfile(bed_x=TX, bed_y=TY, negative_space="y", origin_corner="bl")
mx, my = q.to_machine(30, 30)
pm.neg_axes = vero
check("X guasto voluto: un solo valore per i due assi manda la X fuori dalla corsa", mx < 0, (mx, my))

print(f"{sum(results)}/{len(results)} superati")
sim.SimSerial.preset = None
w.editor.dirty = False
w.ctl.disconnect_port()
esci(0 if all(results) else 1)
