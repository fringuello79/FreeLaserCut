# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11: segnalazioni del 1/12/2026.

A. Carverall K15 Pro chiesta con «Chiedi di aggiungere il tuo laser» (LASER-8E0D): voce del catalogo con i valori della
   scheda vera (area 200 × 300, 7000 mm/min, accelerazione 240), fonte ufficiale, nota tradotta con i nomi veri dei
   comandi, riconoscimento dalla scheda («Using machine: Carverall K15 Pro»).
B. Rapporto A04F: un utente con il laser su COM3 era collegato al simulatore senza saperlo. Vedeva «Pronta» in verde e
   la testa che si muoveva sullo schermo, ma il laser restava fermo («non fa homing e non va in anteprima»).
   - il simulatore usato l'ultima volta non viene più proposto prima di una porta con un laser;
   - collegati al simulatore, lo stato lo dice («simulatore: il laser vero non si muove») e non è più verde;
   - se al PC c'è una porta con un laser, un avviso lo dice e offre di passare al laser con un clic;
   - senza porte con un laser niente avviso (chi prova il programma senza laser non viene disturbato);
   - con un laser vero niente «simulatore».
D. Google Drive per tutti (Ale, 1/12): il client con il segreto entra nel programma solo dalla costruzione degli
   installatori (segreto del repository su GitHub, mai nel codice); i comandi si vedono a tutti solo quando l'app è
   verificata da Google (gdrive.APP_VERIFICATA) e il client è nel programma.
X. Guasti voluti.
Uso: python tests/test_v2311_segnalazioni.py [classica|banco]
"""
import json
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


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

from freelasercut import machines  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.theme import C  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


# ------------------------------------------------------------------ A: Carverall K15 Pro
print("A. Carverall K15 Pro")
K = "Carverall K15 Pro 7W / 12W"
names = machines.catalog_names()
check("A1 la voce si sceglie dall'elenco, una volta sola; nessun nome doppio",
      names.count(K) == 1 and len({c[0] for c in machines.CATALOG}) == len(machines.CATALOG))
p = machines.preset_profile(K)
check("A2 valori della scheda vera: 200 × 300, 7000 mm/min, accelerazione 240, 7 W · 12 W, G55 sì",
      (p.bed_x, p.bed_y, p.max_rate_x, p.max_rate_y, p.accel_x, p.optical_power, p.no_g55)
      == (200.0, 300.0, 7000.0, 7000.0, 240.0, "7 W · 12 W", False),
      (p.bed_x, p.bed_y, p.max_rate_x, p.accel_x, p.optical_power))
check("A3 fonte = pagina ufficiale Carverall della K15 Pro",
      machines.SOURCES.get(K, "").startswith("https://www.carverall.com/products/k15-pro"))
n = machines.NOTES.get(K, "")
check("A4 nota: area della scheda e di targa, le due velocità, «Leggi dalla macchina», CutLabX, cavo USB",
      all(k in n for k in ("200 × 300", "300 × 200", "7.000", "15.000", "«Leggi dalla macchina»", "CutLabX", "USB")), n)
NOMI = {"en": "Read from machine", "es": "Leer de la máquina", "fr": "Lire depuis la machine", "pt": "Ler da máquina",
        "de": "Von Maschine lesen"}
for lang, leggi in NOMI.items():
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lang + ".json"), encoding="utf-8"))
    t = cat.get(n, "")
    check(f"A5 [{lang}] nota tradotta, con il comando come nel programma",
          t and t != n and leggi in t and cat.get("Leggi dalla macchina") == leggi and "CutLabX" in t, t[:70])
SCHEDA = {"130": "200.000", "131": "300.000", "110": "7000.000", "111": "7000.000", "120": "800.000",
          "121": "240.000", "30": "1000.000", "32": "1", "22": "1"}
i = machines.identify(banner=["Grbl 1.3a ['$' for help]", "[MSG:Using machine:Carverall K15 Pro _C_V02]"],
                      info=["[VER:1.3a.20211103:]", "[OPT:PHSW,15,255]"], settings=SCHEDA)
check("A6 la scheda vera della richiesta 8E0D propone la K15 Pro", i.vendor == "Carverall" and i.model == K,
      (i.vendor, i.model, i.candidates))
i = machines.identify(banner=["Grbl 1.1h ['$' for help] CARVERALL"], info=[],
                      settings={"130": "300", "131": "300"})
check("A7 una Carverall da 300 × 300 resta la JL9 (X1 Pro)", i.model == "Carverall JL9 (X1 Pro) 20W", (i.model,))

# ------------------------------------------------------------------ B: simulatore senza saperlo (A04F)
print("B. Simulatore e laser vero")
VERA = "COM3" if sys.platform.startswith("win") else "/dev/ttyUSB-prova"
FINTE = [machines.PortInfo(VERA, "USB-SERIAL CH340", 0x1A86, 0x7523, chip="CH340", driver="wch", likely=True)]
_vere = machines.describe_ports
machines.describe_ports = lambda *a, **k: list(FINTE)

w = mw.MainWindow()
w.resize(1300, 850)
w.show()
until(lambda: False, 0.3)
w.qs.setValue("port", SIM_PORT)  # come il PC del rapporto: l'ultima volta si era usato il simulatore
w.refresh_ports()
check("B1 il simulatore usato l'ultima volta non viene proposto prima della porta con il laser",
      w.port_combo.currentData() == VERA, w.port_combo.currentData())

# ci si collega lo stesso al simulatore (come nel rapporto)
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected and w.ctl.last_status.get("state") == "Idle", 10)
w.set_pill("Idle")
check("B2 collegati al simulatore: la barra in basso lo dice", "simulatore: il laser vero non si muove"
      in w.sb_machine.text(), w.sb_machine.text())
check("B3 e «Pronta» non è più verde", C["success"] not in w.sb_machine.styleSheet()
      and C["warn"] in w.sb_machine.styleSheet(), w.sb_machine.styleSheet())
if UI == "banco":
    w.banco._status(w.ctl.last_status)
    check("B4 Banco: la pastiglia della macchina dice «simulatore»", "simulatore" in w.banco.pill.text(),
          w.banco.pill.text())
else:
    w.laser.on_status(w.ctl.last_status) if hasattr(w.laser, "on_status") else None
    until(lambda: "simulatore" in w.laser.state.text(), 3)
    check("B4 Classica: lo stato del pannello Laser dice «simulatore»", "simulatore" in w.laser.state.text(),
          w.laser.state.text())
w.banner.hide()
w._after_connect()
testi = [w.banner_buttons.itemAt(k).widget().text() for k in range(w.banner_buttons.count())
         if w.banner_buttons.itemAt(k).widget()]
check("B5 avviso: simulatore, laser fermo, porta del laser", w.banner.isVisibleTo(w)
      and "simulatore" in w.banner_text.text() and "fermo" in w.banner_text.text()
      and VERA in w.banner_text.text(), w.banner_text.text())
check("B6 con il pulsante «Collega il laser su …»", any(t == f"Collega il laser su {VERA}" for t in testi), testi)
provate = []
_vero_toggle = w.toggle_connection
w.toggle_connection = lambda quiet=False: provate.append((w.ctl.connected, w.port_combo.currentData()))
btn = next(w.banner_buttons.itemAt(k).widget() for k in range(w.banner_buttons.count())
           if w.banner_buttons.itemAt(k).widget() and w.banner_buttons.itemAt(k).widget().text().startswith("Collega"))
btn.click()
until(lambda: provate, 3)
check("B7 il pulsante stacca il simulatore e collega la porta del laser", provate == [(False, VERA)], provate)
w.toggle_connection = _vero_toggle

# senza porte con un laser: niente avviso, ma lo stato lo dice lo stesso
FINTE.clear()
w.refresh_ports()
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected, 10)
w.banner.hide()
w._after_connect()
check("B8 senza laser al PC: nessun avviso sul simulatore", not (w.banner.isVisibleTo(w)
      and "simulatore" in w.banner_text.text()), w.banner_text.text())
w._pill_state = None
w.set_pill("Idle")
check("B9 ... ma lo stato dice sempre «simulatore»", "simulatore" in w.sb_machine.text())
w.ctl.disconnect_port()
until(lambda: not w.ctl.connected, 3)


class Finto:
    connected, port = True, VERA


check("B10 con un laser vero lo stato resta «Pronta», senza simulatore", mw.stato_testo(Finto(), "Idle") == "Pronta")

# ------------------------------------------------------------------ D: Google Drive per tutti (Ale, 1/12)
print("D. Google Drive per tutti")
import contextlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402

from freelasercut import gdrive  # noqa: E402

for _k in ("FLC_GDRIVE_CLIENT_ID", "FLC_GDRIVE_CLIENT_SECRET"):
    os.environ.pop(_k, None)
gdrive.togli_client()
check("D0 l'app su Google è pubblicata: il programma lo sa (APP_VERIFICATA)", gdrive.APP_VERIFICATA is True)
gdrive.APP_VERIFICATA = False  # da qui si prova anche il caso di prima della pubblicazione
dest = os.path.join(tempfile.mkdtemp(), "gdrive_build.json")
_build_vero = gdrive.FILE_BUILD
gdrive.FILE_BUILD = dest
check("D1 senza il file della costruzione: niente segreto, comandi solo per chi sblocca le funzioni in prova",
      gdrive.client_build() == ("", "") and not gdrive.per_tutti() and gdrive.client() == (gdrive.CLIENT_ID, ""))
spec = importlib.util.spec_from_file_location("scrivi_gdrive", os.path.join(ROOT, "build", "scrivi_gdrive.py"))
sg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sg)
sg.DEST = dest
SEGRETO = "PROVA-segreto_finto.123"
out = io.StringIO()
os.environ.pop("GDRIVE_CLIENT_SECRET", None)
with contextlib.redirect_stdout(out):
    r0 = sg.main()
check("D2 costruzione senza segreto: nessun file, l'installatore esce come prima", r0 == 0 and not os.path.exists(dest))
os.environ["GDRIVE_CLIENT_SECRET"] = SEGRETO
with contextlib.redirect_stdout(out):
    r1 = sg.main()
os.environ.pop("GDRIVE_CLIENT_SECRET", None)
check("D3 con il segreto: file scritto con l'ID del programma, e il segreto non si stampa mai",
      r1 == 0 and gdrive.client_build() == (gdrive.CLIENT_ID, SEGRETO) and SEGRETO not in out.getvalue(),
      out.getvalue())
check("D4 il programma usa il client della costruzione", gdrive.client() == (gdrive.CLIENT_ID, SEGRETO))
w._apply_admin()
check("D5 app non ancora verificata da Google: i comandi restano fra le funzioni in prova",
      not gdrive.per_tutti() and not w.acts["drive_open"].isVisible() and not w.acts["drive_save"].isVisible())
gdrive.APP_VERIFICATA = True
w._apply_admin()
check("D6 app verificata e client nel programma: «Apri da/Salva su Google Drive» per tutti",
      gdrive.per_tutti() and w.acts["drive_open"].isVisible() and w.acts["drive_save"].isVisible())
os.remove(dest)
w._apply_admin()
check("D7 app verificata ma senza il segreto (avvio dal sorgente): comandi nascosti",
      not w.acts["drive_open"].isVisible())
gdrive.APP_VERIFICATA = False
gi = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
check("D8 il file con il segreto non può finire nel repository (.gitignore)", "freelasercut/gdrive_build.json" in gi)
passi = 0
prepara = 0
for f in ("installatore.yml", "mac.yml"):
    righe = open(os.path.join(ROOT, ".github", "workflows", f), encoding="utf-8").read().splitlines()
    for k, r in enumerate(righe):
        if r.strip().startswith("run: python build/prepara_"):
            prepara += 1
            prima = "\n".join(righe[max(0, k - 12):k])
            passi += "build/scrivi_gdrive.py" in prima and "secrets.GDRIVE_CLIENT_SECRET" in prima
check("D9 ogni costruzione (Windows, Linux, Mac) mette il client prima di preparare il programma",
      prepara == 4 and passi == 4, (prepara, passi))
check("D10 nessun segreto scritto nel codice", gdrive.CLIENT_SECRET == "")

# ------------------------------------------------------------------ X: guasti voluti
print("X. Guasti voluti")
vero = mw.stato_testo
mw.stato_testo = lambda ctl, state, lungo=False: mw.STATE_IT.get(state, state)
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected, 10)
w._pill_state = None
w.set_pill("Idle")
check("X1 guasto «stato senza simulatore»: B2 se ne accorgerebbe", "simulatore" not in w.sb_machine.text())
mw.stato_testo = vero
w.ctl.disconnect_port()
until(lambda: not w.ctl.connected, 3)
FINTE.append(machines.PortInfo(VERA, "USB-SERIAL CH340", 0x1A86, 0x7523, chip="CH340", driver="wch", likely=True))
w.qs.setValue("port", SIM_PORT)
w.refresh_ports()
w._porte_laser = []
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection()
until(lambda: w.ctl.connected, 10)
w.banner.hide()
w._after_connect()
check("X2 guasto «porte del laser dimenticate»: B5 se ne accorgerebbe", not (w.banner.isVisibleTo(w)
      and "fermo" in w.banner_text.text()))
w.ctl.disconnect_port()
machines.describe_ports = _vere
os.environ["GDRIVE_CLIENT_SECRET"] = SEGRETO
gdrive.FILE_BUILD = dest
gdrive.APP_VERIFICATA = True
sg.main.__globals__["DEST"] = dest
with contextlib.redirect_stdout(io.StringIO()):
    sg.main()
os.environ.pop("GDRIVE_CLIENT_SECRET", None)
_vero_pt = gdrive.per_tutti
gdrive.APP_VERIFICATA = False
gdrive.per_tutti = lambda: bool(gdrive.client_build()[1])  # guasto: dimentica che l'app deve essere verificata
w._apply_admin()
check("X3 guasto «comandi del Drive per tutti prima della verifica di Google»: D5 se ne accorgerebbe",
      w.acts["drive_open"].isVisible())
gdrive.per_tutti = _vero_pt
gdrive.FILE_BUILD = _build_vero
gdrive.APP_VERIFICATA = True

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
