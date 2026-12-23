# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Mappa del codice (ARCHITETTURA.md) e strumento d'impatto (tools/impatto.py).

1. La mappa cita ogni modulo di freelasercut/ e nessun file che non esiste più: un modulo nuovo va segnato nella sua
   area, uno spostato o tolto va corretto.
2. Lo strumento d'impatto trova davvero chi usa un modulo (casi noti) e le prove che lo controllano.
3. Guasto messo apposta: una mappa con un file inventato e senza un modulo vero deve essere segnalata.
Uso: python tests/test_mappa.py
"""
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import impatto  # noqa: E402

R = []


def check(name, ok, info=""):
    R.append(ok)
    print(("  OK  " if ok else "  KO  ") + name, info)


def run(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*a)
    return rc, buf.getvalue()


rc, out = run(impatto.mappa)
check("ARCHITETTURA.md cita ogni modulo e solo file che esistono", rc == 0, out.strip().splitlines()[0] if rc else "")
if rc:
    print(out)

mods, users, test_uses = impatto._graph()
check("core.zona è usata da core.document e da grbl",
      {"freelasercut.core.document", "freelasercut.grbl"} <= users.get("freelasercut.core.zona", set()))
check("core.gcode è usata dalla finestra principale", "freelasercut.ui.main_window" in users.get("freelasercut.core.gcode", set()))
check("i18n è fra i moduli più usati", len(users.get("freelasercut.i18n", ())) > 50)
check("le prove di test_gcode.py usano core.gcode",
      any(t.name == "test_gcode.py" and "freelasercut.core.gcode" in u for t, u in test_uses.items()))
rc, out = run(impatto.impatto, ["core/zona"])
check("impatto core/zona elenca test_v239_zona.py", rc == 0 and "tests/test_v239_zona.py" in out)
rc, out = run(impatto.impatto, ["modulo_che_non_esiste"])
check("un modulo che non esiste dà errore", rc == 1)

# guasto messo apposta: mappa senza camera.py e con un file inventato
real = (impatto.ROOT / "ARCHITETTURA.md").read_text(encoding="utf-8")
fake = real.replace("`camera.py`, ", "") + "\n`core/inventato.py`\n"
rc, out = run(impatto.mappa, fake)
check("guasto: file inventato segnalato", rc == 1 and "non esiste: core/inventato.py" in out)
check("guasto: modulo tolto dalla mappa segnalato", "manca nella mappa: camera.py" in out)

print(f"\n{sum(R)}/{len(R)} controlli superati")
sys.exit(0 if all(R) else 1)
