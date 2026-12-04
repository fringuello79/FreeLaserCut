# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (Ale, 2/12 06:13 e 07:23): pulsanti con più corpo («stile B») e finestra «Tara il materiale» più
stretta, CON IL FOGLIO DI STILE VERO del programma (main_window.apply_look): senza, le prove non vedono quello che
vede la persona (il 2/12 i quattro modi uscivano tagliati a metà sul programma vero e non nelle prove).
A. lo stile nuovo dei pulsanti non cambia nessuna misura: ogni QPushButton della finestra principale e di due
   finestre ha la stessa geometria con e senza il blocco nuovo (tema scuro e chiaro, Classica e Banco);
B. nessun pulsante è più basso di quanto gli serve (sizeHint), in nessuna di queste finestre;
C. «Tara il materiale…»: si apre già su «In un colpo», i quattro modi sono larghi uguali e alti per due righe, le
   scritte non escono; la finestra resta stretta;
X. guasti voluti: un margine interno in più nel blocco nuovo cambia le misure (A lo vede); senza la misura dei
   quattro modi all'apertura, il foglio di stile li riporta a una riga (C lo vede).
Uso: python tests/test_v2311_pulsanti.py [classica|banco] [chiaro]
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_THEME"] = "chiaro" if "chiaro" in sys.argv else "scuro"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = f"{os.environ['FLC_UI']}, {os.environ['FLC_THEME']}"
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication([])
from freelasercut import admin, fontscale  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui import style  # noqa: E402
from freelasercut.ui.dialogs_machine import MachineWizard  # noqa: E402
from freelasercut.ui.dialogs_taratura import TaraturaDialog  # noqa: E402


def gira(t=0.3):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


mw.apply_look(app)
FOGLIO = app.styleSheet()
INIZIO = "QPushButton { background: qlineargradient("
assert INIZIO in style.QSS_EXTRA, "il blocco dello stile B non c'è più: aggiornare la prova"
i = style.QSS_EXTRA.index(INIZIO)
j = style.QSS_EXTRA.index("QStatusBar QPushButton:hover", i)
j = style.QSS_EXTRA.index("\n", j)
SENZA_B = fontscale.css(mw.QSS.replace("'Segoe UI', 'Inter'", f"'{style.UI_FONT}', 'Segoe UI'")
                        + style.QSS_EXTRA[:i] + style.QSS_EXTRA[j:])

w = mw.MainWindow()
w.resize(1300, 850)
w.show()
admin.set_unlocked(w.qs, True)
w._apply_admin()
gira(0.6)
mt = w.material_test()
wiz = MachineWizard(w)
wiz.show()
gira()
FINESTRE = (("principale", w), ("test materiale", mt), ("macchina", wiz))


def misure():
    out = {}
    for nome, f in FINESTRE:
        for k, b in enumerate(f.findChildren(QPushButton)):
            if b.isVisible():
                out[f"{nome}/{b.objectName()}/{b.text()[:24]}/{k}"] = (b.width(), b.height(), b.sizeHint().height())
    return out


# ------------------------------------------------------------------ A, B
print("A/B. Pulsanti di tutto il programma")
nuove = misure()
app.setStyleSheet(SENZA_B)
gira()
vecchie = misure()
app.setStyleSheet(FOGLIO)
gira()
diverse = [k for k in nuove if nuove[k][:2] != vecchie.get(k, (None, None, None))[:2]]
check(f"A1 lo stile B non cambia nessuna misura ({len(nuove)} pulsanti in 3 finestre)",
      len(nuove) > 20 and not diverse, diverse[:4])
bassi = [k for k, v in nuove.items() if v[2] > v[1]]
check("B1 nessun pulsante più basso di quanto gli serve", not bassi, bassi[:4])

# ------------------------------------------------------------------ C
print("C. Tara il materiale")
dlg = w.taratura_dialog()
dlg.show()
gira(0.5)
alt = [b.height() for b in dlg.modi]
larg = [b.width() for b in dlg.modi]
due = 2 * dlg.modi[0].fontMetrics().lineSpacing()
check("C1 si apre già su «In un colpo»", dlg.pagine.currentIndex() == 1)
check("C2 i quattro modi alti per due righe di scritta (con il foglio di stile vero)",
      min(alt) >= due + 8 and all(b.sizeHint().height() <= b.height() for b in dlg.modi), (alt, due))
check("C3 larghi uguali, finestra stretta", max(larg) - min(larg) <= 2 and dlg.width() <= 640, (larg, dlg.width()))
check("C4 niente si sovrappone: ogni riga del modulo sotto la precedente",
      dlg.livello.geometry().bottom() < dlg.cond_lbl.mapTo(dlg.livello.parentWidget(), dlg.cond_lbl.rect().topLeft()).y()
      + 1 and dlg.cond_lbl.height() >= dlg.cond_lbl.heightForWidth(dlg.cond_lbl.width()) - 1,
      (dlg.livello.geometry(), dlg.cond_lbl.geometry(), dlg.cond_lbl.heightForWidth(dlg.cond_lbl.width())))
dlg.close()

# ------------------------------------------------------------------ X. guasti voluti
print("X. Guasti voluti")
app.setStyleSheet(FOGLIO + "\nQPushButton { padding: 3px 8px; }")
gira()
guaste = misure()
check("X1 un margine interno in più nello stile cambia le misure: A1 lo vedrebbe",
      any(guaste[k][:2] != vecchie.get(k, (0, 0, 0))[:2] for k in guaste))
app.setStyleSheet(FOGLIO)
gira()
vero = TaraturaDialog.showEvent
TaraturaDialog.showEvent = lambda self, ev: super(TaraturaDialog, self).showEvent(ev)
d2 = TaraturaDialog(w)
d2.show()
gira(0.5)
check("X2 senza la misura all'apertura i modi restano a una riga: C2 lo vedrebbe",
      min(b.height() for b in d2.modi) < due + 8, [b.height() for b in d2.modi])
d2.close()
TaraturaDialog.showEvent = vero

print(f"\n{sum(results)}/{len(results)} superati")
sys.exit(0 if all(results) else 1)
