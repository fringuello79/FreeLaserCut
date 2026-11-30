# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9 (Ale, 30/11/2026, schizzo approvato): «zona vietata alla testa». Un'area del piano (un perno alto
che tiene il pezzo) dove la testa non deve passare: a laser spento ci gira intorno, a laser acceso il lavoro non parte.

(A) geometria: zone pulite, cerchio contenuto nel poligono, ingombro della testa, segmenti che toccano il bordo, strade
intorno a una zona, a un cerchio, a due zone, nessuna strada; (B) il G-code seguito come GRBL: G90/G91, G20, G53,
G55 con G10, G92, archi, laser acceso solo con M3/M4, S > 0 e G1/G2/G3; jog; G28 non si sa dove porta;
(C) controllo di un lavoro: spostamenti fatti girare (e il lavoro nuovo, riletto, non entra mai in una zona), laser
acceso, overscan, arrivo dentro, nessuna strada, testa già dentro; un lavoro vero preparato da FreeLaserCut;
(D) la scheda simulata: frecce bloccate, «Vai a» che gira intorno, lavori rifiutati o fatti girare fino alla fine,
Contorno, homing richiesto; (E) la finestra: piano ruotato e assi invertiti, finestra delle zone, progetto e profilo
salvati e riaperti, disegno sul piano; (F) guasti messi apposta.
Uso: python tests/test_v239_zona.py [classica|banco]
"""
import math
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
os.environ.pop("FLC_SIM_NEGATIVE", None)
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


from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import gcode, zona as Z  # noqa: E402
from freelasercut.core.document import Document, RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def attraversa(lines, g, pos, g54=(0.0, 0.0)):
    """Rilegge le righe come la scheda: il primo tratto che entra in una zona, o None."""
    let = Z.Lettore(pos, g54)
    for i, line in enumerate(lines):
        for t in let.passo(line, i):
            if g.taglia(t.a, t.b) is not None or (t.acceso and g.zona_di(t.a) is not None):
                return i, line, t
    return None


RETT = {"forma": "rett", "x": 100, "y": 100, "w": 20, "h": 20, "nome": "perno"}
G1 = Z.Guardia([Z.vietata_nel_telaio(RETT)], limiti=(0, 0, 300, 300), nomi=["perno"])

# ------------------------------------------------------------------------------------------------ (A) geometria
pul = Z.pulisci([RETT, {"forma": "cerchio", "x": 5, "y": 5, "w": 10, "h": 99}, {"forma": "stella", "x": 1, "y": 1,
                                                                                  "w": 5}, {"x": "a"}, None,
                 {"forma": "rett", "x": 1, "y": 1, "w": 0.1, "h": 5}, {"forma": "rett", "x": 1, "y": 1, "w": 1e9,
                                                                       "h": 5}])
check("A1 zone pulite: forme sconosciute, valori rovinati, misure assurde saltati; il cerchio ha h = w",
      len(pul) == 2 and pul[1]["h"] == 10 and pul[0]["nome"] == "perno", pul)
check("A2 al massimo MAX_ZONE zone", len(Z.pulisci([RETT] * 50)) == Z.MAX_ZONE)
check("A3 ingombro pulito: 4 valori, negativi e rovinati a zero, tetto",
      Z.pulisci_ingombro([5, -3, "x", 1e6]) == (5.0, 0.0, 0.0, Z.MAX_INGOMBRO) and Z.pulisci_ingombro(None) ==
      (0.0, 0.0, 0.0, 0.0))
cer = {"forma": "cerchio", "x": 50, "y": 60, "w": 20, "h": 20}
pc = Z.poligono(cer)
check("A4 il poligono del cerchio lo contiene tutto (ogni punto del cerchio è dentro o sul bordo)",
      all(Z.dentro(pc, (50 + 9.999 * math.cos(a / 50), 60 + 9.999 * math.sin(a / 50))) for a in range(315)))
v = Z.vietata_nel_telaio(RETT, (10, 4, 3, 7))
xs, ys = [p[0] for p in v], [p[1] for p in v]
# testa che sporge 10 a sinistra e 4 a destra, 3 davanti e 7 dietro: il punto del laser non può stare a destra della
# zona più vicino di 10 (il lato sinistro della testa la toccherebbe), a sinistra più vicino di 4, ecc.
check("A5 ingombro della testa: zona allargata dal lato giusto (sinistra della testa → destra della zona)",
      (min(xs), max(xs), min(ys), max(ys)) == (96, 130, 93, 123), (min(xs), max(xs), min(ys), max(ys)))
check("A6 un segmento sul bordo o che lo tocca non attraversa; uno che entra sì",
      G1.taglia((0, 100), (300, 100)) is None and G1.taglia((100, 0), (100, 100)) is None
      and G1.taglia((0, 100.01), (300, 100.01)) == 0 and G1.taglia((110, 110), (110, 111)) == 0)
s = G1.strada((0, 110), (300, 110))
check("A7 strada intorno al rettangolo: dal lato vicino, sull'angolo allargato di GIRO_MM, finisce in b",
      s is not None and s[-1] == (300.0, 110.0) and s[0] == (100 - Z.GIRO_MM, 100 - Z.GIRO_MM)
      and attraversa([f"G0 X{x} Y{y}" for x, y in [(0, 110)] + s], G1, (0, 0)) is None, s)
check("A8 segmento libero: la strada è dritta", G1.strada((0, 0), (300, 50)) == [(300.0, 50.0)])
gc = Z.Guardia([Z.vietata_nel_telaio(cer)])
s2 = gc.strada((20, 60), (80, 60))
lung = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip([(20, 60)] + s2, s2))
check("A9 strada intorno al cerchio: un poco più lunga del semicerchio, mai dentro",
      s2 and attraversa([f"G0 X{x} Y{y}" for x, y in [(20, 60)] + s2], gc, (0, 0)) is None and 60 < lung < 70, lung)
due = Z.Guardia([Z.vietata_nel_telaio(RETT), Z.vietata_nel_telaio({"forma": "rett", "x": 150, "y": 80, "w": 20,
                                                                    "h": 60})], limiti=(0, 0, 300, 300))
s3 = due.strada((0, 110), (300, 110))
check("A10 due zone sulla stessa strada: le gira tutte e due",
      s3 and attraversa([f"G0 X{x} Y{y}" for x, y in [(0, 110)] + s3], due, (0, 0)) is None, s3)
muro = Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": 100, "y": -10, "w": 20, "h": 320})],
                 limiti=(0, 0, 300, 300))
check("A11 una zona che taglia il piano da un bordo all'altro: nessuna strada (None)",
      muro.strada((0, 150), (300, 150)) is None)
check("A12 arrivo dentro una zona: nessuna strada", G1.strada((0, 0), (110, 110)) is None)
check("A13 zona_di: dentro sì, sul bordo no", G1.zona_di((110, 110)) == 0 and G1.zona_di((100, 110)) is None)

# ------------------------------------------------------------------------------------------------ (B) G-code
let = Z.Lettore((0, 0), g54=(50, 20))
r = [let.passo(x) for x in ("G90 G21", "G0 X10 Y10", "G91 G0 X5", "G90 G20 G0 X1 Y0", "G21 G53 G0 X7 Y8",
                            "G0 X1")]
check("B1 G54 con l'offset della scheda, G91, G20 (pollici), G53 (macchina, una riga sola)",
      r[1][0].b == (60, 30) and r[2][0].b == (65, 30) and r[3][0].b == (50 + 25.4, 20) and r[4][0].b == (7, 8)
      and r[5][0].b == (51, 8), [t[0].b for t in r if t])
let = Z.Lettore((5, 5), g54=(50, 20))
let.passo("G10 L2 P2 X0 Y0")
let.passo("G55")
t = let.passo("G0 X30 Y40")[0]
let.passo("G54")
let.passo("G92 X0 Y0")
t2 = let.passo("G0 X1 Y1")[0]
let.passo("G92.1")
t3 = let.passo("G0 X0 Y0")[0]
check("B2 G55 azzerato da G10 = coordinate macchina; G92 X0 Y0 = qui; G92.1 lo toglie",
      t.b == (30, 40) and t2.b == (31, 41) and t3.b == (50, 20), (t.b, t2.b, t3.b))
let = Z.Lettore((0, 0))
acc = [bool(x and x[0].acceso) for x in (let.passo(y) for y in (
    "G1 X1 F1000", "M3 S0", "G1 X2", "S500 G1 X3", "G0 X4", "G1 X5", "M5", "G1 X6", "M4 S100 G1 X7", "G1 X8 S0"))]
check("B3 laser acceso solo con M3/M4, S > 0 e G1 (G0 sempre spento, come in modalità laser)",
      acc == [False, False, False, True, False, True, False, False, True, False], acc)
let = Z.Lettore((10, 0))
arco = let.passo("M3 S500 G2 X-10 Y0 I-10 J0")
ymin = min(min(t.a[1], t.b[1]) for t in arco)
check("B4 arco G2 da (10,0) a (-10,0) intorno a (0,0): in senso orario passa sotto (y fino a -10), acceso",
      arco and all(t.acceso and t.arco for t in arco) and -10.2 < ymin <= -10.0 and arco[-1].b == (-10, 0), ymin)
let = Z.Lettore((10, 0))
arco_r = let.passo("G3 X-10 Y0 R10")
check("B5 arco G3 con R: in senso antiorario da (10,0) a (-10,0) passa sopra",
      max(max(t.a[1], t.b[1]) for t in arco_r) > 9.9)
let = Z.Lettore((0, 0))
arco_c = let.passo("G2 X10 Y10 R10")
mezzo = arco_c[len(arco_c) // 2].a
check("B5b arco G2 con R da (0,0) a (10,10): il centro è (10,0), l'arco minore passa in alto a sinistra",
      abs(math.hypot(mezzo[0] - 10, mezzo[1]) - 10) < 0.2 and mezzo[0] < 5 and mezzo[1] > 5, mezzo)
let = Z.Lettore((0, 0), g54=(50, 20))
j1 = let.passo("$J=G91 G21 X5 F3000")[0]
j2 = let.passo("$J=G90 G21 X1 Y1 F3000")[0]
j3 = let.passo("G0 X1")  # il G91 del jog non resta
check("B6 jog: G91 e G90 valgono solo per lui; relativo segnato; sempre spento",
      j1.b == (5, 0) and j1.relativo and j1.jog and not j1.acceso and j2.b == (51, 21) and not j2.relativo
      and j3[0].b == (51, 21), (j1.b, j2.b, j3[0].b))
err = []
for line in ("G28", "G30", "G56"):
    try:
        Z.Lettore().passo(line)
    except Z.Ignoto:
        err.append(line)
check("B7 G28, G30 e un sistema G56 mai impostato: non si sa dove va la testa", err == ["G28", "G30", "G56"], err)
let = Z.Lettore()
check("B8 $H contato, commenti tolti, righe vuote e impostazioni ignorate",
      let.passo("$H") == [] and let.homing == 1 and let.passo("; G0 X50") == [] and let.passo("(G0 X9) ") == []
      and let.passo("$32=1") == [] and let.passo("") == [])

# ------------------------------------------------------------------------------------------------ (C) lavori
job = ["G90 G21", "M5 S0", "G0 X0 Y110", "M3 S0", "G1 X50 Y110 S800 F1000", "G0 X250 Y110", "G1 X290 Y110 S800",
       "M5 S0", "G0 X10 Y10"]
es = Z.controlla(job, G1, (0, 0))
check("C1 uno spostamento a laser spento che attraversava la zona: gira intorno, il resto è uguale",
      es and es.giri == 1 and attraversa(es.righe, G1, (0, 0)) is None and es.righe[:5] == job[:5]
      and es.righe[-4:] == job[-4:], es.righe)
check("C2 per ogni riga nuova, la riga da cui viene (gli indici dei rapporti e della ripresa restano quelli)",
      len(es.origine) == len(es.righe) and es.origine[:5] == [0, 1, 2, 3, 4]
      and set(es.origine[5:-3]) == {5} and es.origine[-3:] == [6, 7, 8], es.origine)
let = Z.Lettore((0, 0))
fine = None
for line in es.righe:
    for t in let.passo(line):
        fine = t.b
check("C3 il lavoro fatto girare arriva negli stessi punti (la riga dopo la strada parte da dove deve)",
      fine == (10, 10) and es.pos == (10, 10))
es = Z.controlla(["G90", "G0 X0 Y110", "M3 S800", "G1 X300 Y110 F1000"], G1, (0, 0))
check("C4 laser acceso nella zona: il lavoro non parte, con la riga e la zona giuste",
      not es and es.rifiuto["riga"] == 3 and es.rifiuto["zona"] == 0 and "perno" in es.rifiuto["msg"]
      and "Riga 4" in es.rifiuto["msg"], es.rifiuto)
es = Z.controlla(["G90", "M3 S0", "G0 X0 Y110", "G1 X95 Y110 S0 F3000", "G1 X99 Y110 S800", "M5"],
                 Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": 60, "y": 100, "w": 20, "h": 20})]), (0, 0))
check("C5 la corsa di lancio (overscan, G1 S0 allineato al tratto inciso) che passa nella zona: rifiuto, non giro",
      not es and "overscan" in es.rifiuto["msg"], es.rifiuto)
es = Z.controlla(["G90", "G0 X110 Y110"], G1, (0, 0))
check("C6 uno spostamento che finisce dentro la zona: rifiuto", not es and "dentro" in es.rifiuto["msg"])
es = Z.controlla(["G90", "G0 X300 Y150"], muro, (0, 150))
check("C7 nessuna strada intorno: rifiuto (non va dritto)", not es and "strada" in es.rifiuto["msg"])
es = Z.controlla(["G90", "G0 X0 Y0", "M3 S500", "G1 X10 F1000"], G1, (110, 110))
check("C8 la testa è già dentro la zona: può uscire, il resto va", es and es.dentro == 0 and es.giri == 0)
es = Z.controlla(["G90", "G28", "G0 X0 Y0"], G1, (0, 0))
check("C9 G28 nel lavoro: rifiuto con la riga", not es and es.rifiuto["riga"] == 1 and "G28" in es.rifiuto["msg"])
es = Z.controlla(["G91", "G0 X300", "G90"], G1, (0, 110))
check("C10 uno spostamento relativo (G91) che girava: le righe nuove sono in G53 e l'ultima arriva nel punto giusto",
      es and attraversa(es.righe, G1, (0, 110)) is None and es.pos == (300, 110)
      and all("G53" in x for x in es.righe[2:-1]), es.righe)
es = Z.controlla(job, None, (0, 0))
check("C11 senza zone le righe restano le stesse", es and es.righe == job and es.origine == list(range(len(job))))
es = Z.controlla(["G90", "G0 X0 Y110", "M3 S800", "G1 X50 Y110 F1000", "G0 X250 Y110 S0"], G1, (0, 0))
check("C12 una riga G0 con S0 sulla strada: le parole (S0) vengono prima dei pezzi in G53",
      es and es.righe[4] == "G0 S0" and es.righe[5].startswith("G53 G0"), es.righe)
# un lavoro vero di FreeLaserCut: due rettangoli ai lati di un perno, partenza assoluta (G55 azzerato)
prof = MachineProfile()
prof.negative_space = False
doc = Document()
for x in (40, 200):
    sh = RectShape(30, 30)
    sh.apply(QTransform.fromTranslate(x, 95))
    doc.add(sh)
jv = gcode.generate(doc, prof, gcode.JobOptions(start_from="absolute"))
pin = Z.Guardia([[prof.to_machine(*p) for p in Z.vietata_nel_telaio({"forma": "cerchio", "x": 150, "y": 95,
                                                                     "w": 12})]], limiti=(0, 0, 450, 440))
gia = attraversa(jv.lines, pin, (0, 0))
es = Z.controlla(jv.lines, pin, (0, 0))
check("C13 lavoro vero (assoluto, G55): senza zone il passaggio da un rettangolo all'altro tocca il perno; con la "
      "zona gira intorno e nessun tratto acceso cambia",
      gia is not None and es and es.giri >= 1 and attraversa(es.righe, pin, (0, 0)) is None
      and [x for x in es.righe if "S" in x and x.startswith("G1")] == [x for x in jv.lines if "S" in x and
                                                                       x.startswith("G1")], (gia, es.rifiuto))
jc = gcode.generate(doc, prof, gcode.JobOptions(start_from="current", current_pos=(150, 60), anchor=0))
es = Z.controlla(jc.lines, pin, prof.to_machine(150, 60))
vero = attraversa(jc.lines, pin, prof.to_machine(150, 60))
check("C14 lavoro vero dalla posizione della testa (G92 X0 Y0): spostato così, un lato inciso cade sul perno e il "
      "rifiuto indica proprio quella riga",
      not es and vero is not None and vero[2].acceso and es.rifiuto["riga"] == vero[0], (es.rifiuto, vero))

# ------------------------------------------------------------------------------------------------ (D) scheda simulata
c = GrblController()
msgs, rif, fin, sent = [], [], [], []
c.message.connect(msgs.append)
c.zone_refused.connect(rif.append)
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
c.line_sent.connect(sent.append)
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None)
c.home()
until(lambda: c.homed_once, 30)
until(lambda: c.last_status.get("state") == "Idle")
mp = c.head_mpos()
check("D0 scheda simulata pronta, homing fatto, posizione nota", c.homed_once and mp is not None, mp)
# zona davanti alla testa, a 40 mm a destra (coordinate macchina)
zx, zy = mp[0] + 40, mp[1] + 10
gz = Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": zx, "y": zy - 10, "w": 20, "h": 20})],
               limiti=(min(mp[0], 0) - 1, min(mp[1], 0) - 1, 500, 500), nomi=["perno"])
c.zone_source = lambda: gz
c.zone_need_home = lambda: True
c.jog(100, 10, 3000)
spin(0.3)
check("D1 frecce verso la zona: niente parte, messaggio e zona segnalata",
      not any(s.startswith("$J=") for s in sent) and rif and rif[-1]["zona"] == 0 and "frecce" in msgs[-1], msgs[-1:])
c.jog(0, -5, 3000)
until(lambda: c.last_status.get("state") == "Idle" and not c.queued(None), 10)
spin(0.3)
check("D2 una freccia che non va verso la zona parte", any(s.startswith("$J=G91") for s in sent))
start = c.head_mpos()
sent.clear()
c.goto_machine(start[0] + 100, start[1] + 15, 6000)
until(lambda: c.last_status.get("state") == "Idle" and c.head_mpos() is not None
      and abs(c.head_mpos()[0] - (start[0] + 100)) < 0.05, 20)
check("D3 «Vai a» oltre la zona: gira intorno con jog in G53 e arriva",
      len([s for s in sent if s.startswith("$J=")]) >= 2 and abs(c.head_mpos()[0] - (start[0] + 100)) < 0.05,
      (sent, c.head_mpos()))
here = c.head_mpos()
fin.clear()
c.stream_job(["G90 G21", f"G53 G0 X{here[0]:.3f} Y{zy:.3f}", "M3 S800",
              f"G53 G1 X{here[0] - 100:.3f} Y{zy:.3f} F3000", "M5"])
until(lambda: fin, 5)
check("D4 lavoro con il laser acceso nella zona: non parte, la scheda non riceve niente",
      fin and fin[-1][0] is False and "zona vietata" in fin[-1][1] and not c.job_active, fin)
fin.clear()
job = ["G90 G21", "M5 S0", f"G53 G0 X{here[0] - 100:.3f} Y{zy:.3f}", "M3 S0", f"G53 G1 X{here[0] - 95:.3f} "
       f"Y{zy:.3f} S500 F3000", "M5 S0"]
c.stream_job(job)
until(lambda: fin, 30)
end = c.head_mpos()
check("D5 lavoro con uno spostamento che attraversava la zona: righe in più, lavoro finito, testa nel punto giusto",
      fin and fin[-1][0] and len(c.job_lines) > len([x for x in job if x.strip()]) and end is not None
      and abs(end[0] - (here[0] - 95)) < 0.05 and abs(end[1] - zy) < 0.05, (fin, end, c.job_lines))
check("D6 le righe mandate, rilette dalla posizione di partenza, non entrano mai nella zona",
      attraversa(c.job_lines, gz, here) is None)
fin.clear()
c.frame_path([(end[0], zy), (end[0] + 100, zy)], 3000, 1.0, 1000.0)
spin(0.3)
check("D7 Contorno con il filo di laser attraverso la zona: non parte", "contorno" in msgs[-1].lower(), msgs[-1:])
c.homed_once = False
c.stream_job(job)
until(lambda: fin, 5)
check("D8 con l'homing della macchina non ancora fatto: il lavoro non parte (le coordinate non sono sicure)",
      fin and not fin[-1][0] and "homing" in fin[-1][1], fin)
sent.clear()
c.jog(-5, 0, 3000)
spin(0.3)
check("D9 …ma le frecce vanno (servono per arrivare all'homing)", any(s.startswith("$J=G91") for s in sent))
c.homed_once = True
until(lambda: c.last_status.get("state") == "Idle", 10)
c.zone_source = None
sent.clear()
c.goto_machine(start[0], start[1], 6000)
spin(0.3)
check("D10 senza zone le righe partono come prima (una sola)", len([s for s in sent if s.startswith("$J=")]) == 1)
c.disconnect_port()

# ------------------------------------------------------------------------------------------------ (E) finestra
from freelasercut.ui import main_window as mw, zone_ui  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402

w = mw.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
acts = w.acts
check("E1 «Zone vietate alla testa…» nei menu Laser e Impostazioni, con la scheda della guida",
      "zones" in acts and acts["zones"] in w.m_laser.actions() + [a for m in w.m_laser.findChildren(type(w.m_laser))
                                                                  for a in m.actions()]
      and acts["zones"] in w.m_settings.actions() and "zones" in HELP)
p = w.profile
p.zones, p.head_box = [], [0, 0, 0, 0]
w.editor.doc.zones = []
check("E2 senza zone: nessuna guardia (la scheda lavora come prima)", zone_ui.guardia(w) is None
      and w.ctl.zone_guard() is None)
p.zones = [dict(RETT)]
g = zone_ui.guardia(w)
check("E3 una zona del profilo: guardia in coordinate macchina (to_machine dei suoi angoli)",
      g is not None and sorted(g.vietate[0]) == sorted(Z.involucro([p.to_machine(*p.frame_to_plane(x, y))
                                                                    for x, y in Z.poligono(RETT)])))
old = (p.view_rot, p.bed_x, p.bed_y, p.invert_x, p.invert_y, p.negative_space)
p.set_view_rot(1)
p.invert_y = True
g2 = zone_ui.guardia(w)
dentro_m = p.to_machine(*p.frame_to_plane(110, 110))
fuori_m = p.to_machine(*p.frame_to_plane(90, 110))
check("E4 piano ruotato e asse invertito: la zona resta sullo stesso punto fisico (rifatta, non presa dalla cache)",
      g2 is not g and g2.zona_di(dentro_m) == 0 and g2.zona_di(fuori_m) is None)
dz = zone_ui.disegno(w)
pp = p.frame_to_plane(110, 110)
check("E5 sul piano (come si vede) la zona è dove la mette il piano ruotato",
      dz and Z.dentro(Z.involucro(dz[0]["poly"]), pp))
p.set_view_rot(0)
p.view_rot, p.bed_x, p.bed_y, p.invert_x, p.invert_y, p.negative_space = old
p.zones = []
d = w.zones_dialog()
spin(0.2)
check("E6 la finestra si apre vuota", d.isVisible() and d.lista.count() == 0 and not d.box.isEnabled())
w.canvas.head_pos = lambda: (60.0, 70.0)
d._qui()
spin(0.1)
check("E7 «Cerchio dov'è la testa»: zona rotonda di 20 mm centrata sulla testa, nel profilo",
      d.lista.count() == 1 and p.zones and p.zones[0]["forma"] == "cerchio" and p.zones[0]["w"] == 20
      and abs(p.frame_to_plane(p.zones[0]["x"], p.zones[0]["y"])[0] - 60) < 1e-6, p.zones)
d.s_w.setValue(30)
d.e_nome.setText("perno A")
d.e_nome.editingFinished.emit()
check("E8 misure e nome cambiati dalla finestra: salvati nel profilo", p.zones[0]["w"] == 30
      and p.zones[0]["nome"] == "perno A", p.zones)
d.c_forma.setCurrentIndex(1)  # già cerchio: niente
d.c_forma.setCurrentIndex(0)
z0 = p.zones[0]
check("E9 da cerchio a rettangolo: resta centrato nello stesso punto",
      z0["forma"] == "rett" and abs(z0["x"] + z0["w"] / 2 - 60) < 1e-6 and abs(z0["y"] + z0["h"] / 2 - 70) < 1e-6, z0)
d.c_dove.setCurrentIndex(1)
check("E10 «Solo questo progetto»: la zona passa dal profilo al progetto (e il progetto è da salvare)",
      not p.zones and len(w.editor.doc.zones) == 1 and w.editor.dirty)
for s, val in zip(d.s_ing, (12, 3, 4, 5)):
    s.setValue(val)
check("E11 ingombro della testa salvato nel profilo e la guardia lo usa",
      list(p.head_box) == [12, 3, 4, 5] and zone_ui.guardia(w).zona_di(p.to_machine(60 + 15 + 2.5, 70)) == 0)
path = os.path.join(_T, "zone.flc")
w.editor.doc.save(path)
back = Document.load(path)
check("E12 progetto salvato e riaperto: la zona del progetto c'è ancora", back.zones == w.editor.doc.zones)
p.zones = [dict(RETT)]
p.save()
pr = MachineProfile.load(p.path())
check("E13 profilo salvato e riaperto: zone e ingombro ci sono", pr.zones == p.zones
      and list(pr.head_box) == [12, 3, 4, 5])
n = len(zone_ui.zone_attive(w))
w.canvas.zone_drawn.emit(QRectF(200, 50, 40, 10), "cerchio")
spin(0.1)
za = zone_ui.zone_attive(w)
check("E14 lo strumento «Zona vietata» sul piano: nuova zona (cerchio dal riquadro), la finestra la mostra",
      len(za) == n + 1 and any(z["forma"] == "cerchio" and z["w"] == 40 for z, _ in za)
      and d.lista.count() == n + 1)
w.canvas.set_tool("zone")
check("E15 lo strumento c'è nel piano", w.canvas.tool.name == "zone")
w.canvas.set_tool("select")
img = w.canvas.grab()
check("E16 il piano si disegna con le zone (niente errori)", not img.isNull())
zone_ui.accendi(w, {"zona": 0})
check("E17 una zona che ha fermato qualcosa si accende sul piano", zone_ui.disegno(w)[0]["acceso"])
d._togli()
d.lista.setCurrentRow(0)
while d.lista.count():
    d._togli()
check("E18 «Togli» le toglie tutte", not zone_ui.zone_attive(w) and not p.zones and not w.editor.doc.zones)

# ------------------------------------------------------------------------------------------------ (F) guasti voluti
vera_strada = Z.Guardia.strada
Z.Guardia.strada = lambda self, a, b: [tuple(b)]  # guasto: la strada va dritta
es = Z.controlla(job if False else ["G90", "G0 X0 Y110", "G0 X300 Y110"], G1, (0, 0))
check("F1 se la strada andasse dritta, la rilettura (C1) troverebbe il passaggio nella zona",
      attraversa(es.righe, G1, (0, 0)) is not None)
Z.Guardia.strada = vera_strada
vero_taglia = Z.taglia
Z.taglia = lambda poly, a, b, tol=Z.EPS: None  # guasto: nessun segmento attraversa
es = Z.controlla(["G90", "G0 X0 Y110", "M3 S800", "G1 X300 Y110 F1000"], G1, (0, 0))
check("F2 se il controllo non vedesse gli attraversamenti, il laser acceso passerebbe (C4 lo vede)", bool(es))
Z.taglia = vero_taglia
es = Z.controlla(["G90", "G0 X0 Y110", "M3 S800", "G1 X300 Y110 F1000"], G1, (0, 0))
check("F3 rimesso a posto", not es)

d.close()
w.editor.dirty = False
w.close()
spin(0.2)
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
