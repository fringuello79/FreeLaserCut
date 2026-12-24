# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N1 del riesame della 0.23.11 (sicurezza): Stop e subito Avvia.

Lo Stop manda pausa e reset alla scheda. Se un lavoro nuovo partiva prima che arrivasse il saluto della scheda
(«Grbl …»), le sue prime righe partivano; poi il saluto arrivava, veniva preso per un riavvio «durante il lavoro» e il
lavoro nuovo era abbandonato SENZA M5: l'ultima riga arrivata alla scheda poteva essere un tratto acceso, e con M3
(potenza costante) il laser resta acceso a testa ferma (documentazione di Grbl 1.1, «Laser Mode»).

Correzione: (a) il lavoro nuovo aspetta il saluto, al più RESET_REPLY_S secondi dal reset; (b) un lavoro abbandonato
perché la scheda si è riavviata finisce comunque con M5.

A. Saluto ritardato di 0, 50, 300, 1000 ms × M3/M4 × Avvia dopo 0 e 50 ms: nessuna riga del lavoro nuovo parte prima
   del saluto; il lavoro nuovo finisce bene; le sue righe arrivano alla scheda tutte, una volta, nell'ordine; alla
   fine laser spento anche «a testa ferma».
B. Saluto più lento dell'attesa: il lavoro parte lo stesso allo scadere, viene abbandonato quando il saluto arriva, e
   dopo arriva l'M5 (M3 e M4).
C. Senza reset in sospeso l'avvio non aspetta niente.
D. Riavvio da sola a metà lavoro: messaggio di sempre, e in più l'M5.
E. Stop da solo: come prima (un solo esito, «interrotto»).
G. M5 di sicurezza rifiutato dalla scheda (in allarme): nessuna finestra d'errore.
H. Dal filo di lettura e a porta chiusa l'attesa non blocca.
X. Guasti messi apposta.
Uso: python tests/test_v2312_stop_avvia.py
"""
import os
import sys
import tempfile
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("FLC_SIM_GLITCH", "0")
_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[_k] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402

i18n.set_language("it")
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def spin(s, cond=None):
    e = time.time() + s
    while time.time() < e:
        app.processEvents()
        if cond is not None and cond():
            return True
        time.sleep(0.004)
    return cond() if cond is not None else True


def lavoro(n, m="M4", x0=10.0):
    """Tutti i tratti accesi: se il lavoro resta a metà senza M5, l'ultima riga è un tratto acceso."""
    L = ["G90 G21", f"{m} S0", f"G0 X{x0:.2f} Y10"]
    y = 10.0
    for i in range(n):
        y += 0.2
        L.append(f"G1 X{x0 + (40 if i % 2 == 0 else 0):.2f} Y{y:.2f} S600 F3000")
    return L + ["M5 S0", "G0 X0 Y0"]


class Banco:
    """Un controllore sul simulatore, con il registro di ciò che va alla scheda e dei saluti che ne escono."""

    def __init__(self, ritardo=0.0, veloce=8):
        self.c = c = GrblController()
        self.fin, self.note, self.err = [], [], []
        c.job_finished.connect(lambda ok, msg="": self.fin.append((ok, str(msg))))
        c.note.connect(lambda t: self.note.append(str(t)))
        c.error_raised.connect(lambda *a: self.err.append(a))
        c.connect_port(SIM_PORT)
        spin(1.5, lambda: c.last_status.get("state") == "Idle")
        self.sim = sim = c.sim
        sim.speedup = veloce
        sim.reset_reply_delay = ritardo
        self.ev = ev = []  # ("tx", riga) e ("saluto",) nell'ordine in cui succedono
        self._buf = b""
        w0, e0 = sim.write, sim._emit

        def w(data):
            for b in bytes(data):
                if b == 0x18:
                    ev.append(("reset", time.time()))
                elif b in (10, 13):
                    if self._buf.strip():
                        ev.append(("tx", self._buf.decode("latin1").strip(), time.time()))
                    self._buf = b""
                elif b not in (ord("?"), ord("!"), ord("~")) and b < 0x80:
                    self._buf += bytes([b])
            return w0(data)

        def e(text):
            if "Grbl" in text:
                ev.append(("saluto", time.time()))
            return e0(text)

        sim.write, sim._emit = w, e

    def righe(self, da=0):
        """Le righe G-code andate alla scheda (senza le domande del controllore, «$I» e «$$», che non muovono niente)."""
        return [x[1] for x in self.ev[da:] if x[0] == "tx" and not x[1].startswith("$")]

    def chiudi(self):
        if self.c.connected:
            self.c.disconnect_port()
        spin(0.05)


def stop_e_avvia(ritardo, m, attesa, n2=12, attesa_max=None, guasto=None):
    """Lavoro lungo, Stop, dopo `attesa` secondi un lavoro nuovo. -> dati per i controlli."""
    b = Banco(ritardo)
    c, sim = b.c, b.sim
    if attesa_max is not None:
        c.RESET_REPLY_S = attesa_max
    if guasto:
        guasto(c)
    c.stream_job(lavoro(80, m))
    spin(0.5)
    c.stop_job()
    spin(attesa)
    n0 = len(b.ev)
    reset_t = [x[1] for x in b.ev if x[0] == "reset"][-1]
    job2 = lavoro(n2, m, x0=200.0)
    t = time.time()
    c.stream_job(job2)
    durata_chiamata = time.time() - t
    partenza = time.time() - reset_t
    spin(40.0, lambda: len(b.fin) >= 2 and not c.job_active)
    spin(max(0.6, ritardo + 0.6))  # il saluto in ritardo e l'M5 hanno il tempo di arrivare
    spin(3.0, lambda: sim.state == "Idle")
    dopo = b.ev[n0:]
    idx_saluto = next((i for i, x in enumerate(dopo) if x[0] == "saluto"), None)
    idx_tx = next((i for i, x in enumerate(dopo) if x[0] == "tx" and not x[1].startswith("$")), None)
    saluto_prima = any(x[0] == "saluto" for x in b.ev[:n0] if x[0] == "saluto" and x[1] >= reset_t)
    out = dict(fin=list(b.fin), righe=b.righe(n0), job2=job2, standing=sim.standing, power=sim.power,
               laser=sim.laser, attivo=c.job_active, durata=durata_chiamata, partenza=partenza,
               prima_del_saluto=(not saluto_prima) and idx_tx is not None and (idx_saluto is None or idx_tx < idx_saluto),
               note=list(b.note), err=list(b.err))
    b.chiudi()
    return out


# ------------------------------------------------------------ A. saluto ritardato × M3/M4 × Avvia dopo 0 e 50 ms
for rit in (0.0, 0.05, 0.3, 1.0):
    for m in ("M3", "M4"):
        for att in (0.0, 0.05):
            r = stop_e_avvia(rit, m, att)
            nome = f"saluto dopo {int(rit * 1000)} ms, {m}, Avvia dopo {int(att * 1000)} ms"
            ok_fin = len(r["fin"]) == 2 and not r["fin"][0][0] and r["fin"][1][0]
            check(f"A {nome}: il lavoro nuovo finisce bene", ok_fin, r["fin"])
            check(f"A {nome}: nessuna sua riga parte prima del saluto", not r["prima_del_saluto"], r["righe"][:3])
            check(f"A {nome}: le sue righe arrivano tutte, una volta, nell'ordine", r["righe"] == r["job2"],
                  (len(r["righe"]), len(r["job2"]), r["righe"][:2]))
            check(f"A {nome}: alla fine laser spento, anche a testa ferma",
                  r["standing"] == 0 and r["power"] == 0 and not r["laser"] and not r["attivo"],
                  (r["standing"], r["power"], r["laser"]))
            if att == 0.0 and rit >= 0.3:
                check(f"A {nome}: la partenza ha aspettato il saluto (circa {int(rit * 1000)} ms dal reset)",
                      rit - 0.03 <= r["partenza"] <= rit + 0.6, f"{r['partenza']:.3f} s")

# ------------------------------------------------------------ B. saluto più lento dell'attesa
for m in ("M3", "M4"):
    r = stop_e_avvia(0.9, m, 0.0, n2=200, attesa_max=0.3)
    check(f"B {m}: scaduta l'attesa (0,3 s) il lavoro parte lo stesso", 0.25 <= r["partenza"] <= 0.8
          and len(r["righe"]) > 3, f"{r['partenza']:.3f} s, {len(r['righe'])} righe")
    check(f"B {m}: all'arrivo del saluto il lavoro è abbandonato con il messaggio di sempre",
          len(r["fin"]) == 2 and not r["fin"][1][0] and "riavviata" in r["fin"][1][1], r["fin"])
    check(f"B {m}: dopo l'abbandono arriva l'M5, ultima riga mandata", r["righe"] and r["righe"][-1] == "M5"
          and r["righe"].count("M5") == 1, r["righe"][-3:])
    check(f"B {m}: laser spento anche a testa ferma", r["standing"] == 0 and not r["laser"], (r["standing"], r["laser"]))
    check(f"B {m}: l'attesa scaduta è scritta nel registro", any("non ha salutato" in t for t in r["note"]), r["note"][-3:])

# ------------------------------------------------------------ C. senza reset in sospeso nessuna attesa
b = Banco(0.0)
t = time.time()
b.c.stream_job(lavoro(6))
dt = time.time() - t
ok = spin(30.0, lambda: bool(b.fin))
check("C1 avvio normale: nessuna attesa e lavoro finito bene", dt < 0.25 and ok and b.fin[-1][0], (dt, b.fin))
b.c.soft_reset()
spin(0.5)
b.fin.clear()
t = time.time()
b.c.stream_job(lavoro(6))
dt = time.time() - t
ok = spin(30.0, lambda: bool(b.fin))
check("C2 reset con risposta già arrivata: nessuna attesa", b.c._reset_wait == 0.0 and dt < 0.25 and ok and b.fin[-1][0],
      (dt, b.fin))

# ------------------------------------------------------------ D. riavvio da sola a metà lavoro
for m in ("M3", "M4"):
    b = Banco(0.0)
    n0 = len(b.ev)
    b.c.stream_job(lavoro(300, m))
    spin(0.6)
    b.sim.reboot()
    spin(5.0, lambda: bool(b.fin))
    spin(0.6)
    rr = b.righe(n0)
    check(f"D {m}: riavvio da sola: lavoro interrotto con il messaggio di sempre", b.fin and not b.fin[-1][0]
          and "riavviata" in b.fin[-1][1], b.fin)
    check(f"D {m}: e dopo arriva l'M5; laser spento a testa ferma", rr and rr[-1] == "M5" and b.sim.standing == 0,
          (rr[-2:], b.sim.standing))
    b.chiudi()

# ------------------------------------------------------------ E0. 0.24.0: Stop in momenti sempre diversi del lavoro
# Fra la pausa e il reset dello Stop passano 0,15 s: una conferma arrivata lì faceva partire la riga dopo (circa 1 su 10)
def righe_dopo_stop(volte):
    male = []
    for k in range(volte):
        b = Banco(0.0)
        b.c.stream_job(lavoro(80))
        spin(0.3 + 0.007 * k)
        n0 = len(b.ev)
        b.c.stop_job()
        spin(0.25)
        male += [r for r in b.righe(n0) if r != "M5"]
        b.chiudi()
    return male


male = righe_dopo_stop(40)
check("E0 Stop in 40 momenti diversi: nessuna riga parte dopo", not male, male[:4])
b = Banco(0.0)
b.c.stream_job(lavoro(40))
spin(0.4)
b.c.stop_job()
spin(1.0)
b.c.stream_job(lavoro(6))
check("E0b dopo lo Stop un lavoro nuovo parte e finisce", spin(15.0, lambda: bool(b.fin) and b.fin[-1][0]), b.fin)
b.chiudi()

# ------------------------------------------------------------ E. Stop da solo: come prima
b = Banco(0.3)
b.c.stream_job(lavoro(80))
spin(0.4)
n0 = len(b.ev)
b.c.stop_job()
spin(1.2)
check("E1 Stop da solo: un solo esito, «interrotto», nessuna riga in più verso la scheda",
      len(b.fin) == 1 and not b.fin[0][0] and b.righe(n0) == [] and b.sim.standing == 0, (b.fin, b.righe(n0)))
check("E2 arrivato il saluto, niente resta in sospeso", b.c._reset_wait == 0.0)
b.chiudi()

# ------------------------------------------------------------ G. M5 di sicurezza rifiutato: nessuna finestra
b = Banco(0.0)
b.c.stream_job(lavoro(300, "M3"))
spin(0.5)
vero_proc = b.sim._process


def rifiuta(line, gen):
    if line.strip().upper() == "M5":
        b.sim._emit("error:9\r\n")
        return
    return vero_proc(line, gen)


b.sim._process = rifiuta
b.sim.reboot()
spin(5.0, lambda: bool(b.fin))
spin(0.8)
check("G1 M5 rifiutato dalla scheda: nessuna finestra d'errore, una riga nel registro", not b.err
      and any("M5 dopo il riavvio rifiutato" in t for t in b.note), (b.err, b.note[-3:]))
b.sim._process = vero_proc
b.chiudi()

# ------------------------------------------------------------ H. l'attesa non blocca
b = Banco(0.0)
c = b.c
vero_thread = c._read_thread
c._reset_wait = time.time()
c._read_thread = threading.current_thread()
t = time.time()
r = c._attendi_reset()
dt = time.time() - t
c._read_thread = vero_thread
check("H1 dal filo di lettura nessuna attesa", r is False and dt < 0.1, dt)
c._reset_wait = time.time()
c.RESET_REPLY_S = 5.0
threading.Timer(0.2, c.disconnect_port).start()
t = time.time()
c._attendi_reset()
dt = time.time() - t
check("H2 porta chiusa durante l'attesa: si smette subito di aspettare", dt < 1.0, dt)
spin(0.2)
c2 = GrblController()
c2._reset_wait = time.time() - 10.0
t = time.time()
c2._attendi_reset()
check("H3 un reset vecchio non fa aspettare", time.time() - t < 0.1 and c2._reset_wait == 0.0)


# ------------------------------------------------------------ X. guasti messi apposta
def senza_attesa(c):
    c._attendi_reset = lambda: True


def senza_m5(c):
    c._spegni_dopo_riavvio = lambda: None


def senza_niente(c):
    senza_attesa(c)
    senza_m5(c)


r = stop_e_avvia(0.3, "M3", 0.0, n2=200, guasto=senza_attesa)
check("X1 guasto «niente attesa»: il lavoro nuovo parte prima del saluto e viene abbandonato (A lo vede)",
      r["prima_del_saluto"] and len(r["fin"]) == 2 and not r["fin"][1][0], (r["prima_del_saluto"], r["fin"]))
check("X1b …ma con l'M5 il laser a testa ferma è comunque spento", r["standing"] == 0, r["standing"])
r = stop_e_avvia(0.9, "M3", 0.0, n2=200, attesa_max=0.3, guasto=senza_m5)
check("X2 guasto «niente M5» con il saluto lento: in M3 il laser resta acceso a testa ferma (B lo vede)",
      r["standing"] > 0 and "M5" not in r["righe"], (r["standing"], r["righe"][-2:]))
r = stop_e_avvia(0.3, "M3", 0.0, n2=200, guasto=senza_niente)
check("X3 senza la correzione (il difetto N1): lavoro abbandonato e laser acceso a testa ferma in M3",
      len(r["fin"]) == 2 and not r["fin"][1][0] and r["standing"] > 0, (r["fin"], r["standing"]))
r = stop_e_avvia(0.3, "M4", 0.0, n2=200, guasto=senza_niente)
check("X4 lo stesso in M4: lavoro abbandonato senza M5 (il laser dinamico è spento da fermo)",
      len(r["fin"]) == 2 and not r["fin"][1][0] and "M5" not in r["righe"] and r["laser"], (r["fin"], r["laser"]))

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
