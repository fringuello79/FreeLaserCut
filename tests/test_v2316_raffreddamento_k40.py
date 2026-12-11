# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.16 (riesame 2, punto 6): le righe che la pausa (di raffreddamento o fra i livelli) manda alla K40 passano
dal ponte (k40/ponte.py) come le altre: G0 e G1 senza assi, «S…» da sola, M3/M4/M5 a potenza zero, il ritorno in
coordinate macchina. Ognuna deve avere «ok», nessuna deve bruciare, e dopo la ripresa una riga incisa deve bruciare
come prima. Sulla K40 finta (tests/k40_scheda_finta.py)."""
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from k40_scheda_finta import SchedaFinta  # noqa: E402

from freelasercut.k40.ponte import K40Serial  # noqa: E402
from freelasercut.raffreddamento import LaserState  # noqa: E402

K = 0.02
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


b = SchedaFinta(scala=K)
p = K40Serial(b, registra=True, scala_tempo=K)
lines = []


def cmd(riga, t=10.0):
    p.write((riga + "\n").encode())
    end = time.time() + t
    while time.time() < end:
        r = p.readline()
        if r:
            s = r.decode().strip()
            lines.append(s)
            if s == "ok" or s.startswith("error") or s.startswith("ALARM"):
                return s
    return "nessuna risposta"


time.sleep(0.2)
cmd("$H", 30)
for ln in ("G90 G21", "M4 S0", "G0 X10 Y10", "G1 X30 S500 F1200", "X31 S0"):
    cmd(ln)


def quiet(t=6.0):
    """Aspetta che la scheda finta abbia finito: il ponte chiude il lavoro e i tratti bruciati smettono di crescere."""
    end, last, since = time.time() + t, -1, time.time()
    while time.time() < end:
        n = len(b.accesi)
        if n != last:
            last, since = n, time.time()
        elif time.time() - since > 1.0:
            return
        time.sleep(0.05)


quiet()
st = LaserState()
for ln in ("G90 G21", "M4 S0", "G0 X10 Y10", "G1 X30 S500 F1200", "X31 S0"):
    st.feed(ln)
check("1 punto sicuro dopo la fine della riga (S0) anche con le righe della K40", st.safe(True))
burnt0 = len(b.accesi)
pause = ["M5 S0", "G53 G0 X5.000 Y5.000"]
back = ["M5 S0", "G53 G0 X31.000 Y10.000"] + st.restore_lines(True)
answers = [(ln, cmd(ln)) for ln in pause + back]
quiet()
check("2 ogni riga della pausa e della ripresa ha «ok» dal ponte", all(a == "ok" for _ln, a in answers), answers)
check("3 nessuna di quelle righe brucia", len(b.accesi) == burnt0, b.accesi[burnt0:])
check("4 nessun pericolo segnato dalla scheda finta", not b.pericoli, b.pericoli)
cmd("X50 S500")
cmd("M5 S0")
quiet()
check("5 dopo la ripresa la riga incisa senza G (modale G1, M4) brucia come prima", len(b.accesi) > burnt0,
      (burnt0, len(b.accesi)))
p.close()
print(f"\n{sum(results)}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
