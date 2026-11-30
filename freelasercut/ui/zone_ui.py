# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Ale, 30/11/2026): zone vietate alla testa nella finestra principale.

Le zone sono nel telaio della macchina (core/zona.py): quelle del profilo valgono in ogni progetto, quelle del
progetto solo lì. Qui si portano nelle coordinate macchina per il controllo della scheda (Guardia, con l'ingombro
della testa) e sul piano come si vede per disegnarle; c'è la finestra per aggiungerle, misurarle e toglierle.
"""
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from ..core import zona
from freelasercut.i18n import tr  # noqa: E402

PROFILO, PROGETTO = "profilo", "progetto"
ACCESA_S = 4.0  # la zona che ha fermato qualcosa resta accesa per tanto


# ------------------------------------------------------------------------------------------------ dati
def zone_attive(win):
    """[(zona nel telaio, "profilo" | "progetto")], prima quelle della macchina."""
    prof = zona.pulisci(getattr(win.profile, "zones", None) or [])
    proj = zona.pulisci(getattr(win.editor.doc, "zones", None) or [])
    return [(z, PROFILO) for z in prof] + [(z, PROGETTO) for z in proj]


def _nome(z, k):
    return z.get("nome") or str(k + 1)


def _chiave(win):
    p = win.profile
    return (tuple((d, tuple(sorted(z.items()))) for z, d in zone_attive(win)), tuple(zona.pulisci_ingombro(p.head_box)),
            p.rot(), p.bed_x, p.bed_y, bool(p.invert_x), bool(p.invert_y), p.negative_space)


def _telaio_a_macchina(p, x, y):
    return p.to_machine(*p.frame_to_plane(x, y))


def guardia(win):
    """La Guardia per il controllo della scheda (coordinate macchina), o None senza zone. Rifatta solo quando
    cambiano le zone, la testa o la macchina."""
    key = _chiave(win)
    cache = getattr(win, "_zg_cache", None)
    if cache is not None and cache[0] == key:
        return cache[1]
    p = win.profile
    zs = zone_attive(win)
    g = None
    if zs:
        polys, nomi = [], []
        for k, (z, _d) in enumerate(zs):
            polys.append([_telaio_a_macchina(p, x, y) for x, y in zona.vietata_nel_telaio(z, p.head_box)])
            nomi.append(_nome(z, k))
        tx, ty = p.travel()
        cs = [_telaio_a_macchina(p, x, y) for x in (0.0, tx) for y in (0.0, ty)]
        limiti = (min(c[0] for c in cs), min(c[1] for c in cs), max(c[0] for c in cs), max(c[1] for c in cs))
        g = zona.Guardia(polys, limiti, nomi)
    win._zg_cache = (key, g)
    return g


def disegno(win):
    """Le zone sul piano come si vede, per il disegno del piano."""
    p = win.profile
    hot = getattr(win, "_zone_hot", None)
    sel = getattr(win, "_zone_sel", None)
    out = []
    for k, (z, _d) in enumerate(zone_attive(win)):
        acceso = (hot is not None and hot[0] == k and time.monotonic() < hot[1]) or sel == k
        out.append({"poly": [p.frame_to_plane(x, y) for x, y in zona.poligono(z)],
                    "allargata": [p.frame_to_plane(x, y) for x, y in zona.vietata_nel_telaio(z, p.head_box)],
                    "nome": _nome(z, k), "acceso": acceso})
    return out


def salva(win, zs):
    """Rimette le zone [(zona, dove)] nel profilo (salvato) e nel progetto (da salvare)."""
    prof = zona.pulisci([z for z, d in zs if d == PROFILO])
    proj = zona.pulisci([z for z, d in zs if d == PROGETTO])
    if prof != zona.pulisci(getattr(win.profile, "zones", None) or []):
        win.profile.zones = prof
        try:
            win.profile.save()
        except OSError:
            pass
    if proj != zona.pulisci(getattr(win.editor.doc, "zones", None) or []):
        win.editor.doc.zones = proj
        win.editor.dirty = True
    win._zg_cache = None
    win.canvas.viewport().update()


def accendi(win, rif):
    """Una zona ha fermato un movimento o un lavoro: si accende sul piano per qualche secondo."""
    k = (rif or {}).get("zona")
    if k is None:
        return
    win._zone_hot = (k, time.monotonic() + ACCESA_S)
    win.canvas.viewport().update()
    QTimer.singleShot(int(ACCESA_S * 1000) + 100, win.canvas.viewport().update)


def disegnata(win, r, forma):
    """Lo strumento «Zona vietata» ha disegnato un riquadro sul piano: nuova zona della macchina."""
    p = win.profile
    if forma == zona.CERCHIO:
        c = r.center()
        z = {"forma": zona.CERCHIO, "x": c.x(), "y": c.y(), "w": max(r.width(), r.height()), "h": 0.0}
    else:
        z = {"forma": zona.RETT, "x": r.left(), "y": r.top(), "w": r.width(), "h": r.height()}
    z["h"] = z["h"] or z["w"]
    z = zona.converti(z, p.plane_to_frame)
    zs = zone_attive(win)
    if len(zs) >= zona.MAX_ZONE:
        win.statusBar().showMessage(tr("Al massimo {0} zone vietate", zona.MAX_ZONE), 5000)
        return
    zs.append((z, PROFILO))
    salva(win, zs)
    apri(win, len(zone_attive(win)) - 1 if zona.pulisci([z]) else None)


def attach(win):
    """Collega le zone alla scheda e al piano."""
    ctl, cv = win.ctl, win.canvas
    ctl.zone_source = lambda: guardia(win)
    ctl.zone_need_home = lambda: bool(getattr(win.profile, "homing", True))
    ctl.zone_refused.connect(lambda rif: accendi(win, rif))
    cv.zone_provider = lambda: disegno(win)
    cv.zone_drawn.connect(lambda r, f: disegnata(win, r, f))


def apri(win, select=None):
    dlg = getattr(win, "_zone_dlg", None)
    if dlg is None:
        dlg = ZoneDialog(win)
        win._zone_dlg = dlg
    dlg.ricarica(select)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    return dlg


# ------------------------------------------------------------------------------------------------ finestra
def _spin(lo, hi, val=0.0, suffix=" mm", dec=1):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSuffix(suffix)
    s.setValue(val)
    s.setKeyboardTracking(False)
    return s


class ZoneDialog(QDialog):
    """Zone vietate alla testa: elenco a sinistra, misure della zona scelta a destra, ingombro della testa sotto."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(tr("Zone vietate alla testa"))
        self.setModal(False)
        self._zs = []
        self._busy = False
        lay = QVBoxLayout(self)
        intro = QLabel(tr("La testa non passa dentro queste zone (per esempio un perno alto che tiene il pezzo). A "
                          "laser spento ci gira intorno; se un tratto a laser acceso ci entra, il lavoro non parte. "
                          "Valgono per frecce, «Vai a», Contorno, lavori, ripresa e file G-code."))
        intro.setWordWrap(True)
        lay.addWidget(intro)

        row = QHBoxLayout()
        lay.addLayout(row, 1)
        left = QVBoxLayout()
        row.addLayout(left, 1)
        self.lista = QListWidget()
        self.lista.currentRowChanged.connect(self._scelta)
        left.addWidget(self.lista, 1)
        g = QGridLayout()
        self.b_rett = QPushButton(tr("Disegna un rettangolo"))
        self.b_rett.setToolTip(tr("Trascina sul piano: la zona prende quel rettangolo"))
        self.b_rett.clicked.connect(lambda: self._disegna(zona.RETT))
        self.b_cerchio = QPushButton(tr("Disegna un cerchio"))
        self.b_cerchio.setToolTip(tr("Trascina sul piano: la zona è il cerchio dentro il riquadro"))
        self.b_cerchio.clicked.connect(lambda: self._disegna(zona.CERCHIO))
        self.b_testa = QPushButton(tr("Cerchio dov'è la testa"))
        self.b_testa.setToolTip(tr("Porta il puntino del laser sopra il perno con le frecce, poi premi qui: una zona "
                                   "rotonda di 20 mm centrata lì (poi la misuri)"))
        self.b_testa.clicked.connect(self._qui)
        self.b_togli = QPushButton(tr("Togli"))
        self.b_togli.clicked.connect(self._togli)
        g.addWidget(self.b_rett, 0, 0)
        g.addWidget(self.b_cerchio, 0, 1)
        g.addWidget(self.b_testa, 1, 0)
        g.addWidget(self.b_togli, 1, 1)
        left.addLayout(g)

        self.box = QGroupBox(tr("Zona scelta"))
        row.addWidget(self.box, 1)
        f = QFormLayout(self.box)
        self.e_nome = QLineEdit()
        self.e_nome.setMaxLength(60)
        self.e_nome.setPlaceholderText(tr("per esempio: perno"))
        self.e_nome.editingFinished.connect(self._modifica)
        self.c_forma = QComboBox()
        self.c_forma.addItem(tr("Rettangolo"), zona.RETT)
        self.c_forma.addItem(tr("Cerchio"), zona.CERCHIO)
        self.c_forma.currentIndexChanged.connect(self._modifica)
        self.s_x, self.s_y = _spin(-5000, 5000), _spin(-5000, 5000)
        self.s_w, self.s_h = _spin(zona.MIN_MM, 5000, 20.0), _spin(zona.MIN_MM, 5000, 20.0)
        for s in (self.s_x, self.s_y, self.s_w, self.s_h):
            s.valueChanged.connect(self._modifica)
        self.c_dove = QComboBox()
        self.c_dove.addItem(tr("Questa macchina (in ogni progetto)"), PROFILO)
        self.c_dove.addItem(tr("Solo questo progetto"), PROGETTO)
        self.c_dove.currentIndexChanged.connect(self._modifica)
        self.l_x, self.l_y = QLabel(), QLabel()
        self.l_w, self.l_h = QLabel(tr("Larghezza")), QLabel(tr("Altezza"))
        f.addRow(tr("Nome"), self.e_nome)
        f.addRow(tr("Forma"), self.c_forma)
        f.addRow(self.l_x, self.s_x)
        f.addRow(self.l_y, self.s_y)
        f.addRow(self.l_w, self.s_w)
        f.addRow(self.l_h, self.s_h)
        f.addRow(tr("Vale per"), self.c_dove)

        tb = QGroupBox(tr("Ingombro della testa"))
        lay.addWidget(tb)
        tl = QGridLayout(tb)
        hint = QLabel(tr("Quanto sporge la testa dal punto del laser, misurato una volta: la zona si allarga di "
                         "tanto (bordo chiaro sul piano). Zero = conta solo il punto del laser."))
        hint.setWordWrap(True)
        tl.addWidget(hint, 0, 0, 1, 4)
        self.s_ing = []
        for k, lab in enumerate((tr("A sinistra"), tr("A destra"), tr("Davanti"), tr("Dietro"))):
            s = _spin(0, zona.MAX_INGOMBRO)
            s.valueChanged.connect(self._ingombro)
            self.s_ing.append(s)
            tl.addWidget(QLabel(lab), 1 + k // 2, (k % 2) * 2)
            tl.addWidget(s, 1 + k // 2, (k % 2) * 2 + 1)

        note = QLabel(tr("L'homing va dritto verso l'angolo: non si può deviare. Con una zona vietata i lavori e "
                         "«Vai a» partono solo dopo l'homing (le frecce sì)."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #868E96;")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close)
        lay.addWidget(bb)
        self.resize(640, 520)

    # ---- dati
    def ricarica(self, select=None):
        self._busy = True
        self._zs = zone_attive(self.win)
        old = self.lista.currentRow()
        self.lista.clear()
        for k, (z, d) in enumerate(self._zs):
            self.lista.addItem(QListWidgetItem(self._testo(k, z, d)))
        for s, v in zip(self.s_ing, zona.pulisci_ingombro(self.win.profile.head_box)):
            s.setValue(v)
        self._busy = False
        row = select if select is not None else old
        if self._zs:
            self.lista.setCurrentRow(max(0, min(len(self._zs) - 1, row if row is not None and row >= 0 else 0)))
        self._scelta(self.lista.currentRow())

    def _testo(self, k, z, d):
        if z["forma"] == zona.CERCHIO:
            mis = tr("cerchio Ø {0:g} mm", z["w"])
        else:
            mis = tr("rettangolo {0:g} × {1:g} mm", z["w"], z["h"])
        dove = tr("macchina") if d == PROFILO else tr("progetto")
        return f"⛔ {_nome(z, k)} · {mis} · {dove}"

    def _piano(self, z):
        return zona.converti(z, self.win.profile.frame_to_plane)

    def _scelta(self, row):
        ok = 0 <= row < len(self._zs)
        self.box.setEnabled(ok)
        self.b_togli.setEnabled(ok)
        self.win._zone_sel = row if ok else None
        self.win.canvas.viewport().update()
        if not ok:
            return
        z, d = self._zs[row]
        zp = self._piano(z)
        self._busy = True
        self.e_nome.setText(z.get("nome", ""))
        self.c_forma.setCurrentIndex(0 if z["forma"] == zona.RETT else 1)
        self.c_dove.setCurrentIndex(0 if d == PROFILO else 1)
        self.s_x.setValue(zp["x"])
        self.s_y.setValue(zp["y"])
        self.s_w.setValue(zp["w"])
        self.s_h.setValue(zp["h"])
        self._etichette()
        self._busy = False

    def _etichette(self):
        cerchio = self.c_forma.currentData() == zona.CERCHIO
        self.l_x.setText(tr("Centro X") if cerchio else tr("Angolo in basso a sinistra X"))
        self.l_y.setText(tr("Centro Y") if cerchio else tr("Angolo in basso a sinistra Y"))
        self.l_w.setText(tr("Diametro") if cerchio else tr("Larghezza"))
        self.l_h.setVisible(not cerchio)
        self.s_h.setVisible(not cerchio)

    def _modifica(self, *_):
        if self._busy:
            return
        row = self.lista.currentRow()
        if not 0 <= row < len(self._zs):
            return
        old, _d = self._zs[row]
        forma = self.c_forma.currentData()
        zp = {"forma": forma, "x": self.s_x.value(), "y": self.s_y.value(), "w": self.s_w.value(),
              "h": self.s_h.value() if forma == zona.RETT else self.s_w.value(), "nome": self.e_nome.text().strip()}
        if forma != old["forma"]:  # cambia la forma: resta nello stesso posto (centro ↔ angolo)
            op = self._piano(old)
            cx, cy = (op["x"], op["y"]) if old["forma"] == zona.CERCHIO else (op["x"] + op["w"] / 2,
                                                                              op["y"] + op["h"] / 2)
            if forma == zona.CERCHIO:
                zp["x"], zp["y"] = cx, cy
            else:
                zp["x"], zp["y"] = cx - zp["w"] / 2, cy - zp["h"] / 2
        z = zona.converti(zp, self.win.profile.plane_to_frame)
        z["nome"] = zp["nome"]
        self._zs[row] = (z, self.c_dove.currentData())
        salva(self.win, self._zs)
        self.ricarica(self._riga_dopo(z))

    def _riga_dopo(self, z):
        """Dopo un salvataggio le zone si rimettono in ordine (prima la macchina): la riga della zona appena toccata."""
        nuove = zone_attive(self.win)
        for k, (q, _d) in enumerate(nuove):
            if all(abs(q[c] - z[c]) < 0.002 for c in ("x", "y", "w", "h")) and q["forma"] == z["forma"]:
                return k
        return None

    def _ingombro(self, *_):
        if self._busy:
            return
        self.win.profile.head_box = list(zona.pulisci_ingombro([s.value() for s in self.s_ing]))
        try:
            self.win.profile.save()
        except OSError:
            pass
        self.win._zg_cache = None
        self.win.canvas.viewport().update()

    # ---- pulsanti
    def _disegna(self, forma):
        cv = self.win.canvas
        cv.tool_options["zone_shape"] = forma
        cv.set_tool("zone")
        cv.setFocus()
        self.win.statusBar().showMessage(tr("Trascina sul piano il riquadro della zona vietata (Esc per lasciar "
                                            "perdere)"), 8000)

    def _qui(self):
        head = self.win.canvas.head_pos()
        if head is None:
            self.win.statusBar().showMessage(tr("Non so dov'è la testa: collega la macchina"), 5000)
            return
        if len(self._zs) >= zona.MAX_ZONE:
            return
        zp = {"forma": zona.CERCHIO, "x": head[0], "y": head[1], "w": 20.0, "h": 20.0}
        z = zona.converti(zp, self.win.profile.plane_to_frame)
        self._zs.append((z, PROFILO))
        salva(self.win, self._zs)
        self.ricarica(self._riga_dopo(z))

    def _togli(self):
        row = self.lista.currentRow()
        if not 0 <= row < len(self._zs):
            return
        del self._zs[row]
        salva(self.win, self._zs)
        self.ricarica(max(0, row - 1))

    def closeEvent(self, e):
        self.win._zone_sel = None
        self.win.canvas.viewport().update()
        super().closeEvent(e)

    def hideEvent(self, e):
        self.win._zone_sel = None
        self.win.canvas.viewport().update()
        super().hideEvent(e)
