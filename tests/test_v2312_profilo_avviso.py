# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N4 del riesame della 0.23.11 (parte piccola): profilo della macchina.

1. Un profilo con «NaN» o «Infinity» in un numero si caricava così com'era: con la potenza massima non numerica il
   G-code usciva con «Snan». Ora un profilo così non si carica.
2. Se il profilo scelto non si poteva leggere (file rovinato o sparito) si usava il profilo di partenza SENZA dirlo:
   area e potenza massima di un'altra macchina. Ora compare un avviso in alto con «Riconosci la macchina…».

A. Numeri non finiti: riconosciuti anche dentro elenchi e dizionari.
B. Profili con NaN/Infinity nei campi numerici: non si caricano e l'errore dice quale campo. I profili buoni (di
   partenza, K40, galvo con i suoi numeri grandi) si caricano identici.
C. Finestra principale: profilo rovinato, profilo sparito, profilo buono, nessun profilo scelto.
X. Guasti messi apposta.
Uso: python tests/test_v2312_profilo_avviso.py [classica|banco]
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
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import profile as prof  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.settings_store import app_settings  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)
NAN, INF = float("nan"), float("inf")

# ------------------------------------------------------------ A. numeri non finiti
check("A1 NaN e infiniti riconosciuti, anche dentro elenchi e dizionari",
      all(prof._non_finito(v) for v in (NAN, INF, -INF, [1.0, NAN], (0, INF), {"a": NAN}, [[1, 2], [3, NAN]])))
check("A2 numeri buoni, testi, veri/falsi, vuoti: non toccati",
      not any(prof._non_finito(v) for v in (0, 1.5, -3, 1e308, "nan", "abc", True, None, [], {}, [1, 2.5], {"a": 1})))


# ------------------------------------------------------------ B. caricamento
def salva(d, nome):
    p = os.path.join(TMP, nome)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(d, fh)  # json scrive NaN e Infinity come li rilegge Python
    return p


BASE = MachineProfile().file_dict()
numerici = [k for k, v in BASE.items() if isinstance(v, float) or (isinstance(v, int) and not isinstance(v, bool))]
male = []
for k in numerici:
    for v in (NAN, INF):
        d = dict(BASE)
        d[k] = v
        try:
            MachineProfile.load(salva(d, "rotto.json"))
            male.append((k, repr(v), "caricato"))
        except ValueError as ex:
            if k not in str(ex):
                male.append((k, repr(v), str(ex)))
check(f"B1 {len(numerici)} campi numerici × NaN e Infinity: il profilo non si carica e l'errore dice il campo",
      len(numerici) > 15 and not male, male[:6])
liste = [k for k, v in BASE.items() if isinstance(v, (list, tuple)) and v and all(isinstance(x, (int, float)) for x in v)]
male = []
for k in liste:
    d = dict(BASE)
    d[k] = list(BASE[k][:-1]) + [NAN]
    try:
        MachineProfile.load(salva(d, "rotto.json"))
        male.append(k)
    except ValueError:
        pass
check(f"B2 NaN dentro gli elenchi di numeri ({len(liste)} campi): il profilo non si carica", not male, male)


def identico(p0):
    q = MachineProfile.load(salva(p0.file_dict(), "buono.json"))
    return q.file_dict() == p0.file_dict()


from freelasercut import machines  # noqa: E402

galvo = machines.preset_profile("Longer Nano Duo (galvo)") if hasattr(machines, "preset_profile") else None
check("B3 profili buoni: di partenza, K40 e galvo (numeri grandi) si caricano identici",
      identico(MachineProfile()) and identico(MachineProfile.k40()) and (galvo is None or identico(galvo)))


def lavoro(p):
    doc = Document()
    r = RectShape(20, 10)
    r.apply(QTransform.fromTranslate(40, 40))
    doc.add(r)
    return [ln for ln in gcode.generate(doc, p, gcode.JobOptions(start_from="absolute")).lines if not ln.startswith(";")]


check("B4 G-code del profilo di partenza: niente «nan»", not any(re.search(r"nan|inf", ln, re.I) for ln in lavoro(MachineProfile())))


# ------------------------------------------------------------ C. finestra principale
def spin(t=0.3):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def finestra(path):
    qs = app_settings()
    qs.clear()
    if path is not None:
        qs.setValue("profile_path", path)
    qs.sync()
    w = mw.build_main_window()
    w.show()
    spin(0.4)
    return w


def chiudi(w):
    w.hide()
    w.deleteLater()
    spin(0.05)


d = dict(BASE)
d["name"] = "Profilo rovinato"
d["s_max"] = NAN
rotto = salva(d, "macchina_rotta.json")
w = finestra(rotto)
txt = w.banner_text.text()
check("C1 profilo con la potenza massima «NaN»: la finestra nasce con il profilo di partenza",
      w.profile.s_max == MachineProfile().s_max and w.profile.name != "Profilo rovinato", (w.profile.name, w.profile.s_max))
check("C2 …e lo dice: avviso in alto con il nome del file, il profilo usato e «Riconosci la macchina…»",
      w.banner.isVisible() and "macchina_rotta.json" in txt and w.profile.name in txt and "Riconosci la macchina" in txt
      and "s_max" in txt, txt)
check("C3 il G-code con quel profilo non ha «nan»", not any(re.search(r"nan|inf", ln, re.I) for ln in lavoro(w.profile)))
chiudi(w)

w = finestra(os.path.join(TMP, "non_esiste_piu.json"))
txt = w.banner_text.text()
check("C4 profilo sparito dal disco: avviso «il file non c'è più»", w.banner.isVisible() and "non_esiste_piu.json" in txt
      and "non c'è più" in txt, txt)
chiudi(w)

buono = MachineProfile()
buono.name = "Macchina di prova N4"
buono.bed_x = 321.0
pb = salva(buono.file_dict(), "macchina_buona.json")
w = finestra(pb)
check("C5 profilo buono: caricato, nessun avviso", abs(w.profile.bed_x - 321.0) < 1e-6 and not w.banner.isVisible(),
      (w.profile.bed_x, w.banner_text.text()))
chiudi(w)
w = finestra(None)
check("C6 nessun profilo scelto (prima installazione): nessun avviso", not w.banner.isVisible(), w.banner_text.text())
chiudi(w)

# ------------------------------------------------------------ X. guasti messi apposta
vero = prof._non_finito
prof._non_finito = lambda v: False
try:
    p = MachineProfile.load(rotto)
    snan = any("nan" in ln.lower() for ln in lavoro(p))
except Exception as ex:  # noqa: BLE001
    snan = f"cade: {type(ex).__name__}"
prof._non_finito = vero
check("X1 senza il controllo: il profilo con NaN si carica e il G-code esce con «Snan» (il difetto)", snan is True, snan)
vera_tell = mw.MainWindow._tell_profile_fallback
mw.MainWindow._tell_profile_fallback = lambda self: None
w = finestra(rotto)
muto = not w.banner.isVisible()
mw.MainWindow._tell_profile_fallback = vera_tell
chiudi(w)
check("X2 guasto «ripiego senza dirlo» (com'era): nessun avviso, C2 lo vede", muto)

app_settings().clear()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
