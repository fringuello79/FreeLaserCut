# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18 (lotto rapporti 15/12, punto 3, e spunto dei rapporti del 13/12): la richiesta «Laser nuovo».

1. Chi copia la scritta di sicurezza dell'etichetta al posto del nome («vevor» + «danger», «tts» + «laser radiation
   avoid», «tts» + «wavelength:450nm») vede un avviso che dice dove leggere il nome vero. L'invio non è mai bloccato.
2. Con la scheda collegata, «Forse c'è già» propone anche i modelli del catalogo con la stessa area ($130 × $131),
   prima quelli della marca scritta.
3. Se «Forse c'è già» ha qualcosa da proporre, una domanda prima di mandare («Manda lo stesso» / «Torna alla finestra»).

E. Scritta dell'etichetta.   A. Area.   D. La finestra.   T. Testi.   F. Guasti messi apposta.
Uso: python tests/test_v2318_laser_nuovo_etichetta.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
for _n in ("question", "information", "warning"):  # «Richiesta inviata, grazie!» aspetterebbe un clic
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))
from freelasercut import i18n, laser_request as lr, machines  # noqa: E402

i18n.set_language("it")
from freelasercut.ui import dialogs_laser_request as dl  # noqa: E402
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


# ------------------------------------------------------------------ E. la scritta dell'etichetta
print("E. Scritta di sicurezza al posto del nome")
VERI = [("vevor", "danger"), ("tts", "laser radiation avoid"), ("tts", "wavelength:450nm")]
check("E1 i tre casi veri dei rapporti sono riconosciuti", all(lr.label_text(m, n) for m, n in VERI))
ALTRI = [("", "CAUTION laser radiation"), ("Ortur", "Class 4 laser product"), ("xx", "Output power 5W"),
         ("", "Max. output 10W 455nm"), ("Atomstack", "450 nm"), ("", "Laserstrahlung vermeiden"),
         ("", "radiazione laser evitare l'esposizione"), ("", "Class IV")]
check("E2 altre scritte tipiche delle etichette, anche in italiano e in tedesco", all(lr.label_text(m, n) for m, n in ALTRI),
      [x for x in ALTRI if not lr.label_text(*x)])
falsi = [(c[1], c[0]) for c in machines.CATALOG if lr.label_text(c[1], c[0])]
check(f"E3 nessuno dei {len(machines.CATALOG)} nomi del catalogo la fa scattare", not falsi, falsi)
NOMI = [("Sculpfun", "S30 Pro Max 20W"), ("xTool", "D1 Pro"), ("Longer", "Ray5 10W"), ("Two Trees", "TTS-55 Pro"),
        ("Atomstack", "A70 Max"), ("OMTech", "Polar 50W"), ("NEJE", "Max 4 E40"), ("Creality", "Falcon2 Pro 40W"),
        ("Acmer", "S2 Pro 36W"), ("Algolaser", "Alpha MK2 20W"), ("LaserPecker", "LX2"), ("Gweike", "Cloud Pro II")]
check("E4 nomi veri di laser (anche non in catalogo) non la fanno scattare",
      not any(lr.label_text(m, n) for m, n in NOMI), [x for x in NOMI if lr.label_text(*x)])
check("E5 caselle vuote, None, testi lunghissimi: nessun errore",
      lr.label_text("", "") is False and lr.label_text(None, None) is False and lr.label_text("x" * 10000, "y" * 10000) is False)

# ------------------------------------------------------------------ A. l'area
print("A. Modelli con la stessa area della scheda")
check("A1 VEVOR, scheda 410 × 400: VEVOR A7 per primo", lr.same_area((410, 400), text="vevor danger")[:1] == ["VEVOR A7 5W"],
      lr.same_area((410, 400), text="vevor danger"))
check("A2 Falcon A1 Pro: la scheda dice 363 × 273, il catalogo 358 × 268 → proposto lo stesso",
      "Creality Falcon A1 Pro 20W" in lr.same_area((363, 273)))
check("A3 al più quattro proposte", all(len(lr.same_area((c[2], c[3]))) <= 4 for c in machines.CATALOG))
manca = [c[0] for c in machines.CATALOG
         if c[0] not in lr.same_area((c[2], c[3]), text=f"{c[1]} {c[0]}")
         and sum(1 for d in machines.CATALOG if d[1] == c[1] and abs(d[2] - c[2]) <= 6 and abs(d[3] - c[3]) <= 6) <= 4]
check("A5 ogni modello si ritrova dalla sua area e dalla sua marca (quando i modelli simili della marca sono al più 4)",
      not manca, manca)
check("A6 area fuori misura o non letta: niente", lr.same_area((0, 0)) == [] and lr.same_area((5, 400)) == []
      and lr.same_area(("x", 2)) == [] and lr.same_area(None) == [] and lr.same_area((9999, 9999)) == [])
check("A7 tolleranza: 6 mm sì, 7 mm no", "VEVOR A7 5W" in lr.same_area((416, 394), text="vevor")
      and "VEVOR A7 5W" not in lr.same_area((417, 400), text="vevor") and "VEVOR A7 5W" not in lr.same_area((410, 407), text="vevor"))

# ------------------------------------------------------------------ D. la finestra
print("D. La finestra")
sent, asked = [], []


def fake_send(path, code, user=None, contact="", summary=""):
    sent.append(code)
    return True, code


dl.LaserRequestDialog.sender = staticmethod(fake_send)
SETT = {"130": "410.000", "131": "400.000", "110": "6000.000"}
ctl = types.SimpleNamespace(connected=True, port="COM7", board_settings=dict(SETT), board_info=["[VER:1.1h.20230313:]"])
fake = types.SimpleNamespace(ctl=ctl, ui_mode=UI)


from PySide6.QtWidgets import QWidget  # noqa: E402

PADRE = QWidget()


def nuova(marca, modello, board=True):
    d = dl.LaserRequestDialog(fake if board else None, PADRE)
    d.marca.setText(marca)
    d.modello.setText(modello)
    spin(0.02)
    return d


d = nuova("vevor", "danger")
check("D1 «vevor danger» con la scheda 410 × 400: avviso dell'etichetta e VEVOR A7 proposto per primo",
      d.hint.isVisibleTo(d) and "scritta di sicurezza" in d.hint.text() and d.maybe_known()[:1] == ["VEVOR A7 5W"],
      d.hint.text())
check("D2 l'invio non è bloccato", d.b_send.isEnabled())
d = nuova("tts", "laser radiation avoid", board=False)
check("D3 senza scheda: c'è solo l'avviso dell'etichetta", "scritta di sicurezza" in d.hint.text()
      and "Forse c'è già" not in d.hint.text() and d.maybe_known() == [])
d = nuova("Artilume", "T1", board=False)
# 0.25.1: la T1 adesso è nell'elenco: si propone lei per prima
check("D4 «Artilume T1»: proposta la T1 con il T1-P, nessun avviso dell'etichetta",
      sorted(d.maybe_known()) == ["Artilume T1 (3W / 7W / 12W)", "Artilume T1-P 7W"]
      and "scritta di sicurezza" not in d.hint.text())
d = nuova("Pinco", "Pallino 5", board=False)
check("D5 un laser che non c'è: nessun avviso", d.hint.isHidden() and d.maybe_known() == [])

# domanda prima di mandare
dl.LaserRequestDialog.confirm = staticmethod(lambda same: (asked.append(list(same)), False)[1])
d = nuova("vevor", "danger")
sent.clear()
d.send()
spin(0.1)
check("D6 forse c'è già: prima di mandare chiede; «Torna alla finestra» non manda e lo dice",
      bool(asked) and asked[-1][:1] == ["VEVOR A7 5W"] and not sent and "Non inviata" in d.status.text()
      and d.result_code is None, (asked, sent, d.status.text()))
dl.LaserRequestDialog.confirm = staticmethod(lambda same: (asked.append(list(same)), True)[1])
asked.clear()
d.send()
t = time.time()
while not sent and time.time() - t < 5:
    spin(0.05)
check("D7 «Manda lo stesso»: parte", len(asked) == 1 and len(sent) == 1)
asked.clear()
sent.clear()
d = nuova("Pinco", "Pallino 5", board=False)
d.send()
t = time.time()
while not sent and time.time() - t < 5:
    spin(0.05)
check("D8 niente da proporre: nessuna domanda, parte subito", not asked and len(sent) == 1)
dl.LaserRequestDialog.confirm = None
asked.clear()
sent.clear()
d = nuova("vevor", "danger")
d.send()
t = time.time()
while not sent and time.time() - t < 5:
    spin(0.05)
check("D9 nelle prove senza finestre (FLC_NO_DIALOGS) la domanda non blocca", len(sent) == 1)
ctl.port = "SIM"
from freelasercut.grbl import SIM_PORT  # noqa: E402

ctl.port = SIM_PORT
d = nuova("vevor", "danger")
check("D10 con il simulatore l'area della scheda non conta", d.maybe_known() == [])
ctl.port = "COM7"

# ------------------------------------------------------------------ T. testi
print("T. Testi")
frasi = ["Sembra la scritta di sicurezza dell'etichetta, non il nome del modello. Il nome di solito è sulla targhetta "
         "con il numero di serie (sotto o dietro la macchina) o sulla scatola.", "Forse c'è già",
         "Forse il tuo laser è già nell'elenco dei modelli: {0}.\n\nSe è lui, non serve mandare la richiesta: chiudi "
         "questa finestra e sceglilo nell'elenco.", "Manda lo stesso", "Torna alla finestra",
         "Non inviata. Se il tuo laser è fra quelli proposti, sceglilo nell'elenco dei modelli."]
for lang in [x for x in i18n.LANGUAGES if x != "it"]:
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    manca = [f for f in frasi if not cat.get(f)]
    segn = [f for f in frasi if "{0}" in f and "{0}" not in cat.get(f, "{0}")]
    check(f"T1 {lang}: frasi nuove tradotte, segnaposto conservati", not manca and not segn, manca + segn)

# ------------------------------------------------------------------ F. guasti
print("F. Guasti messi apposta")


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


def e1():
    return all(lr.label_text(m, n) for m, n in VERI)


def e3():
    return not [c for c in machines.CATALOG if lr.label_text(c[1], c[0])]


import re  # noqa: E402

check("F0 senza guasti E1 ed E3 passano", e1() and e3())
check("F1 riconoscimento troppo largo (anche «pro», «max») → E3 se ne accorge",
      not con_guasto(lr, "_ETICHETTA", re.compile(r"danger|radiation|wavelength|\bpro\b|\bmax\b", re.I), e3))
check("F2 riconoscimento solo in inglese stretto → E1 se ne accorge",
      not con_guasto(lr, "_ETICHETTA", re.compile(r"\bdanger\b", re.I), e1))


def d6():
    dl.LaserRequestDialog.confirm = staticmethod(lambda same: False)
    sent.clear()
    try:
        d = nuova("vevor", "danger")
        d.send()
        spin(0.2)
        return not sent
    finally:
        dl.LaserRequestDialog.confirm = None


check("F3 domanda ignorata (si manda comunque) → D6 se ne accorge",
      d6() and not con_guasto(dl.LaserRequestDialog, "_ask_known", lambda self, same: True, d6))

dl.LaserRequestDialog.sender = None
ok = sum(results)
print(f"\n[{UI}] {ok}/{len(results)} controlli superati")
esci(0 if ok == len(results) else 1)
