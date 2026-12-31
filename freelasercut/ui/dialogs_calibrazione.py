# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.9 (Ale, 30/11/2026): «Calibrazione delle telecamere», una finestra sola con due aree ben definite.

Ale: «quando apro la calibrazione io stesso ho qualche difficoltà a capire quale funzione calibra quale delle due
camere… divisa in due: una parte per la telecamera in testa e una per quella superiore… selezioni graduali, una alla
volta… i link che ci sono sotto Camera devono rimanere». Schizzo approvato il 30/11 («perfetto»).

Questa finestra non calibra niente da sola: mette in ordine, a passi numerati, i comandi che esistono già
(head_camera_ui.HeadCameraCard per la camera della testa, camera_panel.CameraPanel per quella dall'alto) e ne mostra lo
stato. Un passo si apre quando quello prima è fatto; i comandi «di fino» restano chiusi finché non li apri.
Ordine consigliato (Ale, 27/11): prima la camera della testa, poi quella dall'alto."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QRadioButton, QToolButton, QVBoxLayout, QWidget,
)

from freelasercut.i18n import tr

FATTO, ORA, DOPO = "fatto", "ora", "dopo"

# 0.23.18 (studio del Falcon A1 e A1 Pro, 17/12): le Creality chiuse con la camera nel coperchio. Aree dei manuali
# Creality: A1 10 W 381 × 305 mm (manuale V1.1, specifiche), A1 Pro 358 × 268 mm (manuale p. 14, FAQ del wiki).
CREALITY_CHIUSE = {"A1": ("Creality Falcon A1 10W", "CV40-MASTER", (381.0, 305.0)),
                   "A1 Pro": ("Creality Falcon A1 Pro 20W", "A1 PRO LASER MASTER", (358.0, 268.0))}
AREA_TOLL = 6.0  # mm: la scheda dell'A1 Pro dichiara 363 × 273, il manuale 358 × 268


def creality_chiusa(profile, ctl=None):
    """"A1", "A1 Pro" o None. Dal modello del profilo oppure dalla scheda letta: chi rinomina il profilo perde il modello
    (riesame del 14/12, punto 3), il nome della scheda resta."""
    model = str(getattr(profile, "model", "") or "")
    for kind, (name, _board, _area) in CREALITY_CHIUSE.items():
        if model == name:
            return kind
    testo = " ".join([str(getattr(profile, k, "") or "") for k in ("board", "vendor_fw", "firmware")]
                     + [str(x) for x in (getattr(ctl, "board_info", None) or [])]).upper()
    if CREALITY_CHIUSE["A1 Pro"][1] in testo:
        return "A1 Pro"
    if CREALITY_CHIUSE["A1"][1] in testo:
        return "A1"
    return None


def nota_creality(kind, profile):
    """(testo, area diversa) del promemoria in cima alla parte «telecamera dall'alto». Solo testo: la calibrazione non
    cambia. Fonti: wiki Creality (laser che non emette, FAQ A1 Pro, calibrazione della camera), manuali A1 e A1 Pro."""
    ax, ay = CREALITY_CHIUSE[kind][2]
    bx, by = float(getattr(profile, "bed_x", 0) or 0), float(getattr(profile, "bed_y", 0) or 0)
    diversa = abs(bx - ax) > AREA_TOLL or abs(by - ay) > AREA_TOLL
    righe = [tr("<b>Creality Falcon {0}: prima di calibrare</b>", kind),
             "• " + tr("coperchio e sportello chiusi: a macchina aperta il laser non si accende e i dischi non vengono;"),
             "• " + tr("sotto, un cartone o un legno a tinta unita sopra il nido d'ape;")]
    if kind == "A1 Pro":
        righe.append("• " + tr("niente luci forti dentro la macchina: possono far scattare l'allarme fiamma;"))
        righe.append("• " + tr("messa a fuoco con l'autofocus della macchina, sul cartoncino;"))
    else:
        righe.append("• " + tr("niente luci forti dentro la macchina;"))
    righe.append("• " + tr("area del profilo {0:g} × {1:g} mm; quella del modello è {2:g} × {3:g} mm.", bx, by, ax, ay))
    if diversa:
        righe.append("<b>" + tr("L'area del profilo è diversa da quella del modello: controllala nella scheda Macchina "
                                "prima di calibrare.") + "</b>")
    return "<br>".join(righe), diversa


class Passo(QWidget):
    """Un passo numerato: pallino (numero o ✓), titolo, riga di stato e il contenuto sotto."""

    def __init__(self, numero, titolo):
        super().__init__()
        from ..theme import C

        self.C = C
        self.numero = str(numero)
        g = QGridLayout(self)
        g.setContentsMargins(0, 6, 0, 6)
        g.setHorizontalSpacing(10)
        self.pallino = QLabel(self.numero)
        self.pallino.setFixedSize(22, 22)
        self.pallino.setAlignment(Qt.AlignCenter)
        g.addWidget(self.pallino, 0, 0, Qt.AlignTop)
        self.titolo = QLabel(titolo)
        self.titolo.setStyleSheet("font-weight:600;")
        g.addWidget(self.titolo, 0, 1)
        self.nota = QLabel("")
        self.nota.setWordWrap(True)
        self.nota.setStyleSheet(f"color:{C['muted']};")
        g.addWidget(self.nota, 1, 1)
        self.corpo = QVBoxLayout()
        self.corpo.setContentsMargins(0, 4, 0, 0)
        g.addLayout(self.corpo, 2, 1)
        g.setColumnStretch(1, 1)
        self.stato = None
        self.imposta(DOPO)

    def imposta(self, stato, nota=None):
        if nota is not None and self.nota.text() != nota:
            self.nota.setText(nota)
        self.nota.setVisible(bool(self.nota.text()))
        if stato == self.stato:
            return
        self.stato = stato
        C = self.C
        if stato == FATTO:
            self.pallino.setText("✓")
            st = f"background:{C['success']}; color:white; border-radius:11px;"
        elif stato == ORA:
            self.pallino.setText(self.numero)
            st = f"background:{C['accent']}; color:white; border-radius:11px;"
        else:
            self.pallino.setText(self.numero)
            st = f"background:{C['border']}; color:{C['muted']}; border-radius:11px;"
        self.pallino.setStyleSheet(st)

    def apri(self, on):
        """Il contenuto si usa solo dal passo attuale in poi (i passi fatti restano usabili per rifare)."""
        for w in self.findChildren(QWidget):
            if w is not self.pallino and w is not self.titolo and w is not self.nota:
                w.setEnabled(on)


class Fino(QWidget):
    """«Regolazioni di fino», chiuse finché non le apri."""

    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 0)
        self.bottone = QToolButton()
        self.bottone.setText(tr("Regolazioni di fino"))
        self.bottone.setCheckable(True)
        self.bottone.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.bottone.setArrowType(Qt.RightArrow)
        self.bottone.setAutoRaise(True)
        self.bottone.toggled.connect(self._apri)
        v.addWidget(self.bottone)
        self.dentro = QWidget()
        self.lay = QVBoxLayout(self.dentro)
        self.lay.setContentsMargins(22, 0, 0, 0)
        self.dentro.hide()
        v.addWidget(self.dentro)

    def _apri(self, on):
        self.bottone.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.dentro.setVisible(on)


def _copia_voci(da, a):
    """Le voci di una tendina in un'altra (testo, dato, icona), se sono cambiate; poi la stessa scelta."""
    voci = [(da.itemText(i), da.itemData(i)) for i in range(da.count())]
    if voci != [(a.itemText(i), a.itemData(i)) for i in range(a.count())]:
        a.blockSignals(True)
        a.clear()
        for i in range(da.count()):
            a.addItem(da.itemIcon(i), da.itemText(i), da.itemData(i))
        a.blockSignals(False)
    if a.currentIndex() != da.currentIndex():
        a.blockSignals(True)
        a.setCurrentIndex(da.currentIndex())
        a.blockSignals(False)


class CalibrazioneCamere(QDialog):
    """La finestra. area: "testa" o "alto" porta in primo piano quella colonna (dai pulsanti di oggi)."""

    def __init__(self, win, area=None):
        super().__init__(win)
        from ..app import card, muted
        from ..theme import C

        self.win = win
        self.panel = win.camera
        self.card = win.camera.head
        self.C = C
        self.setWindowTitle(tr("Calibrazione delle telecamere"))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(760)
        v = QVBoxLayout(self)
        v.addWidget(muted(tr("Ordine consigliato: prima la telecamera in testa, poi quella dall'alto.")))
        cols = QHBoxLayout()
        v.addLayout(cols, 1)

        # ------------------------------------------------------------ 1 · telecamera in testa
        box_t, lt = card(tr("1 · Telecamera in testa"))
        self.box_testa = box_t
        self.stato_testa = QLabel("")
        self.stato_testa.setWordWrap(True)
        lt.addWidget(self.stato_testa)
        self.t1 = Passo(1, tr("Quale camera"))
        r = QHBoxLayout()
        self.combo_testa = QComboBox()
        self.combo_testa.activated.connect(self._scegli_testa)
        r.addWidget(self.combo_testa, 1)
        cerca = QToolButton()
        cerca.setText("⟳")
        cerca.setToolTip(tr("Cerca di nuovo le telecamere USB"))
        cerca.clicked.connect(lambda: self.panel.search(manual=True))
        r.addWidget(cerca)
        self.t1.corpo.addLayout(r)
        lt.addWidget(self.t1)
        self.t2 = Passo(2, tr("Calibra"))
        self.b_cal_testa = QPushButton(tr("Calibra…"))
        self.b_cal_testa.setObjectName("primary")
        self.b_cal_testa.clicked.connect(lambda: self.card.open_window(calibrate=True))
        self.t2.corpo.addWidget(self.b_cal_testa)
        lt.addWidget(self.t2)
        self.t3 = Passo(3, tr("Controlla"))
        r = QHBoxLayout()
        self.b_controlla = QPushButton(tr("Controlla"))
        self.b_controlla.setToolTip(tr("La camera guarda il punto del laser da più posizioni, a laser spento (circa 10 s)"))
        self.b_controlla.clicked.connect(lambda: self.card.check_calibration())
        self.b_puntino = QPushButton(tr("Con un puntino"))
        self.b_puntino.setToolTip(tr("Incide un puntino su uno scarto e lo guarda con la camera"))
        self.b_puntino.clicked.connect(lambda: self.card.check_calibration(dot=True))
        r.addWidget(self.b_controlla)
        r.addWidget(self.b_puntino)
        r.addStretch(1)
        self.t3.corpo.addLayout(r)
        lt.addWidget(self.t3)
        self.fino_testa = Fino()
        b = QPushButton(tr("Vista della testa…"))
        b.clicked.connect(lambda: self.card.open_window())
        self.fino_testa.lay.addWidget(b)
        b = QPushButton(tr("Allinea la foto della camera del piano"))
        b.setToolTip(tr("Corregge la foto della camera dall'alto con i punti misurati dalla camera della testa"))
        b.clicked.connect(lambda: self.card.align_bed_photo())
        self.fino_testa.lay.addWidget(b)
        lt.addWidget(self.fino_testa)
        lt.addStretch(1)
        cols.addWidget(box_t, 1)

        # ------------------------------------------------------------ 2 · telecamera dall'alto
        box_a, la = card(tr("2 · Telecamera dall'alto"))
        self.box_alto = box_a
        self.stato_alto = QLabel("")
        self.stato_alto.setWordWrap(True)
        la.addWidget(self.stato_alto)
        # 0.23.18: promemoria per i Creality Falcon A1 e A1 Pro (visibile solo per loro)
        self.creality = QFrame()
        self.creality.setObjectName("creality_nota")
        cv = QVBoxLayout(self.creality)
        cv.setContentsMargins(8, 6, 8, 6)
        self.creality_txt = QLabel("")
        self.creality_txt.setTextFormat(Qt.RichText)
        self.creality_txt.setWordWrap(True)
        cv.addWidget(self.creality_txt)
        self.b_creality_area = QPushButton(tr("Apri la scheda Macchina"))
        self.b_creality_area.clicked.connect(lambda: self.win.show_machine_panel())
        cv.addWidget(self.b_creality_area, 0, Qt.AlignLeft)
        self.creality.setStyleSheet(f"QFrame#creality_nota {{ border: 1px solid {C['border']}; border-radius: 6px; }}")
        self.creality.setVisible(False)
        la.addWidget(self.creality)
        self.a1 = Passo(1, tr("Quale telecamera"))
        r = QHBoxLayout()
        self.combo_alto = QComboBox()
        self.combo_alto.activated.connect(self._scegli_alto)
        r.addWidget(self.combo_alto, 1)
        cerca = QToolButton()
        cerca.setText("⟳")
        cerca.setToolTip(tr("Cerca di nuovo le telecamere USB"))
        cerca.clicked.connect(lambda: self.panel.search(manual=True))
        r.addWidget(cerca)
        self.a1.corpo.addLayout(r)
        la.addWidget(self.a1)
        self.a2 = Passo(2, tr("Come vuoi calibrarla?"))
        self.metodi = QButtonGroup(self)
        for i in range(self.panel.method.count()):
            rb = QRadioButton(self.panel.method.itemText(i))
            tip = self.panel.method.itemData(i, Qt.ToolTipRole)
            if tip:
                rb.setToolTip(tip)
            self.metodi.addButton(rb, i)
            self.a2.corpo.addWidget(rb)
        self.metodi.idClicked.connect(self._scegli_metodo)
        la.addWidget(self.a2)
        self.a3 = Passo(3, tr("Avvia"))
        r = QHBoxLayout()
        self.b_cal_alto = QPushButton(tr("Calibra"))
        self.b_cal_alto.setObjectName("primary")
        self.b_cal_alto.clicked.connect(self._calibra_alto)
        self.b_annulla = QPushButton(tr("Annulla"))
        self.b_annulla.setObjectName("danger")
        self.b_annulla.clicked.connect(lambda: self.panel.cancel_calibration())
        r.addWidget(self.b_cal_alto, 1)
        r.addWidget(self.b_annulla)
        self.a3.corpo.addLayout(r)
        self.barra = QProgressBar()
        self.a3.corpo.addWidget(self.barra)
        self.testo_cal = QLabel("")
        self.testo_cal.setWordWrap(True)
        self.testo_cal.setStyleSheet(f"color:{C['muted']};")
        self.a3.corpo.addWidget(self.testo_cal)
        la.addWidget(self.a3)
        self.a4 = Passo(4, tr("Controlla"))
        self.chk_foto = QCheckBox(tr("Mostra la foto sotto il piano di lavoro (aggiornata dal vivo)"))
        self.chk_foto.clicked.connect(lambda on: self.panel.chk_live.setChecked(on))
        self.a4.corpo.addWidget(self.chk_foto)
        self.a4.corpo.addWidget(muted(tr("Con la foto attiva, fai doppio clic sul tuo pezzo: la testa va esattamente lì.")))
        la.addWidget(self.a4)
        self.fino_alto = Fino()
        b = QPushButton(tr("Metti i punti a mano sui dischi incisi…"))
        b.setToolTip(self.panel.btn_manual.toolTip())
        b.clicked.connect(lambda: self.panel.manual_points())
        self.fino_alto.lay.addWidget(b)
        self.chk_corr = QCheckBox(tr("Correzione dalla camera della testa"))
        self.chk_corr.setToolTip(self.panel.chk_align.toolTip())
        self.chk_corr.clicked.connect(lambda on: self.panel.chk_align.setChecked(on))
        self.fino_alto.lay.addWidget(self.chk_corr)
        la.addWidget(self.fino_alto)
        la.addStretch(1)
        cols.addWidget(box_a, 1)

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.close)
        v.addWidget(bb)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.aggiorna)
        self.timer.start(400)
        self.aggiorna()
        self.mostra(area)

    # ---------------------------------------------------------------- scelte
    def _scegli_testa(self, i):
        c = self.card.combo
        c.setCurrentIndex(i)
        self.card._chosen(i)
        self.aggiorna()

    def _scegli_alto(self, i):
        self.panel.combo.setCurrentIndex(i)
        self.panel._remember_choice(i)
        self.aggiorna()

    def _scegli_metodo(self, i):
        self.panel.method.setCurrentIndex(i)
        self.aggiorna()

    def metodo(self):
        return self.panel.method.currentData()

    def _niente_puntino(self):
        """1.0: con questo laser il puntino non parte (raggio invisibile o potenza dalla manopola)."""
        from .. import camera as camera_mod

        return camera_mod.puntino_vietato(self.panel.win.profile)

    def _calibra_alto(self):
        if self.metodo() == "raw":  # «senza calibrazione»: niente da avviare, basta mostrare la foto
            self.panel.chk_live.setChecked(True)
        else:
            self.panel.calibrate()
        self.aggiorna()

    def mostra(self, area):
        """Porta l'attenzione sulla colonna chiesta (dai pulsanti della scheda Camera o della camera della testa)."""
        self.area = area if area in ("testa", "alto") else None
        if self.area is not None:
            (self.combo_testa if self.area == "testa" else self.combo_alto).setFocus()

    # ---------------------------------------------------------------- stato
    def _colore(self, label, sorgente):
        label.setText(sorgente.text())
        label.setStyleSheet(sorgente.styleSheet())

    def stato(self):
        """Lo stato delle due colonne, senza toccare la finestra (serve anche alle prove)."""
        k, p = self.card, self.panel
        testa_cam = k.src is not None
        testa_cal = k.model is not None and getattr(k, "model_ok", True)
        alto_cam = p.src is not None
        alto_raw = p.is_raw()
        alto_cal = p.model is not None or alto_raw
        return dict(testa_cam=testa_cam, testa_cal=testa_cal, testa_occupata=k.busy(), alto_cam=alto_cam,
                    alto_cal=alto_cal, alto_raw=alto_raw, alto_occupata=p.autocam is not None,
                    collegato=bool(getattr(p.ctl, "connected", False)), telefono=p.is_phone())

    def _nota_creality(self):
        kind = creality_chiusa(self.win.profile, getattr(self.win, "ctl", None))
        if kind is None:
            self.creality.setVisible(False)
            return
        testo, diversa = nota_creality(kind, self.win.profile)
        if self.creality_txt.text() != testo:
            self.creality_txt.setText(testo)
        self.b_creality_area.setVisible(diversa)
        self.creality.setVisible(True)

    def aggiorna(self):
        s = self.stato()
        k, p = self.card, self.panel
        # --- testa
        _copia_voci(k.combo, self.combo_testa)
        self._colore(self.stato_testa, k.state)
        self.t1.imposta(FATTO if s["testa_cam"] else ORA,
                        "" if s["testa_cam"] else tr("Scegli la telecamera fissata alla testa del laser."))
        if not s["testa_cam"]:
            self.t2.imposta(DOPO, tr("Prima scegli la camera."))
        elif not s["collegato"]:
            self.t2.imposta(FATTO if s["testa_cal"] else ORA, tr("Collega il laser: la calibrazione incide una griglia "
                                                                 "di puntini su un cartone."))
        else:
            self.t2.imposta(FATTO if s["testa_cal"] else ORA,
                            tr("Ti chiede dov'è montata la camera e lo spessore del cartone, poi incide una griglia di "
                               "puntini di circa 15 × 10 cm."))
        self.b_cal_testa.setText(tr("Calibra di nuovo…") if s["testa_cal"] else tr("Calibra…"))
        self.t3.imposta(ORA if s["testa_cal"] else DOPO,
                        tr("Facoltativo: guarda se la calibrazione tiene.") if s["testa_cal"]
                        else tr("Dopo la calibrazione."))
        self.t1.apri(not s["testa_occupata"])
        self.t2.apri(s["testa_cam"] and not s["testa_occupata"])
        self.t3.apri(s["testa_cal"] and s["testa_cam"] and not s["testa_occupata"])
        # --- alto
        self._nota_creality()
        _copia_voci(p.combo, self.combo_alto)
        self._colore(self.stato_alto, p.state)
        self.a1.imposta(FATTO if s["alto_cam"] else ORA,
                        "" if s["alto_cam"] else tr("Scegli la telecamera che guarda il piano dall'alto."))
        b = self.metodi.button(p.method.currentIndex())
        if b is not None and not b.isChecked():
            b.setChecked(True)
        self.a2.imposta(FATTO if s["alto_cam"] and self.metodo() else DOPO,
                        "" if s["alto_cam"] else tr("Prima scegli la telecamera."))
        raw = self.metodo() == "raw"
        self.b_cal_alto.setText(tr("Mostrala così") if raw else
                                tr("Calibra di nuovo") if p.model is not None else tr("Calibra"))
        if not s["alto_cam"]:
            self.a3.imposta(DOPO, "")
        elif not s["collegato"] and not raw:
            self.a3.imposta(FATTO if s["alto_cal"] else ORA, tr("Collega il laser per calibrare."))
        else:
            self.a3.imposta(FATTO if s["alto_cal"] and not s["alto_occupata"] else ORA,
                            tr("Incide piccoli cerchi su un cartone.")
                            if self.metodo() == "target" or (self.metodo() == "auto" and self._niente_puntino()) else
                            tr("Non incide niente: la testa visita 25 punti con un puntino all'1–3 %.")
                            if self.metodo() == "spot" else
                            tr("Prova prima un puntino all'1–3 %; se la camera non lo vede, incide piccoli cerchi su "
                               "un cartone.") if self.metodo() == "auto" else
                            tr("La foto non è allineata al piano: va bene per guardare, non per posizionare."))
        self.b_annulla.setVisible(s["alto_occupata"])
        self.b_cal_alto.setVisible(not s["alto_occupata"])
        self.barra.setVisible(p.cal_bar.isVisible() or s["alto_occupata"])
        self.barra.setRange(p.cal_bar.minimum(), p.cal_bar.maximum())
        self.barra.setValue(p.cal_bar.value())
        if self.testo_cal.text() != p.cal_text.text():
            self.testo_cal.setText(p.cal_text.text())
        self.testo_cal.setVisible(bool(p.cal_text.text()))
        self.a4.imposta(FATTO if p.chk_live.isChecked() and s["alto_cal"] else ORA if s["alto_cal"] else DOPO,
                        "" if s["alto_cal"] else tr("Dopo la calibrazione."))
        if self.chk_foto.isChecked() != p.chk_live.isChecked():
            self.chk_foto.setChecked(p.chk_live.isChecked())
        if self.chk_corr.isChecked() != p.chk_align.isChecked():
            self.chk_corr.setChecked(p.chk_align.isChecked())
        self.a1.apri(not s["alto_occupata"])
        self.a2.apri(s["alto_cam"] and not s["alto_occupata"] and not s["telefono"])
        self.a3.apri(s["alto_cam"] and not s["telefono"])
        self.a4.apri(s["alto_cal"] and p.can_show())
        self.chk_corr.setEnabled(p.chk_align.isEnabled())

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)

    def showEvent(self, e):
        self.timer.start(400)
        self.aggiorna()
        super().showEvent(e)


def apri(win, area=None):
    """Apre (o riporta davanti) la finestra; area = "testa" o "alto"."""
    dlg = getattr(win, "_calibrazione_dlg", None)
    if dlg is None:
        dlg = CalibrazioneCamere(win, area)
        win._calibrazione_dlg = dlg
    else:
        dlg.mostra(area)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    return dlg
