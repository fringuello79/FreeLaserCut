# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 1.0 — movimenti automatici prudenti (evoluzione2, SWIITOL E18 PRO, 30/12: testa contro il finecorsa).

(A) regole: velocità, attese, riquadro dei dischi, lati dell'homing, che cosa dice un finecorsa toccato; (B) nessun
programma di servizio contiene G0 e nessuna procedura ha una velocità scritta nel codice; (C) calibrazioni intere sul
simulatore con una macchina che perde passi oltre una certa velocità, con i finecorsa veri, con i motori che mollano, con
la corsa più corta del profilo, piccola, ruotata, con il primo disco coperto dalla testa, con una zona vietata; (D) il pannello, i bordi annotati, niente
«Riprendi» per un disco; (X) guasti voluti.
Uso: python tests/test_v252_giri_prudenti.py [classica|banco]
"""
import math
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[_k] = TMP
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
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import camera as CAM  # noqa: E402
from freelasercut import camera_calib as cc  # noqa: E402
from freelasercut import giri  # noqa: E402
from freelasercut import head_camera as HC  # noqa: E402
from freelasercut import head_grid as HG  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402


def prof(bx=365.0, by=305.0, **k):
    p = MachineProfile()
    p.name = "prova giri"
    p.bed_x, p.bed_y = float(bx), float(by)
    p.negative_space = False
    p.homing = True
    p.area_kept = [p.bed_x, p.bed_y]  # area scelta dalla persona: niente confronto con la targa del modello
    for a, b in k.items():
        setattr(p, a, b)
    return p


# ================================================================ A  regole
casi = [(dict(travel_feed=3000.0), 3000), (dict(travel_feed=12000.0), 3000), (dict(travel_feed=1200.0), 1200),
        (dict(travel_feed=0.0), 3000), (dict(travel_feed=float("nan")), 3000), (dict(travel_feed="x"), 3000),
        (dict(travel_feed=3000.0, max_rate_x=2000.0, max_rate_y=1500.0), 1500),
        (dict(travel_feed=3000.0, max_rate_x=35000.0, max_rate_y=20000.0), 3000),
        (dict(vel_giri=1000.0, travel_feed=3000.0), 1000), (dict(vel_giri=9000.0), 3000), (dict(travel_feed=5.0), 100)]
got = [giri.velocita(prof(**k)) for k, _ in casi]
check("A1 velocità: spostamenti a vuoto del profilo, quella scelta vince, mai oltre 3000 né oltre la scheda",
      got == [float(v) for _, v in casi], got)
check("A2 con un tetto (macchina senza homing) vale il più basso", giri.velocita(prof(), 2500) == 2500.0
      and giri.velocita(prof(travel_feed=1000.0), 2500) == 1000.0)
lente = [(bx, by, v) for bx in (100, 400, 1500) for by in (100, 400, 1500) for v in (100.0, 800.0, 3000.0)]
check("A3 l'attesa basta sempre per attraversare il piano due volte, e non scende sotto il minuto",
      all(giri.attesa(prof(bx, by), v) >= max(60.0, 2 * math.hypot(bx, by) / v * 60) for bx, by, v in lente))
ok, peggio = True, None
for bx, by in ((80, 80), (100, 100), (150, 130), (365, 305), (400, 400), (850, 850), (1300, 900)):
    for m in (0.0, 5.0, 20.0, 40.0, 80.0):
        for b in ({}, {"x1": bx - 0.2 * bx}, {"y1": by - 15.0, "x1": bx - 10.0},
                  {"x0": 0.25 * bx, "x1": 0.75 * bx}):
            p = prof(bx, by, margine_giri=m, bordi_toccati=b, homing=len(b) < 2)
            q, s = giri.riquadro_dischi(p), HC.safe_box(p)
            r = giri.RAGGIO_DISCO
            if not (q[0] - r >= s[0] and q[1] - r >= s[1] and q[2] + r <= s[2] and q[3] + r <= s[3]
                    and q[2] - q[0] >= 12 and q[3] - q[1] >= 12 and len(cc.seq_grid_in(q)) == 36):
                ok, peggio = False, (bx, by, m, b, q, s)
check("A4 140 casi (piani da 80 a 1300, margini, bordi annotati): i dischi interi stanno nella zona sicura", ok, peggio)
check("A5 senza scelte e senza bordi la griglia è quella di sempre (14 mm)",
      np_ok := all(math.isclose(a, b, abs_tol=1e-6) for g, h in zip(cc.seq_grid(365, 305), cc.seq_grid_in(
          giri.riquadro_dischi(prof()))) for a, b in zip(g, h)))
check("A6 il margine scelto dalla persona sposta la zona sicura, al più di un quarto del piano",
      HC.safe_box(prof(margine_giri=30.0)) == (30.0, 30.0, 335.0, 275.0)
      and HC.safe_margin(prof(100, 100, margine_giri=80.0)) == 25.0)
ev = prof(bordi_toccati={"y0": 57.32})
check("A7 il bordo sbagliato già nel profilo di evoluzione2 (davanti a 57 mm) non conta più; uno vero sì",
      HC.safe_box(ev) == HC.safe_box(prof()) and HC.safe_box(prof(bordi_toccati={"x1": 340.0}))[2] < 338.0
      and HC.safe_box(prof(homing=False, bordi_toccati={"y0": 57.32}))[1] > 57.0)
check("A8 lati dell'homing: davanti a sinistra; nessuno senza homing", giri.lati_di_casa(prof()) == {"x0", "y0"}
      and giri.lati_di_casa(prof(homing=False)) == set())
P = giri.Passata()
P.segna(15.0, 290.0)
P.segna(350.0, 15.0)
P.segna(216.0, 14.0, 2.0)
S = giri.spiega_tocco
check("A9 evoluzione2, primo giro: a Y 12 dove tre dischi erano già riusciti = posizione persa",
      S(prof(), P, (216.0, 14.0), (201.0, -276.0), (217.0, 12.17), True) == ("persa", ""))
check("A10 evoluzione2, secondo giro: verso Y 19 fermata a 40 = posizione persa",
      S(prof(), P, (182.5, 19.4), (167.0, -270.0), (182.5, 40.8), True) == ("persa", ""))
check("A11 area più grande della macchina: verso un bordo mai raggiunto = bordo vero, anche in diagonale verso casa",
      S(prof(), P, (355.0, 15.0), (100.0, 0.0), (352.0, 15.0), True) == ("bordo", "x1")
      and S(prof(), giri.Passata(), (15.0, 290.0), (-160.0, 275.0), (29.0, 268.0), True) == ("bordo", "y1"))
check("A12 senza homing il lato dello zero può essere un bordo vero; da ferma non si sa",
      S(prof(homing=False), giri.Passata(), (15.0, 15.0), (-50.0, 0.0), (20.0, 15.0), False) == ("bordo", "x0")
      and S(prof(), P, (15.0, 15.0), (0.0, 0.0), (15.0, 15.0), True) == ("", ""))
check("A13 posizione non riletta dopo l'allarme: basta la meta già raggiunta prima",
      S(prof(), P, (300.0, 280.0), (100.0, 100.0), None, True) == ("persa", "")
      and S(prof(), P, (300.0, 300.0), (100.0, 100.0), None, True) == ("bordo", "y1"))
check("A14 i dischi si ritrovano dove sono stati incisi; cartoni vecchi e valori rovinati: la griglia di sempre",
      CAM.griglia_incisa(prof(dischi_incisi=[30, 30, 300, 250]))[0][:2] == (30.0, 30.0)
      and all(CAM.griglia_incisa(prof(dischi_incisi=v))[0][:2] == (14.0, 14.0)
              for v in ([], None, [1, 2], ["a", 0, 1, 2], [30, 30, 900, 250], [50, 50, 40, 60])))
check("A15 controllo con la sola prima fila: misura lo scarto in X e in Y", abs(CAM.perso_in_riga(
    (14, 14), (100, 500), (74, 14), (220, 500), (30, 14), (132, 492)) - 4.0) < 1e-6 and CAM.perso_in_riga(
    (14, 14), (100, 500), (74, 14), (220, 500), (30, 14), (132, 500)) < 1e-6)

# ---- riesame del 30/12: dischi di controllo
g365 = [x[:2] for x in cc.seq_grid_in((14.0, 14.0, 351.0, 291.0))]
g80 = [x[:2] for x in cc.seq_grid_in((14.0, 14.0, 66.0, 66.0))]
g100m = [x[:2] for x in cc.seq_grid_in(giri.riquadro_dischi(prof(100, 100, margine_giri=25.0)))]
check("A16 disco di controllo finale: a 8 mm dal primo disco visto, verso il centro della sua fila",
      CAM.posto_finale(g365, 6, 0) == (22.0, 14.0) and CAM.posto_finale(g365, 6, 5) == (343.0, 14.0)
      and CAM.posto_finale(g365, 6, 8)[0] < g365[8][0] and CAM.posto_finale(g365, 6, 8)[1] == g365[8][1])
check("A17 …e non si incide se toccherebbe il disco vicino (80 × 80; 100 × 100 con 25 mm di margine)",
      CAM.posto_finale(g80, 6, 0) is None and CAM.posto_finale(g100m, 6, 0) is None
      and CAM.posto_finale([x[:2] for x in cc.seq_grid_in((14.0, 14.0, 86.0, 86.0))], 6, 0) == (22.0, 14.0))
check("A18 i controlli partono dai dischi visti: i primi due vicini della prima fila; il disco sopra, a serpentina",
      CAM.coppia_vista({0: 1, 1: 1}, 2, 6) == (0, 1) and CAM.coppia_vista({1: 1, 2: 1, 4: 1}, 6, 6) == (1, 2)
      and CAM.coppia_vista({1: 1}, 2, 6) is None and CAM.coppia_vista({0: 1, 2: 1, 4: 1}, 6, 6) is None
      and CAM.coppia_vista({4: 1, 5: 1, 6: 1}, 18, 6) == (4, 5) and (CAM.sopra(0, 6), CAM.sopra(3, 6), CAM.sopra(7, 6))
      == (11, 8, 16) and all(g365[CAM.sopra(k, 6)][0] == g365[k][0] for k in range(30)))


def _lente(x, y):  # una camera con la lente molto curva: pixel di un punto del piano
    u, v = (x - 180.0) / 300.0, (y - 150.0) / 300.0
    d = 1.0 / (1.0 + 0.3 * (u * u + v * v))
    return (640.0 + 900.0 * u * d, 360.0 - 900.0 * v * d)


_a, _b, _c3, _su = g365[0], g365[1], g365[2], g365[11]
_curva = CAM.perso_in_curva(_a, _lente(*_a), _lente(*_b), _lente(*_c3), _b[0] - _a[0], (38.0, 14.0), _lente(38.0, 14.0))
_retta = CAM.perso_in_riga(_a, _lente(*_a), _b, _lente(*_b), (38.0, 14.0), _lente(38.0, 14.0))
_vic = CAM.perso_vicino(_a, _lente(*_a), _b, _lente(*_b), _su, _lente(*_su), (14.0, 22.0), _lente(14.0, 22.0))
_vic3 = CAM.perso_vicino(_a, _lente(*_a), _b, _lente(*_b), _su, _lente(*_su), (14.0, 22.0), _lente(14.0, 25.0))
check("A19 lente molto curva, macchina ferma: i controlli con tre dischi misurano meno di 0,5 mm (la retta fra due "
      "dischi oltre 1 mm); uno spostamento vero di 3 mm si vede",
      _curva < 0.5 and _vic < 0.6 and _retta > 1.0 and 2.0 < _vic3 < 4.0, (_curva, _retta, _vic, _vic3))
_libero = CAM.DISCO_LIBERO
CAM.DISCO_LIBERO = 0.0
check("X4 guasto «il disco finale si incide anche se tocca il vicino»: se ne accorge A17", CAM.posto_finale(g80, 6, 0) is not None)
CAM.DISCO_LIBERO = _libero

# ================================================================ B  programmi e codice
plan = HG.GridPlan(5.0, 1.2, 5, 5)
righe = CAM.disc_lines(100.0, 80.0, 300.0, 800.0, 1200.0) + CAM.test_disc_lines(300.0, 800.0, 1200.0)
if plan is not None:
    righe += plan.gcode((100.0, 100.0, lambda dx, dy: (dx, dy)), 300.0, vel=1200.0)


def spenti_e_accesi(lines):
    """Ogni G1/G2 con la potenza e la velocità in vigore (stato modale)."""
    f = s = None
    out = []
    for ln in lines:
        w = dict(re.findall(r"([A-Z])(-?[\d.]+)", ln))
        f, s = float(w["F"]) if "F" in w else f, float(w["S"]) if "S" in w else s
        if {"X", "Y", "I"} & set(w):
            out.append((s, f))
    return out


mossi = spenti_e_accesi(righe)
check("B1 dischi, prova di un disco e griglia della testa: nessun G0; a laser spento la velocità scelta, acceso la sua",
      plan is not None and not any(re.search(r"\bG0?0\b", ln) for ln in righe)
      and all(f == 1200.0 for s, f in mossi if not s) and all(f in (800.0, HC.MARK_FEED) for s, f in mossi if s),
      (plan, sorted(set(mossi))))
fissi = []
for nome in ("camera.py", "head_camera.py", "head_grid.py", "head_autocal.py", "head_camera_ui.py"):
    t = open(os.path.join(ROOT, "freelasercut", nome), encoding="utf-8").read()
    fissi += [(nome, m) for m in re.findall(r"goto_machine\([^\n]*,\s*\d{3,}\)|[\"']G0 [XY]", t)]
check("B2 nel codice delle telecamere non è rimasta una velocità fissa né un G0", not fissi, fissi)

_vai, _casa = giri.vai, giri.lati_di_casa
giri.vai = lambda x, y, f: f"G0 X{x:.3f} Y{y:.3f}"
check("X2 guasto «di nuovo G0 verso i dischi»: se ne accorge B1", any(ln.startswith("G0") for ln in CAM.disc_lines(1, 1, 1, 1)))
giri.vai = _vai
giri.lati_di_casa = lambda p: set()
check("X3 guasto «lato dell'homing non riconosciuto»: tornerebbero il bordo falso e la zona sicura sbagliata",
      HC.safe_box(ev)[1] > 57.0 and S(prof(), giri.Passata(), (216.0, 14.0), (201.0, -276.0), (217.0, 12.17), True)[0]
      == "bordo")
giri.lati_di_casa = _casa


# ================================================================ C  calibrazioni intere
def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=10.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def scheda(bx, by, neg=False):
    c = GrblController()
    c.connect_port(SIM_PORT)
    c.sim.settings[130], c.sim.settings[131] = f"{bx:.3f}", f"{by:.3f}"
    c.sim.settings[1] = "25"
    until(lambda: c.board_settings.get(130) is not None and c.board_info, 8)
    c.request_settings()
    spin(0.4)
    c.home()
    until(lambda: c.homed and c.last_status.get("state") == "Idle", 20)
    c.sim.speedup = 60
    return c


def calibra(p, c, prepara=None, metodo="target", timeout=240):
    """Una calibrazione intera. finecorsa_veri larghi: servono a registrare le velocità."""
    s = c.sim
    s.finecorsa_veri = (-1.0, -1.0, p.bed_x + 1.0, p.bed_y + 1.0)
    s.velocita_viste = []
    s.slip_xy, s.burn_marks = [0.0, 0.0], []
    if prepara:
        prepara(s)
    cam = CAM.SimCamera(s, occlude=True)
    spin(0.4)
    ac = CAM.AutoCam(c, cam, p, grid_n=5, method=metodo)
    res = {"inizio": time.time()}
    dischi = [0]
    c.job_finished.connect(lambda ok, _m: dischi.__setitem__(0, dischi[0] + (1 if ok else 0)))
    ac.need_user.connect(lambda _m: ac.continue_())
    ac.finished.connect(lambda mdl, msg: res.update(model=mdl, msg=msg))
    ac.start()
    until(lambda: "msg" in res, timeout)
    spin(0.3)
    cam.close()
    res.update(ac=ac, dischi=dischi[0], vel=list(s.velocita_viste), slip=tuple(s.slip_xy), segni=list(s.burn_marks))
    return res


def errore(res, p):
    """Errore vero (mm) del modello sui punti della griglia, confrontato con la camera simulata."""
    m, g = res["model"], [x[:2] for x in cc.seq_grid(p.bed_x, p.bed_y, 4, 30.0)]
    cam = res["ac"].cam
    a, b = m.bed_to_img(g), cam.true_img(g)
    q = m.bed_to_img([(x + 1.0, y) for x, y in g])
    return float((((a - b) ** 2).sum(1) ** 0.5 / ((q - a) ** 2).sum(1) ** 0.5).max())


# la macchina di evoluzione2: oltre 3000 mm/min perde 3 mm ogni ritorno verso il fondo, 0,4 mm verso destra
PASSI = (3000.0, (0.13, 1.1), (0.0, 0.0))
quattro = UI == "banco"  # nel Banco bastano i casi principali: la procedura è la stessa

c = scheda(365, 305)
p = prof(travel_feed=3000.0)
r = calibra(p, c, lambda s: setattr(s, "passi_persi", PASSI))
vmax = max((v for v, _ in r["vel"]), default=0)
check("C1 E18 PRO che perde passi oltre 3000: la calibrazione riesce, mai oltre 3000 mm/min, nessun passo perso",
      r["model"] is not None and vmax <= 3000.0 + 1e-6 and r["slip"] == (0.0, 0.0) and errore(r, p) < 1.0,
      (r.get("msg"), vmax, r["slip"]))
check("C2 40 dischi (36, tre controlli presto e quello finale) e un riquadro ricordato nel profilo",
      r["dischi"] == 40 and p.dischi_incisi == [14.0, 14.0, 351.0, 291.0], (r["dischi"], p.dischi_incisi))
fuori = [m for m in r["segni"] if not (11.9 <= m[0] <= 353.1 and 11.9 <= m[1] <= 293.1)]
check("C3 tutti i segni stanno a 12 mm dai bordi", not fuori, fuori[:3])

def rimetti(c):
    c.soft_reset()
    spin(0.4)
    c.unlock()
    spin(0.3)
    c.sim.passi_persi = c.sim.idle_slip = None
    c.home()
    spin(0.5)
    until(lambda: c.homed and not c.busy and c.last_status.get("state") == "Idle", 20)


vero = giri.VEL_MAX
giri.VEL_MAX = 6000.0
p2 = prof(travel_feed=6000.0)
r = calibra(p2, c, lambda s: setattr(s, "passi_persi", PASSI))
check("C4 la stessa a 6000: ci si ferma al primo controllo, prima di qualunque finecorsa, e si dice quanti mm",
      r["model"] is None and r["dischi"] <= 3 and "ha perso la posizione" in r["msg"] and "prima della fine" in r["msg"]
      and c.last_status.get("state") != "Alarm", (r.get("msg"), r["dischi"]))
check("C5 dopo: serve l'homing, niente punti a mano su dischi fuori posto, nessun bordo annotato",
      not c.homed and r["ac"].last_photo is None and not p2.bordi_toccati)
rimetti(c)
presto = CAM.PERSO_PRESTO
CAM.PERSO_PRESTO = {}
r = calibra(p2, c, lambda s: setattr(s, "passi_persi", PASSI))
giri.VEL_MAX = vero
check("X1 guasto «senza controllo presto»: come nel rapporto, la testa finisce contro il finecorsa",
      r["model"] is None and "allarme 1" in r["msg"], (r.get("msg"), r["dischi"]))
CAM.PERSO_PRESTO = presto
check("C6 …e il messaggio dice «posizione persa», non «area troppo grande»; nessun bordo annotato",
      "ha perso la posizione" in r["msg"] and "non c'entra" in r["msg"] and not p2.bordi_toccati, (r["msg"], p2.bordi_toccati))


rimetti(c)
if not quattro:
    r = calibra(prof(), c, lambda s: setattr(s, "idle_slip", (0.0, -0.35)))
    check("C7 motori che mollano da fermi (0,35 mm a fermata): fermata presto, con il consiglio della casella",
          r["model"] is None and r["dischi"] < 30 and "Tieni alimentati i motori" in r["msg"], (r.get("msg"), r["dischi"]))
    rimetti(c)
    # corsa vera più corta del profilo, in fondo e a destra
    p3 = prof()
    r = calibra(p3, c, lambda s: setattr(s, "finecorsa_veri", (-1.0, -1.0, 341.0, 306.0)))
    check("C8 macchina davvero più corta a destra: messaggio dell'area e bordo destro annotato vicino a quello vero",
          r["model"] is None and "area di lavoro" in r["msg"] and "non c'entra" not in r["msg"]
          and set(p3.bordi_toccati) == {"x1"} and abs(p3.bordi_toccati["x1"] - 341.0) < 12.0, (r["msg"], p3.bordi_toccati))
    rimetti(c)
    r = calibra(p3, c, lambda s: setattr(s, "finecorsa_veri", (-1.0, -1.0, 341.0, 306.0)))
    check("C9 rifatta: resta lontana dal bordo annotato e riesce", r["model"] is not None
          and max(m[0] for m in r["segni"]) < 341.0 and errore(r, p3) < 1.5, r.get("msg"))
    rimetti(c)
    p4 = prof(margine_giri=35.0)
    r = calibra(p4, c, lambda s: setattr(s, "finecorsa_veri", (-1.0, 30.0 - 60.0, 334.0, 272.0)))
    check("C10 finecorsa a ridosso dell'area, margine scelto 35 mm: riesce al primo colpo", r["model"] is not None
          and not p4.bordi_toccati and p4.dischi_incisi[0] >= 35.0, (r.get("msg"), p4.dischi_incisi))
    rimetti(c)
    r = calibra(prof(vel_giri=1500.0), c)
    check("C11 velocità scelta 1500: nessun movimento più veloce", r["model"] is not None
          and max(v for v, _ in r["vel"]) <= 1500.0, (r.get("msg"), max(v for v, _ in r["vel"])))
    r = calibra(prof(), c, metodo="spot")
    check("C12 metodo del puntino: stessa velocità, stessi margini", max(v for v, _ in r["vel"]) <= 3000.0
          and r["ac"]._passata.box[0] >= 14.0, (r.get("msg"), r["ac"]._passata.box))
    c.disconnect_port()
    c = scheda(110, 110)
    p5 = prof(110, 110)
    r = calibra(p5, c)
    check("C13 piano piccolo (110 × 110): i controlli presto che non ci stanno si saltano, la calibrazione finisce",
          "msg" in r and "posizione" not in r["msg"] and r["dischi"] >= 36, (r.get("msg"), r["dischi"]))
    # ---- riesame del 30/12
    c.disconnect_port()
    c = scheda(80, 80)
    r = calibra(prof(80, 80), c)
    check("C14 piano 80 × 80: riesce (prima il disco di controllo, a contatto con il vicino, faceva dire «posizione persa» "
          "a una macchina che non aveva perso niente)", r["model"] is not None and r["dischi"] == 36
          and r["slip"] == (0.0, 0.0), (r.get("msg"), r["dischi"]))
    c.disconnect_port()
    # il primo disco resta sotto la testa parcheggiata: i controlli si fanno lo stesso, dal primo disco visto
    c = scheda(365, 305)
    _park = CAM.AutoCam._park
    CAM.AutoCam._park = lambda self: ((15.0, 15.0), 0.0)
    giri.VEL_MAX = 6000.0
    r = calibra(prof(travel_feed=6000.0), c, lambda s: setattr(s, "passi_persi", PASSI))
    giri.VEL_MAX = vero
    check("C15 primo disco coperto dalla testa e macchina che perde passi: ci si ferma lo stesso prima del finecorsa",
          r["model"] is None and 0 not in r["ac"].guess and "ha perso la posizione" in r["msg"]
          and "prima della fine" in r["msg"] and c.last_status.get("state") != "Alarm", (r.get("msg"), r["dischi"]))
    rimetti(c)
    r = calibra(prof(), c)
    CAM.AutoCam._park = _park
    check("C16 primo disco coperto, macchina sana: riesce, con i controlli (38 dischi o più)", r["model"] is not None
          and 0 not in r["ac"].guess and r["dischi"] >= 38 and r["ac"].controllo is not None, (r.get("msg"), r["dischi"]))
    c.disconnect_port()
    # piano ruotato (casa dietro a sinistra), macchina più corta del profilo: il primo spostamento parte dall'angolo di
    # casa e tocca subito. Il bordo annotato deve essere quello vero (prima: «sinistro», e rifacendo toccava ancora)
    p6 = prof(view_rot=3)
    c = scheda(*p6.travel())
    corta = (-1.0, -1.0, p6.travel()[0] - 24.0, p6.travel()[1] + 1.0)
    r = calibra(p6, c, lambda s: setattr(s, "finecorsa_veri", corta))
    check("C17 piano ruotato, corsa più corta: al primo spostamento il bordo annotato è quello davanti, vicino al vero",
          r["model"] is None and set(p6.bordi_toccati) == {"y0"} and abs(p6.bordi_toccati["y0"] - 24.0) < 12.0,
          (r.get("msg"), p6.bordi_toccati))
    rimetti(c)
    r = calibra(p6, c, lambda s: setattr(s, "finecorsa_veri", corta))
    check("C18 …e rifatta riesce", r["model"] is not None and r["dischi"] >= 36, (r.get("msg"), r["dischi"]))
    c.disconnect_port()
    # zona vietata alla testa in mezzo al piano: i dischi che ci cadono si saltano
    from freelasercut.core import zona as Z  # noqa: E402

    c = scheda(365, 305)
    gz = Z.Guardia([Z.vietata_nel_telaio({"forma": "rett", "x": 150.0, "y": 100.0, "w": 60.0, "h": 60.0})],
                   limiti=(-1, -1, 366, 306), nomi=["morsetto"])
    c.zone_source = lambda: gz
    c.zone_need_home = lambda: True
    r = calibra(prof(), c)
    dentro = [m for m in r["segni"] if 150.0 <= m[0] <= 210.0 and 100.0 <= m[1] <= 160.0]
    check("C19 zona vietata in mezzo al piano: i dischi che ci cadono si saltano e la calibrazione riesce (prima si "
          "fermava a metà)", r["model"] is not None and not dentro and 30 <= r["dischi"] < 40, (r.get("msg"), r["dischi"]))
    c.zone_source = None
c.disconnect_port()

# ================================================================ D  finestra
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
cam = w.camera
w.on_profile(prof(bordi_toccati={"y0": 57.32, "x1": 350.0}, margine_giri=12.0, vel_giri=1800.0))
w.plane_changed() if hasattr(w, "plane_changed") else None
check("D1 il pannello segue la macchina scelta", (cam.vel_giri.value(), cam.margine_giri.value()) == (1800, 12),
      (cam.vel_giri.value(), cam.margine_giri.value()))
check("D2 si vede solo il bordo vero, con il modo per dimenticarlo", "destro (350 mm)" in cam.bordi.text()
      and "davanti" not in cam.bordi.text() and "Dimenticali" in cam.bordi.text(), cam.bordi.text())
cam.dimentica_bordi()
check("D3 «Dimenticali»: via dal profilo e dal pannello", not w.profile.bordi_toccati and cam.bordi.isHidden())
cam.margine_giri.setValue(25)
cam.vel_giri.setValue(0)
riletto = MachineProfile.load(w.profile.path())
check("D4 margine e velocità si salvano con la macchina", (riletto.margine_giri, riletto.vel_giri) == (25.0, 0.0))
nuovo = MachineProfile()
nuovo.keep_choices(w.profile) if hasattr(nuovo, "keep_choices") else None
check("D5 rifacendo il profilo le scelte restano", "margine_giri" in MachineProfile.SCELTE
      and "vel_giri" in MachineProfile.SCELTE)

w.ctl.connect_port(SIM_PORT)
until(lambda: w.ctl.connected and w.ctl.last_status.get("state") == "Idle", 15)
w._interrupted = None
w.ctl.sim.speedup = 0.2
w.ctl.prossimo_di_servizio = True
w.ctl.stream_job(["G90 G21", "M4 S0"] + CAM.disc_lines(60.0, 60.0, 300.0, 800.0) + ["M5 S0"])
until(lambda: w.ctl.job_acked > 3, 5)
w.ctl.stop_job()
spin(0.8)
check("D6 un disco fermato a metà non si propone da riprendere", w._interrupted is None and w.ctl.job_di_servizio)
segno = (["G0 X1"], 1)
w._interrupted = segno
w.ctl.prossimo_di_servizio = True
w.ctl.stream_job(["G90 G21", "M5 S0"])
spin(0.8)
check("D7 un disco finito non cancella il lavoro della persona rimasto da riprendere", w._interrupted is segno)
w._interrupted = None
w.ctl.stream_job(["G90 G21", "M4 S0"] + [f"G1 X{10 + i % 2 * 100} Y{10 + i} F600 S100" for i in range(60)] + ["M5 S0"])
until(lambda: w.ctl.job_acked > 5, 5)
w.ctl.stop_job()
spin(0.8)
check("D8 un lavoro vero fermato a metà si riprende come prima", w._interrupted is not None and not w.ctl.job_di_servizio)
w.ctl.disconnect_port()
spin(0.3)
w.editor.dirty = False
print(f"{sum(results)}/{len(results)} superati")
sys.stdout.flush()
os._exit(0 if all(results) else 1)
