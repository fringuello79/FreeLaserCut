# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.15, rapporto FLC-20261208-1713-1FAA (Evoluzione2): una foto in scala di grigi a 6000 mm/min parte bene e poi va
a scatti. Misure del rapporto: servono 617–840 righe al secondo, ne passano 410–440 perché la finestra di invio è di
127 byte e la scheda risponde ogni 18 ms circa; lavoro +32%. La scheda ([VER:V1.055.Oct 13 2023:] [OPT:HLSW,512,2048])
dichiara un buffer di 2048 byte, ma FreeLaserCut usa il buffer grande solo sulle schede «note» (LGT, grblHAL,
FluidNC), perché su altre le risposte si perdevano (Acmer, Falcon A1).

Funzione in prova: la **prova del buffer**. A scheda ferma si manda una pausa (G4) e, dietro, tante pause da zero
secondi quante ne servono a riempire il buffer dichiarato: nessun movimento, niente laser, nessuno stato cambiato.
Tornano tutte le risposte → la scheda usa il buffer grande e l'esito si ricorda (firma = [VER] + [OPT]); ne tornano
meno → resta la finestra prudente e si ricorda «no». Se poi una verifica o un lavoro si fermano, la fiducia si toglie.

P  la prova (scheda onesta, buffer vero più piccolo del dichiarato, risposte perse, scheda non ferma)
R  esito ricordato, schede note e schede piccole invariate
T  fiducia tolta · L  un lavoro vero con la finestra grande · U  finestra principale e rapporto · X  guasti voluti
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
os.environ.pop("FLC_SIM_NEGATIVE", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Discard))
from freelasercut import diag  # noqa: E402
from freelasercut.grbl import RX_BUFFER, SIM_PORT, GrblController  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def until(fn, t=10.0):
    e = time.time() + t
    while time.time() < e and not fn():
        app.processEvents()
        time.sleep(0.01)
    return fn()


INFO_1FAA = "[VER:V1.055.Oct 13 2023:]\r\n[OPT:HLSW,512,2048]\r\n[MSG:Mode=STA:SSID=:Status=Not connected]\r\n"
FIRMA = "[VER:V1.055.Oct 13 2023:] [OPT:HLSW,512,2048]"
INFO_NOTA = "[LGT V1.2.3]\r\n[VER:1.1.2023080801:]\r\n[OPT:VPH,63,256]\r\n"
INFO_PICCOLA = "[VER:1.1h.20190825:]\r\n[OPT:V,15,128]\r\n"


def scheda(info, prova=True, memoria=None, cap=None, perdi=(), ferma=True):
    """-> collegamento al simulatore travestito da un'altra scheda, già letta con $I."""
    c = GrblController()
    c.PROBE_DWELL_S, c.PROBE_WAIT_S = 0.3, 1.5
    c.probe_sim = True  # il simulatore di solito è fuori dalla prova
    c.buffer_probe_on = prova
    c.buffer_memory = dict(memoria or {})
    c.viste = []
    c.note.connect(c.viste.append)
    c.errori = []
    c.error_raised.connect(lambda *a: c.errori.append(a))
    c.esiti = []
    c.buffer_probed.connect(lambda f, ok: c.esiti.append((f, ok)))
    c.connect_port(SIM_PORT)
    c.sim.speedup = 50
    until(lambda: c.board_settings)
    until(lambda: c.last_status.get("state") == "Idle")
    c.sim.info_text = info
    c.sim.rx_cap = cap
    if not ferma:
        c.sim.state = "Alarm"
        until(lambda: c.last_status.get("state") == "Alarm", 3)
    mandate = []
    vera = c.sim.write

    def scrivi(data):
        mandate.append(bytes(data))
        return vera(data)
    c.sim.write = scrivi
    c.mandate = mandate
    base = c.sim._oks
    c.sim.lose_ok_at = {base + 1 + k for k in perdi}  # il primo «ok» dopo è quello di $I
    c.request_info()
    until(lambda: any("OPT" in ln for ln in c.board_info))
    return c


def righe(c):
    """Le righe mandate alla scheda (senza i «?» dello stato, che viaggiano in mezzo)."""
    return [ln for ln in b"".join(c.mandate).decode(errors="replace").replace("?", "").split("\n") if ln]


def righe_g4(c):
    return [ln for ln in righe(c) if ln.startswith("G4")]


def chiudi(c):
    c.disconnect_port()
    until(lambda: not c.connected, 3)


# ------------------------------------------------------------------ P. la prova
print("P. la prova del buffer")
c = scheda(INFO_1FAA, prova=False)
time.sleep(1.6)
app.processEvents()
check("P1 funzioni in prova chiuse: la scheda del rapporto resta a 127 byte e non parte nessuna riga di prova",
      c.rx_buffer == RX_BUFFER and not c.trusted_buffer and c.buffer_declared == 2048 and not righe_g4(c)
      and not c.buffer_memory, (c.rx_buffer, righe_g4(c)[:2]))
chiudi(c)

c = scheda(INFO_1FAA)
pos0 = tuple(c.last_status.get("MPos") or ())
until(lambda: c.esiti, 6)
g4 = righe_g4(c)
byte_prova = sum(len(x) + 1 for x in g4)
check("P2 scheda onesta: la prova passa, la finestra diventa 1022 byte, l'esito è ricordato con la firma della scheda",
      c.esiti == [(FIRMA, True)] and c.rx_buffer == 1022 and c.buffer_probed_ok and c.buffer_memory == {FIRMA: "ok"}
      and not c.trusted_buffer, (c.esiti, c.rx_buffer, c.buffer_memory))
check("P3 la prova è fatta solo di pause: la prima vera, le altre da zero secondi, in tutto quasi 1022 byte",
      g4 and g4[0] == "G4 P0.3" and set(g4[1:]) == {"G4 P0"} and 1022 - 6 <= byte_prova <= 1022
      and len(g4) == len([x for x in righe(c) if x != "$I"]), (g4[:2], byte_prova, righe(c)[:3]))
until(lambda: c.last_status.get("state") == "Idle", 3)
check("P4 dopo la prova la testa è dov'era, la scheda è ferma, nessuna finestra d'errore e niente in coda",
      tuple(c.last_status.get("MPos") or ()) == pos0 and c.last_status.get("state") == "Idle" and not c.errori
      and not c.busy, (c.last_status, c.errori))
check("P5 nel registro della comunicazione c'è scritto che cosa si è provato e com'è andata",
      any("prova del buffer:" in v and "righe" in v for v in c.viste)
      and any("prova del buffer: superata" in v for v in c.viste), c.viste)
chiudi(c)

c = scheda(INFO_1FAA, cap=300)  # dichiara 2048 ma ne ha 300 davvero
until(lambda: c.esiti, 8)
check("P6 buffer vero più piccolo di quello dichiarato: la prova non passa, finestra a 127 byte, ricordato «no»",
      c.esiti == [(FIRMA, False)] and c.rx_buffer == RX_BUFFER and not c.buffer_probed_ok
      and c.buffer_memory == {FIRMA: "no"}, (c.esiti, c.rx_buffer))
check("P7 …senza finestre d'errore (le righe rovinate dalla perdita di byte sono della prova) e con le code libere",
      not c.errori and not c.busy, (c.errori, c.busy))
c.sim.rx_cap = None
letti = c.settings_reads
c.request_settings()
check("P8 …e subito dopo la scheda risponde ai comandi normali (le impostazioni si rileggono)",
      until(lambda: c.settings_reads > letti, 5))
chiudi(c)

c = scheda(INFO_1FAA, perdi=(40, 41, 42))  # perde tre risposte sotto raffica
until(lambda: c.esiti, 8)
check("P9 scheda che perde risposte sotto raffica (come Acmer e Falcon A1): prova non superata, resta prudente",
      c.esiti == [(FIRMA, False)] and c.rx_buffer == RX_BUFFER and c.buffer_memory == {FIRMA: "no"} and not c.errori,
      (c.esiti, c.rx_buffer))
chiudi(c)

c = scheda(INFO_1FAA, ferma=False)  # in allarme: non è il momento
time.sleep(2.2)
app.processEvents()
check("P10 scheda non ferma (allarme): la prova aspetta, non manda niente e non decide niente",
      not righe_g4(c) and not c.esiti and c.rx_buffer == RX_BUFFER and not c.buffer_memory, (righe_g4(c)[:2], c.esiti))
c.sim.state = "Idle"
until(lambda: c.esiti, 8)
check("P11 …e parte da sola quando la scheda torna ferma", c.esiti == [(FIRMA, True)] and c.rx_buffer == 1022, c.esiti)
chiudi(c)

# ------------------------------------------------------------------ R. esito ricordato, schede note e piccole
print("R. esito ricordato")
c = scheda(INFO_1FAA, memoria={FIRMA: "ok"})
time.sleep(1.6)
app.processEvents()
check("R1 esito «ok» ricordato: finestra grande subito, senza rifare la prova", c.rx_buffer == 1022
      and c.buffer_probed_ok and not righe_g4(c) and not c.esiti, (c.rx_buffer, righe_g4(c)[:2]))
chiudi(c)
c = scheda(INFO_1FAA, memoria={FIRMA: "no"})
time.sleep(1.6)
app.processEvents()
check("R2 esito «no» ricordato: finestra prudente e nessuna prova", c.rx_buffer == RX_BUFFER and not righe_g4(c)
      and not c.buffer_probed_ok, (c.rx_buffer, righe_g4(c)[:2]))
chiudi(c)
c = scheda(INFO_NOTA)
time.sleep(1.6)
app.processEvents()
check("R3 scheda nota (LGT): come prima, buffer dichiarato usato subito e nessuna prova", c.trusted_buffer
      and c.rx_buffer == 254 and not righe_g4(c) and not c.buffer_memory, (c.rx_buffer, righe_g4(c)[:2]))
chiudi(c)
c = scheda(INFO_PICCOLA)
time.sleep(1.6)
app.processEvents()
check("R4 scheda con il buffer piccolo (128): niente da provare", c.rx_buffer == RX_BUFFER and not righe_g4(c)
      and not c.buffer_memory)
chiudi(c)

# ------------------------------------------------------------------ L. un lavoro vero con la finestra grande
print("L. lavoro")
JOB = (["G90 G21", "M5 S0", "M4 S0", "G0 X10 Y10", "G1 X10.1 S0 F6000"]
       + [f"X{10.1 + 0.119 * (i % 400):.3f} S{100 + i % 300}" for i in range(3000)] + ["M5 S0", "G0 X0 Y0"])
c = scheda(INFO_1FAA)
until(lambda: c.esiti, 6)
fin = []
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
massimo = [0]
vera_pump = c._pump


def pompa():
    vera_pump()
    with c._lock:
        massimo[0] = max(massimo[0], sum(x.length for x in c._inflight))
c._pump = pompa
c.stream_job(JOB)
until(lambda: fin, 60)
check("L1 un lavoro di 3000 righe corte con la finestra della prova: finisce bene, nessuna risposta persa",
      fin and fin[0][0] and c.lost_replies == 0 and c.buffer_probed_ok, (fin, c.lost_replies))
check("L2 …e in viaggio ci sono davvero più di 127 byte (fino a 1022)", 127 < massimo[0] <= 1022, massimo[0])
c._pump = vera_pump

# ------------------------------------------------------------------ T. fiducia tolta
print("T. fiducia tolta")
c.esiti.clear()
c.buffer_revoke("prova")
check("T1 un problema durante un lavoro o una verifica toglie la fiducia: 127 byte, ricordato «no», fatto sapere",
      c.rx_buffer == RX_BUFFER and not c.buffer_probed_ok and c.buffer_memory == {FIRMA: "no"}
      and c.esiti == [(FIRMA, False)], (c.rx_buffer, c.buffer_memory, c.esiti))
c.esiti.clear()
c.buffer_revoke("di nuovo")
check("T2 togliere la fiducia due volte non fa niente la seconda", not c.esiti)
chiudi(c)
c = scheda(INFO_NOTA)
c.buffer_revoke("non la riguarda")
check("T3 una scheda nota non viene toccata (il suo buffer non viene dalla prova)", c.rx_buffer == 254
      and c.trusted_buffer and not c.buffer_memory)
chiudi(c)
c = scheda(INFO_1FAA)
until(lambda: c.esiti, 6)
c.sim.drop_check_after = 5  # in verifica, dalla sesta riga la scheda non risponde più
c.check_full = True  # la verifica rapida manderebbe solo poche righe
finiti = []
c.check_finished.connect(finiti.append)
c.check_job(JOB[:400])
until(lambda: finiti, 40)
check("T4 verifica che si ferma con la finestra della prova: fiducia tolta e ricordata, finestra prudente",
      finiti and c.rx_buffer == RX_BUFFER and c.buffer_memory.get(FIRMA) == "no" and not c.buffer_probed_ok,
      (bool(finiti), c.rx_buffer, c.buffer_memory))
chiudi(c)

# ------------------------------------------------------------------ U. finestra principale e rapporto
print("U. finestra principale e rapporto")
from freelasercut import admin  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
check("U1 senza le funzioni in prova la prova del buffer è spenta", w.ctl.buffer_probe_on is False)
admin.set_unlocked(w.qs, True)
w._apply_admin()
check("U2 con le funzioni in prova è accesa", w.ctl.buffer_probe_on is True)
w.ctl.buffer_memory["firma di prova"] = "ok"
w.ctl.buffer_probed.emit("firma di prova", True)
app.processEvents()
salvato = json.loads(w.qs.value("buffer_probe", "") or "{}")
check("U3 l'esito si salva nelle impostazioni…", salvato == {"firma di prova": "ok"}, salvato)
w.ctl.buffer_memory = {}
w._apply_admin()
check("U4 …e si ricarica (solo «ok» e «no»: un file rovinato non fa danni)", w.ctl.buffer_memory == {"firma di prova": "ok"})
w.qs.setValue("buffer_probe", "{rotto")
w._apply_admin()
check("U5 impostazione rovinata: memoria vuota, nessun errore", w.ctl.buffer_memory == {})
w.qs.setValue("buffer_probe", json.dumps({"a": "ok", "b": "forse", "c": 3}))
w._apply_admin()
check("U6 valori sconosciuti scartati", w.ctl.buffer_memory == {"a": "ok"}, w.ctl.buffer_memory)
admin.set_unlocked(w.qs, False)
w._apply_admin()
check("U7 richiuse le funzioni in prova, la prova si spegne", w.ctl.buffer_probe_on is False)
riass = diag.summary_text(win=w)
riga = next((r for r in riass.splitlines() if r.startswith("Velocità della porta:")), "")
check("U8 il rapporto dice il buffer dichiarato e com'è andata la prova", "dichiarato" in riga
      and "prova del buffer:" in riga and "buffer grande provato:" in riga, riga)

# ------------------------------------------------------------------ I. il profilo dice la scheda di adesso
print("I. identità della scheda nel profilo")
from freelasercut.profile import MachineProfile  # noqa: E402

IMP = {"30": "1000", "31": "50", "32": "1", "110": "35000", "111": "20000", "130": "365", "131": "305"}
vecchio = MachineProfile()
vecchio.vendor_fw, vecchio.board = "LGT V1.2.3", "LS_ESP32-SIM"  # lasciati da una lettura del simulatore
p1 = MachineProfile.from_machine(IMP, INFO_1FAA.split("\r\n"), base=vecchio)
check("I1 letta una scheda vera che non dice il nome del firmware: quello di prima non resta nel profilo",
      p1.vendor_fw == "" and p1.board == "" and p1.firmware == "V1.055.Oct 13 2023" and p1.rx_buffer == 2048,
      (p1.vendor_fw, p1.board, p1.firmware))
p2 = MachineProfile.from_machine(IMP, ["[LGT V1.2.3]", "[VER:1.1.2023080801:]", "[OPT:VPH,63,256]",
                                       "[MSG:FW:LGT V1.2.3|MB:LS_ESP32-SIM]"], base=MachineProfile())
check("I2 una scheda che lo dice: nome del firmware e della scheda letti come prima",
      p2.vendor_fw == "LGT V1.2.3" and p2.board == "LS_ESP32-SIM", (p2.vendor_fw, p2.board))
vecchio2 = MachineProfile()
vecchio2.vendor_fw, vecchio2.board = "LGT V1.2.3", "LS_ESP32"
p3 = MachineProfile.from_machine(IMP, None, base=vecchio2)
p4 = MachineProfile.from_machine(IMP, [], base=vecchio2)
check("I3 se la scheda non ha risposto a $I, quello che si sapeva resta", p3.vendor_fw == "LGT V1.2.3"
      and p4.board == "LS_ESP32")

# ------------------------------------------------------------------ X. guasti voluti
print("X. guasti voluti")
vera_watch = GrblController._watch_probe
vera_end = GrblController._probe_end


def fine_guasta(self, ok, come):  # guasto: la prova passa comunque
    return vera_end(self, True, come)


GrblController._probe_end = fine_guasta
c = scheda(INFO_1FAA, cap=300)
until(lambda: c.esiti, 8)
check("X1 guasto «la prova passa comunque»: P6 se ne accorge (finestra grande su un buffer da 300 byte)",
      c.rx_buffer == 1022 and c.buffer_memory == {FIRMA: "ok"})
GrblController._probe_end = vera_end
chiudi(c)
vera_revoke = GrblController.buffer_revoke
GrblController.buffer_revoke = lambda self, perche: None  # guasto: la fiducia non si toglie mai
c = scheda(INFO_1FAA)
until(lambda: c.esiti, 6)
c.sim.drop_check_after = 5
c.check_full = True
finiti = []
c.check_finished.connect(finiti.append)
c.check_job(JOB[:400])
until(lambda: finiti, 40)
check("X2 guasto «la fiducia non si toglie mai»: T4 se ne accorge (resta ricordato «ok»)",
      c.buffer_memory.get(FIRMA) == "ok")
GrblController.buffer_revoke = vera_revoke
chiudi(c)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
