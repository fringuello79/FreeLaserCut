# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N7 del riesame della 0.23.11: recupero dopo un arresto con il salvataggio automatico rovinato.

Prima, rispondendo «Sì» al recupero, un file rovinato dava un errore tecnico (e solo una volta: il segno veniva già
tolto). Ora: una frase chiara, il file messo da parte per l'assistenza, il progetto aperto resta com'è.
A. file rovinato in tre modi; B. file buono: recuperato come prima; C. risposta «No»: niente; X. guasto voluto.
Uso: python tests/test_v2312_recupero.py [classica|banco]
"""
import os
import sys
import tempfile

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


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)
risposta = {"r": QMessageBox.Yes}
avvisi = []
QMessageBox.question = staticmethod(lambda *a, **k: risposta["r"])
QMessageBox.warning = staticmethod(lambda parent, titolo, testo, *a, **k: avvisi.append(testo) or QMessageBox.Ok)
w = mw.build_main_window()
w.show()
app.processEvents()
AUTO = os.path.join(config_dir(), "autosave.flcut")


def prepara(contenuto):
    avvisi.clear()
    for f in os.listdir(config_dir()):
        if f.startswith("autosave-rovinato-"):
            os.remove(os.path.join(config_dir(), f))
    if isinstance(contenuto, bytes):
        with open(AUTO, "wb") as fh:
            fh.write(contenuto)
    w.qs.setValue("autosave_pending", True)
    r = RectShape(11, 7)
    w.editor.set_document(Document())
    w.editor.add([r])


def messi():
    return [f for f in os.listdir(config_dir()) if f.startswith("autosave-rovinato-")]


# ------------------------------------------------------------ A. file rovinato
buono = Document()
buono.add(RectShape(33, 22))
buono.add(RectShape(5, 5))
buono.save(AUTO)
intero = open(AUTO, "rb").read()
for nome, dati in (("non è un progetto", b"questo non e' un file di FreeLaserCut"), ("file vuoto", b""),
                   ("file troncato a metà", intero[:len(intero) // 2])):
    prepara(dati)
    try:
        w._offer_recovery()
        caduto = ""
    except Exception as ex:  # noqa: BLE001
        caduto = f"{type(ex).__name__}: {ex}"
    check(f"A {nome}: nessun errore tecnico, una frase chiara", not caduto and len(avvisi) == 1
          and "rovinato" in avvisi[0] and "Traceback" not in avvisi[0] and "zip" not in avvisi[0].lower(), (caduto, avvisi))
    check(f"A {nome}: il progetto aperto resta com'è e il file è messo da parte",
          len(w.editor.doc.shapes) == 1 and abs(w.editor.doc.shapes[0].w - 11) < 1e-9 and len(messi()) == 1
          and messi()[0] in avvisi[0] and open(os.path.join(config_dir(), messi()[0]), "rb").read() == dati,
          (len(w.editor.doc.shapes), messi()))
    check(f"A {nome}: la domanda non torna al prossimo avvio", w.qs.value("autosave_pending") in (False, "false"))

# ------------------------------------------------------------ B. file buono
prepara(intero)
w._offer_recovery()
check("B1 file buono: progetto recuperato come prima, nessun avviso", len(w.editor.doc.shapes) == 2 and not avvisi
      and w.editor.doc.name == "Progetto recuperato" and w.editor.dirty and not messi(),
      (len(w.editor.doc.shapes), avvisi, w.editor.doc.name))

# ------------------------------------------------------------ C. risposta «No»
prepara(b"rotto")
risposta["r"] = QMessageBox.No
w._offer_recovery()
risposta["r"] = QMessageBox.Yes
check("C1 «No»: niente recupero, nessun avviso, niente messo da parte", len(w.editor.doc.shapes) == 1 and not avvisi
      and not messi())

# ------------------------------------------------------------ X. guasto voluto
import shutil  # noqa: E402

vera = shutil.copyfile
shutil.copyfile = lambda *a, **k: (_ for _ in ()).throw(OSError("disco pieno"))
prepara(b"rotto")
try:
    w._offer_recovery()
    caduto = ""
except Exception as ex:  # noqa: BLE001
    caduto = str(ex)
shutil.copyfile = vera
check("X1 la copia da parte non riesce: la frase chiara compare lo stesso, senza il percorso", not caduto
      and len(avvisi) == 1 and "rovinato" in avvisi[0] and "autosave-rovinato" not in avvisi[0], (caduto, avvisi))
src = open(os.path.join(ROOT, "freelasercut", "ui", "main_window.py"), encoding="utf-8").read()
corpo = src[src.index("    def _offer_recovery("):src.index("    # ================================================================ dialoghi di modifica")]
check("X2 nel codice: l'apertura del salvataggio automatico è protetta", "try:\n                    doc = Document.load(p)" in corpo)

w.editor.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
