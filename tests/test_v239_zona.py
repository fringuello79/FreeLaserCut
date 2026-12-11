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

Alzata con la Z (richiesta di Ale del 30/11, ore 09:20: «ha un aspetto di sicurezza importante, non ci possiamo
permettere errori»): (G) le righe con l'alzata, rilette come la scheda: mai dentro una zona «dura», sopra una zona
«sopra» solo con la testa alzata di tutta l'alzata e a laser spento, mai un tratto acceso con la testa alzata, la Z
torna dov'era, i tratti accesi sono gli stessi del lavoro com'era (anche quando le righe dopo sono scritte senza G);
(H) la scheda: quando l'alzata non è permessa (rotativo, K40, Z sconosciuta, limiti software), lavoro vero sulla scheda
simulata con ogni movimento spiato, lavoro fermato a testa alzata (Z rimasta su: i lavori non partono finché non è a
posto, la ripresa non contiene movimenti della Z), scheda scollegata, verifica; (I) la finestra: l'alzata vale solo
dopo la prova in due passi confermata dalla persona, e smette di valere se cambia il verso della Z; (L) guasti voluti.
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
# la via breve per le righe semplici deve dare gli stessi tratti della lettura completa
import random  # noqa: E402

rnd = random.Random(7)
righe_b9 = ["G90 G21", "M4 S0", "G10 L2 P2 X0 Y0", "G55"]
for _ in range(3000):
    g = rnd.choice(["", "", "", "G0 ", "G1 "])
    x = rnd.choice(["", f"X{rnd.uniform(-5, 300):.3f}", f"X{rnd.randint(0, 300)}"])
    y = rnd.choice(["", "", f" Y{rnd.uniform(0, 300):.2f}"]) if x else rnd.choice(["", f"Y{rnd.uniform(0, 300):.2f}"])
    sv = rnd.choice(["", "", f" S{rnd.choice([0, 0, 300, 1000, 12.5])}"])
    f = rnd.choice(["", "", "", " F1500"])
    righe_b9.append((g + x + y + sv + f).strip())
    if rnd.random() < 0.02:
        righe_b9.append(rnd.choice(["M5", "M4 S0", "G54", "G55", "G1 S0 F3000", "g1 x3 y4", "G1 Y7 X2 S5", "S300",
                                    "G1 X5 F100 S9", "G91", "G90", "G0 Z3", "G20", "G21", "M3 S500"]))
la, lb = Z.Lettore((1, 2), g54=(10, 20)), Z.Lettore((1, 2), g54=(10, 20))
diversi, brevi = [], 0
for n, line in enumerate(righe_b9):
    v = la.veloce(line)
    if v is None:
        tt_a = [(t.a + t.b, t.acceso, t.rapido, t.f) for t in la.passo(line)]
    else:
        brevi += 1
        tt_a = [] if v is False else [(v[0:4], v[4], v[5], v[6])]
    tt_b = [(t.a + t.b, t.acceso, t.rapido, t.f) for t in lb.passo(line)]
    if tt_a != tt_b or la.pos != lb.pos or la.s != lb.s or la.moto != lb.moto or la.f != lb.f:
        diversi.append((n, line, tt_a, tt_b))
check("B9 la via breve (3000 righe a caso, con cambi di stato in mezzo) dà gli stessi tratti della lettura completa, "
      "e viene usata davvero", not diversi and brevi > 2500, (diversi[:2], brevi))
let = Z.Lettore((0, 0), laser_mode=False)
let.passo("M3 S500")
check("B10 scheda non in modalità laser ($32=0): anche G0 con M3 e S > 0 è a laser acceso",
      let.passo("G0 X10")[0].acceso and not Z.Lettore((0, 0)).passo("G0 X10")[0].acceso)
let = Z.Lettore((0, 0))
zz = []
for line in ("G91", "G0 Z5", "G90", "G0 X10", "G91", "G0 Z-5", "G90", "G0 X20", "G0 Z3", "G0 X30"):
    r = let.passo(line)
    if r:
        zz.append(r[0].z)
check("B11 la Z seguita: relativa si somma; dopo un movimento assoluto della Z non si sa più (None)",
      zz == [5.0, 0.0, None] and let.ha_z, zz)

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
es = Z.controlla(["G90", "M3 S0", "G0 X55 Y110", "G1 X75 Y110 S0 F3000", "G1 X99 Y110 S800", "M5"],
                 Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": 60, "y": 100, "w": 10, "h": 20})]), (0, 0))
check("C5 la corsa di lancio (overscan, G1 S0 allineato al tratto inciso) che passa nella zona: rifiuto, non giro",
      not es and "overscan" in es.rifiuto["msg"], es.rifiuto)
gl = Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": 60, "y": 100, "w": 20, "h": 20})])
lungo = Z.controlla(["G90", "M3 S0", "G0 X0 Y110", "G1 X5 Y110 S800 F3000", "G1 X95 Y110 S0", "G1 X99 Y110 S800",
                     "M5"], gl, (0, 0))
altra_f = Z.controlla(["G90", "M3 S0", "G0 X50 Y110", "G1 X55 Y110 S800 F1500", "G1 X85 Y110 S0 F3000",
                       "G1 X99 Y110 S800 F1500", "M5"], gl, (0, 0))
check("C5b un tratto a laser spento allineato ma lungo (90 mm), o a un'altra velocità (spostamenti lenti), è uno "
      "spostamento: gira intorno, e i tratti incisi restano quelli",
      lungo and lungo.giri == 1 and attraversa(lungo.righe, gl, (0, 0)) is None
      and altra_f and altra_f.giri == 1 and attraversa(altra_f.righe, gl, (0, 0)) is None,
      (lungo.rifiuto, altra_f.rifiuto))
es = Z.controlla(["G90", "G0 X110 Y110"], G1, (0, 0))
check("C6 uno spostamento che finisce dentro la zona: rifiuto", not es and "dentro" in es.rifiuto["msg"])
es = Z.controlla(["G90", "G0 X300 Y150"], muro, (0, 150))
check("C7 nessuna strada intorno: rifiuto (non va dritto)", not es and "strada" in es.rifiuto["msg"])
es = Z.controlla(["G90", "G0 X0 Y0", "M3 S500", "G1 X10 F1000"], G1, (110, 110))
check("C8 la testa è già dentro la zona: può uscire, il resto va", es and es.dentro == 0 and es.giri == 0)
es = Z.controlla(["G90", "G28", "G0 X0 Y0"], G1, (0, 0))
check("C9 G28 nel lavoro: rifiuto con la riga", not es and es.rifiuto["riga"] == 1 and "G28" in es.rifiuto["msg"])
es = Z.controlla(["G91", "G0 X300", "G90"], G1, (0, 110))
check("C10 uno spostamento relativo (G91) che girava: la strada si fa in assoluto dichiarato (G90, pezzi in G53) e "
      "poi torna G91; l'ultima riga arriva nel punto giusto",
      es and attraversa(es.righe, G1, (0, 110)) is None and es.pos == (300, 110) and es.righe[2] == "G90"
      and all(x.startswith("G53 G0") for x in es.righe[3:-2]) and es.righe[-2:] == ["G91", "G90"]
      and es.lettore.relativo is False, es.righe)
let = Z.Lettore((0, 0), g54=(50, 20))
let.passo("G91")
jr = let.passo("$J=G21 X5 F3000")[0]
jm = let.passo("$J=G53 G21 X7 Y8 F3000")[0]
let.passo("G92 X0 Y0")
co = let.continua((7, 8), (57, 28))
t_co = co.passo("G0 X1 Y1")[0]
check("C10b come GRBL (sorgente 1.1h): un jog senza G90/G91 usa il modo in vigore; G53 è in coordinate macchina "
      "anche in G91; il lavoro che parte dopo eredita il modo in vigore (qui G91)",
      jr.b == (5, 0) and jr.relativo and jm.b == (7, 8) and co.relativo and t_co.b == (8, 9), (jr.b, jm.b, t_co.b))
es = Z.controlla(job, None, (0, 0))
check("C11 senza zone le righe restano le stesse", es and es.righe == job
      and list(es.origine) == list(range(len(job))))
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
      fin and fin[-1][0] and len(c._job_sent) > len(job) and end is not None
      and abs(end[0] - (here[0] - 95)) < 0.05 and abs(end[1] - zy) < 0.05, (fin, end, c._job_sent))
check("D6 le righe mandate, rilette dalla posizione di partenza, non entrano mai nella zona",
      attraversa(c._job_sent, gz, here) is None)
check("D6b le righe del lavoro per la ripresa restano quelle del lavoro com'era, e risultano tutte confermate",
      c.job_lines == job and c.job_acked == len(job), (c.job_acked, len(job)))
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


# ------------------------------------------------------------------------------------------------ (G) alzata: righe
def rivedi(lines, g, pos, alz, g54=(0.0, 0.0)):
    """Rilegge le righe come la scheda e controlla le regole dell'alzata. -> None se è tutto giusto."""
    let = Z.Lettore(pos, g54)
    for i, line in enumerate(lines):
        for t in let.passo(line, i):
            for k in g.tagliate(t.a, t.b):
                if not g.sopra[k]:
                    return ("dentro una zona dura", i, line)
                if t.acceso:
                    return ("laser acceso sopra una zona", i, line)
                if t.z is None or abs(t.z - alz) > 0.02:
                    return ("sopra una zona senza tutta l'alzata", i, line, t.z)
            if t.acceso and (t.z is None or abs(t.z) > 1e-9):
                return ("laser acceso con la testa alzata", i, line, t.z)
    if let.z is None or abs(let.z) > 1e-9:
        return ("alla fine la Z non è tornata dov'era", let.z)
    return None


def accesi(lines, pos, g54=(0.0, 0.0)):
    """I tratti a laser acceso, nell'ordine: (da, a) arrotondati."""
    let = Z.Lettore(pos, g54)
    out = []
    for line in lines:
        for t in let.passo(line):
            if t.acceso:
                out.append((round(t.a[0], 3), round(t.a[1], 3), round(t.b[0], 3), round(t.b[1], 3)))
    return out


pz = Z.pulisci([dict(RETT, sopra=True), dict(RETT, sopra=1), dict(RETT, sopra="sì"), dict(RETT)])
check("G1 «sopra» vale solo se è proprio True (1, «sì» o niente = no); alzata pulita fra 1 e 60 mm, il resto è 0",
      [z["sopra"] for z in pz] == [True, False, False, False] and Z.pulisci_alzata(5) == 5.0
      and [Z.pulisci_alzata(v) for v in (0, 0.5, -5, "x", None, float("nan"), 1e9)] == [0, 0, 0, 0, 0, 0, Z.MAX_ALZATA])
VR = Z.vietata_nel_telaio(RETT)
g0 = Z.Guardia([VR], limiti=(0, 0, 300, 300), sopra=[True], alzata=0.0)
gs = Z.Guardia([VR], limiti=(0, 0, 300, 300), nomi=["perno"], sopra=[True], alzata=5.0)
gmai = Z.Guardia([VR], limiti=(0, 0, 300, 300), sopra=[True], alzata=500.0)
check("G2 senza alzata «sopra» non conta (ogni zona è un muro); alzata assurda = nessuna alzata",
      g0.sopra == [False] and g0.dure is None and gs.sopra == [True] and gs.dure is not None and not gs.dure
      and gmai.alzata == 0 and gmai.dure is None)
jl = ["G90 G21", "M4 S0", "G0 X0 Y110", "G1 X50 S800 F1000", "G0 X300 Y110", "G1 X290 S800", "M5 S0"]
es = Z.controlla(jl, gs, (0, 0))
check("G3 spostamento sopra una zona «sopra»: su di 5 in relativo, traversata in G53, giù di 5, di nuovo assoluto",
      es and es.alzate == 1 and es.giri == 0 and es.righe[4:12] == ["G0", "G91", "G0 Z5", "G90", "G53 G0 X300 Y110",
                                                                     "G91", "G0 Z-5", "G90"], es.righe)
check("G4 riletto come la scheda: regole dell'alzata rispettate e tratti accesi uguali al lavoro com'era",
      rivedi(es.righe, gs, (0, 0), 5.0) is None and accesi(es.righe, (0, 0)) == accesi(jl, (0, 0))
      and len(accesi(jl, (0, 0))) == 2, rivedi(es.righe, gs, (0, 0), 5.0))
check("G5 con l'alzata non permessa adesso (alza=False) la stessa riga gira intorno",
      (lambda e: e and e.alzate == 0 and e.giri == 1 and not any("Z" in x for x in e.righe))(
          Z.controlla(jl, gs, (0, 0), alza=False)))
# una zona dura sulla stessa strada: la traversata alzata le gira intorno
DURA = {"forma": "rett", "x": 200, "y": 90, "w": 20, "h": 40}
gdue = Z.Guardia([VR, Z.vietata_nel_telaio(DURA)], limiti=(0, 0, 300, 300), sopra=[True, False], alzata=5.0)
es = Z.controlla(jl, gdue, (0, 0))
check("G6 zona «sopra» e zona dura sulla stessa strada: testa alzata sopra la prima, intorno alla seconda",
      es and es.alzate == 1 and len([x for x in es.righe if x.startswith("G53")]) >= 3
      and rivedi(es.righe, gdue, (0, 0), 5.0) is None and accesi(es.righe, (0, 0)) == accesi(jl, (0, 0)),
      (es.rifiuto, es.righe))
es = Z.controlla(["G90", "G0 X0 Y110", "G0 X300 Y110"], Z.Guardia([Z.vietata_nel_telaio(DURA)], sopra=[False],
                                                                  alzata=5.0), (0, 0))
check("G7 solo zone dure: mai un'alzata, anche con l'alzata accesa", es and es.alzate == 0 and es.giri == 1
      and not any("Z" in x for x in es.righe))
casi = {"relativo (G91)": ["G90", "G0 X0 Y110", "G91", "G0 X300", "G90"],
        "Z nella riga": ["G90", "G0 X0 Y110", "G0 X300 Y110 Z3"],
        "Z assoluta prima (altezza non nota)": ["G90", "G0 Z10", "G0 X0 Y110", "G0 X300 Y110"]}
bad = []
for nome, righe in casi.items():
    e = Z.controlla(righe, gs, (0, 0))
    if not e or e.alzate or e.giri != 1 or attraversa(e.righe, gs, (0, 0)) is not None:
        bad.append((nome, e.rifiuto, e.righe))
check("G8 niente alzata (si gira intorno) se la riga è relativa, se muove già la Z o se l'altezza della Z non è nota",
      not bad, bad)
rifiuti = {"acceso": ["G90", "G0 X0 Y110", "M3 S800", "G1 X300 Y110 F1000"],
           "overscan": ["G90", "M3 S0", "G0 X0 Y110", "G1 X50 Y110 S800 F3000", "G1 X115 Y110 S0"],
           "dentro": ["G90", "G0 X110 Y110"]}
bad = [(k, Z.controlla(v, gs, (0, 0)).rifiuto) for k, v in rifiuti.items() if Z.controlla(v, gs, (0, 0))]
check("G9 anche su una zona «sopra»: laser acceso, corsa di lancio e arrivo dentro fanno rifiutare il lavoro", not bad)
gneg = Z.Guardia([VR], sopra=[True], alzata=-5.0)
es = Z.controlla(jl, gneg, (0, 0))
check("G10 macchina con la Z al contrario (alzata -5): prima Z-5, poi Z5", es and "G0 Z-5" in es.righe
      and es.righe.index("G0 Z-5") < es.righe.index("G0 Z5") and rivedi(es.righe, gneg, (0, 0), -5.0) is None)
jin = ["G90 G20", "M4 S0", "G0 X0 Y4.3307", "G1 X1 S800 F40", "G0 X11.811 Y4.3307", "G1 X11.5 S800", "M5 S0"]
es = Z.controlla(jin, gs, (0, 0))
check("G11 lavoro in pollici (G20): alzata e traversata scritte in pollici (con 5 decimali), stesse regole",
      es and es.alzate == 1 and "G0 Z0.197" in es.righe and "G53 G0 X11.811 Y4.3307" in es.righe and rivedi(es.righe, gs, (0, 0), 5.0) is None
      and accesi(es.righe, (0, 0)) == accesi(jin, (0, 0)), es.righe)
es = Z.controlla(["G90", "M3 S500", "G0 X0 Y110", "G0 X300 Y110"], gs, (0, 0), laser_mode=False)
check("G12 scheda non in modalità laser: lo spostamento G0 con M3 e S > 0 è a laser acceso, il lavoro non parte",
      not es and "laser acceso" in es.rifiuto["msg"])
# lavori veri di FreeLaserCut: spostamenti veloci (G0) e spostamenti lenti a laser spento (G1 S0, righe dopo senza G)
bad = []
for lenti in (False, True):
    pr2 = MachineProfile()
    pr2.negative_space = False
    pr2.slow_travel, pr2.travel_feed = lenti, 3000.0
    jv2 = gcode.generate(doc, pr2, gcode.JobOptions(start_from="absolute"))
    gp = Z.Guardia([[pr2.to_machine(*q) for q in Z.vietata_nel_telaio({"forma": "cerchio", "x": 150, "y": 95,
                                                                        "w": 12})]], limiti=(0, 0, 450, 440),
                   sopra=[True], alzata=5.0)
    e = Z.controlla(jv2.lines, gp, (0, 0))
    prob = rivedi(e.righe, gp, (0, 0), 5.0) if e else e.rifiuto
    if not e or not e.alzate or prob is not None or accesi(e.righe, (0, 0)) != accesi(jv2.lines, (0, 0)) \
            or len(accesi(jv2.lines, (0, 0))) != 8 or (lenti and "G1" not in e.righe):
        bad.append((lenti, prob, e.righe))
check("G13 lavori veri (spostamenti veloci, e lenti a laser spento con le righe dopo scritte senza G): dopo l'alzata "
      "gli 8 lati incisi sono gli stessi, alla stessa velocità di prima (G1 rimesso in vigore)", not bad, bad)
jz = gcode.generate(doc, prof, gcode.JobOptions(start_from="current", current_pos=(20, 20), anchor=0))
es = Z.controlla(jz.lines, gs, prof.to_machine(20, 20))
check("G14 lavoro dalla posizione della testa (G92): le traversate in G53 non dipendono dal sistema di lavoro",
      es and rivedi(es.righe, gs, prof.to_machine(20, 20), 5.0) is None
      and accesi(es.righe, prof.to_machine(20, 20)) == accesi(jz.lines, prof.to_machine(20, 20)), es.rifiuto)

# ------------------------------------------------------------------------------------------------ (H) alzata: scheda
from freelasercut import grbl as G  # noqa: E402
from freelasercut.core import resume as RS  # noqa: E402


class Finto:
    rotary_z = False
    port = "COM1"

    def __init__(self, z, s20="1", s132="200", s23="0", mpos=True):
        self.last_status = {"MPos": [0.0, 0.0, z]} if mpos else {"MPos": [0.0, 0.0]}
        self.board_settings = {20: s20, 132: s132, 23: s23}


def puo(f, alz=5.0):
    return G.GrblController.zone_lift_check(f, alz)[0]


f_rot, f_k40 = Finto(-20), Finto(-20)
f_rot.rotary_z = True
f_k40.port = G.K40_PORT
check("H1 l'alzata non è permessa: con il rotativo sulla Z, sulla K40, se la scheda non dice la Z, con alzata 0, "
      "con impostazioni illeggibili",
      not puo(f_rot) and not puo(f_k40) and not puo(Finto(-20, mpos=False)) and not puo(Finto(-20), 0.0)
      and not puo(Finto(-20, s132="abc")) and not puo(Finto(-20, s132="0")))
check("H2 limiti software accesi: permessa solo se la Z resta dentro la corsa che la scheda accetta (da -corsa a 0)",
      puo(Finto(-20)) and not puo(Finto(-3)) and not puo(Finto(0)) and not puo(Finto(-5)) and puo(Finto(-5.5))
      and not puo(Finto(-198), -5.0) and puo(Finto(-150), -5.0) and not puo(Finto(7)))
check("H3 scheda che può avere lo zero all'homing ($23 con la Z): con la Z a 0 non si sa quale corsa vale = no; "
      "con la Z dentro una sola delle due corse vale quella",
      not puo(Finto(0, s23="4")) and puo(Finto(10, s23="4")) and not puo(Finto(197, s23="4")) and puo(Finto(-20,
                                                                                                         s23="4")))
check("H4 limiti software spenti: la scheda non ferma niente, vale la prova fatta dalla persona", puo(Finto(0, s20="0")))

c = GrblController()
msgs, rif, fin, zl, zok = [], [], [], [], []
c.message.connect(msgs.append)
c.zone_refused.connect(rif.append)
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
c.zone_z_left.connect(zl.append)
c.zone_z_ok.connect(lambda: zok.append(1))
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None)
c.home()
until(lambda: c.homed_once, 30)
until(lambda: c.last_status.get("state") == "Idle")
c.jog_z(-20, 600)
until(lambda: c.last_status.get("MPos") and abs(c.last_status["MPos"][2] + 20) < 0.01, 10)
mp = c.head_mpos()
z0 = c.last_status["MPos"][2]
zx, zy = mp[0] + 40, mp[1] + 10
vz = Z.vietata_nel_telaio({"forma": "rett", "x": zx, "y": zy - 10, "w": 20, "h": 20})
lim = (min(mp[0], 0) - 1, min(mp[1], 0) - 1, 500, 500)
gh = Z.Guardia([vz], limiti=lim, nomi=["perno"], sopra=[True], alzata=5.0)
c.zone_source = lambda: gh
c.zone_need_home = lambda: True
mosse = []
vero_move = c.sim._move_to


def spia(target, feed, gen):
    mosse.append((tuple(c.sim.pos), tuple(target)))
    return vero_move(target, feed, gen)


c.sim._move_to = spia


def giudica(mosse, z0, alz=5.0):
    """I movimenti fatti davvero dalla scheda: sopra la zona solo a z0 + alzata; alla fine la Z è z0."""
    sopra = 0
    for a, b in mosse:
        if gh.tagliate(a[:2], b[:2]):
            if abs(a[2] - (z0 + alz)) > 0.01 or abs(b[2] - (z0 + alz)) > 0.01:
                return ("sopra la zona con la testa bassa", a, b)
            sopra += 1
    if not mosse or abs(mosse[-1][1][2] - z0) > 0.01:
        return ("Z non tornata", mosse[-1:] and mosse[-1][1])
    return sopra


jobh = ["G90 G21", "M5 S0", f"G53 G0 X{mp[0]:.3f} Y{zy:.3f}", "M3 S0", f"G53 G1 X{mp[0] + 5:.3f} Y{zy:.3f} S500 F3000",
        f"G53 G0 X{mp[0] + 100:.3f} Y{zy:.3f}", f"G53 G1 X{mp[0] + 105:.3f} Y{zy:.3f} S500", "M5 S0"]
c.stream_job(jobh)
until(lambda: fin, 30)
until(lambda: abs(c.last_status["MPos"][2] - z0) < 0.01, 5)
check("H5 scheda simulata, ogni movimento spiato: il lavoro finisce, la testa passa sopra la zona solo alzata di 5 mm "
      "e alla fine la Z è dov'era", fin and fin[-1][0] and giudica(mosse, z0) == 1
      and "G0 Z5" in c._job_sent and c.zone_z_pending is None and c._zl_ref is None,
      (fin, giudica(mosse, z0), c._job_sent))
check("H6 per la ripresa restano le righe del lavoro com'era, tutte confermate", c.job_lines == jobh
      and c.job_acked == len(jobh))
# lavoro fermato mentre la testa è alzata sopra la zona
lento = list(jobh[:5]) + [f"G53 G1 X{mp[0] + 100:.3f} Y{zy:.3f} S0 F600"] + [
    f"G53 G1 X{mp[0] + 100 + (k % 2) * 2:.3f} Y{zy + 1 + k * 0.1:.3f} S500 F3000" for k in range(300)] + ["M5 S0"]
c.sim.speedup = 2
fin.clear()
mosse.clear()
c.goto_machine(mp[0], zy - 30, 6000)
until(lambda: c.last_status.get("state") == "Idle" and abs(c.head_mpos()[1] - (zy - 30)) < 0.05, 20)
c.stream_job(lento)
until(lambda: c.sim.pos[2] > z0 + 4.9 and c.sim.pos[0] > mp[0] + 30, 30)
alta = c.sim.pos[2]
acked_allo_stop = c.job_acked
c.stop_job()
until(lambda: fin, 5)
until(lambda: c.zone_z_pending is not None, 5)
spin(0.3)
check("H7 lavoro fermato a testa alzata: FreeLaserCut se ne accorge dalla Z della scheda e dice di quanto è rimasta su",
      alta > z0 + 4.9 and fin and not fin[-1][0] and c.zone_z_pending is not None
      and abs(c.zone_z_pending - 5.0) < 0.01 and zl and abs(zl[-1] - 5.0) < 0.01, (alta, fin, c.zone_z_pending, zl))
# come fa la finestra: qualche riga rifatta per sicurezza (fino a 40), perché «confermata» non vuol dire «eseguita»
prog = RS.resume_program(c.job_lines, c.job_acked, min(c.job_acked, 40))
check("H8 la ripresa si fa sulle righe del lavoro com'era: nessun movimento della Z dentro (un «giù di 5» rimasto a "
      "metà farebbe scendere la testa sul pezzo), e ricomincia da prima dello spostamento non finito",
      c.job_lines == lento and 0 < c.job_acked < 46 and acked_allo_stop == c.job_acked
      and not any("Z" in x.split(";")[0] for x in prog) and RS.can_resume(c.job_lines, c.job_acked)[0]
      and lento[5] in prog, (c.job_acked, prog[:12]))
until(lambda: c.last_status.get("state") in ("Idle", "Alarm"), 5)
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 5)
fin.clear()
rif.clear()
c.stream_job(jobh)
until(lambda: fin, 5)
check("H9 con la Z rimasta su nessun lavoro parte (nemmeno la ripresa), e l'avviso dice di quanto",
      fin and not fin[-1][0] and "Z" in fin[-1][1] and rif and rif[-1].get("lavoro") and abs(rif[-1]["z"] - 5) < 0.01
      and not c.job_active, (fin, rif[-1:]))
check("H10 nemmeno la verifica parte", c.check_job(jobh) is False)
ok_r = c.zone_z_restore(600)
until(lambda: c.zone_z_pending is None, 10)
spin(0.3)
check("H11 «Riporta la Z dov'era»: la Z torna alla quota di prima del lavoro e il blocco si toglie da solo",
      ok_r and c.zone_z_pending is None and abs(c.last_status["MPos"][2] - z0) < 0.01 and zok, (ok_r, c.zone_z_pending))
c.sim.speedup = 50
until(lambda: c.last_status.get("state") == "Idle", 5)
fin.clear()
mosse.clear()
c.stream_job(prog)
until(lambda: fin, 30)
until(lambda: abs(c.last_status["MPos"][2] - z0) < 0.01, 5)
check("H12 poi la ripresa parte, rifà l'alzata da capo (sopra la zona solo a testa alzata) e finisce con la Z dov'era",
      fin and fin[-1][0] and giudica(mosse, z0) in (1, 2) and "G0 Z5" in c._job_sent and "G0 Z-5" in c._job_sent,
      (fin, giudica(mosse, z0)))
# lavoro fermato quando la testa NON è alzata: nessun avviso
fin.clear()
zl.clear()
c.sim.speedup = 2
c.stream_job(["G90 G21", "M5 S0", f"G53 G0 X{mp[0]:.3f} Y{zy:.3f}", f"G53 G0 X{mp[0] + 100:.3f} Y{zy:.3f}",
              f"G53 G1 X{mp[0] + 100:.3f} Y{zy + 150:.3f} S0 F600"])
until(lambda: c.sim.pos[1] > zy + 20, 30)
c.stop_job()
until(lambda: fin, 5)
spin(1.5)
check("H13 lavoro con un'alzata fermato dopo, con la testa già riabbassata: nessun blocco e nessun avviso",
      fin and not fin[-1][0] and c.zone_z_pending is None and not zl and c._zl_ref is None, (c.zone_z_pending, zl))
until(lambda: c.last_status.get("state") in ("Idle", "Alarm"), 5)
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 5)
c.sim.speedup = 50
# quando l'alzata non è permessa adesso: si gira intorno
c.rotary_z = True
fin.clear()
mosse.clear()
c.goto_machine(mp[0], zy - 30, 6000)
until(lambda: c.last_status.get("state") == "Idle" and abs(c.head_mpos()[1] - (zy - 30)) < 0.05, 20)
c.stream_job(jobh)
until(lambda: fin, 30)
check("H14 con il rotativo sul motore della Z: nessun movimento della Z, la testa gira intorno alla zona",
      fin and fin[-1][0] and not any("Z" in x for x in c._job_sent)
      and not any(gh.tagliate(a[:2], b[:2]) for a, b in mosse) and all(abs(b[2] - z0) < 0.01 for _a, b in mosse),
      (fin, c._job_sent))
c.rotary_z = False
c.jog_z(20, 600)
until(lambda: abs(c.last_status["MPos"][2]) < 0.01, 10)
fin.clear()
c.goto_machine(mp[0], zy - 30, 6000)
until(lambda: c.last_status.get("state") == "Idle" and abs(c.head_mpos()[1] - (zy - 30)) < 0.05, 20)
c.stream_job(jobh)
until(lambda: fin, 30)
check("H15 con la Z in cima alla corsa (limiti software): niente alzata, la testa gira intorno",
      fin and fin[-1][0] and not any("Z" in x for x in c._job_sent), (fin, c._job_sent))
muro_h = Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": zx, "y": lim[1] - 5, "w": 20, "h": 600})], limiti=lim,
                   nomi=["muro"], sopra=[True], alzata=5.0)
c.zone_source = lambda: muro_h
fin.clear()
c.stream_job(jobh)
until(lambda: fin, 5)
check("H16 …e se intorno non c'è strada il lavoro non parte, dicendo perché la testa non si alza",
      fin and not fin[-1][0] and "strada" in fin[-1][1] and "non si alza" in fin[-1][1] and not c.job_active, fin)
c.zone_source = lambda: gh
c.jog_z(-20, 600)
until(lambda: abs(c.last_status["MPos"][2] + 20) < 0.01, 10)
got = {}
c.check_finished.connect(lambda r: got.__setitem__("check", r))
ok_c = c.check_job(jobh)
until(lambda: "check" in got, 30)
check("H17 la verifica ($C) controlla le righe che partiranno davvero (alzate comprese) e passa",
      ok_c and got.get("check") == [], got)
until(lambda: c.ready_after_check(), 10)
rif.clear()
check("H18 la verifica di un lavoro con il laser acceso nella zona non parte e lo dice",
      c.check_job(["G90", f"G53 G0 X{mp[0]:.3f} Y{zy:.3f}", "M3 S500", f"G53 G1 X{mp[0] + 100:.3f} Y{zy:.3f} F3000"])
      is False and rif and rif[-1].get("lavoro"))
# scheda scollegata durante un lavoro che alzava la testa
c.sim.speedup = 2
fin.clear()
zl.clear()
c.goto_machine(mp[0], zy - 30, 6000)
until(lambda: c.last_status.get("state") == "Idle" and abs(c.head_mpos()[1] - (zy - 30)) < 0.05, 20)
c.stream_job(lento)
until(lambda: c.sim.pos[2] > z0 + 4.9, 30)
c.disconnect_port()
spin(0.3)
check("H19 scheda scollegata durante un lavoro che alzava la testa: di quanto è rimasta su non si sa, e si dice",
      c.zone_z_pending == 0.0 and zl == [None], (c.zone_z_pending, zl))
c.connect_port(SIM_PORT)
c.sim.speedup = 50
until(lambda: c.board_settings.get(130) is not None)
c.home()
until(lambda: c.homed_once and c.last_status.get("state") == "Idle", 30)
fin.clear()
c.stream_job(jobh)
until(lambda: fin, 5)
r19 = fin and not fin[-1][0] and "Z" in fin[-1][1]
check("H20 …ricollegata: i lavori non partono finché la persona non dice che la Z è a posto; «Riporta» lì non c'è",
      r19 and c.zone_z_restore() is False and c.zone_z_pending == 0.0, fin)
c.zone_z_clear()
check("H21 «La Z è a posto»: il blocco si toglie", c.zone_z_pending is None and len(zok) >= 2)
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
      "zones" in acts and acts["zones"] in w.laser_menu_actions() + [a for m in w.m_laser.findChildren(type(w.m_laser))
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


# ------------------------------------------------------------------------------------------------ (I) alzata: finestra
p.zones = [dict(RETT, sopra=True)]
p.z_motor, p.k40_board, p.af_toward_minus = False, "", True
p.zone_lift, p.zone_lift_tested, p.zone_lift_sign = 5.0, 5.0, 1
w._zg_cache = None
check("I1 macchina senza la Z motorizzata nel profilo: nessuna alzata, anche con la prova fatta",
      zone_ui.alzata(w) == 0 and zone_ui.guardia(w).alzata == 0 and zone_ui.guardia(w).dure is None)
p.z_motor = True
check("I2 Z motorizzata, alzata accesa e provata: la guardia alza di +5 sulle zone «sopra»",
      zone_ui.alzata(w) == 5.0 and zone_ui.guardia(w).alzata == 5.0 and zone_ui.guardia(w).sopra == [True])
stati = {}
p.zone_lift_tested = 3.0
stati["provata per meno mm"] = zone_ui.alzata(w)
p.zone_lift_tested, p.zone_lift_sign = 5.0, 0
stati["mai provata"] = zone_ui.alzata(w)
p.zone_lift_sign, p.af_toward_minus = 1, False
stati["verso della Z cambiato dopo la prova"] = zone_ui.alzata(w)
p.af_toward_minus, p.k40_board = True, "M2"
stati["K40"] = zone_ui.alzata(w)
p.k40_board, p.zone_lift = "", 0.0
stati["alzata spenta"] = zone_ui.alzata(w)
p.zone_lift, p.z_motor = 5.0, 1
stati["z_motor non proprio True"] = zone_ui.alzata(w)
p.z_motor, p.zone_lift_tested = True, "x"
stati["prova rovinata nel file"] = zone_ui.alzata(w)
check("I3 l'alzata NON vale: provata per meno mm, mai provata, verso della Z cambiato dopo la prova, K40, spenta, "
      "valori rovinati", all(v == 0 for v in stati.values()), stati)
p.zone_lift_tested, p.zone_lift_sign, p.af_toward_minus = 5.0, -1, False
check("I4 macchina con la Z al contrario provata così: alzata -5", zone_ui.alzata(w) == -5.0)
p.af_toward_minus = True
p.zone_lift, p.zone_lift_tested, p.zone_lift_sign = 0.0, 0.0, 0
p.zones = []
d = w.zones_dialog()
spin(0.2)
p.zones = [dict(RETT)]
d.ricarica(0)
d.c_sopra.setChecked(True)
check("I5 la spunta «La testa può passarci sopra alzandosi» si salva nella zona", p.zones[0]["sopra"] is True
      and "sopra" in d.lista.item(0).text())
p.z_motor = False
d.ricarica(0)
check("I6 senza Z motorizzata: alzata, prova e spunta spente, e la finestra dice perché",
      not d.s_alza.isEnabled() and not d.b_prova.isEnabled() and not d.c_sopra.isEnabled()
      and "asse Z" in d.l_alza.text())
p.z_motor = True
d.ricarica(0)
d.s_alza.setValue(6.0)
check("I7 alzata scritta ma non provata: salvata, ma la testa gira ancora intorno (e la finestra lo dice)",
      p.zone_lift == 6.0 and zone_ui.alzata(w) == 0 and "Non ancora provata" in d.l_alza.text()
      and d.b_prova.isEnabled())
risposte, domande = [], []


def finta_chiedi(titolo, testo, bottoni):
    domande.append((testo, tuple(bottoni)))
    return risposte.pop(0) if risposte else len(bottoni) - 1


d.chiedi = finta_chiedi
check("I8 la prova non parte a macchina scollegata", d.prova_alzata() is False and "Collega" in d.detto
      and not domande)
w.ctl.connect_port(SIM_PORT)
w.ctl.sim.speedup = 50
until(lambda: w.ctl.board_settings.get(130) is not None)
until(lambda: w.ctl.last_status.get("state") == "Idle", 10)
check("I9 con i limiti software e la Z in cima la prova non parte, e dice che non c'è corsa",
      d.prova_alzata() is False and "corsa" in d.detto and not domande, d.detto)
w.ctl.jog_z(-20, 600)
until(lambda: w.ctl.last_status.get("MPos") and abs(w.ctl.last_status["MPos"][2] + 20) < 0.01, 10)
zq = w.ctl.last_status["MPos"][2]
zviste, zmandate = [], []
w.ctl.line_sent.connect(lambda x: zmandate.append(x) if "Z" in x else None)


def prova(risp):
    risposte[:] = risp
    domande.clear()
    zmandate.clear()
    partita = d.prova_alzata()
    until(lambda: d._prova is None, 30)
    until(lambda: abs(w.ctl.last_status["MPos"][2] - zq) < 0.01, 5)
    return partita


def z_di(riga):
    return float(riga.split("Z")[1].split()[0])


prova([1])
check("I10 «Annulla» alla prima domanda: la Z non si muove", not zmandate and zone_ui.alzata(w) == 0)
prova([0, 1])
check("I11 primo passo di 1 mm soltanto; risposta «È scesa»: la testa torna dov'era, l'alzata resta spenta e si "
      "dice di cambiare il verso della Z",
      [z_di(x) for x in zmandate] == [1.0, -1.0] and zone_ui.alzata(w) == 0 and p.zone_lift_tested == 0
      and "verso" in d.detto and abs(w.ctl.last_status["MPos"][2] - zq) < 0.01, (zmandate, d.detto))
prova([0, 2])
check("I12 risposta «Non si è mossa, o non sono sicuro»: alzata spenta", [z_di(x) for x in zmandate] == [1.0, -1.0]
      and zone_ui.alzata(w) == 0, zmandate)
prova([0, 0, 1])
check("I13 è salita, ma in cima «ha toccato o ha sforzato»: alzata spenta, testa riportata giù",
      [z_di(x) for x in zmandate] == [1.0, 5.0, -6.0] and zone_ui.alzata(w) == 0 and "meno millimetri" in d.detto,
      (zmandate, d.detto))
prova([0, 0])  # alla seconda domanda non c'è risposta: finestra chiusa = l'ultima, la prudente
check("I14 finestra della domanda chiusa senza rispondere: vale la risposta prudente, alzata spenta",
      zone_ui.alzata(w) == 0)
partita = prova([0, 0, 0])
check("I15 è salita ed è arrivata in cima libera: solo ora l'alzata vale (6 mm, verso +), salvata nel profilo, e la "
      "testa è tornata dov'era",
      partita and [z_di(x) for x in zmandate] == [1.0, 5.0, -6.0] and zone_ui.alzata(w) == 6.0
      and (p.zone_lift, p.zone_lift_tested, p.zone_lift_sign) == (6.0, 6.0, 1)
      and MachineProfile.load(p.path()).zone_lift_tested == 6.0 and "Accesa e provata" in d.l_alza.text(),
      (zmandate, zone_ui.alzata(w), d.detto))
check("I16 le domande sono tre e dicono che cosa guardare", len(domande) == 3 and "1 mm" in domande[1][0]
      and "6" in domande[2][0] and len(domande[1][1]) == 3)
d.s_alza.setValue(9.0)
check("I17 alzata aumentata oltre quella provata: non vale più finché non si rifà la prova", zone_ui.alzata(w) == 0
      and "Non ancora provata" in d.l_alza.text())
d.s_alza.setValue(4.0)
check("I18 alzata più bassa di quella provata: vale", zone_ui.alzata(w) == 4.0)
prova([0, 1])
check("I19 una prova rifatta e andata male toglie anche la prova buona di prima", zone_ui.alzata(w) == 0
      and p.zone_lift_tested == 0)
from freelasercut import profile_share  # noqa: E402

p.zones, p.head_box = [dict(RETT, sopra=True)], [5, 5, 5, 5]
p.zone_lift, p.zone_lift_tested, p.zone_lift_sign = 6.0, 6.0, 1
fp = profile_share.export_profile(p, os.path.join(_T, "condiviso.flcprofile"))
imp = profile_share.read_profile(fp)
check("I19b profilo esportato e importato da un altro: zone, ingombro e prova dell'alzata NON passano (la prova "
      "fatta su un'altra macchina non vale)", imp.zones == [] and list(imp.head_box) == [0, 0, 0, 0]
      and (imp.zone_lift, imp.zone_lift_tested, imp.zone_lift_sign) == (0, 0, 0)
      and "zone_lift_tested" not in open(fp, encoding="utf-8").read())
p.zone_lift_tested, p.zone_lift_sign = 0.0, 0
w._zg_cache = None
w.ctl.zone_z_left.emit(5.0)
spin(0.2)
w.ctl.zone_z_pending = 5.0
d.aggiorna_z()
check("I20 Z rimasta su: avviso in alto con «Riporta la Z dov'era» e «La Z è a posto», e lo stesso nella finestra",
      w.banner.isVisible() and "5.0" in w.banner_text.text() and w.banner_buttons.count() >= 2
      and not d.l_z.isHidden() and not d.b_z_riporta.isHidden())
w.ctl.zone_z_clear()
spin(0.2)
check("I21 «La Z è a posto»: avviso tolto", not w.banner.isVisible() and d.l_z.isHidden())
w.ctl.zone_refused.emit({"msg": "prova di avviso", "riga": 3, "zona": 0, "punto": (0, 0), "lavoro": True})
spin(0.1)
check("I22 un lavoro che non parte per una zona lo dice con un avviso che resta (non solo nella barra di stato)",
      w.banner.isVisible() and "prova di avviso" in w.banner_text.text())
w.banner.hide()
w.ctl.disconnect_port()
spin(0.3)
p.zones, p.zone_lift, p.zone_lift_tested, p.zone_lift_sign, p.z_motor = [], 0.0, 0.0, 0, False
w.editor.doc.zones = []
w._zg_cache = None
d.ricarica()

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

# guasti dell'alzata: ognuno deve essere visto dalla rilettura (rivedi) o dal confronto dei tratti accesi
vera_alzata = Z.riscrivi_alzata
Z.riscrivi_alzata = lambda *a, **k: [x for x in vera_alzata(*a, **k) if x != "G0 Z-5"]  # guasto: non si riabbassa
check("L1 se la testa non venisse riabbassata, la rilettura lo vedrebbe (laser acceso con la testa alzata)",
      rivedi(Z.controlla(jl, gs, (0, 0)).righe, gs, (0, 0), 5.0) is not None)
Z.riscrivi_alzata = lambda line, t, strada, alzata, mm=1.0: vera_alzata(line, t, strada, -alzata, mm)  # verso sbagliato
check("L2 se l'alzata andasse dalla parte sbagliata (giù), la rilettura lo vedrebbe",
      rivedi(Z.controlla(jl, gs, (0, 0)).righe, gs, (0, 0), 5.0) is not None)
Z.riscrivi_alzata = lambda line, t, strada, alzata, mm=1.0: [x for x in vera_alzata(line, t, strada, alzata, mm)
                                                              if x != "G1"]  # guasto: G1 non rimesso in vigore
pr3 = MachineProfile()
pr3.negative_space = False
pr3.slow_travel, pr3.travel_feed = True, 3000.0
jv3 = gcode.generate(doc, pr3, gcode.JobOptions(start_from="absolute"))
gp3 = Z.Guardia([[pr3.to_machine(*q) for q in Z.vietata_nel_telaio({"forma": "cerchio", "x": 150, "y": 95, "w": 12})]],
                limiti=(0, 0, 450, 440), sopra=[True], alzata=5.0)
e3 = Z.controlla(jv3.lines, gp3, (0, 0))
check("L3 se dopo l'alzata G1 non tornasse in vigore, i lati incisi scritti senza G diventerebbero spostamenti: il "
      "confronto dei tratti accesi (G13) lo vedrebbe", accesi(e3.righe, (0, 0)) != accesi(jv3.lines, (0, 0)))
Z.riscrivi_alzata = vera_alzata
vera_sa = Z._strada_alzata
Z._strada_alzata = lambda guardia, t: [t.b]  # guasto: con la testa alzata si passa dritti anche sulle zone dure
check("L4 se la traversata alzata non girasse intorno alle zone dure, la rilettura lo vedrebbe (G6)",
      rivedi(Z.controlla(jl, gdue, (0, 0)).righe, gdue, (0, 0), 5.0) is not None)
Z._strada_alzata = vera_sa
check("L5 rimesso tutto a posto", rivedi(Z.controlla(jl, gdue, (0, 0)).righe, gdue, (0, 0), 5.0) is None
      and accesi(Z.controlla(jv3.lines, gp3, (0, 0)).righe, (0, 0)) == accesi(jv3.lines, (0, 0)))

d.close()
w.editor.dirty = False
w.close()
spin(0.2)
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
