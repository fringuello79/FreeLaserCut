# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9, rapporto FLC-20261129-1320-1D26 (Creality Falcon2): «incisione foto, si è fermato al 48 % senza
allarmi, succede sempre». Nel registro: scheda Idle, 92 747 righe confermate, 7 righe in viaggio mai confermate, la
finestra di 127 byte piena, la testa esattamente dove porta l'ultima riga mandata. Gli «ok» si erano persi, non le
righe: la scheda aveva fatto tutto e il programma aspettava all'infinito.

Ora a metà lavoro: scheda ferma e muta da qualche secondo, righe in viaggio, e la testa dove porta l'ultima riga
mandata → le righe sono contate come confermate e il lavoro prosegue, dicendolo.

(A) lavoro senza perdite: niente di diverso da prima; (B) il rapporto 1D26: «ok» persi a metà lavoro fino a riempire la
finestra → il lavoro riparte da solo e la scheda riceve tutte le righe, una volta sola e in ordine; (C) più perdite
nello stesso lavoro; (D) alla fine del lavoro più risposte perse delle 3 di prima; (E) righe perse (non gli «ok»): la
testa non è dove dovrebbe, non si decide niente e lo si dice; Stop e ripresa; (F) posizione non nota: si aspetta di
più; (G) pausa della persona: non è uno stallo; (H) il campo Bf: dei report; (J) scheda che smette di eseguire ma risponde agli stati: non viene «recuperata» all'infinito;
(I) guasti messi apposta.
Uso: python tests/test_v239_ok_persi.py
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ.pop("FLC_SIM_NEGATIVE", None)
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import grbl as G, i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import resume as RS  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


def spin(t):
    until(lambda: False, t)


c = GrblController()
msgs, fin, prog, notes = [], [], [], []
c.message.connect(msgs.append)
c.note.connect(notes.append)
c.job_finished.connect(lambda ok, m: fin.append((ok, m)))
c.job_progress.connect(lambda d, t: prog.append((d, t)))
c.connect_port(SIM_PORT)
c.sim.speedup = 200
until(lambda: c.board_settings.get(130) is not None)
c.home()
until(lambda: c.homed_once and c.last_status.get("state") == "Idle", 30)
arrivate = []
vero_process = c.sim._process


def spia(line, gen):
    if line and line[0] in "GXYSM":
        arrivate.append(line)
    return vero_process(line, gen)


c.sim._process = spia


def lavoro(n=400):
    """Una piccola foto: righe avanti e indietro, tutte diverse (così si vede se una manca o arriva due volte)."""
    out = ["G90 G21", "M4 S0", "G0 X10 Y10", "G1 X10.5 S300 F6000"]
    for i in range(n):
        out.append(f"G1 X{10 + (i % 50) * 0.6 + 0.3:.3f} Y{10 + i * 0.05:.3f} S{300 + i % 7}")
    return out + ["M5 S0", "G0 X5 Y5"]


def corri(job, perdi=(), t=60):
    fin.clear()
    msgs.clear()
    arrivate.clear()
    c.sim.lose_ok_at = {c.sim._oks + k for k in perdi}
    t0 = time.time()
    c.stream_job(job)
    until(lambda: fin, t)
    c.sim.lose_ok_at = set()
    return time.time() - t0


JOB = lavoro()
puliti = [x for x in JOB]
FINESTRA = c.window()[0]
N_PERSI = FINESTRA // min(len(x) + 1 for x in JOB[4:-2]) + 1  # tanti «ok» persi da non lasciare posto a un'altra riga

# ------------------------------------------------------------------------------------------------ (A) senza perdite
dur = corri(JOB)
check("A1 lavoro senza perdite: finisce, nessun recupero, nessuna risposta persa, tutte le righe arrivate una volta",
      fin and fin[-1][0] and c.stall_recoveries == 0 and c.lost_replies == 0 and arrivate == puliti
      and c.job_acked == len(JOB), (fin, c.stall_recoveries, c.lost_replies, len(arrivate)))
check("A2 …e senza aspettare (meno di 3 s: nessuna attesa da stallo)", dur < 3.0, dur)

# ------------------------------------------------------------------------------------------------ (B) rapporto 1D26
# nel rapporto la finestra era di 127 byte e bastavano 7 «ok» persi; qui se ne perdono quanti ne servono a riempirla
perdi = tuple(120 + 3 * k for k in range(N_PERSI))
dur = corri(JOB, perdi)
check("B1 tanti «ok» persi a metà lavoro da riempire la finestra (scheda ferma, come nel rapporto): il lavoro riparte "
      "da solo e finisce", fin and fin[-1][0] and c.stall_recoveries >= 1,
      (fin, c.stall_recoveries, msgs[-2:], FINESTRA, N_PERSI))
check("B2 la scheda ha ricevuto tutte le righe del lavoro, una volta sola e nello stesso ordine",
      arrivate == puliti, (len(arrivate), len(puliti)))
check("B3 le risposte perse sono contate tutte e il lavoro risulta tutto confermato",
      c.lost_replies == len(perdi) and c.job_acked == len(JOB), (c.lost_replies, c.job_acked))
check("B4 la persona lo sa: messaggio nella barra e nota nel registro",
      any("risposte perse" in m and "prosegue" in m for m in msgs) and any("risposte perse a metà lavoro" in n
                                                                           for n in notes), msgs)
check("B5 l'attesa è stata di qualche secondo (il tempo di essere sicuri), non di più", 3.0 < dur < 15.0, dur)
check("B6 l'avanzamento arriva a tutte le righe", prog and prog[-1][0] == prog[-1][1] == len(JOB), prog[-1:])

# ------------------------------------------------------------------------------------------------ (C) più volte
perdi = tuple(range(60, 60 + N_PERSI)) + tuple(range(260, 260 + N_PERSI))
corri(JOB, perdi, 90)
check("C1 due stalli nello stesso lavoro: recuperati tutti e due, righe tutte arrivate una volta",
      fin and fin[-1][0] and c.stall_recoveries == 2 and arrivate == puliti and c.lost_replies == 2 * N_PERSI,
      (fin, c.stall_recoveries, c.lost_replies))

# ------------------------------------------------------------------------------------------------ (D) fine lavoro
n_ok = len(JOB)
corri(JOB, tuple(range(n_ok - 4, n_ok + 1)), 40)  # gli ultimi 5 «ok»
check("D1 alla fine del lavoro mancano 5 risposte (prima se ne accettavano al massimo 3 e restava fermo al 100 %): "
      "la testa è dove porta l'ultima riga, il lavoro si chiude", fin and fin[-1][0] and "risposte perse" in fin[-1][1]
      and arrivate == puliti, fin)

# ------------------------------------------------------------------------------------------------ (E) righe perse
fin.clear()
msgs.clear()
arrivate.clear()
c.stream_job(JOB)
until(lambda: c.job_acked > 150, 20)
c.sim._mute_until = time.monotonic() + 1.0  # per un secondo la scheda non riceve niente: righe perse, non «ok»
spin(9.0)
perse = len(getattr(c.sim, "lost", []))
check("E1 righe perse per strada (non gli «ok»): la scheda è ferma ma la testa NON è dove porta l'ultima riga "
      "mandata → nessun recupero, il lavoro non prosegue da solo saltando dei pezzi",
      perse > 0 and c.job_active and not fin and c.stall_recoveries == 0, (perse, fin, c.stall_recoveries))
check("E2 …e lo si dice una volta sola, con che cosa fare",
      sum(1 for m in msgs if "non può proseguire" in m) == 1, msgs)
c.stop_job()
until(lambda: fin, 5)
at = c.job_acked
check("E3 dopo Stop il lavoro si può riprendere (righe confermate note, ripresa possibile)",
      fin and not fin[-1][0] and 0 < at < len(JOB) and RS.can_resume(c.job_lines, at)[0], (fin, at))
until(lambda: c.last_status.get("state") in ("Idle", "Alarm"), 5)
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 5)
c.sim.lost = []
spin(1.5)  # il saluto della scheda dopo il reset

# ------------------------------------------------------------------------------------------------ (F) posizione ignota
vero_blind = G.STALL_BLIND_S
G.STALL_BLIND_S = 6.0
fin.clear()
msgs.clear()
arrivate.clear()
c.sim.lose_ok_at = {c.sim._oks + 120 + 3 * k for k in range(N_PERSI)}
vero_li = GrblController._lettore_iniziale
GrblController._lettore_iniziale = lambda self, pos=None: None  # come se all'avvio non si sapesse dov'è la testa
c.stream_job(JOB)
GrblController._lettore_iniziale = vero_li
t0 = time.time()
until(lambda: c.stall_recoveries >= 1 or fin, 30)
attesa = time.time() - t0
until(lambda: fin, 30)
c.sim.lose_ok_at = set()
G.STALL_BLIND_S = vero_blind
check("F1 senza conoscere la posizione il recupero c'è lo stesso, ma dopo un'attesa più lunga (qui 6 s invece di 3)",
      fin and fin[-1][0] and c.stall_recoveries == 1 and attesa > 5.5 and arrivate == puliti, (fin, attesa))

# ------------------------------------------------------------------------------------------------ (G) pausa
c.sim.speedup = 3
fin.clear()
arrivate.clear()
c.stream_job(JOB)
until(lambda: c.job_acked > 60, 20)
c.feed_hold()
spin(5.0)
ferma = c.stall_recoveries == 0 and c.job_active and c.last_status.get("state") == "Hold"
c.sim.speedup = 200
c.resume()
until(lambda: fin, 60)
check("G1 la pausa della persona (5 s in «Hold») non è uno stallo: nessun recupero, e alla ripresa il lavoro finisce "
      "con tutte le righe", ferma and fin and fin[-1][0] and c.stall_recoveries == 0 and arrivate == puliti,
      (ferma, fin, c.stall_recoveries))

# ------------------------------------------------------------------------------------------------ (H) campo Bf:
c._bf_max = (15, 127)
check("H1 se la scheda dice quanti posti ha liberi (Bf:), il recupero aspetta che sia davvero vuota",
      c._board_empty({"buffer": [15, 127]}) and not c._board_empty({"buffer": [15, 90]})
      and not c._board_empty({"buffer": [12, 127]}) and c._board_empty({}))
c._bf_max = None
c._job_sent_pos, c._job_acked_pos = (10.0, 20.0), (4.0, 20.0)
check("H2 «la testa è dove porta l'ultima riga»: entro 0,05 mm sì, più lontano no, senza dati non si sa",
      c._at_sent_pos({"MPos": [10.03, 20.0, 0]}) is True and c._at_sent_pos({"MPos": [10.2, 20.0, 0]}) is False
      and c._at_sent_pos({}) is None)
c._job_acked_pos = (10.0, 20.0)
ferma = c._at_sent_pos({"MPos": [10.0, 20.0, 0]})
c._job_acked_pos = None
check("H3 …ma non è una prova se le righe in viaggio non spostano la testa (giro chiuso, righe senza movimento): una "
      "scheda che non ha fatto niente avrebbe la testa nello stesso punto", ferma is None
      and c._at_sent_pos({"MPos": [10.0, 20.0, 0]}) is None)

# ------------------------------------------------------------------------------------------------ (J) scheda muta
spin(1.0)
fin.clear()
msgs.clear()
c.stream_job(JOB)
until(lambda: c.job_acked > 150, 20)
c.sim._g55_job_mute = True  # la scheda risponde agli stati ma non esegue e non conferma più niente
spin(9.0)
check("J1 scheda che smette di eseguire (risponde solo agli stati): la testa non è dove porta l'ultima riga → nessun "
      "recupero, lo si dice, il lavoro aspetta Stop", c.job_active and not fin and c.stall_recoveries == 0
      and any("non può proseguire" in m for m in msgs), (fin, c.stall_recoveries, msgs))
c.stop_job()
until(lambda: fin, 5)
until(lambda: c.last_status.get("state") in ("Idle", "Alarm"), 5)
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 5)
spin(1.5)
vero_blind = G.STALL_BLIND_S
G.STALL_BLIND_S = 4.0
vero_li = GrblController._lettore_iniziale
GrblController._lettore_iniziale = lambda self, pos=None: None  # posizione non nota: vale solo l'attesa lunga
fin.clear()
msgs.clear()
c.stream_job(JOB)
until(lambda: c.job_acked > 150, 20)
c.sim._g55_job_mute = True
spin(16.0)
GrblController._lettore_iniziale = vero_li
G.STALL_BLIND_S = vero_blind
check("J2 la stessa scheda muta, senza conoscere la posizione: un solo recupero «alla cieca», poi basta (nessun «ok» "
      "vero è più arrivato) e lo si dice; il lavoro non arriva in fondo facendo finta",
      c.job_active and not fin and c.stall_recoveries == 1 and any("non conferma più" in m for m in msgs),
      (fin, c.stall_recoveries, msgs))
c.stop_job()
until(lambda: fin, 5)
until(lambda: c.last_status.get("state") in ("Idle", "Alarm"), 5)
if c.last_status.get("state") == "Alarm":
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 5)
spin(1.5)

# ------------------------------------------------------------------------------------------------ (I) guasti voluti
vero_stall = GrblController._watch_job_stall
GrblController._watch_job_stall = lambda self, st: None  # com'era prima: nessun recupero a metà lavoro
fin.clear()
c.sim.lose_ok_at = {c.sim._oks + 120 + 3 * k for k in range(N_PERSI)}
c.stream_job(JOB)
spin(8.0)
fermo = c.job_active and not fin and c.job_acked < len(JOB)
check("I1 senza la correzione il lavoro resta fermo per sempre con la scheda ferma (il rapporto 1D26): B1 lo vede",
      fermo, (fin, c.job_acked))
GrblController._watch_job_stall = vero_stall
until(lambda: fin, 30)
c.sim.lose_ok_at = set()
check("I2 rimessa la correzione, lo stesso lavoro riparte e finisce", fin and fin[-1][0])
vero_at = GrblController._at_sent_pos
GrblController._at_sent_pos = lambda self, st: True  # guasto: la posizione non viene guardata
fin.clear()
msgs.clear()
arrivate.clear()
c.stream_job(JOB)
until(lambda: c.job_acked > 150, 20)
c.sim._mute_until = time.monotonic() + 1.0
until(lambda: fin, 40)
saltate = len(getattr(c.sim, "lost", []))
check("I3 se non si guardasse la posizione, con delle righe perse il lavoro proseguirebbe saltandole (E1 lo vede)",
      fin and fin[-1][0] and saltate > 0, (fin, saltate))
GrblController._at_sent_pos = vero_at

c.disconnect_port()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
