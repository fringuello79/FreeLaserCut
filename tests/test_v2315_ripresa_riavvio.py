# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15 (rapporto FLC-20261209-1112-111C, Thor; decisione di Ale del 9/12: «fai tu»): la ripresa di un
lavoro fatta dopo aver chiuso e riaperto il programma (riavvio del PC) ha la stima riga per riga, come un lavoro
intero.

Prima: la stima viveva nella finestra che aveva preparato il lavoro; riaperto il programma la ripresa contava le righe
(tempo che manca meno preciso) e il contaore segnava il tempo ma non sapeva dividere il laser acceso fra incisione e
taglio. Ora (`MainWindow._stima_per_ripresa`): l'anteprima del lavoro salvato si ricalcola alla ripresa e va
all'orologio del lavoro e al contaore; i tratti «qui incide, qui taglia» stanno nella scheda del lavoro salvato
(`job_save`, campo `tratti`, contati nelle righe pulite che il programma salva). Tutto in sola lettura: il programma
mandato alla macchina per la ripresa è lo stesso, riga per riga.

Prove, con il simulatore e il contaore acceso (riempimento a sinistra, taglio a destra):
(A) `job_save.tratti_validi` e la scheda (compatibilità con le schede di prima);
(B) lavoro intero di riferimento, poi lavoro interrotto a metà del riempimento: i tratti sono nella scheda e
    corrispondono alle righe salvate;
(C) programma riaperto, ripresa: l'orologio ha la stima, il tempo che manca è vicino al vero, il contaore divide in
    incisione e taglio come la scheda simulata, e interruzione + ripresa fanno il lavoro intero;
(D) guasti voluti e casi vecchi: senza il ricalcolo (com'era), scheda senza tratti (lavoro salvato da una versione
    di prima), tratti rovinati, anteprima che scoppia: la ripresa parte sempre e manda le stesse righe.
Uso: python tests/test_v2315_ripresa_riavvio.py [classica|banco]
"""
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import contaore, gcode_preview  # noqa: E402
from freelasercut.core import job_save  # noqa: E402
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402
from freelasercut.ui import main_window  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))
QMessageBox.exec = lambda self: 0
QMessageBox.clickedButton = lambda self: (self.buttons() or [None])[0]

# ====================================================================== A. la scheda del lavoro salvato
print("--- A. i tratti nella scheda del lavoro salvato")
tv = job_save.tratti_validi
check("A1 tratti buoni: restano com'erano", tv([[0, 5, "incisione"], [5, 9, "taglio"]], 9)
      == [[0, 5, "incisione"], [5, 9, "taglio"]])
check("A2 niente, scheda di prima, tipi sbagliati: lista vuota", tv(None, 9) == [] and tv("abc", 9) == []
      and tv([[1]], 9) == [] and tv([["a", "b", "c"]], 9) == [] and tv({"x": 1}, 9) == [])
check("A3 fuori dalle righe, a rovescio, vuoti o accavallati: lista vuota (mai una parte sola)",
      tv([[0, 10, "taglio"]], 9) == [] and tv([[5, 2, "taglio"]], 9) == [] and tv([[3, 3, "taglio"]], 9) == []
      and tv([[-1, 4, "taglio"]], 9) == [] and tv([[0, 5, "incisione"], [4, 9, "taglio"]], 9) == [])
check("A4 al più 500 tratti", len(tv([[i, i + 1, "taglio"] for i in range(900)], 900)) == 500)
d = tempfile.mkdtemp()
L = ["G90", "M4 S0", "G1 X1 S10 F100", "G1 X2", "G1 X3", "M5"]
card = job_save.start(d, L, plate="p", name="n", tratti=[[2, 5, "taglio"]])
job_save.progress(d, card, 3)
got = job_save.load(d)
check("A5 scheda con i tratti: salvata e riletta", got is not None and got[2].get("tratti") == [[2, 5, "taglio"]]
      and got[1] == 3 and got[0] == L)
card = job_save.start(d, L, tratti=[[2, 99, "taglio"]])
check("A6 tratti che non tornano con le righe: la scheda si scrive senza, il lavoro si salva lo stesso",
      card is not None and "tratti" not in card)
card = job_save.start(d, L)
job_save.progress(d, card, 3)
got = job_save.load(d)
check("A7 scheda senza tratti (com'era fino alla 0.23.14): si carica come prima", got is not None
      and "tratti" not in got[2] and got[1] == 3)
job_save.clear(d)


# ====================================================================== il programma vero
def spin(t=0.05):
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


VEL = 1  # velocità vera: il tempo che manca si confronta con quello misurato


def casa(ctl):
    until(lambda: ctl.last_status.get("state") == "Idle" and not ctl.job_active, 20)
    spin(0.3)
    ctl.sim.speedup = 20
    ctl.home()
    until(lambda: ctl.last_status.get("state") not in ("Idle", None), 3)
    until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 40)
    spin(0.3)
    ctl.sim.speedup = VEL


def finestra(disegno=True):
    w = main_window.MainWindow()
    w._confirm_discard = lambda: True
    w.resize(1400, 900)
    w.show()
    spin(0.5)
    w.ore.conta_sim = True  # il simulatore fa da macchina vera
    ctl = w.ctl
    w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
    w.toggle_connection(quiet=True)
    until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
    casa(ctl)
    if disegno:
        ra = RectShape(12, 6)
        ra.layer = 1
        ra.tf = QTransform.fromTranslate(30, 60)
        rb = RectShape(20, 20)
        rb.layer = 7
        rb.tf = QTransform.fromTranslate(80, 60)
        w.editor.add([ra, rb])
        c1 = w.editor.doc.layer(1)
        c1.mode, c1.speed, c1.power_max, c1.passes = "fill", 3000, 30, 1
        c7 = w.editor.doc.layer(7)
        c7.mode, c7.speed, c7.power_max, c7.passes = "line", 1200, 80, 1
        w.editor.changed.emit()
        spin(0.3)
    w.laser.verify_first.setChecked(False)
    w.JOB_SAVE_MS = 200
    return w


def segui(w, avvia, fermati=None):
    """Avvia e segue un lavoro; misura sulla scheda simulata il laser acceso nel riempimento (x < 60) e nel taglio.
    fermati(t): quando diventa vero si stacca la porta (corrente mancata). -> (vero, orologio, campioni del tempo che
    manca (t, mostrato), durata, esito)"""
    ctl = w.ctl
    fin = []
    ctl.job_finished.connect(lambda ok, msg: fin.append(ok))
    vero = {"incisione": 0.0, "taglio": 0.0}
    avvia()
    clk = ctl.job_clock
    camp = []
    t0 = last = time.time()
    while not fin and time.time() - t0 < 150:
        app.processEvents()
        time.sleep(0.008)
        now = time.time()
        dt, last = now - last, now
        if ctl.job_active and ctl.sim is not None and ctl.sim.power > 0 and ctl.last_status.get("state") == "Run":
            vero["incisione" if abs(ctl.sim.pos[0]) < 60 else "taglio"] += dt
        v = ctl.job_time_left() if ctl.job_active else None
        if v is not None and (not camp or now - t0 - camp[-1][0] > 0.2):
            camp.append((now - t0, v))
        if fermati is not None and ctl.job_active and fermati(now - t0):
            ctl.disconnect_port()
            fermati = None
    durata = time.time() - t0
    spin(0.6)
    return vero, (float(clk.active) if clk is not None else 0.0), camp, durata, (fin[-1] if fin else None)


def conti(w):
    return w.ore.store.conti(w.ore.chiave(), "tot")


def parte(dopo, prima):
    return {k: dopo[k] - prima[k] for k in contaore.CAMPI}


print("--- B. lavoro intero di riferimento, poi interrotto a metà del riempimento")
job_save.clear(config_dir())
w = finestra()
w.build_job()
spin(0.2)
vero_i, oro_i, _c, _d, ok = segui(w, w.start_job)
intero = dict(conti(w))
check("B1 lavoro intero: finito, con incisione e taglio contati", ok is True and intero["incisione"] > 3.0
      and intero["taglio"] > 2.0 and intero["altro"] == 0.0, intero)
casa(w.ctl)
w.build_job()
spin(0.2)
righe_lavoro = list(w.job.lines)
vero_m, oro_m, _c, _d, ok = segui(w, w.start_job, fermati=lambda t: t > oro_i * 0.35)
meta = dict(conti(w))
got = job_save.load(config_dir())
check("B2 corrente mancata a metà: il lavoro è sul disco con la riga raggiunta", ok is False and got is not None
      and 0 < got[1] < len(got[0]) and w._interrupted is not None, (ok, got and got[1]))
salvate, at_disk, scheda = got
tratti = scheda.get("tratti") or []
check("B3 nella scheda ci sono i tratti: prima l'incisione, poi il taglio, dentro le righe salvate", len(tratti) == 2
      and [t[2] for t in tratti] == ["incisione", "taglio"] and 0 < tratti[0][0] < tratti[0][1] <= tratti[1][0]
      < tratti[1][1] <= len(salvate), tratti)
# controllo indipendente: nelle righe salvate il riempimento è a 3000 mm/min e il taglio a 1200
f_inc = [ln for ln in salvate[tratti[0][0]:tratti[0][1]] if "F" in ln]
f_tag = [ln for ln in salvate[tratti[1][0]:tratti[1][1]] if "F" in ln]
check("B4 i tratti cadono sulle righe giuste (velocità del riempimento nel primo, del taglio nel secondo)",
      f_inc and f_tag and all("F3000" in ln for ln in f_inc if "G1" in ln)
      and all("F1200" in ln for ln in f_tag if "G1" in ln), (f_inc[:2], f_tag[:2]))
check("B5 le righe salvate non hanno commenti (per questo i tratti stanno nella scheda)",
      not any(ln.lstrip().startswith(";") for ln in salvate) and any(ln.startswith("; livello") for ln in righe_lavoro))
check("B6 interrotto nel riempimento: prima del taglio", at_disk < tratti[1][0], (at_disk, tratti))
w.ctl._job_origin = [0]
check("B7 con le strade intorno alle zone vietate i tratti non si salvano (le righe mandate non sono quelle salvate)",
      w.ore.tratti_puliti() is None)
w.ctl._job_origin = None
copia = {n: open(os.path.join(config_dir(), n), encoding="utf-8").read() for n in (job_save.GCODE, job_save.CARD)}
w.close()
spin(0.3)


def rimetti(scheda_json=None):
    """Rimette sul disco il lavoro interrotto (per rifare la ripresa in più modi)."""
    for n, testo in copia.items():
        with open(os.path.join(config_dir(), n), "w", encoding="utf-8", newline="") as fh:
            fh.write(scheda_json if (scheda_json is not None and n == job_save.CARD) else testo)


def riapri_e_riprendi():
    """Programma riaperto: finestra nuova, senza disegno. -> (finestra, vero, orologio, campioni, durata, esito,
    aveva la stima, righe mandate)"""
    w2 = finestra(disegno=False)
    prima = dict(conti(w2))
    pronto = w2._interrupted is not None
    stato = {}

    def avvia():
        w2.resume_job()
        stato["stima"] = bool(w2.ctl.job_clock is not None and w2.ctl.job_clock.has_estimate)
        stato["mandate"] = list(w2.ctl.job_lines or [])

    vero, oro, camp, durata, ok = segui(w2, avvia)
    return w2, vero, oro, camp, durata, ok, stato.get("stima"), stato.get("mandate"), prima, pronto


print("--- C. programma riaperto, ripresa")
w2, vero_r, oro_r, camp, durata, ok, stima, mandate, prima, pronto = riapri_e_riprendi()
dopo = dict(conti(w2))
p = parte(dopo, prima)
check("C1 il lavoro è riproposto e la ripresa arriva in fondo", pronto and ok is True, (pronto, ok))
check("C2 l'orologio della ripresa ha la stima riga per riga (prima: no)", stima is True)
# la fine misurata comprende i due secondi circa in cui il programma aspetta di vedere la macchina ferma
fuori = [(round(t, 1), round(v, 1), round(durata - t, 1)) for t, v in camp
         if abs(v - (durata - t)) > 0.30 * (durata - t) + 3.0]
check("C3 il tempo che manca c'è, sta entro il 30 % + 3 s del vero (misurato a lavoro finito) e non risale",
      len(camp) > 5 and not fuori and all(b[1] <= a[1] + 0.3 for a, b in zip(camp, camp[1:])), (len(camp), fuori[:5]))
check("C4 il contaore divide la ripresa in incisione e taglio, niente in «altro»", p["incisione"] > 1.0
      and p["taglio"] > 2.0 and p["altro"] < 0.05 and abs(p["lavoro"] - oro_r) < 0.11, (p, oro_r))
check("C5 …vicino al laser acceso misurato sulla scheda simulata (taglio entro il 25 %, incisione entro il 30 %)",
      abs(p["taglio"] - vero_r["taglio"]) < 0.25 * vero_r["taglio"] + 0.15
      and abs(p["incisione"] - vero_r["incisione"]) < 0.30 * vero_r["incisione"] + 0.3, (p, vero_r))
somma = {k: (meta[k] - intero[k]) + p[k] for k in contaore.CAMPI}
check("C6 interruzione + ripresa dopo il riavvio = lavoro intero (incisione e taglio entro il 20 %)",
      abs(somma["incisione"] - intero["incisione"]) < 0.20 * intero["incisione"] + 0.3
      and abs(somma["taglio"] - intero["taglio"]) < 0.20 * intero["taglio"] + 0.2, (somma, intero))
check("C7 finita la ripresa il lavoro salvato si cancella", job_save.load(config_dir()) is None)
mandate_buone = mandate
w2.close()
spin(0.3)

print("--- D. guasti voluti e lavori salvati da prima")
vera = main_window.MainWindow._stima_per_ripresa
# D1: com'era prima (nessun ricalcolo)
rimetti()
main_window.MainWindow._stima_per_ripresa = lambda self, prog, lines: None
try:
    w3, vero3, oro3, camp3, dur3, ok3, stima3, mandate3, prima3, _p = riapri_e_riprendi()
finally:
    main_window.MainWindow._stima_per_ripresa = vera
p3 = parte(dict(conti(w3)), prima3)
check("D1 guasto voluto (senza il ricalcolo, com'era): niente stima e niente divisione fra incisione e taglio — le "
      "prove C2 e C4 lo vedono; la ripresa arriva in fondo lo stesso", ok3 is True and stima3 is False
      and p3["incisione"] < 0.05 and p3["taglio"] < 0.05, (ok3, stima3, p3))
check("D2 con e senza la stima il programma mandato alla macchina è lo stesso, riga per riga",
      mandate3 == mandate_buone and len(mandate_buone) > 20)
fuori3 = [(round(t, 1), round(v, 1), round(dur3 - t, 1)) for t, v in camp3 if v > 2.0 * (dur3 - t) + 3.0]
check("D3 senza stima il tempo che manca (contando le righe) resta sensato: mai oltre il doppio del vero + 3 s",
      not fuori3, fuori3[:5])
w3.close()
spin(0.3)
# D4: scheda senza tratti (lavoro salvato dalla 0.23.14)
vecchia = json.loads(copia[job_save.CARD])
vecchia.pop("tratti", None)
rimetti(json.dumps(vecchia))
w4, vero4, oro4, camp4, dur4, ok4, stima4, mandate4, prima4, pronto4 = riapri_e_riprendi()
p4 = parte(dict(conti(w4)), prima4)
check("D4 lavoro salvato da una versione di prima (scheda senza tratti): riproposto, ripreso, con la stima; il laser "
      "acceso si conta, tutto in «altro»", pronto4 and ok4 is True and stima4 is True and mandate4 == mandate_buone
      and p4["acceso"] > 1.0 and p4["incisione"] == 0.0 and p4["taglio"] == 0.0
      and abs(p4["acceso"] - (vero4["incisione"] + vero4["taglio"])) < 0.25 * (vero4["incisione"] + vero4["taglio"]),
      (ok4, stima4, p4, vero4))
w4.close()
spin(0.3)
# D5: tratti rovinati a mano
rotta = json.loads(copia[job_save.CARD])
rotta["tratti"] = [[5, 2, "taglio"], "x", None]
rimetti(json.dumps(rotta))
w5, vero5, oro5, camp5, dur5, ok5, stima5, mandate5, prima5, pronto5 = riapri_e_riprendi()
p5 = parte(dict(conti(w5)), prima5)
check("D5 tratti rovinati nella scheda: ignorati, la ripresa parte e arriva in fondo", pronto5 and ok5 is True
      and stima5 is True and mandate5 == mandate_buone and p5["incisione"] == 0.0 and p5["taglio"] == 0.0, (ok5, p5))
w5.close()
spin(0.3)
# D6: l'anteprima scoppia
rimetti()
vero_parse = gcode_preview.parse


def scoppia(*a, **k):
    raise RuntimeError("guasto voluto")


w6 = finestra(disegno=False)
prima6 = dict(conti(w6))
stato6 = {}


def avvia6():
    gcode_preview.parse = scoppia
    try:
        w6.resume_job()
    finally:
        gcode_preview.parse = vero_parse
    stato6["stima"] = bool(w6.ctl.job_clock is not None and w6.ctl.job_clock.has_estimate)
    stato6["mandate"] = list(w6.ctl.job_lines or [])


vero6, oro6, camp6, dur6, ok6 = segui(w6, avvia6)
check("D6 se il ricalcolo dell'anteprima si rompe, la ripresa parte lo stesso, manda le stesse righe e arriva in "
      "fondo (senza stima)", ok6 is True and stato6.get("stima") is False and stato6.get("mandate") == mandate_buone
      and w6.ctl.sim.power == 0, (ok6, stato6.get("stima")))
check("D7 il cursore d'attesa non resta acceso dopo l'errore", QApplication.overrideCursor() is None)
w6.close()
spin(0.3)

print(f"\n{sum(results)}/{len(results)} superati")
esci(0 if all(results) else 1)
