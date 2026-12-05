# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Motori alimentati da fermi durante una calibrazione: la parte che si vede (0.23.12; Jens, Ortur R2).

- CasellaMotori: la casella «Tieni alimentati i motori durante la calibrazione», uguale in tutte le procedure che
  parcheggiano la testa e fotografano. Si vede solo se la scheda dichiara «$1» sotto 255; nasce spuntata; senza spunta
  compare sotto una riga di avviso (niente finestre da chiudere); la scelta si ricorda per macchina.
- Custode: rimette «$1» com'era quando una procedura non ci è riuscita da sola (Stop, allarme, cavo staccato, programma
  chiuso a metà): appena la macchina è ferma, o alla prima connessione alla stessa macchina. Le regole stanno in
  motori_fermi.che_fare; qui c'è solo il quando.
- accendi_poi: per le procedure che girano nel filo della finestra (Taratura in un colpo).
"""
import html

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from .. import impostazioni, motori_fermi
from ..i18n import tr
from ..theme import C

CHIAVE_SCELTA = "motori_fermi_scelta"  # {nome del profilo: "1" | "0"} come testo JSON
OGNI_MS = 3000
TENTATIVI = 4


def _scelte(qs):
    import json

    try:
        d = json.loads(impostazioni.testo(qs, CHIAVE_SCELTA, "") or "{}")
    except ValueError:
        return {}
    return {k: v for k, v in d.items() if isinstance(k, str) and v in ("0", "1")} if isinstance(d, dict) else {}


def scelta(qs, profilo):
    """La spunta per questa macchina: di partenza sì (deciso da Ale il 4/12/2026)."""
    if qs is None:
        return True
    return _scelte(qs).get(str(profilo or ""), "1") == "1"


def ricorda(qs, profilo, on):
    import json

    if qs is None:
        return
    d = _scelte(qs)
    d[str(profilo or "")] = "1" if on else "0"
    qs.setValue(CHIAVE_SCELTA, json.dumps(d, ensure_ascii=False))


class CasellaMotori(QWidget):
    """La casella con la sua spiegazione e, senza spunta, la riga di avviso."""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.box = QCheckBox(tr("Tieni alimentati i motori durante la calibrazione"))
        lay.addWidget(self.box)
        self.perche = QLabel(tr("Da fermi i motori si spengono e la testa può spostarsi (cavi o tubo che tirano): "
                                "l'incisione finirebbe fuori posto. Alla fine la scheda torna com'era."))
        self.perche.setObjectName("muted")
        self.perche.setWordWrap(True)
        lay.addWidget(self.perche)
        self.avviso = QLabel(f"<span style='color:{C['warn']}'>" + html.escape(tr(
            "Senza questa opzione, da ferma la testa potrebbe spostarsi: tienila d'occhio durante la calibrazione."),
            quote=False) + "</span>")
        self.avviso.setWordWrap(True)
        lay.addWidget(self.avviso)
        self.box.setChecked(scelta(self._qs(), self._profilo()))
        self.box.toggled.connect(self._cambiata)
        ctl = getattr(win, "ctl", None)
        if ctl is not None:
            ctl.settings_ready.connect(self.aggiorna)
        self.aggiorna()

    def _qs(self):
        return getattr(self.win, "qs", None)

    def _profilo(self):
        return getattr(getattr(self.win, "profile", None), "name", "") or ""

    def _cambiata(self, on):
        ricorda(self._qs(), self._profilo(), on)
        self.aggiorna()

    def serve(self):
        ctl = getattr(self.win, "ctl", None)
        return ctl is not None and motori_fermi.serve(ctl)

    def aggiorna(self, *_):
        """Si vede solo se serve (scheda con $1 sotto 255); la riga di avviso solo senza spunta."""
        serve = self.serve()
        self.box.setVisible(serve)
        self.perche.setVisible(serve)
        self.avviso.setVisible(serve and not self.box.isChecked())
        if serve:
            v = motori_fermi.valore(self.win.ctl.board_settings)
            self.box.setToolTip(tr("Impostazione $1 della scheda: adesso {0}, durante la calibrazione 255 (motori "
                                   "sempre alimentati). Alla fine torna {0}, anche dopo uno Stop.", v))
        if self.parent() is not None or not serve:  # senza genitore non ci si mostra da soli (sarebbe una finestra)
            self.setVisible(serve)

    def attiva(self):
        """Da passare alla procedura: la persona lo ha scelto e sulla scheda c'è qualcosa da fare."""
        return self.serve() and self.box.isChecked()


class Custode(QObject):
    """Sta nella finestra principale. Finché c'è una voce in sospeso guarda ogni 3 s: a macchina ferma e letta rimette
    «$1» com'era, rilegge, e solo allora toglie la voce. Dopo alcuni tentativi a vuoto lo dice con il valore da
    rimettere a mano (la voce resta: alla prossima connessione ci riprova). Decide sempre su una lettura fresca
    della scheda, mai su quella in memoria."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.ctl = win.ctl
        self.tentativi = 0
        self.scritto = None  # il valore che abbiamo appena scritto, in attesa della rilettura
        self.detto = False
        self.fermo = False  # dopo i tentativi a vuoto: fermo fino alla prossima connessione
        self.rimessi = 0  # quante volte la scheda è tornata com'era per merito nostro (per le prove)
        self.timer = QTimer(self)
        self.timer.setInterval(OGNI_MS)
        self.timer.timeout.connect(self.guarda)
        self.ctl.settings_ready.connect(self._letto)
        self.ctl.connection_changed.connect(self._connessione)
        self.timer.start()  # guardare costa niente: le voci in sospeso stanno in memoria (motori_fermi._leggi)

    def _ferma(self):
        return motori_fermi._ferma(self.ctl, ("Idle", "Alarm"))

    def _connessione(self, *_):
        """Collegata o scollegata: si riparte da capo (anche dopo i tentativi a vuoto)."""
        self.scritto, self.tentativi, self.fermo, self.detto = None, 0, False, False

    def guarda(self):
        """Ogni 3 s. Con una voce in sospeso per questa macchina, a macchina ferma, chiede di rileggere la scheda: si
        decide solo su una lettura fresca (quella in memoria può essere di prima della scrittura)."""
        cosa, _prima = motori_fermi.che_fare(self.ctl)
        if cosa in ("rimetti", "togli") and not self.fermo and self._ferma():
            self.ctl.request_settings()

    def _letto(self, *_):
        """La scheda è appena stata letta: qui si decide."""
        cosa, prima = motori_fermi.che_fare(self.ctl)
        if cosa == "togli":  # la scheda ha già il valore di prima, o un altro scelto dalla persona: la voce non serve
            fatto = self.scritto is not None and motori_fermi.valore(self.ctl.board_settings) == self.scritto
            motori_fermi.chiudi_voce(self.ctl)
            self.scritto, self.tentativi, self.detto, self.fermo = None, 0, False, False
            if fatto:
                self.rimessi += 1
                self.win.statusBar().showMessage(tr("Scheda rimessa com'era prima della calibrazione: $1={0} (i motori "
                                                    "da fermi si spengono di nuovo).", prima), 12000)
            return
        if cosa != "rimetti" or self.fermo or not self._ferma():
            return
        if self.tentativi >= TENTATIVI:
            if not self.detto:
                self.detto = True
                self.win.show_banner(motori_fermi.da_rimettere_a_mano(prima), "warn",
                                     [(tr("Ok"), self.win.banner.hide)])
            self.fermo = True  # basta scritture fino alla prossima connessione
            self.tentativi = 0
            return
        self.tentativi += 1
        self.scritto = prima
        self.ctl.write_setting(1, prima)
        self.ctl.request_settings()


def accendi_poi(win, guardia, poi, attesa_ms=4000):
    """Per le procedure nel filo della finestra: scrive «$1=255», aspetta la conferma senza fermare la finestra e poi
    chiama poi(acceso). guardia: motori_fermi.Guardia già prenotata (None = niente da fare)."""
    if guardia is None or guardia.prima is None:
        poi(False)
        return
    if guardia.accesa:
        poi(True)
        return
    ctl = win.ctl
    if not motori_fermi._ferma(ctl, ("Idle",)):
        guardia.ripristina()  # niente è stato scritto: toglie solo la voce
        poi(False)
        return
    guardia.scritto = True
    ctl.write_setting(1, motori_fermi.SEMPRE)
    n = motori_fermi.scrivi_e_rileggi(ctl)
    passati = [0]

    def guarda():
        passati[0] += 100
        if motori_fermi.riletto(ctl, n):
            guardia.accesa = motori_fermi.valore(ctl.board_settings) == motori_fermi.SEMPRE
            poi(guardia.accesa)
        elif passati[0] >= attesa_ms or not ctl.connected:
            poi(False)
        else:
            QTimer.singleShot(100, guarda)

    QTimer.singleShot(100, guarda)
