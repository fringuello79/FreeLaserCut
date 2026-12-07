# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.13 — frasi rimaste in italiano viste girando il Tutorial 8 in inglese.

T1. Finestra «Avvio del lavoro»: la prima riga («Tempo stimato … righe») era fuori da tr() e restava in italiano in
    tutte le lingue. Si apre la finestra vera (simulatore) in ogni lingua e se ne legge il testo.
T2. Anteprima, menu «Materiale» della resa realistica: i nomi erano le chiavi italiane di render.MATERIALS. Si apre
    l'Anteprima vera in ogni lingua e si leggono le voci; la chiave (il dato) resta la stessa.
X.  Guasti messi apposta.
Uso: python tests/test_v2313_tutorial8.py [classica|banco]
"""
import json
import os
import re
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
BOXES = []
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)


def _exec(self):
    """«Avvio del lavoro»: si legge il testo e non si parte."""
    if self.windowTitle():
        BOXES.append((self.windowTitle(), self.text()))
    return 0


QMessageBox.exec = _exec

from freelasercut import gcode_preview, i18n  # noqa: E402
from freelasercut.core import render as renderer  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.i18n import tr  # noqa: E402
from freelasercut.ui import dialogs  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def spin(t):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def until(fn, t=15.0):
    end = time.time() + t
    while time.time() < end:
        if fn():
            return True
        app.processEvents()
        time.sleep(0.02)
    return bool(fn())


LANGS = ("en", "es", "fr", "pt", "de")
WORDS = {"en": ("Estimated time", "lines"), "es": ("Tiempo estimado", "líneas"), "fr": ("Durée estimée", "lignes"),
         "pt": ("Tempo estimado", "linhas"), "de": ("Geschätzte Zeit", "Zeilen")}
KEY = "<b>Tempo stimato {0}</b> · {1:.1f} × {2:.1f} mm · {3} righe"

mw.apply_look(app)
win = mw.MainWindow()
win.resize(1400, 900)
win.show()
spin(0.3)
_r = RectShape(40, 30)
_r.apply(QTransform.fromTranslate(60, 60))
win.editor.add([_r])
spin(0.2)
ctl = win.ctl
ctl.connect_port(SIM_PORT)
check("collegato al simulatore", until(lambda: ctl.board_settings.get(130) is not None))
ctl.sim.speedup = 30
ctl.home()
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 20)
spin(1.0)
lp = getattr(win, "laser", None)
if lp is not None and hasattr(lp, "verify_first"):
    lp.verify_first.setChecked(False)


def start_text(lang):
    i18n.set_language(lang)
    del BOXES[:]
    win.start_job()
    until(lambda: any(t for t, _x in BOXES), 8.0)
    found = [x for t, x in BOXES if t == tr("Avvio del lavoro")]
    return found[-1] if found else ""


print("T1. Finestra di avvio")
txt_it = start_text("it")
check("T1a in italiano la prima riga è quella di sempre", re.search(r"<b>Tempo stimato [\d:]+</b> · [\d.]+ × [\d.]+ mm · "
                                                              r"\d+ righe", txt_it), txt_it[:160])
bad = {}
for lg in LANGS:
    t = start_text(lg)
    head = t.split("<br>")[0]
    w1, w2 = WORDS[lg]
    if not t or "Tempo stimato" in head or " righe" in head or w1 not in head or w2 not in head \
            or not re.search(r"[\d.]+ × [\d.]+ mm", head):
        bad[lg] = head[:120]
check("T1b in en/es/fr/pt/de la prima riga della finestra di avvio è tradotta, con tempo, misure e righe", not bad, bad)
i18n.set_language("it")

print("T2. Anteprima, materiali della resa realistica")
lines = ["G21 G90", "M4", "G0 X100 Y100", "G1 X160 Y100 S500 F1200", "G1 X160 Y140", "G1 X100 Y140", "M5"]
pv = gcode_preview.parse(lines)


def menu(lang):
    i18n.set_language(lang)
    dlg = dialogs.PreviewDialog(pv, None, win.profile, (win.profile.bed_x, win.profile.bed_y), win)
    items = [(dlg.material.itemText(i), dlg.material.itemData(i)) for i in range(dlg.material.count())]
    dlg.close()
    dlg.deleteLater()
    spin(0.05)
    return items


keys = list(renderer.MATERIALS)
it_items = menu("it")
check("T2a in italiano le voci sono le stesse di prima (Betulla, Pioppo, …) e i dati sono le chiavi",
      [d for _t, d in it_items][:len(keys)] == keys
      and [t for t, _d in it_items][:len(keys)] == [dialogs.material_label(k) for k in keys]
      and it_items[0][0] == "Betulla" and it_items[-1 if len(it_items) == len(keys) else len(keys) - 1][0]
      == "Alluminio anodizzato nero", it_items)
bad = {}
for lg in LANGS:
    items = menu(lg)[:len(keys)]
    texts = [t for t, _d in items]
    if [d for _t, d in items] != keys or any(t.lower() == k.lower() or t in [x for x, _ in it_items] for t, k in
                                              zip(texts, keys)):
        bad[lg] = texts
check("T2b in en/es/fr/pt/de nessuna voce del menu è il nome italiano; i dati restano le chiavi", not bad, bad)
i18n.set_language("it")
check("T2c una chiave sconosciuta (materiale aggiunto in futuro) dà comunque un nome leggibile",
      dialogs.material_label("faggio") == "Faggio")

print("T3. Cataloghi")
miss = []
for lg in LANGS:
    d = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lg + ".json"), encoding="utf-8"))
    for k in [KEY] + list(dialogs.MATERIAL_LABELS.values()):
        v = d.get(k)
        if not v or v == k or sorted(re.findall(r"\{[^}]*\}", v)) != sorted(re.findall(r"\{[^}]*\}", k)):
            miss.append((lg, k[:30]))
check("T3 frasi tradotte nelle cinque lingue, con gli stessi segnaposto", not miss, miss)
src = open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read()
check("T3b nel codice non resta la riga fuori da tr()", 'f"<b>Tempo stimato' not in src)

print("X. Guasti messi apposta")
real = dialogs.material_label
dialogs.material_label = lambda k: k.capitalize()
items = menu("en")[:len(keys)]
dialogs.material_label = real
i18n.set_language("it")
check("X1 nomi non tradotti: T2b se ne accorge", any(t == k.capitalize() for (t, _d), k in zip(items, keys)))
real_tr = mw.tr
mw.tr = lambda s, *a: (s.format(*a) if a else s) if s == KEY else real_tr(s, *a)
t = start_text("en")
mw.tr = real_tr
i18n.set_language("it")
check("X2 prima riga lasciata in italiano: T1b se ne accorge", "Tempo stimato" in t.split("<br>")[0], t[:80])

ctl.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
