# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.10 → 0.23.11 (Ale, 1/12 18:44): «aprendo l'anteprima, a zone vietate già inserite, i percorsi di anteprima
non ne tengono conto. L'anteprima deve essere sempre legata alla realtà del progetto, fai in modo che questi errori
non accadano!». Nella 0.23.10 i giri intorno alle zone erano solo sopra il piano: la finestra «Anteprima…» (Alt+P)
mostrava ancora i trasferimenti dritti dentro le zone, con tempi e lunghezze di un percorso che la testa non fa.

Ora ogni anteprima passa da una sola funzione (zone_ui.reale → grbl.zone_preview → zona.controlla, lo stesso
calcolo di quando il lavoro parte) e gcode_preview.con_strade mette le strade vere al posto dei trasferimenti.
Questa prova controlla, sulla GEOMETRIA (nessun trasferimento dentro una zona), ogni via d'ingresso:
- A finestra «Anteprima…» dopo la preparazione: niente tratti dentro la zona, zone e strade disegnate, nota, tempi e
  lunghezze del percorso vero, «Parti da qui» ancora allineato alle righe;
- B anteprima sul piano dopo la preparazione;
- C zone cambiate con l'anteprima aperta sul piano: si rifà subito;
- D lavoro che non partirebbe: la finestra lo dice in rosso;
- E partenza dalla testa senza macchina collegata: nota che lo spiega, niente strade inventate;
- F G-code da file; G test dei materiali (lavoro esterno);
- H con la macchina (simulatore) collegata e la testa spostata (coordinate di lavoro ≠ macchina);
- R regola sul codice: nessuna anteprima nuova può nascere fuori dalle funzioni che passano da zone_ui.reale;
- X guasti voluti.
Uso: python tests/test_v2310_zone_anteprima_vera.py [classica|banco]
"""
import os
import re
import sys
import tempfile
import time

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


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: QMessageBox.Yes

from freelasercut import gcode_preview  # noqa: E402
from freelasercut.core import zona as Z  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.theme import C  # noqa: E402
from freelasercut.ui import dialogs, main_window, zone_ui  # noqa: E402


def spin(t=0.1):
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


VISTE = []


class FintaAnteprima(dialogs.PreviewDialog):
    """La finestra vera, costruita davvero; exec non aspetta la persona."""

    def exec(self):
        VISTE.append(self)
        return 0


main_window.PreviewDialog = FintaAnteprima
w = main_window.MainWindow()
w.resize(1300, 850)
w.show()
spin(0.3)
p, cv = w.profile, w.canvas
SUL_PIANO = []
_vero_set = cv.set_preview
cv.set_preview = lambda pv, off=(0.0, 0.0), note="": (SUL_PIANO.append((pv, off)), _vero_set(pv, off, note))[1]


def zona_muro(y0=60, h=100):
    p.zones = [{"forma": "rett", "x": 150, "y": y0, "w": 20, "h": h, "nome": "muro"}]
    w._zg_cache = None


def poli():
    """Le zone vietate sul piano, con l'ingombro della testa: i trasferimenti veri non ci entrano."""
    return [[p.frame_to_plane(x, y) for x, y in Z.poligono(z)] for z in Z.pulisci(p.zones) if not z.get("spenta")]


def dentro(pv, dx=0.0, dy=0.0):
    """Quanti trasferimenti dell'anteprima (spostata di dx, dy sul piano) attraversano una zona."""
    n = 0
    for s in pv.segs:
        if s[5] == 0:
            a, b = (s[0] + dx, s[1] + dy), (s[2] + dx, s[3] + dy)
            n += any(Z.taglia(q, a, b) for q in poli())
    return n


zona_muro()
a = RectShape(20, 20)
a.tf.translate(50, 100)
b = RectShape(20, 20)
b.tf.translate(250, 100)
w.editor.add([a, b])
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))

# ------------------------------------------------------------------ A: finestra «Anteprima…»
job = w.build_job()
VISTE.clear()
w.preview_job()
check("A0 la finestra «Anteprima…» si apre", len(VISTE) == 1)
dlg = VISTE[-1]
grezza = gcode_preview.parse(job.lines, profile=p)
ox, oy = w._preview_offset(job)
check("A1 nel lavoro com'è scritto i trasferimenti passano dentro la zona (il caso di Ale)", dentro(grezza, ox, oy) > 0)
check("A2 nella finestra nessun trasferimento passa dentro la zona", dentro(dlg.pv) == 0, dentro(dlg.pv))
check("A3 le strade vere ci sono e sono evidenziate (viola)", len(dlg.pv.strade) == 2 and len(dlg.strade_items) == 2,
      (len(dlg.pv.strade), len(dlg.strade_items)))
check("A4 la zona è disegnata nella finestra", len(dlg.zone_items) == 1)
check("A5 la nota dice che il percorso è quello vero", "Percorso vero" in dlg.zone_note.text()
      and dlg.zone_note.isVisibleTo(dlg), dlg.zone_note.text())
check("A6 tempi e lunghezze sono del percorso vero (trasferimenti più lunghi, tempo non minore)",
      dlg.pv.travel_len > grezza.travel_len + 1 and dlg.pv.seconds >= grezza.seconds, (dlg.pv.travel_len, grezza.travel_len))
check("A7 l'incisione non cambia (stessa lunghezza incisa)", abs(dlg.pv.cut_len - grezza.cut_len) < 1e-6)
check("A8 «Parti da qui» resta allineato: una riga del G-code per ogni movimento, righe in ordine",
      len(dlg.pv.seg_line) == len(dlg.pv.segs) and all(int(x) <= int(y) for x, y in zip(dlg.pv.seg_line, dlg.pv.seg_line[1:])))
check("A9 il percorso è continuo (ogni movimento parte dove finisce il precedente)",
      all(abs(s0[2] - s1[0]) < 1e-6 and abs(s0[3] - s1[1]) < 1e-6 for s0, s1 in zip(dlg.pv.segs, dlg.pv.segs[1:])))
check("A10 l'anteprima salvata del lavoro resta quella di prima (si ricalcola con le zone di adesso)",
      w.job_preview is not None and not getattr(w.job_preview, "strade", []))

# ------------------------------------------------------------------ B: piano
SUL_PIANO.clear()
w.build_job()
spin(0.1)
check("B1 sul piano: anteprima con il percorso vero", SUL_PIANO and dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) == 0,
      dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) if SUL_PIANO else None)
check("B2 sul piano anche le strade evidenziate", len(cv.zone_path) == 2)

# ------------------------------------------------------------------ C: zone cambiate con l'anteprima aperta
n = len(SUL_PIANO)
zona_muro(30, 140)
zone_ui.salva(w, zone_ui.zone_attive(w))  # come fa la finestra delle zone
spin(0.1)
check("C1 cambiata la zona: l'anteprima sul piano si rifà subito", len(SUL_PIANO) == n + 1
      and dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) == 0)
zs = zone_ui.zone_attive(w)
zone_ui.metti(w, [(dict(zs[0][0], x=zs[0][0]["x"] + 5), zs[0][1])], True)
spin(0.1)
check("C2 zona spostata con il mouse (metti): si rifà anche così", len(SUL_PIANO) == n + 2
      and dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) == 0)
p.zones = []
w._zg_cache = None
zone_ui.salva(w, [])
spin(0.1)
check("C3 tolte le zone: l'anteprima torna quella del lavoro com'è", len(SUL_PIANO) == n + 3
      and not getattr(SUL_PIANO[-1][0], "strade", []) and cv.zone_path == [])
zona_muro()
zone_ui.salva(w, zone_ui.zone_attive(w))

# ------------------------------------------------------------------ D: lavoro che non partirebbe
c = RectShape(10, 10)
c.tf.translate(155, 100)  # dentro la zona
w.editor.add([c])
VISTE.clear()
w.preview_job()
d = VISTE[-1]
check("D1 un tratto da incidere dentro la zona: la finestra dice in rosso che il lavoro non parte",
      d.pv.zone_rifiuto and "non parte" in d.zone_note.text() and C["danger"] in d.zone_note.styleSheet(),
      (d.zone_note.text(), d.zone_note.styleSheet()))
w.editor.doc.shapes.remove(c)
w.editor.changed.emit() if hasattr(w.editor, "changed") else None

# ------------------------------------------------------------------ E: partenza dalla testa, niente macchina
# senza macchina la preparazione con la partenza dalla testa non si fa: si prende un lavoro e lo si segna così
je = w.build_job()
je.zone_assoluto = False
VISTE.clear()
w.preview_job(je)
e = VISTE[-1]
check("E1 partenza dalla testa senza macchina collegata: nota che lo spiega, nessuna strada inventata",
      "collegata" in e.zone_note.text() and not e.pv.strade, e.zone_note.text())
je.zone_assoluto = True

# ------------------------------------------------------------------ F: G-code da file
job = w.build_job()
path = os.path.join(TMP, "lavoro.gcode")
with open(path, "w") as fh:
    fh.write("\n".join(job.lines) + "\n")
SUL_PIANO.clear()
w.run_gcode_file(path)
spin(0.1)
check("F1 G-code da file: anteprima sul piano con il percorso vero", SUL_PIANO
      and dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) == 0 and SUL_PIANO[-1][0].strade)

# ------------------------------------------------------------------ G: lavoro esterno (test dei materiali)
SUL_PIANO.clear()
job.zone_assoluto = True
w.show_external_job(job)
check("G1 lavoro esterno: anteprima sul piano con il percorso vero", SUL_PIANO
      and dentro(SUL_PIANO[-1][0], *SUL_PIANO[-1][1]) == 0)

# ------------------------------------------------------------------ H: macchina collegata, testa spostata
c_ = w.ctl
c_.connect_port(SIM_PORT)
c_.sim.speedup = 50
until(lambda: c_.board_settings.get(130) is not None)
c_.home()
until(lambda: c_.homed_once and c_.homed and c_.last_status.get("state") == "Idle", 30)
c_.send_line("G0 X40 Y40")
until(lambda: c_.last_status.get("state") == "Idle", 10)
spin(0.3)
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("current"))
VISTE.clear()
job = w.build_job()
w.preview_job()
h = VISTE[-1]
check("H1 testa spostata, partenza dalla testa: nella finestra nessun trasferimento dentro la zona", dentro(h.pv) == 0,
      (dentro(h.pv), h.zone_note.text()))
info = c_.zone_preview(job.lines)
check("H2 le strade dell'anteprima sono quelle che il controllo farebbe partire", info is not None
      and len(h.pv.strade) == len(info["strade"]), (len(h.pv.strade), info))
w.laser.start_from.setCurrentIndex(w.laser.start_from.findData("absolute"))
c_.disconnect_port()
spin(0.2)

# ------------------------------------------------------------------ R: regola sul codice
UI_DIR = os.path.join(ROOT, "freelasercut", "ui")
AMMESSE = {"mostra_anteprima", "rinfresca_anteprima", "preview_job"}
fuori = []
for fn in sorted(os.listdir(UI_DIR)):
    if not fn.endswith(".py"):
        continue
    src = open(os.path.join(UI_DIR, fn), encoding="utf-8").read()
    funz = None
    for line in src.splitlines():
        m = re.match(r"\s*def (\w+)\(", line)
        if m:
            funz = m.group(1)
        if re.search(r"canvas\.set_preview\(|\bPreviewDialog\(", line) and "class PreviewDialog" not in line:
            if funz not in AMMESSE:
                fuori.append(f"{fn}:{funz}: {line.strip()}")
check("R1 nel codice ogni anteprima nasce solo dalle funzioni che passano dal percorso vero", not fuori, fuori)
mw = open(os.path.join(UI_DIR, "main_window.py"), encoding="utf-8").read()
blocco = mw[mw.index("    def preview_job("):mw.index("PreviewDialog(", mw.index("    def preview_job("))]
check("R2 «Anteprima…» chiama anteprima_reale prima di aprire la finestra", "anteprima_reale(" in blocco)
for nome in ("mostra_anteprima", "rinfresca_anteprima"):
    corpo = mw[mw.index(f"    def {nome}("):mw.index("\n    def ", mw.index(f"    def {nome}(") + 10)]
    check(f"R3 {nome} passa da zone_ui.reale", "zone_ui.reale(" in corpo)

# ------------------------------------------------------------------ X: guasti voluti
vera = zone_ui.reale
zone_ui.reale = lambda win, lines, pv, *a, **k: (pv, [])
VISTE.clear()
w.preview_job()
check("X1 guasto voluto «anteprima com'è scritta»: A2 se ne accorgerebbe", dentro(VISTE[-1].pv) > 0)
zone_ui.reale = vera
job = w.build_job()
pv0 = gcode_preview.parse(job.lines, profile=p)
info = w.ctl.zone_preview(job.lines)
storte = [(k, [(x + 3.0, y) for x, y in pts[:-1]] + [pts[-1]], riga) for k, pts, riga in info["strade"]]
q = gcode_preview.con_strade(pv0, storte, p)
check("X2 strade che non tornano con il lavoro (spostamento diverso fra partenza e arrivo): non si inventano",
      q.saltate == len(storte) and not q.strade)
vera_cs = gcode_preview.con_strade
gcode_preview.con_strade = lambda pv, strade, profile=None: (setattr(pv, "saltate", 1) or pv)
VISTE.clear()
w.preview_job()
check("X3 se una strada non si può mostrare, la finestra lo dice", "non si è potuta" in VISTE[-1].zone_note.text(),
      VISTE[-1].zone_note.text())
gcode_preview.con_strade = vera_cs

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
