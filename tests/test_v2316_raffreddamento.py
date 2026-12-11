# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16: pause di raffreddamento nei lavori lunghi (richiesta su YouTube; decisioni di Ale; riesame dell'11/12).

A  regolazioni: profili vecchi spenti, valori fuori misura riportati nei limiti, galvo escluso
B  stato del laser lungo le righe (LaserState) e punto sicuro, con la scheda in modalità laser e no
C  la ripresa rimette modo, potenza, movimento in vigore e aria senza accendere il laser a testa ferma (modello delle
   regole di GRBL 1.1 in modalità laser: M3 tiene la potenza anche da fermo, G0 non accende, un movimento lungo zero
   viene scartato)
D  sul simulatore: la pausa arriva dopo il tempo di lavoro, solo in un punto sicuro; M5 S0; nessuna riga del lavoro
   durante la pausa; riprende da sola; il percorso inciso è identico a quello senza pause; la pausa non conta come riga
E  casi: niente pausa a meno di 2 minuti dalla fine; comando in pausa → ripresa manuale; Stop in pausa; testa da parte
   e ritorno; aria spenta e riaccesa
X  guasti voluti
"""
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ.pop("FLC_SIM_NEGATIVE", None)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))
from freelasercut import raffreddamento  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.raffreddamento import LaserState  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


# ---------------------------------------------------------------- A
p = MachineProfile()
check("A1 profilo di prima: pause spente", raffreddamento.settings(p) is None)
p.cool_on = True
p.cool_every_min, p.cool_for_min = 1e9, -5
cfg = raffreddamento.settings(p)
check("A2 valori fuori misura riportati nei limiti (600 min, 1 min)", cfg and cfg["every_s"] == 600 * 60
      and cfg["for_s"] == 60, cfg)
p.cool_every_min, p.cool_for_min = float("nan"), "dieci"
cfg = raffreddamento.settings(p)
check("A3 valori rovinati: quelli di serie (30 e 10 min)", cfg and cfg["every_s"] == 1800 and cfg["for_s"] == 600, cfg)
p.cool_on = "sì"
check("A4 «acceso» solo se è proprio sì (un testo non accende)", raffreddamento.settings(p) is None)
p.cool_on, p.galvo = True, True
check("A5 galvo: niente pause e il motivo è detto", raffreddamento.settings(p) is None
      and raffreddamento.unsupported(p))


# ---------------------------------------------------------------- B, C: modello di GRBL in modalità laser
class Grbl:
    """Modello indipendente della scheda (scritto qui, non usa LaserState): potenza che esce a testa ferma dopo ogni
    riga, con le regole di GRBL 1.1. Modalità laser ($32=1): M5 o S0 spento; M4 spento a testa ferma (la potenza
    segue la velocità; spindle_control.c); M3 con G0 in vigore spento; M3 con G1/G2/G3 in vigore acceso alla potenza
    scritta, perché ogni riga che lo rimette in pratica — fine di un tratto, «S…», «G1» senza assi, movimento lungo
    zero — sincronizza il laser (gcode.c; motion_control.c, mc_line). Senza modalità laser M3 e M4 sono un mandrino
    acceso. Uno «stato» qui è dopo la riga, con la testa ferma."""

    def __init__(self, laser_mode=True):
        import re

        self.re = re.compile(r"([GMSF])\s*([-+]?\d*\.?\d+)")
        self.lm = laser_mode
        self.moto, self.mode, self.s, self.f = 0, 5, 0.0, 0.0
        self.out = 0.0

    def line(self, text):
        t = text.split(";")[0].upper().replace(" ", "")
        if not t.startswith("$"):
            for k, v in self.re.findall(t):
                v = float(v)
                if k == "G" and v in (0, 1, 2, 3):
                    self.moto = int(v)
                elif k == "M" and v in (3, 4, 5):
                    self.mode = int(v)
                elif k == "S":
                    self.s = v
                elif k == "F":
                    self.f = v
        if self.mode == 5 or self.s <= 0:
            self.out = 0.0
        elif not self.lm:
            self.out = self.s
        else:
            self.out = self.s if (self.mode == 3 and self.moto != 0) else 0.0
        return self.out

    def state(self):
        return (self.moto, self.mode, self.s)


st = LaserState()
for ln in ("G90 G21", "M4 S0", "G0 X10 Y10", "G1 X20 S300 F3000"):
    st.feed(ln)
check("B1 stato dopo le righe: G1, M4, S300, F3000", (st.moto, st.mode, st.s, st.f) == (1, 4, 300.0, 3000.0))
check("B2 dopo un tratto inciso non è un punto sicuro", not st.safe())
st.feed("X25 S0")
check("B3 fine riga del riempimento (S0): punto sicuro", st.safe())
st.feed("G0 X30 Y30")
check("B4 G0 in modalità laser: punto sicuro; con la scheda in modalità mandrino ($32=0) no (S rimasta 0 qui: sì)",
      st.safe(True))
st.feed("M3 S500")
check("B5 G0 con M3 S500: sicuro in modalità laser, NON sicuro con $32=0", st.safe(True) and not st.safe(False))
st.feed("G2 X40 Y30 I5 J0")
check("B6 arco in vigore: mai un punto sicuro (la ripresa non lo saprebbe rimettere)", not st.safe(True))
st.feed("M8 ; aria")
check("B7 aria seguita (M8), commenti ignorati", st.air == "M8")

# ripresa senza accendere: tutti gli stati possibili alla pausa (modo × movimento × potenza × $32)
bad, refused, wrong_refusal = [], [], []
for mode in (3, 4, 5):
    for moto in (0, 1, 2):
        for s_ in (0.0, 300.0):
            for lm in (True, False):
                st0 = LaserState()
                for ln in (f"M{mode} S{s_:g}", f"G{moto} F3000"):
                    st0.feed(ln)
                g = Grbl(lm)
                for ln in (f"M{mode} S{s_:g}", f"G{moto} F3000"):
                    g.line(ln)
                emitted = g.out > 0
                lines = st0.restore_lines(lm)
                if lines is None:
                    refused.append((mode, moto, s_, lm))
                    if not (emitted or moto == 2):
                        wrong_refusal.append((mode, moto, s_, lm))
                    continue
                # dopo la pausa: M5 S0 e (testa spostata) ritorno in G0
                outs = [g.line(x) for x in ("M5 S0", "G53 G0 X5 Y5")] + [g.line(x) for x in lines]
                if any(outs) or g.state() != (moto, mode, s_):
                    bad.append((mode, moto, s_, lm, lines, outs, g.state()))
check("C1 ripresa: nessuna riga accende il laser a testa ferma e alla fine movimento, modo e potenza sono quelli di "
      "prima (M3/M4/M5 × G0/G1 × S0/S300 × $32 1/0)", not bad, bad)
check("C1b la ripresa si rifiuta solo dove lo stato di prima emetterebbe a testa ferma (M3 con G1 e potenza; M3/M4 "
      "con potenza senza modalità laser) o è un arco", not wrong_refusal and (3, 1, 300.0, True) in refused
      and (4, 1, 300.0, False) in refused and (4, 1, 300.0, True) not in refused, (wrong_refusal, refused))
g = Grbl(True)
for ln in ("G90", "M3 S0", "G0 X10 Y10", "G1 X20 S300 F3000"):
    g.line(ln)
check("C2 (perché serve il punto sicuro) dopo un tratto in M3 la testa ferma brucia", g.out == 300.0)
g2 = Grbl(True)
for ln in ("G90", "M3 S300", "G0 X10 Y10"):
    g2.line(ln)
check("C3 (la regola che il primo modello non aveva) M3 S300 in G0: spento; un «G1» senza assi lo accende fermo",
      g2.out == 0 and g2.line("G1") == 300.0)
vero_emits = LaserState.emits_at_rest
LaserState.emits_at_rest = lambda self, laser_mode=True: False  # guasto voluto: la ripresa non si rifiuta mai
try:
    st_bad = LaserState()
    for ln in ("M3 S300", "G1 F3000"):
        st_bad.feed(ln)
    lines_bad = st_bad.restore_lines(True)
finally:
    LaserState.emits_at_rest = vero_emits
g3 = Grbl(True)
outs3 = [g3.line(x) for x in ["M3 S300", "G1 F3000", "M5 S0", "G53 G0 X5 Y5"] + list(lines_bad or [])]
check("X1 guasto voluto (ripresa che non si rifiuta mai): rimettendo M3 S300 in G1 il laser si accende fermo — C1b "
      "lo coglie", lines_bad is not None and outs3[-1] > 0, (lines_bad, outs3))

# ---------------------------------------------------------------- D, E sul simulatore
w = MainWindow()
ctl = w.ctl
w._cool_paused = lambda info: None  # la finestra la prova sotto, a parte
ctl.cool_paused.disconnect()
seen = []
ctl.cool_paused.connect(lambda info: seen.append(dict(info)))


def spin(t):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def until(f, t=10.0):
    e = time.time() + t
    while time.time() < e and not f():
        spin(0.02)
    return f()


ctl.connect_port(SIM_PORT)
until(lambda: ctl.board_settings.get(130) is not None)
ctl.sim.speedup = 1.0
ctl.home()
ctl.sim.speedup = 20
until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 15)
ctl.sim.speedup = 1.0
spin(0.3)
sent = []
_raw = ctl._write_raw


def wr(b):
    if len(b) > 1:
        sent.append(b.decode(errors="replace").strip())
    return _raw(b)


ctl._write_raw = wr


def job(rows=24, air=True):
    out = ["G90 G21", "M3 S0"] + (["M8"] if air else [])
    for r in range(rows):
        y = 10 + r * 0.5
        out += [f"G0 X10 Y{y:g}", f"G1 X40 S400 F6000", f"X41 S0"]  # una riga incisa, poi fine riga a S0
    out += ["M5 S0", "M9"]
    return out


def run(lines, cool, wait=60.0):
    ctl.cool = cool
    seen.clear()
    sent.clear()
    ctl.sim.burn_marks.clear()
    fin = []
    ctl.job_finished.connect(lambda ok, msg: fin.append(ok))
    w._cool_setup = lambda: None  # le regolazioni le mette la prova
    ctl._cool_reset() if False else None
    w._run(lines)
    until(lambda: fin, wait)
    spin(0.3)
    return fin, list(sent), [tuple(round(v, 2) for v in m) for m in ctl.sim.burn_marks]


fin0, sent0, burn0 = run(job(), None)
check("D0 lavoro di prova senza pause: finisce, nessuna pausa", fin0 == [True] and not seen, fin0)
COOL = {"every_s": 2.0, "for_s": 1.5, "auto": True, "air_off": True, "park": False}
t0 = time.time()
fin1, sent1, burn1 = run(job(), dict(COOL), 90)
check("D1 con le pause (ogni 2 s per 1,5 s): almeno una pausa, il lavoro finisce", fin1 == [True] and len(seen) >= 1,
      (fin1, len(seen)))
check("D2 percorso inciso identico a quello senza pause (stessi punti, stesso ordine)", burn1 == burn0,
      (len(burn1), len(burn0)))
JOBSET = set(job())
first = sent1.index("M5 S0") if "M5 S0" in sent1 else -1
gm = Grbl(True)
at_pause = None
for ln in sent1[:first]:
    gm.line(ln)
at_pause = gm.out
check("D3 la pausa comincia in un punto sicuro: al momento della pausa il laser non emette", first > 0 and at_pause == 0,
      (first, at_pause, sent1[max(0, first - 3):first + 1]))
pause_lines = sent1[first:first + 4]
check("D4 la pausa manda M5 S0 e (l'aria era accesa) M9", pause_lines[:2] == ["M5 S0", "M9"], pause_lines)
gm2 = Grbl(True)
emit = []
for ln in sent1:
    o = gm2.line(ln)
    if ln in ("M5 S0", "M9", "G0") or ln.startswith(("G53", "M3 S0", "S", "G1 F")):
        emit.append((ln, o))
check("D5 righe della pausa e della ripresa: mai il laser acceso a testa ferma", all(o == 0 for _ln, o in emit),
      emit[:8])
check("D6 la pausa non conta come riga del lavoro: righe fatte = righe del lavoro",
      ctl._job_done == ctl._job_total, (ctl._job_done, ctl._job_total))
dur = time.time() - t0

# ---- E1 meno di 2 minuti alla fine: nessuna pausa
real_left = ctl.job_time_left
ctl.job_time_left = lambda: 30.0
fin2, sent2, burn2 = run(job(), dict(COOL), 90)
ctl.job_time_left = real_left
check("E1 al lavoro mancano meno di 2 minuti: la pausa non si fa", fin2 == [True] and not seen, len(seen))

# ---- E2 comando durante la pausa: la ripresa diventa manuale
notes = []
ctl.cool_note.connect(lambda t: notes.append(t))
cool = dict(COOL, for_s=0.8)
ctl.cool = cool
seen.clear()
fin3 = []
ctl.job_finished.connect(lambda ok, msg: fin3.append(ok))
w._run(job())
until(lambda: seen, 30)
until(lambda: ctl.user_paused, 5)
ctl.send_line("G91 G0 Y0.5")
ctl.send_line("G90")
spin(2.5)
check("E2 comando mandato in pausa: la pausa non riparte da sola e lo dice", ctl.user_paused and notes, (notes,))
ctl.resume_user_pause()
until(lambda: fin3, 60)
check("E3 …con Riprendi il lavoro finisce", fin3 == [True], fin3)

# ---- E4 Stop in pausa
ctl.cool = dict(COOL, for_s=30.0)
seen.clear()
fin4 = []
ctl.job_finished.connect(lambda ok, msg: fin4.append(ok))
w._run(job())
until(lambda: seen, 30)
until(lambda: ctl.user_paused, 5)
n = len(sent)
ctl.stop_job()
until(lambda: fin4, 10)
spin(0.5)
check("E4 Stop in pausa: lavoro annullato, nessuna riga del lavoro dopo", fin4 == [False] and ctl._cool is None
      and not [x for x in sent[n:] if x.startswith(("G1 X40", "G0 X10"))], sent[n:])
if ctl.last_status.get("state") == "Alarm":
    ctl.send_line("$X")
    until(lambda: ctl.last_status.get("state") == "Idle", 5)
spin(0.5)

# ---- E5 testa da parte e ritorno
ctl.cool_park = (5.0, 5.0)
fin5, sent5, burn5 = run(job(), dict(COOL, park=True), 90)
check("E5 testa da parte: va al parcheggio, torna, percorso inciso identico", fin5 == [True]
      and any(x.startswith("G53 G0 X5.000 Y5.000") for x in sent5) and burn5 == burn0, (fin5, len(burn5)))
ctl.cool_park = None

# ---- E6 finestra della pausa (conto alla rovescia)
from freelasercut.ui.raffreddamento_ui import CoolPauseBox  # noqa: E402

box = CoolPauseBox(w, {"for_s": 600.0, "auto": True, "t_end": time.monotonic() + 581.0, "t0": time.monotonic()})
check("E6 finestra: conto alla rovescia e avviso di non mettere le mani nella macchina",
      "9:4" in box.text() and "mani" in box.informativeText(), (box.text(), box.informativeText()))
box.set_note("Durante la pausa è stato mandato un comando")
check("E7 con la ripresa diventata manuale lo dice", "Riprendi" in box.text() or "ancora" in box.text(), box.text())
box.close_quietly()

# ---- guasti voluti sull'invio
vero = LaserState.safe
LaserState.safe = lambda self, lm=True: self.s > 0  # il caso peggiore: fermarsi subito dopo un tratto inciso
fin6, sent6, burn6 = run(job(), dict(COOL), 90)
LaserState.safe = vero
first6 = sent6.index("M5 S0") if "M5 S0" in sent6 else -1
gm6 = Grbl(True)
for ln in sent6[:first6]:
    gm6.line(ln)
check("X2 guasto voluto (fermarsi dopo un tratto inciso): alla pausa il laser in M3 emette fermo — D3 lo coglie",
      first6 > 0 and gm6.out > 0, (first6, gm6.out))
ctl.disconnect_port()
print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
