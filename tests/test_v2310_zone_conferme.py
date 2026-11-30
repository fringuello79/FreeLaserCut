# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.10 (Ale, 30/11 18:30–18:45): zone vietate, conferme e casi particolari.

- Homing con zone attive: conferma ogni volta (l'homing va dritto verso l'angolo, non si calcola il percorso).
- Frecce prima dell'homing: una conferma per collegamento; dopo l'homing nessuna domanda (protezione automatica).
- Posizione persa (allarme, riavvio della scheda): come senza homing.
- Macchina senza finecorsa: «la testa era nello 0?» una volta per collegamento, con «Non chiedere più».
- Rotativo sul Y: zone spente (con avviso); sulla Z: avviso, zone attive.
- Zona spenta: resta nel progetto, grigia, non conta. Dal messaggio che blocca un lavoro si spegne una zona del
  progetto (con conferma), mai una della macchina.
- Progetto aperto con un'altra macchina: si chiede se le zone valgono anche qui.
- Partenza dalla testa con zone del progetto: avviso nella finestra di avvio.
Uso: python tests/test_v2310_zone_conferme.py [classica|banco]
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


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
DOMANDE = []
RISP = [QMessageBox.Yes]


def finta_domanda(*a, **k):
    DOMANDE.append(a[2] if len(a) > 2 else "")
    return RISP[0]


QMessageBox.question = staticmethod(finta_domanda)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
ESEGUI = []
QMessageBox.exec = lambda self: (ESEGUI.append(self.text()), RISP[0])[1]

from freelasercut.core import zona as Z  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import zone_ui  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


w = MainWindow()
c = w.ctl
sent, msgs, fin = [], [], []
c.line_sent.connect(sent.append)
c.message.connect(msgs.append)
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
check("A0 la finestra mette la domanda delle zone sul controllo", c.zone_confirm is not None)
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None and c.last_status.get("state") in ("Idle", "Alarm"))
p = w.profile
p.homing = True
bx, by = float(p.bed_x), float(p.bed_y)
# zona della macchina in mezzo al piano (telaio = piano non ruotato)
p.zones = [{"forma": "rett", "x": bx / 2 - 10, "y": by / 2 - 10, "w": 20, "h": 20, "nome": "perno"}]
w._zg_cache = None
check("A1 con una zona la Guardia c'è", c.zone_guard() is not None)

# ------------------------------------------------------------------ homing
DOMANDE.clear()
sent.clear()
RISP[0] = QMessageBox.No
c.home()
spin(0.3)
check("B1 homing con zone attive: chiede, e con «No» non parte", len(DOMANDE) == 1 and "homing" in DOMANDE[0].lower()
      and "$H" not in sent and any("annullato" in m for m in msgs), (DOMANDE, sent[-3:]))
RISP[0] = QMessageBox.Yes
c.home()
until(lambda: c.homed_once and c.homed and c.last_status.get("state") == "Idle", 30)
check("B2 con «Sì» parte", "$H" in sent and len(DOMANDE) == 2 and c.homed)
c.send_line("$H")
spin(0.2)
check("B3 anche «$H» scritto a mano chiede", len(DOMANDE) == 3)
until(lambda: c.last_status.get("state") == "Idle", 30)

# ------------------------------------------------------------------ frecce
DOMANDE.clear()
sent.clear()
c.jog(-3, 0, 3000)
spin(0.3)
check("C1 dopo l'homing: frecce senza domande", not DOMANDE and any(s.startswith("$J=") for s in sent))
until(lambda: c.last_status.get("state") == "Idle", 10)
c.homed = False  # posizione persa (allarme o riavvio della scheda)
sent.clear()
fin.clear()
c.stream_job(["G90 G21", "G0 X1 Y1", "M5"])
until(lambda: fin, 5)
check("C2 posizione persa: il lavoro non parte (fai prima l'homing)", fin and not fin[-1][0]
      and "homing" in fin[-1][1], fin)
RISP[0] = QMessageBox.No
c.jog(-2, 0, 3000)
spin(0.3)
check("C3 frecce senza posizione: chiede, con «No» niente", len(DOMANDE) == 1 and "frecce" in DOMANDE[0]
      and not any(s.startswith("$J=") for s in sent), sent)
RISP[0] = QMessageBox.Yes
c.jog(-2, 0, 3000)
spin(0.3)
until(lambda: c.last_status.get("state") == "Idle", 10)
c.jog(-2, 0, 3000)
spin(0.3)
check("C4 con «Sì» vanno, e la seconda freccia non chiede più", len(DOMANDE) == 2
      and len([s for s in sent if s.startswith("$J=")]) == 2, (DOMANDE, sent))
until(lambda: c.last_status.get("state") == "Idle", 10)
c._zone_jog_ok = False  # nuovo collegamento: come in connect_port
c.jog(-1, 0, 3000)
spin(0.3)
check("C5 a un nuovo collegamento chiede di nuovo", len(DOMANDE) == 3)
until(lambda: c.last_status.get("state") == "Idle", 10)
c.homed = True

# ------------------------------------------------------------------ senza finecorsa
p.homing = False
c._zone_zero_ok = False
ESEGUI.clear()
sent.clear()
RISP[0] = QMessageBox.No
c.jog(-1, 0, 3000)
spin(0.3)
check("D1 senza finecorsa: «la testa era nello 0?», con «No» niente", len(ESEGUI) == 1 and "finecorsa" in ESEGUI[0]
      and not any(s.startswith("$J=") for s in sent), ESEGUI)
RISP[0] = QMessageBox.Yes
c.jog(-1, 0, 3000)
spin(0.3)
until(lambda: c.last_status.get("state") == "Idle", 10)
c.jog(-1, 0, 3000)
spin(0.3)
check("D2 con «Sì» va, e per questo collegamento non chiede più", len(ESEGUI) == 2
      and len([s for s in sent if s.startswith("$J=")]) == 2, (ESEGUI, sent))
until(lambda: c.last_status.get("state") == "Idle", 10)
c._zone_zero_ok = False
p.zone_zero_noask = True
c.jog(-1, 0, 3000)
spin(0.3)
check("D3 con «Non chiedere più» salvato nel profilo: nessuna domanda", len(ESEGUI) == 2)
until(lambda: c.last_status.get("state") == "Idle", 10)
p.zone_zero_noask = False
p.homing = True

# ------------------------------------------------------------------ rotativo
msgs.clear()
c.rotary_y = True
g1 = c.zone_guard()
g2 = c.zone_guard()
check("E1 rotativo sul Y: zone spente, avviso una volta sola", g1 is None and g2 is None
      and len([m for m in msgs if "Rotativo sul Y" in m]) == 1, msgs)
c.rotary_y, c.rotary_z = False, True
c.zone_guard()
check("E2 rotativo sulla Z: zone attive, avviso", c.zone_guard() is not None and any("Rotativo sulla Z" in m for m in msgs))
c.rotary_z = False
c.zone_guard()

# ------------------------------------------------------------------ zone spente, rifiuto, progetto
p.zones = []
w.editor.doc.zones = [{"forma": "rett", "x": bx / 2 - 10, "y": by / 2 - 10, "w": 20, "h": 20, "nome": "vite"}]
w._zg_cache = None
check("F1 zona del progetto: la Guardia c'è", c.zone_guard() is not None)
rif = {"lavoro": True, "msg": "lavoro nella zona vietata vite", "zona": 0}
zone_ui.accendi(w, rif)
bottoni = [w.banner_buttons.itemAt(i).widget().text() for i in range(w.banner_buttons.count())]
check("F2 lavoro rifiutato per una zona del progetto: il messaggio offre di spegnerla", any("Spegni" in b for b in bottoni),
      bottoni)
RISP[0] = QMessageBox.No
check("F3 alla conferma «No» resta accesa", not zone_ui.spegni_zona(w, 0) and c.zone_guard() is not None)
RISP[0] = QMessageBox.Yes
ok = zone_ui.spegni_zona(w, 0)
w._zg_cache = None
check("F4 con «Sì» la zona resta nel progetto ma spenta, e non conta più", ok and w.editor.doc.zones[0].get("spenta")
      and c.zone_guard() is None)
dis = zone_ui.disegno(w)
check("F5 sul piano resta, segnata come spenta", len(dis) == 1 and dis[0]["spenta"])
w.editor.doc.zones = [dict(w.editor.doc.zones[0], spenta=False)]
p.zones = [{"forma": "rett", "x": 10, "y": 10, "w": 20, "h": 20, "nome": "morsetto"}]
w._zg_cache = None
zone_ui.guardia(w)
rif = {"lavoro": True, "msg": "lavoro nella zona vietata morsetto", "zona": 0}
zone_ui.accendi(w, rif)
bottoni = [w.banner_buttons.itemAt(i).widget().text() for i in range(w.banner_buttons.count())]
check("F6 zona della macchina: nessun pulsante per spegnerla", not any("Spegni" in b for b in bottoni), bottoni)
check("F7 zona della macchina non si spegne da qui", not zone_ui.spegni_zona(w, 0))
# indice della Guardia con una zona spenta prima: la zona accesa giusta
p.zones = [{"forma": "rett", "x": 10, "y": 10, "w": 20, "h": 20, "nome": "a", "spenta": True},
           {"forma": "rett", "x": 60, "y": 10, "w": 20, "h": 20, "nome": "b"}]
w._zg_cache = None
zone_ui.guardia(w)
check("F8 con una zona spenta prima, l'indice della Guardia porta alla zona giusta", zone_ui.indice_zona(w, 0) == 1)

# salva / rileggi
from freelasercut.core.document import Document  # noqa: E402

d = w.editor.doc
d.zones = [{"forma": "rett", "x": 5, "y": 5, "w": 10, "h": 10, "nome": "z", "spenta": True}]
d.zones_machine = "Macchina X"
path = os.path.join(TMP, "z.flcut")
d.save(path)
r = Document.load(path)
check("G1 progetto salvato e riaperto: zona spenta e nome della macchina restano",
      r.zones and r.zones[0].get("spenta") is True and r.zones_machine == "Macchina X", (r.zones, r.zones_machine))
w.editor.doc.zones = [{"forma": "rett", "x": 5, "y": 5, "w": 10, "h": 10, "nome": "z"}]
w.editor.doc.zones_machine = "Un'altra macchina"
DOMANDE.clear()
RISP[0] = QMessageBox.No
zone_ui.progetto_aperto(w)
check("G2 progetto fatto con un'altra macchina: chiede; «No» = zone spente", len(DOMANDE) == 1
      and "Un'altra macchina" in DOMANDE[0] and w.editor.doc.zones[0].get("spenta") is True)
w.editor.doc.zones = [{"forma": "rett", "x": 5, "y": 5, "w": 10, "h": 10, "nome": "z"}]
w.editor.doc.zones_machine = "Un'altra macchina"
RISP[0] = QMessageBox.Yes
zone_ui.progetto_aperto(w)
check("G3 «Sì» = valgono, e ora il progetto è di questa macchina", not w.editor.doc.zones[0].get("spenta")
      and w.editor.doc.zones_machine == p.name)
DOMANDE.clear()
zone_ui.progetto_aperto(w)
check("G4 stessa macchina: nessuna domanda", not DOMANDE)
w.editor.doc.zones_machine = ""
zone_ui.progetto_aperto(w)
check("G5 progetto di prima della 0.23.10 (macchina non scritta): nessuna domanda", not DOMANDE)
check("H1 partenza dalla testa con zone del progetto: avviso", "restano dove sono" in zone_ui.avviso_partenza(w, "current"))
check("H2 partenza assoluta: nessun avviso", zone_ui.avviso_partenza(w, "absolute") == "")
w.editor.doc.zones = [dict(w.editor.doc.zones[0], spenta=True)]
check("H3 zona del progetto spenta: nessun avviso", zone_ui.avviso_partenza(w, "current") == "")

# ------------------------------------------------------------------ guasti voluti
p.zones = [{"forma": "rett", "x": bx / 2 - 10, "y": by / 2 - 10, "w": 20, "h": 20, "nome": "perno"}]
w.editor.doc.zones = []
w._zg_cache = None
c.zone_confirm = None  # guasto: nessuna domanda
DOMANDE.clear()
c.home()
spin(0.2)
check("I1 guasto voluto «senza domanda»: B1 se ne accorgerebbe (nessuna domanda fatta)", not DOMANDE)
until(lambda: c.last_status.get("state") == "Idle", 30)
c.zone_confirm = lambda tipo: zone_ui.conferma(w, tipo)

c.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
