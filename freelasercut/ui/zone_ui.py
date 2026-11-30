# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Ale, 30/11/2026): zone vietate alla testa nella finestra principale.

Le zone sono nel telaio della macchina (core/zona.py): quelle del profilo valgono in ogni progetto, quelle del
progetto solo lì. Qui si portano nelle coordinate macchina per il controllo della scheda (Guardia, con l'ingombro
della testa) e sul piano come si vede per disegnarle; c'è la finestra per aggiungerle, misurarle e toglierle.
"""
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QMessageBox, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from ..core import zona
from freelasercut.i18n import tr  # noqa: E402

PROFILO, PROGETTO = "profilo", "progetto"
ACCESA_S = 4.0  # la zona che ha fermato qualcosa resta accesa per tanto
PROVA_MM = 1.0  # primo passo della prova dell'alzata: un millimetro, per vedere da che parte va la Z
Z_TOL = 0.05


# ------------------------------------------------------------------------------------------------ dati
def zone_attive(win):
    """[(zona nel telaio, "profilo" | "progetto")], prima quelle della macchina."""
    prof = zona.pulisci(getattr(win.profile, "zones", None) or [])
    proj = zona.pulisci(getattr(win.editor.doc, "zones", None) or [])
    return [(z, PROFILO) for z in prof] + [(z, PROGETTO) for z in proj]


def _nome(z, k):
    return z.get("nome") or str(k + 1)


def segno_su(p):
    """+1 se su questa macchina la Z positiva alza la testa (verso il materiale = Z−, il caso normale), -1 al
    contrario. È lo stesso verso che usa l'autofocus («Asse Z e autofocus…»)."""
    return 1 if getattr(p, "af_toward_minus", True) else -1


def alzata(win):
    """Di quanti mm la testa può alzarsi per passare sopra una zona, con il segno della Z che sale; 0 = non può.
    Può solo se: la macchina ha la Z motorizzata (e non è una K40), l'alzata è accesa, la persona ha fatto la prova
    dell'alzata per almeno tanti mm e da allora il verso della Z nel profilo non è cambiato."""
    p = win.profile
    n = zona.pulisci_alzata(getattr(p, "zone_lift", 0.0))
    if not n or getattr(p, "z_motor", False) is not True or getattr(p, "k40_board", ""):
        return 0.0
    sign = segno_su(p)
    try:
        provata, verso = float(p.zone_lift_tested), int(p.zone_lift_sign)
    except (TypeError, ValueError):
        return 0.0
    if verso != sign or provata + 1e-6 < n:
        return 0.0
    return sign * n


def _chiave(win):
    p = win.profile
    return (tuple((d, tuple(sorted(z.items()))) for z, d in zone_attive(win)), tuple(zona.pulisci_ingombro(p.head_box)),
            p.rot(), p.bed_x, p.bed_y, bool(p.invert_x), bool(p.invert_y), p.negative_space, alzata(win))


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
        polys, nomi, sopra = [], [], []
        for k, (z, _d) in enumerate(zs):
            polys.append([_telaio_a_macchina(p, x, y) for x, y in zona.vietata_nel_telaio(z, p.head_box)])
            nomi.append(_nome(z, k))
            sopra.append(z.get("sopra") is True)
        tx, ty = p.travel()
        cs = [_telaio_a_macchina(p, x, y) for x in (0.0, tx) for y in (0.0, ty)]
        limiti = (min(c[0] for c in cs), min(c[1] for c in cs), max(c[0] for c in cs), max(c[1] for c in cs))
        g = zona.Guardia(polys, limiti, nomi, sopra=sopra, alzata=alzata(win))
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
                    "nome": _nome(z, k) + (" ⇧" if z.get("sopra") is True and alzata(win) else ""),
                    "acceso": acceso})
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
    """Una zona ha fermato un movimento o un lavoro: si accende sul piano per qualche secondo. Un lavoro che non
    parte lo dice anche con un avviso che resta (la barra di stato da sola passa inosservata)."""
    rif = rif or {}
    if rif.get("lavoro"):
        if "z" in rif:
            z_rimasta(win, rif["z"] or None)
        else:
            win.show_banner("⛔  " + rif.get("msg", ""), "warn")
    k = rif.get("zona")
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


class _Ponte(QObject):
    """Riceve i segnali di scheda e piano per la finestra. È figlio della finestra: chiusa la finestra, Qt stacca da
    solo i collegamenti (con una lambda resterebbero attaccati: regola di test_v212_lucciola)."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def rifiutata(self, rif):
        accendi(self.win, rif)

    def disegnata(self, r, f):
        disegnata(self.win, r, f)

    def z_rimasta(self, dz):
        z_rimasta(self.win, dz)

    def z_ok(self):
        z_a_posto(self.win)


def attach(win):
    """Collega le zone alla scheda e al piano."""
    ctl, cv = win.ctl, win.canvas
    ctl.zone_source = lambda: guardia(win)
    ctl.zone_need_home = lambda: bool(getattr(win.profile, "homing", True))
    cv.zone_provider = lambda: disegno(win)
    ponte = win._zone_ponte = _Ponte(win)
    ctl.zone_refused.connect(ponte.rifiutata)
    cv.zone_drawn.connect(ponte.disegnata)
    ctl.zone_z_left.connect(ponte.z_rimasta)
    ctl.zone_z_ok.connect(ponte.z_ok)


def testo_z(dz):
    if not dz:
        return tr("Il lavoro si è interrotto mentre la testa poteva essere alzata per passare sopra una zona vietata, "
                  "e la scheda ha perso il conto: controlla l'altezza della testa (il fuoco) prima di ripartire.")
    return tr("Il lavoro si è interrotto con la testa alzata: la Z è rimasta spostata di {0:+.1f} mm rispetto a "
              "prima del lavoro. Riportala dov'era prima di ripartire.", dz)


def z_rimasta(win, dz):
    """Un lavoro che alzava la testa si è interrotto e la Z non è dov'era: avviso con i due pulsanti."""
    buttons = [(tr("La Z è a posto"), win.ctl.zone_z_clear)]
    if dz:
        buttons.insert(0, (tr("Riporta la Z dov'era"), lambda: riporta_z(win)))
    win._zone_z_banner = testo_z(dz)
    win.show_banner(win._zone_z_banner, "warn", buttons)
    dlg = getattr(win, "_zone_dlg", None)
    if dlg is not None:
        dlg.aggiorna_z()


def z_a_posto(win):
    if win.banner_text.text() == getattr(win, "_zone_z_banner", None):
        win.banner.hide()
    win._zone_z_banner = None
    dlg = getattr(win, "_zone_dlg", None)
    if dlg is not None:
        dlg.aggiorna_z()


def riporta_z(win):
    ctl = win.ctl
    if ctl.last_status.get("state") == "Alarm":
        win.statusBar().showMessage(tr("La macchina è in allarme: sbloccala, poi riporta la Z"), 6000)
        return False
    if not ctl.zone_z_restore(velocita_z(win)):
        win.statusBar().showMessage(tr("La Z si riporta a macchina collegata e ferma"), 6000)
        return False
    return True


def velocita_z(win):
    """mm/min per muovere la Z nella prova: la velocità massima della Z della scheda ($112), quella che userà il
    lavoro (G0); se la scheda non la dice, 300."""
    try:
        v = float(win.ctl.board_settings.get(112, 0))
    except (TypeError, ValueError):
        v = 0.0
    return v if v > 0 else 300.0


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
        self.c_sopra = QCheckBox(tr("La testa può passarci sopra alzandosi"))
        self.c_sopra.setToolTip(tr("Solo se l'ostacolo è più basso dell'alzata scritta sotto: a laser spento la testa "
                                   "si alza, passa sopra e si riabbassa, invece di girare intorno"))
        self.c_sopra.toggled.connect(self._modifica)
        f.addRow(self.c_sopra)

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

        ab = QGroupBox(tr("Passare sopra con la testa alzata (asse Z)"))
        lay.addWidget(ab)
        al = QGridLayout(ab)
        self.l_alza = QLabel()
        self.l_alza.setWordWrap(True)
        al.addWidget(self.l_alza, 0, 0, 1, 3)
        al.addWidget(QLabel(tr("Alza la testa di")), 1, 0)
        self.s_alza = _spin(0, zona.MAX_ALZATA, 0.0)
        self.s_alza.setSpecialValueText(tr("mai (gira sempre intorno)"))
        self.s_alza.valueChanged.connect(self._alzata)
        al.addWidget(self.s_alza, 1, 1)
        self.b_prova = QPushButton(tr("Prova l'alzata…"))
        self.b_prova.setToolTip(tr("La testa sale prima di 1 mm e poi di tutta l'alzata, e ogni volta ti chiedo che "
                                   "cosa hai visto: senza questa prova la testa non si alza mai da sola"))
        self.b_prova.clicked.connect(self.prova_alzata)
        al.addWidget(self.b_prova, 1, 2)
        self.l_z = QLabel()
        self.l_z.setWordWrap(True)
        self.l_z.setStyleSheet("color: #E8590C; font-weight: 600;")
        al.addWidget(self.l_z, 2, 0, 1, 3)
        self.b_z_riporta = QPushButton(tr("Riporta la Z dov'era"))
        self.b_z_riporta.clicked.connect(lambda: riporta_z(self.win))
        self.b_z_ok = QPushButton(tr("La Z è a posto"))
        self.b_z_ok.clicked.connect(lambda: self.win.ctl.zone_z_clear())
        al.addWidget(self.b_z_riporta, 3, 1)
        al.addWidget(self.b_z_ok, 3, 2)
        self._prova = None  # prova dell'alzata in corso
        self.chiedi = self._chiedi  # le prove automatiche mettono qui le risposte

        note = QLabel(tr("L'homing va dritto verso l'angolo: non si può deviare. Con una zona vietata i lavori e "
                         "«Vai a» partono solo dopo l'homing (le frecce sì)."))
        note.setWordWrap(True)
        note.setStyleSheet("color: #868E96;")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close)
        lay.addWidget(bb)
        self.resize(660, 700)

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
        self.s_alza.setValue(zona.pulisci_alzata(getattr(self.win.profile, "zone_lift", 0.0)))
        self._busy = False
        self.aggiorna_alzata()
        self.aggiorna_z()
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
        su = " · " + tr("si passa sopra") if z.get("sopra") is True else ""
        return f"⛔ {_nome(z, k)} · {mis} · {dove}{su}"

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
        self.c_sopra.setChecked(z.get("sopra") is True)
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
        z["sopra"] = self.c_sopra.isChecked()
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

    # ---- alzata con la Z
    def _z_possibile(self):
        """None se la macchina può alzare la testa, altrimenti perché no."""
        p = self.win.profile
        if getattr(p, "k40_board", ""):
            return tr("Questa macchina non ha l'asse Z motorizzato: la testa gira sempre intorno alle zone.")
        if getattr(p, "z_motor", False) is not True:
            return tr("Nel profilo questa macchina non ha l'asse Z motorizzato: la testa gira sempre intorno alle "
                      "zone. Se ce l'ha, dillo in Laser → «Asse Z e autofocus…».")
        return None

    def aggiorna_alzata(self):
        p = self.win.profile
        no = self._z_possibile()
        on = no is None and self._prova is None
        self.s_alza.setEnabled(on)
        self.b_prova.setEnabled(on and self.s_alza.value() >= zona.MIN_ALZATA)
        self.c_sopra.setEnabled(no is None)
        if no is not None:
            self.l_alza.setText(no)
            return
        n = zona.pulisci_alzata(getattr(p, "zone_lift", 0.0))
        if not n:
            self.l_alza.setText(tr("Spenta: la testa gira sempre intorno alle zone. Per farla passare sopra le zone "
                                   "basse scrivi di quanto alzarla, fai la prova e spunta «La testa può passarci "
                                   "sopra alzandosi» sulle zone giuste."))
        elif alzata(self.win):
            self.l_alza.setText(tr("Accesa e provata: sulle zone con la spunta la testa si alza di {0:g} mm, passa "
                                   "sopra a laser spento e si riabbassa. Deve esserci sempre spazio sopra la testa: "
                                   "con un materiale più spesso rifai la prova.", n))
        elif int(getattr(p, "zone_lift_sign", 0) or 0) not in (0, segno_su(p)):
            self.l_alza.setText(tr("Il verso della Z nel profilo è cambiato dopo la prova: rifai «Prova l'alzata…». "
                                   "Fino ad allora la testa gira intorno."))
        else:
            self.l_alza.setText(tr("Non ancora provata per {0:g} mm: fai «Prova l'alzata…». Fino ad allora la testa "
                                   "gira intorno.", n))

    def aggiorna_z(self):
        dz = self.win.ctl.zone_z_pending
        on = dz is not None
        self.l_z.setVisible(on)
        self.b_z_ok.setVisible(on)
        self.b_z_riporta.setVisible(bool(dz))
        if on:
            self.l_z.setText(testo_z(dz))

    def _alzata(self, *_):
        if self._busy:
            return
        p = self.win.profile
        p.zone_lift = zona.pulisci_alzata(self.s_alza.value())
        try:
            p.save()
        except OSError:
            pass
        self.win._zg_cache = None
        self.aggiorna_alzata()
        self.win.canvas.viewport().update()

    def _chiedi(self, titolo, testo, bottoni):
        """-> indice del pulsante premuto (l'ultimo se la finestra viene chiusa: è sempre la risposta prudente)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(titolo)
        box.setText(testo)
        bs = [box.addButton(b, QMessageBox.AcceptRole if k == 0 else QMessageBox.RejectRole)
              for k, b in enumerate(bottoni)]
        box.setEscapeButton(bs[-1])
        box.exec()
        got = box.clickedButton()
        return bs.index(got) if got in bs else len(bs) - 1

    def _dico(self, msg):
        self.win.statusBar().showMessage(msg, 10000)
        self.detto = msg
        if self.chiedi == self._chiedi:  # nelle prove automatiche niente finestre
            QMessageBox.information(self, tr("Prova dell'alzata"), msg)

    def _z_ora(self):
        mp = self.win.ctl.last_status.get("MPos")
        return float(mp[2]) if mp and len(mp) >= 3 else None

    def prova_alzata(self):
        """La prova dell'alzata, in due passi: 1 mm (da che parte va la Z?), poi tutta l'alzata (c'è spazio?). Solo
        se la persona risponde che la testa è salita, e che in cima non ha toccato, l'alzata vale. In ogni caso la
        testa torna dov'era."""
        win, ctl, p = self.win, self.win.ctl, self.win.profile
        n = zona.pulisci_alzata(self.s_alza.value())
        t = tr("Prova dell'alzata")
        self.detto = ""
        why = self._z_possibile()
        if why is None and not n:
            why = tr("Scrivi prima di quanti mm alzare la testa.")
        if why is None and not ctl.connected:
            why = tr("Collega prima il laser.")
        if why is None and (ctl.job_active or ctl.checking or ctl.last_status.get("state") != "Idle"):
            why = tr("La macchina deve essere ferma e pronta (non in allarme, senza lavori in corso).")
        if why is None and ctl.rotary_z:
            why = tr("Il rotativo è sul motore della Z: la testa non si può alzare.")
        if why is None and ctl.zone_z_pending is not None:
            why = tr("Prima rimetti a posto la Z rimasta spostata dal lavoro interrotto.")
        if why is None and self._z_ora() is None:
            why = tr("La scheda non dice dov'è la Z: la prova non si può fare.")
        sign = segno_su(p)
        if why is None:
            ok, perche = ctl.zone_lift_check(sign * n)
            if not ok:
                why = tr("La testa non si può alzare di {0:g} mm: {1}.", n, perche)
        if why is not None or self._prova is not None:
            if why is not None:
                self._dico(why)
            return False
        r = self.chiedi(t, tr("Metti la testa all'altezza di lavoro (a fuoco sul materiale) e guarda la testa.\n\n"
                              "Prima la alzo di 1 mm, poi di {0:g} mm, e ogni volta ti chiedo che cosa hai visto. "
                              "Tieni la mano vicino al pulsante di arresto.\n\nComincio?", n),
                        (tr("Comincia"), tr("Annulla")))
        if r != 0:
            return False
        # la prova di prima non vale più finché questa non finisce bene
        p.zone_lift_tested, p.zone_lift_sign = 0.0, 0
        try:
            p.save()
        except OSError:
            pass
        win._zg_cache = None
        self._prova = {"n": n, "sign": sign, "z0": self._z_ora(), "feed": velocita_z(win)}
        self.aggiorna_alzata()
        self._muovi(sign * PROVA_MM, self._prova_passo1)
        return True

    def _muovi(self, dz, poi):
        """Muove la Z di dz e chiama poi(True) quando la scheda dice che è arrivata e ferma (False se non arriva)."""
        pr = self._prova
        z_da = self._z_ora()
        if z_da is None or not self.win.ctl.connected:
            poi(False)
            return
        pr["target"] = z_da + dz
        pr["poi"] = poi
        pr["fine"] = time.monotonic() + abs(dz) / max(pr["feed"], 1.0) * 60.0 + 15.0
        self.win.ctl.send_line(f"$J=G91 G21 Z{dz:.3f} F{pr['feed']:.0f}")
        QTimer.singleShot(150, self._aspetta)

    def _aspetta(self):
        pr = self._prova
        if pr is None or "poi" not in pr:
            return
        ctl = self.win.ctl
        z = self._z_ora()
        arrivata = (ctl.connected and z is not None and abs(z - pr["target"]) <= Z_TOL
                    and ctl.last_status.get("state") == "Idle")
        if arrivata or time.monotonic() > pr["fine"] or not ctl.connected:
            poi = pr.pop("poi")
            poi(bool(arrivata))
            return
        QTimer.singleShot(100, self._aspetta)

    def _prova_fine(self, esito, msg):
        """Chiude la prova: riporta la testa dov'era (se si sa dov'è) e scrive l'esito nel profilo."""
        pr, win, p = self._prova, self.win, self.win.profile

        def chiudi(_ok=True):
            self._prova = None
            if esito:
                p.zone_lift, p.zone_lift_tested, p.zone_lift_sign = pr["n"], pr["n"], pr["sign"]
            else:
                p.zone_lift_tested, p.zone_lift_sign = 0.0, 0
            try:
                p.save()
            except OSError:
                pass
            win._zg_cache = None
            self.aggiorna_alzata()
            win.canvas.viewport().update()
            self._dico(msg)

        z = self._z_ora()
        if z is not None and win.ctl.connected and abs(z - pr["z0"]) > Z_TOL and \
                win.ctl.last_status.get("state") == "Idle":
            self._muovi(pr["z0"] - z, chiudi)
        else:
            chiudi()

    def _prova_passo1(self, arrivata):
        pr = self._prova
        if not arrivata:
            self._prova_fine(False, tr("La Z non è arrivata dove doveva (la scheda non conferma il movimento): "
                                       "l'alzata resta spenta."))
            return
        r = self.chiedi(tr("Prova dell'alzata"), tr("Ho mosso la Z di 1 mm. Che cosa ha fatto la testa?"),
                        (tr("È salita"), tr("È scesa"), tr("Non si è mossa, o non sono sicuro")))
        if r == 1:
            self._prova_fine(False, tr("La testa è scesa: su questa macchina il verso della Z è al contrario. "
                                       "Cambialo in Laser → «Asse Z e autofocus…» e rifai la prova. L'alzata resta "
                                       "spenta."))
            return
        if r != 0:
            self._prova_fine(False, tr("Senza la conferma che la testa sale, l'alzata resta spenta: la testa gira "
                                       "intorno alle zone."))
            return
        self._muovi(pr["sign"] * (pr["n"] - PROVA_MM), self._prova_passo2)

    def _prova_passo2(self, arrivata):
        pr = self._prova
        if not arrivata:
            self._prova_fine(False, tr("La Z non è arrivata dove doveva (la scheda non conferma il movimento): "
                                       "l'alzata resta spenta."))
            return
        r = self.chiedi(tr("Prova dell'alzata"),
                        tr("La testa adesso è {0:g} mm più in alto di prima. È salita liberamente fino in cima, senza "
                           "toccare niente e senza rumori di motore che sforza?", pr["n"]),
                        (tr("Sì, è salita libera"), tr("No, ha toccato o ha sforzato")))
        if r == 0:
            self._prova_fine(True, tr("Prova riuscita: sulle zone con la spunta la testa passerà sopra alzandosi di "
                                      "{0:g} mm.", pr["n"]))
        else:
            self._prova_fine(False, tr("La testa non ha spazio per alzarsi di {0:g} mm: l'alzata resta spenta. Prova "
                                       "con meno millimetri. Se il motore ha sforzato, rifai il fuoco: la Z può aver "
                                       "perso la posizione.", pr["n"]))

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
