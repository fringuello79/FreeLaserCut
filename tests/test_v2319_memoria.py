# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (22/12), in prova: la memoria di Python si riordina solo nel filo della finestra.

M1 con il riordino nostro nessuna finestra chiusa viene distrutta da un filo secondario, anche se quel filo crea tanti
oggetti; M2 le finestre chiuse si liberano lo stesso; M3 la memoria non cresce; M4 niente riordino completo durante un
lavoro; M5 solo con le funzioni in prova; M6 spegni() rimette tutto; X1 guasto: con il riordino di Python il filo
secondario lo fa partire davvero (la prova vedrebbe il difetto).
Uso: python tests/test_v2319_memoria.py
"""
import gc
import os
import sys
import threading
import time
import weakref
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from freelasercut import admin, memoria  # noqa: E402

app = QApplication([])
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def spin(t):
    fine = time.time() + t
    while time.time() < fine:
        app.processEvents()
        time.sleep(0.002)


class Finestra(QDialog):
    def __init__(self):
        super().__init__()
        self.anello = self  # tenuta in vita da sé stessa: la libera solo il riordino


fili = []  # il filo di ogni riordino
gc.callbacks.append(lambda fase, _i: fili.append(threading.current_thread() is threading.main_thread()) if fase == "start" else None)


def rifiuti(n):
    for _ in range(n):
        a = []
        a.append(a)


def filo_che_lavora(n):
    t = threading.Thread(target=rifiuti, args=(n,))
    t.start()
    while t.is_alive():
        app.processEvents()
        time.sleep(0.002)


occupato = [False]
memoria.OGNI_MS = 30
r = memoria.Riordino(lambda: occupato[0])
deboli = []
for _ in range(20):
    f = Finestra()
    deboli.append(weakref.ref(f))
    del f
fili.clear()
filo_che_lavora(200000)
check("M1 il filo secondario crea 200 000 oggetti: nessun riordino parte da lì", all(fili), fili.count(False))
memoria.COMPLETO_S = 0.05
spin(0.5)
check("M2 le finestre chiuse si liberano, dal filo della finestra", not any(d() is not None for d in deboli) and fili and all(fili)
      and r.fatti[2] >= 1, (sum(d() is not None for d in deboli), r.fatti))
prima = len(gc.get_objects())
for _ in range(5):
    filo_che_lavora(50000)
    spin(0.1)
check("M3 la memoria non cresce", len(gc.get_objects()) - prima < 20000, len(gc.get_objects()) - prima)
occupato[0] = True
spin(0.1)
n = r.fatti[2]
spin(0.4)
check("M4 durante un lavoro niente riordino completo (il più lungo)", r.fatti[2] == n, (n, r.fatti[2]))
occupato[0] = False
r.spegni()
check("M6 spegni(): torna quello di Python", gc.isenabled())
fili.clear()
filo_che_lavora(200000)
check("X1 guasto: con il riordino di Python il filo secondario lo fa partire da sé (M1 se ne accorge)", fili.count(False) > 0)
vero = admin.unlocked
win = QDialog()
win.qs, win.ctl = None, SimpleNamespace(job_active=False)
admin.unlocked = lambda _qs: False
check("M5 funzioni in prova bloccate: niente cambia", memoria.attiva(win) is None and gc.isenabled())
admin.unlocked = lambda _qs: True
q = memoria.attiva(win)
check("M5b sbloccate: attivo", q is not None and not gc.isenabled())
q.spegni()
admin.unlocked = vero
print(f"\n{sum(results)}/{len(results)} prove passate", flush=True)
os._exit(0 if all(results) else 1)
