# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15 (rapporto FLC-20261209-1112-111C, Thor): dopo un riavvio del PC la ripresa di una foto mostrava
«restante ~122:38:00» (122 ore) per un lavoro a cui mancava un'ora e mezza.

Causa (letta nel rapporto e riprodotta qui con i suoi numeri): la ripresa dopo un riavvio non ha la stima riga per
riga, quindi il tempo che manca si calcola contando le righe. Il conto era «tempo di lavoro / righe fatte» dall'inizio:
la ripresa comincia portando la testa sul punto (circa 3 s) mentre la scheda ha già confermato le 20 righe che le
stanno nella coda, cioè 3 s per 5 righe «fatte», per le 727 018 del lavoro = 121 ore. Il numero mostrato scende al
più di 4 secondi al secondo: dopo un'ora era ancora a 117 ore.

Ora (`freelasercut/job_clock.py`): senza stima il ritmo si misura sulla seconda metà delle righe fatte (l'avvio esce
dal conto appena le righe raddoppiano) e il primo numero aspetta 10 righe e 5 secondi dopo il punto di misura; in più,
con o senza stima, un numero mostrato molto sopra il calcolo (più della metà e più di un minuto) scende senza il
limite dei 4 secondi al secondo.

Prove: (A) il caso del rapporto con i suoi numeri; (B) matrice coda della scheda × conferme a raffiche × avvio ×
ritmo; (C) righe di durata diversa; (D) pausa; (E) lavori piccoli e casi limite; (F) il numero molto sopra il calcolo
anche con la stima, e nessun effetto sui lavori normali; (G) il programma vero con il simulatore: lavoro interrotto,
programma riaperto, ripresa (Classica o Banco); guasti rimessi apposta in A, B e F.
Uso: python tests/test_v2315_tempo_ripresa.py [classica|banco]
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
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import job_clock  # noqa: E402
from freelasercut.job_clock import JobClock, round_left  # noqa: E402

ORA = 3600.0


def ritmo_di_prima(self, fatte):
    """Il conto della 0.23.14: tempo di lavoro / righe fatte, dall'inizio."""
    return self.active / fatte


class guasto:
    """Rimette apposta il comportamento di prima e poi lo toglie."""

    def __init__(self, ritmo=False, scarto=False):
        self.ritmo, self.scarto = ritmo, scarto

    def __enter__(self):
        self.vero = (JobClock._ritmo, job_clock.SCARTO)
        if self.ritmo:
            JobClock._ritmo = ritmo_di_prima
        if self.scarto:
            job_clock.SCARTO = float("inf")

    def __exit__(self, *a):
        JobClock._ritmo, job_clock.SCARTO = self.vero


PREAMBOLO = 8  # righe confermate subito: il preambolo di una ripresa fino allo spostamento sul punto


def senza_stima(n, ritmo, avvio=0.0, coda=16, raffica=1, passo=0.25, fino=None, pausa=None, durate=None,
                aspetta=True):
    """Lavoro di n righe senza stima. La scheda conferma una riga quando entra nella sua coda (coda + 4 righe avanti a
    quella in esecuzione), a gruppi di `raffica`. Per `avvio` secondi la macchina porta la testa sul punto e non
    esegue righe; con aspetta=True in quel tempo conferma solo il preambolo (come una scheda vera: la riga che
    accende il laser dopo lo spostamento aspetta che la coda si svuoti), con False conferma subito tutta la coda.
    ritmo: righe al secondo; durate: secondi di ogni riga (al posto di ritmo). pausa: (inizio, durata).
    -> lista di (t, vero che manca, mostrato, calcolo)."""
    fine = np.cumsum(np.asarray(durate, float)) if durate is not None else None
    lavoro = float(fine[-1]) if fine is not None else n / ritmo
    totale = avvio + lavoro + (pausa[1] if pausa else 0.0)
    clk = JobClock(n, now=0.0)
    out, t, done = [], 0.0, 0
    while t < (fino if fino is not None else totale):
        t += passo
        in_pausa = pausa is not None and pausa[0] <= t < pausa[0] + pausa[1]
        tl = t - (min(max(t - pausa[0], 0.0), pausa[1]) if pausa else 0.0) - avvio  # secondi di righe eseguite
        if tl <= 0:
            eseguite = 0
        elif fine is not None:
            eseguite = int(np.searchsorted(fine, tl, side="right"))
        else:
            eseguite = int(tl * ritmo)
        conf = min(n, eseguite + coda + 4) if t >= 0.1 else 0
        if aspetta and t < avvio:
            conf = min(conf, PREAMBOLO)
        conf = (conf // raffica) * raffica if conf < n else n
        done = max(done, conf)
        clk.tick(t, paused=in_pausa)
        clk.progress(done)
        out.append((t, max(0.0, totale - t), clk.left(t), clk.raw_left(t)))
    return out


def a_t(s, t):
    return min(s, key=lambda c: abs(c[0] - t))


def errore(s, frazione):
    c = a_t(s, frazione * s[-1][0])
    return 1.0 if c[2] is None else abs(c[2] - c[1]) / max(c[1], 1.0)


# ====================================================================== A. il caso del rapporto
print("--- A. il caso del rapporto 111C (727 018 righe, 76,4 righe/s, 3,15 s per arrivare sul punto)")
N, RITMO, AVVIO, VISTO = 727018, 76.4, 3.15, 4089.0  # dallo zip: scatola nera e finestra (trascorso 1:08:09)
s = senza_stima(N, RITMO, AVVIO, fino=VISTO)
numeri = [c for c in s if c[2] is not None]
primo = numeri[0]
check("A il primo numero arriva dopo almeno 5 s di lavoro misurato, entro 20 s", 5.0 <= primo[0] <= 20.0, primo[0])
check("A il primo numero è entro il 25 % del vero (prima: 121 ore)", abs(primo[2] - primo[1]) < 0.25 * primo[1],
      (round(primo[2]), round(primo[1])))
check("A mai sopra 1,3 volte il vero, in tutto il lavoro", max(c[2] / max(c[1], 1.0) for c in numeri) < 1.3,
      round(max(c[2] / max(c[1], 1.0) for c in numeri), 2))
dopo = [c for c in numeri if c[0] >= 60.0]
check("A dal primo minuto in poi entro il 5 % del vero", max(abs(c[2] - c[1]) / c[1] for c in dopo) < 0.05,
      round(max(abs(c[2] - c[1]) / c[1] for c in dopo), 3))
fin = s[-1]
check("A al momento della schermata del rapporto: 1 ora e mezza, non 122 (entro il 2 %)",
      abs(fin[2] - fin[1]) < 0.02 * fin[1] and 1.4 * ORA < round_left(fin[2]) < 1.6 * ORA,
      (round(fin[2]), round(fin[1])))
check("A una volta comparso il numero non sparisce più e non risale mai",
      all(c[2] is not None for c in s[s.index(primo):])
      and all(b[2] <= a[2] + 0.01 for a, b in zip(numeri, numeri[1:])))
with guasto(ritmo=True, scarto=True):
    g = senza_stima(N, RITMO, AVVIO, fino=VISTO)
gn = [c for c in g if c[2] is not None]
check("A guasto voluto (conto di prima): primo numero di decine di ore, e dopo 68 minuti è sceso di meno di 5 ore "
      "— come nel rapporto (lì 122 ore: dipende da quante righe erano confermate alla prima lettura)",
      gn[0][2] > 24 * ORA and g[-1][2] > 24 * ORA and gn[0][2] - g[-1][2] < 5 * ORA,
      (round(gn[0][2] / ORA), round(g[-1][2] / ORA)))
with guasto(ritmo=True):
    g2 = senza_stima(N, RITMO, AVVIO, fino=600.0)
c120 = a_t(g2, 120.0)
check("A guasto voluto a metà (conto di prima ma con la discesa senza limite): dopo 2 minuti il numero è già entro "
      "la metà più un minuto del calcolo", c120[2] <= 1.5 * c120[3] + 61.0, (round(c120[2]), round(c120[3])))

# ====================================================================== B. matrice
print("--- B. coda della scheda × raffiche × avvio × ritmo (lavori di 10 minuti)")
peggio, casi, buchi, salite, presto, primi = (0.0, None), 0, 0, 0, 0, (0.0, None)
for coda in (16, 127):
    for raffica in (1, 15):
        for avvio in (0.0, 3.0, 15.0):
            for ritmo in (5.0, 76.0, 400.0):
                for aspetta in (True, False):
                    n = int(ritmo * 600)
                    s = senza_stima(n, ritmo, avvio, coda=coda, raffica=raffica, aspetta=aspetta)
                    casi += 1
                    num = [c for c in s if c[2] is not None]
                    i0 = s.index(num[0])
                    buchi += sum(1 for c in s[i0:] if c[2] is None)
                    salite += sum(1 for a, b in zip(num, num[1:]) if b[2] > a[2] + 0.01)
                    presto += 1 if num[0][0] < avvio + 5.0 - 0.3 else 0
                    # la scheda conferma (coda + 4) righe avanti, il conto ne toglie 15: con una coda grande e righe
                    # lente quelle in più valgono secondi che il conto non può conoscere (era così anche prima)
                    ignoto = max(0.0, coda + 4 - 15) / ritmo
                    for f in (0.25, 0.5, 0.75):
                        c = a_t(s, f * s[-1][0])
                        e = max(0.0, abs(c[2] - c[1]) - ignoto) / max(c[1], 1.0)
                        if e > peggio[0]:
                            peggio = (e, (coda, raffica, avvio, ritmo, aspetta, f))
                    e = max(0.0, abs(num[0][2] - num[0][1]) - ignoto) / num[0][1]
                    if e > primi[0]:
                        primi = (e, (coda, raffica, avvio, ritmo, aspetta))
check("B 72 casi: il numero compare, non sparisce più e non risale mai", casi == 72 and buchi == 0 and salite == 0,
      (casi, buchi, salite))
check("B nessun numero prima di 5 s di righe eseguite dopo l'avvio", presto == 0, presto)
check("B errore a 25, 50 e 75 % del lavoro: sotto il 10 % nel caso peggiore (tolte le righe ancora nella coda)",
      peggio[0] < 0.10, peggio)
check("B il primo numero mostrato: entro il 25 % del vero nel caso peggiore", primi[0] < 0.25, primi)
with guasto(ritmo=True, scarto=True):
    sg = senza_stima(int(76 * 600), 76.0, 15.0, coda=16)
eg = max(errore(sg, f) for f in (0.25, 0.5, 0.75))
check("B guasto voluto (conto di prima, avvio di 15 s): errore oltre il 100 %", eg > 1.0, round(eg, 2))
with guasto(ritmo=True):
    sg = senza_stima(int(76 * 600), 76.0, 15.0, coda=16)
pg = [c for c in sg if c[2] is not None][0]
check("B guasto voluto a metà (conto di prima, discesa senza limite): il primo numero è comunque sbagliato di oltre "
      "10 volte — serve anche il conto nuovo", pg[2] > 10 * pg[1], (round(pg[2]), round(pg[1])))

# ====================================================================== C. righe di durata diversa
print("--- C. righe di durata diversa (senza stima non si può sapere: niente errori, niente salite, fine giusta)")
dur = [0.5] * 300 + [0.01] * 20000
s = senza_stima(len(dur), None, 2.0, durate=dur)
num = [c for c in s if c[2] is not None]
check("C tagli lenti e poi una foto: il numero c'è, non risale mai, non è mai negativo", num
      and all(b[2] <= a[2] + 0.01 for a, b in zip(num, num[1:])) and min(c[2] for c in num) >= 0.0)
check("C …e a fine lavoro è a zero (entro 10 s)", s[-1][2] is not None and s[-1][2] <= 10.0, s[-1][2])
m = a_t(s, 2.0 + 150.0 + 100.0)  # a metà della foto
check("C a metà della foto il calcolo segue il ritmo della foto (entro il 35 %), non quello dei tagli di prima",
      abs(m[3] - m[1]) < 0.35 * m[1], (round(m[3]), round(m[1])))

# ====================================================================== D. pausa
print("--- D. pausa")
s = senza_stima(int(76 * 600), 76.0, 3.0, pausa=(200.0, 60.0))
p1, p2, p3 = a_t(s, 205.0), a_t(s, 255.0), a_t(s, 262.0)
check("D in pausa il numero resta fermo", abs(p2[2] - p1[2]) < 0.6, (p1[2], p2[2]))
check("D alla ripresa non risale", p3[2] <= p2[2] + 0.01, (p2[2], p3[2]))
check("D …e il vero che manca resta entro il 5 % (la pausa non conta come lavoro)", abs(p3[2] - p3[1]) < 0.05 * p3[1],
      (round(p3[2]), round(p3[1])))

# ====================================================================== E. lavori piccoli e casi limite
print("--- E. lavori piccoli e casi limite")
guai = []
for n in (0, 1, 5, 19, 20, 21, 25, 45, 60, 200):
    try:
        s = senza_stima(n, 4.0, 1.0) if n else [(0.0, 0.0, JobClock(0, now=0.0).left(1.0), None)]
        num = [c[2] for c in s if c[2] is not None]
        if any(v < 0 for v in num) or any(b > a + 0.01 for a, b in zip(num, num[1:])):
            guai.append((n, "numero"))
        if n and s[-1][2] not in (None, 0.0) and s[-1][2] > 6.0:
            guai.append((n, "fine", s[-1][2]))
    except Exception as ex:  # noqa: BLE001
        guai.append((n, repr(ex)))
check("E da 0 a 200 righe: nessun errore, mai negativo, mai in salita, a fine lavoro zero o niente", not guai, guai)
c = JobClock(1000, now=0.0)
c.tick(1.0)
c.progress(1000)
check("E lavoro confermato tutto in un secondo: non si sa ancora (1.0: è in coda, non fatto), senza errori", c.left(1.0) is None,
      c.left(1.0))
c = JobClock(1000, now=0.0)
c.progress(500)
check("E righe fatte ma tempo di lavoro zero: nessun numero, nessuna divisione per zero", c.left(0.0) is None)
c = JobClock(N, now=0.0)
for k in range(1, 4000):
    c.tick(k * 1.0)
    c.progress(min(N, k * 200))
    c.raw_left(k * 1.0)
check("E i punti di misura sono uno per raddoppio delle righe: meno di 25 dopo 4000 letture su 727 018 righe",
      0 < len(c._punti) < 25, len(c._punti))


# ====================================================================== F. con la stima
print("--- F. con la stima: numero molto sopra il calcolo, e lavori normali uguali a prima")


def con_stima(est, lento, passo=0.25, cambia=None):
    """est: secondi stimati per riga; lento: tempo vero / stimato; cambia: (da questo secondo, nuovo lento)."""
    est = np.asarray(est, float)
    tot = len(est)
    clk = JobClock(tot, now=0.0)
    clk.set_estimate(np.cumsum(est))
    cum = np.cumsum(est)
    out, t, fatto_est, done = [], 0.0, 0.0, 0
    while fatto_est < cum[-1]:
        t += passo
        fatto_est += passo / (cambia[1] if cambia and t >= cambia[0] else lento)
        finite = int(np.searchsorted(cum, fatto_est, side="right"))
        done = max(done, min(tot, finite + 15))
        clk.tick(t)
        clk.progress(done)
        out.append((t, None, clk.left(t), clk.raw_left(t)))
    return out


est = [1.0] * 20000  # stima sbagliata di 20 volte: 20 000 s stimati, la macchina ce ne mette 1000
s = con_stima(est, 0.05)
c5 = a_t(s, 300.0)
check("F stima 20 volte troppo lunga: dopo 5 minuti il numero è entro la metà più un minuto del calcolo, e il "
      "calcolo entro il 10 % del vero", c5[2] <= 1.5 * c5[3] + 61.0 and abs(c5[3] - 700.0) < 70.0,
      (round(c5[2]), round(c5[3])))
with guasto(scarto=True):
    sg = con_stima(est, 0.05)
g5 = a_t(sg, 300.0)
check("F guasto voluto (discesa sempre limitata): dopo 5 minuti il numero è ancora oltre 10 volte il calcolo",
      g5[2] > 10 * g5[3], (round(g5[2]), round(g5[3])))
uguali = True
for lento in (0.8, 1.0, 1.25, 1.6):
    a = con_stima([0.8] * 200 + [0.02] * 6000, lento)
    with guasto(scarto=True):
        b = con_stima([0.8] * 200 + [0.02] * 6000, lento)
    uguali = uguali and [x[2] for x in a] == [x[2] for x in b]
check("F lavori normali (macchina dal 20 % più veloce al 60 % più lenta della stima): numeri identici a prima, uno "
      "per uno", uguali)

# ====================================================================== G. il programma vero
print("--- G. il programma vero con il simulatore: interrotto, riaperto, ripreso")
from freelasercut.core import job_save  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.01)


def until(cond, t=10.0):
    e = time.time() + t
    while time.time() < e:
        if cond():
            return True
        spin(0.03)
    return cond()


def casa(c):
    """Homing finito davvero (lo stato deve prima lasciare Idle, poi tornarci)."""
    c.home()
    until(lambda: not c.homed or c.last_status.get("state") == "Home", 3)
    until(lambda: c.homed and c.last_status.get("state") == "Idle", 30)
    spin(0.3)


# una «foto» lontana dall'origine: 60 passate da 100 mm a 6000 mm/min, 200 tratti per passata
foto = ["G90 G21", "M4 S0", "G0 X150 Y200", "G1 F6000"]
for k in range(60):
    xs = [150 + (j + 1) * 0.5 for j in range(200)]
    if k % 2:
        xs = [250 - (j + 1) * 0.5 for j in range(200)]
    foto.append(f"G0 Y{200 + k * 0.1:.2f}")
    foto += [f"G1 X{x:.2f} S{100 + (j * 37) % 300}" for j, x in enumerate(xs)]
foto += ["M5", "G0 X0 Y0"]


def ripresa_vera():
    """Avvia la foto, la interrompe a un quarto, chiude, riapre e riprende. -> (campioni (t, mostrato), durata,
    aveva la stima, testo della riga del tempo)."""
    job_save.clear(config_dir())
    w = MainWindow()
    w._confirm_discard = lambda: True
    spin(0.5)
    c = w.ctl
    c.connect_port(SIM_PORT)
    until(lambda: c.connected, 10)
    spin(1.0)
    casa(c)
    w.JOB_SAVE_MS = 200
    c.sim.speedup = 6
    w._run(list(foto))
    until(lambda: c.job_acked > len(foto) // 4, 60)
    spin(0.5)
    c.disconnect_port()
    until(lambda: not c.connected, 5)
    spin(0.4)
    w.close()
    spin(0.3)
    w2 = MainWindow()
    w2._confirm_discard = lambda: True
    spin(0.8)
    c2 = w2.ctl
    c2.connect_port(SIM_PORT)
    until(lambda: c2.connected, 10)
    spin(1.0)
    casa(c2)
    c2.sim.speedup = 1
    pronto = w2._interrupted is not None
    fine = {}
    c2.job_finished.connect(lambda ok, msg: fine.update(ok=ok, t=time.time()))
    t0 = time.time()
    w2.resume_job()
    stima = bool(c2.job_clock is not None and c2.job_clock.has_estimate)
    camp, testo = [], ""
    while "ok" not in fine and time.time() - t0 < 150:
        spin(0.2)
        v = c2.job_time_left()
        if v is not None:
            camp.append((time.time() - t0, v))
            if UI == "classica" and not testo:
                testo = w2.laser.eta.text()
    durata = fine.get("t", time.time()) - t0
    ok = fine.get("ok")
    w2.close()
    spin(0.3)
    return camp, durata, stima, testo, pronto, ok


camp, durata, stima, testo, pronto, ok = ripresa_vera()
check("G il lavoro interrotto viene riproposto e la ripresa finisce bene", pronto and ok is True, (pronto, ok))
check("G la ripresa dopo il riavvio ora ha la stima riga per riga (ricalcolata dal lavoro salvato)", stima is True)
check("G il tempo che manca compare", len(camp) > 5, len(camp))
rapporti = [v / max(durata - t, 1.0) for t, v in camp if durata - t > 5.0]
check("G mai oltre 1,6 volte il vero che manca (misurato a lavoro finito)", rapporti and max(rapporti) < 1.6,
      (round(max(rapporti), 2) if rapporti else None, round(durata, 1)))
check("G …e mai in salita", all(b[1] <= a[1] + 0.3 for a, b in zip(camp, camp[1:])))
if UI == "classica":
    check("G Classica: la riga sotto la barra dice «restante ~» con minuti, non ore", "restante ~" in testo
          and testo.rsplit("~", 1)[-1].count(":") == 1, testo)
# senza il ricalcolo della stima (com'era nel rapporto: si contano le righe) il numero resta sensato
vera_stima = MainWindow._stima_per_ripresa
MainWindow._stima_per_ripresa = lambda self, prog, lines: None
try:
    camp2, durata2, stima2, _t, pronto2, ok2 = ripresa_vera()
finally:
    MainWindow._stima_per_ripresa = vera_stima
r2 = [v / max(durata2 - t, 1.0) for t, v in camp2 if durata2 - t > 5.0]
check("G senza la stima (si contano le righe, come nel rapporto): ripresa finita, numero mai oltre 1,6 volte il "
      "vero, mai in salita", pronto2 and ok2 is True and stima2 is False and r2 and max(r2) < 1.6
      and all(b[1] <= a[1] + 0.3 for a, b in zip(camp2, camp2[1:])), (stima2, round(max(r2), 2) if r2 else None))
# Il guasto voluto per la causa sta in A e in B: il simulatore conferma subito le righe della coda (una scheda vera
# aspetta la fine dello spostamento), quindi qui il conto di prima non sbaglia abbastanza da distinguersi.

print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
