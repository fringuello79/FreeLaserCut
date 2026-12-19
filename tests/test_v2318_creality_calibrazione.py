# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18 (studio del Falcon A1, 17/12, punto G): promemoria nella calibrazione delle telecamere per i
Creality Falcon A1 (10 W) e A1 Pro (20 W), macchine chiuse con la camera nel coperchio. Solo testo, nessun movimento.

Fonti dei testi: wiki Creality (laser che non emette, FAQ A1 Pro, calibrazione della camera), manuale A1 V1.1 (area
381 × 305), manuale A1 Pro p. 14 (358 × 268).
G1 riconoscimento: modello del profilo, oppure scheda letta (CV40-MASTER, A1 Pro Laser Master) a profilo rinominato;
   niente con un Longer o con un profilo generico.
G2 la riga c'è nella finestra solo per queste macchine; righe giuste per A1 e A1 Pro; pulsante «Apri la scheda Macchina»
   solo con l'area diversa da quella del modello (tolleranza 6 mm: la scheda dell'A1 Pro dice 363 × 273).
G3 testi tradotti in tutte le lingue.   G4 nessun cambiamento alla procedura: nessuna riga alla scheda, stessi passi.
F  guasti voluti: riconoscimento dalla scheda tolto, area non controllata.
Uso: python tests/test_v2318_creality_calibrazione.py [banco]
"""
import ast
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = sys.argv[1] if len(sys.argv) > 1 else "classica"
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import dialogs_calibrazione as dc  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402
from _uscita import esci  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


class Ctl:
    def __init__(self, info=()):
        self.board_info = list(info)


A1_INFO = ["[VER:1.1f.20220810:]", "[OPT:VcHL,127,65536]", "[software versions: CV40-MASTER-Release V1.0.6 20250306-1455]"]
PRO_INFO = ["[VER:1.1f.20231005:]", "[FIRMWARE:grblHAL]", "[BOARD:A1 Pro Laser Master]", "[KINEMATICS:CoreXY v2.02]"]


def prof(model, bx, by, name=None):
    return MachineProfile(name=name or model, model=model, bed_x=bx, bed_y=by)


# ====================================================================== G1 riconoscimento
print("--- G1 riconoscimento")
casi = [("modello Falcon A1 10W", prof("Creality Falcon A1 10W", 381, 305), Ctl(), "A1"),
        ("modello Falcon A1 Pro 20W", prof("Creality Falcon A1 Pro 20W", 358, 268), Ctl(), "A1 Pro"),
        ("profilo rinominato «Il mio laser», scheda CV40-MASTER", prof("Il mio laser", 381, 305), Ctl(A1_INFO), "A1"),
        ("profilo rinominato, scheda A1 Pro Laser Master", prof("Laser GRBL", 363, 273), Ctl(PRO_INFO), "A1 Pro"),
        ("Longer B1 40W", prof("Longer B1 40W", 400, 400), Ctl(["[VER:1.1h]", "[LGT B1 V1.2]"]), None),
        ("profilo generico senza scheda", prof("Laser GRBL", 300, 300), Ctl(), None),
        ("Falcon A1C (CV40MINI): fuori finché non abbiamo i suoi dati", prof("Laser GRBL", 300, 300),
         Ctl(["[software versions: CV40MINI-Release]"]), None)]
for label, p, c, atteso in casi:
    got = dc.creality_chiusa(p, c)
    check(f"G1 {label} → {atteso}", got == atteso, got)

# ====================================================================== G2 nella finestra
print("--- G2 nella finestra della calibrazione")
w = MainWindow()
w.resize(1500, 950)
w.show()
spin(0.3)
sent = []
orig_send = w.ctl.send_line
w.ctl.send_line = lambda line, *a, **k: (sent.append(line), orig_send(line, *a, **k))[1]


def apri(p, info=()):
    w.set_active_profile(p)
    w.ctl.board_info = list(info)
    spin(0.1)
    d = dc.apri(w, "alto")
    d.aggiorna()
    spin(0.1)
    return d


d = apri(prof("Longer B1 40W", 400, 400))
passi_longer = [(x.titolo.text(), x.nota.text()) for x in (d.a1, d.a2, d.a3, d.a4)]
check("G2 Longer: nessuna riga per le Creality", not d.creality.isVisible())
d = apri(prof("Creality Falcon A1 10W", 381, 305))
t = d.creality_txt.text()
check("G2 Falcon A1: la riga c'è, con coperchio, cartone, luci e area 381 × 305", d.creality.isVisible()
      and "coperchio e sportello chiusi" in t and "nido d'ape" in t and "381 × 305" in t, t[:120])
check("G2 Falcon A1: niente righe dell'A1 Pro (allarme fiamma, autofocus)", "fiamma" not in t and "autofocus" not in t)
check("G2 Falcon A1 con l'area giusta: niente pulsante della scheda Macchina", not d.b_creality_area.isVisible())
passi_a1 = [(x.titolo.text(), x.nota.text()) for x in (d.a1, d.a2, d.a3, d.a4)]
d = apri(prof("Creality Falcon A1 Pro 20W", 358, 268))
t = d.creality_txt.text()
check("G2 Falcon A1 Pro: allarme fiamma e autofocus in più, area 358 × 268", d.creality.isVisible()
      and "allarme fiamma" in t and "autofocus" in t and "358 × 268" in t, t[:160])
d = apri(prof("Laser GRBL", 363, 273), PRO_INFO)
check("G2 A1 Pro a profilo rinominato con l'area della scheda (363 × 273): riga sì, area entro 6 mm → niente pulsante",
      d.creality.isVisible() and not d.b_creality_area.isVisible(), d.creality_txt.text()[-120:])
d = apri(prof("Il mio Falcon", 300, 300), A1_INFO)
t = d.creality_txt.text()
check("G2 A1 a profilo rinominato con l'area di Stefano (300 × 300): riga, avviso sull'area e pulsante",
      d.creality.isVisible() and d.b_creality_area.isVisible() and "diversa da quella del modello" in t, t[-160:])
aperto = []
orig_show = w.show_machine_panel
w.show_machine_panel = lambda *a, **k: aperto.append(1)
d.b_creality_area.click()
w.show_machine_panel = orig_show
check("G2 il pulsante apre la scheda Macchina", aperto == [1])
d = apri(prof("Longer B1 40W", 400, 400))
check("G2 tornando a un Longer la riga sparisce", not d.creality.isVisible())

# ====================================================================== G3 traduzioni
print("--- G3 traduzioni")
src = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_calibrazione.py"), encoding="utf-8").read()
corpo = src.split("def creality_chiusa", 1)[1].split("class Passo", 1)[0] + src.split("# 0.23.18: promemoria", 1)[1][:1500]
chiavi = [n.args[0].value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call)
          and getattr(n.func, "id", None) == "tr" and n.args and isinstance(n.args[0], ast.Constant)
          and n.args[0].value in corpo]
mancano = []
for lg in ("en", "es", "fr", "pt", "de", "pl", "ru"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
    mancano += [(lg, k[:40]) for k in chiavi if k not in cat]
check(f"G3 le {len(chiavi)} frasi del promemoria sono tradotte in en, es, fr, pt, de, pl, ru", len(chiavi) >= 10 and not mancano,
      mancano[:5])

# ====================================================================== G4 procedura invariata
print("--- G4 la procedura non cambia")
check("G4 aprire la finestra e aggiornarla con le Creality non manda niente alla scheda", sent == [], sent[:5])
check("G4 i passi della calibrazione dall'alto sono gli stessi con il Longer e con il Falcon A1",
      passi_longer == passi_a1, (passi_longer, passi_a1))

# ====================================================================== F guasti voluti
print("--- F guasti voluti")
orig = dict(dc.CREALITY_CHIUSE)
dc.CREALITY_CHIUSE["A1"] = (orig["A1"][0], "NIENTE", orig["A1"][2])
check("F1 riconoscimento dalla scheda tolto: la prova del profilo rinominato se ne accorge",
      dc.creality_chiusa(prof("Il mio laser", 381, 305), Ctl(A1_INFO)) is None)
dc.CREALITY_CHIUSE.update(orig)
orig_toll = dc.AREA_TOLL
dc.AREA_TOLL = 1e9
check("F2 area non controllata: la prova dei 300 × 300 se ne accorge",
      dc.nota_creality("A1", prof("Il mio Falcon", 300, 300))[1] is False)
dc.AREA_TOLL = orig_toll

d.close()
w.close()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
