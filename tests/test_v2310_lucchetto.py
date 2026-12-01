# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Ale, 1/12 07:03): il lucchetto delle proporzioni accanto a L e A un po' più grande (20 pixel,
icona 14; prima 18 e 12) e tutto verde quando è aperto (fondo verde, lucchetto bianco); chiuso resta com'era.
Si controlla anche il colore vero dei pixel, in Classica e nel Banco, e che il lucchetto faccia ancora il suo lavoro.
Uso: python tests/test_v2310_lucchetto.py [classica|banco]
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


from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

app = QApplication([])
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.ui import style  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


w = MainWindow()
w.resize(1400, 850)
w.show()
r = RectShape(40, 30)
w.editor.add([r])
spin(0.6)
lk = [b for b in w.findChildren(QToolButton) if b.property("help_key") == "num:lock"]
check("A0 c'è un lucchetto delle proporzioni", len(lk) == 1)
b = lk[0]
verde = QColor(style.C["success"])


def quanti_verdi():
    img = b.grab().toImage()
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = QColor(img.pixel(x, y))
            n += abs(c.red() - verde.red()) < 30 and abs(c.green() - verde.green()) < 30 and abs(c.blue() - verde.blue()) < 30
    return n / max(1, img.width() * img.height())


check("A1 un po' più grande: 20 pixel, icona 14", b.width() == 20 and b.height() == 20 and b.iconSize().width() == 14,
      (b.size(), b.iconSize()))
check("A2 di partenza chiuso: com'era, niente verde", b.isChecked() and b.styleSheet() == "" and quanti_verdi() < 0.05,
      quanti_verdi())
b.setChecked(False)
spin(0.2)
check("A3 aperto: tutto verde (più di metà del pulsante)", b.property("aperto") is True and quanti_verdi() > 0.5,
      quanti_verdi())
b.setChecked(True)
spin(0.2)
check("A4 richiuso: torna com'era", b.styleSheet() == "" and quanti_verdi() < 0.05, quanti_verdi())

# il lavoro del lucchetto non cambia (scrivendo nella casella L come una persona, come test_v233_scala_percento)
from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402

nb = w.numeric


def write(field, text):
    field.setFocus()
    spin(0.02)
    field.selectAll()
    field.setText(text)
    QApplication.sendEvent(field, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    QApplication.sendEvent(field, QKeyEvent(QEvent.KeyRelease, Qt.Key_Return, Qt.NoModifier))
    spin(0.1)


w.editor.select([r])
spin(0.1)
check("B0 il lucchetto è quello della barra delle misure", nb.lock is b)
b.setChecked(True)
write(nb.fw, "80")
q = w.editor.selection_bounds()
check("B1 chiuso: cambiando la larghezza cambia anche l'altezza", abs(q.width() - 80) < 0.1 and abs(q.height() - 60) < 0.1,
      (q.width(), q.height()))
b.setChecked(False)
write(nb.fw, "40")
q = w.editor.selection_bounds()
check("B2 aperto: l'altezza resta", abs(q.width() - 40) < 0.1 and abs(q.height() - 60) < 0.1, (q.width(), q.height()))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
