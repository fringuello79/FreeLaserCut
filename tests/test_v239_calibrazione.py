# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9 (Ale, 30/11/2026, schizzo approvato): «Calibrazione delle telecamere», una finestra sola con due
aree, la camera della testa a sinistra e quella dall'alto a destra, a passi numerati che si aprono uno dopo l'altro.

La finestra non calibra da sola: chiama i comandi che c'erano già. Qui si prova con camere, laser e calibrazioni
finte (attributi messi a mano) e con i comandi veri sostituiti da registratori:
(A) dove si apre: menu Laser e Impostazioni, pulsante nella scheda Camera; i comandi di prima restano;
(B) i passi della camera della testa seguono lo stato (camera, laser, calibrazione valida o no) e i pulsanti chiamano
i comandi giusti; (C) lo stesso per la camera dall'alto, con i quattro modi e l'annullamento; (D) regolazioni di fino
chiuse finché non si aprono; (E) traduzioni e scheda della guida; (F) guasti messi apposta.
Uso: python tests/test_v239_calibrazione.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_LANG"] = "it"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.ui import dialogs_calibrazione as DC, main_window as mw  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


w = mw.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
k, p = w.camera.head, w.camera
chiamate = []


def registra(nome):
    return lambda *a, **kw: chiamate.append((nome, a, kw))


k.open_window = registra("testa.open_window")
k.check_calibration = registra("testa.check_calibration")
k.align_bed_photo = registra("testa.align_bed_photo")
k._chosen = registra("testa._chosen")
p.calibrate = registra("alto.calibrate")
p.manual_points = registra("alto.manual_points")
p.cancel_calibration = registra("alto.cancel_calibration")
p.search = registra("alto.search")
p.chk_live.toggled.disconnect()  # con una camera finta la foto vera non si può fare
p.chk_align.toggled.disconnect()


class Finta:
    autofocus = ""

    def get(self, *a, **kw):
        return None


class ModelloFinto:
    method = "grid"
    created = "30/11/2026"
    quality = {"max_mm": 0.3}
    rms_mm = 0.2
    max_mm = 0.4
    n_points = 25

    def describe(self):
        return "finto"

    def set_thickness(self, _mm):
        pass


_vero_connected = type(w.ctl).connected
type(w.ctl).connected = property(lambda self_: getattr(self_, "_finto_collegato", False))  # solo in questa prova


def collegato(on):
    w.ctl._finto_collegato = on


# ------------------------------------------------------------------ A. dove si apre
print("A. Dove si apre")
check("A1 «Calibrazione delle telecamere…» nel menu Laser e in Impostazioni",
      "camera_calib" in w.acts and w.acts["camera_calib"] in w.laser_menu_actions()
      and w.acts["camera_calib"] in w.m_settings.actions()) if hasattr(w, "m_laser") else \
    check("A1 «Calibrazione delle telecamere…» fra i comandi (Banco: dal menu del programma)", "camera_calib" in w.acts)
check("A2 i comandi di prima restano: Calibra… della testa, Calibra automaticamente e punti a mano dall'alto",
      k.btn_cal is not None and p.btn_cal is not None and p.btn_manual is not None and "head_cam_setup" in w.acts)
p.btn_both.click()
spin(0.2)
d = getattr(w, "_calibrazione_dlg", None)
check("A3 il pulsante nella scheda Camera apre la finestra, dalla parte della camera dall'alto",
      d is not None and d.isVisible() and d.area == "alto")
d2 = w.camera_calibration("testa")
check("A4 riaperta da un altro punto è la stessa finestra, ora dalla parte della testa", d2 is d and d.area == "testa")
check("A5 due colonne con i titoli chiari e la riga dell'ordine consigliato",
      "Telecamera in testa" in d.box_testa.findChildren(type(d.stato_testa))[0].text()
      or any("Telecamera in testa" in x.text() for x in d.box_testa.findChildren(type(d.stato_testa))))

# ------------------------------------------------------------------ B. camera della testa
print("B. Camera della testa")
k.src, k.model = None, None
collegato(False)
d.aggiorna()
check("B1 senza camera: passo 1 «ora», calibrazione e controllo chiusi con il perché",
      d.t1.stato == DC.ORA and d.t2.stato == DC.DOPO and not d.b_cal_testa.isEnabled()
      and "Prima scegli" in d.t2.nota.text() and not d.b_controlla.isEnabled())
k.src = Finta()
d.aggiorna()
check("B2 camera scelta, laser scollegato: passo 1 fatto, passo 2 aperto e dice di collegare il laser",
      d.t1.stato == DC.FATTO and d.t2.stato == DC.ORA and d.b_cal_testa.isEnabled() and "Collega il laser" in d.t2.nota.text())
collegato(True)
d.aggiorna()
check("B3 laser collegato: il passo 2 spiega che cosa farà", "dov'è montata" in d.t2.nota.text())
chiamate.clear()
d.b_cal_testa.click()
check("B4 «Calibra…» apre la calibrazione completa di sempre (finestra della testa)",
      chiamate == [("testa.open_window", (), {"calibrate": True})], chiamate)
k.model, k.model_ok = ModelloFinto(), True
d.aggiorna()
check("B5 calibrata: passo 2 fatto, «Calibra di nuovo…», controllo aperto",
      d.t2.stato == DC.FATTO and d.b_cal_testa.text() == "Calibra di nuovo…" and d.t3.stato == DC.ORA
      and d.b_controlla.isEnabled() and d.b_puntino.isEnabled())
chiamate.clear()
d.b_controlla.click()
d.b_puntino.click()
check("B6 «Controlla» e «Con un puntino» chiamano il controllo di sempre", chiamate == [
    ("testa.check_calibration", (), {}), ("testa.check_calibration", (), {"dot": True})], chiamate)
k.model_ok = False
d.aggiorna()
check("B7 calibrazione che non vale con questa camera (risoluzione cambiata): il passo 2 torna da fare",
      d.t2.stato == DC.ORA and not d.b_controlla.isEnabled())
k.model_ok = True
chiamate.clear()
d.combo_testa.activated.emit(0)
check("B8 la tendina della finestra sceglie la camera della testa come quella della sua scheda",
      chiamate and chiamate[0][0] == "testa._chosen", chiamate)

# ------------------------------------------------------------------ C. camera dall'alto
print("C. Camera dall'alto")
p.src, p.model = None, None
d.aggiorna()
check("C1 senza telecamera: passo 1 «ora», modi e avvio chiusi",
      d.a1.stato == DC.ORA and d.a2.stato == DC.DOPO and not d.b_cal_alto.isEnabled()
      and all(not b.isEnabled() for b in d.metodi.buttons()))
p.src = Finta()
d.aggiorna()
check("C2 telecamera scelta: i quattro modi si scelgono, quello di adesso è segnato",
      d.a1.stato == DC.FATTO and len(d.metodi.buttons()) == 4 and all(b.isEnabled() for b in d.metodi.buttons())
      and d.metodi.checkedId() == p.method.currentIndex())
i_target = p.method.findData("target")
d.metodi.button(i_target).click()
d.aggiorna()
check("C3 scegliere «con il cartone inciso» nella finestra lo sceglie anche nella scheda Camera, e lo dice",
      p.method.currentData() == "target" and "cartone" in d.a3.nota.text())
chiamate.clear()
d.b_cal_alto.click()
check("C4 «Calibra» chiama la calibrazione di sempre", chiamate == [("alto.calibrate", (), {})], chiamate)
p.autocam = object()
d.aggiorna()
check("C5 calibrazione in corso: «Annulla» al posto di «Calibra», scelte chiuse",
      d.b_annulla.isVisibleTo(d) and not d.b_cal_alto.isVisibleTo(d) and not d.combo_alto.isEnabled()
      and all(not b.isEnabled() for b in d.metodi.buttons()))
chiamate.clear()
d.b_annulla.click()
check("C6 «Annulla» ferma la calibrazione di sempre", chiamate == [("alto.cancel_calibration", (), {})], chiamate)
p.autocam = None
d.aggiorna()  # finita la calibrazione le scelte si riaprono
d.metodi.button(p.method.findData("raw")).click()
d.aggiorna()
check("C7 «senza calibrazione»: il pulsante diventa «Mostrala così», la nota avverte che non serve a posizionare",
      d.b_cal_alto.text() == "Mostrala così" and "non per posizionare" in d.a3.nota.text())
chiamate.clear()
d.b_cal_alto.click()
check("C8 «Mostrala così» accende la foto sotto il piano, senza calibrare", p.chk_live.isChecked() and not chiamate,
      chiamate)
p.chk_live.setChecked(False)
p.method.setCurrentIndex(p.method.findData("auto"))
p.model = ModelloFinto()
d.aggiorna()
check("C9 calibrata: avvio fatto, «Calibra di nuovo», passo 4 aperto", d.a3.stato == DC.FATTO
      and d.b_cal_alto.text() == "Calibra di nuovo" and d.a4.stato == DC.ORA)
d.chk_foto.click()
d.aggiorna()
check("C10 la casella della foto nella finestra e quella della scheda Camera sono la stessa cosa",
      p.chk_live.isChecked() and d.a4.stato == DC.FATTO)

# ------------------------------------------------------------------ D. regolazioni di fino
print("D. Regolazioni di fino")
check("D1 chiuse finché non le apri", not d.fino_testa.dentro.isVisibleTo(d) and not d.fino_alto.dentro.isVisibleTo(d))
d.fino_alto.bottone.click()
d.fino_testa.bottone.click()
check("D2 aperte, mostrano i comandi di fino", d.fino_alto.dentro.isVisibleTo(d) and d.fino_testa.dentro.isVisibleTo(d))
chiamate.clear()
for b in d.fino_alto.dentro.findChildren(type(d.b_cal_alto)) + d.fino_testa.dentro.findChildren(type(d.b_cal_alto)):
    b.click()
check("D3 punti a mano, vista della testa e allineamento della foto chiamano i comandi di sempre",
      sorted(c[0] for c in chiamate) == ["alto.manual_points", "testa.align_bed_photo", "testa.open_window"], chiamate)

# ------------------------------------------------------------------ E. traduzioni e guida
print("E. Traduzioni e guida")
check("E1 scheda della guida del comando", "camera_calib" in HELP and "prima la camera della testa" in HELP["camera_calib"][1])
for lingua in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    chiavi = ("Calibrazione delle telecamere…", "1 · Telecamera in testa", "2 · Telecamera dall'alto",
              "Regolazioni di fino", "Come vuoi calibrarla?", "Mostrala così")
    check(f"E2 [{lingua}] le scritte della finestra sono tradotte", all(cat.get(c) and cat[c] != c for c in chiavi))

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti messi apposta")
vero = DC.CalibrazioneCamere.stato


def senza_validita(self):
    s = vero(self)
    s["testa_cal"] = self.card.model is not None  # dimentica che la calibrazione può non valere con questa camera
    return s


DC.CalibrazioneCamere.stato = senza_validita
k.model_ok = False
d.aggiorna()
check("F1 se la finestra non guardasse se la calibrazione vale, il passo 2 risulterebbe fatto: B7 lo vede",
      d.t2.stato == DC.FATTO)
DC.CalibrazioneCamere.stato = vero
k.model_ok = True
d.aggiorna()
check("F2 rimesso a posto", d.t2.stato == DC.FATTO and d.t3.stato == DC.ORA)

d.close()
k.src = p.src = None
k.model = p.model = None
collegato(False)
type(w.ctl).connected = _vero_connected
w.editor.dirty = False
w.close()
spin(0.2)
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
