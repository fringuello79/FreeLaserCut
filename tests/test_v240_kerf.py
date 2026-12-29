# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0: Test del kerf (in prova).

A conti: kerf noto -> misure -> kerf ritrovato, scala della macchina a parte, X e Y diversi, valori assurdi;
B lavoro: identico a quello di un quadrato disegnato a mano con la compensazione a zero, progetto intatto;
C giro completo: si taglia con un raggio largo k (sul G-code), si misurano pezzo e foro, si usa il kerf e il pezzo dopo
esce a misura; D finestra: nascosta senza password, niente scritto senza clic, Annulla; X guasti voluti.
Uso: python tests/test_v240_kerf.py [banco]
"""
import os
import re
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
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from _uscita import esci  # noqa: E402
from freelasercut import admin  # noqa: E402
from freelasercut.core import gcode, kerf_test as KT  # noqa: E402
from freelasercut.core.document import Document, PathShape, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import dialogs_kerf  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{os.environ['FLC_UI']}] " + name, "" if cond else info, flush=True)


# ---------------------------------------------------------------- A
for L, kx, ky, sx, sy in ((20, .15, .15, 0, 0), (20, .08, .2, 0, 0), (40, .3, .3, .003, -.002), (60, .05, .06, .004, .004)):
    m = KT.calcola(L, L * (1 + sx) - kx, L * (1 + sy) - ky, L * (1 + sx) + kx, L * (1 + sy) + ky)
    check(f"A kerf X {kx} Y {ky}, scala {sx * 100:+.1f}/{sy * 100:+.1f} %: ritrovati entro 0,001", m.ok
          and abs(m.kerf_x - kx) < 1e-3 and abs(m.kerf_y - ky) < 1e-3 and abs(m.kerf - (kx + ky) / 2) < 1e-3
          and abs(m.scala_x - sx) < 1e-5 and abs(m.scala_y - sy) < 1e-5, m)
check("A raggio ovale: detto solo oltre l'errore del calibro", KT.calcola(20, 19.92, 19.8, 20.08, 20.2).ovale
      and not KT.calcola(20, 19.9, 19.85, 20.1, 20.15).ovale)
for nome, a, err in (("misure mancanti", (20, 0, 19, 20, 20), "manca"), ("misura non numerica", (20, "x", 19, 20, 20), "manca"),
                     ("NaN", (20, float("nan"), 19, 20, 20), "manca"),
                     ("pezzo e foro scambiati", (20, 20.1, 20.1, 19.9, 19.9), "pezzo_foro"),
                     ("scambiati solo in Y", (20, 19.9, 20.1, 20.1, 19.9), "pezzo_foro"),
                     ("taglio largo 1,5 mm", (20, 18.5, 18.5, 21.5, 21.5), "troppo"),
                     ("macchina fuori dell'1 %", (20, 20.1, 20.1, 20.3, 20.3), "scala"),
                     ("misurato un altro quadrato", (20, 24.9, 24.9, 25.1, 25.1), "scala")):
    m = KT.calcola(*a)
    check(f"A {nome}: non si usa", not m.ok and err in m.errori, m)
check("A lato: 20 mm, 5 volte lo spessore sui grossi, valori strani", [KT.lato(x) for x in (3, 4, 6, 6.1, 0, None, float("nan"))]
      == [20, 20, 30, 31, 20, 20, 20], [KT.lato(x) for x in (3, 4, 6, 6.1, 0, None, float("nan"))])

# ---------------------------------------------------------------- B
prof = MachineProfile()
doc = Document()
cs = doc.layer(3)
cs.mode, cs.speed, cs.power_max, cs.passes, cs.kerf, cs.tabs, cs.perforate = "line", 420.0, 88.0, 2, 0.3, True, True
doc.shapes.append(RectShape(50, 50, layer=3))
prima = (len(doc.shapes), cs.kerf, cs.tabs, cs.perforate)
opts = gcode.JobOptions(start_from="current", current_pos=(200, 200), only_ids={"x"})
job = KT.lavoro(doc, 3, prof, opts, 30, 40, 20)


def pulito(lines):
    return [l for l in lines if not l.startswith(";")]


a_mano = Document()
a_mano.layers[3] = cs2 = __import__("copy").deepcopy(cs)
cs2.kerf, cs2.tabs, cs2.perforate = 0.0, False, False
a_mano.shapes.append(PathShape(KT.contorno(30, 40, 20), layer=3))
job2 = gcode.generate(a_mano, prof, gcode.JobOptions(start_from="absolute", name="test-kerf"))
check("B il G-code è quello di un quadrato disegnato a mano senza compensazione", pulito(job.lines) == pulito(job2.lines)
      and len(job.lines) > 5, (len(job.lines), len(job2.lines)))
check("B potenza, velocità e passate del livello", any("F420" in l for l in job.lines) and any("S880" in l for l in job.lines)
      and job.layers and job.layers[0].cut_mm > 2 * 74, [l for l in job.lines if "S" in l][:4])
check("B il progetto aperto non cambia", (len(doc.shapes), cs.kerf, cs.tabs, cs.perforate) == prima)
check("B le opzioni della finestra non cambiano", opts.start_from == "current" and opts.only_ids == {"x"})
check("B fuori dal piano: il lavoro lo dice", bool(KT.lavoro(doc, 3, prof, opts, 440, 40, 20).warnings))
doc.layer(0).mode = "fill"
doc.layer(5).mode = "line"
check("B livelli proposti: solo quelli in Linea, prima quello usato", [c.index for c in KT.livelli(doc)][0] == 3
      and 0 not in [c.index for c in KT.livelli(doc)])


# ---------------------------------------------------------------- C
def ingombro(lines):
    """Il percorso acceso: (x0, y0, x1, y1), in coordinate macchina."""
    x = y = 0.0
    on, modo, xs, ys = False, "0", [], []
    for l in lines:
        g = re.search(r"\bG([01])(?!\d)", l)
        modo = g.group(1) if g else modo  # G0/G1 restano validi per le righe dopo
        s = re.search(r"S(\d+)", l)
        if s:
            on = int(s.group(1)) > 0
        nx, ny = re.search(r"X(-?[\d.]+)", l), re.search(r"Y(-?[\d.]+)", l)
        px, py = x, y
        x, y = float(nx.group(1)) if nx else x, float(ny.group(1)) if ny else y
        if modo == "1" and on and (nx or ny):
            xs += [px, x]
            ys += [py, y]
    return min(xs), min(ys), max(xs), max(ys)


for k in (0.08, 0.2, 0.45):
    cs.kerf, cs.tabs, cs.perforate = 0.0, False, False
    b = ingombro(pulito(KT.lavoro(doc, 3, prof, opts, 30, 40, 20).lines))
    lx, ly = b[2] - b[0], b[3] - b[1]
    m = KT.calcola(20, lx - k, ly - k, lx + k, ly + k)  # il raggio toglie k/2 per parte
    check(f"C raggio largo {k}: il test trova {k}", m.ok and abs(m.kerf - k) < 0.002, m)
    d = Document()
    d.layers[3] = c = __import__("copy").deepcopy(cs)
    c.kerf = m.kerf
    q = RectShape(33, 27, layer=3)
    q.set_transform(__import__("PySide6.QtGui", fromlist=["QTransform"]).QTransform.fromTranslate(60, 60))
    d.shapes.append(q)
    b = ingombro(pulito(gcode.generate(d, prof, gcode.JobOptions()).lines))
    check("C con quel kerf nel livello un pezzo da 33 × 27 esce 33 × 27", abs(b[2] - b[0] - k - 33) < 0.005
          and abs(b[3] - b[1] - k - 27) < 0.005, (b[2] - b[0] - k, b[3] - b[1] - k))

# ---------------------------------------------------------------- D
w = MainWindow()
w.show()
app.processEvents()
if not admin.unlocked(w.qs):
    check("D senza la password il comando non si vede e non si apre", not w.acts["kerf_test"].isVisible() and w.kerf_dialog() is None)
w.qs.setValue(admin.KEY, True)
vero = admin.unlocked
admin.unlocked = lambda qs=None: True
w.editor.doc.layer(2).mode = "line"
w.editor.doc.layer(2).kerf = 0.0
dlg = w.kerf_dialog()
check("D con la password si apre, e una finestra sola", dlg is not None and w.kerf_dialog() is dlg)
dlg.livello.setCurrentIndex(dlg.livello.findData(2))
mandati = []
dlg.action.disconnect()
dlg.action.connect(lambda k, j: mandati.append((k, j)))
dlg._emit("start")
check("D «Avvia il test» manda un lavoro senza avvisi", mandati and mandati[0][0] == "start" and mandati[0][1].lines, mandati)
check("D senza misure «Usa nel livello» è spento", not dlg.b_usa.isEnabled())
for s, v in ((dlg.px, 19.8), (dlg.py, 19.8), (dlg.fx, 20.2), (dlg.fy, 20.2)):
    s.setValue(v)
check("D il risultato si legge e niente è ancora scritto", "0.20" in dlg.esito.text() and dlg.b_usa.isEnabled()
      and w.editor.doc.layer(2).kerf == 0.0, dlg.esito.text())
n = w.editor.doc.layer(2)
dlg.b_usa.click()
check("D dopo «Usa nel livello» dice che vale solo in questo progetto e come averla sempre",
      "solo in questo progetto" in dlg.esito.text() and "progetti nuovi" in dlg.esito.text(), dlg.esito.text())
check("D «Usa nel livello» scrive 0,2 nel livello scelto e in nessun altro", w.editor.doc.layer(2).kerf == 0.2
      and all(c.kerf == 0 for i, c in w.editor.doc.layers.items() if i != 2), {i: c.kerf for i, c in w.editor.doc.layers.items()})
w.editor.undo()
check("D un Annulla lo toglie", w.editor.doc.layer(2).kerf == 0.0, w.editor.doc.layer(2).kerf)
w.editor.doc.layer(2).speed += 100
dlg._misura()
check("D valori del livello cambiati dopo il test: avvisa", "cambiati dopo il test" in dlg.esito.text(), dlg.esito.text())
dlg.fx.setValue(19.0)
check("D misure impossibili: spiega e non lascia usare", not dlg.b_usa.isEnabled() and "scambiato" in dlg.esito.text()
      and dlg.usa() is False, dlg.esito.text())
for c in w.editor.doc.layers.values():
    c.mode = "fill"
dlg._riempi()
dlg._cambia()
check("D nessun livello in Linea: lo dice e non parte", not dlg.b_start.isEnabled() and "Linea" in dlg.info.text())
dlg.grab()
dlg.close()
admin.unlocked = vero

# ---------------------------------------------------------------- X
cs.kerf = 0.3
vera = KT.documento


def sbagliata(doc_, i, x, y, L):
    d = vera(doc_, i, x, y, L)
    d.layers[i].kerf = doc_.layer(i).kerf  # guasto: la compensazione resta accesa
    return d


KT.documento = sbagliata
b = ingombro(pulito(KT.lavoro(doc, 3, prof, opts, 30, 40, 20).lines))
KT.documento = vera
check("X guasto voluto: compensazione accesa nel test, il quadrato non è più di 20 mm", abs(b[2] - b[0] - 20) > 0.2, b)
m = KT.calcola(20, 19.9 + 0.06, 19.9 + 0.06, 20.1 + 0.06, 20.1 + 0.06)
check("X la scala non finisce nel kerf (0,06 mm in più su pezzo e foro)", abs(m.kerf - 0.1) < 1e-9 and m.scala_x > 0.002)

print(f"{sum(results)}/{len(results)} superati")
w.editor.dirty = False
esci(0 if all(results) else 1)
