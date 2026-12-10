# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.14: dai rapporti e dalle domande a Lucio del 7/12/2026.

S  Telecamera del piano che smette di mandare immagini (domanda a Lucio: «la foto si aggiorna solo riavviando il
   programma, "Scatta ora" non fa niente»). Quando la lettura USB salta, cap.read() fallisce per sempre: sotto il piano
   restava l'ultima foto, senza un messaggio, e ⟳ non riapriva la telecamera (la riapriva solo se nera). Ora la
   sorgente sa dire che è ferma (stalled), il pannello lo scrive, «Scatta ora» non resta in silenzio e ⟳ la riapre.
D  «Ultimo errore del programma» nel rapporto: ora con la data e la versione in cui è stato scritto (un errore del
   21/11 con la 0.21.1 sembrava un difetto della 0.23.13 appena uscita, rapporto EAB4).
L  Lucio: due schede nuove per le due domande arrivate, in italiano, inglese e tedesco.
X  guasti voluti.
Uso: python tests/test_v2314_rapporti_0712.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

import freelasercut.camera_panel as CP  # noqa: E402
from freelasercut import camera, diag  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


# ------------------------------------------------------------------ S: telecamera che si ferma
class Finta(camera.CameraSource):
    """Una telecamera USB finta: manda fotogrammi finché «viva» è vero, poi la lettura fallisce (come cap.read() che
    torna False dopo che il collegamento USB è saltato)."""

    def __init__(self, index=3):
        self.index, self.black, self.mode, self.cap = index, False, "finta", None
        self.viva = True
        self.chiusa = False
        self._dark_since, self._checked = None, 0.0
        camera._FrameSource.__init__(self)

    def _grab(self):
        time.sleep(0.02)
        if not self.viva:
            return None
        f = np.full((48, 64, 3), 120, np.uint8)
        f[:, :, 0] = int(time.time() * 50) % 255
        return f

    def close(self):
        self.chiusa = True
        camera._FrameSource.close(self)


vecchio_stall, vecchio_idle = camera.STALL_S, camera.IDLE_AFTER
camera.STALL_S = 0.6  # gli stessi passi, con tempi corti
src = Finta()
src.get(after=0, timeout=1.0)
time.sleep(0.3)
src.get(after=0, timeout=0.2)
check("S1 telecamera che manda fotogrammi: non è ferma", src.stalled() == 0.0)
src.viva = False
t0 = time.time()
while time.time() - t0 < 1.2:  # qualcuno continua a chiedere fotogrammi (il pannello, ogni mezzo secondo)
    src.get(after=0, timeout=0.05)
    time.sleep(0.1)
fermo = src.stalled()
check("S2 la lettura fallisce da più della soglia mentre si chiedono fotogrammi: ferma, e dice da quanto",
      0.6 < fermo < 3.0, fermo)
src.viva = True
src.get(after=time.time(), timeout=1.0)
check("S3 riparte da sola (un fotogramma nuovo): non è più ferma", src.stalled() == 0.0)
src.viva = False
camera.IDLE_AFTER = 0.5
time.sleep(1.3)  # nessuno chiede più niente: va a riposo
check("S4 a riposo (nessuno chiede fotogrammi) non è «ferma», anche se l'ultimo fotogramma è vecchio",
      src.stalled() == 0.0, src.stalled())
src.get(after=0, timeout=0.05)  # qualcuno la sveglia
check("S5 appena svegliata dal riposo ha il tempo di ripartire (non subito «ferma»)", src.stalled() == 0.0)
camera.IDLE_AFTER = vecchio_idle
src.close()

w = main_window.MainWindow()
w.resize(1300, 850)
w.show()
spin(0.3)
cam = w.camera_panel if hasattr(w, "camera_panel") else w.camera
cam.timer.stop()
cam._close_src()
cam._watch_devices = lambda: None  # niente ricerche da sole durante la prova
cam.isVisible = lambda: True  # nel Banco il pannello può essere chiuso: qui conta quello che scrive
viva = Finta()
cam.src = viva
cam.is_raw = lambda: True  # telecamera senza calibrazione: basta per mettere la foto sotto il piano
spin(0.1)
cam._hint()
prima = cam.state.text()
check("S6 pannello con la telecamera che funziona: nessun avviso di telecamera ferma", "non manda più immagini" not in prima,
      prima)
scritte = []
vero_log = camera.cam_log
camera.cam_log = lambda riga, *a, **k: scritte.append(riga)
viva.viva = False
t0 = time.time()
while time.time() - t0 < 1.2:
    cam.tick()
    spin(0.1)
camera.cam_log = vero_log
check("S7a la fermata finisce nel registro della camera (quello dei rapporti), una riga sola e non una per ogni controllo",
      len([r for r in scritte if "nessun fotogramma" in r]) == 1, scritte)
check("S7 la telecamera si ferma: il pannello lo scrive e dice di premere ⟳",
      "non manda più immagini" in cam.state.text() and "⟳" in cam.state.text(), cam.state.text())
check("S7b l'avviso resta anche quando la lettura torna a riposo (non va e viene)", cam._fermo() > 0
      and (time.sleep(0.2), cam._fermo())[1] > 0)
cam._close_src()
riposo = Finta()
cam.src = riposo
riposo.get(after=0, timeout=1.0)
camera.IDLE_AFTER = 0.4
time.sleep(1.0)  # pannello chiuso, nessuno legge: la telecamera va a riposo
camera.IDLE_AFTER = vecchio_idle
riposo.viva = False  # …e al risveglio non manda più niente (il caso della domanda)
cam.update_state()
cam.btn_shot.setEnabled(True)
CP.SHOT_WAIT = 1.2
camera.STALL_S = 4.0  # la soglia vera: al primo clic non è ancora passata, deve bastare l'attesa dello scatto
vero_fermo = cam._fermo
cam._fermo = lambda s=None: vero_fermo()  # guasto voluto: lo scatto non dice quanto ha aspettato
cam.state.setText("")
cam.btn_shot.click()
spin(0.1)
check("X2 guasto voluto «lo scatto guarda solo la soglia lunga»: al primo clic resta in silenzio, S8 se ne accorge",
      "non manda più immagini" not in cam.state.text(), cam.state.text())
del cam._fermo
camera.IDLE_AFTER = 0.4
time.sleep(1.0)
camera.IDLE_AFTER = vecchio_idle
cam.btn_shot.click()  # aspetta un fotogramma nuovo, che non arriva
spin(0.1)
check("S8 «Scatta ora» dopo il riposo con la telecamera che non risponde: già al primo clic compare l'avviso",
      "non manda più immagini" in cam.state.text(), cam.state.text())
riposo.viva = True
riposo.get(after=time.time(), timeout=1.0)
cam.tick()
spin(0.1)
check("S8b appena arriva un fotogramma nuovo l'avviso sparisce da solo", "non manda più immagini" not in cam.state.text(),
      cam.state.text())
riposo.viva = False
camera.IDLE_AFTER = 0.4
time.sleep(1.0)
camera.IDLE_AFTER = vecchio_idle
lenta = riposo
vera_grab = Finta._grab
lenta._grab = lambda: (time.sleep(0.5), setattr(lenta, "viva", True), vera_grab(lenta))[2]  # si sveglia in mezzo secondo
cam.state.setText("")
cam.btn_shot.click()
spin(0.1)
check("S8c telecamera lenta a svegliarsi ma viva: «Scatta ora» mette la foto e non dà nessun avviso",
      "non manda più immagini" not in cam.state.text(), cam.state.text())
CP.SHOT_WAIT = 2.0
camera.STALL_S = 0.6
del lenta._grab
cam._close_src()
viva = Finta()
cam.src = viva
viva.get(after=0, timeout=1.0)
viva.viva = False
t0 = time.time()
while time.time() - t0 < 1.2:
    cam.tick()
    spin(0.1)
chiuse = []
vera_close = cam._close_src
cam._close_src = lambda: (chiuse.append(cam.src), vera_close())[1]
vera_lista = CP.list_cameras
CP.list_cameras = lambda skip=(): []
cam.search(manual=True)
spin(0.3)
check("S9 ⟳ con la telecamera ferma: FreeLaserCut la chiude per riaprirla (prima la lasciava com'era)",
      chiuse[:1] == [viva] and viva.chiusa, (chiuse, viva.chiusa))
t0 = time.time()
while cam._searching and time.time() - t0 < 5:
    spin(0.1)
ok2 = Finta()
cam.src = ok2
ok2.get(after=0, timeout=1.0)
chiuse.clear()
cam._searching = False
cam.search(manual=True)
spin(0.3)
check("S10 ⟳ con una telecamera che funziona: resta aperta com'era", chiuse == [] and not ok2.chiusa, chiuse)
t0 = time.time()
while cam._searching and time.time() - t0 < 5:
    spin(0.1)
CP.list_cameras = vera_lista
cam._close_src = vera_close

# guasti voluti
cam._searching = False
ferma2 = Finta()
cam.src = ferma2
ferma2.viva = False
vera_stalled = camera._FrameSource.stalled
camera._FrameSource.stalled = lambda self, s=None: 0.0  # come la 0.23.13: nessuno si accorge che è ferma
t0 = time.time()
cam.state.setText("")
while time.time() - t0 < 1.2:
    cam.tick()
    spin(0.1)
check("X1 guasto voluto «nessuno si accorge che è ferma»: S7 se ne accorge (nessun avviso)",
      "non manda più immagini" not in cam.state.text())
camera._FrameSource.stalled = vera_stalled
cam._close_src()
camera.STALL_S = vecchio_stall

# ------------------------------------------------------------------ D: data dell'ultimo errore
d = tempfile.mkdtemp()
open(os.path.join(d, "flc.log"), "w", encoding="utf-8").write(
    "\n=== 2026-11-21 13:49:32  FreeLaserCut 0.21.1\nTraceback (most recent call last):\n"
    '  File "x.py", line 1, in f\nRuntimeError: oggetto già cancellato\n'
    "\n=== 2026-12-07 22:28:19  FreeLaserCut 0.23.13\nAggiornata l'AppImage ~/FreeLaserCut.AppImage\n")
check("D1 l'ultimo errore è quello di prima (la riga non cambia: chi riceve ci riconosce i rapporti uguali)",
      diag.last_error_text(d) == "RuntimeError: oggetto già cancellato", diag.last_error_text(d))
check("D2 …e ora si sa quando è stato scritto e con quale versione (non quella dell'ultimo avvio)",
      diag.last_error_when(d) == "2026-11-21 13:49:32 · versione 0.21.1", diag.last_error_when(d))
d2 = tempfile.mkdtemp()
open(os.path.join(d2, "flc_crash.log"), "w", encoding="utf-8").write(
    "=== avvio 2026-12-01 10:00:00  FreeLaserCut 0.23.10\nValueError: uno\n"
    "=== avvio 2026-12-06 09:00:00  FreeLaserCut 0.23.12\nValueError: due\n")
check("D3 registro degli avvii: data e versione dell'avvio in cui è successo l'ultimo errore",
      diag.last_error_text(d2) == "ValueError: due" and diag.last_error_when(d2) == "2026-12-06 09:00:00 · versione 0.23.12",
      diag.last_error_when(d2))
d3 = tempfile.mkdtemp()
open(os.path.join(d3, "flc.log"), "w", encoding="utf-8").write("RuntimeError: senza intestazione\n")
check("D4 errore senza intestazione, registri vuoti o mancanti: nessuna data, nessun errore del programma",
      diag.last_error_when(d3) == "" and diag.last_error_when(tempfile.mkdtemp()) == ""
      and diag.last_error_text(tempfile.mkdtemp()) == "")
vera_cfg = diag.config_dir
diag.config_dir = lambda: d
riass = diag.summary_text()
diag.config_dir = vera_cfg
righe = riass.splitlines()
k = next((i for i, r in enumerate(righe) if r.startswith("Ultimo errore del programma: ")), -1)
check("D5 nel riassunto del rapporto: la riga dell'errore com'era e, sotto, quando è stato scritto",
      k >= 0 and righe[k] == "Ultimo errore del programma: RuntimeError: oggetto già cancellato"
      and "scritto il 2026-11-21 13:49:32 · versione 0.21.1" in righe[k + 1], righe[k:k + 2] if k >= 0 else riass[-200:])
import re  # noqa: E402

gs = open(os.path.join(ROOT, "tools", "rapporti", "Codice.gs"), encoding="utf-8").read()
m = re.search(r"Ultimo errore del programma: \(\.\*\)", gs)
check("D6 chi riceve i rapporti legge solo la riga dell'errore (fino a fine riga): la data sotto non la cambia",
      m is not None and (re.search(r"Ultimo errore del programma: (.*)", riass) or [None, ""])[1]
      == "RuntimeError: oggetto già cancellato")

# ------------------------------------------------------------------ L: Lucio
from freelasercut.lucio.motore import Lucio  # noqa: E402

VERE = {
    "it": ("Se ho 10 oggetti da tagliare, faccio partire il taglio e mi rendo conto di averne selezionati solo 8. Come "
           "posso aggiungere quelli dimenticati in modo che al termine dei tagli degli 8 selezionati il laser continui "
           "sugli altri 2 senza il mio intervento?",
           "come si aggiorna la foto del piano di lavoro della telecamera?\nho provato in vari modi, ma riesco ad "
           "aggiornarla solo riavviando il programma,il che non è proprio ottimale, ho provato a cliccare varie volte "
           "il pulsante \"Scatta ora\" ma non succede nulla,puoi aiutarmi,il mio Laser è un Atomstack con telecamera "
           "del piano Atomstack modello AC1 configurata e calibrata"),
    "en": ("I forgot two objects and the cut has already started, how can I add them?",
           "The camera photo of the bed doesn't update, capture now does nothing"),
    "de": ("Ich habe zwei Objekte vergessen und der Schnitt läuft schon, wie füge ich sie hinzu?",
           "Das Kamerafoto der Arbeitsfläche aktualisiert sich nicht, Jetzt aufnehmen macht nichts"),
}
for lg, (q1, q2) in VERE.items():
    lu = Lucio(lingua=lg)
    e1, s1 = lu.rispondi(q1)
    lu.prima = None
    e2, s2 = lu.rispondi(q2)
    check(f"L1 [{lg}] le due domande del 7/12 (in italiano con le parole di chi le ha scritte) hanno la loro risposta",
          e1 == "risposta" and s1[0]["id"] == "aggiungere_a_lavoro_partito" and e2 == "risposta"
          and s2[0]["id"] == "foto_piano_ferma", (e1, [x["id"] for x in s1], e2, [x["id"] for x in s2]))
from freelasercut.lucio import schede_de, schede_en, schede_it  # noqa: E402

NUOVE_0712 = ["aggiungere_a_lavoro_partito", "foto_piano_ferma"]
ids = [[s["id"] for s in m_.SCHEDE] for m_ in (schede_it, schede_en, schede_de)]
check("L2 le schede nuove ci sono nelle tre lingue, nello stesso ordine, senza doppioni",
      all(n in ids[0] for n in NUOVE_0712) and ids[0].index(NUOVE_0712[0]) < ids[0].index(NUOVE_0712[1])
      and ids[0] == ids[1] == ids[2] and len(set(ids[0])) == len(ids[0]))


def nuove(m_):
    """Le due schede del 7/12, cercate per nome (dalla 0.23.15 non sono più le ultime dell'elenco)."""
    return [s for s in m_.SCHEDE if s["id"] in NUOVE_0712]



sorgenti = ""
for base, _dirs, files in os.walk(os.path.join(ROOT, "freelasercut")):
    if "lucio" in base:
        continue
    for f in files:
        if f.endswith(".py"):
            sorgenti += open(os.path.join(base, f), encoding="utf-8").read()
mancano = []
for m_ in (schede_it, schede_en, schede_de):
    for s in nuove(m_):
        for r in s["refs"]:
            if r.startswith("T:") and ('"' + r[2:] + '"') not in sorgenti:
                mancano.append((m_.__name__[-2:], r))
check("L3 i comandi citati dalle schede nuove esistono nel programma, scritti così", not mancano, mancano)
cat = {lg: json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
       for lg in ("en", "de")}
nomi = ["Solo gli oggetti selezionati", "Avvia", "Partenza", "Coordinate assolute", "Scatta ora",
        "Mostra la foto sotto il piano di lavoro (aggiornata dal vivo)"]
male = []
for lg, m_ in (("en", schede_en), ("de", schede_de)):
    testo = " ".join(s["risposta"] for s in nuove(m_))
    male += [(lg, n) for n in nomi if "«" + cat[lg][n] + "»" not in testo]
testo_it = " ".join(s["risposta"] for s in nuove(schede_it))
male += [("it", n) for n in nomi if "«" + n + "»" not in testo_it]
check("L4 nelle risposte i nomi dei comandi sono quelli che la persona vede nella sua lingua", not male, male)
frase = "La telecamera non manda più immagini: sotto il piano resta l'ultima foto. Premi ⟳ per riaprirla; se non basta, " \
        "stacca e riattacca il suo cavo USB."
manca = [lg for lg in ("en", "es", "fr", "pt", "de")
         if not json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8")).get(frase)]
check("L5 l'avviso della telecamera ferma è tradotto nelle cinque lingue", not manca, manca)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
