# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9, Evoluzione2 (via Ale, 30/11): «per arrivare all'origine del disegno da incidere la testa si muoveva
rapidamente, quindi aveva una partenza rapida, e poi cominciava a lavorare normalmente alla velocità impostata».

«Avvicinamento lento al disegno» (scheda Laser, vale per la macchina): la strada dalla posizione della testa fino al
primo tratto acceso va alla velocità scelta (G1 S0 F…); dentro il lavoro gli spostamenti restano G0. Anche nel
Contorno: solo l'andata al primo punto. Con «Spostamenti a vuoto più lenti» acceso vale quello (tutto lento).

(A) profilo; (B) G-code di forme e foto: lento solo prima del primo tratto acceso, laser spento sulla strada, stessi
tratti accesi; spento = identico a prima; (C) Contorno (cavo, laser acceso, K40); (D) finestra: le due caselle nuove
(avvicinamento lento, verifica completa) salvano e arrivano dove servono; (E) guasti voluti.
Uso: python tests/test_v239_avvicinamento.py [classica|banco]
"""
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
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


from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, ImageShape, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

# ------------------------------------------------------------------ A. profilo
p = MachineProfile()
check("A1 di partenza spento: avvicinamento veloce come prima", p.slow_approach is False and p.approach_speed() is None)
p.slow_approach = True
check("A2 acceso: usa la velocità degli spostamenti a vuoto", p.approach_speed() == p.travel_feed == 3000.0)
check("A3 ... senza accendere gli spostamenti lenti dentro il lavoro", p.travel_speed() is None and p.slow_travel is False)
p.travel_feed = 99999.0
check("A4 mai oltre la velocità massima della macchina", p.approach_speed() <= min(p.max_rate_x, p.max_rate_y))
p.travel_feed = 10.0
check("A5 mai sotto 100 mm/min", p.approach_speed() == 100.0)
p.travel_feed, p.slow_travel = 2500.0, True
check("A6 con gli spostamenti lenti accesi vale quella velocità", p.approach_speed() == p.travel_speed() == 2500.0)
p.slow_travel = "true"  # profilo scritto a mano: solo True vale
check("A7 valori strani nel profilo: solo True accende", p.travel_speed() is None and p.approach_speed() == 2500.0)
p.slow_approach = "yes"
check("A8 ... anche per l'avvicinamento", p.approach_speed() is None)
p2 = MachineProfile()
p2.name = "Prova avvicinamento"  # non il profilo che la finestra apre dopo
p2.slow_approach, p2.travel_feed = True, 2100.0
q = MachineProfile.load(p2.save())
check("A9 si salva con il profilo della macchina e si rilegge", q.slow_approach is True and q.approach_speed() == 2100.0)


def doc_forme():
    doc = Document()
    for x, y in ((120, 80), (20, 30), (200, 150)):
        r = RectShape(20, 10)
        r.tf = QTransform.fromTranslate(x, y)
        doc.add(r)
    e = EllipseShape(15, 15)
    e.tf = QTransform.fromTranslate(60, 140)
    doc.add(e)
    return doc


def doc_foto():
    doc = Document()
    a = (np.add.outer(np.arange(60), np.arange(90)) % 255).astype(np.uint8)
    doc.images["i"] = Image.fromarray(a, "L")
    im = ImageShape("i", 30, 20, layer=5)
    im.tf = QTransform.fromTranslate(150, 100)
    doc.add(im)
    cs = doc.layer(5)
    cs.mode = "image"
    cs.dither = "stucki"
    r = RectShape(10, 10)
    r.tf = QTransform.fromTranslate(20, 20)
    doc.add(r)
    return doc


def righe(doc, approach, sf="absolute", slow=False):
    pr = MachineProfile()
    pr.slow_approach, pr.slow_travel = approach, slow
    opts = gcode.JobOptions(start_from=sf)
    if sf == "current":
        opts.current_pos = (250.0, 250.0)
    job = gcode.generate(doc, pr, opts)
    return [l for l in job.lines if l.strip() and not l.lstrip().startswith(";")]


S_RE = re.compile(r"S(-?[\d.]+)")


def prima_accesa(ls):
    """Indice della prima riga di movimento con il laser acceso (S > 0 in vigore, G1)."""
    s, mode = 0.0, None
    for i, l in enumerate(ls):
        u = l.upper()
        m = S_RE.search(u)
        if m:
            s = float(m.group(1))
        g = re.findall(r"G(\d+)", u)
        if "0" in g:
            mode = 0
        elif "1" in g:
            mode = 1
        if mode == 1 and s > 0 and re.search(r"[XY]", u) and not u.startswith(("G53", "G10", "G92")):
            return i
    return None


def strade(ls, a, b):
    """Spostamenti fra le righe a e b: [(riga, «G0» o «G1 F…»)]."""
    out = []
    for l in ls[a:b]:
        u = l.upper()
        if re.search(r"[XY]", u) and not u.startswith(("G10", "G92")):
            out.append(l)
    return out


def bruciato(ls):
    pv = gcode_preview.parse(ls)
    return sorted((round(s[0], 3), round(s[1], 3), round(s[2], 3), round(s[3], 3)) for s in pv.segs
                  if len(s) > 4 and s[4] > 0)


for nome, fdoc in (("forme", doc_forme), ("foto", doc_foto)):
    for sf in ("absolute", "current"):
        off, on = righe(fdoc(), False, sf), righe(fdoc(), True, sf)
        k_on = prima_accesa(on)
        k_off = prima_accesa(off)
        prima = strade(on, 0, k_on)
        # 1.0: il lavoro finisce all'ultimo M5; quello che resta è il ritorno della testa, che ora va piano anche lui
        f_on, f_off = (max(i for i, l in enumerate(x) if l.startswith("M5")) for x in (on, off))
        dopo_g0_on = sum(1 for l in on[k_on:f_on] if l.upper().startswith("G0 "))
        dopo_g0_off = sum(1 for l in off[k_off:f_off] if l.upper().startswith("G0 "))
        check(f"B1 {nome}/{sf}: prima del primo tratto acceso nessun G0", prima and
              not any(l.upper().startswith("G0") for l in prima), prima[:4])
        check(f"B2 {nome}/{sf}: la strada fino al disegno va a 3000 mm/min, laser spento",
              any("F3000" in l for l in prima) and all(("S" not in l.upper()) or "S0" in l.upper().replace(" ", "")
                                                        for l in prima), prima[:4])
        check(f"B3 {nome}/{sf}: dentro il lavoro gli spostamenti restano veloci (stessi G0 di prima)",
              dopo_g0_on == dopo_g0_off and (dopo_g0_on > 0 or nome == "forme" and sf == "current"),
              (dopo_g0_on, dopo_g0_off))
        check(f"B4 {nome}/{sf}: stessi tratti accesi di prima", bruciato(on) == bruciato(off))
        check(f"B5 {nome}/{sf}: dopo il primo tratto acceso niente F3000 (non è rimasto lento)",
              not any("F3000" in l for l in on[k_on:f_on]))
        ritorno = strade(on, f_on, len(on))
        check(f"B5b {nome}/{sf}: 1.0, il ritorno a fine lavoro è lento e a laser spento", len(ritorno) == 1
              and "F3000" in ritorno[0] and not ritorno[0].startswith("G0") and not re.search(r"S0*[1-9]", ritorno[0]),
              ritorno)
        check(f"B6 {nome}/{sf}: spento = G-code di prima, riga per riga", off == righe(fdoc(), False, sf))
        if nome == "forme" and sf == "absolute":
            print("    " + " | ".join(on[5:11]), flush=True)
slow = righe(doc_forme(), True, "absolute", slow=True)
check("B7 con gli spostamenti lenti accesi: tutto lento come prima (nessun G0)",
      not any(l.upper().startswith("G0 ") for l in slow) and slow == righe(doc_forme(), False, "absolute", slow=True))

# ------------------------------------------------------------------ C. Contorno
from freelasercut.grbl import K40_PORT, GrblController  # noqa: E402

c = GrblController()
sent = []
c.send_line = lambda line, *a, **k: sent.append(line)
pts = [(10.0, 10.0), (60.0, 10.0), (60.0, 40.0), (10.0, 10.0)]


def giro(**kw):
    sent.clear()
    c.frame_path(pts, 6000, kw.pop("laser", 0.0), 1000.0, **kw)
    return list(sent)


off = giro()
on = giro(approach_feed=2000.0)
check("C1 cavo, laser spento: solo l'andata al primo punto più lenta",
      on[0].endswith("F2000") and on[1:] == off[1:] and off[0].endswith("F6000"), on[:2])
on = giro(laser=1.0, approach_feed=2000.0)
off = giro(laser=1.0)
check("C2 col puntino: andata G1 S0 a 2000, laser acceso solo dopo", on[0].startswith("G53 G1") and "S0" in on[0]
      and on[0].endswith("F2000") and on[1].startswith("M3") and on[1:] == off[1:] and off[0].startswith("G53 G0"),
      on[:2])
c.port = K40_PORT
on, off = giro(approach_feed=2000.0), giro()
check("C3 K40: andata G1 S0 a 2000 invece dello spostamento veloce, il resto uguale",
      on[1].startswith("G53 G1") and on[1].endswith("S0 F2000") and off[1].startswith("G53 G0") and on[2:] == off[2:],
      on[:3])
on = giro(travel_feed=1500.0)
check("C4 K40 con spostamenti lenti: anche l'andata lenta (prima era veloce)", on[1].endswith("S0 F1500"), on[:3])
c.port = None
on = giro(travel_feed=1500.0, approach_feed=2000.0)
check("C5 spostamenti lenti e avvicinamento insieme: vale la velocità degli spostamenti lenti",
      all(l.endswith("F1500") for l in on), on)

# ------------------------------------------------------------------ D. finestra
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
lp = w.laser
check("D1 casella «Avvicinamento lento al disegno» spenta all'inizio", hasattr(lp, "slow_approach")
      and not lp.slow_approach.isChecked() and not lp.travel_feed.isEnabled())
lp.travel_feed.setValue(2200.0)
lp.slow_approach.setChecked(True)
check("D2 accesa: nel profilo della macchina, velocità modificabile, spostamenti lenti restano spenti",
      w.profile.slow_approach is True and w.profile.approach_speed() == 2200.0 and lp.travel_feed.isEnabled()
      and w.profile.slow_travel is False)
check("D3 il messaggio lo dice", "Avvicinamento" in w.statusBar().currentMessage(), w.statusBar().currentMessage())
lp.slow_approach.setChecked(False)
check("D4 spenta: velocità non modificabile, profilo aggiornato", w.profile.slow_approach is False
      and not lp.travel_feed.isEnabled())
check("D5 «Verifica completa» spenta all'inizio: verifica rapida", hasattr(lp, "verify_full")
      and not lp.verify_full.isChecked() and w.ctl.check_full is False)
lp.verify_full.setChecked(True)
check("D6 accesa: il controllo della scheda fa la verifica completa", w.ctl.check_full is True)
lp.verify_full.setChecked(False)
check("D7 spenta: di nuovo rapida", w.ctl.check_full is False)
lp.verify_first.setChecked(False)
check("D8 senza verifica la casella della verifica completa non si usa", not lp.verify_full.isEnabled())
lp.verify_first.setChecked(True)
check("D9 e torna usabile", lp.verify_full.isEnabled())
from freelasercut.i18n import tr  # noqa: E402

check("D10 suggerimenti scritti", len(lp.slow_approach.toolTip()) > 40 and len(lp.verify_full.toolTip()) > 40)

# ------------------------------------------------------------------ E. guasti voluti
import freelasercut.core.gcode as GC  # noqa: E402

orig = GC._Writer.rapid


def rapida_sempre_lenta(self, bx, by):  # guasto: lento anche dopo il primo tratto acceso
    if self.approach_feed:
        return self.feed(bx, by, 0.0, self.approach_feed)
    return orig(self, bx, by)


GC._Writer.rapid = rapida_sempre_lenta
ls = righe(doc_forme(), True)
k = prima_accesa(ls)
check("E1 guasto voluto «sempre lento»: B5 se ne accorge", any("F3000" in l for l in ls[k:]))


def rapida_accesa(self, bx, by):  # guasto: strada lenta ma col laser alla potenza di prima
    if self.approach_feed and self.cut == 0.0:
        return self.feed(bx, by, 10.0, self.approach_feed)
    return orig(self, bx, by)


GC._Writer.rapid = rapida_accesa
ls = righe(doc_forme(), True)
check("E2 guasto voluto «strada col laser acceso»: B4 se ne accorge", bruciato(ls) != bruciato(righe(doc_forme(), False)))
GC._Writer.rapid = orig

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
