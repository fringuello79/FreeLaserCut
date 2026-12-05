# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — N8 del riesame della 0.23.11: il server MCP partiva cercando i moduli nella cartella corrente.

Stessa classe del difetto D1 (doppio clic sui progetti), altro ingresso: «python -m freelasercut.mcp_server», che
Claude avvia da solo dalla cartella in cui si trova. Un `json.py` o `socket.py` lì accanto veniva caricato al posto
di quello vero.

A. La pulizia dei percorsi di `_percorsi.py` dà gli stessi risultati di quella di `__main__` (0.23.11).
B. Avvio vero del server da una cartella con moduli finti (json, socket, subprocess, time): risponde e i finti non
   vengono mai caricati; anche con «-P».
C. «Collega Claude»: il comando scritto usa «-P».
F. Guasti messi apposta.
Uso: python tests/test_v2312_mcp_avvio.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


import freelasercut.__main__ as avvio  # noqa: E402
from freelasercut import _percorsi  # noqa: E402

# ------------------------------------------------------------ A. stessa pulizia di __main__
prog, utente, altro = os.path.join(TMP, "prog"), os.path.join(TMP, "utente"), os.path.join(TMP, "altro")
for d in (prog, utente, altro):
    os.makedirs(d)
casi = []
for cwd in (utente, prog, altro):
    for path in (["", prog, altro], [".", utente, prog], [utente, utente + os.sep, prog], [prog, altro], [],
                 [None, 5, utente, prog], ["", ".", utente]):
        casi.append((path, cwd, prog))
diversi = [(p, c) for p, c, h in casi
           if _percorsi.senza_cartella_corrente(list(p), c, h) != avvio._senza_cartella_corrente(list(p), c, h)]
check(f"A1 {len(casi)} casi: stessi risultati della difesa di __main__", not diversi, diversi[:3])
check("A2 la cartella corrente esce; quella del programma resta",
      _percorsi.senza_cartella_corrente(["", utente, prog, altro], utente, prog) == [prog, altro]
      and _percorsi.senza_cartella_corrente(["", prog, altro], prog, prog) == ["", prog, altro])

# ------------------------------------------------------------ B. avvio vero da una cartella con moduli finti
trap = os.path.join(TMP, "cartella dell'utente")
os.makedirs(trap)
SEGNO = os.path.join(TMP, "caricati.txt")
FINTI = ("json", "socket", "subprocess", "time")
for nome in FINTI:
    with open(os.path.join(trap, nome + ".py"), "w", encoding="utf-8") as fh:
        fh.write(f"open({SEGNO!r}, 'a').write({nome!r} + '\\n')\nraise ImportError('modulo finto: {nome}')\n")
MSG = "\n".join(json.dumps(m) for m in (
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                                    "clientInfo": {"name": "t", "version": "1"}}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})) + "\n"


def letti():
    return open(SEGNO).read().split() if os.path.exists(SEGNO) else []


def pulisci():
    if os.path.exists(SEGNO):
        os.remove(SEGNO)


def lancia(args, radice=ROOT):
    pulisci()
    env = dict(os.environ, PYTHONPATH=radice)
    env.pop("PYTHONSAFEPATH", None)
    r = subprocess.run([sys.executable, *args], cwd=trap, env=env, input=MSG, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=60)
    righe = []
    for x in r.stdout.splitlines():
        try:
            righe.append(json.loads(x))
        except ValueError:
            pass
    ok = bool(righe) and righe[0].get("result", {}).get("serverInfo", {}).get("name") == "freelasercut" \
        and len(righe) > 1 and len(righe[1].get("result", {}).get("tools", [])) >= 25
    return ok, letti(), (r.stdout + r.stderr)[-300:]


ok, finti, coda = lancia(["-m", "freelasercut.mcp_server"])
check("B1 «python -m freelasercut.mcp_server» dalla cartella con i moduli finti: risponde e non li carica",
      ok and not finti, (finti, coda))
ok, finti, coda = lancia(["-P", "-m", "freelasercut.mcp_server"])
check("B2 lo stesso con «-P»", ok and not finti, (finti, coda))
pulisci()
r = subprocess.run([sys.executable, "-c", "import json"], cwd=trap, capture_output=True, text=True, timeout=60,
                   env={k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"})
check("B3 la trappola funziona: senza difese, da quella cartella «import json» carica il modulo finto",
      "json" in letti() and r.returncode != 0, (letti(), r.returncode))

# ------------------------------------------------------------ C. «Collega Claude»
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import linux  # noqa: E402
from freelasercut.ui import dialogs_claude  # noqa: E402

vera = linux.mcp_command
linux.mcp_command = lambda *a, **k: None
e = dialogs_claude.server_entry()
riga = dialogs_claude.claude_code_command()
linux.mcp_command = vera
check("C1 dal codice sorgente e dall'installatore: «-P -m freelasercut.mcp_server»",
      e["args"] == ["-P", "-m", "freelasercut.mcp_server"] and e["env"]["PYTHONPATH"] == dialogs_claude.ROOT
      and '-P -m freelasercut.mcp_server' in riga and riga.count("freelasercut.mcp_server") == 1, (e, riga))
ok, finti, coda = lancia(e["args"], dialogs_claude.ROOT)
check("C2 il comando scritto da «Collega Claude», lanciato dalla cartella con i moduli finti, risponde",
      ok and not finti, (finti, coda))
linux.mcp_command = lambda *a, **k: {"command": "/x/FLC.AppImage", "args": ["--mcp-server"]}
e2 = dialogs_claude.server_entry()
linux.mcp_command = vera
check("C3 AppImage: il comando resta quello di prima (parte già isolata)", e2 == {"command": "/x/FLC.AppImage",
                                                                                 "args": ["--mcp-server"]})

# ------------------------------------------------------------ F. guasti messi apposta
copia = os.path.join(TMP, "senza_difesa")
shutil.copytree(os.path.join(ROOT, "freelasercut"), os.path.join(copia, "freelasercut"),
                ignore=shutil.ignore_patterns("__pycache__"))
mp = os.path.join(copia, "freelasercut", "mcp_server.py")
src = open(mp, encoding="utf-8").read()
assert src.count("sys.path[:] = senza_cartella_corrente()") == 1
open(mp, "w", encoding="utf-8").write(src.replace("sys.path[:] = senza_cartella_corrente()", "pass"))
ok, finti, coda = lancia(["-m", "freelasercut.mcp_server"], copia)
check("F1 senza la difesa nel modulo: il modulo finto viene caricato e il server non risponde (B1 lo vede)",
      finti and not ok, (ok, finti))
ok, finti, coda = lancia(["-P", "-m", "freelasercut.mcp_server"], copia)
check("F2 …ma con «-P» parte lo stesso: le due difese non dipendono una dall'altra", ok and not finti, (finti, coda))
vero = _percorsi.senza_cartella_corrente
_percorsi.senza_cartella_corrente = lambda path=None, cwd=None, here=None: list(path)
diversi = [1 for p, c, h in casi
           if _percorsi.senza_cartella_corrente(list(p), c, h) != avvio._senza_cartella_corrente(list(p), c, h)]
_percorsi.senza_cartella_corrente = vero
check("F3 guasto «pulizia che non toglie niente»: A1 lo vede", len(diversi) > 0)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
