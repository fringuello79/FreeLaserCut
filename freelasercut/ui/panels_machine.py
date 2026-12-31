# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Pannelli macchina: Laser (lavoro, verifica, contorno, override, fire, aria) e Movimento (jog, origini, posizioni)."""
import json
import os
import time

from freelasercut import heartbeat  # noqa: E402
from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
    QMessageBox, QProgressBar, QPushButton, QSlider, QToolButton, QVBoxLayout, QWidget,
)

from ..grbl import GLOW_S, GLOW_UNKNOWN, POINTER_MAX, POINTER_WARN
from ..job_clock import round_left
from ..theme import C, css
from . import style
from .widgets import AnchorPicker, NumField, row, section
from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402
from .. import impostazioni, occhiali, units

START_MODES = [("absolute", tr("Coordinate assolute")), ("current", tr("Posizione attuale della testa")),
               ("origin", tr("Origine utente"))]


def _btn(text, icon=None, obj=None, tip=None, checkable=False):
    heartbeat.beat()
    b = QPushButton(text)
    if icon:
        b.setIcon(style.icon(icon, "#FFFFFF" if obj in ("primary", "danger") else None))
    if obj:
        b.setObjectName(obj)
    if tip:
        b.setToolTip(tip)
    b.setCheckable(checkable)
    return b



# 0.23.16 (Stefano Modena): stati della scheda in cui la testa si muove o è ferma a metà, anche fuori da un lavoro
# (Contorno, jog, homing). Servono a tenere lo Stop raggiungibile; li usano il pannello Laser e il Banco.
MOVING = ("Jog", "Run", "Home")
STOPPABLE = MOVING + ("Hold", "Door")


def board_state(ctl):
    """Lo stato della scheda senza il numero dopo i due punti («Hold:0» -> «Hold»); vuoto se non collegati."""
    if not getattr(ctl, "connected", False):
        return ""
    return str((getattr(ctl, "last_status", None) or {}).get("state") or "").split(":")[0]


class LaserPanel(QWidget):
    """Tutto ciò che serve per lanciare un lavoro in sicurezza."""

    start_requested = Signal()
    verify_requested = Signal()
    frame_requested = Signal(str)  # box | hull | box_laser | hull_laser
    preview_requested = Signal()
    save_requested = Signal()
    run_file_requested = Signal()

    def __init__(self, ctl, settings: QSettings):
        super().__init__()
        self.ctl = ctl
        self.qs = settings
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 6)
        v.setSpacing(5)
        self.state = QLabel(tr("Macchina non connessa"))
        self.state.setWordWrap(True)
        self.state.setStyleSheet(f"color:{C['muted']}; font-weight:600;")
        v.addWidget(self.state)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.hide()
        v.addWidget(self.progress)
        self.eta = QLabel("")
        self.eta.setObjectName("muted")
        self.eta.hide()
        v.addWidget(self.eta)
        g = QGridLayout()
        g.setSpacing(6)
        self.b_start = _btn(tr("Avvia"), "play", "primary", tr("Prepara, verifica e avvia il lavoro (F5)"))
        self.b_pause = _btn(tr("Pausa"), "pause", tip=tr("Pausa / riprendi (la testa si ferma subito)"), checkable=True)
        self.b_stop = _btn(tr("Stop"), "stop", "danger", "Arresto: laser spento, buffer svuotato")
        self.b_frame = _btn(tr("Contorno"), "frame")
        fm = QMenu(self.b_frame)
        fm.addAction(tr("Rettangolo di ingombro, laser spento")).triggered.connect(lambda: self.frame_requested.emit("box"))
        fm.addAction(tr("Contorno stretto, laser spento")).triggered.connect(lambda: self.frame_requested.emit("hull"))
        fm.addSeparator()
        fm.addAction(style.icon("fire"), tr("Rettangolo con il puntino")).triggered.connect(lambda: self.frame_requested.emit("box_laser"))
        fm.addAction(style.icon("fire"), tr("Contorno stretto con il puntino")).triggered.connect(
            lambda: self.frame_requested.emit("hull_laser"))
        fm.addSeparator()
        self.a_frame_laser = fm.addAction(tr("Il pulsante Contorno usa sempre il puntino"))
        self.a_frame_laser.setCheckable(True)
        self.a_frame_laser.setChecked(self.qs.value("frame_laser", "true") in (True, "true"))
        self.a_frame_laser.toggled.connect(lambda x: (self.qs.setValue("frame_laser", x), self._frame_tip()))
        self.a_frame_repeat = fm.addAction(tr("Ripeti il giro 3 volte (Stop per interrompere)"))
        self.a_frame_repeat.setCheckable(True)
        self.a_frame_repeat.setChecked(self.qs.value("frame_repeat", "false") in (True, "true"))
        self.a_frame_repeat.toggled.connect(lambda x: self.qs.setValue("frame_repeat", x))
        fm.addSeparator()
        fm.addAction(style.icon("settings"), tr("Regola il puntino…")).triggered.connect(self.pointer_setup)
        self.b_frame.clicked.connect(lambda: self.frame_requested.emit("box_laser" if self.a_frame_laser.isChecked() else "box"))
        self.b_frame_more = QToolButton()
        self.b_frame_more.setIcon(style.icon("chevron_down", size=14))
        self.b_frame_more.setMenu(fm)
        self.b_frame_more.setPopupMode(QToolButton.InstantPopup)
        self.b_verify = _btn(tr("Verifica"), "verify", tip=tr("La scheda controlla tutto il G-code senza muoversi né accendere il laser"))
        self.b_preview = _btn(tr("Anteprima"), "preview", tip=tr("Simulazione del lavoro e resa realistica sul legno"))
        self.b_save = _btn(tr("Salva G-code"), "gcode")
        self.b_run = _btn(tr("Esegui file…"), "open", tip=tr("Invia un file G-code già pronto"))
        self.b_save.hide()
        self.b_run.hide()
        self.b_more = QToolButton()
        self.b_more.setText(tr("Altro"))
        self.b_more.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.b_more.setPopupMode(QToolButton.InstantPopup)
        mm = QMenu(self.b_more)
        mm.addAction(style.icon("gcode"), tr("Salva il G-code…"), self.b_save.click)
        mm.addAction(style.icon("open"), tr("Esegui un file G-code…"), self.b_run.click)
        self.b_more.setMenu(mm)
        self.b_start.setMinimumHeight(30)
        g.addWidget(self.b_start, 0, 0, 1, 2)
        g.addWidget(self.b_pause, 0, 2)
        g.addWidget(self.b_stop, 0, 3)
        fr = QHBoxLayout()
        fr.setSpacing(0)
        fr.addWidget(self.b_frame, 1)
        fr.addWidget(self.b_frame_more)
        g.addLayout(fr, 1, 0, 1, 2)
        g.addWidget(self.b_preview, 1, 2)
        g.addWidget(self.b_verify, 1, 3)
        self.b_more.setToolTip(tr("Salva il G-code, esegui un file G-code"))
        g.addWidget(self.b_more, 1, 4)
        g.addWidget(QWidget(), 0, 4)
        v.addLayout(g)
        self.b_start.clicked.connect(self.start_requested)
        self.b_verify.clicked.connect(self.verify_requested)
        self.b_preview.clicked.connect(self.preview_requested)
        self.b_save.clicked.connect(self.save_requested)
        self.b_run.clicked.connect(self.run_file_requested)
        self.b_pause.toggled.connect(self._pause)
        self.b_stop.clicked.connect(self.ctl.stop_job)

        v.addWidget(section(tr("Posizionamento")))
        self.start_from = QComboBox()
        for k, lab in START_MODES:
            self.start_from.addItem(lab, k)
        self.start_from.setCurrentIndex(max(0, self.start_from.findData(self.qs.value("start_from", "absolute"))))
        self.anchor = AnchorPicker(impostazioni.intero(self.qs, "job_anchor", 0, 0, 8))  # 0.23.12 (N3)
        self.anchor.changed.connect(lambda a: self.qs.setValue("job_anchor", a))
        self.start_from.currentIndexChanged.connect(self._start_changed)
        self.b_goto_anchor = _btn(tr("Porta la testa qui"), "position",
                                  tip=tr("La testa va (a laser spento) sul punto del disegno indicato dai 9 pallini: "
                                         "un angolo, il centro di un lato o il centro. Utile per vedere sul materiale "
                                         "dove cadrà quel punto del lavoro."))
        v.addWidget(row(QLabel(tr("Partenza")), self.start_from, self.anchor))
        # 0.23.18 (Daniel, dima con le penne): il punto scelto si prende su tutto il disegno, anche sui livelli spenti,
        # così spegnendo il livello della dima la scritta resta dov'è rispetto alla dima
        self.anchor_all = QCheckBox(tr("Il punto vale per tutto il disegno, anche i livelli spenti"))
        self.anchor_all.setToolTip(tr(
            "Con la partenza dalla testa o dall'origine utente il punto scelto con i 9 pallini si prende su tutto "
            "quello che vedi sul piano, anche sui livelli con «Incidi» spento e sugli altri piani di lavoro (per "
            "esempio una dima già tagliata): spegnendo un livello o spostando la dima su un altro piano il resto non "
            "si sposta. Senza la spunta vale solo quello che si incide."))
        self.anchor_all.setChecked(self.qs.value("anchor_all", "false") == "true")
        self.anchor_all.toggled.connect(lambda x: self.qs.setValue("anchor_all", "true" if x else "false"))
        v.addWidget(self.anchor_all)
        v.addWidget(row(self.b_goto_anchor))
        self.only_sel = QCheckBox(tr("Solo gli oggetti selezionati"))
        self.finish_origin = QCheckBox(tr("A fine lavoro torna al punto di partenza"))
        self.finish_origin.setChecked(self.qs.value("finish_origin", "true") == "true")
        self.finish_origin.toggled.connect(lambda x: self.qs.setValue("finish_origin", "true" if x else "false"))
        # 0.23.18 (rapporto 7DE2, Roberto C.): a fine lavoro al parcheggio scelto in Macchina → «Dopo l'homing»
        self.finish_park = QCheckBox(tr("A fine lavoro la testa va al parcheggio"))
        self.finish_park.setToolTip(tr(
            "Finito il lavoro la testa va, a laser spento, nel punto scelto nella scheda Macchina → «Dopo l'homing», al "
            "posto di tornare al punto di partenza. Con il rotativo non si muove."))
        self.finish_park.setChecked(self.qs.value("finish_park", "false") == "true")
        self.finish_park.toggled.connect(self._finish_park_toggled)
        self.finish_origin.setEnabled(not self.finish_park.isChecked())
        self.optimize = QCheckBox(tr("Ottimizza i percorsi (fori prima, meno trasferimenti)"))
        self.optimize.setChecked(self.qs.value("optimize", "true") == "true")
        self.optimize.toggled.connect(lambda x: self.qs.setValue("optimize", "true" if x else "false"))
        self.verify_first = QCheckBox(tr("Verifica il G-code con la scheda prima di partire"))
        self.verify_first.setChecked(self.qs.value("verify_first", "true") == "true")
        self.verify_first.toggled.connect(lambda x: self.qs.setValue("verify_first", "true" if x else "false"))
        # 0.23.9: di serie la verifica rapida (core/verifica.py); spuntata, tutte le righe come prima (più lenta)
        self.verify_full = QCheckBox(tr("Verifica completa, riga per riga (più lenta)"))
        self.verify_full.setToolTip(tr(
            "Di serie la scheda controlla solo le righe che possono dare un errore diverso: stesso risultato, molto più "
            "in fretta (una foto grande in pochi secondi invece di minuti). Spunta per farle controllare tutte. Oltre "
            "40 000 righe da controllare la verifica non si fa."))
        self.verify_full.setChecked(self.qs.value("verify_full", "false") == "true")
        self.verify_full.toggled.connect(lambda x: self.qs.setValue("verify_full", "true" if x else "false"))
        self.verify_full.setEnabled(self.verify_first.isChecked())
        self.verify_first.toggled.connect(self.verify_full.setEnabled)
        for w in (self.only_sel, self.finish_origin, self.finish_park, self.optimize, self.verify_first, self.verify_full):
            v.addWidget(w)
        # 0.23.16: le pause di raffreddamento accese per questa macchina, in una riga (si cambiano da Laser → Sicurezza)
        self.cool_line = QLabel("")
        self.cool_line.setObjectName("muted")
        self.cool_line.setWordWrap(True)
        self.cool_line.setVisible(False)
        self.cool_line.linkActivated.connect(lambda *_: self.window().cool_dialog()
                                             if hasattr(self.window(), "cool_dialog") else None)
        v.addWidget(self.cool_line)
        # assi invertiti: valgono per la macchina (si salvano nel suo profilo), la finestra principale li collega
        self.inv_x = QCheckBox(tr("Inverti l'asse X (destra ↔ sinistra)"))
        self.inv_y = QCheckBox(tr("Inverti l'asse Y (avanti ↔ indietro)"))
        for w, ax in ((self.inv_x, "X"), (self.inv_y, "Y")):
            w.setToolTip(tr("Spunta se, premendo le frecce di movimento, la testa va dalla parte opposta sull'asse {0} "
                            "(origine della macchina dall'altra parte o motore montato al contrario). Cambiano jog, "
                            "posizione della testa e coordinate del lavoro; il disegno resta come lo vedi.", ax))
        # 0.19.2: sono regolazioni della macchina, da fare una volta: non stanno più in mezzo alle opzioni del
        # lavoro ma in fondo al pannello, in una sezione loro (e in Impostazioni → Preferenze → Macchina)
        self._start_changed()

        v.addWidget(section(tr("Durante il lavoro")))
        self.ov_speed, self.ov_speed_l = self._ov_slider(tr("Velocità"), "feed")
        self.ov_power, self.ov_power_l = self._ov_slider(tr("Potenza"), "power")
        v.addWidget(row(QLabel(tr("Velocità")), self.ov_speed, self.ov_speed_l, stretch=False))
        v.addWidget(row(QLabel(tr("Potenza ")), self.ov_power, self.ov_power_l, stretch=False))
        b_reset = _btn(tr("Ripristina 100%"))
        b_reset.clicked.connect(self._reset_ov)
        v.addWidget(row(b_reset))

        v.addWidget(section(tr("Puntino e aria")))
        self.b_fire = _btn(tr("Puntino (tieni premuto)"), "fire", tip=tr("Accende il laser alla potenza del puntino finché tieni "
                           "premuto (si spegne da solo dopo 20 s). Usalo per centrare il pezzo."))
        self.fire_pct = QDoubleSpinBox()
        self.fire_pct.setRange(0.1, POINTER_MAX)
        self.fire_pct.setSingleStep(0.1)
        self.fire_pct.setDecimals(1)
        self.fire_pct.setSuffix(" %")
        try:
            saved = float(self.qs.value("fire_pct", 1.0))
        except (TypeError, ValueError):
            saved = 1.0
        # oltre il 5% serve una conferma: alla riapertura del programma si riparte al massimo dal 5%
        self.fire_pct.setValue(min(saved, POINTER_WARN))
        self.fire_pct.setToolTip(tr("Potenza del puntino: la stessa per il pulsante Puntino e per il contorno con il puntino.\n"
                                 "Contorno → Regola il puntino… ti aiuta a trovarla."))
        self._fire_ok = self.fire_pct.value()  # ultimo valore accettato (per l'avviso oltre il 5%)
        self.fire_pct.valueChanged.connect(self._fire_pct_changed)
        self._fire_style()
        self.b_fire.pressed.connect(lambda: self.fire_changed(True))
        self.b_fire.released.connect(lambda: self.fire_changed(False))
        self.b_air = _btn(tr("Aria"), "air", tip=tr("Air assist acceso/spento"), checkable=True)
        self.b_air.toggled.connect(self.ctl.air)
        v.addWidget(row(self.b_fire, self.fire_pct, self.b_air))
        # 0.18.7: «Lucciola» (idea di Deborah): il laser resta acceso al minimo finché non lo spegni
        self.glow_cap, self.glow_start = GLOW_UNKNOWN
        self.b_glow = _btn(tr("Lucciola (resta accesa)"), "fire", checkable=True)
        self.glow_pct = QDoubleSpinBox()
        self.glow_pct.setSingleStep(0.1)
        self.glow_pct.setDecimals(1)
        self.glow_pct.setSuffix(" %")
        self.glow_pct.valueChanged.connect(self._glow_pct_changed)
        self.glow_note = QLabel(tr("⚠ Il laser è acceso. Occhiali indossati, resta vicino alla macchina. Clic sul "
                                   "pulsante per spegnerlo."))
        self.glow_note.setWordWrap(True)
        self.glow_note.setStyleSheet("background:#fff1f0; border:1px solid #f0a8a2; border-radius:6px; color:#7a1410; "
                                     "padding:6px 8px; font-weight:600;")
        self.glow_note.hide()
        self._glow_on = False
        self._glow_warned = False  # l'avviso si mostra alla prima accensione di ogni sessione
        self.glow_owner = None  # 0.23.4: chi l'ha accesa, «pc» o «phone» (Controllo dal telefono); None = spenta
        self._glow_deadline = 0.0
        self._glow_pos = None
        self._glow_phase = False
        self._glow_timer = QTimer(self)
        self._glow_timer.setInterval(250)
        self._glow_timer.timeout.connect(self._glow_tick)
        self.set_glow_limits(self.glow_cap, self.glow_start)
        self.b_glow.clicked.connect(self._glow_clicked)
        v.addWidget(row(self.b_glow, self.glow_pct))
        v.addWidget(self.glow_note)
        warn = self.eyes_note = QLabel()  # 1.0: il testo segue il tipo di laser (set_beam)
        self._eyes_text()
        warn.setWordWrap(True)
        warn.setObjectName("muted")
        v.addWidget(warn)
        v.addWidget(section(tr("Stima del lavoro")))
        self.summary = QLabel("—")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.RichText)
        v.addWidget(self.summary)
        v.addWidget(section(tr("Orientamento della macchina")))
        v.addWidget(self.inv_x)
        v.addWidget(self.inv_y)
        # 0.21.2 (Ale): spostamenti a vuoto più lenti. Vale per la macchina (si salva nel profilo, come gli assi)
        v.addWidget(section(tr("Spostamenti a vuoto")))
        self.slow_travel = QCheckBox(tr("Spostamenti a vuoto più lenti"))
        self.slow_travel.setToolTip(tr(
            "Nel lavoro e nel Contorno la testa si sposta da una forma all'altra a laser spento alla velocità scelta, "
            "invece che alla velocità massima della macchina. Utile se la macchina vibra, se il pezzo si sposta o per "
            "non sforzare cinghie e motori. Il lavoro dura un po' di più. Jog e homing non cambiano."))
        self.travel_feed = QDoubleSpinBox()
        self.travel_feed.setRange(100.0, 30000.0)
        self.travel_feed.setDecimals(0)
        self.travel_feed.setSingleStep(500.0)
        self.travel_feed.setSuffix(" mm/min")
        self.travel_feed.setValue(3000.0)
        self.travel_feed.setEnabled(False)
        # 0.23.9 (Evoluzione2): solo la strada fino al disegno, con la stessa velocità
        self.slow_approach = QCheckBox(tr("Avvicinamento lento al disegno"))
        self.slow_approach.setToolTip(tr(
            "All'avvio del lavoro e del Contorno la testa va fino all'inizio del disegno alla velocità scelta, invece "
            "che alla velocità massima: è più difficile che perda passi. Vale anche quando riprendi un lavoro e per i "
            "ritorni della testa nelle pause e a fine lavoro. Dentro il lavoro gli spostamenti restano veloci. Jog e homing non cambiano. Sulle macchine nuove è già acceso: per "
            "andare alla velocità massima togli la spunta."))

        def _feed_on(*_):
            self.travel_feed.setEnabled(self.slow_travel.isChecked() or self.slow_approach.isChecked())

        self.slow_travel.toggled.connect(_feed_on)
        self.slow_approach.toggled.connect(_feed_on)
        v.addWidget(self.slow_travel)
        v.addWidget(self.slow_approach)
        v.addWidget(row(QLabel(tr("Velocità")), self.travel_feed, stretch=False))
        v.addStretch(1)
        self.s_max = 1000.0
        self._t0 = 0.0
        self._frame_tip()
        ctl.job_progress.connect(self._progress)
        ctl.job_finished.connect(self._finished)
        ctl.check_progress.connect(self._check_progress)
        ctl.status_changed.connect(self._status)
        self.set_connected(False)

    def _ov_slider(self, label, kind):
        sl = QSlider(Qt.Horizontal)
        sl.setRange(10, 200)
        sl.setValue(100)
        sl.setFixedWidth(170)
        lab = QLabel("100%")
        lab.setFont(style.mono_font(9))
        lab.setFixedWidth(42)
        sl.valueChanged.connect(lambda x: lab.setText(f"{x}%"))
        sl.sliderReleased.connect(lambda: self._override(kind, sl.value()))
        sl.setToolTip(OVERRIDE_TIP[kind]())
        return sl, lab

    def _override(self, kind, pct):
        """Manda l'override alla scheda e, sopra il 100%, dice se la scheda può davvero salire (0.17.2)."""
        self.ctl.set_override(kind, pct)
        w = self.window()
        note = override_note(kind, pct, getattr(getattr(w, "job", None), "layers", ()), getattr(w, "profile", None))
        if note and hasattr(w, "statusBar"):
            w.statusBar().showMessage(note, 12000)

    def _reset_ov(self):
        for sl, kind in ((self.ov_speed, "feed"), (self.ov_power, "power")):
            sl.setValue(100)
            self.ctl.set_override(kind, 100)

    def _finish_park_toggled(self, on):
        """0.23.18: «va al parcheggio» vale solo se il profilo ha un parcheggio; quando è spuntato, «torna al punto di
        partenza» è grigio (ne vale uno solo)."""
        win = self.window()
        prof = getattr(win, "profile", None)
        self.park_refused = False
        if on and (prof is None or not hasattr(prof, "park_point") or prof.park_point() is None):
            self.park_refused = True
            self.finish_park.blockSignals(True)
            self.finish_park.setChecked(False)
            self.finish_park.blockSignals(False)
            on = False
            msg = tr("Scegli prima il parcheggio: scheda Macchina → «Dopo l'homing»")
            bar = getattr(win, "statusBar", None)
            if callable(bar):
                bar().showMessage(msg, 8000)
            if not os.environ.get("FLC_NO_DIALOGS"):
                from PySide6.QtWidgets import QMessageBox

                QMessageBox.information(self, tr("Parcheggio"), msg)
        self.qs.setValue("finish_park", "true" if on else "false")
        self.finish_origin.setEnabled(not on)

    def _start_changed(self):
        k = self.start_from.currentData()
        self.qs.setValue("start_from", k)
        self.anchor.setEnabled(True)  # in coordinate assolute serve solo a «Porta la testa qui»
        self.anchor_all.setEnabled(k != "absolute")  # 0.23.18: in assolute il disegno sta dove lo vedi
        self.anchor.setToolTip(tr("Punto del lavoro che va sulla testa / sull'origine") if k != "absolute"
                               else tr("In coordinate assolute il lavoro sta dove lo vedi sul piano: il pallino "
                                       "indica solo il punto per «Porta la testa qui»"))

    def _frame_tip(self):
        if self.a_frame_laser.isChecked():
            self.b_frame.setToolTip(tr("La testa percorre il rettangolo del lavoro con il puntino acceso ({0:g}%): vedi sul materiale dove passerà il laser", self.fire_pct.value()))
        else:
            self.b_frame.setToolTip(tr("La testa percorre il rettangolo del lavoro a laser spento"))

    def frame_repeats(self):
        return 3 if self.a_frame_repeat.isChecked() else 1

    def _fire_pct_changed(self, x):
        if x > POINTER_WARN >= self._fire_ok and not confirm_high_pointer(self, x):
            self.fire_pct.blockSignals(True)
            self.fire_pct.setValue(POINTER_WARN)
            self.fire_pct.blockSignals(False)
            x = POINTER_WARN
        self._fire_ok = x
        self.qs.setValue("fire_pct", x)
        self._fire_style()
        self._frame_tip()

    def _fire_style(self):
        high = self.fire_pct.value() > POINTER_WARN
        self.fire_pct.setStyleSheet(css("QDoubleSpinBox { color: #FFB020; font-weight: 700; }") if high else "")
        self.fire_pct.setToolTip(
            (tr("Attenzione: sopra il 5% il puntino può segnare o bruciare il materiale.") + "\n" if high else "")
            + tr("Potenza del puntino: la stessa per il pulsante Puntino e per il contorno con il puntino.\n"
                 "Contorno → Regola il puntino… ti aiuta a trovarla."))

    def pointer_setup(self):
        if not self.ctl.connected:
            QMessageBox.information(self, tr("Puntino"), tr("Connetti la macchina per regolare il puntino."))
            return
        dlg = PointerDialog(self.ctl, self.fire_pct.value(), self.s_max, self)
        if dlg.exec() == QDialog.Accepted:
            self.fire_pct.setValue(dlg.pct)

    def set_beam(self):
        """1.0: con un raggio invisibile (infrarosso, CO2) Puntino e Lucciola restano spenti e dicono perché; la nota
        sugli occhiali segue la macchina attiva. Sulla K40 il motivo resta quello della manopola."""
        self._eyes_text()
        why = occhiali.perche_spento()
        self._beam_off = bool(getattr(self.ctl, "beam_invisible", False)) and not getattr(self, "_power_knob", False)
        if self._beam_off and self._glow_on:
            self.glow_stop()
        for w, tip in ((self.b_fire, "_tip_beam_fire"), (self.b_glow, "_tip_beam_glow")):
            if self._beam_off:
                if w.toolTip() != why:
                    setattr(self, tip, w.toolTip())
                w.setToolTip(why)
            elif w.toolTip() == why:
                w.setToolTip(getattr(self, tip, ""))
        self.update_running()

    def _eyes_text(self):
        self.eyes_note.setText(tr("Laser di classe 4: occhiali protettivi per {0} anche per il puntatore.",
                                  occhiali.per()))

    def set_power_knob(self, on):
        """0.22.6 (K40): potenza dalla manopola della macchina. Puntino e Lucciola spenti, e lo dicono."""
        self._power_knob = bool(on)
        why = tr("Su questa macchina la potenza si regola con la manopola e il laser si accende solo durante il "
                 "lavoro: puntino e Lucciola non ci sono")
        for w, tip in ((self.b_fire, "_tip_fire"), (self.b_glow, "_tip_glow")):
            if not hasattr(self, tip):
                setattr(self, tip, w.toolTip())
            if on:
                w.setEnabled(False)
                w.setToolTip(why)
            else:
                if w.toolTip() == why:  # solo se era il nostro: il suggerimento della Lucciola cambia con il laser
                    w.setToolTip(getattr(self, tip))
                w.setEnabled(self.ctl.connected)

    def fire_changed(self, on):
        if on and getattr(self, "_power_knob", False):
            return
        if on and not self.ctl.connected:
            return
        self.ctl.fire(on, self.fire_pct.value(), s_max=self.s_max)

    # ---------------------------------------------------------------- Lucciola (0.18.7)
    def set_glow_limits(self, cap, start):
        """Tetto e valore di partenza per il laser del profilo (grbl.glow_limits). Il valore scelto prima resta, se
        sta sotto il tetto nuovo."""
        running = self.glow_pct.value() if self._glow_on else 0.0  # potenza con cui è accesa adesso
        self.glow_cap, self.glow_start = float(cap), float(start)
        try:
            saved = float(self.qs.value("glow_pct", 0.0))
        except (TypeError, ValueError):
            saved = 0.0
        self.glow_pct.blockSignals(True)
        self.glow_pct.setRange(0.1, self.glow_cap)
        self.glow_pct.setValue(saved if 0.1 <= saved <= self.glow_cap else self.glow_start)
        self.glow_pct.blockSignals(False)
        self.glow_pct.setToolTip(tr("Potenza della Lucciola: per questo laser al massimo {0:g}%. Parti dal basso e sali "
                                    "solo finché il punto si vede.", self.glow_cap))
        self.b_glow.setToolTip(tr(
            "Accende il laser al minimo e lo lascia acceso, per vedere dove punta la testa mentre sistemi il pezzo. "
            "Per questo laser al massimo {0:g}%. Si spegne da solo dopo {1:g} minuti (il tempo riparte quando la testa "
            "si muove), e quando parte un lavoro. Occhiali protettivi sempre, e non lasciare la macchina da sola.\n"
            "Un'idea di Deborah.", self.glow_cap, GLOW_S / 60.0))
        if running > self.glow_cap:  # accesa con una potenza che per il laser del profilo nuovo è troppa
            self.glow_stop()

    def _glow_pct_changed(self, x):
        self.qs.setValue("glow_pct", float(x))
        if self._glow_on and self.ctl.connected and self.ctl.fire_active:  # cambia subito, sempre sotto il tetto
            self.ctl.fire(True, min(x, self.glow_cap), max_pct=self.glow_cap, timeout_s=GLOW_S + 10.0, s_max=self.s_max)
            self._glow_deadline = time.time() + GLOW_S

    def _glow_clicked(self, on):
        if on:
            self.glow_start_on()
        else:
            self.glow_stop()

    @property
    def glow_warned(self):
        """0.23.4: l'avviso della Lucciola è già stato accettato sul PC in questa sessione."""
        return bool(self._glow_warned)

    def glow_start_on(self, from_phone=False):
        """Accende la Lucciola. False (e pulsante spento) se non si può o se l'avviso non viene accettato.
        0.23.4: from_phone=True (Controllo dal telefono): nessun avviso da qui (sul telefono nessuno lo leggerebbe);
        senza l'avviso già accettato sul PC in questa sessione non si accende."""
        c = self.ctl
        ok = c.connected and not c.job_active and not c.checking and c.last_status.get("state") not in ("Alarm", "Door")
        ok = ok and not getattr(self, "_power_knob", False)  # 0.22.6 (K40): niente laser acceso da fermo
        if from_phone:
            ok = ok and self._glow_warned and not self._glow_on and not c.fire_active
        elif ok and not self._glow_warned:
            ok = confirm_glow(self, self.glow_pct.value())
            self._glow_warned = self._glow_warned or ok
        if ok:
            ok = c.fire(True, min(self.glow_pct.value(), self.glow_cap), max_pct=self.glow_cap,
                        timeout_s=GLOW_S + 10.0, s_max=self.s_max)
        if not ok:
            self.b_glow.setChecked(False)
            return False
        self._glow_on = True
        self.glow_owner = "phone" if from_phone else "pc"
        self._glow_deadline = time.time() + GLOW_S
        self._glow_pos = self._head_xy()
        self.b_glow.setChecked(True)
        self.glow_note.show()
        self._glow_timer.start()
        self._glow_tick()
        return True

    def glow_stop(self, send=True):
        """Spegne la Lucciola. send=False quando il laser è già stato spento da altro (lavoro, verifica, allarme,
        disconnessione): non va mandato niente alla scheda."""
        was = self._glow_on
        self._glow_on = False
        self.glow_owner = None
        self._glow_timer.stop()
        if was and send and self.ctl.connected and self.ctl.fire_active:
            self.ctl.fire(False)
        self.b_glow.setChecked(False)
        self.b_glow.setText(tr("Lucciola (resta accesa)"))
        self.b_glow.setStyleSheet("")
        self.b_glow.setGraphicsEffect(None)
        self.glow_note.hide()

    def glow_seconds_left(self):
        return max(0.0, self._glow_deadline - time.time()) if self._glow_on else 0.0

    def _head_xy(self):
        p = self.ctl.last_status.get("MPos")
        return (float(p[0]), float(p[1])) if p and len(p) >= 2 else None

    def _glow_tick(self):
        if not self._glow_on:
            return
        c = self.ctl
        if (not c.connected or not c.fire_active or c.job_active or c.checking
                or c.last_status.get("state") in ("Alarm", "Door")):
            self.glow_stop(send=False)  # spento da altro: puntino rilasciato, lavoro, allarme, cavo staccato
            return
        pos = self._head_xy()
        if pos is not None and self._glow_pos is not None and \
                (abs(pos[0] - self._glow_pos[0]) > 0.01 or abs(pos[1] - self._glow_pos[1]) > 0.01):
            self._glow_deadline = time.time() + GLOW_S  # la testa si muove: qualcuno la sta usando
            c.fire_extend(GLOW_S + 10.0)
        self._glow_pos = pos if pos is not None else self._glow_pos
        left = self._glow_deadline - time.time()
        if left <= 0:
            self.glow_stop()
            return
        s = int(left + 0.999)
        self.b_glow.setText(tr("LASER ACCESO · {0}:{1:02d}", s // 60, s % 60))
        self._glow_phase = not self._glow_phase  # lampeggia come una sirena: due rossi e l'alone che si allarga
        bright = self._glow_phase
        self.b_glow.setStyleSheet(
            "QPushButton { color:#ffffff; font-weight:800; border:1px solid #7a0000; border-radius:7px; background:"
            + ("qradialgradient(cx:0.5, cy:0.35, radius:0.9, stop:0 #ff9a8c, stop:0.45 #ff2a22, stop:1 #c80000);" if bright
               else "qradialgradient(cx:0.5, cy:0.35, radius:0.9, stop:0 #e0564a, stop:0.45 #c41210, stop:1 #8e0000);")
            + " }")
        fx = self.b_glow.graphicsEffect()
        if fx is None:
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QGraphicsDropShadowEffect

            fx = QGraphicsDropShadowEffect(self.b_glow)
            fx.setOffset(0, 0)
            fx.setColor(QColor(255, 40, 30, 230))
            self.b_glow.setGraphicsEffect(fx)
        fx.setBlurRadius(38 if bright else 14)

    def _pause(self, paused):
        if getattr(self, "_pause_sync", False):  # 0.23.10: la pausa l'ha decisa la macchina, il pulsante la segue
            self.b_pause.setText(tr("Riprendi") if paused else tr("Pausa"))
            self.b_pause.setIcon(style.icon("play" if paused else "pause"))
            return
        self._pause_t = time.monotonic()
        if paused:
            self.ctl.feed_hold()
            self.b_pause.setText(tr("Riprendi"))
            self.b_pause.setIcon(style.icon("play"))
        else:
            self.ctl.resume()
            self.b_pause.setText(tr("Pausa"))
            self.b_pause.setIcon(style.icon("pause"))

    def set_connected(self, ok):
        for b in (self.b_start, self.b_frame, self.b_frame_more, self.b_verify, self.b_fire, self.b_air, self.b_run,
                  self.b_goto_anchor, self.b_glow):
            b.setEnabled(ok)
        self.update_running()
        if not ok:
            self.state.setText(tr("Laser non connesso: scegli la porta qui sopra e premi Connetti (Ctrl+K). "
                               "Intanto puoi disegnare, vedere l'anteprima e salvare il G-code."))
            self.state.setStyleSheet(f"color:{C['muted']}; font-weight:600;")
        elif getattr(self.ctl, "board_silent", lambda: False)():
            # 0.23.13 (rapporto 9955): collegati, ma la scheda non ha ancora risposto. Prima restava «Laser non
            # connesso» con il pulsante «Disconnetti» accanto; la riga cambia al primo stato della scheda
            self.state.setText(tr("Porta aperta: aspetto che la scheda risponda…"))
            self.state.setStyleSheet(f"color:{C['muted']}; font-weight:600;")

    # 0.23.16 (Stefano Modena, Falcon): il Contorno non è un lavoro, e mentre la testa girava lo Stop di questo pannello
    # era grigio (funzionavano solo quello in alto e Maiusc+Esc). Ora segue lo stato della scheda: Stop attivo quando
    # la testa si muove o è ferma in pausa anche fuori da un lavoro (contorno, jog, homing); Avvia, Contorno, Verifica
    # ed Esegui grigi finché si muove. Puntino e Lucciola no: si devono poter spegnere mentre si sposta la testa.
    MOVING = MOVING
    STOPPABLE = STOPPABLE

    def _board_state(self):
        return board_state(self.ctl)

    def update_running(self):
        busy = self.ctl.job_active or self.ctl.checking
        ok = self.ctl.connected
        st = self._board_state()
        # uno stato vecchio di oltre 3 s (scheda che ha smesso di rispondere) non tiene grigi Avvia e Contorno
        fresh = time.time() - float(getattr(self.ctl, "status_time", 0.0) or 0.0) < 3.0
        moving = st in self.MOVING and fresh
        self._moto = (moving, st in self.STOPPABLE)
        self.b_pause.setEnabled(ok and self.ctl.job_active)
        self.b_stop.setEnabled(ok and (busy or st in self.STOPPABLE))
        for b in (self.b_start, self.b_frame, self.b_frame_more, self.b_verify, self.b_run):
            b.setEnabled(ok and not busy and not moving)
        for b in (self.b_fire, self.b_glow):
            b.setEnabled(ok and not busy)
        if getattr(self, "_power_knob", False):  # 0.22.6 (K40): puntino e Lucciola restano spenti
            self.b_fire.setEnabled(False)
            self.b_glow.setEnabled(False)
        if getattr(self, "_beam_off", False):  # 1.0: raggio invisibile
            self.b_fire.setEnabled(False)
            self.b_glow.setEnabled(False)
        for w in (self.ov_speed, self.ov_power):
            w.setEnabled(ok)

    def _status(self, st):
        s = st.get("state", "")
        base = str(s or "").split(":")[0]
        if (base in self.MOVING, base in self.STOPPABLE) != getattr(self, "_moto", None):
            self.update_running()  # 0.23.16: la testa ha cominciato o smesso di muoversi fuori da un lavoro
        if self.ctl.job_active and self.eta.isVisible():
            self._show_eta()
        ov = st.get("ov")
        if ov and not self.ov_speed.isSliderDown():
            self.ov_speed.blockSignals(True)
            self.ov_speed.setValue(ov[0])
            self.ov_speed_l.setText(f"{ov[0]}%")
            self.ov_speed.blockSignals(False)
            self.ov_power.blockSignals(True)
            self.ov_power.setValue(ov[2])
            self.ov_power_l.setText(f"{ov[2]}%")
            self.ov_power.blockSignals(False)
        names = {"Idle": (tr("Pronta"), C["success"]), "Run": (tr("In lavoro"), C["accent_hi"]), "Hold": (tr("In pausa"), C["warn"]),
                 "Jog": (tr("In movimento"), C["accent_hi"]), "Alarm": (tr("In allarme: sblocca o fai l'homing"), C["danger"]),
                 "Home": (tr("Homing in corso"), C["accent_hi"]), "Check": (tr("Verifica in corso"), C["warn"]),
                 "Door": (tr("Porta aperta"), C["warn"])}
        if self.ctl.job_active and not self.ctl.user_paused:
            # 0.23.10 (Roberto C., Falcon A1): la macchina si mette in pausa da sola (coperchio aperto) o riparte dal
            # suo pulsante: il pulsante Pausa/Riprendi segue, così basta un clic per riprendere
            held = s.startswith("Hold") or s.startswith("Door")
            recent = time.monotonic() - getattr(self, "_pause_t", 0.0) < 1.5  # la scheda non ha ancora eseguito il clic
            if held != self.b_pause.isChecked() and (held or s == "Run") and not recent:
                self._pause_sync = True
                try:
                    self.b_pause.setChecked(held)
                finally:
                    self._pause_sync = False
        txt, col = names.get(s, (s, C["muted"]))
        from ..grbl import SIM_PORT

        if getattr(self.ctl, "port", None) == SIM_PORT and self.ctl.connected:  # 0.23.11 (rapporto A04F)
            txt += " · " + tr("simulatore: il laser vero non si muove")
            if s == "Idle":
                col = C["warn"]
        self.state.setText(f"● {txt}")
        self.state.setStyleSheet(f"color:{col}; font-weight:600;")

    def start_progress(self, kind):
        self._t0 = time.time()
        self._prog = (0, 0)
        self.progress.setValue(0)
        self.progress.show()
        self.eta.show()
        self.eta.setText(tr("Verifica del G-code nella scheda…") if kind == "check" else tr("Avvio…"))
        self.update_running()

    def _check_progress(self, done, total):
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self.eta.setText(tr("Verifica: {0}/{1} righe controllate", done, total))

    def _progress(self, done, total):
        base = max(0, int(getattr(self.ctl, "progress_base", 0) or 0))  # 0.25.0: ripresa, si continua dal punto dello Stop
        self.progress.setMaximum(max(total + base, 1))
        self.progress.setValue(done + base)
        self._prog = (done, total)
        self._show_eta()
        self.update_running()

    def cool_refresh(self, profile=None):
        """0.23.16: la riga delle pause di raffreddamento (nascosta se sono spente)."""
        from .. import raffreddamento

        if profile is None:
            profile = getattr(self.window(), "profile", None)
        txt = raffreddamento.riassunto(profile) if profile is not None else ""
        self.cool_line.setText(f"{txt} · <a href='cool'>{tr('Cambia…')}</a>" if txt else "")
        self.cool_line.setVisible(bool(txt))

    def _show_eta(self):
        """0.23.5 (Deborah K.): il tempo che manca viene dal controllo (pesato riga per riga, senza le pause, che
        scende piano invece di saltare); si aggiorna anche con i report di stato, non solo con le righe."""
        done, total = getattr(self, "_prog", (0, 0))
        if not done or not self.ctl.job_active:
            return
        el = time.time() - self._t0
        rest = self.ctl.job_time_left()
        if rest is None:
            self.eta.setText(tr("{0}/{1} righe · trascorso {2}", done, total, _hms(el)))
        else:
            txt = tr("{0}/{1} righe · trascorso {2} · restante ~{3}", done, total, _hms(el), _hms(round_left(rest)))
            n, sec = self.ctl.cool_left(rest) if hasattr(self.ctl, "cool_left") else (0, 0.0)
            if n:  # 0.23.16: il tempo che manca è senza le pause: si dice quante ne restano
                txt += " " + tr("+ {0} pause ({1})", n, _hms(sec))
            self.eta.setText(txt)

    def _finished(self, ok, msg):
        self.eta.setText(msg)
        self.b_pause.blockSignals(True)
        self.b_pause.setChecked(False)
        self.b_pause.setText(tr("Pausa"))
        self.b_pause.setIcon(style.icon("pause"))
        self.b_pause.blockSignals(False)
        self.update_running()

    def show_job(self, job, profile):
        if job is None:
            self.summary.setText("—")
            return
        if job.bounds is None:
            self.summary.setText(tr("Niente da incidere"))
            return
        b = job.bounds
        notes = list(job.warnings) + [choppy_text(c) for c in job.choppy(self.ctl.stream_baud(profile.baud))]
        w = "".join(f"<br><span style='color:{C['danger'] if 'esce' in x else C['warn']}'>⚠ {x}</span>" for x in notes)
        layers = " · ".join(f"{s.name}: {s.cut_mm / 1000:.2f} m" for s in job.layers)
        self.summary.setText(tr("Tempo stimato <b>{0}</b> · {1} righe G-code<br>Ingombro {2:.1f} × {3:.1f} mm, da X{4:.1f} Y{5:.1f}<br><span style='color:{6}'>{7}</span>{8}", _hms(job.seconds), len(job.lines), b.width(), b.height(), b.left(), b.top(), C['muted'], layers, w))


OVERRIDE_TIP = {
    "feed": lambda: tr("Cambia la velocità del lavoro in corso, dal 10% al 200%. Sotto il 100% funziona sempre; sopra, "
                       "la scheda non supera la velocità massima degli assi ($110/$111) e sui tratti corti (foto, testi "
                       "piccoli) le accelerazioni ($120/$121) la tengono comunque più bassa."),
    "power": lambda: tr("Cambia la potenza del lavoro in corso, dal 10% al 200%. Sotto il 100% funziona sempre; sopra, "
                        "la scheda non supera la sua potenza massima ($30): un livello già al 100% non può salire."),
}


def override_note(kind, pct, layers, profile):
    """Sopra il 100%: spiega perché la scheda non può salire tanto quanto chiesto (GRBL limita gli override a
    $110/$111 per la velocità e a $30 per la potenza). '' se non c'è niente da dire."""
    if pct <= 100 or profile is None:
        return ""
    layers = [l for l in layers or () if getattr(l, "speed", 0) > 0]
    if not layers:
        return ""
    if kind == "power":
        top = max(l.power for l in layers)
        if top <= 0 or top * pct / 100.0 <= 100.0:
            return ""
        if top >= 100:
            return tr("Potenza: il lavoro è già al 100%, il massimo della scheda ($30 = {0:g}): sopra il 100% non può "
                      "salire.", profile.s_max)
        return tr("Potenza: il livello più forte è al {0:g}%, quindi la scheda sale al massimo del {1:.0f}% ($30 = {2:g} "
                  "è il suo tetto).", top, 10000.0 / top, profile.s_max)
    vmax = min(profile.max_rate_x, profile.max_rate_y)
    fast = max(l.speed for l in layers)
    if fast <= 0 or fast * pct / 100.0 <= vmax:
        return tr("Velocità: sui tratti corti (foto, testi piccoli) le accelerazioni della scheda ($120/$121) possono "
                  "tenere la testa più lenta di quanto chiesto.") if any(l.mode == "image" for l in layers) else ""
    return tr("Velocità: la scheda non va oltre {0:g} mm/min ($110/$111): il livello a {1:g} mm/min sale al massimo del "
              "{2:.0f}%.", vmax, fast, max(100.0, vmax * 100.0 / fast))


def choppy_text(c):
    """Avviso per un livello di foto che a quella velocità può andare a scatti (GcodeJob.choppy)."""
    label, speed, vmax, k = c
    return tr("{0}: foto con punti molto fitti, a {1:g} mm/min la porta non manda i comandi abbastanza in fretta "
              "(circa {2:g} mm/min al massimo): la testa può andare a scatti", label, speed, round(vmax, -2))


def _hms(sec):
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class MovePanel(QWidget):
    goto_bed = Signal(float, float)

    def _home(self, *_):
        """0.23.11: homing chiesto dall'utente: passa dalla finestra principale (parcheggio dopo l'homing)."""
        w = self.window()
        f = getattr(w, "home_user", None)
        if callable(f):
            f()
        else:
            self.ctl.home()

    def __init__(self, ctl, settings: QSettings, get_profile, get_head):
        super().__init__()
        self.ctl = ctl
        self.qs = settings
        self.get_profile = get_profile
        self.get_head = get_head
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 6)
        v.setSpacing(5)
        # 0.19.5: frecce (con Puntino e Lucciola al centro) o joystick, uguali in Stampa e taglia (jogpad.py)
        from .jogpad import JogPad

        self.feed = units.SpeedSpin(100, 36000, 3000, 500)
        self.feed.setValue(impostazioni.numero(self.qs, "jog_feed", 3000, 100, 36000))  # 0.23.12 (N3)
        self.feed.valueChanged.connect(lambda x: self.qs.setValue("jog_feed", x))
        self.pad = JogPad(ctl, settings, get_profile, get_head, self.feed.value)
        self.jog_buttons = self.pad.jog_buttons
        self.steps = self.pad.steps
        self.cont = self.pad.cont
        top = QHBoxLayout()
        top.addWidget(self.pad.stack, 0, Qt.AlignTop)
        side = QVBoxLayout()
        self.b_home = _btn(tr("Homing"), "home", tip=tr("Ciclo di homing ($H)"))
        self.b_home.clicked.connect(lambda *_: self._home())
        self.b_unlock = _btn(tr("Sblocca"), "unlock", tip=tr("Sblocca dopo un allarme ($X)"))
        self.b_unlock.clicked.connect(self.ctl.unlock)
        # 0.19.5: era nella casella centrale della croce (ora Puntino e Lucciola)
        self.b_goto0 = _btn(tr("Vai a X0 Y0"), "origin", tip=tr("Vai all'origine di lavoro (X0 Y0)"))
        self.b_goto0.clicked.connect(lambda: self.ctl.go_to_origin(self.feed.value()))
        self.b_origin = _btn(tr("Origine qui"), "origin", tip=tr("La posizione attuale diventa l'origine utente (X0 Y0)"))
        self.b_origin.clicked.connect(self.ctl.set_work_origin)
        self.b_clear = _btn(tr("Togli origine"), "x", tip=tr("Origine utente = origine macchina"))
        self.b_clear.clicked.connect(lambda: self.ctl.send_line("G10 L2 P1 X0 Y0"))
        for b in (self.b_home, self.b_unlock, self.b_goto0, self.b_origin, self.b_clear):
            side.addWidget(b)
        # 0.21.2: joystick fisico (G13, pad, joystick USB): sotto «Togli origine», come chiesto da Ale
        from .joystick_fisico import PhysicalJoystick, PhysicalJoystickBox

        self.pjoy = PhysicalJoystick(ctl, settings, get_profile, get_head, self.feed.value,
                                     {"step_up": lambda: self._step_by(+1), "step_down": lambda: self._step_by(-1),
                                      "z_up": lambda: self._jog_z(+1), "z_down": lambda: self._jog_z(-1),
                                      "home": self._home,
                                      "goto0": lambda: self.ctl.go_to_origin(self.feed.value())},
                                     self, user_busy=self._user_jogging)
        self.pjoy_box = PhysicalJoystickBox(self.pjoy)
        side.addWidget(self.pjoy_box)
        side.addStretch(1)
        top.addLayout(side)
        top.addStretch(1)
        v.addLayout(top)
        v.addWidget(self.pad)  # sotto la croce: interruttore Frecce | Joystick, passi e «Continuo»
        # 0.17.12: asse Z motorizzato e autofocus (si vede solo se il profilo ha l'asse Z)
        self.z_box = QWidget()
        zr = QHBoxLayout(self.z_box)
        zr.setContentsMargins(0, 0, 0, 0)
        zr.addWidget(QLabel("Z"))
        self.b_zup = QToolButton()
        self.b_zup.setText("▲")
        self.b_zup.setToolTip(tr("Asse Z: su del passo scelto"))
        self.b_zdown = QToolButton()
        self.b_zdown.setText("▼")
        self.b_zdown.setToolTip(tr("Asse Z: giù del passo scelto"))
        self.b_zup.clicked.connect(lambda: self._jog_z(+1))
        self.b_zdown.clicked.connect(lambda: self._jog_z(-1))
        self.b_af = _btn(tr("Autofocus"), "verify", tip=tr("Autofocus con la sonda: la testa tocca il materiale e si "
                                                           "porta alla distanza di fuoco (Laser → Configurazione della macchina → Asse Z e autofocus)"))
        self.b_af.clicked.connect(self._autofocus)
        for w in (self.b_zup, self.b_zdown, self.b_af):
            zr.addWidget(w)
        zr.addStretch(1)
        v.addWidget(self.z_box)
        self.z_box.setVisible(bool(getattr(self.get_profile(), "z_motor", False)))
        self.ctl.status_changed.connect(self._z_visible)
        v.addWidget(row(QLabel(tr("Velocità jog")), self.feed))
        v.addWidget(section(tr("Vai a")))
        self.gx = NumField(0, 2, 1, "", 74, 0)
        self.gy = NumField(0, 2, 1, "", 74, 0)
        b_go = _btn(tr("Vai"), "position")
        b_go.clicked.connect(lambda: self.goto_bed.emit(self.gx.value(), self.gy.value()))
        v.addWidget(row(QLabel("X"), self.gx, QLabel("Y"), self.gy, b_go))
        v.addWidget(section(tr("Posizioni salvate")))
        self.saved = QListWidget()
        self.saved.setFixedHeight(110)
        self.saved.itemDoubleClicked.connect(self._go_saved)
        v.addWidget(self.saved)
        b_add = _btn(tr("Salva qui"), "plus")
        b_add.clicked.connect(self._add_saved)
        b_go2 = _btn(tr("Vai"), "position")
        b_go2.clicked.connect(lambda: self._go_saved(self.saved.currentItem()))
        b_del = _btn(tr("Elimina"), "delete")
        b_del.clicked.connect(self._del_saved)
        v.addWidget(row(b_add, b_go2, b_del))
        # 0.23.5: macro, pulsanti personali con poche righe di G-code (idea di Mauro D.)
        from .macro_ui import MacroBox

        v.addWidget(section(tr("Macro")))
        self.macros = MacroBox(ctl, settings, self)
        v.addWidget(self.macros)
        hint = QLabel(tr("Sulla tela: frecce = jog del passo scelto quando nessun oggetto è selezionato · "
                      "doppio clic con lo strumento «Posiziona laser» porta la testa lì."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        v.addWidget(hint)
        v.addStretch(1)
        self._load_saved()
        self.set_connected(False)

    def step(self):
        return self.pad.step()

    def _step_by(self, d):
        """0.21.2 (joystick fisico): passo più grande (+1) o più piccolo (-1)."""
        from .jogpad import STEPS

        cur = self.pad.step()
        i = min(range(len(STEPS)), key=lambda k: abs(STEPS[k] - cur))
        self.pad.set_step(STEPS[max(0, min(len(STEPS) - 1, i + d))])

    def _user_jogging(self):
        """0.21.2: frecce, tastiera o joystick sullo schermo in uso: hanno la precedenza sulla levetta vera."""
        recent = time.monotonic() - max(self.pad._jog_sent, getattr(self, "kb_jog_t", -1e9)) < 0.30
        return self.pad.joy.active or self.pad.pad.pressed or recent

    def _step(self, s, btn):
        self.pad._step(s, btn)

    def _jog_press(self, dx, dy):
        self.pad.jog_press(dx, dy)

    def _jog_release(self):
        self.pad.jog_release()

    def set_connected(self, ok):
        for w in [self.b_home, self.b_unlock, self.b_goto0, self.b_origin, self.b_clear, self.b_zup, self.b_zdown,
                  self.b_af]:
            w.setEnabled(ok)
        self.pad.set_connected(ok)
        self.macros.set_connected(ok)
        self._z_visible()  # 0.22.6: le frecce della Z restano spente con il rotativo sulla Z

    def _z_visible(self, *_):
        p = self.get_profile()
        z = bool(getattr(p, "z_motor", False))
        if self.z_box.isHidden() == z:
            self.z_box.setVisible(z)
        af = bool(getattr(p, "af_probe", False))
        if self.b_af.isHidden() == af:
            self.b_af.setVisible(af)
        # 0.22.6: con il rotativo sul motore della Z frecce della Z e autofocus restano visibili ma spenti, e lo dicono
        rz = bool(getattr(self.ctl, "rotary_z", False))
        why = tr("Il rotativo è sul motore della Z: spegnilo (Laser → Rotativo) per usare la Z") if rz else ""
        for w, tip in ((self.b_zup, "_tip_zup"), (self.b_zdown, "_tip_zdown"), (self.b_af, "_tip_af")):
            if not hasattr(self, tip):
                setattr(self, tip, w.toolTip())
            w.setEnabled(self.ctl.connected and not rz)
            w.setToolTip(why or getattr(self, tip))

    def _jog_z(self, sign):
        if not self.ctl.connected:
            return
        rate = 300.0
        try:
            rate = float(self.ctl.board_settings.get(112, rate))
        except (TypeError, ValueError):
            pass
        self.ctl.jog_z(sign * min(self.step(), 10.0), min(rate, 1000.0))

    def _autofocus(self):
        p = self.get_profile()
        self.ctl.autofocus(p.af_distance, p.af_travel, p.af_feed, p.af_slow, p.af_toward_minus)

    # posizioni salvate
    def _load_saved(self):
        self.saved.clear()
        # 0.23.12 (N3): voci rovinate (non un elenco, senza nome, coordinate non numeriche) si scartano
        for d in impostazioni.elenco_json(self.qs, "saved_positions", _posizione_buona):
            it = QListWidgetItem(f"{d['name']}   X{d['x']:.1f} Y{d['y']:.1f}")
            it.setData(Qt.UserRole, d)
            self.saved.addItem(it)

    def _store(self):
        data = [self.saved.item(i).data(Qt.UserRole) for i in range(self.saved.count())]
        self.qs.setValue("saved_positions", json.dumps(data))

    def _add_saved(self):
        p = self.get_head()
        if p is None:
            return
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, tr("Salva posizione"), tr("Nome della posizione:"), text=tr("Posizione {0}", self.saved.count() + 1))
        if not ok:
            return
        d = {"name": name or tr("Posizione"), "x": p.x(), "y": p.y()}
        it = QListWidgetItem(f"{d['name']}   X{d['x']:.1f} Y{d['y']:.1f}")
        it.setData(Qt.UserRole, d)
        self.saved.addItem(it)
        self._store()

    def _go_saved(self, it):
        if it is None:
            return
        d = it.data(Qt.UserRole)
        self.goto_bed.emit(d["x"], d["y"])

    def _del_saved(self):
        r = self.saved.currentRow()
        if r >= 0:
            self.saved.takeItem(r)
            self._store()


def _posizione_buona(d):
    """Una posizione salvata: nome di testo, x e y numeri finiti. -> la voce ripulita, o None."""
    import math

    if not isinstance(d, dict) or isinstance(d.get("x"), bool) or isinstance(d.get("y"), bool):
        return None
    x, y = float(d["x"]), float(d["y"])
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    nome = d.get("name")
    return {**d, "name": nome if isinstance(nome, str) and nome else tr("Posizione"), "x": x, "y": y}


def confirm_glow(parent, pct):
    """Avviso alla prima accensione della Lucciola in ogni sessione."""
    if os.environ.get("FLC_NO_DIALOGS"):
        return True
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(tr("Lucciola: il laser resta acceso"))
    box.setTextFormat(Qt.RichText)
    box.setText(tr(
        "<b>Stai per lasciare il laser acceso al {0:g}% della potenza.</b><br><br>"
        "È poco, ma è sempre un laser: il raggio e i suoi riflessi sono pericolosi per gli occhi e, fermo a lungo "
        "nello stesso punto, può segnare o scaldare carta e materiali scuri.<br><br>"
        "• <b>Occhiali protettivi</b> per {2}, per tutti i presenti.<br>"
        "• <b>Resta vicino alla macchina e tienila d'occhio</b> per tutto il tempo: non allontanarti.<br>"
        "• Niente di infiammabile sotto il raggio; non puntarlo su superfici lucide.<br>"
        "• Si spegne da solo dopo {1:g} minuti se la testa resta ferma, e quando parte un lavoro. Per spegnerlo "
        "prima premi di nuovo il pulsante.", pct, GLOW_S / 60.0, occhiali.per()))
    yes = box.addButton(tr("Accendi"), QMessageBox.AcceptRole)
    box.addButton(tr("Annulla"), QMessageBox.RejectRole)
    box.setDefaultButton(box.buttons()[-1])
    box.exec()
    return box.clickedButton() is yes


def confirm_high_pointer(parent, pct):
    """Avviso quando il puntino supera il 5%: oltre quella soglia non è più solo una luce di riferimento."""
    if os.environ.get("FLC_NO_DIALOGS"):
        return True
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(tr("Puntino oltre il 5%"))
    box.setTextFormat(Qt.RichText)
    box.setText(tr(
        "<b>Stai portando il puntino al {0:g}% della potenza del laser.</b><br><br>"
        "Fino al 5% il puntino serve solo a vedere dove si trova la testa. Più in alto il raggio <b>segna, brucia e "
        "può incendiare</b> legno, carta, cartone e tessuti anche in pochi secondi, e la luce riflessa è più "
        "pericolosa per gli occhi.<br><br>"
        "• Occhiali protettivi per {1} per tutti i presenti.<br>"
        "• Tieni premuto solo il tempo che serve: si spegne comunque da solo dopo 20 secondi.<br>"
        "• Punta su uno scarto o su una zona che verrà incisa, mai sul pezzo finito.<br>"
        "• Anche il <i>Contorno con il puntino</i> userà questa potenza e potrebbe lasciare il segno del "
        "rettangolo.<br><br>"
        "Vuoi davvero usare il {0:g}%?", pct, occhiali.per()))
    yes = box.addButton(tr("Sì, uso il {0:g}%", pct), QMessageBox.AcceptRole)
    box.addButton(tr("No, resto al 5%"), QMessageBox.RejectRole)
    box.setDefaultButton(box.buttons()[-1])
    box.exec()
    return box.clickedButton() is yes


class PointerDialog(QDialog):
    """Trova la potenza del puntino: il B1 non ha un puntatore rosso, il puntino è il laser blu al minimo."""

    def __init__(self, ctl, pct, s_max, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Regola il puntino"))
        self.ctl, self.s_max = ctl, s_max
        self.pct = max(0.1, min(POINTER_MAX, pct))
        self.on = False
        self.setMinimumWidth(440)
        self.auto_off = QTimer(self)
        self.auto_off.setSingleShot(True)
        self.auto_off.setInterval(19500)  # la scheda lo spegne a 20 s: il pulsante si allinea
        self.auto_off.timeout.connect(lambda: self.b_on.setChecked(False))
        v = QVBoxLayout(self)
        txt = QLabel(
            tr("Molti laser a diodo non hanno un puntatore rosso: il puntino è il laser blu a potenza minima. Sotto "
            "una certa potenza il diodo resta spento, sopra comincia a segnare il materiale (oltre il 5% FreeLaserCut "
            "chiede conferma).<br><br>"
            "1. Indossa gli <b>occhiali per {0}</b>.<br>"
            "2. Metti sotto la testa uno scarto di legno o di cartone.<br>"
            "3. Premi <b>Accendi</b> e alza con <b>+</b> finché vedi bene il puntino. Se lascia un segno, abbassa.", occhiali.per()))
        txt.setWordWrap(True)
        txt.setTextFormat(Qt.RichText)
        v.addWidget(txt)
        self.val = QLabel("")
        self.val.setAlignment(Qt.AlignCenter)
        self.val.setStyleSheet(fontscale.css("font-size: 26pt; font-weight: 700;"))
        self.val.setFont(style.mono_font(26))
        minus = _btn("−")
        plus = _btn("+")
        minus.setAutoRepeat(True)
        plus.setAutoRepeat(True)
        minus.clicked.connect(lambda: self._step(-0.1))
        plus.clicked.connect(lambda: self._step(0.1))
        v.addWidget(row(minus, self.val, plus))
        self.b_on = _btn(tr("Accendi"), "fire", "primary", checkable=True)
        self.b_on.toggled.connect(self._toggle)
        v.addWidget(self.b_on)
        note = QLabel(tr("Si spegne da solo dopo 20 secondi e quando chiudi questa finestra."))
        note.setObjectName("muted")
        note.setWordWrap(True)
        v.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Usa questo valore"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Annulla"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self._show()

    def _show(self):
        self.val.setText(f"{self.pct:.1f} %")

    def _step(self, d):
        new = round(max(0.1, min(POINTER_MAX, self.pct + d)), 1)
        if new > POINTER_WARN >= self.pct:
            was_on = self.on
            if was_on:  # durante la domanda il laser resta spento
                self.b_on.setChecked(False)
            if not confirm_high_pointer(self, new):
                return
        self.pct = new
        self._show()
        if self.on:
            self.ctl.fire(True, self.pct, s_max=self.s_max)
            self.auto_off.start()

    def _toggle(self, on):
        self.on = on
        if on:
            self.auto_off.start()
        else:
            self.auto_off.stop()
        self.b_on.setText(tr("Spegni") if on else tr("Accendi"))
        self.ctl.fire(on, self.pct, s_max=self.s_max)

    def done(self, r):
        if self.on:
            self.ctl.fire(False)
            self.on = False
        super().done(r)
