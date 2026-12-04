# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (difetto D1 della ricerca del 3/12, segnalazione «doppio clic sul progetto: FLC non si avvia»).

Con «python -m freelasercut» Python cerca i moduli prima nella cartella corrente; con il doppio clic su un progetto la
cartella corrente è quella del progetto. Un serial.py (o numpy.py, json.py…) lì accanto veniva caricato al posto di
quello vero: FreeLaserCut non partiva, oppure eseguiva codice estraneo. Correzione: «-P» in tutti gli avvii di Windows
(installatore, Store) e, come difesa per le associazioni vecchie, la cartella corrente tolta dai percorsi in
__main__.py (salvo l'avvio dal codice sorgente, dove la cartella corrente è quella del programma).

A. la funzione che pulisce i percorsi (casi costruiti);
B. avvii veri da una cartella «trappola» (serial.py, numpy.py, random.py che lasciano un segno se caricati):
   prova di avvio, avvio vero con un progetto (resta aperto, nessun modulo finto), «-P» contro una cartella
   «freelasercut» finta;
C. installatore e Store: ogni avvio con «-P», associazione anche dei vecchi .fbrn, tolta alla disinstallazione solo se
   è nostra;
F. guasti voluti: senza la difesa la trappola scatta (B lo vede); un avvio dell'installatore senza «-P» (C lo vede).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp()
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


import freelasercut.__main__ as avvio  # noqa: E402

# ------------------------------------------------------------------ A
print("A. Pulizia dei percorsi")
f = avvio._senza_cartella_corrente
prog, utente, altro = os.path.join(TMP, "prog"), os.path.join(TMP, "utente"), os.path.join(TMP, "altro")
for d in (prog, utente, altro):
    os.makedirs(d)
link = os.path.join(TMP, "collegamento")
os.symlink(utente, link)
P = [utente, prog, "", ".", altro, link, os.path.join(utente, "."), "/usr/lib/python3"]
out = f(P, cwd=utente, here=prog)
check("A1 avvio da un'altra cartella: tolti la cartella corrente, '' e '.', anche scritta in altri modi "
      "(collegamento, «utente/.»); gli altri percorsi restano, nello stesso ordine",
      out == [prog, altro, "/usr/lib/python3"], out)
check("A2 avvio dal codice sorgente (cartella corrente = quella del programma): niente cambia",
      f(P, cwd=prog, here=prog) == P)
check("A3 l'elenco passato non viene modificato (si restituisce una copia)", P[0] == utente and len(P) == 8)
_getcwd = os.getcwd
os.getcwd = lambda: (_ for _ in ()).throw(FileNotFoundError("cartella corrente cancellata"))
try:
    same = f(P, here=prog)
finally:
    os.getcwd = _getcwd
check("A4 cartella corrente che non esiste più: nessun errore, percorsi lasciati come sono", same == P)
check("A5 percorsi strani (None, numeri) non fanno cadere l'avvio", f([None, 3, utente, prog], cwd=utente, here=prog)
      == [None, 3, prog])

# ------------------------------------------------------------------ B
print("B. Avvii veri da una cartella con file che hanno il nome di un modulo")
trap = os.path.join(TMP, "progetti utente")
os.makedirs(trap)
segno = os.path.join(TMP, "SEGNO")
for mod in ("serial", "numpy", "random", "cv2"):
    with open(os.path.join(trap, mod + ".py"), "w", encoding="utf-8") as fh:
        fh.write(f"open({segno!r}, 'a').write({mod!r} + '\\n')\nraise SystemExit('modulo estraneo: {mod}')\n")


def env_avvio(pythonpath=ROOT):
    data = tempfile.mkdtemp()
    return dict(os.environ, APPDATA=data, XDG_CONFIG_HOME=data, FLC_SETTINGS_INI=os.path.join(data, "p.ini"),
                QT_QPA_PLATFORM="offscreen", FLC_NO_FIRST_RUN="1", FLC_NO_UPDATE="1", FLC_MULTI="1",
                FLC_NO_DIALOGS="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONPATH=pythonpath)


def letti():
    return open(segno, encoding="utf-8").read().split() if os.path.exists(segno) else []


def pulisci():
    if os.path.exists(segno):
        os.remove(segno)


# la cartella è davvero una trappola: Python, da lì, carica il serial.py finto
pulisci()
r = subprocess.run([sys.executable, "-c", "import serial"], cwd=trap, capture_output=True, text=True)
check("B0 la cartella è una trappola vera: da lì «import serial» carica il file finto", "serial" in letti())
pulisci()
r = subprocess.run([sys.executable, "-m", "freelasercut", "--self-test"], cwd=trap, env=env_avvio(),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
out = r.stdout + r.stderr
check("B1 prova di avvio dalla cartella trappola (come l'associazione vecchia, senza -P): parte, nessun modulo "
      "finto caricato", "ESITO" in out and not letti() and "estraneo" not in out, (letti(), out[-300:]))
# avvio vero con un progetto, come il doppio clic
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut.core.document import Document, RectShape  # noqa: E402

doc = Document()
doc.add(RectShape(30, 20))
progetto = os.path.join(trap, "Targhetta di prova.flcut")
doc.save(progetto)
pulisci()
p = subprocess.Popen([sys.executable, "-m", "freelasercut", progetto], cwd=trap, env=env_avvio(),
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
time.sleep(25)
vivo = p.poll() is None
p.kill()
out = p.communicate()[0]
check("B2 doppio clic simulato (progetto nella cartella trappola, avvio da lì): FreeLaserCut resta aperto dopo 25 s "
      "e nessun modulo finto è stato caricato", vivo and not letti() and "estraneo" not in out,
      (vivo, letti(), out[-400:]))
# una cartella «freelasercut» finta: la difesa in __main__ non può bastare (arriva dopo), serve -P
fake = os.path.join(trap, "freelasercut")
os.makedirs(fake)
with open(os.path.join(fake, "__init__.py"), "w", encoding="utf-8") as fh:
    fh.write(f"open({segno!r}, 'a').write('freelasercut\\n')\n")
with open(os.path.join(fake, "__main__.py"), "w", encoding="utf-8") as fh:
    fh.write("print('FINTO')\n")
pulisci()
r = subprocess.run([sys.executable, "-m", "freelasercut", "--self-test"], cwd=trap, env=env_avvio(),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
senza_p = "freelasercut" in letti()
pulisci()
r = subprocess.run([sys.executable, "-P", "-m", "freelasercut", "--self-test"], cwd=trap, env=env_avvio(),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
out = r.stdout + r.stderr
check("B3 cartella «freelasercut» finta accanto al progetto: senza -P parte quella finta; con -P (gli avvii nuovi di "
      "Windows) parte FreeLaserCut vero", senza_p and not letti() and "ESITO" in out and "FINTO" not in out,
      (senza_p, letti(), out[-200:]))
shutil.rmtree(fake)

# ------------------------------------------------------------------ C
print("C. Installatore e Store")
nsi = open(os.path.join(ROOT, "build", "installer.nsi"), encoding="utf-8").read()
avvii = [ln.strip() for ln in nsi.splitlines() if "freelasercut" in ln and ("pythonw.exe" in ln or "python.exe" in ln)
         and not ln.strip().startswith(";") and "FileOpen" not in ln and "compileall" not in ln]
senza = [a for a in avvii if "-m freelasercut" in a and "-P -m freelasercut" not in a]
check(f"C1 installatore: tutti gli avvii del programma ({len(avvii)}: collegamenti, diagnostica, fine installazione, "
      "riapertura dopo l'aggiornamento, doppio clic) hanno -P", len(avvii) >= 5 and not senza, senza)
check("C2 avvio a fine installazione con -P", '!define MUI_FINISHPAGE_RUN_PARAMETERS "-P -m freelasercut"' in nsi)
check("C3 doppio clic: comando con -P e il file fra virgolette",
      '\'"$INSTDIR\\python\\pythonw.exe" -P -m freelasercut "%1"\'' in nsi)
check("C4 anche i vecchi progetti .fbrn si aprono con il doppio clic (come nella versione dello Store)",
      'WriteRegStr HKCU "Software\\Classes\\.fbrn" "" "FreeLaserCut.Progetto"' in nsi)
un = nsi[nsi.index('Section "Uninstall"'):]
check("C5 disinstallazione: .fbrn tolto solo se è ancora associato a FreeLaserCut",
      re.search(r'ReadRegStr \$0 HKCU "Software\\Classes\\\.fbrn" ""\s+StrCmp \$0 "FreeLaserCut\.Progetto" 0 \+2\s+'
                r'DeleteRegKey HKCU "Software\\Classes\\\.fbrn"', un) is not None)
man = open(os.path.join(ROOT, "build", "msix", "AppxManifest.xml"), encoding="utf-8").read()
check("C6 versione dello Store: avvio con -P", 'uap10:Parameters="-P -m freelasercut"' in man
      and man.count("-m freelasercut") == 1)

# ------------------------------------------------------------------ F
print("F. Guasti voluti")
copia = os.path.join(TMP, "senza_difesa")
shutil.copytree(os.path.join(ROOT, "freelasercut"), os.path.join(copia, "freelasercut"),
                ignore=shutil.ignore_patterns("__pycache__"))
mp = os.path.join(copia, "freelasercut", "__main__.py")
src = open(mp, encoding="utf-8").read()
assert src.count("sys.path[:] = _senza_cartella_corrente()") == 1
open(mp, "w", encoding="utf-8").write(src.replace("sys.path[:] = _senza_cartella_corrente()", "pass"))
pulisci()
r = subprocess.run([sys.executable, "-m", "freelasercut", "--self-test"], cwd=trap, env=env_avvio(copia),
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
check("F1 guasto: senza la difesa in __main__ il modulo finto viene caricato e l'avvio muore (B1 lo vede)",
      letti() and "ESITO: tutto a posto" not in r.stdout + r.stderr, letti())
rotto = nsi.replace('"-P -m freelasercut" "$INSTDIR\\app', '"-m freelasercut" "$INSTDIR\\app', 1)
avvii_r = [ln for ln in rotto.splitlines() if "-m freelasercut" in ln and "-P -m freelasercut" not in ln
           and not ln.strip().startswith(";")]
check("F2 guasto: un collegamento dell'installatore senza -P: C1 lo vede", len(avvii_r) == 1)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if ok == len(results) else 1)
