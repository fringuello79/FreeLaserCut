# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: rapporto di Roberto C. (FLC-20261216-0033-7DE2, Falcon A1) e la sua email del 16/12/2026.

1. «Metti il test dove si trova ora la testa» (Test materiale, Correzione della scansione, Rilievo, Cucina): la finestra
   prendeva la posizione della testa una volta sola, all'apertura. Aperta prima di collegare il laser il pulsante
   restava grigio; aperta dopo, usava una posizione vecchia. Ora la chiede ogni volta (`ui/head_here.py`).
2. Fine lavoro al parcheggio: opzione nuova «A fine lavoro la testa va al parcheggio» (il punto di Macchina → «Dopo
   l'homing»); i lavori di prova non finiscono più nel punto 0,0 del piano ma al parcheggio o, se non c'è, vicino a casa.

Il dato: punti del piano in mm (come sul righello). Il G-code li vuole nelle coordinate d'uscita del lavoro, che
cambiano con il modo di partenza (assoluto, dalla testa, dall'origine) e con gli assi invertiti: qui si controlla che
il parcheggio arrivi alla macchina nello stesso identico modo del ritorno di sempre (stesse righe, byte per byte,
quando i due punti coincidono) e, in assoluto, alle coordinate macchina calcolate a parte.
Invarianti: senza la spunta il G-code è quello di prima; con il rotativo e sul galvo il parcheggio non muove niente;
senza un parcheggio nel profilo la spunta non si accende e il lavoro finisce come prima.

H. Il pulsante.   P. Il parcheggio nel G-code.   T. I lavori di prova.   U. La spunta.   F. Guasti messi apposta.
Uso: python tests/test_v2318_parcheggio_testa.py [classica|banco]
"""
import copy
import json
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QPainterPath  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QDoubleSpinBox, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import cook, gcode, material_test, relief, scan_test  # noqa: E402
from freelasercut.core.document import Document, PathShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import head_here, main_window as mw  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


# ------------------------------------------------------------------ H. il pulsante
print("H. «Dove si trova ora la testa»")


class Finta(QDialog):
    """Una finestra con le stesse tre cose delle finestre vere: due caselle, il pulsante, `_at_head`."""

    def __init__(self, head_bed=None):
        super().__init__()
        self.head_bed = head_bed
        self.x0, self.y0 = QDoubleSpinBox(self), QDoubleSpinBox(self)
        for s in (self.x0, self.y0):
            s.setRange(0, 1000)
        self.b_head = QPushButton(self)
        self.b_head.setToolTip("mirino")
        self.b_head.setEnabled(head_bed is not None)
        self.b_head.clicked.connect(self._at_head)

    def _at_head(self):
        head_here.refresh(self)
        if self.head_bed is not None:
            self.x0.setValue(max(0.0, self.head_bed[0]))
            self.y0.setValue(max(0.0, self.head_bed[1]))


def h_segue():
    """Aperta a laser scollegato, poi collegato, poi la testa si sposta: il clic prende sempre la posizione di adesso."""
    pos = {"p": None}
    d = Finta(None)
    h = head_here.HeadHere(d, lambda: pos["p"])
    grigio = not d.b_head.isEnabled() and "Collega" in d.b_head.toolTip()
    pos["p"] = (120.0, 80.0)
    h.refresh()
    acceso = d.b_head.isEnabled() and d.b_head.toolTip() == "mirino"
    QTest.mouseClick(d.b_head, Qt.LeftButton)
    primo = (d.x0.value(), d.y0.value()) == (120.0, 80.0)
    pos["p"] = (33.5, 210.25)  # la testa si è mossa e il mezzo secondo dell'aggiornamento non è ancora passato
    QTest.mouseClick(d.b_head, Qt.LeftButton)
    secondo = (d.x0.value(), d.y0.value()) == (33.5, 210.25)
    pos["p"] = None
    h.refresh()
    spento = not d.b_head.isEnabled() and d.head_bed is None
    return grigio, acceso, primo, secondo, spento


g = h_segue()
check("H1 aperta a laser scollegato: pulsante grigio, e dice di collegare il laser", g[0])
check("H2 collegato il laser a finestra aperta: il pulsante si accende", g[1])
check("H3 il clic mette la posizione della testa", g[2])
check("H4 testa spostata: il clic dopo mette la posizione nuova, non quella di prima", g[3])
check("H5 laser scollegato di nuovo: pulsante grigio", g[4])
d = Finta(None)
pos = {"p": None}
h = head_here.HeadHere(d, lambda: pos["p"])
pos["p"] = (50.0, 60.0)
spin(head_here.EVERY_MS / 1000 + 0.25)
check("H6 si accende da solo, senza che nessuno glielo dica", d.b_head.isEnabled())
strani = []
for cattiva in ((float("nan"), 1.0), (1.0, float("inf")), ("x", 2), (5,), 7, lambda: 1 / 0):
    d2 = Finta((1.0, 1.0))
    h2 = head_here.HeadHere(d2, cattiva if callable(cattiva) else (lambda c=cattiva: c))
    strani.append(d2.head_bed is None and not d2.b_head.isEnabled())
check("H7 posizioni non valide (non numeri, infinito, errore): come «non si sa», nessun errore", all(strani), strani)
d = Finta((1.0, 1.0))
d._head_allowed = lambda: False
head_here.HeadHere(d, lambda: (5.0, 5.0))
check("H8 una finestra può tenerlo spento per conto suo (Cucina con «dalla selezione»)", not d.b_head.isEnabled())
d = Finta((7.0, 9.0))
d._at_head()
check("H9 senza la sorgente nuova una finestra funziona come prima", (d.x0.value(), d.y0.value()) == (7.0, 9.0))

win = mw.MainWindow()
win.resize(1280, 800)
win.show()
spin(0.3)
cv = win.canvas
cv.hide_head()
dlg = win.material_test()
spin(0.1)
check("H10 Test materiale aperto a laser scollegato: pulsante grigio", not dlg.b_head.isEnabled())
check("H11 c'è la riga che dice da dove parte il test", "Partenza" in dlg.pos_note.text() and dlg.pos_note.isVisibleTo(dlg))
cv.set_head(156.0, 125.0)
spin(head_here.EVERY_MS / 1000 + 0.25)
check("H12 collegato dopo: il pulsante si accende (era il caso del rapporto)", dlg.b_head.isEnabled())
QTest.mouseClick(dlg.b_head, Qt.LeftButton)
check("H13 il clic mette l'angolo del test sotto la testa", abs(dlg.x0.value() - 156.0) < 1e-6 and abs(dlg.y0.value() - 125.0) < 1e-6,
      (dlg.x0.value(), dlg.y0.value()))
cv.set_head(40.0, 70.0)
QTest.mouseClick(dlg.b_head, Qt.LeftButton)
check("H14 testa spostata a finestra aperta: posizione nuova", abs(dlg.x0.value() - 40.0) < 1e-6 and abs(dlg.y0.value() - 70.0) < 1e-6)
check("H15 e il test preparato parte da lì", abs(dlg.spec().x0 - 40.0) < 1e-6 and abs(dlg.spec().y0 - 70.0) < 1e-6)
dlg.close()
spin(0.1)
for nome, apri in (("Correzione della scansione", win.scan_offset_dialog),):
    cv.hide_head()
    d = apri()
    spin(0.1)
    a = not d.b_head.isEnabled()
    cv.set_head(60.0, 50.0)
    spin(head_here.EVERY_MS / 1000 + 0.25)
    QTest.mouseClick(d.b_head, Qt.LeftButton)
    check(f"H16 {nome}: stesso comportamento", a and d.b_head.isEnabled() and abs(d.x0.value() - 60.0) < 1e-6)
    d.close()
    spin(0.1)
for f in ("dialogs_materials", "dialogs_scan", "dialogs_relief", "dialogs_cook"):
    src = open(os.path.join(ROOT, "freelasercut", "ui", f + ".py"), encoding="utf-8").read()
    check(f"H17 {f}: il clic rilegge la posizione", "head_here.refresh(self)" in src)
src = open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read()
check("H18 le cinque finestre (dalla 0.24.0 anche il Test del kerf) sono collegate alla posizione della testa",
      src.count("self._head_live(dlg)") == 5)

# ------------------------------------------------------------------ P. il parcheggio nel G-code
print("P. Il parcheggio a fine lavoro")


def profilo(park="", **kw):
    p = MachineProfile()
    p.bed_x, p.bed_y = 381.0, 305.0
    p.park_after_home = park
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def doc_prova():
    d = Document()
    q = QPainterPath()
    q.addRect(100, 80, 40, 30)
    d.shapes.append(PathShape(q, layer=1))
    return d


def righe(prof, **kw):
    o = gcode.JobOptions(**kw)
    return [r for r in gcode.generate(doc_prova(), prof, o).lines]


def ultimo_g0(lines):
    for r in reversed(lines):
        m = re.fullmatch(r"G0(?: X(-?[\d.]+))?(?: Y(-?[\d.]+))?", r.strip())
        if m:
            return r.strip()
    return None


PROFILI = {"homing davanti a sinistra": {}, "assi invertiti": {"invert_x": True, "invert_y": True},
           "Y invertito, casa dietro": {"invert_y": True}}
for nome, kw in PROFILI.items():
    base = profilo("", **kw)
    hp = base.home_point(10.0)
    chiave = {(10.0, 10.0): "fl", (371.0, 10.0): "fr", (10.0, 295.0): "bl", (371.0, 295.0): "br"}[hp]
    p = profilo(chiave, **kw)
    check(f"P1 {nome} · assoluto: parcheggio nello stesso punto di «casa» = stesse righe del ritorno di sempre",
          righe(p, start_from="absolute", finish="park") == righe(p, start_from="absolute", finish="origin"))
    p = profilo("c", **kw)
    c = p.park_point()
    check(f"P2 {nome} · dalla testa: parcheggio = punto di partenza → righe identiche",
          righe(p, start_from="current", current_pos=c, finish="park")
          == righe(p, start_from="current", current_pos=c, finish="origin"))
    p = profilo("br", **kw)
    c = p.park_point()
    check(f"P3 {nome} · dall'origine: parcheggio = origine → righe identiche",
          righe(p, start_from="origin", work_origin=c, finish="park")
          == righe(p, start_from="origin", work_origin=c, finish="origin"))
    for k in ("fl", "fr", "bl", "br", "c"):
        p = profilo(k, **kw)
        mx, my = p.to_machine(*p.park_point())
        g0 = ultimo_g0(righe(p, start_from="absolute", finish="park"))
        nums = dict(re.findall(r"([XY])(-?[\d.]+)", g0 or ""))
        ok = g0 is not None and abs(float(nums.get("X", "nan")) - mx) < 1e-3 and abs(float(nums.get("Y", "nan")) - my) < 1e-3
        check(f"P4 {nome} · assoluto, parcheggio «{k}»: l'ultimo spostamento va alle coordinate macchina del parcheggio",
              ok, (g0, mx, my))
    p0 = profilo("", **kw)
    check(f"P5 {nome} · profilo senza parcheggio: «park» non muove niente (come «resta dov'è»)",
          all(righe(p0, start_from=m, finish="park", current_pos=(50, 50), work_origin=(60, 60))
              == righe(p0, start_from=m, finish="stay", current_pos=(50, 50), work_origin=(60, 60))
              for m in ("absolute", "current", "origin")))
p = profilo("bl")
rot = {"kind": "roller", "mm_per_rev": 100.0, "roller_d": 25.0, "object_d": 70.0, "axis": "Y", "invert": False}
check("P6 con il rotativo il parcheggio non muove niente", righe(p, finish="park", rotary=rot) == righe(p, finish="stay", rotary=rot))
pg = profilo("bl", galvo=True)
check("P7 sul galvo nemmeno", righe(pg, finish="park") == righe(pg, finish="stay"))
p = profilo("bl")
a, b = righe(p, finish="park"), righe(p, finish="stay")
check("P8 il parcheggio aggiunge una sola riga, dopo lo spegnimento del laser",
      len(a) == len(b) + 1 and a.index(ultimo_g0(a), a.index("M5 S0")) > a.index("M5 S0"), (len(a), len(b)))
j = gcode.generate(doc_prova(), p, gcode.JobOptions(finish="park"))
check("P9 il lavoro con il parcheggio non risulta fuori dall'area", not j.out_of_area)
check("P10 i due modi di sempre sono diversi fra loro e dal parcheggio (la prova distingue)",
      righe(p, finish="origin") != righe(p, finish="stay") and righe(p, finish="park") != righe(p, finish="origin"))

# ------------------------------------------------------------------ T. i lavori di prova
print("T. I lavori di prova")


def fine_prova(lines):
    """L'ultimo spostamento a vuoto dopo lo spegnimento del laser."""
    i = max(k for k, r in enumerate(lines) if r.startswith("M5"))
    for r in lines[i:]:
        if r.startswith("G0"):
            return dict((a, float(b)) for a, b in re.findall(r"([XY])(-?[\d.]+)", r))
    return None


def prove_di(prof):
    out = {"test materiale": material_test.build(material_test.TestSpec(x0=100.0, y0=80.0), prof).lines,
           "prova della scansione": scan_test.build(scan_test.ScanTestSpec(), prof).lines}
    return out


def t_arrivo(prof, atteso):
    mx, my = prof.to_machine(*atteso)
    r = {}
    for nome, lines in prove_di(prof).items():
        f = fine_prova(lines)
        r[nome] = f is not None and abs(f.get("X", 0.0) - mx) < 1e-3 and abs(f.get("Y", 0.0) - my) < 1e-3
    return r


for nome, kw in PROFILI.items():
    p = profilo("bl", **kw)
    r = t_arrivo(p, p.park_point())
    check(f"T1 {nome}: con il parcheggio «dietro a sinistra» le prove finiscono lì", all(r.values()), r)
    p = profilo("", **kw)
    r = t_arrivo(p, p.home_point(10.0))
    check(f"T2 {nome}: senza parcheggio finiscono vicino a casa, a 10 mm dai bordi (non più nel punto 0,0)", all(r.values()), r)
p = profilo("")
check("T3 il punto di riposo: il parcheggio se c'è, altrimenti casa", p.rest_point() == p.home_point(10.0)
      and profilo("c").rest_point() == (190.5, 152.5) and profilo("br").rest_point() == (371.0, 295.0))
for f in ("material_test", "scan_test", "cook", "relief"):
    src = open(os.path.join(ROOT, "freelasercut", "core", f + ".py"), encoding="utf-8").read()
    check(f"T4 {f}: nessun ritorno fisso nel punto 0,0", "w.rapid(0.0, 0.0)" not in src and "profile.rest_point()" in src)

# ------------------------------------------------------------------ U. la spunta
print("U. La spunta nel pannello Laser")
lp = win.laser
check("U1 c'è, parte spenta, e «torna al punto di partenza» è com'era", lp.finish_park is not None
      and not lp.finish_park.isChecked() and lp.finish_origin.isEnabled() and win.job_options().finish in ("origin", "stay"))
win.profile.park_after_home = ""
lp.finish_park.setChecked(True)
spin(0.05)
check("U2 senza un parcheggio nel profilo non si accende e dice dove sceglierlo", not lp.finish_park.isChecked()
      and lp.park_refused and "Dopo l'homing" in win.statusBar().currentMessage() and win.job_options().finish != "park")
win.profile.park_after_home = "bl"
lp.finish_origin.setChecked(True)
lp.finish_park.setChecked(True)
spin(0.05)
check("U3 con il parcheggio: si accende, «torna al punto di partenza» diventa grigia, il lavoro finisce al parcheggio",
      lp.finish_park.isChecked() and not lp.finish_origin.isEnabled() and win.job_options().finish == "park")
check("U4 la scelta è salvata", str(win.qs.value("finish_park")) == "true")
win.profile.park_after_home = ""
check("U5 tolto il parcheggio dal profilo con la spunta accesa: il lavoro finisce come dice l'altra spunta",
      win.job_options().finish == "origin")
win.profile.park_after_home = "bl"
lp.finish_park.setChecked(False)
spin(0.05)
check("U6 spenta: tutto come prima", lp.finish_origin.isEnabled() and win.job_options().finish == "origin"
      and str(win.qs.value("finish_park")) == "false")
lp.finish_origin.setChecked(False)
check("U7 «resta dov'è» come prima", win.job_options().finish == "stay")
lp.finish_origin.setChecked(True)
frasi = ["A fine lavoro la testa va al parcheggio", "Scegli prima il parcheggio: scheda Macchina → «Dopo l'homing»", "Parcheggio",
         "Collega il laser: per usare questo pulsante il programma deve sapere dov'è la testa",
         "Il test parte da questo angolo del piano: «Partenza» del pannello Laser qui non conta. Il pulsante con il "
         "mirino mette la posizione della testa.",
         "Finito il lavoro la testa va, a laser spento, nel punto scelto nella scheda Macchina → «Dopo l'homing», al posto "
         "di tornare al punto di partenza. Con il rotativo non si muove.",
         "Ci va anche alla fine dei lavori di prova (test materiale e simili) e, con la spunta nel pannello Laser, alla "
         "fine di ogni lavoro."]
for lang in [x for x in i18n.LANGUAGES if x != "it"]:
    d = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    manca = [f for f in frasi if not d.get(f)]
    check(f"U8 {lang}: frasi nuove tradotte", not manca, manca)

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti messi apposta: la prova se ne deve accorgere")


def con_guasto(obj, nome, finto, prova):
    vero = getattr(obj, nome)
    setattr(obj, nome, finto)
    try:
        try:
            return prova()
        except Exception:
            return False
    finally:
        setattr(obj, nome, vero)


check("F0 senza guasti le prove usate qui sotto passano", all(h_segue()) and all(t_arrivo(profilo("bl"), profilo("bl").park_point()).values()))
check("F1 pulsante che tiene la posizione dell'apertura → H4 se ne accorge",
      not all(con_guasto(head_here, "refresh", lambda dialog: getattr(dialog, "head_bed", None), h_segue)))
check("F2 prove che tornano nel punto 0,0 → T1 se ne accorge",
      not all(con_guasto(MachineProfile, "rest_point", lambda self, margin=10.0: (0.0, 0.0),
                         lambda: t_arrivo(profilo("bl"), profilo("bl").park_point()).values())))
vero_park = MachineProfile.park_point


def _park_macchina(self, margin=10.0):
    pt = vero_park(self, margin)
    return None if pt is None else self.to_machine(*pt)  # coordinate macchina al posto di quelle del piano


def p4_invertiti():
    p = profilo("bl", invert_x=True, invert_y=True)
    mx, my = p.to_machine(*vero_park(p))
    nums = dict(re.findall(r"([XY])(-?[\d.]+)", ultimo_g0(righe(p, start_from="absolute", finish="park")) or ""))
    return abs(float(nums.get("X", "nan")) - mx) < 1e-3 and abs(float(nums.get("Y", "nan")) - my) < 1e-3


check("F3 parcheggio dato nelle coordinate sbagliate → P4 (assi invertiti) se ne accorge",
      p4_invertiti() and not con_guasto(MachineProfile, "park_point", _park_macchina, p4_invertiti))

ok = sum(results)
print(f"\n[{UI}] {ok}/{len(results)} controlli superati")
esci(0 if ok == len(results) else 1)
