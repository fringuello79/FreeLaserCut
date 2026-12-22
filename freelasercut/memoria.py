# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Riordino della memoria di Python solo nel filo della finestra (0.23.19, in prova).

Python riordina la memoria da solo, quando capita e nel filo che capita. Se nel riordino finisce una finestra di Qt già
chiusa e il filo è uno secondario, Qt la distrugge fuori posto e il programma si chiude di colpo (22/12). Qui il riordino
automatico è spento e lo fa un orologio nel filo della finestra: spesso quello corto, di rado e a macchina ferma quello
completo. Si spegne tutto con spegni().
"""
import gc
import time

from PySide6.QtCore import QObject, QThread, QTimer

OGNI_MS = 1000
CORTO = 2000  # oggetti nuovi: sotto, non c'è niente da fare
MEDIO = 10  # riordini corti fra due medi
COMPLETO_S = 90.0  # fra due riordini completi, a macchina ferma
COMPLETO_MAX_S = 900.0  # …e comunque entro questo tempo, anche con un lavoro in corso


class Riordino(QObject):
    def __init__(self, occupato=lambda: False, parent=None):
        super().__init__(parent)
        self._occupato = occupato
        self._t = time.monotonic()
        self.fatti = [0, 0, 0]
        self.durata_max = 0.0
        self._era_acceso = gc.isenabled()
        gc.collect()
        gc.freeze()  # ciò che c'è dall'avvio resta per tutto il programma: non si riguarda ogni volta
        gc.disable()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.passo)
        self._timer.start(OGNI_MS)

    def passo(self):
        if QThread.currentThread() is not self.thread():
            return
        n0, n1, _n2 = gc.get_count()
        ora = time.monotonic()
        da = ora - self._t
        if da >= COMPLETO_MAX_S or (da >= COMPLETO_S and not self._occupato()):
            g = 2
        elif n1 >= MEDIO:
            g = 1
        elif n0 >= CORTO:
            g = 0
        else:
            return
        gc.collect(g)
        self.fatti[g] += 1
        self.durata_max = max(self.durata_max, time.monotonic() - ora)
        if g == 2:
            self._t = time.monotonic()

    def spegni(self):
        self._timer.stop()
        gc.unfreeze()
        if self._era_acceso:
            gc.enable()


def attiva(win):
    """All'avvio, solo con le funzioni in prova sbloccate. -> Riordino o None."""
    from . import admin

    try:
        if not admin.unlocked(win.qs):
            return None
        return Riordino(lambda: bool(win.ctl.job_active), win)
    except Exception:  # noqa: BLE001 — se non si può, resta il riordino di Python
        gc.enable()
        return None
