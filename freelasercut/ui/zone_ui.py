# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Ale, 30/11/2026): zone vietate alla testa nella finestra principale.

Le zone sono nel telaio della macchina (core/zona.py): quelle del profilo valgono in ogni progetto, quelle del
progetto solo lì. Qui si portano nelle coordinate macchina per il controllo della scheda (Guardia, con l'ingombro
della testa) e sul piano come si vede per disegnarle; c'è la finestra per aggiungerle, misurarle e toglierle.
"""
import time

from PySide6.QtCore import QObject, QPointF, Qt, QTimer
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
    idx = []  # 0.23.10: indice nella Guardia -> indice in zone_attive (le zone spente non entrano)
    if any(not z.get("spenta") for z, _d in zs):
        polys, nomi, sopra = [], [], []
        for k, (z, _d) in enumerate(zs):
            if z.get("spenta"):
                continue
            polys.append([_telaio_a_macchina(p, x, y) for x, y in zona.vietata_nel_telaio(z, p.head_box)])
            nomi.append(_nome(z, k))
            sopra.append(z.get("sopra") is True)
            idx.append(k)
        tx, ty = p.travel()
        cs = [_telaio_a_macchina(p, x, y) for x in (0.0, tx) for y in (0.0, ty)]
        limiti = (min(c[0] for c in cs), min(c[1] for c in cs), max(c[0] for c in cs), max(c[1] for c in cs))
        g = zona.Guardia(polys, limiti, nomi, sopra=sopra, alzata=alzata(win))
    win._zg_cache = (key, g)
    win._zg_idx = idx
    return g


def indice_zona(win, k):
    """Indice della Guardia -> indice in zone_attive."""
    idx = getattr(win, "_zg_idx", None) or []
    return idx[k] if k is not None and 0 <= k < len(idx) else k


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
                    "acceso": acceso, "spenta": z.get("spenta") is True, "box": _riquadro_piano(p, z)})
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
    if proj and not getattr(win.editor.doc, "zones_machine", ""):
        win.editor.doc.zones_machine = str(getattr(win.profile, "name", "") or "")
    win._zg_cache = None
    win.canvas.viewport().update()
    rinfresca(win)


def rinfresca(win):
    """0.23.10 (Ale, 1/12): cambiate le zone, l'anteprima del lavoro sul piano si rifà subito con le zone nuove."""
    f = getattr(win, "rinfresca_anteprima", None)
    if callable(f):
        try:
            f()
        except Exception:  # noqa: BLE001 — un'anteprima che non si rifà non deve fermare il cambio delle zone
            win.canvas.set_zone_path([])


def accendi(win, rif):
    """Una zona ha fermato un movimento o un lavoro: si accende sul piano per qualche secondo. Un lavoro che non
    parte lo dice anche con un avviso che resta (la barra di stato da sola passa inosservata)."""
    rif = rif or {}
    k = indice_zona(win, rif.get("zona"))
    if rif.get("lavoro"):
        if "z" in rif:
            z_rimasta(win, rif["z"] or None)
        else:
            zs = zone_attive(win)
            bottoni = ()
            if k is not None and 0 <= k < len(zs) and zs[k][1] == PROGETTO:
                # 0.23.10 (Ale, 30/11): una zona del PROGETTO si può spegnere da qui, con conferma; una della
                # macchina no (si spegne solo nella finestra delle zone); «ignora e parti» mai
                bottoni = ((tr("Spegni la zona «{0}» in questo progetto", _nome(zs[k][0], k)),
                            lambda _c=False, kk=k: spegni_zona(win, kk)),)
            win.show_banner("⛔  " + rif.get("msg", ""), "warn", bottoni)
    if k is None:
        return
    win._zone_hot = (k, time.monotonic() + ACCESA_S)
    win.canvas.viewport().update()
    QTimer.singleShot(int(ACCESA_S * 1000) + 100, win.canvas.viewport().update)


def spegni_zona(win, k, chiedi=True):
    """0.23.10: spegne una zona del progetto (resta nel progetto, grigia, e non conta più). -> True se spenta."""
    zs = zone_attive(win)
    if not 0 <= k < len(zs) or zs[k][1] != PROGETTO:
        return False
    z, d = zs[k]
    if chiedi and QMessageBox.question(
            win, tr("Zona vietata"),
            tr("Spengo la zona «{0}» in questo progetto?\n\nResta nel progetto (grigia sul piano) ma la testa ci può "
               "passare e il laser ci può incidere. Si riaccende dalla finestra delle zone.", _nome(z, k)),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return False
    zs[k] = (dict(z, spenta=True), d)
    salva(win, zs)
    win.statusBar().showMessage(tr("Zona «{0}» spenta in questo progetto", _nome(z, k)), 6000)
    try:
        win._dismiss_banner()
    except AttributeError:
        pass
    return True


def conferma(win, tipo):
    """0.23.10: le domande della scheda con le zone vietate attive (ctl.zone_confirm). -> True per andare avanti."""
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None or QThread.currentThread() is not app.thread():
        return True  # da un filo di lavoro non si può chiedere: decide chi ha avviato
    if tipo == "home":
        testo = tr("Ci sono zone vietate attive: l'homing va dritto verso l'angolo e non le evita.\n\nControlla che "
                   "la strada sia libera. Faccio l'homing?")
    elif tipo == "jog":
        testo = tr("Ci sono zone vietate attive, ma finché non fai l'homing non so dov'è la testa: le frecce non le "
                   "evitano.\n\nMuovo lo stesso? (Non te lo richiedo fino al prossimo collegamento.)")
    elif tipo == "zero":
        p = win.profile
        if getattr(p, "zone_zero_noask", False) is True:
            return True
        box = QMessageBox(win)
        box.setWindowTitle(tr("Zone vietate"))
        box.setIcon(QMessageBox.Question)
        box.setText(tr("Questa macchina non ha i finecorsa: per FreeLaserCut la testa è nello 0 dove era quando hai "
                       "acceso la macchina. Le zone vietate contano su questo.\n\nLa testa era nello 0 della macchina "
                       "all'accensione?"))
        cb = QCheckBox(tr("Non chiedere più per questa macchina"))
        box.setCheckBox(cb)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        ok = box.exec() == QMessageBox.Yes
        if ok and cb.isChecked():
            p.zone_zero_noask = True
            try:
                p.save()
            except OSError:
                pass
        return ok
    else:
        return True
    return QMessageBox.question(win, tr("Zone vietate"), testo, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


def progetto_aperto(win):
    """0.23.10: un progetto con zone vietate fatte con un'altra macchina: si chiede se valgono anche qui."""
    doc = win.editor.doc
    zs = zona.pulisci(getattr(doc, "zones", None) or [])
    attive = [z for z in zs if not z.get("spenta")]
    altra = str(getattr(doc, "zones_machine", "") or "")
    qui = str(getattr(win.profile, "name", "") or "")
    if not attive or not altra or altra == qui:
        return
    r = QMessageBox.question(
        win, tr("Zone vietate"),
        tr("Questo progetto ha {0} zone vietate fatte con la macchina «{1}». Valgono anche su questa («{2}»)?\n\n"
           "Sì: valgono. No: restano nel progetto ma spente (si riaccendono dalla finestra delle zone).",
           len(attive), altra, qui), QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
    if r == QMessageBox.Yes:
        doc.zones_machine = qui
    else:
        doc.zones = [dict(z, spenta=True) for z in zs]
    win.editor.dirty = True
    win._zg_cache = None
    win.canvas.viewport().update()


def avviso_partenza(win, start_from):
    """0.23.10: testo dell'avviso da mettere nella finestra di avvio, o "" (zone del progetto + partenza dalla testa
    o dall'origine: le zone restano ferme sul piano, il disegno no)."""
    if start_from not in ("current", "origin"):
        return ""
    if not any(d == PROGETTO and not z.get("spenta") for z, d in zone_attive(win)):
        return ""
    return tr("Le zone vietate del progetto restano dove sono sul piano, mentre il disegno parte dalla testa: "
              "controlla che proteggano ancora quello che vuoi.")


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

    def strade(self, strade):
        mostra_strade(self.win, strade)


def attach(win):
    """Collega le zone alla scheda e al piano."""
    ctl, cv = win.ctl, win.canvas
    ctl.zone_source = lambda: guardia(win)
    ctl.zone_need_home = lambda: bool(getattr(win.profile, "homing", True))
    cv.zone_provider = lambda: disegno(win)
    ponte = win._zone_ponte = _Ponte(win)
    ctl.zone_confirm = lambda tipo: conferma(win, tipo)  # 0.23.10
    ctl.zone_refused.connect(ponte.rifiutata)
    cv.zone_drawn.connect(ponte.disegnata)
    ctl.zone_z_left.connect(ponte.z_rimasta)
    ctl.zone_z_ok.connect(ponte.z_ok)
    ctl.zone_path.connect(ponte.strade)
    win._zone_trascina = cv.zone_editor = Trascina(win)  # 0.23.10: zone spostate e allargate con il mouse


def mostra_strade(win, strade):
    """0.23.10: le strade intorno/sopra le zone (coordinate macchina) sul piano, con l'anteprima del lavoro."""
    p = win.profile
    win.canvas.set_zone_path([(st[0], [p.to_bed(x, y) for x, y in st[1]]) for st in (strade or ())])


def reale(win, lines, pv, assoluto=True, rotativo=False):
    """0.23.10 (Ale, 1/12: «L'anteprima deve essere sempre legata alla realtà del progetto, fai in modo che questi
    errori non accadano»). L'UNICA strada per tutte le anteprime di un lavoro (piano, «Anteprima…», G-code da file,
    test dei materiali): l'anteprima pv (coordinate del lavoro) diventa quella del percorso vero, con i trasferimenti
    sostituiti dalle strade intorno/sopra le zone vietate calcolate come quando il lavoro parte, e con una nota
    quando il lavoro non partirebbe o la strada non si può sapere. Non tocca pv (resta per ricalcolare dopo un
    cambio delle zone). -> (anteprima, strade in coordinate macchina per il piano)."""
    from .. import gcode_preview

    if pv is None:
        return pv, []
    try:
        info = win.ctl.zone_preview(lines)
    except Exception as e:  # noqa: BLE001 — l'anteprima resta quella del lavoro com'è scritto, con la nota
        info = {"strade": [], "rifiuto": None, "errore": str(e)}
    if info is None:  # nessuna zona attiva
        return pv, []
    if rotativo:
        q = gcode_preview.con_strade(pv, [], win.profile)
        q.zone_nota = tr("Con il rotativo l'anteprima mostra il disegno com'è, senza le strade intorno alle zone "
                         "vietate")
        return q, []
    if not assoluto and not win.ctl.connected:
        q = gcode_preview.con_strade(pv, [], win.profile)
        q.zone_nota = tr("Il lavoro parte dalla testa: le strade intorno alle zone vietate si vedono quando la "
                         "macchina è collegata")
        return q, []
    if info.get("rifiuto"):
        q = gcode_preview.con_strade(pv, [], win.profile)
        q.zone_rifiuto = True
        q.zone_nota = tr("Con le zone vietate di adesso questo lavoro non parte: {0}", info["rifiuto"])
        return q, []
    q = gcode_preview.con_strade(pv, info.get("strade") or [], win.profile)
    if info.get("errore") or q.saltate:
        q.zone_nota = tr("Attenzione: una parte del percorso intorno alle zone vietate non si è potuta mostrare. "
                         "Quando il lavoro parte il controllo delle zone vale lo stesso")
    elif q.strade:
        q.zone_nota = tr("Percorso vero con le zone vietate: {0} giri intorno o passaggi sopra", len(q.strade))
    return q, list(info.get("strade") or [])


def anteprima(win, lines, assoluto=True):
    """0.23.10 (Ale, 30/11): sul piano, sopra l'anteprima, i giri intorno alle zone vietate e le alzate. Usa
    reale(). -> quante strade nuove (0 = nessuna, None = non si può dire)."""
    if not assoluto and not win.ctl.connected:
        mostra_strade(win, [])
        return None
    try:
        info = win.ctl.zone_preview(lines)
    except Exception:  # noqa: BLE001
        info = None
    if info is None or info.get("rifiuto"):
        mostra_strade(win, [])
        return None
    mostra_strade(win, info.get("strade") or [])
    return len(info.get("strade") or [])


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
        self.c_attiva = QCheckBox(tr("Attiva"))  # 0.23.10: una zona si può tenere ma spenta
        self.c_attiva.setToolTip(tr("Spenta: la zona resta (grigia sul piano) ma non conta: la testa ci passa e il "
                                    "laser ci incide"))
        self.c_attiva.toggled.connect(self._modifica)
        f.addRow(self.c_attiva)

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

        self.c_zero = QCheckBox(tr("Macchina senza finecorsa: chiedi a ogni collegamento se la testa è nello 0"))
        self.c_zero.setToolTip(tr("Senza homing la posizione della testa è quella dell'accensione: le zone contano "
                                  "su questo"))
        self.c_zero.setChecked(getattr(win.profile, "zone_zero_noask", False) is not True)
        self.c_zero.toggled.connect(self._zero)
        self.c_zero.setVisible(not bool(getattr(win.profile, "homing", True)))
        lay.addWidget(self.c_zero)
        note = QLabel(tr("L'homing va dritto verso l'angolo e non si può deviare: con una zona attiva chiedo conferma "
                         "prima di farlo. Prima dell'homing i lavori e «Vai a» non partono; per le frecce chiedo una "
                         "volta per collegamento."))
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
        if z.get("spenta") is True:
            return f"◌ {_nome(z, k)} · {mis} · {dove}{su} · " + tr("spenta")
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
        self.c_attiva.setChecked(z.get("spenta") is not True)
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
        if not self.c_attiva.isChecked():
            z["spenta"] = True
        self._zs[row] = (z, self.c_dove.currentData())
        salva(self.win, self._zs)
        self.ricarica(self._riga_dopo(z))

    def _zero(self, on):
        self.win.profile.zone_zero_noask = not bool(on)
        try:
            self.win.profile.save()
        except OSError:
            pass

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
                      "zone. Se ce l'ha, dillo in Laser → Configurazione della macchina → «Asse Z e autofocus…».")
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
                                       "Cambialo in Laser → Configurazione della macchina → «Asse Z e autofocus…» e rifai la prova. L'alzata resta "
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


# ---------------------------------------------------------------------------------------------------------------
# 0.23.10 (Ale, 30/11 18:38–18:45): una zona già fatta si sposta sul piano con il mouse, e si allarga o stringe con le
# maniglie agli angoli. Niente calamita (Ale: «no»). Solo con lo strumento Selezione, mai durante un lavoro o una
# verifica. Dentro la zona il clic prende la zona solo se lì sotto non c'è una forma del disegno (la forma vince).
MANIGLIA_PX = 7


def _riquadro_piano(p, z):
    """(x0, y0, x1, y1) della zona sul piano come si vede."""
    x0, y0, x1, y1 = zona.riquadro(z)
    a, b = p.frame_to_plane(x0, y0), p.frame_to_plane(x1, y1)
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


def _da_piano(p, z, r):
    """La zona z con il riquadro r (sul piano come si vede) -> zona nel telaio, con nome, «sopra» e «spenta»."""
    x0, y0, x1, y1 = r
    if z["forma"] == zona.CERCHIO:
        d = max(x1 - x0, y1 - y0)
        zp = {"forma": zona.CERCHIO, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "w": d, "h": d}
    else:
        zp = {"forma": zona.RETT, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}
    out = dict(z)
    out.update(zona.converti(zp, p.plane_to_frame))
    for k in ("x", "y", "w", "h"):
        out[k] = round(out[k], 3) + 0.0
    return out


def metti(win, zs, salva_ora, prima=None):
    """Mette le zone [(zona, dove)] nel profilo e nel progetto. salva_ora: il profilo si scrive sul disco e il
    progetto risulta da salvare, se sono cambiati rispetto a prima (le zone [(zona, dove)] di prima del trascinamento;
    None = rispetto a come sono adesso)."""
    prof = [z for z, d in zs if d == PROFILO]
    proj = [z for z, d in zs if d == PROGETTO]
    if prima is None:
        prima = zone_attive(win)
    win.profile.zones = prof
    win.editor.doc.zones = proj
    if salva_ora:
        if proj != [z for z, d in prima if d == PROGETTO]:
            win.editor.dirty = True
            if proj and not getattr(win.editor.doc, "zones_machine", ""):
                win.editor.doc.zones_machine = str(getattr(win.profile, "name", "") or "")
        if prof != [z for z, d in prima if d == PROFILO]:
            try:
                win.profile.save()
            except OSError:
                pass
    win._zg_cache = None
    win.canvas.viewport().update()
    if salva_ora:
        rinfresca(win)


class Trascina:
    """Il piano (canvas.zone_editor) chiede qui se un clic prende una zona, e le passa movimento e rilascio."""

    def __init__(self, win):
        self.win = win
        self.presa = None  # {"k", "modo": "sposta" | (angolo fisso x, y), "da": punto piano, "r": riquadro, "zs"}
        self.annulla = None  # (zone prima, nome)

    def _zone(self):
        return zone_attive(self.win)

    def libero(self):
        ctl = self.win.ctl
        return not (ctl.job_active or getattr(ctl, "checking", False))

    def trova(self, view_pt):
        """-> (k, "maniglia" con l'angolo opposto | "dentro") o None. Le zone disegnate dopo stanno sopra."""
        cv, p = self.win.canvas, self.win.profile
        tf = cv.bed_to_view_tf()
        zs = self._zone()
        for k in range(len(zs) - 1, -1, -1):
            x0, y0, x1, y1 = r = _riquadro_piano(p, zs[k][0])
            for cx, cy, ox, oy in ((x0, y0, x1, y1), (x1, y0, x0, y1), (x0, y1, x1, y0), (x1, y1, x0, y0)):
                v = tf.map(QPointF(cx, cy))
                if abs(v.x() - view_pt.x()) <= MANIGLIA_PX and abs(v.y() - view_pt.y()) <= MANIGLIA_PX:
                    return k, (ox, oy), r
        bed = cv.to_bed(view_pt)
        for k in range(len(zs) - 1, -1, -1):
            x0, y0, x1, y1 = r = _riquadro_piano(p, zs[k][0])
            if x0 <= bed.x() <= x1 and y0 <= bed.y() <= y1:
                if cv.hit_shape(bed) is not None:
                    return None  # sopra c'è una forma del disegno: il clic è suo
                return k, "sposta", r
        return None

    def cursore(self, view_pt):
        h = self.trova(view_pt) if self.libero() else None
        if h is None:
            return None
        if h[1] == "sposta":
            return Qt.SizeAllCursor
        k, (ox, oy), r = h
        v = self.win.canvas.to_bed(view_pt)
        # angolo in basso a sinistra o in alto a destra sullo schermo: diagonale «/»
        return Qt.SizeBDiagCursor if (v.x() > ox) == (v.y() > oy) else Qt.SizeFDiagCursor

    def press(self, view_pt):
        h = self.trova(view_pt)
        if h is None:
            return False
        if not self.libero():
            self.win.statusBar().showMessage(tr("Durante un lavoro o una verifica le zone vietate non si spostano"),
                                             5000)
            return True  # il clic resta alla zona: niente selezione per sbaglio sotto
        k, modo, r = h
        zs = self._zone()
        self.presa = {"k": k, "modo": modo, "da": self.win.canvas.to_bed(view_pt), "r": r, "zs": zs,
                      "prima": [(dict(z), d) for z, d in zs], "mosso": False}
        self.win._zone_sel = k
        return True

    def move(self, view_pt):
        g = self.presa
        if g is None:
            return
        p = self.win.profile
        b = self.win.canvas.to_bed(view_pt)
        x0, y0, x1, y1 = g["r"]
        if g["modo"] == "sposta":
            dx, dy = b.x() - g["da"].x(), b.y() - g["da"].y()
            r = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
        else:
            ox, oy = g["modo"]
            mn = zona.MIN_MM
            nx = b.x() if abs(b.x() - ox) >= mn else ox + (mn if b.x() >= ox else -mn)
            ny = b.y() if abs(b.y() - oy) >= mn else oy + (mn if b.y() >= oy else -mn)
            if g["zs"][g["k"]][0]["forma"] == zona.CERCHIO:  # il cerchio resta un cerchio: lato più lungo
                d = max(abs(nx - ox), abs(ny - oy))
                nx, ny = ox + (d if nx >= ox else -d), oy + (d if ny >= oy else -d)
            r = (min(ox, nx), min(oy, ny), max(ox, nx), max(oy, ny))
        zs = [(dict(z), d) for z, d in g["prima"]]
        zs[g["k"]] = (_da_piano(p, zs[g["k"]][0], r), zs[g["k"]][1])
        g["mosso"] = True
        metti(self.win, zs, False)

    def release(self, view_pt):
        g, self.presa = self.presa, None
        if g is None:
            return
        self.win._zone_sel = None
        if not g["mosso"]:
            self.win.canvas.viewport().update()
            return
        metti(self.win, self._zone(), True, g["prima"])  # rifà anche l'anteprima con la zona nuova
        nome = _nome(g["prima"][g["k"]][0], g["k"])
        self.annulla = (g["prima"], nome)
        self.win.show_banner(tr("Zona vietata «{0}» cambiata", nome), "info",
                             [(tr("Annulla"), self.annulla_ultima)])

    def annulla_ultima(self):
        if self.annulla is None:
            return False
        prima, nome = self.annulla
        self.annulla = None
        metti(self.win, [(dict(z), d) for z, d in prima], True, self._zone())
        self.win.statusBar().showMessage(tr("Zona vietata «{0}» rimessa com'era", nome), 5000)
        hide = getattr(self.win, "_dismiss_banner", None)
        if hide is not None:
            hide()
        return True
