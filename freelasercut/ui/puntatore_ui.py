# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Puntatore rosso a croce montato di fianco al laser (0.25.1, richiesta di Leone e Mauro, in prova).

La croce non cade dove incide il laser. Qui si misura una volta di quanto è spostata, e poi un comando porta il laser
dove si vede la croce (o la croce in un punto del piano). Non accende mai il laser.

Il dato: `profile.pointer` = [mx, my] = (croce − laser) nei versi della MACCHINA, in mm; [] = non misurato. Nei versi
della macchina perché il puntatore è avvitato alla testa: se poi si ruota il piano sullo schermo o si cambiano gli assi
invertiti il numero resta giusto, e sul piano lo converte `scarto`.
"""
import math

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .. import head_camera as hc
from ..i18n import tr
from . import style
from .widgets import section

MASSIMO = 150.0  # mm: oltre non è un puntatore sulla testa, è una misura sbagliata
MINIMO = 0.05  # sotto è come non averlo


def valido(v):
    """[mx, my] come numeri finiti e ragionevoli, altrimenti None."""
    try:
        x, y = (float(k) for k in v)
    except (TypeError, ValueError):
        return None
    d = math.hypot(x, y)
    return (x, y) if math.isfinite(d) and MINIMO <= d <= MASSIMO else None


def scarto(profile):
    """(dx, dy) sul piano come si vede: dove cade la croce rispetto al laser. None = non misurato."""
    v = valido(getattr(profile, "pointer", None) or ())
    return None if v is None else tuple(profile.from_machine_delta(*v))


def salva(profile, dx, dy):
    """Dal piano ai versi della macchina. -> True se il valore si può usare."""
    v = valido(profile.to_machine_delta(dx, dy))
    if v is None:
        return False
    profile.pointer = [round(v[0], 3), round(v[1], 3)]
    return True


def perche_no(win, serve_scarto=True):
    """Perché adesso la testa non si può mandare (testo) o "" se si può."""
    ctl = win.ctl
    if not ctl.connected:
        return tr("Connetti la macchina per muovere la testa")
    if ctl.job_active or ctl.checking:
        return tr("C'è un lavoro in corso.")
    if win.calibrazione_in_corso():
        return tr("C'è una calibrazione in corso: aspetta che finisca, o fermala.")
    if ctl.last_status.get("state") != "Idle":
        return tr("Aspetta che la testa sia ferma e riprova.")
    if win.canvas.head_pos() is None:
        return tr("Posizione della testa sconosciuta")
    if getattr(win.profile, "homing", False) and not ctl.homed:
        return tr("Prima fai l'homing (pulsante Home): senza, FreeLaserCut non sa dove sta davvero la testa e "
                  "mandandola su un punto potrebbe portarla contro il bordo")
    if serve_scarto and scarto(win.profile) is None:
        return tr("Misura prima di quanto è spostata la croce: Laser → Configurazione della macchina → Puntatore rosso…")
    return ""


def _vai(win, x, y, detto):
    """Il laser in (x, y). Fuori dal piano non si va a metà strada: la testa resta ferma e lo si dice."""
    p = win.profile
    tx, ty = hc.clamp_to_bed(p, x, y)
    if math.hypot(tx - x, ty - y) > 0.05:
        win.statusBar().showMessage(tr("Fin lì la testa non arriva: mancano {0:.1f} mm. Resta dov'è.",
                                       math.hypot(tx - x, ty - y)), 9000)
        return None
    if not win.goto_bed(x, y):
        return None  # coperchio aperto o area da correggere: il motivo è già scritto
    win.statusBar().showMessage(detto, 6000)
    return (x, y)


def laser_sulla_croce(win):
    """Il laser va dove ora si vede la croce."""
    why = perche_no(win)
    if why:
        win.statusBar().showMessage(why, 9000)
        return None
    h, d = win.canvas.head_pos(), scarto(win.profile)
    return _vai(win, h.x() + d[0], h.y() + d[1], tr("Il laser va dove c'era la croce"))


def croce_qui(win, x, y):
    """La croce va nel punto (x, y) del piano."""
    why = perche_no(win)
    if why:
        win.statusBar().showMessage(why, 9000)
        return None
    d = scarto(win.profile)
    return _vai(win, x - d[0], y - d[1], tr("La croce rossa va nel punto scelto"))


class PuntatoreDialog(QDialog):
    """Laser → Configurazione della macchina → Puntatore rosso…"""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.segno = None  # dove era il laser sopra il segno
        self.setWindowTitle(tr("Puntatore rosso a croce"))
        self.setMinimumWidth(440)
        v = QVBoxLayout(self)

        def testo(t):
            q = QLabel(t)
            q.setWordWrap(True)
            v.addWidget(q)
            return q

        testo(tr("Se la croce rossa è montata di fianco al laser, non cade dove il laser incide. Misura una volta di "
                 "quanto è spostata: poi un comando porta il laser dove vedi la croce."))
        v.addWidget(section(tr("Misura")))
        testo(tr("1. Fai un piccolo segno con il laser su uno scarto (per esempio un puntino) e non muovere niente."))
        self.b_segno = QPushButton(style.icon("position"), tr("Il laser è sul segno"))
        self.b_segno.clicked.connect(self.prendi_segno)
        v.addWidget(self.b_segno)
        testo(tr("2. Con le frecce porta il centro della croce rossa proprio sul segno, a passi sempre più piccoli."))
        self.b_croce = QPushButton(style.icon("position"), tr("La croce è sul segno"))
        self.b_croce.clicked.connect(self.prendi_croce)
        v.addWidget(self.b_croce)
        self.esito = testo("")
        v.addWidget(section(tr("Ritocca a mano")))
        from .dialogs_materials import _dspin

        g = QGridLayout()
        self.dx, self.dy = (_dspin(-MASSIMO, MASSIMO, 0, 2, 0.1, " mm") for _ in range(2))
        for i, (t, w) in enumerate(((tr("La croce è a destra del laser di"), self.dx),
                                    (tr("La croce è più in alto del laser di"), self.dy))):
            g.addWidget(QLabel(t), i, 0)
            g.addWidget(w, i, 1)
            w.editingFinished.connect(self.a_mano)
        v.addLayout(g)
        nota = testo(tr("Lo scarto vale all'altezza di fuoco usata per misurarlo: se la croce è inclinata, con la testa più "
                        "alta o più bassa cambia un poco."))
        nota.setObjectName("muted")
        r = QHBoxLayout()
        self.b_togli = QPushButton(tr("Non ho il puntatore"))
        self.b_togli.setToolTip(tr("Toglie la misura e i comandi della croce"))
        self.b_togli.clicked.connect(self.togli)
        self.b_prova = QPushButton(tr("Porta il laser sulla croce"))
        self.b_prova.clicked.connect(lambda: laser_sulla_croce(win))
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.reject)
        for b in (self.b_segno, self.b_croce, self.b_togli, self.b_prova, chiudi):
            b.setAutoDefault(False)
        r.addWidget(self.b_togli)
        r.addStretch(1)
        r.addWidget(self.b_prova)
        r.addWidget(chiudi)
        v.addLayout(r)
        self.t = QTimer(self, interval=400, timeout=self._stato)
        self._mostra()

    def showEvent(self, e):
        self.t.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.t.stop()
        super().hideEvent(e)

    def _quale(self):
        """La macchina e il verso in cui la si guarda (il profilo si può rileggere: non basta l'oggetto)."""
        p = self.win.profile
        return (p.name, p.bed_x, p.bed_y, getattr(p, "view_rot", 0))

    def _stato(self):
        if self.di != self._quale() or self.visto != scarto(self.win.profile):
            # altra macchina o piano girato a finestra aperta: i numeri scritti qui non valgono più
            self.segno = None
            return self._mostra()
        why = perche_no(self.win, False)
        self.b_segno.setEnabled(not why)
        self.b_croce.setEnabled(not why and self.segno is not None)
        for b in (self.b_segno, self.b_croce):
            b.setToolTip(why)
        self.b_prova.setEnabled(not why and scarto(self.win.profile) is not None)

    def _mostra(self, detto=""):
        self.di, self.visto = self._quale(), scarto(self.win.profile)
        d = self.visto
        for w, val in ((self.dx, d and d[0]), (self.dy, d and d[1])):
            w.blockSignals(True)
            w.setValue(val or 0.0)
            w.blockSignals(False)
        self.esito.setText(detto or (tr("✓ Misurato: la croce è a {0:.2f} mm in orizzontale e {1:.2f} mm in verticale dal "
                                        "laser.", *d) if d else tr("Non ancora misurato.")))
        self._stato()

    def prendi_segno(self):
        if perche_no(self.win, False):
            return self._stato()
        h = self.win.canvas.head_pos()
        self.segno = (h.x(), h.y())
        self.esito.setText(tr("Segno preso. Ora porta la croce sul segno."))
        self._stato()

    def prendi_croce(self):
        if self.segno is None or self.di != self._quale() or perche_no(self.win, False):
            return self._stato()
        h = self.win.canvas.head_pos()
        # la croce ora è sul segno: croce = testa + scarto = segno
        self._salva(self.segno[0] - h.x(), self.segno[1] - h.y())

    def a_mano(self):
        if self.di != self._quale():
            return self._stato()
        d = scarto(self.win.profile) or (0.0, 0.0)
        if abs(self.dx.value() - d[0]) > 0.004 or abs(self.dy.value() - d[1]) > 0.004:
            self._salva(self.dx.value(), self.dy.value())

    def _salva(self, dx, dy):
        if not salva(self.win.profile, dx, dy):
            return self._mostra(tr("Così la croce sarebbe a {0:.1f} mm dal laser: misura da rifare.", math.hypot(dx, dy)))
        self._scrivi()
        self._mostra()

    def togli(self):
        self.win.profile.pointer = []
        self.segno = None
        self._scrivi()
        self._mostra()

    def _scrivi(self):
        try:
            self.win.profile.save()
        except OSError as ex:
            self.win.statusBar().showMessage(tr("Non riesco a salvare il profilo:\n{0}", ex), 9000)
        self.win.pointer_visible()


def apri(win):
    d = getattr(win, "_puntatore_dlg", None)
    if d is None:
        d = win._puntatore_dlg = PuntatoreDialog(win)
    d.segno = None
    d._mostra()
    d.show()
    d.raise_()
    return d
