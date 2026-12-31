# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Pannello Camera: scelta della telecamera, foto sul piano, calibrazione AutoCam."""
import os
import sys
import threading
import time

import cv2
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QSlider,
    QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from . import camera as camera_mod
from . import giri
from . import occhiali, plate_photo
from .camera import (
    PHONE_CAMERA, SIM_CAMERA, AutoCam, CameraSource, NetCamera, PhonePhoto, SimCamera, camera_file, is_net, list_cameras,
)
from .camera_calib import CameraModel
from .theme import C, css
from freelasercut.i18n import tr  # noqa: E402

PPM = 2.0  # risoluzione della foto raddrizzata: 2 pixel per mm
SEARCH_TIMEOUT = 45.0  # 0.20.0: oltre, la ricerca delle telecamere si considera bloccata
SHOT_WAIT = 2.0  # quanto «Scatta ora» aspetta un fotogramma nuovo
MIN_CAL_SIZE = (320, 240)  # 0.23.16: sotto, la camera del piano non si calibra (rapporto 3C97: 160 × 120)
DEVICES_EVERY = 4.0  # 0.20.0: ogni quanti secondi si guarda se è stata collegata o tolta una telecamera


def to_qimage(bgr):
    h, w = bgr.shape[:2]
    return QImage(bgr.data, w, h, bgr.strides[0], QImage.Format_BGR888).copy()


class CameraPanel(QWidget):
    _found = Signal(object)
    bg_changed = Signal()  # 0.20.5: è cambiato lo sfondo del piano o quello che si può metterci (pulsante delle schede)

    def __init__(self, ctl, window):
        super().__init__()
        from .app import card, muted  # import locale per evitare cicli

        self.ctl = ctl
        self.win = window
        self.src = None
        self.model = None
        self.saved = None  # dati della calibrazione salvata
        self.autocam = None
        self.detected = []
        self.cameras = []
        self._searching = False
        self._closed_note = ""  # 0.19.1: perché una telecamera di rete non è stata aperta (resta scritto nello stato)
        self.phone_top = None  # 0.19.0: la foto dal telefono già raddrizzata sull'area di lavoro
        self.align = None  # 0.20.2: correzione della foto del piano misurata con la camera della testa
        self.mosaic = None
        self.mosaic_ppm = PPM
        self.mosaic_on = False  # 0.20.5: la foto a mosaico è quella che si vede ora sotto il piano
        self.phone_corners = None
        self._plate_dlg = None
        if os.path.exists(camera_file()):
            try:
                self.model, self.saved = CameraModel.load(camera_file())
            except (OSError, ValueError, KeyError, TypeError):
                self.model, self.saved = None, None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(12)

        # --- scelta camera
        cc_, cl = card(tr("Telecamera del piano (guarda dall'alto)"))
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setIconSize(QSize(96, 54))
        self.combo.setMinimumHeight(62)
        self.combo.currentIndexChanged.connect(self.on_select)
        self.combo.activated.connect(self._remember_choice)  # solo le scelte fatte dalla persona
        self.btn_search = QToolButton()
        self.btn_search.setText("⟳")
        self.btn_search.setToolTip(tr("Cerca di nuovo le telecamere USB"))
        self.btn_search.clicked.connect(lambda: self.search(manual=True))
        # 0.18.1: telecamera di rete (Creality Falcon A1 Pro, A1C, T1, o qualsiasi indirizzo di una foto)
        self.btn_net = QToolButton()
        self.btn_net.setText("🌐")
        self.btn_net.setToolTip(tr("Telecamera di rete: per i laser che mandano la foto in rete (Creality Falcon "
                                   "A1 Pro, A1C, T1) o un indirizzo scritto a mano"))
        self.btn_net.clicked.connect(self.add_net_camera)
        row.addWidget(self.combo, 1)
        row.addWidget(self.btn_search)
        row.addWidget(self.btn_net)
        cl.addLayout(row)
        self.state = muted(tr("Cerco le telecamere…"))
        cl.addWidget(self.state)
        from .ui import risoluzione_ui

        self.res_link = risoluzione_ui.collegamento(self.scegli_risoluzione)  # 1.0
        cl.addWidget(self.res_link)
        # 0.20.3 (Ale, 15/11): da qui si vede anche quale telecamera è quella della testa, e si va a sceglierla
        self.head_line = QLabel()
        self.head_line.setTextFormat(Qt.RichText)
        self.head_line.setWordWrap(True)
        self.head_line.setObjectName("muted")
        self.head_line.linkActivated.connect(lambda *_: self.win.head_camera_setup())
        cl.addWidget(self.head_line)
        # 0.19.0: con «Foto del piano dal telefono» un collegamento discreto apre il codice QR del telefono
        self.phone_link = QLabel()
        self.phone_link.setTextFormat(Qt.RichText)
        self.phone_link.setText(f"<a href='#' style='color:{C['accent_hi']}'>" + tr("Apri il codice QR per il telefono")
                                + "</a>")
        self.phone_link.setCursor(Qt.PointingHandCursor)
        self.phone_link.linkActivated.connect(lambda *_: self.open_phone())
        self.phone_link.hide()
        cl.addWidget(self.phone_link)
        self.b_again = QPushButton(tr("Indica di nuovo i 4 angoli…"))
        self.b_again.clicked.connect(lambda: self.align_phone_photo())
        self.b_again.hide()
        cl.addWidget(self.b_again)
        lay.addWidget(cc_)

        # --- 0.20.0: camera della testa (riquadro suo, vedi head_camera_ui)
        from .head_camera_ui import HeadCameraCard

        self.head = HeadCameraCard(self)  # 0.20.0: si mostra in Impostazioni → Camera della testa…

        # --- foto sul piano
        fc, fl = card(tr("Foto sul piano"))
        self.chk_live = QCheckBox(tr("Mostra la foto sotto il piano di lavoro (aggiornata dal vivo)"))
        self.chk_live.toggled.connect(self.on_live)
        fl.addWidget(self.chk_live)
        orow = QHBoxLayout()
        orow.addWidget(muted(tr("Opacità")))
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(20, 100)
        self.opacity.setValue(85)
        self.opacity.valueChanged.connect(lambda v: self.win.bed.set_camera_opacity(v / 100))
        orow.addWidget(self.opacity, 1)
        self.btn_shot = QPushButton(tr("Scatta ora"))
        self.btn_shot.clicked.connect(self.snapshot)
        orow.addWidget(self.btn_shot)
        fl.addLayout(orow)
        fl.addWidget(muted(tr("Con la foto attiva, fai doppio clic sul tuo pezzo: la testa va esattamente lì.")))
        # 0.23.19: un pezzo più alto si vede spostato: con l'altezza della telecamera nota la foto si adatta
        self.riga_spessore = QWidget()
        rs = QHBoxLayout(self.riga_spessore)
        rs.setContentsMargins(0, 0, 0, 0)
        rs.addWidget(QLabel(tr("Spessore del pezzo:")))
        self.spessore = QDoubleSpinBox()
        self.spessore.setRange(0.0, 100.0)
        self.spessore.setDecimals(1)
        self.spessore.setSuffix(" mm")
        self.spessore.setToolTip(tr("Quanto è alto il pezzo che stai lavorando: un pezzo più alto si vede spostato "
                                    "nella foto"))
        self.spessore.valueChanged.connect(self._spessore_cambiato)
        rs.addWidget(self.spessore)
        rs.addStretch(1)
        self.riga_spessore.hide()
        fl.addWidget(self.riga_spessore)
        # 0.20.2: correzione con la camera della testa (si vede solo quando c'è): accesa e spenta per confrontare
        self.chk_align = QCheckBox(tr("Correzione dalla camera della testa"))
        self.chk_align.setToolTip(tr("La foto del piano corretta con i punti misurati dalla camera della testa (vale "
                                     "per il materiale che c'era durante l'allineamento): spegnila per vedere prima e "
                                     "dopo"))
        self.chk_align.setChecked(True)
        self.chk_align.hide()
        self.chk_align.toggled.connect(lambda _on: self.snapshot())
        fl.addWidget(self.chk_align)
        lay.addWidget(fc)

        # --- calibrazione
        kc, kl = card(tr("Calibrazione AutoCam"))
        # 0.23.9: le due telecamere in una finestra sola, passo per passo (i comandi qui sotto restano)
        self.btn_both = QPushButton(tr("Calibrazione delle telecamere…"))
        self.btn_both.setToolTip(tr("Le due telecamere in una finestra sola, ognuna con i suoi passi: prima quella della "
                                    "testa, poi quella che guarda il piano dall'alto"))
        self.btn_both.clicked.connect(lambda: self.win.camera_calibration("alto"))
        kl.addWidget(self.btn_both)
        kl.addWidget(muted(tr("Un solo pulsante: la testa visita 25 punti del piano e accende il laser all'1% per un "
                           "istante, la camera misura i puntini e FreeLaserCut corregge lente e prospettiva. Se il "
                           "puntino non si vede, passa da sola al bersaglio inciso su cartone.")))
        mrow = QHBoxLayout()
        self.method = QComboBox()
        self.method.addItem(tr("Automatico (consigliato)"), "auto")
        self.method.addItem(tr("Solo puntino laser (non incide)"), "spot")
        self.method.addItem(tr("Solo bersaglio inciso su cartone"), "target")
        # 0.19.0: la telecamera così com'è, senza calibrarla: per guardare il piano, non per posizionare
        self.method.addItem(tr("Mostra senza calibrazione"), "raw")
        self.method.setItemData(self.method.count() - 1,
                                tr("La telecamera si vede sotto il piano così com'è, senza calibrazione: utile per "
                                   "dare un'occhiata. Non è allineata al piano: non usarla per posizionare i pezzi."),
                                Qt.ToolTipRole)
        qs_ = getattr(window, "qs", None)
        if qs_ is not None and qs_.value("camera_raw", "false") in (True, "true"):
            self.method.setCurrentIndex(self.method.findData("raw"))
        self.method.currentIndexChanged.connect(self._method_changed)
        mrow.addWidget(self.method, 1)
        kl.addLayout(mrow)
        brow = QHBoxLayout()
        self.btn_cal = QPushButton(tr("◎  Calibra automaticamente"))
        self.btn_cal.setObjectName("primary")
        self.btn_cal.clicked.connect(self.calibrate)
        self.btn_cancel = QPushButton(tr("Annulla"))
        self.btn_cancel.setObjectName("danger")
        self.btn_cancel.clicked.connect(self.cancel_calibration)
        self.btn_cancel.hide()
        brow.addWidget(self.btn_cal, 1)
        brow.addWidget(self.btn_cancel)
        kl.addLayout(brow)
        # 0.17.5: se il riconoscimento dei dischi incisi sbaglia (macchie fuori dal cartone), i punti si mettono a mano
        self.btn_manual = QPushButton(tr("Metti i punti a mano sui dischi incisi…"))
        self.btn_manual.setToolTip(tr("Il cartone con i dischi della calibrazione deve essere ancora dove è stato inciso: "
                                      "la testa si sposta fuori dall'inquadratura, la camera fa una foto e tu metti i "
                                      "cerchietti sui dischi, uno alla volta, con FreeLaserCut che ti dice quale"))
        self.btn_manual.clicked.connect(self.manual_points)
        kl.addWidget(self.btn_manual)
        # 0.23.10 (Mauro): potenza e velocità dei dischi incisi, per macchina; prima 40% e 1000 mm/min fissi
        trow = QHBoxLayout()
        trow.addWidget(QLabel(tr("Dischi incisi:")))
        self.target_pct = QSpinBox()
        self.target_pct.setRange(1, 100)
        self.target_pct.setSuffix(" %")
        self.target_pct.setToolTip(tr("Potenza dei dischi che la calibrazione incide sul cartone. Il valore di partenza "
                                      "dipende dalla potenza del laser: se il cartone si buca o il piano sotto si "
                                      "segna, abbassala; se i dischi non si vedono, alzala. Si ricorda per questa "
                                      "macchina."))
        self.target_feed = QSpinBox()
        self.target_feed.setRange(100, 20000)
        self.target_feed.setSingleStep(100)
        self.target_feed.setSuffix(" mm/min")
        self.target_feed.setToolTip(tr("Velocità dei dischi incisi: più alta = segno più leggero."))
        trow.addWidget(self.target_pct)
        trow.addWidget(self.target_feed)
        self.btn_test_disc = QPushButton(tr("Prova un disco qui"))
        self.btn_test_disc.setToolTip(tr("Incide un solo disco (Ø 4 mm) dove si trova la testa adesso, con questa "
                                         "potenza e velocità: così vedi il segno prima di incidere tutta la griglia."))
        self.btn_test_disc.clicked.connect(self.test_disc)
        trow.addWidget(self.btn_test_disc)
        trow.addStretch(1)
        kl.addLayout(trow)
        # 0.23.12 (Jens, Ortur R2): motori alimentati da fermi durante la calibrazione (solo se la scheda li spegne)
        from .ui.motori_ui import CasellaMotori

        self.motori = CasellaMotori(self.win)
        kl.addWidget(self.motori)
        # 1.0 (evoluzione2, E18 PRO): i movimenti automatici della testa si possono rallentare e tenere più lontani dai
        # bordi (finecorsa a ridosso dell'area). Vale per tutte le procedure con le telecamere
        grow = QHBoxLayout()
        grow.addWidget(QLabel(tr("Movimenti:")))
        self.vel_giri = QSpinBox()
        self.vel_giri.setRange(0, int(giri.VEL_MAX))
        self.vel_giri.setSingleStep(500)
        self.vel_giri.setSuffix(" mm/min")
        self.vel_giri.setSpecialValueText(tr("Velocità automatica"))
        self.vel_giri.setToolTip(tr("Velocità della testa a laser spento durante le calibrazioni e le foto. Automatica: "
                                    "quella degli spostamenti a vuoto della scheda Laser, mai oltre {0:g} mm/min. Se "
                                    "la macchina perde la posizione, abbassala.", giri.VEL_MAX))
        self.margine_giri = QSpinBox()
        self.margine_giri.setRange(0, 80)
        self.margine_giri.setSuffix(" mm")
        self.margine_giri.setSpecialValueText(tr("Bordi: automatico"))
        self.margine_giri.setToolTip(tr("Quanto restare lontani dai bordi del piano durante le calibrazioni e le foto. "
                                        "Aumentala se i finecorsa sono vicini all'area di incisione e la testa li "
                                        "tocca."))
        grow.addWidget(self.vel_giri)
        grow.addWidget(self.margine_giri)
        grow.addStretch(1)
        kl.addLayout(grow)
        self.bordi = muted("")
        self.bordi.setTextFormat(Qt.RichText)
        self.bordi.linkActivated.connect(lambda *_: self.dimentica_bordi())
        kl.addWidget(self.bordi)
        self._target_load()
        self.vel_giri.valueChanged.connect(lambda *_: self._target_save())
        self.margine_giri.valueChanged.connect(lambda *_: self._target_save())
        self.target_pct.valueChanged.connect(lambda *_: self._target_save())
        self.target_feed.valueChanged.connect(lambda *_: self._target_save())
        self.cal_bar = QProgressBar()
        self.cal_bar.hide()
        kl.addWidget(self.cal_bar)
        self.cal_text = muted("")
        kl.addWidget(self.cal_text)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(190)
        self.preview.setStyleSheet(css(f"background:#080D18; border:1px solid {C['border']}; border-radius:8px;"))
        kl.addWidget(self.preview)
        lay.addWidget(kc)
        lay.addStretch(1)

        self._found.connect(self.on_found)
        self._cal_after_home = False
        ctl.homed_changed.connect(self._on_homed)
        ctl.homing_refused.connect(self._homing_rifiutato)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(450)
        # 0.19.1: prima di qualsiasi ricerca, il modulo delle telecamere deve sapere a che indirizzo è collegato il
        # laser: lì non deve mai mandare niente (vedi camera.set_laser_link)
        ctl.connection_changed.connect(self._laser_link_changed)
        self._laser_link_changed(bool(getattr(ctl, "connected", False)))
        ctl.connection_changed.connect(lambda ok, m: QTimer.singleShot(300, self.search))
        self.update_state()
        QTimer.singleShot(500, self.search)

    # ---------------------------------------------------------------- scelta ricordata
    def choice(self):
        """Scelta salvata: "none" (nessuna telecamera), un indice, oppure None (mai scelto)."""
        qs = getattr(self.win, "qs", None)
        v = qs.value("camera_choice") if qs is not None else None
        if v in (None, ""):
            return None
        if str(v) == "none":
            return "none"
        if is_net(str(v)):
            return str(v)
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    def _remember_choice(self, _i):
        qs = getattr(self.win, "qs", None)
        if qs is None:
            return
        idx = self.combo.currentData()
        if idx in (SIM_CAMERA, PHONE_CAMERA):
            return  # la camera simulata e la foto dal telefono non sono scelte da ricordare
        qs.setValue("camera_choice", "none" if idx is None else idx if is_net(idx) else int(idx))
        qs.remove("camera_none_default")  # 0.23.6: da qui la scelta è della persona
        if isinstance(idx, int) and self.head.index() is None and self.head.choice() == idx:
            # 0.20.3: era la scelta salvata per la testa (non aperta): ora è del piano, la testa non se la riprende
            qs.setValue("head_camera_choice", "none")
            qs.setValue("head_camera_name", "")

    # ---------------------------------------------------------------- ricerca
    def search(self, manual=False):
        if self._searching or self.autocam is not None:
            return
        # 0.20.3: con «Nessuna telecamera» sul piano ma una camera della testa scelta, la ricerca si fa lo stesso:
        # prima la camera della testa non si riapriva più all'avvio e il suo elenco restava vuoto
        if not manual and self.choice() == "none" and self.ctl.sim is None and self.head.wanted() is None:
            # «Nessuna telecamera» scelta dalla persona: all'avvio e alla connessione non apro nessuna camera
            # (cercarle accende per un attimo anche la webcam del PC). Il pulsante ⟳ cerca comunque.
            self.combo.blockSignals(True)
            keep_phone = self.is_phone()
            self.combo.clear()
            self.combo.addItem(tr("Nessuna telecamera"), None)
            self.combo.addItem(tr("📱 Foto del piano dal telefono"), PHONE_CAMERA)
            if keep_phone:
                self.combo.setCurrentIndex(1)
            self.combo.blockSignals(False)
            if keep_phone:
                self.update_state()
                return
            self._close_src()
            self.update_state()
            qs = getattr(self.win, "qs", None)
            if qs is not None and qs.value("camera_none_default") in (True, "true", "1", 1):
                # 0.23.6: installazione nuova, nessuno ha ancora scelto
                self.state.setText(tr("Nessuna telecamera in uso. Se ne hai una sul piano o sulla testa del laser, premi "
                                      "⟳ e sceglila."))
            else:
                self.state.setText(tr("Telecamera spenta (scelta tua). Per usarne una premi ⟳ e sceglila."))
            return
        perm = camera_mod.mac_camera_permission(lambda ok: self.search(manual=True))  # 0.20.8: solo macOS
        if perm == "asked":
            self.state.setText(tr("macOS chiede se FreeLaserCut può usare la camera: rispondi «Consenti»"))
            return
        self._searching = True
        camera_mod.tieni_misura(self.saved)  # 0.25.1: la misura della calibrazione non si cambia
        if manual:  # ⟳: si riprovano tutti i modi anche per le camere a bassa risoluzione
            for i in range(8):
                camera_mod.segna_cercata(i, None)
        self.state.setText(tr("Cerco le telecamere…"))
        if perm == "denied":
            self.state.setText(tr("macOS non lascia usare la camera a FreeLaserCut: Impostazioni di Sistema → Privacy e "
                                  "sicurezza → Fotocamera. Intanto cerco le camere di rete."))
        skip = set()
        if self.src is not None and isinstance(self.src.index, int) and self.src.index != SIM_CAMERA:
            fermo = self._fermo()
            if manual and (getattr(self.src, "black", False) or fermo):
                if fermo:
                    camera_mod.cam_log(f"camera {self.src.index}: nessun fotogramma da {fermo:.0f} s, con ⟳ la riapro")
                camera_mod.LAST_PROBE.pop(self.src.index, None)
                # immagine nera, o (0.23.14) lettura ferma: con ⟳ la riapro e provo di nuovo tutti i modi di lettura
                self._close_src()
            else:
                skip.add(self.src.index)
        if manual and self.head.riapri_se_ferma():  # 0.25.1 (B02E): chiusa qui, set_cameras la riapre a ricerca finita
            camera_mod.LAST_PROBE.pop(self.head.wanted(), None)
        if self.head.index() is not None:
            skip.add(self.head.index())  # 0.20.0: la camera della testa è aperta: non si riapre per cercarla
        self._search_t0 = time.time()
        laser_port = getattr(self.ctl, "port", None)
        open_net = self.src.index if self.src is not None and is_net(self.src.index) else None
        known = self.net_list()  # QSettings si legge qui, nel thread della finestra
        # 0.20.8: su macOS i nomi delle camere (QMediaDevices) solo da qui, dal filo della finestra
        mac_names = camera_mod.usb_camera_names() if sys.platform == "darwin" else None
        self.combo.setEnabled(False)  # niente scelte durante la ricerca: la stessa camera aperta due volte

        def work():
            try:
                names = mac_names if mac_names is not None else camera_mod.usb_camera_names()
                camera_mod.NAMES.clear()
                camera_mod.NAMES.update(names)
            except Exception:  # noqa: BLE001
                from . import diag as _diag

                _diag.ignored("nomi delle telecamere")
            try:
                cams = list_cameras(skip=skip)
            except Exception:  # noqa: BLE001
                cams = []
            try:
                cams = list(cams) + self._auto_net(laser_port, open_net, known)
            except Exception:  # noqa: BLE001
                from . import diag as _diag

                _diag.ignored("telecamere di rete")
            self._found.emit(cams)

        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------------- telecamere di rete
    def net_list(self):
        qs = getattr(self.win, "qs", None)
        v = qs.value("net_cameras") if qs is not None else None
        if isinstance(v, str):
            v = [v]
        return [u for u in (v or []) if is_net(u)]

    def _save_net(self, url):
        qs = getattr(self.win, "qs", None)
        if qs is None:
            return
        lst = [u for u in self.net_list() if u != url]
        qs.setValue("net_cameras", [url] + lst[:7])

    def _auto_net(self, laser_port, open_net, known=()):
        """Nel thread della ricerca: i Falcon col cavo USB (192.168.10.1) o in Wi-Fi rispondono sulla porta 8080?
        Le telecamere di rete già usate si mettono nell'elenco senza chiedere foto (il server è lento)."""
        out, seen = [], set()
        import urllib.parse

        open_host = urllib.parse.urlsplit(open_net).hostname if open_net else None
        for host in camera_mod.auto_net_candidates(laser_port):
            url = camera_mod.net_url(host)
            if host == open_host or not camera_mod.port_open(host):
                continue  # la telecamera di rete aperta ora non si interroga anche da qui
            model = camera_mod.device_info(host)
            _u, img, why = camera_mod.probe_net(url)
            camera_mod.cam_log(f"rete trovata {host}: {model or 'modello non detto'} · {why}")
            if img is not None:
                h, w = img.shape[:2]
                label = tr("{0} (rete {1})  ·  {2}×{3}", model or tr("Telecamera"), host, w, h)
                out.append((url, label, (w, h), cv2.resize(img, (160, 90))))
                seen.add(url)
        for url in known:
            if url not in seen and url != open_net:
                out.append((url, tr("Rete  ·  {0}", url), None, None))
        return out

    def add_net_camera(self):
        from .ui.dialogs_netcam import NetCameraDialog

        dlg = NetCameraDialog(self, getattr(self.ctl, "port", None), self.net_list())
        if dlg.exec() != QDialog.Accepted or not dlg.url:
            return
        url = dlg.url
        self._save_net(url)
        qs = getattr(self.win, "qs", None)
        if qs is not None:
            qs.setValue("camera_choice", url)
        i = self.combo.findData(url)
        if i < 0:
            thumb = dlg.image
            if thumb is not None:
                self.combo.addItem(QIcon(QPixmap.fromImage(to_qimage(cv2.resize(thumb, (160, 90))))),
                                   tr("Rete  ·  {0}", url), url)
            else:
                self.combo.addItem(tr("Rete  ·  {0}", url), url)
            i = self.combo.findData(url)
        self.combo.setCurrentIndex(i)

    def on_found(self, cams):
        self._searching = False
        self.combo.setEnabled(True)
        current = self.combo.currentData()
        if self.src is not None and self.src.index not in (SIM_CAMERA, PHONE_CAMERA):
            frame = self.src.get(after=0, timeout=0.5)
            if frame is not None:
                h, w = frame.shape[:2]
                label = (tr("Rete  ·  {0}", self.src.index) if is_net(self.src.index)
                         else camera_mod.camera_label(self.src.index, w, h, getattr(self.src, "black", False),
                                                      getattr(self.src, "mode", None)))
                cams = cams + [(self.src.index, label, (w, h), cv2.resize(frame, (160, 90)))]
            elif is_net(self.src.index):
                cams = cams + [(self.src.index, tr("Rete  ·  {0}", self.src.index), None, None)]
        usb = sorted([c for c in cams if isinstance(c[0], int)], key=lambda c: c[0])
        cams = usb + [c for c in cams if not isinstance(c[0], int)]
        if current == SIM_CAMERA and self.ctl.sim is None:
            current = None
        head_idx = self.head.index()
        # 0.20.3: la telecamera scelta per la testa (anche se non ancora aperta) non viene presa per il piano
        reserved = self.head.wanted()
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem(tr("Nessuna telecamera"), None)
        for idx, label, size, thumb, *_ in cams:
            if idx == head_idx:
                continue  # aperta come camera della testa: aggiunta sotto, senza riaprirla per la miniatura
            if thumb is None:
                self.combo.addItem(label, idx)
            else:
                self.combo.addItem(QIcon(QPixmap.fromImage(to_qimage(thumb))), label, idx)
        if head_idx is not None:
            self.combo.addItem(tr("Camera {0}", head_idx), head_idx)
        self.combo.addItem(tr("📱 Foto del piano dal telefono"), PHONE_CAMERA)
        if self.ctl.sim is not None:
            self.combo.addItem(tr("Camera simulata (per provare AutoCam)"), SIM_CAMERA)
        self.combo.blockSignals(False)
        want = current
        choice = self.choice()
        if want is None and isinstance(choice, int):
            want = choice  # l'ultima camera scelta dalla persona
        if want is None and is_net(choice):
            want = choice
        if want is None and choice is None and self.saved is not None:
            want = self.saved.get("camera_index")
        if want is not None and want == reserved and want != current:
            want = None
        if want is None and choice != "none":
            real = [c[0] for c in cams if c[3] is not None and c[0] != reserved]
            laser = camera_mod.preferred_camera([c for c in real if isinstance(c, int)])
            nets = [c for c in real if is_net(c)]
            if choice is None and laser is not None:
                want = laser  # 0.18.1: la telecamera del laser (per nome, per esempio «Creality Falcon Camera»)
            elif choice is None and nets:
                want = nets[0]  # la telecamera di rete del Falcon trovata da sola
            elif len(real) == 1 and choice is None:
                want = real[0]  # una sola camera e nessuna scelta fatta: la scelgo io
            elif self.ctl.sim is not None and not real:
                want = SIM_CAMERA
        if want is not None and want == head_idx:
            want = None
        i = self.combo.findData(want) if want is not None else -1
        self.combo.setCurrentIndex(max(i, 0))
        if i <= 0:
            self.on_select(self.combo.currentIndex())
        self.head.set_cameras(cams, self.bed_index())
        self.mark_head_camera()
        n = len(cams)
        if not n and self.ctl.sim is None:
            self.state.setText(tr("Nessuna telecamera trovata. Collegala alla USB e premi ⟳."))

    def release_bed(self):
        """0.20.3: la telecamera del piano passa alla testa (scelta là): qui si chiude e resta «Nessuna telecamera»."""
        qs = getattr(self.win, "qs", None)
        if qs is not None:
            qs.setValue("camera_choice", "none")
        self.combo.setCurrentIndex(0)  # on_select la chiude
        if self.src is not None:
            self.on_select(0)
        self.state.setText(tr("Questa telecamera ora è la camera della testa. Per il piano scegline un'altra, se c'è."))

    def mark_head_camera(self):
        """Nell'elenco del piano la camera della testa si riconosce; 0.20.3: si può scegliere (passa al piano)."""
        idx = self.head.index()
        for i in range(self.combo.count()):
            item = self.combo.model().item(i)
            data = self.combo.itemData(i)
            if item is None or not isinstance(data, int) or data < 0:
                continue
            mine = data == idx
            item.setEnabled(True)
            text = self.combo.itemText(i)
            tag = "  ·  " + tr("ora camera della testa")
            if mine and not text.endswith(tag):
                self.combo.setItemText(i, text + tag)
            elif not mine and text.endswith(tag):
                self.combo.setItemText(i, text[:-len(tag)])

    def bed_index(self):
        """0.20.0: indice della telecamera USB aperta come camera del piano, o None."""
        idx = getattr(self.src, "index", None) if self.src is not None else None
        return idx if isinstance(idx, int) and idx >= 0 else None

    def on_select(self, _i):
        idx = self.combo.currentData()
        if self.src is not None and getattr(self.src, "index", None) == idx and idx != SIM_CAMERA:
            return
        if idx is not None and idx == self.head.index():
            # 0.20.3: era la camera della testa: la persona la vuole sul piano, quindi là si chiude (prima la scelta
            # veniva rifiutata)
            self.head.release()
            tag = "  ·  " + tr("ora camera della testa")
            i = self.combo.currentIndex()
            if self.combo.itemText(i).endswith(tag):
                self.combo.setItemText(i, self.combo.itemText(i)[:-len(tag)])
        self._close_src()
        self.phone_top = self.phone_corners = None
        if idx is None:
            self.update_state()
            if self.chk_live.isChecked():
                self.chk_live.setChecked(False)
            self._tell_head()
            return
        if idx == PHONE_CAMERA:  # la foto arriva dal telefono: niente da aprire e niente calibrazione AutoCam
            self.src = PhonePhoto()
            self.phone_top = self.phone_corners = None
            self.win.bed.clear_camera()
            self.chk_live.setChecked(False)
            self.update_state()
            return
        if is_net(idx) and camera_mod.is_laser_link(idx):  # 0.19.1: è l'indirizzo dei comandi del laser
            self.src = None
            self._closed_note = tr("Non apro questa telecamera di rete: il suo indirizzo {0}.",
                                   camera_mod.laser_link_text())
            self.update_state()
            return
        self._closed_note = ""
        try:
            if idx == SIM_CAMERA:
                self.src = SimCamera(self.ctl.sim)
            elif is_net(idx):
                self.src = NetCamera(idx)
            else:
                self.state.setText(tr("Apro la telecamera…"))  # 0.23.13: si legge se l'apertura è lunga
                camera_mod.tieni_misura(self.saved)
                self.src = CameraSource(idx)
        except Exception as exc:  # noqa: BLE001
            self.src = None
            self.state.setText(tr("Non riesco ad aprire la camera: {0}", exc))
            return
        if self.saved is not None and self.saved.get("camera_index") != idx:
            # su un altro PC la stessa camera può avere un numero diverso: se la risoluzione è quella della
            # calibrazione è (quasi certamente) lei, e la calibrazione resta valida finché la camera non si sposta
            # una telecamera di rete manda la prima foto dopo qualche secondo: qui non la aspetto (la finestra
            # resterebbe ferma); la calibrazione salvata vale solo se era proprio di questa telecamera
            f = self.src.get(after=0, timeout=2.0) if idx != SIM_CAMERA and not is_net(idx) else None
            size = [f.shape[1], f.shape[0]] if f is not None else None
            if size is not None and list(self.saved.get("frame_size", [])) == size:
                if self.model is None:
                    self.model, self.saved = CameraModel.load(camera_file())
                self.saved["camera_index"] = idx
                try:
                    # tutto quello che il file dice in più (metodo, calibrazione approssimata, spessore, altezza)
                    # resta: prima si teneva solo il metodo, e una calibrazione approssimata sembrava precisa
                    suoi = self.model.to_dict()
                    self.model.save(camera_file(), {k: v for k, v in self.saved.items() if k not in suoi})
                except OSError:
                    pass
            else:
                self.model = None  # calibrazione di un'altra camera
        elif self.saved is not None and self.model is None:
            self.model, self.saved = CameraModel.load(camera_file())
        self.update_state()
        if self.model is not None:
            self.chk_live.setChecked(True)
        elif self.chk_live.isChecked() and not self.can_show():
            self.chk_live.setChecked(False)  # 0.19.0: quello che c'era sotto il piano era di un'altra sorgente
        self._tell_head()

    def _tell_head(self):
        """0.20.3: nell'elenco della testa si vede quale è ora la camera del piano."""
        hd = getattr(self, "head", None)
        if hd is not None:
            hd.mark_bed_camera()
            hd.update_state()

    def _close_src(self):
        if self.src is not None:
            self.src.close()
        self.src = None

    def _laser_link_changed(self, ok, *_):
        link = camera_mod.set_laser_link(getattr(self.ctl, "port", None) if ok else None)
        src = self.src
        if link is not None and src is not None and is_net(getattr(src, "index", None)) \
                and camera_mod.is_laser_link(src.index):
            # la telecamera di rete scelta ha lo stesso indirizzo e la stessa porta del laser: non è una telecamera
            self._close_src()
            i = self.combo.findData(None)
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(max(i, 0))
            self.combo.blockSignals(False)
            self._closed_note = tr("Telecamera di rete chiusa: il suo indirizzo {0}.", camera_mod.laser_link_text())
            self.update_state()
        elif link is None and self._closed_note:
            self._closed_note = ""
            self.update_state()

    # ---------------------------------------------------------------- senza calibrazione, foto dal telefono (0.19.0)
    def is_phone(self):
        return self.src is not None and getattr(self.src, "index", None) == PHONE_CAMERA

    def is_raw(self):
        return self.method.currentData() == "raw" and not self.is_phone()

    def can_show(self):
        """C'è qualcosa da mettere sotto il piano? Foto dal telefono allineata, telecamera senza calibrazione, oppure
        telecamera calibrata."""
        if self.src is None:
            return False
        if self.is_phone():
            return self.phone_top is not None
        return self.is_raw() or self.model is not None and not self.misura_diversa()

    def misura_diversa(self):
        """1.0: la telecamera è a una misura diversa da quella della calibrazione: la foto raddrizzata sarebbe falsa."""
        if self.model is None or not isinstance(self.src, camera_mod.CameraSource) or not self.src.size[0]:
            return False
        return tuple(self.model.frame_size) != tuple(self.src.size)

    def bed_size(self):
        p = self.win.profile
        return (float(p.bed_x), float(p.bed_y))

    def _method_changed(self, *_):
        qs = getattr(self.win, "qs", None)
        if qs is not None:
            qs.setValue("camera_raw", self.method.currentData() == "raw")
        self.update_state()
        if self.chk_live.isChecked():
            if self.can_show():
                self.snapshot()
            else:  # tolto «senza calibrazione» e la telecamera non è calibrata: sotto il piano non resta niente
                self.chk_live.setChecked(False)

    def open_phone(self):
        """«Apri il codice QR per il telefono»: la finestra del controllo dal telefono (lì si accende la pagina)."""
        fn = getattr(self.win, "phone_dialog", None)
        return fn() if fn is not None else None

    def plate_photo(self, data):
        """Una foto del piano arrivata dal telefono. -> True se è una foto (e si passa ai 4 angoli)."""
        frame = plate_photo.decode(data)
        if frame is None:
            self.win.statusBar().showMessage(tr("Dal telefono è arrivato un file che non è una foto."), 8000)
            return False
        i = self.combo.findData(PHONE_CAMERA)
        if not self.is_phone() and i >= 0:
            self.combo.setCurrentIndex(i)  # chi manda la foto dal telefono vuole vederla: scelgo io la voce
        if not self.is_phone():
            return False
        self.src.set(frame)
        self.phone_top = self.phone_corners = None
        self.update_state()
        self.win.statusBar().showMessage(tr("Foto del piano arrivata dal telefono: indica i 4 angoli dell'area di "
                                            "lavoro."), 10000)
        if not os.environ.get("FLC_NO_DIALOGS"):
            self.align_phone_photo()
        return True

    def align_phone_photo(self, corners=None):
        """I 4 angoli dell'area di lavoro sulla foto del telefono: con una finestra, oppure dati (prove, comandi).
        -> True se la foto è stata raddrizzata e messa sotto il piano."""
        frame = self.src.get() if self.is_phone() else None
        if frame is None:
            return False
        if corners is None:
            from .ui.dialogs_plate import PlateCornersDialog

            dlg = self._plate_dlg = PlateCornersDialog(frame, self.bed_size(), self.win)
            ok = dlg.exec() == QDialog.Accepted
            corners = dlg.corners() if ok else None
            self._plate_dlg = None
        if corners is None or plate_photo.check_corners(corners, (frame.shape[1], frame.shape[0])) is not None:
            return False
        self.phone_corners = [tuple(c) for c in corners]
        self.phone_top = plate_photo.rectify(frame, self.phone_corners, self.bed_size(), PPM)
        self.update_state()
        if self.chk_live.isChecked():
            self.snapshot()
        else:
            self.chk_live.setChecked(True)
        return True

    def _head_line(self):
        hd = getattr(self, "head", None)
        if hd is None or not hasattr(self, "head_line"):
            return
        name = hd.combo.currentText().split("  ·  ")[0] if hd.index() is not None else tr("nessuna")
        link = f"<a href='#' style='color:{C['accent_hi']}'>" + tr("Scegli o calibra…") + "</a>"
        self.head_line.setText(tr("Camera della testa: {0}.", name) + " " + link)

    def update_state(self):
        self._head_line()
        self.mostra_spessore()
        self.bg_changed.emit()
        cam_ok = self.src is not None
        cal_ok = self.model is not None
        phone, raw = self.is_phone(), self.is_raw()
        self.res_link.setVisible(isinstance(self.src, camera_mod.CameraSource) and self.autocam is None)
        self.chk_live.setEnabled(self.can_show())
        self.btn_shot.setEnabled(self.can_show() and not phone)
        # 0.20.3: i due pulsanti si possono premere anche senza telecamera o senza laser: dicono che cosa manca
        # (prima restavano spenti senza spiegare, anche con una calibrazione già fatta)
        self.btn_cal.setEnabled(self.autocam is None and not phone and not raw)
        self.btn_manual.setEnabled(self.autocam is None and not phone and not raw)
        self.btn_cal.setText(tr("◎  Calibra di nuovo automaticamente") if cal_ok else tr("◎  Calibra automaticamente"))
        self.method.setEnabled(not phone and self.autocam is None)
        self.phone_link.setVisible(phone)
        self.b_again.setVisible(phone and self.src.get() is not None)
        if phone:
            if self.phone_top is not None:
                self.state.setText(tr("Foto dal telefono delle {0}, allineata a mano sui 4 angoli: precisione "
                                      "indicativa.", time.strftime("%H:%M", time.localtime(self.src.time))))
                self.state.setStyleSheet(f"color:{C['success']};")
            elif self.src.get() is not None:
                self.state.setText(tr("Foto arrivata: indica i 4 angoli dell'area di lavoro per metterla sotto il piano."))
                self.state.setStyleSheet(f"color:{C['warn']};")
            else:
                self.state.setText(tr("Nessuna foto ancora. Apri sul telefono la pagina di FreeLaserCut e tocca «Foto "
                                      "del piano di lavoro»: fotografa il piano dall'alto, con tutta l'area dentro."))
                self.state.setStyleSheet(f"color:{C['warn']};")
            return
        if cam_ok and raw:
            self.state.setText(tr("Telecamera mostrata così com'è: NON è allineata al piano. Va bene per guardare, non "
                                  "per posizionare i pezzi: per quello serve la calibrazione."))
            self.state.setStyleSheet(f"color:{C['warn']};")
            return
        if not cam_ok:
            self.state.setText(self._closed_note or tr("Nessuna telecamera selezionata"))
            self.state.setStyleSheet(f"color:{C['warn']};" if self._closed_note else "")
        elif self.misura_diversa():
            self.state.setText(tr("La calibrazione è fatta a {0} × {1} e ora la telecamera è a {2} × {3}: calibra di "
                                  "nuovo, oppure torna alla risoluzione di prima.", *self.model.frame_size, *self.src.size))
            self.state.setStyleSheet(f"color:{C['warn']};")
        elif cal_ok:
            m = self.model
            how = (self.saved or {}).get("method", "")
            from .ui import autocal_ui as AU

            if AU.grossolana_di(self):  # 0.23.19: approssimata per sua natura, non rotta (diceva «sbaglia di 9999 mm»)
                self.state.setText(tr("Calibrazione approssimata") + ": " + tr(
                    "può sbagliare di qualche centimetro. Si sistema da sola con il primo lavoro misurato: usa un "
                    "materiale chiaro."))
                self.state.setStyleSheet(f"color:{C['warn']};")
            elif not camera_mod.spot_usable(m):  # 0.23.13: una calibrazione salvata con un errore enorme si dice
                self.state.setText(tr("La calibrazione salvata il {0} sbaglia di circa {1:.0f} mm: non è affidabile. "
                                      "Rifalla con «Calibra automaticamente».", m.created, camera_mod.shown_error_mm(m)))
                self.state.setStyleSheet(f"color:{C['warn']};")
            else:
                text = tr("✓ Calibrata il {0} ({1})  ·  precisione ±{2:.2f} mm", m.created, how, m.rms_mm)
                if getattr(m, "valid", None):
                    # 0.23.16 (rapporto 8E92): la striscia scura sotto il piano è la zona fuori dalla calibrazione
                    vx, vy, vw, vh = m.valid
                    text += "\n" + tr("La foto copre X {0:.0f}–{1:.0f} mm e Y {2:.0f}–{3:.0f} mm: fuori resta scura, "
                                      "perché lì la camera non vede il piano o non ci sono punti di calibrazione. Per "
                                      "coprire anche quella parte, calibra di nuovo con punti vicino a quel bordo.",
                                      vx, vx + vw, vy, vy + vh)
                self.state.setText(text)
                self.state.setStyleSheet(f"color:{C['success']};")
        else:
            self.state.setText(tr("Camera pronta, non ancora calibrata: premi «Calibra automaticamente»"))
            self.state.setStyleSheet(f"color:{C['warn']};")
        if not self.ctl.connected and cam_ok and not cal_ok:
            self.cal_text.setText(tr("Connetti la macchina per calibrare."))

    def _target_load(self):
        p = self.win.profile
        for w in (self.target_pct, self.target_feed, self.vel_giri, self.margine_giri):
            w.blockSignals(True)
        self.vel_giri.setValue(int(round(float(getattr(p, "vel_giri", 0.0) or 0.0))))
        self.margine_giri.setValue(int(round(float(getattr(p, "margine_giri", 0.0) or 0.0))))
        self.target_pct.setValue(int(round(p.target_power())) if hasattr(p, "target_power") else 40)
        self.target_feed.setValue(int(round(p.target_speed())) if hasattr(p, "target_speed") else 1000)
        for w in (self.target_pct, self.target_feed, self.vel_giri, self.margine_giri):
            w.blockSignals(False)
        self._mostra_bordi()

    def _mostra_bordi(self):
        """1.0: i bordi annotati dopo un finecorsa toccato, e come cancellarli."""
        from .head_camera import bordi_validi

        nomi = {"x0": tr("sinistro"), "x1": tr("destro"), "y0": tr("davanti"), "y1": tr("dietro")}
        b = bordi_validi(self.win.profile)
        voci = ", ".join(f"{nomi[k]} ({float(b[k]):.0f} mm)" for k in ("x0", "x1", "y0", "y1") if k in b)
        self.bordi.setVisible(bool(voci))
        self.bordi.setText(tr("Bordi dove la testa ha toccato un finecorsa: {0}. I movimenti automatici ne stanno "
                              "lontani.", voci) + f" <a href='#via'>{tr('Dimenticali')}</a>" if voci else "")

    def dimentica_bordi(self):
        self.win.profile.bordi_toccati = {}
        try:
            self.win.profile.save()
        except OSError:
            pass
        self._mostra_bordi()

    def _target_save(self):
        p = self.win.profile
        p.target_pct, p.target_feed = float(self.target_pct.value()), float(self.target_feed.value())
        p.vel_giri, p.margine_giri = float(self.vel_giri.value()), float(self.margine_giri.value())
        try:
            p.save()
        except OSError:
            pass

    def test_disc(self):
        """0.23.10: un disco di prova dove sta la testa, con la potenza e la velocità scelte."""
        if not self.ctl.connected:
            self.cal_text.setText(tr("Connetti la macchina per incidere un disco di prova."))
            return
        if str(self.ctl.last_status.get("state") or "").startswith("Door"):
            self.cal_text.setText(tr("Il coperchio della macchina è aperto: chiudilo, con il coperchio aperto la "
                                     "scheda non accende il laser."))
            return
        if self.ctl.job_active or self.win.calibrazione_in_corso() or self.ctl.last_status.get("state") not in ("Idle", None):
            self.cal_text.setText(tr("La macchina deve essere ferma e senza lavori."))
            return
        p = self.win.profile
        pct, feed = float(self.target_pct.value()), float(self.target_feed.value())
        ans = QMessageBox.question(
            self, tr("Disco di prova"),
            tr("Il laser si accende e incide un disco di 4 mm dove si trova la testa adesso, al {0:g}% e a {1:g} mm/min."
               "\n\nSotto la testa c'è il cartone (e sotto qualcosa che si può segnare)? Occhiali indossati e "
               "aspirazione accesa?", pct, feed))
        if ans != QMessageBox.Yes:
            return
        self.ctl.prossimo_di_servizio = True
        self.ctl.stream_job(camera_mod.test_disc_lines(pct / 100.0 * float(p.s_max), feed, giri.velocita(p)))
        self.cal_text.setText(tr("Disco di prova al {0:g}% e {1:g} mm/min: guarda il segno. Se il cartone è bucato "
                                 "abbassa la potenza, se il disco non si vede alzala.", pct, feed))

    def _cal_missing(self):
        """0.20.3: che cosa manca per calibrare la camera del piano (testo), o "" se si può partire."""
        if self.src is None:
            return tr("Scegli prima qui sopra la telecamera che guarda il piano dall'alto (⟳ per cercarle).")
        # 0.23.16 (rapporto 3C97): la calibrazione partiva anche con una camera che dava un'immagine nera di 160 × 120
        # e poi «non trovava i pallini»: con un'immagine così non si può calibrare, meglio dirlo subito
        if getattr(self.src, "black", False):
            return tr("La telecamera scelta dà un'immagine nera: così la calibrazione non può riuscire. Premi ⟳ e "
                      "scegli la telecamera che vede il piano (se ce n'è più di una, prova l'altra), poi riprova.")
        w, h = (tuple(getattr(self.src, "size", None) or (0, 0)) + (0, 0))[:2]
        if 0 < min(w, h) and (w < MIN_CAL_SIZE[0] or h < MIN_CAL_SIZE[1]):
            return tr("La telecamera scelta manda immagini troppo piccole ({0} × {1}): così la calibrazione non può "
                      "riuscire. Premi ⟳ e scegli la telecamera che vede il piano (se ce n'è più di una, prova "
                      "l'altra), poi riprova.", w, h)
        if not self.ctl.connected:
            return tr("Connetti la macchina per calibrare: la calibrazione incide dei dischi su un cartone.")
        return ""

    # ---------------------------------------------------------------- immagini
    def _fermo(self, s=None):
        """0.23.14: da quanti secondi la telecamera USB del piano non manda fotogrammi pur essendo in uso (0 = va).
        Una volta vista ferma resta «ferma» finché non arriva un fotogramma nuovo o non la si riapre: l'avviso non va
        e viene mentre la lettura torna a riposo."""
        src = self.src
        if src is None or not isinstance(src, camera_mod.CameraSource):
            self._fermo_visto = None
            return 0.0
        fermo = src.stalled(s)
        visto = getattr(self, "_fermo_visto", None)
        if fermo:
            if visto is None or visto[0] is not src or visto[1] != src.frame_time():
                # una riga sola per ogni fermata, nel registro della camera che va nei rapporti: è il dato che serve
                # per decidere se riaprirla da soli (per ora la riapre la persona con ⟳)
                camera_mod.cam_log(f"camera {src.index} ({getattr(src, 'mode', '?')}): nessun fotogramma da "
                                   f"{fermo:.1f} s, letti {src.n_read} dall'apertura")
            self._fermo_visto = (src, src.frame_time())
        elif visto is not None and visto[0] is src and visto[1] == src.frame_time():
            fermo = max(time.time() - visto[1], 0.001)
        else:
            self._fermo_visto = None
        return fermo

    def _hint(self):
        """0.18.1: spiegazione quando la telecamera non dà un'immagine utile (nera, o la rete non risponde)."""
        src = self.src
        if src is None or self.autocam is not None or self.is_phone():
            return
        if isinstance(src, NetCamera) and src.error and src.get(after=0, timeout=0) is None:
            text = tr("La telecamera di rete non manda la foto: {0}. Durante un lavoro alcuni laser non mandano "
                      "foto; controlla anche che la macchina sia accesa e collegata.", src.error)
        elif self._fermo():
            # 0.23.14: prima la foto restava ferma senza dire niente e ⟳ non riapriva la telecamera
            text = tr("La telecamera non manda più immagini: sotto il piano resta l'ultima foto. Premi ⟳ per "
                      "riaprirla; se non basta, stacca e riattacca il suo cavo USB.")
        elif getattr(src, "black", False):
            text = tr("L'immagine arriva nera. Se la telecamera è quella del laser: chiudi bene il coperchio (sui "
                      "Creality Falcon A1 la telecamera è nel coperchio), accendi la luce e premi ⟳, così "
                      "FreeLaserCut prova un altro modo di leggerla. Se è ancora nera, manda un rapporto da "
                      "Aiuto → Invia un rapporto all'assistenza.")
        else:
            if getattr(self, "_hinted", False):
                self._hinted = False
                self.update_state()
            return
        self._hinted = True
        if self.state.text() != text:
            self.state.setText(text)
            self.state.setStyleSheet(f"color:{C['warn']};")

    def tick(self):
        if self._searching and time.time() - getattr(self, "_search_t0", time.time()) > SEARCH_TIMEOUT:
            # 0.20.0: la ricerca non ha risposto (una telecamera che non si apre e non dice niente): la scritta
            # «Cerco le telecamere…» non resta per sempre e ⟳ torna a funzionare
            self._searching = False
            self.combo.setEnabled(True)
            self.state.setText(tr("La ricerca delle telecamere non ha risposto: premi ⟳ per riprovare."))
            self.state.setStyleSheet(f"color:{C['warn']};")
        self._watch_devices()
        if self.src is None or not self.isVisible() and not self.chk_live.isChecked():
            return
        self._hint()
        frame = self.src.get(after=0, timeout=0.05)
        if frame is None:
            return
        if self.is_phone():  # una foto ferma: sotto il piano c'è già, qui serve solo l'anteprima
            if self.isVisible():
                self._show_preview(frame)
            return
        if (self.model is not None and not self.is_raw() and not isinstance(self.src, camera_mod.CameraSource)
                and tuple(self.model.frame_size) != tuple(self.src.size)):
            self.state.setText(tr("La risoluzione della camera è cambiata: ricalibra"))
        if self.isVisible():
            self._show_preview(frame)
        if self.chk_live.isChecked() and self.can_show():
            self._show_on_bed(frame)

    def _devices_busy(self):
        """Momenti in cui le telecamere del sistema non si contano e la ricerca non riparte da sola."""
        from PySide6.QtWidgets import QApplication

        return bool(self._searching or self.autocam is not None or self.ctl.job_active or self.head.cal is not None
                    or self.head.job is not None or QApplication.activeModalWidget() is not None)

    def _watch_devices(self):
        """0.20.0: una telecamera collegata (o tolta) mentre FreeLaserCut è aperto: si rifà la ricerca da sola. Il
        conto delle telecamere del sistema si fa in un thread, ogni DEVICES_EVERY secondi, e mai durante un lavoro, una
        calibrazione o una ricerca."""
        now = time.time()
        if now - getattr(self, "_dev_t", 0.0) < DEVICES_EVERY or getattr(self, "_dev_busy", False):
            return
        self._dev_t = now
        busy = self._devices_busy()
        n_new = getattr(self, "_dev_n", None)
        if getattr(self, "_dev_seen", None) is not None and n_new is not None and n_new != self._dev_seen:
            if not busy:
                self._dev_seen = n_new
                camera_mod.cam_log(f"telecamere del sistema cambiate: ora {n_new}")
                self.search(manual=True)
        elif n_new is not None:
            self._dev_seen = n_new
        if busy:
            # 0.23.19 (B1 del 22/12): durante un lavoro, una calibrazione, una ricerca o con una finestra a domanda
            # aperta il conto non si fa proprio (prima si faceva e si ignorava): un filo in meno mentre la macchina
            # lavora. Una telecamera collegata intanto si vede al primo conto dopo
            return
        self._dev_busy = True

        def work():
            try:
                self._dev_n = camera_mod.device_count()
            except Exception:  # noqa: BLE001
                self._dev_n = None
            self._dev_busy = False

        threading.Thread(target=work, daemon=True).start()

    def _show_preview(self, frame):
        view = frame.copy()
        for u, v in self.detected:
            cv2.circle(view, (int(u), int(v)), 10, (60, 220, 60), 2, cv2.LINE_AA)
        w = max(self.preview.width() - 8, 200)
        h = int(view.shape[0] * w / view.shape[1])
        self.preview.setPixmap(QPixmap.fromImage(to_qimage(cv2.resize(view, (w, h)))))

    def modello_ora(self):
        """La calibrazione allo spessore del pezzo di adesso (0.23.19); quella salvata, se l'altezza della telecamera
        non è nota o lo spessore è lo stesso. Il conto si rifà solo quando cambia qualcosa."""
        from .ui import autocal_ui as AU

        if self.model is None:
            return None
        ref, h = AU.spessore_ref(self), AU.altezza(self)
        if h is None:
            return self.model
        t = AU.spessore_ora(self.win)
        chiave = (round(ref, 3), round(h, 2), round(t, 3))
        if getattr(self, "_ora_k", None) != chiave or getattr(self, "_ora_di", None) is not self.model:
            self._ora, self._ora_k, self._ora_di = AU.a_spessore(self, self.model, ref, t), chiave, self.model
        return self._ora

    def _spessore_cambiato(self, v):
        from .ui import autocal_ui as AU

        AU.cambia_spessore(self.win, v)

    def mostra_spessore(self):
        """La casella «Spessore del pezzo» si vede solo quando serve: con l'altezza della telecamera nota."""
        from .ui import autocal_ui as AU

        serve = AU.altezza(self) is not None
        self.riga_spessore.setVisible(serve)
        v = AU.spessore_ora(self.win)
        if serve and abs(self.spessore.value() - v) > 1e-6:
            self.spessore.blockSignals(True)
            self.spessore.setValue(v)
            self.spessore.blockSignals(False)

    def _autocal_dopo(self, msg=""):
        """Dopo una calibrazione riuscita con i metodi di precisione: l'Autocalibrazione si accende, e lo si dice."""
        from .ui import autocal_ui as AU

        if not AU.accendi(self.win, solo_se_mai_tolta=True):
            return msg
        return msg + "\n\n" + tr("Ho acceso l'Autocalibrazione: a ogni lavoro controlla la precisione e, se serve, la "
                                 "corregge (Laser → Telecamere → Autocalibrazione…).")

    def _show_on_bed(self, frame):
        if self.is_phone():
            top = self.phone_top  # raddrizzata sui 4 angoli indicati a mano
        elif self.is_raw():
            top = plate_photo.fit_raw(frame, self.bed_size(), PPM)  # così com'è, intera, non allineata
        else:
            top = self.modello_ora().rectify(frame, PPM)
            if self.align is not None and self.chk_align.isChecked():
                from . import head_grid

                top = head_grid.apply_bed_correction(top, self.align, self.bed_size()[1], PPM)
        if top is not None:
            self.win.bed.set_camera_image(to_qimage(top), PPM, self.opacity.value() / 100)

    def snapshot(self):
        if not self.can_show():
            return
        if self.is_phone():
            self._show_on_bed(None)
            return
        frame = self.src.get(after=time.time(), timeout=SHOT_WAIT)
        if frame is not None:
            self._show_on_bed(frame)
        else:
            # 0.23.14: «Scatta ora» senza una foto nuova non resta più in silenzio. Ha aspettato 2 secondi: se in
            # questo tempo la telecamera non ha mandato niente lo si dice subito (l'avviso sparisce da solo appena
            # arriva un fotogramma)
            self._fermo(SHOT_WAIT - 0.5)
            self._hint()

    def show_mosaic(self, img, ppm=PPM):
        """0.20.0: la foto del piano fatta a mosaico con la camera della testa va sotto il piano (resta finché non si
        riaccende la foto dal vivo della camera del piano)."""
        if self.chk_live.isChecked():
            self.chk_live.blockSignals(True)
            self.chk_live.setChecked(False)
            self.chk_live.blockSignals(False)
        self.mosaic = img
        self.mosaic_ppm = ppm
        self.mosaic_on = True
        self.win.bed.set_camera_image(to_qimage(img), ppm, self.opacity.value() / 100)
        self.bg_changed.emit()

    @staticmethod
    def _salva_calibrazione(model, extra):
        """La calibrazione nuova prende il posto di quella di adesso, che resta da parte e nella storia (0.23.19: come
        gli altri modi di calibrare; prima si perdeva)."""
        from .core import autocal_lavori as AL

        try:
            AL.sostituisci(camera_file(), model, extra)
        except (OSError, ValueError):
            model.save(camera_file(), extra)

    def set_align(self, corr):
        """0.20.2: correzione della foto del piano dalla camera della testa (None = nessuna)."""
        self.align = corr
        self.chk_align.setVisible(corr is not None)
        if corr is not None:
            self.chk_align.setChecked(True)
        if self.chk_live.isChecked():
            self.snapshot()

    def can_align(self):
        """Si può allineare la foto del piano con la camera della testa? None oppure il motivo."""
        if self.src is None or self.is_raw() or self.is_phone() or self.model is None or self.misura_diversa():
            return tr("Serve la camera del piano calibrata")
        return None

    def clear_mosaic(self):
        """0.20.2 (Leone, 15/11): toglie dal piano la foto a mosaico; la foto dal vivo, se accesa, resta."""
        had = getattr(self, "mosaic", None) is not None
        self.mosaic = None
        self.mosaic_on = False
        if had and not self.chk_live.isChecked():
            self.win.bed.clear_camera()
        self.bg_changed.emit()
        return had

    def on_live(self, on):
        # 0.20.5: la foto a mosaico non si butta più quando si accende la foto dal vivo: resta in memoria e si
        # rimette sotto il piano con il pulsante dello sfondo accanto alle schede dei piani (si toglie con «Togli
        # la foto dal piano»). Sotto il piano c'è sempre una foto sola.
        self.mosaic_on = False
        if not on:
            self.win.bed.clear_camera()
        else:
            self.snapshot()
        self.bg_changed.emit()

    # ---------------------------------------------------------------- sfondo del piano (0.20.5)
    BG_MODES = ("camera", "mosaic", "none")

    def bg_modes(self):
        """Gli sfondi del piano che si possono scegliere adesso, nell'ordine del giro: «camera» (la foto dal vivo
        della camera del piano, o la foto dal telefono) solo se c'è qualcosa da mostrare, «mosaic» (la foto a
        mosaico fatta con la camera della testa) solo se è stata fatta, «none» (piano bianco) sempre."""
        out = []
        if self.can_show():
            out.append("camera")
        if self.mosaic is not None:
            out.append("mosaic")
        out.append("none")
        return out

    def bg_mode(self):
        """Lo sfondo che c'è adesso sotto il piano."""
        if self.chk_live.isChecked():
            return "camera"
        if self.mosaic is not None and self.mosaic_on:
            return "mosaic"
        return "none"

    def set_bg_mode(self, mode):
        """Mette sotto il piano lo sfondo chiesto, se si può. -> lo sfondo che c'è dopo."""
        if mode not in self.bg_modes() or mode == self.bg_mode():
            return self.bg_mode()
        if mode == "camera":
            self.chk_live.setChecked(True)  # on_live: scatta la foto e la mette sotto il piano
        elif mode == "mosaic":
            self.show_mosaic(self.mosaic, self.mosaic_ppm)  # spegne da sola la foto dal vivo
        else:
            if self.chk_live.isChecked():
                self.chk_live.setChecked(False)  # on_live: toglie la foto
            else:
                self.mosaic_on = False
                self.win.bed.clear_camera()
                self.bg_changed.emit()
        return self.bg_mode()

    def next_bg(self):
        """Il pulsante accanto alle schede dei piani: passa allo sfondo successivo fra quelli disponibili."""
        modes = self.bg_modes()
        cur = self.bg_mode()
        return self.set_bg_mode(modes[(modes.index(cur) + 1) % len(modes)] if cur in modes else modes[0])

    # ---------------------------------------------------------------- calibrazione
    def _zero_noto(self, after_home):
        """La macchina sa dov'è lo zero? Con i finecorsa si propone l'homing (after_home: cosa rifare dopo); senza, la
        persona conferma lo 0 (0.25.0, #47)."""
        from .ui import zero_mano

        if self.ctl.homed:
            return True
        if zero_mano.senza_homing(self.win):
            return zero_mano.conferma(self, self.win, tr("AutoCam"))
        ans = QMessageBox.question(
            self, tr("AutoCam"),
            tr("Prima serve l'homing: la calibrazione si basa sulle coordinate assolute della macchina.\n\n"
               "Faccio l'homing adesso? Al termine la calibrazione parte da sola."))
        if ans == QMessageBox.Yes:
            self._cal_after_home = after_home
            self.ctl.home()
        return False

    def _homing_rifiutato(self):
        """L'homing chiesto per calibrare è stato rifiutato: si riparte da capo, questa volta con lo 0 a mano."""
        then, self._cal_after_home = self._cal_after_home, False
        if then:
            QTimer.singleShot(0, then if callable(then) else self.calibrate)

    def _ready_for_machine(self, after_home):
        """Controlli comuni prima di muovere la testa per la camera. after_home: cosa rifare dopo l'homing."""
        why = self._cal_missing()
        if why:
            self.cal_text.setText(why)
            return False
        if self.ctl.job_active or self.ctl.checking:  # anche durante la verifica: dopo, il lavoro parte da solo
            QMessageBox.warning(self, tr("AutoCam"), tr("C'è un lavoro in corso."))
            return False
        if not self._zero_noto(after_home):
            return False
        if self.ctl.last_status.get("state") == "Alarm":
            QMessageBox.warning(self, tr("AutoCam"), tr("La macchina è in allarme: sblocca o fai l'homing prima."))
            return False
        return True

    def manual_points(self):
        """0.17.5: foto dei dischi già incisi (testa parcheggiata) e punti messi a mano."""
        if not self._ready_for_machine(self.manual_points):
            return
        ans = QMessageBox.question(
            self, tr("Punti a mano"),
            tr("Il cartone con i dischi incisi dalla calibrazione deve essere ancora dove è stato inciso, e la camera "
               "non deve essersi spostata.\n\nLa testa si sposta fuori dall'inquadratura (laser spento), la camera fa "
               "una foto e poi metti tu i cerchietti sui dischi: FreeLaserCut ti dice quale cercare.\n\nProcedo?"))
        if ans != QMessageBox.Yes:
            return
        self._start_autocam("photo")

    def _camera_del_piano_ok(self):
        """0.23.19 (rapporto EF6B): calibrare con la webcam del portatile non può riuscire. Se la camera aperta ha il
        nome di una webcam integrata e ce n'è un'altra, lo dico prima di muovere la macchina e propongo l'altra."""
        idx = getattr(self.src, "index", None)
        altra = camera_mod.altra_camera_esterna(idx)
        if altra is None:
            return True
        box = QMessageBox(QMessageBox.Warning, tr("Calibrazione della camera"),
                          tr("La camera scelta è «{0}»: dal nome sembra la webcam del computer, che non vede il piano del "
                             "laser. Con questa la calibrazione non può riuscire.\n\nC'è anche «{1}»: è probabilmente "
                             "quella del laser.", camera_mod.NAMES.get(idx, ""), altra[1]), parent=self)
        usa = box.addButton(tr("Usa «{0}»", altra[1]), QMessageBox.AcceptRole)
        box.addButton(tr("Continua con questa"), QMessageBox.DestructiveRole)
        annulla = box.addButton(tr("Annulla"), QMessageBox.RejectRole)
        box.setDefaultButton(usa)
        box.exec()
        if box.clickedButton() is usa:
            i = self.combo.findData(altra[0])
            if i >= 0:
                self.combo.setCurrentIndex(i)
                self._remember_choice(i)
            self.state.setText(tr("Aperta «{0}»: controlla che si veda il piano, poi rifai la calibrazione.", altra[1]))
            return False
        return box.clickedButton() is not annulla

    def _start_autocam(self, method):
        from .ui import area_gate

        if self.win.calibrazione_in_corso():  # 0.23.19: una procedura per volta, da qualunque strada arrivi la seconda
            self.cal_text.setText(tr("C'è una calibrazione in corso: aspetta che finisca, o fermala."))
            return
        if not self._camera_del_piano_ok():
            return

        if self.ctl.job_active or self.ctl.checking:  # partito mentre si rispondeva alle domande
            self.cal_text.setText(tr("C'è un lavoro in corso."))
            return
        # 0.23.17 (rapporto 9317): con l'area del profilo più grande della macchina la testa va a sbattere
        if not area_gate.check(self, self.win, "calibrazione della camera del piano"):
            return
        self.detected = []
        self.autocam = AutoCam(self.ctl, self.src, self.win.profile, grid_n=5, method=method)
        # 0.23.12: solo dove poi si incide (la sola foto dei dischi già incisi non ne ha bisogno)
        self.autocam.keep_motors = method != "photo" and self.motori.attiva()
        self.autocam.zero_a_mano = not self.ctl.homed  # 0.25.0: qui si arriva solo con lo 0 confermato dalla persona
        park = (self.saved or {}).get("park")
        if method == "photo" and isinstance(park, (list, tuple)) and len(park) == 2:
            self.autocam.park_hint = tuple(float(v) for v in park)
        self.autocam.progress.connect(self.on_progress)
        self.autocam.detected.connect(self.on_detected)
        self.autocam.need_user.connect(self.on_need_user)
        self.autocam.photo_ready.connect(self.open_points)
        self.autocam.finished.connect(self.on_finished)
        self.chk_live.setChecked(False)
        self.btn_cal.setEnabled(False)
        self.btn_manual.setEnabled(False)
        self.btn_cancel.show()
        self.cal_bar.show()
        self.cal_bar.setValue(0)
        self.method.setEnabled(False)
        self.combo.setEnabled(False)
        self.autocam.start()

    def open_points(self, ac):
        """Finestra dei punti a mano sulla foto dei dischi (dopo la calibrazione o dalla foto nuova)."""
        from .ui.dialogs_campoints import CameraPointsDialog

        if ac is None or ac.last_photo is None:
            return None
        p = self.win.profile
        dlg = CameraPointsDialog(ac.last_photo, camera_mod.griglia_incisa(p), (p.bed_x, p.bed_y), ac.guess, self)
        self._points_dlg = dlg
        ok = dlg.exec() == QDialog.Accepted and dlg.model is not None
        self._points_dlg = None
        if not ok:
            return None
        model = dlg.model
        extra = {"camera_index": self.combo.currentData(), "method": "punti a mano"}
        if ac.park is not None:
            extra["park"] = [float(v) for v in ac.park]
        self._salva_calibrazione(model, extra)
        self.model, self.saved = CameraModel.load(camera_file())
        self.set_align(None)  # 0.20.2: la correzione apparteneva alla calibrazione di prima
        self.chk_live.setChecked(True)
        msg = tr("Calibrazione con i punti a mano: {0} punti, precisione ±{1:.2f} mm (peggiore {2:.2f} mm)",
                 model.n_points or len(dlg.pairs()), model.rms_mm, model.max_mm)
        self.cal_text.setText(self._autocal_dopo(msg))
        self.update_state()
        QMessageBox.information(self, tr("AutoCam"), msg + tr("\n\nLa foto del piano ora è raddrizzata e in scala 1:1."))
        return model

    def scegli_risoluzione(self):
        """1.0: le foto della telecamera a ogni risoluzione, una accanto all'altra: si sceglie quella che vede tutto il
        piano. La calibrazione resta salvata: tornando alla sua misura vale di nuovo."""
        from .ui import risoluzione_ui

        src = self.src
        if not isinstance(src, camera_mod.CameraSource):
            return
        if (self.autocam is not None or self._searching or self.win.calibrazione_in_corso()
                or src.index in camera_mod.OPENING):
            self.cal_text.setText(tr("La telecamera è occupata: riprova quando ha finito."))
            return
        if self.ctl.job_active or self.ctl.checking:
            QMessageBox.warning(self, tr("Risoluzione della telecamera"), tr("C'è un lavoro in corso."))
            return
        idx, prima = src.index, tuple(src.size)
        self._close_src()
        self._searching = True  # niente altre aperture della stessa camera nel frattempo
        self._search_t0 = float("inf")  # finché la finestra è aperta non è una ricerca che non risponde
        try:
            scelta = risoluzione_ui.chiedi(self, idx, prima, self.model.frame_size if self.model else None)
        finally:
            self._searching = False
        if scelta is not None:
            camera_mod.scegli_misura(idx, scelta["modo"], scelta["chiedi"], scelta["misura"])
            camera_mod.dimentica_prima(idx)  # scelta della persona: al prossimo avvio non si torna indietro
            camera_mod.LAST_PROBE.pop(idx, None)
        self.state.setText(tr("Apro la telecamera…"))
        try:
            self.src = camera_mod.CameraSource(idx)
        except Exception as exc:  # noqa: BLE001
            self.src = None
            self.state.setText(tr("Non riesco ad aprire la camera: {0}", exc))
            return
        self.update_state()
        if self.can_show():
            if self.model is not None:
                self.chk_live.setChecked(True)
        elif self.chk_live.isChecked():
            self.chk_live.setChecked(False)
        self._tell_head()

    def _piu_nitida(self):
        """0.25.1: si sta per rifare la calibrazione con una camera letta a bassa risoluzione, tenuta così solo perché
        la calibrazione di adesso è fatta a quella misura. È il momento giusto per cercarne una migliore: si chiede.
        -> False se la camera non si è più riaperta."""
        src = self.src
        if (not isinstance(src, camera_mod.CameraSource) or not camera_mod.poca_risoluzione(src.size)
                or camera_mod.gia_cercata(src.index) or camera_mod.misura_scelta(src.index)):
            return True
        w, h = src.size
        if QMessageBox.question(self, tr("Immagine più nitida"), tr(
                "La telecamera è usata a {0} × {1}. Cerco una risoluzione più alta? Può volerci mezzo minuto.\n\nSe la "
                "trovo, la calibrazione di adesso non vale più e va finita quella nuova. Se ci ripensi, riaprendo "
                "FreeLaserCut torna tutto com'era.", w, h)) != QMessageBox.Yes:
            return True
        idx = src.index
        if (w, h) in camera_mod.TIENI:
            camera_mod.ricorda_prima(idx, src.size)  # se ci ripensa, si torna qui
        self._close_src()
        camera_mod.LAST_PROBE.pop(idx, None)
        camera_mod.TIENI.clear()
        self.state.setText(tr("Apro la telecamera…"))
        try:
            self.src = camera_mod.CameraSource(idx)
        except Exception as exc:  # noqa: BLE001
            self.state.setText(tr("Non riesco ad aprire la camera: {0}", exc))
            return False
        nw, nh = self.src.size
        if nw * nh <= w * h:
            camera_mod.dimentica_prima(idx)
        self.cal_text.setText(tr("Telecamera a {0} × {1}.", nw, nh) if nw * nh > w * h else
                              tr("Non ho trovato di meglio che veda tutto il piano: resta a {0} × {1}.", nw, nh))
        self.update_state()
        return True

    def calibrate(self):
        why = self._cal_missing()
        if why:
            self.cal_text.setText(why)
            return
        if self.ctl.job_active or self.ctl.checking:  # anche durante la verifica: dopo, il lavoro parte da solo
            QMessageBox.warning(self, tr("AutoCam"), tr("C'è un lavoro in corso."))
            return
        if self.win.calibrazione_in_corso():
            self.cal_text.setText(tr("C'è una calibrazione in corso: aspetta che finisca, o fermala."))
            return
        st = self.ctl.last_status.get("state")
        if st != "Alarm" and not self._zero_noto(True):
            return
        if st == "Alarm":
            QMessageBox.warning(self, tr("AutoCam"), tr("La macchina è in allarme: sblocca o fai l'homing prima."))
            return
        if str(st or "").startswith("Door"):  # 0.23.10 (rapporto 0CB6, Hurricane con la camera sul coperchio)
            QMessageBox.warning(self, tr("AutoCam"), tr(
                "La macchina dice che il coperchio è aperto. Chiudilo prima di calibrare: con il coperchio aperto la "
                "scheda non accende il laser, e una camera montata sul coperchio guarda il piano solo da chiuso."))
            return
        if not self._piu_nitida():
            return
        method = self.method.currentData()
        # 1.0: con il raggio invisibile o la potenza dalla manopola (K40) il puntino non parte; «automatico» va ai dischi
        vietato = method in ("auto", "spot") and camera_mod.puntino_vietato(self.win.profile)
        if vietato and method == "spot":
            self.cal_text.setText(camera_mod.perche_niente_puntino())
            return
        txt = (tr("La testa visiterà 25 punti del piano. In ogni punto il laser si accende "
               "all'1–3% per circa due secondi.\n") if method != "target" and not vietato else
               tr("La testa inciderà piccoli cerchi su un cartone che copre il piano, uno alla volta; fra uno e "
                  "l'altro si sposta per lasciare libera la foto.\n"))
        ans = QMessageBox.question(
            self, tr("Calibrazione AutoCam"),
            txt + tr("\nPrima di iniziare:\n•  non spostare la camera durante la calibrazione\n"
                  "•  luce della stanza stabile (niente sole diretto sul piano)\n"
                  "•  occhiali protettivi per {0} indossati\n\nIniziare?", occhiali.per()))
        if ans != QMessageBox.Yes:
            return
        self._start_autocam(method)

    def _on_homed(self, homed, _negative):
        if homed and self._cal_after_home:
            then = self._cal_after_home
            self._cal_after_home = False
            QTimer.singleShot(500, then if callable(then) else self.calibrate)

    def cancel_calibration(self):
        if self.autocam is not None:
            self.autocam.cancel()

    def on_progress(self, i, total, text):
        self.cal_bar.setMaximum(max(total, 1))
        self.cal_bar.setValue(i)
        self.cal_text.setText(text)

    def on_detected(self, pts):
        self.detected = list(pts)

    def on_need_user(self, text):
        box = QMessageBox(self)
        box.setWindowTitle(tr("AutoCam"))
        box.setIcon(QMessageBox.Information)
        box.setText(text)
        box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        box.button(QMessageBox.Ok).setText(tr("Continua"))
        box.button(QMessageBox.Cancel).setText(tr("Annulla"))
        if box.exec() == QMessageBox.Ok:
            self.autocam.continue_()
        else:
            self.autocam.cancel()

    def on_finished(self, model, msg):
        ac = self.autocam
        self.autocam = None
        self._mostra_bordi()  # 1.0: può averne imparato uno
        self.win.bed.clear_trail()  # via i segnini dei puntini di calibrazione
        self.btn_cancel.hide()
        self.method.setEnabled(True)
        self.combo.setEnabled(True)
        if ac is not None and ac.method == "photo":  # la finestra dei punti l'ha già aperta photo_ready
            self.cal_bar.hide()
            if msg:
                self.cal_text.setText(msg)
            self.update_state()
            return
        self.cal_text.setText(msg)
        can_fix = ac is not None and ac.last_photo is not None  # bersaglio inciso: i punti si possono correggere
        if model is not None:
            extra = {"camera_index": self.combo.currentData(), "method": ac.used_method}
            if ac.park is not None:
                extra["park"] = [float(v) for v in ac.park]
            self._salva_calibrazione(model, extra)
            self.model, self.saved = CameraModel.load(camera_file())
            self.set_align(None)  # 0.20.2: la correzione apparteneva alla calibrazione di prima
            self.cal_bar.setValue(self.cal_bar.maximum())
            self.chk_live.setChecked(True)
            box = QMessageBox(self)
            box.setWindowTitle(tr("AutoCam"))
            box.setIcon(QMessageBox.Information)
            box.setText(self._autocal_dopo(msg + tr("\n\nLa foto del piano ora è raddrizzata e in scala 1:1.")))
            fix = None
            if can_fix:
                box.setInformativeText(tr("Se sulla foto del piano qualcosa non torna (per esempio macchie fuori dal "
                                          "cartone prese per dischi), controlla e correggi i punti a mano."))
                fix = box.addButton(tr("Controlla i punti a mano…"), QMessageBox.ActionRole)
            box.addButton(QMessageBox.Ok)
            box.exec()
            if fix is not None and box.clickedButton() is fix:
                self.update_state()
                self.open_points(ac)
        else:
            self.cal_bar.hide()
            if can_fix and not ac._cancel.is_set() and QMessageBox.question(
                    self, tr("AutoCam"), msg + tr("\n\nI dischi sono stati incisi: vuoi mettere tu i punti sulla foto?"),
                    QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes:
                self.update_state()
                self.open_points(ac)
        self.update_state()

    def shutdown(self):
        if self.autocam is not None:
            self.autocam.cancel()
        self.timer.stop()
        self.head.shutdown()
        self._close_src()
