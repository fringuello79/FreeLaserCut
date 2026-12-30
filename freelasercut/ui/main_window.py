# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Finestra principale di FreeLaserCut 0.2: editor completo + controllo macchina."""
import html
import os
import zipfile
import re
import sys
import time

from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QIcon, QKeySequence, QTransform
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDockWidget, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel,
    QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QToolBar, QToolButton, QVBoxLayout, QWidget,
    QWidgetAction,
)

from .. import __version__, diag as _diag, gcode_preview, heartbeat, impostazioni
from ..core import gcode, geom, io_formats, materials, ops, resume, riuso, variables
from ..core.document import Document, GroupShape, ImageShape, PathShape, origins, set_origin
from ..grbl import K40_PORT, SIM_PORT, GrblController, list_serial_ports
from ..grbl_codes import STATE_COLORS
from ..profile import MachineProfile, config_dir, migrate_qsettings
from ..theme import C, QSS, css, tc
from . import style
from .canvas import Canvas
from .dialogs_materials import MaterialLibraryDialog, MaterialTestDialog
from .dialogs import CheckResultDialog, CircularArrayDialog, GridArrayDialog, OffsetDialog, PreviewDialog
from . import incolla, rotella, tool_lock_tab
from .editor import Editor
from .help_mode import HelpMode
from .panels_design import LayersPanel, NumericBar, PaletteBar, PropertiesPanel
from .panels_machine import LaserPanel, MovePanel, choppy_text
from .dialogs_setup import corner_name
from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402
from .. import units

ASSETS = style.ASSETS
STOP_KEYS = ("Ctrl+Pause", "Ctrl+Cancel", "Shift+Esc")  # Stop del lavoro: vedi _build_actions
STATE_IT = {"Idle": tr("Pronta"), "Run": tr("In lavoro"), "Jog": "Jog", "Hold": tr("In pausa"), "Door": tr("Porta aperta"),
            "Home": tr("Homing"), "Alarm": tr("Allarme"), "Check": tr("Verifica"), "Sleep": tr("Riposo"), "Disconnesso": tr("Disconnessa"),
            # 0.23.13 (rapporto 9955): collegati ma la scheda non ha ancora risposto; non è «Pronta»
            "Attesa": tr("In attesa"), "Muta": tr("Non risponde")}


PARK_VALE_S = 180.0  # 0.23.11: per quanto vale «dopo questo homing parcheggia» (un homing dura al più un paio di minuti)


def sul_simulatore(ctl):
    """0.23.11 (rapporto A04F, 1/12/2026): collegati al simulatore, non a un laser vero?"""
    return bool(getattr(ctl, "connected", False)) and getattr(ctl, "port", None) == SIM_PORT


def stato_testo(ctl, state, lungo=False):
    """0.23.11 (rapporto A04F: un utente era collegato al simulatore senza saperlo, vedeva «Pronta» e la testa che
    si muoveva sullo schermo, ma il suo laser restava fermo). Lo stato della macchina, con il simulatore detto chiaro."""
    t = STATE_IT.get(state, state)
    if state != "Disconnesso" and sul_simulatore(ctl):
        t += " · " + (tr("simulatore: il laser vero non si muove") if lungo else tr("simulatore"))
    return t

FILE_FILTER = tr("Progetto FreeLaserCut (*.flcut)")
OPEN_FILTER = (tr("Tutti i progetti (*.flcut *.fbrn *.lbrn2 *.lbrn)") + ";;"
               + tr("Progetto FreeLaserCut (*.flcut *.fbrn)") + ";;" + tr("Progetti .lbrn2 e .lbrn (*.lbrn2 *.lbrn)"))
IMPORT_FILTER = (tr("Tutti i formati supportati (*.svg *.dxf *.lbrn2 *.lbrn *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp)")
                 + ";;SVG (*.svg);;DXF (*.dxf);;" + tr("Immagini (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp)"))
# 0.18.3: circuiti stampati. Le estensioni si aggiungono al primo filtro senza cambiarne il testo (già tradotto);
# «Tutti i file» serve perché i programmi per circuiti usano anche estensioni loro (il contenuto decide).
_PCB_GLOBS = io_formats.gerber_globs()
# 0.23.12 (Francesco): anche un progetto .flcut si importa dentro quello aperto (estensione aggiunta nello stesso modo)
IMPORT_FILTER = (IMPORT_FILTER.replace(" *.webp)", " *.webp *.flcut " + _PCB_GLOBS + ")", 1)
                 + ";;" + tr("Progetto FreeLaserCut (*.flcut *.fbrn)")
                 + ";;" + tr("Circuiti stampati: Gerber e fori Excellon") + " (" + _PCB_GLOBS + ");;" + tr("Tutti i file (*)"))



BIG_PHOTO_DOTS = 5_000_000  # oltre: chiede conferma prima di preparare il lavoro (tempo, memoria)

class ShrinkLabel(QLabel):
    """0.20.1: scritta della barra in basso che non chiede mai spazio: larghezza minima 0, al massimo la sua
    larghezza massima; il testo che non ci sta si accorcia nel mezzo con «…». Il testo intero resta in fullText()."""

    def __init__(self, text="", parent=None, reserve=0, elide=Qt.ElideMiddle):
        super().__init__(parent)
        self._full = ""
        # 0.20.2: «reserve» = larghezza tenuta quando c'è un testo (numeri che cambiano: il resto non si sposta);
        # senza testo la scritta non occupa niente (Evoluzione2, 15/11: con il laser scollegato la posizione della
        # testa e la velocità, vuote, tenevano 550 px e alla scritta «File: …» non restava spazio)
        self._reserve = int(reserve)
        self._elide_mode = elide
        self.setText(text)

    def setText(self, text):
        self._full = text or ""
        self._elide()
        self.updateGeometry()

    def fullText(self):
        return self._full

    def _elide(self):
        room = max(self.width() - 2, 0) if self.isVisible() else self.maximumWidth()
        QLabel.setText(self, self.fontMetrics().elidedText(self._full, self._elide_mode, room))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def showEvent(self, event):
        super().showEvent(event)
        self._elide()

    def sizeHint(self):
        h = super().sizeHint().height()
        m = self.contentsMargins()
        if not self._full:
            return QSize(0, h)
        want = self.fontMetrics().horizontalAdvance(self._full) + m.left() + m.right() + 4
        if self._reserve:
            want = max(want, self._reserve)
        return QSize(min(want, self.maximumWidth()), h)

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())


class RigheLabel(ShrinkLabel):
    """0.23.19 (Ale, 21/12): numeri della barra in basso su due righe, per occupare metà della larghezza. Ogni riga è
    «nome<TAB>valore»: il nome a sinistra in grigio, il valore a destra in chiaro, così nome e numero stanno sulla
    stessa riga e non si confondono; le righe sono separate da un «a capo». Come ShrinkLabel: vuota non occupa
    spazio, tiene la larghezza riservata (i numeri che cambiano non spostano il resto) e non allarga mai la barra."""

    PAD = 7      # spazio ai lati
    STACCO = 8   # spazio minimo fra il nome e il valore

    def _righe(self, testo):
        return [(r.split("\t", 1) if "\t" in r else ["", r]) for r in (testo or "").split("\n")]

    def _larga(self, testo):
        fm = self.fontMetrics()
        larghe = [fm.horizontalAdvance(n) + (self.STACCO if n else 0) + fm.horizontalAdvance(v)
                  for n, v in self._righe(testo)]
        return max(larghe, default=0)

    def riserva(self, campione):
        """Larghezza da tenere: quella del testo più lungo che potrà comparire."""
        self.ensurePolished()
        self._reserve = self._larga(campione) + 2 * self.PAD
        self.updateGeometry()

    def _elide(self):
        room = max(self.width() - 2 * self.PAD, 0) if self.isVisible() else self.maximumWidth()
        if self._larga(self._full) <= room:
            QLabel.setText(self, self._full)
            return
        fm = self.fontMetrics()
        QLabel.setText(self, "\n".join(fm.elidedText(r.replace("\t", " "), self._elide_mode, room)
                                       for r in self._full.split("\n")))

    def _passo(self):
        # distanza fra le due righe: le lettere occupano meno dell'altezza dichiarata dal carattere (sopra le
        # maiuscole c'è del vuoto), quindi le righe possono stare più vicine senza toccarsi e la barra non cresce
        fm = self.fontMetrics()
        return fm.ascent() + 2

    def _alta(self):
        return 2 * self._passo()

    def sizeHint(self):
        if not self._full:
            return QSize(0, self._alta())
        want = max(self._larga(self._full) + 2 * self.PAD, self._reserve)
        return QSize(min(want, self.maximumWidth()), self._alta())

    def minimumSizeHint(self):
        return QSize(0, self._alta())

    def paintEvent(self, _event):
        from PySide6.QtGui import QPainter

        if not self._full:
            return
        p = QPainter(self)
        p.setFont(self.font())
        passo = self._passo()
        righe = self._righe(QLabel.text(self))
        y0 = (self.height() - passo * len(righe)) // 2
        x0, x1 = self.PAD, self.width() - self.PAD
        grigio, chiaro = QColor(style.C["muted"]), QColor(style.C["text"])
        p.setPen(QColor(style.C["border"]))
        p.drawLine(0, 4, 0, self.height() - 5)  # filo a sinistra: separa un gruppo di numeri dall'altro
        for i, (nome, valore) in enumerate(righe):
            r = QRectF(x0, y0 + i * passo, max(x1 - x0, 0), passo)
            if nome:
                p.setPen(grigio)
                p.drawText(r, int(Qt.AlignLeft | Qt.AlignVCenter), nome)
            p.setPen(chiaro if nome else grigio)
            p.drawText(r, int((Qt.AlignRight if nome else Qt.AlignLeft) | Qt.AlignVCenter), valore)
        p.end()


class PortCombo(QComboBox):
    """0.23.12 (Francesco): la tendina delle porte rilegge l'elenco ogni volta che la si apre. Prima lo leggeva
    all'avvio e con il pulsante «Cerca di nuovo le porte USB»: una macchina collegata dopo l'avvio si vedeva in
    «Riconosci la macchina» (che le porte le legge quando si apre) ma non qui."""

    def __init__(self, before_popup=None, parent=None):
        super().__init__(parent)
        self.before_popup = before_popup

    def showPopup(self):
        if self.before_popup is not None:
            try:
                self.before_popup()
            except Exception:  # noqa: BLE001 — l'elenco di prima resta e la tendina si apre comunque
                pass
        super().showPopup()


MANUAL_PORT = "__porta_a_mano__"  # voce in fondo alla tendina delle porte (0.20.9)


def manual_port_problem(port):
    """Perché una porta scritta a mano non va (testo), o None. Su Linux deve essere un file in /dev che c'è; su
    Windows un nome COM; altrove basta che non sia vuota."""
    port = str(port or "").strip()
    if not port:
        return tr("Scrivi il nome della porta.")
    if len(port) > 120 or "\n" in port:
        return tr("Il nome della porta non è valido.")
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        if not port.startswith("/dev/"):
            return tr("Su questo sistema la porta comincia con /dev/ (per esempio /dev/ttyCH341USB0).")
        if not os.path.exists(port):
            return tr("La porta {0} non c'è: il laser è acceso e collegato?", port)
        return None
    if sys.platform == "win32" and not re.match(r"^(\\\\\.\\)?COM\d{1,3}$", port, re.I):
        return tr("Su Windows la porta si chiama COM seguito da un numero (per esempio COM8).")
    return None


# 0.21.0: tasti per muovere la testa (valgono in tutte le finestre del programma, anche Stampa e taglia)
KB_JOG = {"left": "Alt+Shift+Left", "right": "Alt+Shift+Right", "up": "Alt+Shift+Up", "down": "Alt+Shift+Down",
          "z_up": "Alt+Shift+PgUp", "z_down": "Alt+Shift+PgDown", "origin": "Alt+Home",
          "glow": "Alt+Shift+L"}  # 0.21.2: Lucciola (Alt+L apre il menu Laser)
KB_STEPS = (0.1, 1.0, 10.0, 50.0, 100.0)  # Alt+1 … Alt+5, gli stessi passi della scheda Movimento


RIPRESA_ANSWER = None  # solo per le prove: "riprendi", "capo" o "annulla" alla domanda di _chiedi_ripresa

DOPPIE_MAX = 5000  # forme: oltre non si cercano le doppie prima dell'avvio


class MainWindow(QMainWindow):
    # dopo la connessione: se la scheda non ha ancora risposto, avviso (velocità della porta). 0.17.3: 9 s, perché prima
    # FreeLaserCut prova da solo Ctrl+X (2,5 s) e il riavvio dalla porta USB (4 s, poi 3 s per l'avvio della scheda)
    SILENT_MS = 9000

    def __init__(self):
        super().__init__()
        rotella.installa()  # 0.23.10 (Francesco): la rotella non cambia i menu a scelta che non hai cliccato
        self.qs = migrate_qsettings()
        # 0.23.12 (Novità delle versioni): prima che qualcuno scriva, si guarda se è una prima installazione
        self._novita_prima = not any(not k.startswith("_") for k in self.qs.allKeys())
        self._camera_default_first_install()
        self._load_layer_defaults()  # 0.23.4: livelli di partenza dei progetti nuovi (prima di creare il documento)
        try:  # 0.22.1: punti per pollice degli SVG senza unità (0 = li capisce da solo)
            io_formats.SVG_PPI = int(self.qs.value("svg_ppi", 0) or 0)
        except (TypeError, ValueError):
            io_formats.SVG_PPI = 0
        self.ctl = GrblController()
        from .. import diag

        # registro della comunicazione con la scheda: si salva da solo quando qualcosa va storto
        self.comm_log = diag.CommLog(self.ctl, self)
        self.comm_log.on_stall = self._job_stalled
        from .update_ui import UpdateManager

        self.updates = UpdateManager(self)  # aggiornamento dal programma (Release di GitHub)
        self._update_installer = None
        self.profile = self._load_active_profile()
        if getattr(self.profile, "bed_fixed", None):
            QTimer.singleShot(0, self._profile_bed_fixed)
        if self._profile_fallback:
            QTimer.singleShot(0, self._tell_profile_fallback)  # 0.23.12 (N4): a finestra fatta
        self.editor = Editor(Document())
        self.canvas = Canvas(self.editor, (self.profile.bed_x, self.profile.bed_y))
        self.plane_changed()  # 0.19.3: il file dei progetti è nelle coordinate della macchina (piano ruotato)
        self.bed = self.canvas  # compatibilità con il pannello Camera
        self.job = None
        self.job_preview = None
        self._riuso = riuso.Memoria()  # 0.23.18: l'ultimo lavoro preparato, riusato se niente è cambiato (core/riuso)
        self.job_preview_off = None
        self._pending_start = None
        self._interrupted = None  # (righe, riga raggiunta) per la ripresa
        self._interrupted_raw = None  # 0.25.0: le righe del disegno da cui veniva quel lavoro (per riconoscerlo)
        self._run_raw = None  # …e quelle del lavoro in corso
        self._interrupted_da = None  # la riga che la testa stava eseguendo, se si sa (ctl.job_stop_line)
        self.setWindowTitle(tr("FreeLaserCut"))
        self.setWindowIcon(style.app_icon())
        self.setDockNestingEnabled(True)
        scr = QGuiApplication.primaryScreen().availableGeometry() if QGuiApplication.primaryScreen() else None
        if scr is not None:  # mai più grande dello schermo (barra in basso e tavolozza resterebbero nascoste)
            self.resize(min(1600, scr.width() - 40), min(980, scr.height() - 60))
            self.move(scr.left() + 20, scr.top() + 10)
        else:
            self.resize(1600, 980)

        central = QWidget()
        cv = QVBoxLayout(central)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        self.banner = self._build_banner()
        cv.addWidget(self.banner)
        from .plates import PlateBar

        self._job_plate = None  # piano di lavoro che il laser sta incidendo (uid), None = lavoro non da un piano
        self._interrupted_plate = None
        self.canvas.show_ghosts = self.qs.value("plates/ghosts", "true") in (True, "true")
        self.plate_bar = PlateBar(self)  # linguette sul bordo del piano, sopra la tela
        from .plates import PlateOverview

        self.plate_overview = PlateOverview(self)  # tutti i piani affiancati (si apre dalle linguette)
        from .notes_tab import NotesTab

        self.notes_tab = NotesTab(self)  # 0.23.5: linguetta «Note» in basso a destra del piano (Costanzo)
        cv.addWidget(self.canvas, 1)
        self.setCentralWidget(central)

        heartbeat.beat()
        self._build_actions()
        self._build_menus()
        heartbeat.beat()
        self._build_toolbars()
        self._build_docks()
        from .fire_ui import FireGuard

        self.fire = FireGuard(self, self.qs)  # guardia fiamme (spenta di partenza)
        self._sync_axes()
        from .phone_ui import PhoneControl

        self.phone = PhoneControl(self)  # controllo dal telefono (spento di partenza, solo per la sessione)
        heartbeat.beat()
        self._build_statusbar()
        self._wire()
        heartbeat.beat()
        self.refresh_ports()
        heartbeat.beat()
        self.on_connection(False, "")
        self._update_title()
        # 0.22.9: una finestra in più non si collega da sola (il laser è di una finestra alla volta) e segna che è viva
        from .. import single as _single

        self._window_token = _single.window_token()
        self._window_lock = _single.hold_window(config_dir(), self._window_token)
        if self.qs.value("auto_connect", "true") in (True, "true") and not self._window_token:
            QTimer.singleShot(900, self._auto_connect)
        self._autosave = QTimer(self)
        self._autosave.timeout.connect(self.autosave)
        self._autosave.start(90_000)
        QTimer.singleShot(400, self._offer_recovery)
        self._novita_avvio()  # 0.23.12: confronta solo numeri di versione, non legge file
        if not self._window_token:
            QTimer.singleShot(600, self._offer_saved_job)  # 0.21.0: lavoro rimasto a metà, salvato sul disco
        QTimer.singleShot(200, self._first_run_notice)
        QTimer.singleShot(2200, self._offer_setup)
        QTimer.singleShot(4000, self.updates.startup)
        QTimer.singleShot(1500, self.linux_notice)  # 0.18.0: solo su Linux, una volta
        self.mh_link = None  # 0.18.14: il ricevitore dei disegni di MakerHub (spento finché non lo si chiede)
        self._mh_queue = []
        self.mh_last = None
        QTimer.singleShot(900, self._makerhub_resume)
        try:  # comandi da Claude (MCP): solo da questo PC
            from .. import remote as _remote

            # 0.23.19: spento di serie, si accende da Aiuto → Collega a Claude. Chi l'aveva già usato lo trova acceso
            # e gli si chiede una volta se tenerlo (non gli si spegne di colpo un collegamento che usa).
            scelta = _remote.leggi_scelta()
            da_chiedere = scelta is None and _remote.gia_usato()
            self.remote = _remote.RemoteServer(self, ascolta=bool(scelta) or da_chiedere)
            if scelta is None and not da_chiedere:
                _remote.scrivi_scelta(False)
            elif da_chiedere:
                QTimer.singleShot(3000, self._chiedi_collegamento_claude)
        except Exception:  # noqa: BLE001
            self.remote = None
        geom = self.qs.value("win_geom")
        if geom is not None:
            try:
                self.restoreGeometry(geom)  # posizione, misure ed eventuale "a tutto schermo" dell'ultima volta
            except TypeError:
                pass
        if self._window_token and not (self.isMaximized() or self.isFullScreen()):
            # 0.22.9: la finestra in più non nasce proprio sopra l'altra (self.move qui è il pannello Movimento)
            self.setGeometry(self.geometry().translated(36, 36))
        self._default_state = self.saveState(5)  # disposizione iniziale, per "Ripristina la disposizione"
        state = self.qs.value("win_state_v5")
        self.panels_restored = None  # 0.23.17 (K1): None = niente di salvato; True/False = ripristino riuscito o no
        if state is not None:
            try:
                self.panels_restored = bool(self.restoreState(state, 5))
                for d in self.docks.values():
                    if not d.isVisible():
                        d.show()
            except TypeError:
                pass
        from .banco import ui_mode

        self.ui_mode = ui_mode(self.qs)
        self.banco = None
        if self.ui_mode == "banco":  # interfaccia «Banco»: stessa logica, disposizione diversa
            from .banco import Banco

            self.banco = Banco(self)
            self.acts["fav_bar"].setVisible(False)  # 0.20.7: il Banco non ha la barra in alto
        else:
            self._build_classic_palette()
        # 0.23.6 (in prova): Lucio, l'assistente che risponde alle domande. Solo in italiano e (0.23.8) in inglese; si spegne
        # da Impostazioni → Assistente Lucio. Il motore si carica alla prima domanda
        from . import lucio_ui

        self.lucio = lucio_ui.installa(self)
        self.update_rotary_state()
        from . import cmd_labels

        cmd_labels.label_actions(self)
        # scritte e spiegazioni dei segni del piano: niente con la modalità esperto né durante il lavoro
        self.canvas.hints_allowed = lambda: not self.expert_mode() and not (self.ctl.job_active or self.ctl.checking)
        self.set_help_level(self.help_level(), quiet=True)
        from .. import moduli

        moduli.load_all(self)  # 0.21.2: moduli aggiuntivi (nessuno, se la cartella «moduli» non c'è)

    # ================================================================ azioni
    def _a(self, text, slot=None, shortcut=None, icon=None, tip=None, checkable=False):
        heartbeat.beat()
        a = QAction(text, self)
        if icon:
            a.setIcon(style.icon(icon))
        if shortcut:
            a.setShortcuts([QKeySequence(s) for s in (shortcut if isinstance(shortcut, (list, tuple)) else [shortcut])])
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(f"{text}  ({a.shortcut().toString()})" if shortcut else text)
        a.setCheckable(checkable)
        if slot is not None:
            a.triggered.connect(slot)
        self.addAction(a)
        return a

    def _build_actions(self):
        e, c = self.editor, self.canvas
        A = self._a
        self.acts = {
            "new": A(tr("Nuovo"), self.file_new, "Ctrl+N", "new"),
            "open": A(tr("Apri…"), self.file_open, "Ctrl+O", "open"),
            # 0.22.9 (Ale): due progetti insieme, ognuno nella sua finestra
            "new_window": A(tr("Apri un'altra finestra"), lambda: self.new_window(), None, None,
                            tr("Apre un altro FreeLaserCut accanto a questo, per lavorare su due progetti insieme")),
            "open_in_window": A(tr("Apri in un'altra finestra…"), self.open_in_new_window, None, None,
                                tr("Sceglie un progetto e lo apre in un'altra finestra: questa resta com'è")),
            "save": A(tr("Salva"), self.file_save, "Ctrl+S", "save"),
            "save_as": A(tr("Salva con nome…"), self.file_save_as, "Ctrl+Shift+S"),
            # 0.22.0: la Galleria dei lavori condivisi (in prova finché le regole non sono definitive)
            "gallery_share": A(tr("Condividi nella Galleria…"), self.gallery_share, None, None,
                               tr("Manda questo progetto alla Galleria, dove gli altri lo possono vedere e scaricare")),
            "gallery_open": A(tr("Galleria FreeLaserCut…"), self.gallery_open, None, None,
                              tr("Sfoglia i lavori condivisi dagli altri e aprili come progetto nuovo")),
            # 0.23.8 (in prova): i file sul Google Drive della persona
            "drive_open": A(tr("Apri da Google Drive…"), self.drive_open, None, None,
                            tr("Apre un progetto o importa un disegno o una foto dal tuo Google Drive")),
            "drive_save": A(tr("Salva su Google Drive…"), self.drive_save, None, None,
                            tr("Salva il progetto nel tuo Google Drive")),
            "import": A(tr("Importa…"), self.file_import, "Ctrl+I", "import", "SVG, DXF, PNG, JPG, BMP…"),
            "import_rot": A(tr("Importa ruotato di 90°…"), lambda: self.file_import(turn=True), None, "import",
                            tr("Come «Importa», ma il disegno entra girato di un quarto di giro: per i file disegnati "
                               "nell'altro verso (per esempio in verticale, se il tuo piano è mostrato ruotato)")),
            "export": A(tr("Esporta SVG…"), self.file_export, "Ctrl+Shift+E", "export"),
            # 0.23.5 (Modesto): anche in DXF, per i programmi CAD
            "export_dxf": A(tr("Esporta DXF…"), self.file_export_dxf, None, "export",
                            tr("Salva il disegno come DXF, da aprire nei programmi CAD: un layer per ogni livello")),
            "save_gcode": A(tr("Salva G-code…"), self.save_gcode, "Ctrl+Shift+G", "gcode"),
            "run_file": A(tr("Esegui un file G-code…"), self.run_gcode_file, None, "open"),
            "quit": A(tr("Esci"), self.close, "Ctrl+Q"),
            "plate_new": A(tr("Nuovo piano di lavoro"), lambda: self.plate_bar.new_plate(), "Ctrl+Shift+N", None,
                           tr("Un altro lavoro nello stesso progetto, con la stessa macchina e gli stessi livelli: puoi "
                              "prepararlo mentre il laser incide un altro piano")),
            # 0.23.19 (Ale, 21/12): dal tasto destro su una figura, anche con un piano solo
            "plate_move_new": A(tr("Sposta su un piano nuovo"), lambda: self.plate_bar.move_to_new(), None, None,
                                tr("Crea un piano di lavoro nuovo e ci porta gli oggetti selezionati")),
            "plate_next": A(tr("Piano successivo"), lambda: self.plate_bar.step(1), "Ctrl+PgDown"),
            "plate_prev": A(tr("Piano precedente"), lambda: self.plate_bar.step(-1), "Ctrl+PgUp"),
            "plate_dup": A(tr("Duplica il piano"), lambda: self.plate_bar.duplicate(), None, None,
                           tr("Un piano nuovo con una copia degli oggetti di questo, nelle stesse posizioni")),
            "plate_rename": A(tr("Rinomina il piano…"), lambda: self.plate_bar.rename()),
            "plate_overview": A(tr("Vista d'insieme dei piani"), lambda on: self.plate_bar.overview.setChecked(on),
                                "Ctrl+Shift+O", None, tr("Tutti i piani di lavoro affiancati, in ordine, da guardare "
                                                         "insieme; clic su un piano per modificarlo"), checkable=True),
            "plate_delete": A(tr("Elimina il piano…"), lambda: self.plate_bar.delete()),
            "plate_ghosts": A(tr("Mostra gli altri piani"), lambda on: self.plate_bar.ghosts.setChecked(on), None, None,
                              tr("Gli oggetti degli altri piani di lavoro in grigio, come riferimento"), checkable=True),
            "undo": A(tr("Annulla {0}", "").strip(), e.undo, "Ctrl+Z", "undo"),
            "redo": A(tr("Ripeti"), e.redo, ["Ctrl+Y", "Ctrl+Shift+Z"], "redo"),
            "cut": A(tr("Taglia"), e.cut, "Ctrl+X", "cut"),
            "copy": A(tr("Copia"), e.copy, "Ctrl+C", "copy"),
            # 0.23.10 (Valerio): anche un'immagine copiata nel browser, un SVG o dei file copiati (ui/incolla.py)
            "paste": A(tr("Incolla"), lambda: incolla.incolla(self), "Ctrl+V", "paste"),
            "paste_in_place": A(tr("Incolla sul posto"), lambda: incolla.incolla(self, in_place=True), "Ctrl+Shift+V"),
            "duplicate": A(tr("Duplica"), e.duplicate, "Ctrl+D", "duplicate"),
            "delete": A(tr("Elimina"), e.delete, None, "delete"),
            "select_all": A(tr("Seleziona tutto"), e.select_all, "Ctrl+A", "select_all"),
            "invert_sel": A(tr("Inverti selezione"), e.invert_selection, "Ctrl+Shift+I", "invert_sel"),
            "sel_open": A(tr("Seleziona forme aperte"), e.select_open, None, "open_shapes"),
            "sel_open_fill": A(tr("Seleziona forme aperte sui riempimenti"), lambda: e.select_open(True)),
            "sel_contained": A(tr("Aggiungi le forme contenute"), e.select_contained),
            "to_path": A(tr("Converti in tracciato"), e.convert_to_path, "Ctrl+Shift+C", "to_path"),
            # 0.20.9: deformare a 4 o 16 punti, larghezza delle fessure degli incastri
            "deform4": A(tr("Deforma in prospettiva (4 punti)"), lambda: self.deform("persp"), None, None,
                         tr("Trascina i quattro angoli: il disegno segue in prospettiva. Invio applica, Esc annulla")),
            "deform16": A(tr("Deforma con la griglia (16 punti)"), lambda: self.deform("grid"), None, None,
                          tr("Una griglia di 4 × 4 punti sopra il disegno: trascinandoli il disegno si piega in modo "
                             "morbido. Invio applica, Esc annulla")),
            "slots": A(tr("Cambia la larghezza delle fessure…"), lambda: self.slots_dialog(), None, None,
                       tr("Allarga o stringe gli incastri (per esempio da 3 a 4 mm per un materiale più spesso) "
                          "lasciando il resto del pezzo com'è")),
            "slots_thick": A(tr("Adatta gli incastri allo spessore…"), lambda: self.thickness_dialog(), None, None,
                             tr("Per un materiale di spessore diverso: fessure, fori, tacche e linguette insieme, "
                                "con lo spessore del disegno trovato da solo")),
            "trace": A(tr("Vettorizza immagine…"), self.trace_dialog, "Alt+T", "trace",
                       tr("Trasforma una foto o un disegno in tracciati (contorno o linea centrale)")),
            "photo": A(tr("Prepara foto…"), self.photo_dialog, "Ctrl+Alt+F", "photo_prep",
                       tr("Ritaglio, regolazioni, sfondo, forma e metodo di incisione con l'anteprima dei punti veri; "
                          "oppure la foto diventa linee e riempimenti")),
            "close_paths": A(tr("Chiudi tracciati…"), self.close_paths_dialog, None, "close_path"),
            "join": A(tr("Unisci estremi"), e.auto_join, "Alt+J", "join"),
            # 0.19.5: i tasti J e Maiusc+J li gestisce lo strumento Nodi; qui solo scritti accanto alla voce del menu
            "node_join": A(tr("Unisci nodi") + "\tJ", lambda: self._node_join("merge"), None, "join"),
            # 0.22.6 (rapporto 0573): i comandi dei nodi anche dal tasto destro, non solo con le lettere
            "node_break": A(tr("Spezza qui") + "\tB", lambda: self._node_cmd(Qt.Key_B), None, None,
                            tr("Spezza il tracciato nel nodo: un tracciato chiuso si apre, uno aperto diventa due pezzi "
                               "(poi «Separa» li divide in oggetti)")),
            "node_delete": A(tr("Elimina nodo") + "\tD", lambda: self._node_cmd(Qt.Key_D), None, None),
            "node_corner": A(tr("Nodo ad angolo") + "\tC", lambda: self._node_cmd(Qt.Key_C), None, None),
            "node_smooth": A(tr("Nodo morbido") + "\tS", lambda: self._node_cmd(Qt.Key_S), None, None),
            "node_fillet": A(tr("Raccorda l'angolo…") + "\tA", lambda: self._node_cmd(Qt.Key_A), None, None),
            # 0.23.18 (Ale, 16/12): comandi nuovi, anche nella barretta dei nodi
            "node_symmetric": A(tr("Maniglie simmetriche"), lambda: self._node_run("symmetric"), None, None),
            "node_nohandles": A(tr("Togli le maniglie"), lambda: self._node_run("nohandles"), None, None),
            "node_curve": A(tr("Rendi curvo il tratto"), lambda: self._node_run("curve"), None, None),
            "node_insert": A(tr("Inserisci un nodo qui") + "\tI", lambda: self._node_cmd(Qt.Key_I), None, None),
            "node_mid": A(tr("Nodo a metà del tratto") + "\tM", lambda: self._node_cmd(Qt.Key_M), None, None),
            "node_straight": A(tr("Raddrizza il tratto") + "\tL", lambda: self._node_cmd(Qt.Key_L), None, None),
            "node_cut_seg": A(tr("Togli il tratto") + "\tD", lambda: self._node_cmd(Qt.Key_D), None, None),
            "node_connect": A(tr("Collega nodi") + "\t" + tr("Maiusc+J"), lambda: self._node_join("connect"), None,
                              "join"),
            "break": A(tr("Scomponi"), e.break_apart, "Alt+B", "break"),
            "reverse": A(tr("Inverti direzione di taglio"), e.reverse),
            "duplicates": A(tr("Elimina duplicati"), e.delete_duplicates, "Alt+D", "duplicates"),
            "offset": A(tr("Offset forme…"), self.offset_dialog, "Alt+O", "offset"),
            "laser_here": A(tr("Porta il laser qui"), self._laser_here, None, "position",
                            tr("La testa va nel punto del piano dove hai fatto clic con il tasto destro")),
            "simplify": A(tr("Semplifica tracciati…"), self.simplify_dialog, "Ctrl+Alt+S", "simplify",
                          tr("Meno nodi, curve lisce e tratti dritti entro una tolleranza in mm: per vettorizzazioni "
                             "e DXF pesanti")),
            # 0.23.13 (Ale, 6/12): la scelta del livello raggiungibile da ogni parte (menu, ricerca, menu radiale)
            "change_layer": A(tr("Cambia livello (colore)…"), self.change_layer, None, "layers"),
            "lock": A(tr("Blocca"), lambda: e.lock(True), "Ctrl+L", "lock"),
            "unlock": A(tr("Sblocca"), lambda: e.lock(False), "Ctrl+Shift+L", "unlock"),
            "group": A(tr("Raggruppa"), e.group, "Ctrl+G", "group"),
            "ungroup": A(tr("Separa"), e.ungroup, "Ctrl+U", "ungroup"),
            "weld": A(tr("Salda"), e.weld, "Ctrl+W", "weld"),
            "union": A(tr("Unione"), lambda: e.boolean("union"), None, "union"),
            "difference": A(tr("Differenza (la prima meno la seconda)"), lambda: e.boolean("difference"), None, "subtract"),
            "intersection": A(tr("Intersezione"), lambda: e.boolean("intersection"), None, "intersect"),
            "xor": A(tr("Esclusione"), lambda: e.boolean("xor"), None, "exclude"),
            # 0.21.0 (richiesta di un utente Linux): ritaglio dei vettori, con una forma o con il piano
            "crop_shape": A(tr("Ritaglia con la forma"), e.crop_with_shape, None, "intersect",
                            tr("La forma chiusa più in alto fra quelle selezionate ritaglia le altre: resta solo quello "
                               "che le sta dentro. Le linee restano linee, i riempimenti restano chiusi")),
            "crop_bed": A(tr("Ritaglia al piano"), lambda: e.crop_to_bed(self.profile.bed_x, self.profile.bed_y), None,
                          None, tr("Toglie le parti dei disegni che escono dal piano di lavoro (i selezionati, o tutto "
                                   "se non c'è niente selezionato)")),
            # 0.20.3 (Evoluzione2): la foto si vede e si incide solo dentro una forma del disegno
            "photo_clip": A(tr("Ritaglia la foto con la forma"), e.clip_photo, None, None,
                            tr("Seleziona una foto e una forma chiusa che le sta sopra (cuore, stella, testo…): la foto "
                               "si vede e si incide solo dentro la forma. La forma resta come contorno, non incisa; "
                               "per tagliarla: Contorno da tagliare")),
            "photo_unclip": A(tr("Togli il ritaglio"), e.unclip_photo, None, None,
                              tr("La foto ritagliata con una forma torna intera; la forma torna sul suo livello")),
            # 0.20.6 (Evoluzione2): incidere la foto e poi tagliarla sul suo contorno
            "photo_cut_outline": A(tr("Contorno da tagliare…"), self.cut_outline_dialog, None, None,
                                   tr("Della foto ritagliata con una forma crea il contorno da tagliare (sul livello "
                                      "attivo), anche un po' più largo o più stretto; si sposta insieme alla foto")),
            "flip_h": A(tr("Rifletti orizzontalmente"), lambda: e.flip(True), "Ctrl+Shift+H", "flip_h"),
            "flip_v": A(tr("Rifletti verticalmente"), lambda: e.flip(False), "Ctrl+Alt+V", "flip_v"),
            "rot_cw": A(tr("Ruota di 90° in senso orario"), lambda: e.rotate(-90), ".", "rot_cw"),
            "rot_ccw": A(tr("Ruota di 90° in senso antiorario"), lambda: e.rotate(90), ",", "rot_ccw"),
            "align_left": A(tr("Allinea a sinistra"), lambda: self._arrange("left"), "Alt+Left", "align_left"),
            "align_right": A(tr("Allinea a destra"), lambda: self._arrange("right"), "Alt+Right", "align_right"),
            "align_top": A(tr("Allinea in alto"), lambda: self._arrange("top"), "Alt+Up", "align_top"),
            "align_bottom": A(tr("Allinea in basso"), lambda: self._arrange("bottom"), "Alt+Down", "align_bottom"),
            "align_hcenter": A(tr("Centra in orizzontale"), lambda: self._arrange("hcenter"), None, "align_hcenter"),
            "align_vcenter": A(tr("Centra in verticale"), lambda: self._arrange("vcenter"), None, "align_vcenter"),
            "align_center": A(tr("Centra i centri"), lambda: self._arrange("center"), "Alt+C"),
            "dist_h": A(tr("Distribuisci spazi orizzontali"), lambda: self._arrange("distribute", "h", "gap"), None, "dist_h"),
            "dist_v": A(tr("Distribuisci spazi verticali"), lambda: self._arrange("distribute", "v", "gap"), None, "dist_v"),
            "dist_hc": A(tr("Distribuisci centri orizzontali"), lambda: self._arrange("distribute", "h", "center")),
            "dist_vc": A(tr("Distribuisci centri verticali"), lambda: self._arrange("distribute", "v", "center")),
            "same_w": A(tr("Stessa larghezza della prima selezionata"), lambda: e.same_size("w")),
            "same_h": A(tr("Stessa altezza della prima selezionata"), lambda: e.same_size("h")),
            "ties_clear": A(tr("Togli le quote"), self.clear_ties, None, None,
                            tr("Gli oggetti selezionati smettono di seguire il loro riferimento")),
            "ties_show": A(tr("Quote"), self._toggle_ties, None, None,
                           tr("Mostra le quote sul piano (non si incidono)"), checkable=True),
            "grid_array": A(tr("Serie a griglia…"), self.grid_array_dialog, "Alt+A", "grid_array"),
            "circ_array": A(tr("Serie circolare…"), self.circ_array_dialog, None, "circ_array"),
            "along_path": A(tr("Copia lungo un tracciato…"), self.along_path_dialog),
            "nest": A(tr("Ottimizza lo spazio (nesting)…"), self.nest_dialog, "Alt+N", "nest",
                      tr("Sistema i pezzi sul materiale sprecandone il meno possibile")),
            "common_lines": A(tr("Unisci le linee di taglio comuni"), self.common_lines_cmd, None, "common_lines",
                              tr("I lati che due pezzi hanno in comune si tagliano una volta sola")),
            "front": A(tr("Porta in primo piano"), lambda: e.order("front"), "Ctrl+Shift+Up", "front"),
            "back": A(tr("Porta in fondo"), lambda: e.order("back"), "Ctrl+Shift+Down", "back"),
            "zoom_in": A(tr("Ingrandisci"), lambda: c.zoom_by(1.25), ["Ctrl++", "Ctrl+="], "zoom_in"),
            "zoom_out": A(tr("Riduci"), lambda: c.zoom_by(0.8), "Ctrl+-", "zoom_out"),
            "fit": A(tr("Adatta al piano"), c.fit_bed, "Ctrl+0", "fit"),
            "fit_sel": A(tr("Adatta alla selezione"), c.fit_selection, "Ctrl+Shift+0"),
            "filled": A(tr("Vista riempita"), self._toggle_filled, "Alt+W", checkable=True),
            "grid": A(tr("Griglia"), self._toggle_grid, "Ctrl+'", "grid", checkable=True),
            "snap_grid": A(tr("Aggancia alla griglia"), lambda x: self._set_snap("snap_grid", x), "Shift+F9", "grid",
                           checkable=True),
            "snap_obj": A(tr("Aggancia agli oggetti"), lambda x: self._set_snap("snap_objects", x), "F9", "magnet",
                          checkable=True),
            "light_bed": A(tr("Piano chiaro"), self._toggle_light_bed, None, checkable=True),
            "dither_prev": A(tr("Mostra il dithering delle immagini"), self._toggle_dither, checkable=True),
            # 0.20.7: la scia arancione di quello che il laser ha già inciso, durante il lavoro
            "show_trail": A(tr("Scia dell'incisione sul piano"), self._toggle_trail, None, checkable=True),
            # 0.20.9: guide tirate fuori dai righelli
            "guides_show": A(tr("Guide"), lambda x: self._set_guides_opt("show_guides", x), None, None,
                             tr("Trascina dal righello in alto o da quello a sinistra per tirare fuori una guida; "
                                "riportala sul righello per toglierla"), checkable=True),
            "guides_snap": A(tr("Aggancia alle guide"), lambda x: self._set_guides_opt("snap_guides", x), None, None,
                             checkable=True),
            "guides_add": A(tr("Guida a misura…"), lambda: self.add_guide_dialog(), None, None,
                            tr("Una guida orizzontale o verticale nel punto esatto che scrivi")),
            "guides_clear": A(tr("Togli tutte le guide"), lambda: self.clear_guides(), None, None),
            "connect": A(tr("Connetti / disconnetti la macchina"), lambda: self.toggle_connection(), "Ctrl+K", "connect"),
            "home": A(tr("Homing"), self.home_user, "Ctrl+H", "home"),
            "unlock_m": A(tr("Sblocca macchina ($X)"), self.ctl.unlock, None, "unlock"),
            # 0.21.0 (richiesta di un utente Linux): la testa si muove con la tastiera anche con oggetti selezionati e
            # con la finestra Stampa e taglia davanti; passo, Z e origine senza il mouse
            "kb_left": A(tr("Testa a sinistra di un passo"), lambda: self.kb_jog(-1, 0), KB_JOG["left"]),
            "kb_right": A(tr("Testa a destra di un passo"), lambda: self.kb_jog(1, 0), KB_JOG["right"]),
            "kb_up": A(tr("Testa in alto di un passo"), lambda: self.kb_jog(0, 1), KB_JOG["up"]),
            "kb_down": A(tr("Testa in basso di un passo"), lambda: self.kb_jog(0, -1), KB_JOG["down"]),
            "kb_z_up": A(tr("Asse Z su di un passo"), lambda: self.kb_jog_z(1), KB_JOG["z_up"]),
            "kb_z_down": A(tr("Asse Z giù di un passo"), lambda: self.kb_jog_z(-1), KB_JOG["z_down"]),
            "kb_goto0": A(tr("Testa all'origine di lavoro (X0 Y0)"), lambda: self.kb_goto0(), KB_JOG["origin"]),
            "kb_glow": A(tr("Lucciola: accendi / spegni"), lambda: self.kb_glow(), KB_JOG["glow"]),  # 0.21.2
            **{f"kb_step_{i}": A(tr("Passo del jog: {0:g} mm", st), lambda _=False, st=st: self.kb_step(st), f"Alt+{i}")
               for i, st in enumerate(KB_STEPS, 1)},
            # 0.23.18 (rapporto B945): il comando Contorno (menu, scorciatoia, barra personalizzata) fa come il
            # pulsante del pannello Laser: con il puntino se «Il pulsante Contorno usa sempre il puntino» è spuntato.
            # Prima era sempre a laser spento
            "frame": A(tr("Contorno"), lambda: self.frame_job(self._frame_kind()), "Ctrl+Shift+F", "frame"),
            "verify": A(tr("Verifica il lavoro"), self.verify_job, "Ctrl+Shift+K", "verify"),
            "start": A(tr("Avvia il lavoro"), self.start_job, "Ctrl+Return", "play"),
            "pause": A(tr("Pausa / riprendi"), self._toggle_pause, "Ctrl+Space", "pause"),
            # 0.19.2: «Ctrl+Break» non è un nome di tasto per Qt (la scorciatoia non esisteva). Ctrl+Pausa arriva
            # come Ctrl+Cancel su Windows e come Ctrl+Pause altrove; Maiusc+Esc c'è su ogni tastiera, portatili compresi
            "stop": A(tr("Stop"), self.ctl.stop_job, list(STOP_KEYS), "stop"),
            "preview": A(tr("Anteprima…"), self.preview_job, "Alt+P", "preview"),
            "exact_shape": A(tr("Crea forma con misure esatte…"), self.exact_shape_dialog, "Ctrl+Alt+N", "ruler_add",
                             tr("Rettangolo, cerchio, poligono o forma della galleria con larghezza, altezza e posizione precise")),
            "code": A(tr("Codice QR o a barre…"), self.code_dialog, "Ctrl+Alt+Q", "qr",
                      tr("QR, Code 128, EAN-13, EAN-8, UPC-A, Code 39, anche con numeri di serie")),
            "relief": A(tr("Rilievo 3D su tavola (in prova)…"), self.relief_dialog, None, "sculpt",
                        tr("Scolpisce la tavola intera a strati, a testa ferma, da un'immagine in grigi o da un modello "
                           "3D, con il test di profondità obbligatorio")),
            "cook": A(tr("Free Laser Cook (in prova)…"), self.cook_dialog, None, "chef_hat",
                      tr("Cuoce un alimento a laser sfocato: ricette con dose per passata, passate, giro, griglia, "
                         "firma e aroma del legno, con le dovute accortezze")),
            # 0.22.3: raccoglie dati veri dalle K40 e dalle Ruida dei tester (in prova, il laser non si accende mai)
            "study_machine": A(tr("Studia la macchina (in prova)…"), self.study_machine_dialog, None, None,
                               tr("Prove guidate su una K40 (scheda M2 Nano) o su un laser con scheda Ruida: dati "
                                  "veri per insegnare a FreeLaserCut a usarle, a laser sempre spento")),
            # 0.23.6: registra il traffico USB dell'incisore con qualsiasi programma (in prova)
            "usb_recorder": A(tr("Registratore USB dell'incisore (in prova)…"), self.usb_recorder_dialog, None, None,
                              tr("Registra che cosa passa sul cavo USB fra il PC e l'incisore, per l'assistenza")),
            # 0.23.7 (Ale, 29/11): prova e taratura del rilevatore in testa dentro FreeLaserCut (in prova)
            "rilevatore": A(tr("Rilevatore in testa: prova e taratura (in prova)…"), self.rilevatore_dialog, None, None,
                            tr("Trova la scheda e la camera del rilevatore, accende la linea rossa e la tara: poi dice "
                               "se la testa è troppo alta o troppo bassa e quanto è spesso il materiale")),
            "print_cut": A(tr("Stampa e taglia…"), self.print_cut_dialog, None, "frame",
                           tr("Taglia attorno a qualcosa di già stampato: due crocette stampate con il disegno dicono "
                              "al laser dove sta il foglio")),
            "makerhub_site": A(tr("Strumenti MakerHub"), self.makerhub_open, None, None,
                               tr("Apre nel browser gli strumenti di MakerHub per il laser ({0}): un servizio esterno "
                                  "(maker-hub.it)", "Dima Lab, Forma Lab, Hinge Lab, Split Lab")),
            "makerhub_receive": A(tr("MakerHub: ricevi qui i disegni"), self.makerhub_receive, None, None,
                                  tr("I disegni fatti con gli strumenti di MakerHub arrivano sul piano di lavoro con "
                                     "il loro pulsante «Manda a FreeLaserCut», senza scaricarli"), checkable=True),
            # 0.23.18 (proposta di universalecinema-boop): la rubrica dei siti dell'utente
            "miei_siti": A(tr("Aggiungi o modifica…"), self.miei_siti_dialog, None, None,
                           tr("I siti che usi per preparare i lavori: si aprono nel browser e il file scaricato si "
                              "importa con un clic")),
            "admin_code": A(tr("Funzioni in prova…"), self.admin_dialog, None, None,
                            tr("Sblocca le funzioni ancora in prova con il codice amministratore")),
            "sculpt": A(tr("Scultura 3D da modello…"), self.sculpt_dialog, None, "sculpt",
                        tr("Un modello 3D (.stl, .obj o uno di quelli inclusi) diventa pezzi da tagliare, a strati da "
                           "incollare o a incastro senza colla, con l'anteprima 3D del risultato e del montaggio")),
            "puzzle": A(tr("Puzzle da foto…"), self.puzzle_dialog, None, "puzzle",
                        tr("La foto selezionata (o una da scegliere) diventa un puzzle: incastri sempre diversi, anche "
                           "a forma di cuore, cerchio o di una forma tua; prima si incide la foto, poi si tagliano i pezzi")),
            "text_path": A(tr("Testo su tracciato…"), self.text_path_dialog, "Ctrl+Alt+T", "text_path",
                           tr("Seleziona un testo e una linea o forma: il testo ne segue la curva")),
            "variables": A(tr("Testo variabile…"), self.variables_dialog, None, "variable",
                           tr("Numeri di serie, data e campi da CSV nei testi")),
            "materials": A(tr("Libreria materiali…"), self.material_library, "Ctrl+M", "library"),
            # 0.23.18: la libreria dei materiali in un file e ritorno (cambio di PC)
            "materials_export": A(tr("Esporta la libreria dei materiali…"), self._materials_export, None, None,
                                  tr("Salva in un file le tue voci della libreria dei materiali")),
            "materials_import": A(tr("Importa una libreria di materiali…"), self._materials_import, None, None,
                                  tr("Aggiunge le voci di un file alla tua libreria dei materiali, oppure la "
                                     "sostituisce")),
            "material_test": A(tr("Test materiale…"), self.material_test, None, "grid",
                               tr("Griglia potenza × velocità per trovare i valori giusti di un materiale")),
            # 0.25.0 (in prova): quanto è largo il taglio, misurato con un quadrato e il calibro
            "kerf_test": A(tr("Test del kerf…"), lambda *_: self.kerf_dialog(), None, None,
                           tr("Taglia un quadrato, misuralo con il calibro e i pezzi escono a misura")),
            # 0.23.15 (richiesta di Costanzo): ore di laser acceso, divise fra incisione e taglio, e promemoria
            # 0.23.16 (richiesta su YouTube): pause di raffreddamento nei lavori lunghi (regolazioni della macchina)
            "cool": A(tr("Pause di raffreddamento…"), self.cool_dialog, None, "clock",
                      tr("Ogni tanto la macchina si ferma per far raffreddare il laser, poi riprende da sola")),
            "hours": A(tr("Ore di lavoro e manutenzione…"), self.hours_dialog, None, "clock",
                       tr("Quante ore ha lavorato il laser (incisione e taglio) e i promemoria per pulire la lente")),
            # 0.23.16 (richiesta di universalecinema-boop): quanto costa un lavoro e a che prezzo venderlo
            "costs": A(tr("Costi e preventivo del lavoro…"), self.costs_dialog, None, "coin",
                       tr("Quanto costa il lavoro (macchina, energia, laser, materiale, tempo) e a che prezzo venderlo")),
            # 0.23.11 (funzione in prova): i quattro modi di tarare in una finestra, con «In un colpo» (camera)
            "taratura": A(tr("Tara il materiale…"), self.taratura_dialog, None, "grid",
                          tr("Trova la potenza giusta del livello sul tuo pezzo: in un colpo con la camera, con il "
                             "telefono, a occhio o dalla tabella")),
            # 0.23.4 (Richmond): i livelli di questo progetto diventano quelli di partenza dei progetti nuovi
            "layers_as_default": A(tr("Usa questi livelli per i progetti nuovi"), self.layers_as_default, None, None,
                                   tr("I progetti nuovi e i file importati partono con le impostazioni dei livelli di "
                                      "questo progetto (per esempio blu = contorno, rosso = taglio)")),
            "layers_factory": A(tr("Livelli dei progetti nuovi come di fabbrica"), self.layers_factory, None, None,
                                tr("I progetti nuovi tornano a partire dai valori di fabbrica dei livelli")),
            "learned": A(tr("Materiali imparati…"), self.learned_materials, None, "learn",
                         tr("FreeLaserCut impara il tuo materiale dalle foto dei test: anteprima sul tuo legno, potenza "
                            "per il tono che vuoi, toni delle foto corretti")),
            "scan_offset": A(tr("Correzione della scansione avanti e indietro…"), self.scan_offset_dialog, None, None,
                             tr("Allinea le righe incise andando e tornando: bordi dritti e scritte nitide nei "
                                "riempimenti e nelle foto")),
            # 0.23.19: funzione in prova (scrive $100/$101 nella scheda): visibile solo con la password
            # 0.25.1: puntatore rosso a croce di fianco al laser, in prova
            "pointer": A(tr("Puntatore rosso…"), lambda *_: self.pointer_dialog(), None, None,
                         tr("Misura di quanto la croce rossa è spostata rispetto al punto dove incide il laser")),
            "laser_on_cross": A(tr("Porta il laser sulla croce rossa"), lambda *_: self.laser_on_cross(), None, "position",
                                tr("La testa si sposta, a laser spento, finché il laser è dove ora vedi la croce")),
            "cross_here": A(tr("Porta la croce rossa qui"), lambda *_: self.cross_here(), None, None,
                            tr("La croce rossa va nel punto del piano dove hai fatto clic")),
            "axis_calib": A(tr("Calibra gli assi…"), lambda *_: self.calibra_assi_dialog(), None, None,
                            tr("Corregge i passi per millimetro quando i pezzi escono più grandi o più piccoli")),
            "phone": A(tr("Controllo dal telefono…"), self.phone_dialog, None, "smartphone",
                       tr("Dal telefono sulla rete di casa: avanzamento, camera, pausa, stop e foto del test")),
            "board_backup": A(tr("Copie delle impostazioni della scheda…"), self.board_backup_dialog, None, None,
                              tr("Copie automatiche dei parametri della scheda ($$): confronto e ripristino in un clic")),
            "fire_guard": A(tr("Guardia fiamme…"), self.fire_guard_dialog, None, "fire",
                            tr("Durante il lavoro guarda la camera: se vede una fiamma ferma tutto e spegne il laser")),
            # 0.20.0: camera della testa
            "head_cam": A(tr("Vista della testa…"), lambda *_: self.head_camera_window(), None, None,
                          tr("Video della telecamera fissata alla testa, con mirino e righello: porta il laser o la "
                             "camera dove vuoi, prendi gli angoli della tavola, fai la foto del piano a mosaico")),
            "fav_bar": A(tr("Personalizza la barra…"), lambda *_: self.fav_bar_dialog(), None, None,
                         tr("Aggiunge alla barra in alto i comandi che usi di più, nell'ordine che vuoi")),
            "clear_mosaic": A(tr("Togli la foto a mosaico dal piano"), lambda *_: self.camera.head.clear_mosaic(), None,
                              None, tr("Toglie da sotto il piano la foto fatta con la camera della testa (si può "
                                       "rifare quando vuoi)")),
            "head_cam_setup": A(tr("Camera della testa…"), lambda *_: self.head_camera_setup(), None, None,
                                tr("Scelta e calibrazione della telecamera fissata alla testa del laser")),
            # 0.23.9 (Ale, 30/11): una finestra sola, due aree (camera della testa e camera dall'alto), passo per passo
            "camera_calib": A(tr("Calibrazione delle telecamere…"), lambda *_: self.camera_calibration(), None, None,
                              tr("Le due telecamere in una finestra sola, ognuna con i suoi passi: prima quella della "
                                 "testa, poi quella che guarda il piano dall'alto")),
            # 0.23.19 (Ale): la telecamera dall'alto si ricalibra confrontando il lavoro fatto con il disegno
            "autocal": A(tr("Autocalibrazione…"), lambda *_: self.autocal_dialog(), None, None,
                         tr("A ogni lavoro la telecamera dall'alto controlla la sua precisione e, se serve, si corregge "
                            "da sola nella zona del lavoro")),
            "calibra_piano": A(tr("Calibra la telecamera del piano…"), lambda *_: self.calibra_piano_dialog(), None, None,
                               tr("Tutti i modi di calibrare la telecamera che guarda il piano dall'alto")),
            # 0.23.9 (Ale, 30/11): aree del piano dove la testa non deve passare (un perno alto che tiene il pezzo)
            "zones": A(tr("Zone vietate alla testa…"), lambda *_: self.zones_dialog(), None, None,
                       tr("Aree del piano dove la testa non passa: a laser spento ci gira intorno, a laser acceso il "
                          "lavoro non parte")),
            "head_laser_here": A(tr("Porta il laser qui"), lambda *_: self.head_here("laser"), None, None,
                                 tr("La testa va con il laser nel punto del piano dove hai fatto clic")),
            "head_camera_here": A(tr("Porta la camera della testa qui"), lambda *_: self.head_here("camera"), None,
                                  None, tr("La testa si sposta perché il mirino della camera della testa guardi il "
                                           "punto dove hai fatto clic")),
            "rotary": A(tr("Rotativo (bicchieri, cilindri)…"), self.rotary_dialog, None, "rotary",
                        tr("Accessorio rotativo a rulli o a mandrino al posto dell'asse Y"), checkable=True),
            # 0.22.9: la K40 con la scheda M2 Nano per tutti. La voce cerca la scheda e dice com'è andata: chi non
            # ha una K40 non la usa (la K40 collegata compare comunque da sola nell'elenco delle porte)
            "k40_connect": A(tr("Collega una K40 (scheda M2 Nano)…"), self.k40_enable, None, "usb",
                             tr("Cerca una K40 con la scheda originale M2 Nano collegata con il cavo USB e la mette "
                                "nell'elenco delle porte")),
            "identify": A(tr("Riconosci la macchina…"), self.identify_machine, None, "usb",
                          tr("Porte USB, chip e driver, lettura della scheda e profilo adattato in automatico")),
            "autofocus": A(tr("Asse Z e autofocus…"), self.autofocus_dialog, None, None,
                           tr("Asse Z motorizzato e autofocus con sonda: la testa tocca il materiale e si porta alla "
                              "distanza di fuoco")),
            "serial_speed": A(tr("Velocità della porta seriale…"), self.serial_speed_dialog, None, None,
                              tr("Solo se la tua scheda non usa 115200 baud: la velocità scelta a mano, da provare prima "
                                 "di salvarla nel profilo")),
            "profile_export": A(tr("Esporta il profilo della macchina…"), self.export_profile, None, None,
                                tr("Salva il profilo attivo in un file .flcprofile da condividere con chi ha la stessa "
                                   "macchina")),
            "profile_import": A(tr("Importa un profilo macchina…"), self.import_profile, None, None,
                                tr("Apre un profilo .flcprofile condiviso da un altro utente, oppure il profilo .lbdev che il "
                                   "produttore della macchina mette sulla microSD o sul sito: i valori vengono controllati")),
            "youtube": A(tr("Video tutorial su YouTube"), self.open_youtube, None, None,
                         tr("Apre il canale YouTube di FreeLaserCut con i video tutorial")),
            "help_mode": A(tr("Che cos'è?"), None, None, "help",
                           tr("Guida: passa il mouse su un comando per leggerne descrizione e opzioni (Maiusc+F1)"),
                           checkable=True),
            "shortcuts": A(tr("Scorciatoie da tastiera"), self.show_shortcuts, "F1"),
            "about": A(tr("Informazioni su FreeLaserCut"), self.show_about),
            # 0.23.12 (Ale, 5/12): l'elenco breve di che cosa è cambiato, versione per versione
            "whats_new": A(tr("Novità delle versioni"), self.show_whats_new, None, None,
                           tr("Che cosa è cambiato nelle ultime versioni, in breve: una riga per novità, con il "
                              "dettaglio a un clic")),
            # 0.20.5: la targa con i nomi di chi ha aiutato (gli stessi della schermata di avvio), solo da leggere
            "thanks": A(tr("Ringraziamenti"), self.show_thanks, None, None,
                        tr("I nomi di chi ha aiutato FreeLaserCut a migliorare con prove, segnalazioni e consigli")),
            "avvertenze": A(tr("Avvertenze e responsabilità"), self.show_avvertenze, None, None,
                            tr("Le avvertenze di sicurezza e la limitazione di responsabilità accettate al primo "
                               "avvio, da rileggere")),
            "send_report": A(tr("Invia un rapporto all'assistenza…"), self.send_report_dialog, None, None,
                             tr("Racconti cosa è successo e FreeLaserCut manda al progetto il rapporto con le "
                                "informazioni tecniche (o apre la mail già scritta). Prima puoi vedere cosa contiene.")),
            "report": A(tr("Crea rapporto per l'assistenza…"), self.make_support_report, None, None,
                        tr("Un file .zip con versione, sistema, profilo della macchina, registro errori e registro "
                           "della comunicazione con la scheda, da allegare a una segnalazione. Niente progetti né dati personali.")),
            # 0.23.7 (Michele V.): chi non trova il suo laser nell'elenco dei modelli lo chiede da qui
            "request_laser": A(tr("Chiedi di aggiungere il tuo laser…"), self.request_laser_dialog, None, None,
                               tr("Il tuo laser non è nell'elenco dei modelli? Scrivi marca e modello: li aggiungiamo "
                                  "in una delle prossime versioni. Prima di mandare vedi tutto quello che parte.")),
            "linux_info": A(tr("FreeLaserCut per Linux: collaudo e segnalazioni"), lambda: self.linux_notice(force=True),
                            None, None, tr("Come si collauda e come si segnalano i problemi della versione per Linux")),
            "linux_desktop": A(tr("Aggiungi FreeLaserCut al menu delle applicazioni"), self.linux_add_to_menu, None, None,
                               tr("Mette FreeLaserCut nel menu delle applicazioni e gli associa i progetti .flcut "
                                  "(solo per il tuo utente)")),
            "updates": A(tr("Cerca aggiornamenti…"), lambda: self.updates.check(manual=True), None, None,
                         tr("Controlla su GitHub se c'è una versione più nuova di FreeLaserCut e, se vuoi, la scarica "
                            "e la installa: FreeLaserCut si chiude e si riapre da solo.")),
            "help_beginner": A(tr("Principiante: nomi sotto i comandi e spiegazioni"),
                               lambda: self.set_help_level("principiante"), None, None,
                               tr("Sotto ogni icona un nome corto, scritte accanto ai segni del piano, spiegazioni "
                                  "passando sui segni e suggerimenti"), checkable=True),
            "help_normal": A(tr("Normale: spiegazioni passando sui segni"), lambda: self.set_help_level("normale"), None,
                             None, tr("Solo icone; spiegazioni passando sui segni del piano e suggerimenti come «Fai "
                                      "l'homing»"), checkable=True),
            "help_expert": A(tr("Esperto: meno scritte d'aiuto"), lambda: self.set_help_level("esperto"), None, None,
                             tr("Niente nomi, spiegazioni dei segni e suggerimenti. Gli avvisi di sicurezza restano "
                                "sempre."), checkable=True),
            "setup_wizard": A(tr("Configurazione guidata della macchina…"), self.setup_wizard, None, None,
                              tr("Poche domande: il modello, l'angolo dello 0 della macchina e la prova delle frecce. "
                                 "Si può rifare quando vuoi.")),
            "wifi_wizard": A(tr("Collegamento Wi-Fi del laser…"), self.wifi_wizard, None, None,
                             tr("Procedura guidata per mettere il laser nella rete di casa e usarlo senza cavo.")),
            "gcode_crlf": A(tr("G-code salvato con il fine riga di Windows (CRLF)"),
                            lambda on: self.qs.setValue("gcode_crlf", "true" if on else "false"), None, None,
                            tr("Per le schede e i programmi che leggono il file del lavoro solo con il fine riga di "
                               "Windows. Di solito non serve."), checkable=True),
            "job_reuse": A(tr("Riusa il lavoro già preparato quando niente è cambiato"), self._set_job_reuse, None, None,
                           tr("Contorno, Anteprima e Avvio non preparano di nuovo il lavoro se disegno, livelli, "
                              "macchina e opzioni sono gli stessi dell'ultima volta: sui lavori grandi si risparmia "
                              "l'attesa. Spenta, il lavoro si prepara ogni volta da capo."), checkable=True),
            "update_auto": A(tr("Controlla gli aggiornamenti ogni giorno"), lambda on: self.updates.set_enabled(on), None, None,
                             tr("All'avvio, al massimo una volta al giorno, FreeLaserCut chiede a GitHub qual è l'ultima "
                                "versione. Non invia dati tuoi e non scarica niente senza chiedere."), checkable=True),
            "update_preview": A(tr("Ricevi anche le versioni in anteprima"), lambda on: self.updates.set_preview(on), None,
                                None, tr("Le versioni in anteprima escono prima e più spesso, per chi vuole provarle e "
                                         "segnalare i difetti. Senza questa spunta ricevi solo le versioni stabili."),
                                checkable=True),
            "support": A(tr("Sostieni FreeLaserCut…"), self.show_support, None, None,
                         tr("Contributo volontario allo sviluppo (GitHub Sponsors o PayPal)")),
            "claude": A(tr("Collega a Claude (MCP)…"), self.claude_dialog, None, "connect",
                        tr("Detta a Claude cosa disegnare e preparare in FreeLaserCut")),
        }
        for k in ("filled", "grid"):
            self.acts[k].setChecked(True)
        on = lambda key, d: self.qs.value(key, d) in (True, "true")  # noqa: E731
        self.acts["light_bed"].setChecked(on("light_bed", True))
        c.light_bed = self.acts["light_bed"].isChecked()
        self.acts["show_trail"].setChecked(on("show_trail", True))
        c.set_trail_shown(self.acts["show_trail"].isChecked())
        for k, attr in (("guides_show", "show_guides"), ("guides_snap", "snap_guides"), ("ties_show", "show_ties")):
            self.acts[k].setChecked(on(attr, True))
            setattr(c, attr, self.acts[k].isChecked())
        self.acts["snap_obj"].setChecked(on("snap_objects", True))
        self.acts["snap_grid"].setChecked(on("snap_grid", False))
        c.snap_objects = self.acts["snap_obj"].isChecked()
        c.snap_grid = self.acts["snap_grid"].isChecked()
        self.tool_actions = {}
        grp = QActionGroup(self)
        for name, label, icon, key in (("select", tr("Selezione"), "select", "V"), ("nodes", tr("Modifica nodi"), "nodes", "N"),
                                       ("trim", tr("Forbici: togli il tratto fra due incroci"), "trim", "X"),
                                       ("line", tr("Linee e curve"), "line", "L"),
                                       ("freehand", tr("Mano libera"), "freehand", "H"),
                                       ("rect", tr("Rettangolo"), "rect", "R"),
                                       ("ellipse", tr("Ellisse e cerchio"), "ellipse", "E"),
                                       ("polygon", tr("Poligono"), "polygon", "P"), ("star", tr("Stella"), "star", "S"),
                                       ("special", tr("Forme: frecce, cuore, scudo, medaglia, ingranaggio…"), "shapes", "F"),
                                       ("text", tr("Testo"), "text", "T"), ("measure", tr("Misura"), "measure", "M"),
                                       ("quota", tr("Quota (tiene la distanza)"), "quota", "D"),
                                       ("position", tr("Posiziona laser (clic = la testa va lì)"), "position", "Q")):
            a = QAction(style.icon(icon), label, self)
            a.setShortcut(QKeySequence(key))
            a.setToolTip(f"{label}  ({key})")
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, n=name: self._pick_tool(n))
            grp.addAction(a)
            self.addAction(a)
            self.tool_actions[name] = a
        self.tool_actions["select"].setChecked(True)
        # guida contestuale: ogni comando sa qual è la sua scheda descrittiva
        for k, act in self.acts.items():
            act.setProperty("help_key", k)
        # 0.17.7: ultime azioni dai menu, per il rapporto all'assistenza (solo il nome del comando)
        from collections import deque

        self.crumbs = deque(maxlen=30)
        for k, act in self.acts.items():
            act.triggered.connect(lambda *_a, a=act: self.crumbs.append(
                time.strftime("%H:%M:%S ") + a.text().replace("&", "")))
        for n, act in self.tool_actions.items():
            act.triggered.connect(lambda *_a, n=n: self.crumbs.append(time.strftime("%H:%M:%S ") + "strumento " + n))
        for n, act in self.tool_actions.items():
            act.setProperty("help_key", f"tool:{n}")
        self.canvas.setProperty("help_key", "canvas")
        self.help = HelpMode(self)
        self.acts["help_mode"].setToolTip(tr("Che cos'è?  (Maiusc+F1) — passa il mouse su un comando per leggerne la "
                                          "descrizione e le opzioni"))
        self.acts["help_mode"].toggled.connect(self.help.set_active)
        self.help.toggled.connect(lambda on: self.acts["help_mode"].setChecked(on))

    def _build_menus(self):
        mb = self.menuBar()
        a = self.acts
        # in alto a destra, sempre visibile: contributo volontario allo sviluppo
        a["support"].setIcon(style.icon("heart", color="#E5484D", active="#E5484D"))
        a["support"].setIconText(tr("Sostieni FreeLaserCut"))
        sb = QToolButton()
        sb.setObjectName("supportbtn")
        sb.setDefaultAction(a["support"])
        sb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        sb.setIconSize(QSize(14, 14))
        sb.setCursor(Qt.PointingHandCursor)
        sb.setToolTip(tr("Sostieni FreeLaserCut: contributo volontario allo sviluppo"))
        corner = QWidget()
        cl = QHBoxLayout(corner)
        cl.setContentsMargins(0, 1, 6, 1)
        cl.addWidget(sb)
        mb.setNativeMenuBar(False)  # l'angolo con il pulsante esiste solo nella barra dei menu di Qt
        mb.setCornerWidget(corner, Qt.TopRightCorner)
        self.support_button = sb
        self._support_corner = corner  # PySide non ne prende la proprietà: senza riferimento verrebbe distrutto

        def menu(title, keys):
            m = mb.addMenu(title)
            for k in keys:
                if k == "-":
                    m.addSeparator()
                elif isinstance(k, tuple) and k[0] == "§":  # titolo di un gruppo di voci
                    # (addSection non basta: con lo stile del programma il titolo non verrebbe scritto). È una
                    # scritta, non un comando: non ha testo d'azione, così ricerca e scorciatoie non la vedono
                    m.addSeparator()
                    lab = QLabel(k[1].upper())
                    lab.setObjectName("menuTitle")
                    lab.setStyleSheet(fontscale.css(
                        f"color:{C['muted']}; font-size:7.5pt; font-weight:700; letter-spacing:0.6px; "
                        "padding: 4px 12px 2px 12px; background: transparent;"))
                    head = QWidgetAction(m)
                    head.setDefaultWidget(lab)
                    head.setProperty("menu_title", True)
                    m.addAction(head)
                elif isinstance(k, tuple):
                    sub = m.addMenu(k[0])
                    for kk in k[1]:
                        if kk == "-":
                            sub.addSeparator()
                        elif callable(kk):
                            kk(sub)
                        else:
                            sub.addAction(a[kk])
                elif k.startswith("tool:"):
                    m.addAction(self.tool_actions[k[5:]])
                else:
                    m.addAction(a[k])
            return m

        self.m_file = menu(tr("&File"), ["new", "open", "new_window", "open_in_window", "-", "save", "save_as", "gallery_share", "gallery_open", "drive_open", "drive_save", "-", "import", "import_rot", "export", "export_dxf", "-", "save_gcode",
                                     "run_file", "-", "quit"])
        self.m_recent = QMenu(tr("File recenti"), self)
        self.m_file.insertMenu(a["save"], self.m_recent)
        self.m_file.insertSeparator(a["save"])
        self._refresh_recent()
        m_edit = menu(tr("&Modifica"), ["undo", "redo", "-", "cut", "copy", "paste", "paste_in_place", "duplicate", "delete", "-",
                           "select_all", "invert_sel", (tr("Seleziona speciale"), ["sel_open", "sel_open_fill", "sel_contained"]),
                           "-", "to_path", "trace", "close_paths", "join", "break", "reverse", "duplicates", "offset",
                           "simplify", (tr("Deforma"), ["deform4", "deform16"]), "slots", "slots_thick", "-", "change_layer", "lock", "unlock"])
        m_edit.addSeparator()
        self.m_plates = m_edit.addMenu(tr("Piani di lavoro"))
        for k in ("plate_new", "plate_dup", "-", "plate_next", "plate_prev", "-"):
            self.m_plates.addSeparator() if k == "-" else self.m_plates.addAction(a[k])
        self.m_plate_move = self.m_plates.addMenu(tr("Sposta la selezione su un altro piano"))
        self.m_plate_move.aboutToShow.connect(lambda: self.plate_bar.move_menu(self.m_plate_move))
        self.plate_bar.move_menu(self.m_plate_move)
        for sig in (self.editor.plates_changed, self.editor.selection_changed):  # la ricerca comandi del Banco lo legge
            sig.connect(lambda *_: self.plate_bar.move_menu(self.m_plate_move))
        for k in ("-", "plate_overview", "plate_ghosts", "-", "plate_rename", "plate_delete"):
            self.m_plates.addSeparator() if k == "-" else self.m_plates.addAction(a[k])
        self.m_plates.aboutToShow.connect(self._plates_menu_state)
        self.editor.plates_changed.connect(self._plates_menu_state)  # le scorciatoie valgono solo se l'azione è attiva
        self._plates_menu_state()
        a["plate_ghosts"].setChecked(self.canvas.show_ghosts)

        def anchors_move(sub):
            for i, n in enumerate(gcode.ANCHOR_NAMES):
                act = sub.addAction(n.capitalize())
                act.triggered.connect(lambda _=False, i=i: self.editor.move_to(i, QRectF(0, 0, self.profile.bed_x, self.profile.bed_y)))

        def anchors_head(sub):
            for i, n in enumerate(gcode.ANCHOR_NAMES):
                act = sub.addAction(n.capitalize())
                act.triggered.connect(lambda _=False, i=i: self.head_to_selection(i))

        menu(tr("&Disponi"), ["group", "ungroup", "-", "weld", (tr("Operazioni booleane"), ["union", "difference", "intersection", "xor"]), "crop_shape", "crop_bed",
                          "photo_clip", "photo_unclip", "photo_cut_outline",
                          "-", "flip_h", "flip_v", "rot_cw", "rot_ccw", "-",
                          (tr("Allinea"), ["align_left", "align_hcenter", "align_right", "-", "align_top", "align_vcenter",
                                       "align_bottom", "-", "align_center"]),
                          (tr("Distribuisci"), ["dist_h", "dist_v", "dist_hc", "dist_vc"]),
                          (tr("Stessa misura"), ["same_w", "same_h"]), "tool:quota", "ties_clear",
                          (tr("Sposta sul piano"), [anchors_move]), (tr("Porta la testa sulla selezione"), [anchors_head]), "-",
                          "grid_array", "circ_array", "along_path", "-", "nest", "common_lines", "-", "front", "back"])
        m = mb.addMenu(tr("&Strumenti"))
        for name in ("select", "nodes", "trim", "line", "freehand", "rect", "ellipse", "polygon", "star", "special", "text",
                     "measure", "quota", "position"):
            m.addAction(self.tool_actions[name])
        m.addSeparator()
        for k in self.TOOLS_MENU[:self.TOOLS_MENU.index("-")]:
            m.addAction(a[k])
        from .. import makerhub

        # 0.19.2: un comando solo con il loro logo (i quattro strumenti si scelgono sul loro sito, in un'unica pagina)
        a["makerhub_site"].setIcon(makerhub.icon())
        m.addAction(a["makerhub_site"])
        m.addAction(a["makerhub_receive"])
        # 0.23.18: «I miei siti» subito sotto MakerHub (che resta primo); con l'elenco vuoto c'è solo «Aggiungi…»
        from .miei_siti_ui import MieiSiti

        self.m_miei_siti = m.addMenu(tr("I miei siti"))
        self.m_miei_siti.menuAction().setProperty("help_key", "miei_siti")
        self.miei_siti = MieiSiti(self, self.m_miei_siti)
        m.addSeparator()
        for k in self.TOOLS_MENU[self.TOOLS_MENU.index("-") + 1:]:
            m.addAction(a[k])
        # 0.19.2: prima i comandi di tutti i giorni, in fondo (sotto un titolo) le regolazioni della macchina che si
        # fanno una volta; «Salva G-code» ed «Esegui un file G-code» restano solo nel menu File (erano in due menu)
        # 0.23.16 (Ale): il menu non aveva più posto in altezza. In vista restano i comandi di ogni lavoro, nello stesso
        # ordine; quelli che si aprono ogni tanto stanno in sottomenu per argomento (stesse azioni, stesse scorciatoie)
        self.m_laser = menu(tr("&Laser"), [
            "connect", "-", "home", "unlock_m", "-", "frame", "verify", "preview", "-", "start", "pause", "stop", "-",
            (tr("Materiali"), ["materials", "taratura", "material_test", "kerf_test", "learned", "materials_export",
                               "materials_import"]),
            (tr("Livelli"), ["layers_as_default", "layers_factory"]),
            (tr("Sicurezza"), ["fire_guard", "zones", "cool"]),
            (tr("Telecamere"), ["calibra_piano", "autocal", "head_cam", "camera_calib"]),
            "laser_on_cross", "rotary", "phone",
            (tr("Ore, costi e manutenzione"), ["costs", "hours"]),
            "-",
            (tr("Configurazione della macchina"), ["identify", "serial_speed", "k40_connect", "scan_offset",
                                                   "axis_calib", "pointer", "autofocus", "board_backup", "profile_export", "profile_import"])])
        self.m_laser_groups = {a.text(): a.menu() for a in self.m_laser.actions() if a.menu() is not None}
        self.m_view = menu(tr("&Visualizza"), ["zoom_in", "zoom_out", "fit", "fit_sel", "-", "filled", "grid", "light_bed",
                                           "snap_grid", "snap_obj", "dither_prev", "show_trail", "-", "guides_show",
                                           "guides_snap", "guides_add", "guides_clear", "ties_show", "-",
                                           "clear_mosaic"])
        self.m_view.addSeparator()
        self.m_panels = self.m_view.addMenu(tr("Pannelli"))
        self.m_view.addAction(tr("Ripristina la disposizione dei pannelli"), lambda: self.reset_layout())
        self.m_view.addAction(self.acts["fav_bar"])  # 0.20.7: i comandi che usi di più nella barra in alto
        self.m_view.addSeparator()
        self._build_language_menu(self.m_view)
        self._build_settings_menu(mb)
        # 0.21.0: la testa con la tastiera, nel menu Laser e attiva in tutte le finestre del programma
        self.m_kb = QMenu(tr("Muovi la testa con la tastiera"), self)
        for k in ("kb_left", "kb_right", "kb_up", "kb_down", "-", "kb_z_up", "kb_z_down", "-", "kb_goto0", "kb_glow", "-",
                  "kb_step_1", "kb_step_2", "kb_step_3", "kb_step_4", "kb_step_5"):
            if k == "-":
                self.m_kb.addSeparator()
                continue
            a[k].setShortcutContext(Qt.ApplicationShortcut)
            a[k].setAutoRepeat(False)
            self.m_kb.addAction(a[k])
        self.m_laser.insertMenu(a["frame"], self.m_kb)
        self._apply_admin()  # 0.17.16: funzioni in prova nascoste finché non si sbloccano
        hm = menu(tr("&Aiuto"), ["help_mode", "-", "youtube", "claude", "-", "shortcuts", "about", "whats_new", "thanks", "avvertenze", "send_report", "report",
                                 "request_laser",
                                 "linux_info", "linux_desktop", "-", "updates", "update_auto", "update_preview", "-", "support"])
        self.m_help = hm
        hm.insertMenu(hm.actions()[1], self.m_help_level)  # lo stesso sottomenu di Impostazioni: un solo pallino
        self.acts["update_auto"].setChecked(self.updates.enabled())
        self.acts["gcode_crlf"].setChecked(self.qs.value("gcode_crlf", "false") in (True, "true"))
        self.acts["job_reuse"].setChecked(self.qs.value("job_reuse", "true") not in (False, "false"))
        self.acts["update_auto"].setVisible(self.updates.mode in ("installer", "appimage"))  # Store e git: da sé
        self.acts["update_preview"].setChecked(self.updates.preview())
        self.acts["update_preview"].setVisible(self.updates.mode in ("installer", "appimage"))
        from .. import linux

        self.acts["linux_info"].setVisible(linux.is_linux())  # 0.18.0: solo nella versione per Linux
        self.acts["linux_desktop"].setVisible(linux.appimage_path() is not None)

    def laser_menu_actions(self):
        """0.23.16: tutte le azioni del menu Laser, anche quelle nei sottomenu (per chi cerca un comando lì)."""
        out = []

        def walk(m):
            for a in m.actions():
                out.append(a)
                if a.menu() is not None:
                    walk(a.menu())

        walk(self.m_laser)
        return out

    def _build_classic_palette(self):
        """0.19.2: la ricerca dei comandi (Ctrl+F / F3), che c'era solo nel Banco, anche nell'interfaccia classica:
        stessa finestrella, stesso tasto, stessi comandi (li legge dai menu)."""
        from .cmd_box import CommandBox

        # 0.19.3: non più una finestrella al centro ma una casella fissa nella barra in basso, dopo «Griglia»:
        # si vede sempre, e Ctrl+F / F3 portano il cursore lì
        self.cmd_palette = CommandBox(self)
        # posto nella barra: dopo il pulsante del laser con la monetina (0), «Rotativo attivo» (1) e i due agganci (2),
        # prima di «F … potenza» (una prova controlla che sia proprio lì)
        self.statusBar().insertPermanentWidget(3, self.cmd_palette.holder)
        act = self._a(tr("Cerca un comando…"), self.cmd_palette.open, ["Ctrl+F", "F3"], "search",
                      tr("Scrivi una parola e trovi il comando, in qualsiasi menu sia"))
        self.acts["palette"] = act
        first = self.m_help.actions()[0] if self.m_help.actions() else None
        self.m_help.insertAction(first, act)
        self.m_help.insertSeparator(first)

    def _build_settings_menu(self, mb):
        """Impostazioni: interfaccia (Banco / Classica), secondo monitor, lingua, vista."""
        from .banco import ui_mode

        m = mb.addMenu(tr("&Impostazioni"))
        self.m_settings = m
        self.acts["prefs"] = self._a(tr("Preferenze…"), self.preferences_dialog, "Ctrl+,", "settings",
                                     tr("Tutte le regolazioni in una finestra sola, con la ricerca: macchina, lavoro, "
                                        "interfaccia, aggiornamenti"))
        m.addAction(self.acts["prefs"])
        m.addSeparator()
        m.addAction(self.acts["setup_wizard"])
        m.addAction(self.acts["wifi_wizard"])
        m.addAction(self.acts["head_cam_setup"])  # 0.20.0: scelta e calibrazione della camera della testa
        m.addAction(self.acts["camera_calib"])  # 0.23.9: le due telecamere in una finestra
        m.addAction(self.acts["zones"])  # 0.23.9: zone vietate alla testa
        m.addAction(self.acts["admin_code"])
        m.addSeparator()
        sub = m.addMenu(tr("Interfaccia"))
        grp = QActionGroup(self)
        grp.setExclusive(True)
        cur = ui_mode(self.qs)
        self.ui_actions = {}
        for code, label in (("banco", tr("Banco (piano a tutto schermo)")), ("classica", tr("Classica (menu e pannelli)"))):
            act = sub.addAction(label)
            act.setCheckable(True)
            act.setChecked(code == cur)
            grp.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.choose_interface(c))
            self.ui_actions[code] = act
        sec = m.addAction(tr("Officina sul secondo monitor, se c'è"))
        sec.setCheckable(True)
        from .banco import second_screen_on

        sec.setChecked(second_screen_on(self.qs))  # 0.22.2: sul Mac parte spenta
        sec.toggled.connect(self._toggle_second_screen)
        self.act_second_screen = sec
        self._build_look_menu(m)
        self._build_font_menu(m)
        self._build_units_menu(m)
        # Livello di aiuto: tre voci, una sola attiva (anche nel menu Aiuto; nel Banco il menu Aiuto non c'è)
        sub = m.addMenu(tr("Livello di aiuto"))
        self.m_help_level = sub
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for k in ("help_beginner", "help_normal", "help_expert"):
            grp.addAction(self.acts[k])
            sub.addAction(self.acts[k])
        m.addSeparator()
        m.addMenu(self.m_language)  # lo stesso sottomenu di Visualizza: una sola lista di lingue
        # le opzioni di vista stanno nel menu Visualizza; qui si ripetono solo nel Banco, che quel menu non lo mostra
        # (0.19.2: nella Classica comparivano in due menu)
        if cur == "banco":
            m.addSeparator()
            for k in ("light_bed", "snap_obj", "snap_grid", "dither_prev", "guides_show", "guides_snap", "guides_add",
                      "guides_clear", "ties_show"):
                m.addAction(self.acts[k])

    def change_layer(self, *_):
        """Modifica → «Cambia livello (colore)…» (anche dalla ricerca dei comandi e dal centro del menu radiale): la
        scelta dei colori vicino al puntatore. Con una selezione vale per quegli oggetti, senza per i prossimi disegni."""
        from .banco import choose_layer

        return choose_layer(self)

    def preferences_dialog(self, *_, section=None):
        from .dialogs_prefs import PreferencesDialog

        dlg = PreferencesDialog(self, section)
        dlg.exec()
        return dlg

    def _build_look_menu(self, parent):
        """Impostazioni → Aspetto: tema scuro / chiaro / come Windows e colore principale (vale dal riavvio)."""
        from PySide6.QtGui import QPixmap

        from .. import theme

        sub = parent.addMenu(tr("Aspetto"))
        self.m_look = sub
        self.theme_actions, self.accent_actions = {}, {}
        cur_t = str(self.qs.value("ui_theme", theme.THEME))
        cur_a = str(self.qs.value("ui_accent", theme.ACCENT))
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for code, label in (("scuro", tr("Tema scuro")), ("chiaro", tr("Tema chiaro")),
                            ("sistema", tr("Come Windows (chiaro o scuro)"))):
            act = sub.addAction(label)
            act.setCheckable(True)
            act.setChecked(code == cur_t)
            grp.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.choose_look(theme=c))
            self.theme_actions[code] = act
        sub.addSeparator()
        sub.addSection(tr("Colore principale"))
        grp2 = QActionGroup(self)
        grp2.setExclusive(True)
        names = {"blu": tr("Blu"), "verde": tr("Verde"), "viola": tr("Viola"), "arancio": tr("Arancio"), "rosa": tr("Rosa")}
        for code, cols in theme.ACCENTS.items():
            pm = QPixmap(14, 14)
            pm.fill(QColor(cols[0]))
            act = sub.addAction(QIcon(pm), names.get(code, code))
            act.setCheckable(True)
            act.setChecked(code == cur_a)
            grp2.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.choose_look(accent=c))
            self.accent_actions[code] = act

    def _build_font_menu(self, parent):
        """Impostazioni → Grandezza dei caratteri (0.22.4, chiesta da un utente con un portatile): vale dal riavvio."""
        sub = parent.addMenu(tr("Grandezza dei caratteri"))
        self.m_font = sub
        self.font_actions = {}
        cur = fontscale.saved_percent(self.qs)
        grp = QActionGroup(self)
        grp.setExclusive(True)
        names = {85: tr("Piccoli"), 100: tr("Normali"), 115: tr("Grandi"), 130: tr("Molto grandi"),
                 150: tr("Grandissimi")}
        for pct in fontscale.SIZES:
            act = sub.addAction(f"{names[pct]} ({pct}%)")
            act.setCheckable(True)
            act.setChecked(pct == cur)
            act.setStatusTip(tr("Grandezza delle scritte di menu, pannelli e finestre. Con i caratteri più grandi "
                                "qualche scritta può restare tagliata: in quel caso scegli una misura più piccola."))
            grp.addAction(act)
            act.triggered.connect(lambda _=False, c=pct: self.choose_font_size(c))
            self.font_actions[pct] = act

    def choose_font_size(self, pct):
        """Salva la grandezza dei caratteri; si vede dal prossimo avvio (propone di riavviare subito)."""
        if pct not in fontscale.SIZES:
            return False
        self.qs.setValue(fontscale.KEY, int(pct))
        self.qs.sync()
        if pct == fontscale.percent:
            return False  # è già quella in uso
        r = QMessageBox.question(self, tr("Grandezza dei caratteri"), tr(
            "La nuova grandezza dei caratteri sarà usata dal prossimo avvio di FreeLaserCut. Riavviare adesso?"))
        if r == QMessageBox.Yes:
            self._restart = True
            if not self.close():
                self._restart = False
        return True

    def _build_units_menu(self, parent):
        """Impostazioni → Unità di misura: velocità in mm/min (come GRBL) o in mm/s."""
        sub = parent.addMenu(tr("Unità di misura"))
        self.m_units = sub
        self.unit_actions = {}
        grp = QActionGroup(self)
        grp.setExclusive(True)
        cur = units.speed_unit()
        for code, label in (("mm/min", tr("Velocità in mm/min (millimetri al minuto)")),
                            ("mm/s", tr("Velocità in mm/s (millimetri al secondo)"))):
            act = sub.addAction(label)
            act.setCheckable(True)
            act.setChecked(code == cur)
            grp.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.choose_units(c))
            self.unit_actions[code] = act
        sub.addSeparator()
        note = sub.addAction(tr("Le misure di lunghezza sono in mm (nei campi puoi scrivere anche 2in o 5cm)"))
        note.setEnabled(False)

    def choose_units(self, code):
        """Salva l'unità della velocità; i campi la usano dal prossimo avvio (propone di riavviare subito)."""
        if code not in units.UNITS:
            return False
        self.qs.setValue("unit_speed", code)
        self.qs.sync()
        if code == units.speed_unit():
            return False
        r = QMessageBox.question(self, tr("Unità di misura"), tr(
            "Le velocità saranno mostrate in {0} dal prossimo avvio di FreeLaserCut (progetti, profili e libreria "
            "non cambiano). Riavviare adesso?", code))
        if r == QMessageBox.Yes:
            self._restart = True
            if not self.close():
                self._restart = False
        return True

    def choose_look(self, theme=None, accent=None):
        """Salva tema e/o colore principale; si vedono dal prossimo avvio (propone di riavviare subito)."""
        from .. import theme as th

        if theme is not None:
            self.qs.setValue("ui_theme", theme)
        if accent is not None:
            self.qs.setValue("ui_accent", accent)
        self.qs.sync()
        if (str(self.qs.value("ui_theme", th.THEME)), str(self.qs.value("ui_accent", th.ACCENT))) == (th.THEME, th.ACCENT):
            return False  # è già quello in uso
        r = QMessageBox.question(self, tr("Aspetto"), tr("Il nuovo aspetto sarà usato dal prossimo avvio di FreeLaserCut. "
                                                         "Riavviare adesso?"))
        if r == QMessageBox.Yes:
            self._restart = True
            if not self.close():
                self._restart = False
        return True

    def _toggle_second_screen(self, on):
        self.qs.setValue("officina_second_screen", bool(on))
        if getattr(self, "banco", None) is not None:
            self.banco.check_screens()

    def choose_interface(self, code):
        from .banco import save_mode

        save_mode(code, self.qs)
        if code == getattr(self, "ui_mode", code):  # è già quella in uso
            return
        r = QMessageBox.question(self, tr("Interfaccia"), tr("La nuova interfaccia sarà usata dal prossimo avvio di "
                                                              "FreeLaserCut. Riavviare adesso?"))
        if r == QMessageBox.Yes:
            self._restart = True
            if not self.close():
                self._restart = False

    # 0.19.2: gli strumenti che non sono «attrezzi da disegno», nell'ordine del menu Strumenti. Lo stesso elenco fa il
    # menu del pulsante «Strumenti» nella barra di sinistra (MakerHub ha il suo pulsante, subito sotto)
    TOOLS_MENU = ("exact_shape", "code", "text_path", "puzzle", "sculpt", "relief", "cook", "study_machine", "usb_recorder", "rilevatore", "print_cut", "-", "variables",
                  "photo", "trace")

    # i comandi della barra in alto, sempre lì (0.20.7: dopo di loro vengono quelli scelti da chi usa il programma)
    MAIN_BAR = ("new", "open", "save", "-", "import", "-", "undo", "redo", "-", "cut", "copy", "paste", "delete",
                "-", "group", "ungroup", "weld", "union", "difference", "intersection", "-", "flip_h", "flip_v",
                "rot_ccw", "rot_cw", "-", "align_left", "align_hcenter", "align_right", "align_top", "align_vcenter",
                "align_bottom", "dist_h", "dist_v", "nest", "-", "offset", "grid_array", "circ_array", "-", "zoom_in",
                "zoom_out", "fit", "-", "preview", "-", "trace", "exact_shape", "code", "materials", "material_test")
    FAV_MAX = 24

    def _build_toolbars(self):
        a = self.acts
        tb = QToolBar(tr("Principale"))
        tb.setObjectName("main")
        tb.setIconSize(QSize(18, 18))
        tb.setMovable(False)
        for k in self.MAIN_BAR:
            if k == "-":
                tb.addSeparator()
            else:
                tb.addAction(a[k])
        # a destra, nello spazio libero: riconoscimento macchina e guida "?"
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.main_bar = tb
        self._fav_anchor = tb.addWidget(spacer)  # 0.20.7: i comandi scelti vanno subito prima di questo spazio
        self._fav_sep = None
        self._fav_acts = []
        self.apply_fav_bar(self.fav_bar_keys())
        tb.addAction(a["identify"])
        tb.addAction(a["help_mode"])
        hb = tb.widgetForAction(a["help_mode"])
        hb.setObjectName("helpbtn")
        hb.setProperty("help_toggle", True)
        self.addToolBar(Qt.TopToolBarArea, tb)
        # connessione: sempre visibile in cima al pannello Laser (e nella barra di stato)
        self.port_combo = PortCombo(self._ports_before_popup)
        self.port_combo.setToolTip(tr("Porta USB della macchina (★ = probabilmente il laser). Se la tua non c'è, "
                                      "in fondo all'elenco: «Scrivi la porta a mano…»"))
        self.port_combo.activated.connect(self._port_activated)
        rb = QToolButton()
        rb.setIcon(style.icon("refresh"))
        rb.setToolTip(tr("Cerca di nuovo le porte USB"))
        rb.clicked.connect(self.refresh_ports)
        self.btn_refresh = rb
        wb = QToolButton()
        wb.setIcon(style.icon("wifi"))
        wb.setToolTip(tr("Collega un laser via Wi-Fi (FluidNC, grblHAL, ESP3D)"))
        wb.clicked.connect(self.net_dialog)
        self.btn_wifi = wb
        self.btn_connect = QPushButton(tr("Connetti"))
        self.btn_connect.setObjectName("primary")
        self.btn_connect.setIcon(style.icon("connect", "#FFFFFF"))
        self.btn_connect.setToolTip(tr("Collega FreeLaserCut al laser (Ctrl+K)"))
        self.btn_connect.clicked.connect(self.toggle_connection)
        # tasto destro su Connetti: riconoscimento e velocità della porta scelta a mano (per chi ne ha bisogno)
        self.btn_connect.setContextMenuPolicy(Qt.CustomContextMenu)
        self.btn_connect.customContextMenuRequested.connect(self._connect_menu)
        self.pill = QLabel()
        self.pill.setObjectName("pill")
        self.pill.setFixedHeight(20)
        self.pill.setMinimumWidth(64)
        self.pill.setAlignment(Qt.AlignCenter)
        self.addToolBarBreak()
        # 0.23.16: la riga dei comandi scelti, usata solo quando nella barra in alto non c'è posto
        fr = QToolBar(tr("I tuoi comandi"))
        fr.setObjectName("favrow")
        fr.setIconSize(tb.iconSize())
        fr.setMovable(False)
        fr.toggleViewAction().setVisible(False)
        self.addToolBar(Qt.TopToolBarArea, fr)
        self.addToolBarBreak()
        self.fav_row = fr
        self.numeric = NumericBar(self.editor, self.canvas)
        self.addToolBar(Qt.TopToolBarArea, self.numeric)
        self.apply_fav_bar(self.fav_bar_keys())
        tools = QToolBar(tr("Strumenti"))
        tools.setObjectName("tools")
        tools.setOrientation(Qt.Vertical)
        tools.setIconSize(QSize(20, 20))
        tools.setMovable(False)
        for name in ("select", "nodes", "trim", "-", "line", "freehand", "rect", "ellipse", "polygon", "star", "special",
                     "text", "-",
                     "measure", "position"):
            if name == "-":
                tools.addSeparator()
            elif name == "measure":  # 1.0: un pulsante per i due righelli, Misura e Quota
                from .righello_barra import RulerButton
                self.ruler = RulerButton(self, "right")
                self.ruler.setIconSize(tools.iconSize())
                self.ruler.setToolButtonStyle(tools.toolButtonStyle())
                tools.toolButtonStyleChanged.connect(self.ruler.setToolButtonStyle)
                tools.addWidget(self.ruler)
            else:
                tools.addAction(self.tool_actions[name])
        # 0.23.18 (Ale, 16/12): passando sul pulsante Nodi, la barretta con tutti i comandi dei nodi
        from .nodi_barra import NodeBar
        self.node_bar = NodeBar(self, tools.widgetForAction(self.tool_actions["nodes"]), "right")
        # 0.19.2: sotto «Posiziona laser», un po' staccati: un pulsante che raccoglie gli altri strumenti del menu
        # Strumenti e, subito sotto, quello di MakerHub (senza menu: apre il loro sito, dove si sceglie lo strumento)
        gap = QWidget()
        gap.setFixedHeight(10)
        tools.addWidget(gap)
        tools.addSeparator()
        b = QToolButton()
        b.setObjectName("toolsMenu")
        b.setIcon(style.icon("tools"))
        b.setIconSize(tools.iconSize())  # un pulsante aggiunto come controllo non prende da solo la misura della barra
        b.setToolTip(tr("Strumenti: forma con misure esatte, codice QR, testo su tracciato, puzzle, scultura, foto…"))
        b.setPopupMode(QToolButton.InstantPopup)
        b.setAutoRaise(True)
        b.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")
        b.setProperty("help_key", "tools_menu")
        b.setText(tr("Strumenti"))  # si vede solo con «i nomi sotto i comandi» (livello Principiante)
        tools.toolButtonStyleChanged.connect(b.setToolButtonStyle)
        tm = QMenu(b)
        for k in self.TOOLS_MENU:
            tm.addSeparator() if k == "-" else tm.addAction(a[k])
        b.setMenu(tm)
        self.btn_tools = b
        tools.addWidget(b)
        tools.addAction(a["makerhub_site"])
        self.tools_bar = tools
        self.addToolBar(Qt.LeftToolBarArea, tools)
        self.palette = PaletteBar(self.editor)
        self.addToolBar(Qt.BottomToolBarArea, self.palette)

    def _dock(self, title, widget, area=Qt.RightDockWidgetArea, name=None):
        d = QDockWidget(title, self)
        d.setObjectName(name or title)
        from .widgets import shrinkable

        heartbeat.beat()
        shrinkable(widget)
        if not isinstance(widget, QScrollArea):  # se lo spazio non basta il pannello scorre, non si schiaccia
            sa = QScrollArea()
            sa.setWidgetResizable(True)
            sa.setFrameShape(QFrame.NoFrame)
            sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sa.setWidget(widget)
            widget = sa
        d.setWidget(widget)
        # niente "X": i pannelli non si perdono più (si scelgono dalle schede o da Visualizza → Pannelli)
        d.setFeatures(QDockWidget.NoDockWidgetFeatures)
        d.setTitleBarWidget(QWidget())  # il titolo è già sulla scheda: niente barra doppia
        d.setMinimumWidth(300)
        icons = {"dock_layers": "layers", "dock_props": "settings", "dock_laser": "laser", "dock_move": "move",
                 "dock_camera": "camera", "dock_machine": "machine", "dock_console": "console"}
        act = QAction(style.icon(icons.get(name, "settings")), title, self)
        act.triggered.connect(lambda _=False, d=d: self.show_panel(d))
        self.m_panels.addAction(act)
        return d

    def show_machine_panel(self, focus=None):
        """Pannello Macchina in primo piano, nella Classica (pannello a destra) e nel Banco (Officina)."""
        if getattr(self, "banco", None) is not None:
            self.banco.officina_show("machine")
        else:
            d = getattr(self, "docks", {}).get("machine")
            if d is not None:
                d.show()
                d.raise_()
        if focus is not None:
            focus.setFocus()

    def show_panel(self, d):
        d.show()
        d.raise_()
        d.widget().setFocus()

    def reset_layout(self):
        """Torna alla disposizione iniziale dei pannelli (quella registrata all'avvio)."""
        if getattr(self, "_default_state", None) is not None:
            for d in self.docks.values():
                d.setFloating(False)
                d.show()
            self.restoreState(self._default_state, 5)
            self.docks["layers"].raise_()
            self.docks["laser"].raise_()
            QTimer.singleShot(0, self._clean_tabbars)
            h = max(self.height() - 160, 600)
            QTimer.singleShot(50, lambda: (self.resizeDocks([self.docks["layers"], self.docks["laser"]],
                                                             [int(h * 0.55), int(h * 0.45)], Qt.Vertical),
                                           self.resizeDocks([self.docks["layers"]],
                                                            [max(420, min(480, self.width() // 3))], Qt.Horizontal)))

    def _build_docks(self):
        from ..app import ConsolePanel, MachinePanel
        from ..camera_panel import CameraPanel

        self.layers = LayersPanel(self.editor, lambda: self.profile)
        self.props = PropertiesPanel(self.editor, self.canvas)
        self.laser = LaserPanel(self.ctl, self.qs)
        self._laser_profile(self.profile)
        # punto di riferimento (9 pallini) e tipo di partenza: l'anteprima sul piano si sposta subito
        self._place_timer = QTimer(self)
        self._place_timer.setSingleShot(True)
        self._place_timer.setInterval(150)
        self._place_timer.timeout.connect(self._placement_changed)
        self._place_anchor_only = False  # 0.23.1: è cambiato solo il punto (non la partenza)
        self.laser.anchor.changed.connect(lambda *_: self._place_later(True))
        self.laser.start_from.currentIndexChanged.connect(lambda *_: self._place_later(False))
        self.laser.anchor_all.toggled.connect(lambda *_: self._place_later(False))  # 0.23.18
        self.laser.b_goto_anchor.clicked.connect(self.goto_anchor)
        self.laser.inv_x.toggled.connect(lambda on: self.set_axis_inverted("x", on))
        self.laser.inv_y.toggled.connect(lambda on: self.set_axis_inverted("y", on))
        self.laser.slow_travel.toggled.connect(lambda *_: self.set_slow_travel())  # 0.21.2
        self.ctl.slow_return = lambda: self.profile.approach_speed()  # 1.0: ritorni nelle pause alla velocità scelta
        self.laser.slow_approach.toggled.connect(lambda *_: self.set_slow_travel())  # 0.23.9
        # 0.23.9: verifica completa (tutte le righe) invece di quella rapida
        self.ctl.check_full = self.laser.verify_full.isChecked()
        self.laser.verify_full.toggled.connect(lambda on: setattr(self.ctl, "check_full", bool(on)))
        self.laser.travel_feed.editingFinished.connect(self.set_slow_travel)
        self.move = MovePanel(self.ctl, self.qs, lambda: self.profile, self.canvas.head_pos)
        self.move.pad.attach_laser(self.laser)  # 0.19.5: Puntino e Lucciola al centro delle frecce
        self.move.pad.travel_fix_requested.connect(self.use_board_travel)  # 0.21.2
        self.move.pjoy.actions.update(stop=self.ctl.stop_job,  # 0.21.2: Contorno dal controller sempre a laser spento
                                      frame=lambda: self.frame_job("box", laser_off=True))
        self.machine = MachinePanel(self.ctl, self.profile, self.on_profile)
        self.camera = CameraPanel(self.ctl, self)
        self.camera.bg_changed.connect(self.plate_bar.bg_refresh)  # 0.20.5: pulsante dello sfondo accanto alle schede
        self.plate_bar.bg_refresh()
        self.console = ConsolePanel(self.ctl)
        d1 = self._dock(tr("Livelli"), self.layers, name="dock_layers")
        d2 = self._dock(tr("Proprietà"), self.props, name="dock_props")
        d3 = self._dock(tr("Laser"), self.laser, name="dock_laser")
        d4 = self._dock(tr("Movimento"), self.move, name="dock_move")
        d5 = self._dock(tr("Camera"), self.camera, name="dock_camera")
        d6 = self._dock(tr("Macchina"), self.machine, name="dock_machine")
        d7 = self._dock(tr("Console"), self.console, name="dock_console")
        # due gruppi a destra: progettazione (sopra) e macchina (sotto)
        from PySide6.QtWidgets import QTabWidget

        self.setTabPosition(Qt.RightDockWidgetArea, QTabWidget.North)
        self.addDockWidget(Qt.RightDockWidgetArea, d1, Qt.Vertical)
        self.addDockWidget(Qt.RightDockWidgetArea, d3, Qt.Vertical)
        self.tabifyDockWidget(d1, d2)
        prev = d3
        for d in (d4, d5, d6, d7):  # ognuno sull'ultimo aggiunto: evita la barra intermedia di Qt
            self.tabifyDockWidget(prev, d)
            prev = d
        d1.raise_()
        d3.raise_()
        self.resizeDocks([d1, d3], [420, 520], Qt.Vertical)
        self.resizeDocks([d1], [430], Qt.Horizontal)
        self.docks = {"layers": d1, "props": d2, "laser": d3, "move": d4, "camera": d5, "machine": d6, "console": d7}
        # 0.19.2: la riga era più larga del pannello (porta con il nome lungo + stato scritto per esteso) e il
        # pannello veniva tagliato a destra. Ora la porta si stringe (il nome intero è nel suggerimento e nell'elenco)
        # e, se proprio non c'è posto, spariscono prima lo stato scritto (è anche nella barra in basso) e poi
        # «Riconosci la macchina» (è nel menu Laser)
        from .widgets import SqueezeRow

        conn = SqueezeRow()
        conn.setObjectName("connbar")
        hl = QHBoxLayout(conn)
        hl.setContentsMargins(6, 4, 6, 4)
        hl.setSpacing(4)
        self.port_combo.setMinimumWidth(70)
        self.port_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.port_combo.setMinimumContentsLength(6)
        self.port_combo.view().setTextElideMode(Qt.ElideNone)
        self.port_combo.view().setMinimumWidth(320)
        hl.addWidget(self.port_combo, 1)
        hl.addWidget(self.btn_refresh)
        hl.addWidget(self.btn_wifi)
        ib = QToolButton()
        ib.setDefaultAction(self.acts["identify"])
        hl.addWidget(ib)
        hl.addWidget(self.btn_connect)
        hl.addWidget(self.pill)
        conn.set_optional([self.pill, ib])
        self.connbar = conn
        self.laser.layout().insertWidget(0, conn)
        # 0.20.9 (Ale, 19/11): sopra la porta, la tendina dei laser configurati (con il menu ⋯ per il nome)
        from .laser_picker import LaserPicker

        self.laser_pick = LaserPicker(self)
        self.laser.layout().insertWidget(0, self.laser_pick)
        QTimer.singleShot(0, self._clean_tabbars)
        QTimer.singleShot(250, self._balance_docks)

    def _clean_tabbars(self):
        """Nasconde eventuali barre di schede rimaste orfane (difetto noto di Qt con tabifyDockWidget)."""
        from PySide6.QtWidgets import QTabBar

        groups = []
        for d in self.docks.values():
            g = {d.windowTitle()} | {x.windowTitle() for x in self.tabifiedDockWidgets(d)}
            if g not in groups:
                groups.append(g)
        for tb in self.findChildren(QTabBar):
            if tb.parent() is self and tb.isVisible():
                tabs = {tb.tabText(i) for i in range(tb.count())}
                if tabs and tabs not in groups:
                    tb.hide()

    def _balance_docks(self):
        if getattr(self, "banco", None) is not None:  # nel Banco i pannelli stanno nell'Officina
            return
        if self.qs.value("win_state_v5") is None:
            h = max(self.height() - 160, 600)
            self.resizeDocks([self.docks["layers"], self.docks["laser"]], [int(h * 0.58), int(h * 0.42)], Qt.Vertical)
            self.resizeDocks([self.docks["layers"]], [max(420, min(480, self.width() // 3))], Qt.Horizontal)

    def _build_banner(self):
        f = QFrame()
        f.setObjectName("alarm")
        h = QHBoxLayout(f)
        h.setContentsMargins(14, 8, 14, 8)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        h.addWidget(self.banner_text, 1)
        self.banner_buttons = QHBoxLayout()
        h.addLayout(self.banner_buttons)
        x = QToolButton()
        x.setIcon(style.icon("x"))
        x.clicked.connect(self._dismiss_banner)
        h.addWidget(x)
        f.hide()
        self._banner_kind = None
        self._alarm_dismissed = False
        return f

    def show_banner(self, text, kind="alarm", buttons=(), hint=False):
        """hint=True: solo un suggerimento (es. «Fai l'homing»), che la modalità esperto non mostra."""
        if hint and self.expert_mode():
            return
        self._banner_hint = hint
        self._banner_kind = kind
        col = {"alarm": (C["danger"], "#3A1418", "#FFD9DA"), "info": (C["accent"], "#10264D", "#D6E6FF"),
               "warn": (C["warn"], "#3A2A0A", "#FFE8B8")}[kind]
        col = tuple(tc(x) for x in col)
        self.banner.setStyleSheet(f"QFrame#alarm {{ background:{col[1]}; border-bottom:1px solid {col[0]}; }}")
        self.banner_text.setStyleSheet(f"color:{col[2]}; font-weight:600;")
        self.banner_text.setText(text)
        while self.banner_buttons.count():
            w = self.banner_buttons.takeAt(0).widget()
            if w:
                w.setParent(None)
        for label, fn in buttons:
            b = QPushButton(label)
            b.clicked.connect(fn)
            self.banner_buttons.addWidget(b)
        self.banner.show()

    def _dismiss_banner(self):
        if self._banner_kind == "alarm":
            self._alarm_dismissed = True
        self.banner.hide()

    CURSORE_VUOTO = "X\t—\nY\t—"

    def _testo_posizione(self, bx, by, wx, wy):
        return tr("testa\t{0:8.2f}, {1:8.2f}\nlavoro\t{2:8.2f}, {3:8.2f}", bx, by, wx, wy)

    def _testo_velocita(self, feed, potenza):
        return tr("F\t{0}\npotenza\t{1:.0f}%", units.fmt(feed), potenza)

    def _testo_cursore(self, x, y):
        return tr("X\t{0:.2f} mm\nY\t{1:.2f} mm", x, y)

    def _barra_posizione(self, bx, by, wx, wy):
        self.lbl_head.setText(self._testo_posizione(bx, by, wx, wy))

    def _barra_velocita(self, feed, potenza):
        self.lbl_fs.setText(self._testo_velocita(feed, potenza))

    def _barra_cursore(self, x, y):
        self.lbl_cursor.setText(self._testo_cursore(x, y))

    def _build_statusbar(self):
        from .barra_stato import BarraStato

        sb = BarraStato()  # 0.23.19: i messaggi lunghi vanno a capo e, se serve, scorrono
        self.setStatusBar(sb)
        from PySide6.QtGui import QFontMetrics

        mono = fontscale.css(f"font-family: '{style.MONO_FONT}', Consolas, monospace; font-size: 8.5pt;")
        fm = QFontMetrics(style.mono_font(8.5))

        def own_fm(lab):
            # 0.20.7: la misura con il carattere con cui la scritta si disegna davvero (quello del suo stile); se il
            # carattere scelto manca e Qt ne usa un altro, prima la misura e il disegno non coincidevano più e i numeri
            # che cambiano spostavano il resto della barra (prove su Windows con i caratteri veri, 18/11)
            lab.ensurePolished()
            return QFontMetrics(lab.font()) if lab.font().family() else fm

        def fixed(sample):  # larghezza fissa: i numeri che cambiano non spostano il resto della barra
            lab = QLabel("")
            lab.setStyleSheet(mono)
            lab.setFixedWidth(max(fm.horizontalAdvance(sample), own_fm(lab).horizontalAdvance(sample)) + 14)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            return lab

        self.lbl_zoom = fixed("00000%")

        def righe(campione, fissa=False):
            # 0.23.19 (Ale, 21/12): due righe «nome valore» al posto di una riga lunga; la larghezza è quella dei
            # numeri più lunghi che possono comparire, così niente si sposta e niente si sovrappone
            lab = RigheLabel("", elide=Qt.ElideRight)
            lab.setStyleSheet(mono)
            lab.riserva(campione)
            if fissa:
                lab.setFixedWidth(lab._reserve)
            return lab

        self.lbl_cursor = righe(self._testo_cursore(-9999.99, -9999.99), fissa=True)
        self.lbl_cursor.setToolTip(tr("Posizione del puntatore del mouse sul piano"))
        self.lbl_cursor.setText(self.CURSORE_VUOTO)
        self.lbl_head = righe(self._testo_posizione(-9999.99, -9999.99, -9999.99, -9999.99))
        self.lbl_head.setToolTip(tr("testa: posizione della testa sul piano. lavoro: la stessa posizione nelle "
                                    "coordinate di lavoro della scheda (X, Y)"))
        self.lbl_fs = righe(self._testo_velocita(60000, 100))
        self.lbl_fs.setToolTip(tr("Velocità e potenza che la macchina sta usando adesso"))
        self.sb_machine = QPushButton(tr("○  Laser non connesso"))
        self.sb_machine.setFlat(True)
        self.sb_machine.setCursor(Qt.PointingHandCursor)
        self.sb_machine.setToolTip(tr("Clic: connetti / disconnetti il laser"))
        self.sb_machine.clicked.connect(lambda: self.toggle_connection())
        # 0.23.17 (Ale): la monetina in basso a sinistra apre «Costi e preventivo del lavoro»
        self.sb_costs = QToolButton()
        self.sb_costs.setObjectName("sbcosts")
        self.sb_costs.setAutoRaise(True)
        self.sb_costs.setIcon(style.icon("coin", size=16))  # al posto giusto subito dopo: aggiorna_icona_costi
        self.sb_costs.setIconSize(QSize(16, 16))
        self.sb_costs.setCursor(Qt.PointingHandCursor)
        self.sb_costs.setToolTip(tr("Costi e preventivo del lavoro"))
        self.sb_costs.clicked.connect(lambda *_: self.acts["costs"].trigger())
        self.aggiorna_icona_costi()
        # monetina e pulsante del laser in un solo contenitore: le posizioni degli altri pezzi della barra non cambiano
        left = QWidget()
        ll = QHBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(2)
        ll.addWidget(self.sb_costs)
        ll.addWidget(self.sb_machine)
        sb.addWidget(left)
        self.sb_rotary = QPushButton(tr("⟳ Rotativo attivo"))
        self.sb_rotary.setFlat(True)
        self.sb_rotary.setCursor(Qt.PointingHandCursor)
        self.sb_rotary.setStyleSheet(css("color:#FFB347; font-weight:700;"))
        self.sb_rotary.setToolTip(tr("L'asse Y comanda il rotativo. Clic per le impostazioni"))
        self.sb_rotary.clicked.connect(self.rotary_dialog)
        sb.addWidget(self.sb_rotary)
        self.sb_rotary.setVisible(self.rotary_settings() is not None)
        snaps = QWidget()
        sl = QHBoxLayout(snaps)
        sl.setContentsMargins(0, 0, 8, 0)
        sl.setSpacing(4)
        for key, text in (("snap_obj", tr("Aggancio oggetti")), ("snap_grid", tr("Griglia"))):
            b = QToolButton()
            b.setDefaultAction(self.acts[key])
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setObjectName("snapbtn")
            b.setIconSize(QSize(14, 14))
            sl.addWidget(b)
        sb.addPermanentWidget(snaps)
        # 0.20.0: da quale file vengono le forme selezionate (si vede solo con una selezione importata). 0.20.1: non
        # allarga mai la barra, quindi mai la finestra (Evoluzione2, 15/11: aprendo un progetto la finestra usciva dallo
        # schermo a destra, con i pannelli e i menu); se lo spazio non basta la scritta si accorcia con «…»
        self.lbl_origin = ShrinkLabel("")
        self.lbl_origin.setObjectName("muted")
        self.lbl_origin.setMaximumWidth(260)
        self.lbl_origin.hide()
        # in un contenitore sempre presente e largo 0 quando la scritta non c'è: così, quando compare, la barra non
        # aggiunge nemmeno lo spazio fra un elemento e l'altro (0.20.1)
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        hl.addWidget(self.lbl_origin)
        holder.setMinimumWidth(0)
        self._origin_holder = holder
        sb.addPermanentWidget(holder)
        # 0.23.12: quale livello sta incidendo («In incisione: C07 · livello 2 di 3»); c'è solo durante un lavoro
        self.lbl_job_layer = ShrinkLabel("")
        self.lbl_job_layer.setMaximumWidth(320)
        self.lbl_job_layer.setToolTip(tr("Il livello che il laser sta incidendo adesso"))
        self.lbl_job_layer.hide()
        sb.addPermanentWidget(self.lbl_job_layer)
        for w in (self.lbl_fs, self.lbl_head, self.lbl_cursor, self.lbl_zoom):
            sb.addPermanentWidget(w)

    def _wire(self):
        e, c, ctl = self.editor, self.canvas, self.ctl
        c.cursor_moved.connect(self._barra_cursore)
        c.zoom_changed.connect(lambda k: self.lbl_zoom.setText(f"{k / 3.78 * 100:5.0f}%"))
        c.status.connect(lambda t: self.statusBar().showMessage(t, 4000))
        c.tool_changed.connect(lambda n: self.tool_actions[n].setChecked(True) if n in self.tool_actions else None)
        c.tool_changed.connect(self._tool_changed)
        c.tool_changed.connect(lambda *_: self._update_sel_actions())  # 0.19.6: Allinea sui nodi
        self._plate_views, self._view_uid = {}, self.editor.doc.plate.uid  # 0.19.6: vista di ogni piano
        e.plates_changed.connect(self._plate_view_switch)
        e.plates_changed.connect(lambda *_: self._update_job_overlay())  # 0.20.7
        e.plates_changed.connect(lambda *_: self._marks_show())  # 0.23.12: i segni sono del piano del lavoro
        c.edit_text.connect(self._edit_text)
        c.edit_photo.connect(self._photo_double_click)  # 0.23.17
        c.tool_lock_changed.connect(lambda n: tool_lock_tab.sync(self, n))  # 0.23.17: linguetta sullo strumento in serie
        c.goto_requested.connect(self.goto_bed)
        c.live_moved.connect(self._live_moved)  # 0.23.9
        c.context_requested.connect(self.open_context_menu)  # 0.18.6: solo nella classica (vedi open_context_menu)
        c.jog_requested.connect(self._jog_passo)  # 0.23.18: dentro il piano dopo l'homing (jogpad.clamp_step)
        e.message.connect(lambda t: self.statusBar().showMessage(t, 5000))
        e.history_changed.connect(self._update_title)
        e.history_changed.connect(self._update_undo)
        e.selection_changed.connect(self._update_sel_actions)
        e.changed.connect(self._doc_changed)
        self.move.goto_bed.connect(self.goto_bed)
        ctl.autofocus_done.connect(self._autofocus_done)
        self.laser.start_requested.connect(self.start_job)
        self.layers.material_requested.connect(self.material_library)
        self.layers.defaults_requested.connect(self.layers_as_default)
        self.props.trace_requested.connect(self.trace_dialog)
        self.props.photo_requested.connect(self.photo_dialog)
        self.props.variables_requested.connect(self.variables_dialog)
        variables.on_change(self._vars_changed)
        self.laser.verify_requested.connect(self.verify_job)
        self.laser.frame_requested.connect(self.frame_job)
        self.laser.preview_requested.connect(self.preview_job)
        self.laser.save_requested.connect(self.save_gcode)
        self.laser.run_file_requested.connect(self.run_gcode_file)
        ctl.connection_changed.connect(self.on_connection)
        ctl.status_changed.connect(self.on_status)
        ctl.air_changed.connect(self._air_from_board)  # 0.23.0: il pulsante Aria segue la scheda
        ctl.alarm_raised.connect(lambda code, t: self.show_banner(f"⚠  Allarme {code}: {t}", "alarm",
                                                                  [(tr("Sblocca"), ctl.unlock), (tr("Homing"), self.home_user)]))
        ctl.message.connect(lambda m: self.statusBar().showMessage(m, 5000))
        ctl.homed_changed.connect(self.on_homed)
        ctl.homing_refused.connect(self.on_homing_refused)
        # 0.23.11: un allarme (homing fallito) o lo stacco annullano il parcheggio chiesto per quell'homing
        ctl.alarm_raised.connect(lambda *_: setattr(self, "_park_dopo_homing", 0.0))
        ctl.connection_changed.connect(lambda ok, *_: None if ok else setattr(self, "_park_dopo_homing", 0.0))
        ctl.lid_paused.connect(self.on_lid_paused)  # 0.23.10: coperchio aperto durante il lavoro (Falcon A1)
        ctl.home_guard = self._home_guard  # 0.22.6: rotativo sulla Z
        from . import zone_ui

        zone_ui.attach(self)  # 0.23.9: zone vietate alla testa (controllo della scheda e disegno sul piano)
        ctl.settings_ready.connect(self._auto_identify)
        ctl.settings_ready.connect(self._check_board_travel)  # 0.21.2
        ctl.settings_ready.connect(self._check_fast_travel)  # 0.23.18
        # 0.23.19: alla PRIMA lettura di «$$» dopo un collegamento: la scheda ha conservato la calibrazione degli assi?
        # (non a ogni lettura: durante la scrittura di X e poi di Y la scheda ha per un attimo X nuovo e Y vecchio)
        ctl.connection_changed.connect(lambda on, *_a: setattr(self, "_axis_cal_visto", False) if on else None)
        ctl.settings_ready.connect(self._axis_cal_alla_connessione)
        # 0.23.12 (Jens, Ortur R2): rimette $1 com'era se una calibrazione non ci è riuscita da sola
        from .motori_ui import Custode

        self.motori = Custode(self)
        ctl.travel_suspect.connect(self._travel_suspect)
        ctl.check_finished.connect(self._check_done)
        ctl.job_error.connect(self._job_error)
        ctl.g55_refused.connect(self._g55_refused)
        ctl.job_finished.connect(self._job_finished)
        from .contaore_ui import OreLavoro

        self.ore = OreLavoro(self, config_dir())  # 0.23.15: ore di lavoro del laser e promemoria di manutenzione
        self.cool_refresh()  # 0.23.16: riga delle pause di raffreddamento
        ctl.user_pause.connect(self._user_pause)  # 0.20.2: pausa prima di un livello
        ctl.user_resumed.connect(self._user_resumed)
        ctl.cool_paused.connect(self._cool_paused)  # 0.23.16: pausa di raffreddamento
        ctl.cool_note.connect(self._cool_note)
        # offset G54 della scheda: serve ai test (materiale, scansione) sulle schede senza G55
        ctl.status_changed.connect(lambda _st: setattr(self.profile, "wcs_offset", self.ctl.wco))
        self._update_undo()
        self._update_sel_actions()

    # ================================================================ titolo / stato documento
    def _update_title(self):
        d = self.editor.doc
        name = os.path.basename(d.path) if d.path else d.name
        from .. import display_version  # 0.20.8: nella barra del titolo il nome della versione («0.20.VI»)

        self.setWindowTitle(tr("{0}{1} — FreeLaserCut {2}", '● ' if self.editor.dirty else '', name, display_version()))

    def _update_undo(self):
        e = self.editor
        self.acts["undo"].setEnabled(bool(e.undo_stack))
        self.acts["redo"].setEnabled(bool(e.redo_stack))
        self.acts["undo"].setText(tr("Annulla {0}", e.undo_label()).strip())
        self.acts["redo"].setText(tr("Ripeti {0}", e.redo_label()).strip())

    def _update_origin(self):
        """0.20.0: nella barra in basso il file da cui vengono le forme selezionate (nessuno: niente scritta)."""
        lab = getattr(self, "lbl_origin", None)
        if lab is None:
            return None
        names = origins(self.editor.selection)
        if not names:
            lab.hide()
            lab.setText("")
            lab.setAccessibleName("")
            return None
        text = tr("File: {0}", names[0]) if len(names) == 1 else tr("File: {0} e altri {1}", names[0], len(names) - 1)
        lab.setText(lab.fontMetrics().elidedText(text, Qt.ElideMiddle, 250))  # accorciata solo se non ci sta
        lab.setAccessibleName(text)  # il testo intero (lettori di schermo e prove)
        lab.setToolTip(tr("Le forme selezionate vengono da:") + "\n" + "\n".join(names))
        lab.show()
        return text

    def _update_sel_actions(self):
        self._update_origin()
        n = len(self.editor.selection)
        cv = getattr(self, "canvas", None)
        # 0.19.6: con lo strumento Nodi Allinea e Distribuisci servono anche con una forma sola (agiscono sui nodi)
        nodes_tool = cv is not None and cv.tool is not None and cv.tool is cv.tools.get("nodes")
        for k in ("cut", "copy", "duplicate", "delete", "to_path", "break", "reverse", "offset", "flip_h", "flip_v",
                  "rot_cw", "rot_ccw", "grid_array", "circ_array", "front", "back", "lock", "unlock", "close_paths", "join",
                  "simplify", "deform4", "deform16", "slots", "slots_thick"):
            self.acts[k].setEnabled(n >= 1)
        for k in ("group", "same_w", "same_h", "along_path"):
            self.acts[k].setEnabled(n >= 2)
        for k in ("align_left", "align_right", "align_top", "align_bottom", "align_hcenter", "align_vcenter",
                  "align_center"):
            self.acts[k].setEnabled(n >= (1 if nodes_tool else 2))
        for k in ("union", "difference", "intersection", "xor"):
            self.acts[k].setEnabled(n == 2)
        self.acts["crop_shape"].setEnabled(n >= 2)
        for k in ("dist_h", "dist_v", "dist_hc", "dist_vc"):
            self.acts[k].setEnabled(n >= (1 if nodes_tool else 3))
        self.acts["weld"].setEnabled(n >= 1)
        self.acts["trace"].setEnabled(n == 1 and isinstance(self.editor.selection[0], ImageShape))
        self.acts["photo"].setEnabled(n == 1 and (isinstance(self.editor.selection[0], ImageShape)
                                                  or self._clip_group_photo_ok(self.editor.selection)))
        clip_ok, unclip_ok = self._clip_states(self.editor.selection)
        self.acts["photo_clip"].setEnabled(clip_ok)
        self.acts["photo_unclip"].setEnabled(unclip_ok)
        self.acts["photo_cut_outline"].setEnabled(bool(ops.clipped_photos(self.editor.selection)))

    @staticmethod
    def _clip_group_photo_ok(sel):
        from ..core.ops import is_clip_group

        return len(sel) == 1 and is_clip_group(sel[0]) and sum(isinstance(c, ImageShape) for c in sel[0].children) == 1

    @staticmethod
    def _clip_states(sel):
        """0.20.3: (si può ritagliare, si può togliere il ritaglio) con questa selezione."""
        from ..core import ops

        leaves = [leaf for s in sel for leaf, _ in s.leaves() if not leaf.hidden]
        n_img = sum(isinstance(leaf, ImageShape) for leaf in leaves)
        return (n_img == 1 and len(leaves) > 1,
                bool(ops.clipped_photos(sel)) or any(ops.is_clip_group(s) for s in sel))

    def _plates_menu_state(self):
        n = len(self.editor.doc.plates)
        for k in ("plate_next", "plate_prev", "plate_delete"):
            self.acts[k].setEnabled(n > 1)
        self.acts["plate_overview"].setEnabled(n > 1 or self.acts["plate_overview"].isChecked())
        self.acts["plate_ghosts"].setEnabled(n > 1)

    def _sync_auto_name(self):
        """0.20.1: il nome dato dall'importazione segue i file che restano, finché il progetto non è salvato. Il nome
        resta finché c'è ancora una forma del suo file (in qualunque piano); tolte tutte, passa al primo file rimasto;
        senza forme importate torna «Senza titolo». Così Salva ed Esporta non propongono il nome di un file che sul
        piano non c'è più (e che si rischierebbe di sovrascrivere)."""
        d = self.editor.doc
        if not getattr(d, "name_auto", False) or d.path:
            return False
        present = set()
        for pl in d.plates:
            present.update(origins(pl.shapes))
        order = [n for n in getattr(d, "import_order", []) if n in present]
        order += sorted(present - set(order))  # file arrivati per un'altra strada (incolla da un altro progetto)
        new = os.path.splitext(order[0])[0] if order else tr("Senza titolo")
        if new == d.name:
            return False
        d.name = new
        return True

    def _live_moved(self):
        """0.23.9 (rapporto 750D): si stanno trascinando delle forme mentre sul piano c'è l'anteprima di un lavoro
        preparato prima: restava ferma al posto di prima per tutto il trascinamento e sembrava un doppione degli
        oggetti. Sparisce subito (il lavoro va comunque rifatto); durante un lavoro resta, è quello che il laser fa."""
        if not (self.ctl.job_active or self.ctl.checking):
            self.canvas.clear_preview()

    def _doc_changed(self):
        self._sync_auto_name()
        self._update_title()
        self.job = None  # il lavoro va rigenerato
        self._riuso.disegno_cambiato()  # 0.23.18: libera la memoria (a decidere il riuso è comunque l'impronta)
        self._big_photo_ok = False
        self._marks_clear()  # 0.23.12: le spunte dei livelli finiti valgono finché il disegno resta quello
        if not (self.ctl.job_active or self.ctl.checking):
            self.canvas.clear_preview()
            self.canvas.clear_trail()  # la traccia del lavoro finito non corrisponde più al disegno

    def _pick_tool(self, name):
        """Un clic sceglie lo strumento. Due clic di fila sullo stesso strumento di disegno (doppio clic sul pulsante,
        o due volte il tasto) lo bloccano (0.19.0): resta attivo dopo ogni forma, fino a Esc o a un altro strumento."""
        now = time.monotonic()
        stack = self.editor.undo_stack
        stamp = id(stack[-1]) if stack else 0  # fra i due clic non deve essere stato disegnato niente
        last_name, last_t, last_stamp = getattr(self, "_tool_pick", ("", 0.0, 0))
        self._tool_pick = (name, now, stamp)
        if (last_name == name and stamp == last_stamp and now - last_t <= QApplication.doubleClickInterval() / 1000.0
                and self.canvas.lock_tool(name)):
            self.statusBar().showMessage(tr("Strumento bloccato: disegna quante forme vuoi. Esc o un altro strumento per "
                                            "finire."), 8000)
            return
        self.canvas.set_tool(name)

    def _tool_changed(self, name):
        if not self.editor.selection:
            self.props.rebuild()
        if name == "special":
            self.docks["props"].show()
            self.docks["props"].raise_()

    def _edit_text(self, shape):
        self.docks["props"].show()
        self.docks["props"].raise_()
        QTimer.singleShot(0, self.props.focus_text)

    def _photo_double_click(self, shape):
        """0.23.17 (Ale): doppio clic con Selezione su una foto, o su una foto ritagliata con una forma = «Prepara
        foto». Passa dal comando del menu (stesse condizioni, stessa riga nelle ultime azioni). Su un gruppo qualsiasi
        non succede niente, come prima; una foto bloccata non si apre (non si modifica per sbaglio)."""
        if not (isinstance(shape, ImageShape) or self._clip_group_photo_ok([shape])):
            return
        if shape.locked:
            self.statusBar().showMessage(tr("Foto bloccata: sbloccala per prepararla"), 4000)
            return
        self.editor.select([shape])

        def apri():  # dopo che il piano ha finito con il doppio clic (il rilascio del tasto non finisce nella finestra)
            if self.editor.selection == [shape] and self.acts["photo"].isEnabled():
                self.acts["photo"].trigger()

        QTimer.singleShot(0, apri)

    def _set_snap(self, attr, on):
        setattr(self.canvas, attr, on)
        self.qs.setValue(attr, on)
        self.statusBar().showMessage((tr("Aggancio agli oggetti ") if attr == "snap_objects" else tr("Aggancio alla griglia "))
                                     + (tr("attivo") if on else tr("disattivato")) + tr("  (Alt lo sospende mentre trascini)"), 3000)

    def deform(self, mode):
        """0.20.9: Deforma la selezione: "persp" = 4 punti (prospettiva), "grid" = 16 punti. -> lo strumento o None."""
        t = self.canvas.tools["deform"]
        why = t.start(mode)
        if why:
            self.statusBar().showMessage(why, 6000)
            return None
        self.statusBar().showMessage(tr("Trascina i punti gialli. Invio (o doppio clic) applica, Esc annulla"), 10000)
        return t

    def slots_dialog(self, old=None, new=None, tol=0.1):
        """0.20.9: larghezza delle fessure della selezione. Con old e new dati: subito, senza finestra.
        -> (fessure cambiate, saltate) o None."""
        from .dialogs_shapes import SlotsDialog, resize_slots

        sel = [s for s in self.editor.editable() if not isinstance(s, ImageShape)]
        if not sel:
            self.statusBar().showMessage(tr("Seleziona prima il pezzo con le fessure"), 5000)
            return None
        if old is None or new is None:
            dlg = SlotsDialog(self, sel)
            ok = dlg.exec()
            self.canvas.overlay_paths = []
            self.canvas.viewport().update()
            if not ok:
                return None
            old, new, tol = dlg.values()
        res = resize_slots(self.editor, sel, old, new, tol)
        if res is None:
            return None
        done, skipped = res
        if not done:
            self.statusBar().showMessage(tr("Nessuna fessura da {0:g} mm (± {1:g}) nella selezione", old, tol), 6000)
        else:
            msg = tr("Fessure cambiate da {0:g} a {1:g} mm: {2}", old, new, done)
            if skipped:
                msg += " · " + tr("saltate perché troppo vicine: {0}", skipped)
            self.statusBar().showMessage(msg, 8000)
        return done, skipped

    def thickness_dialog(self, old=None, new=None, tol=0.3):
        """0.22.0: adatta gli incastri della selezione a un materiale di spessore diverso. Con old e new dati: subito,
        senza finestra. -> ({tipo: cambiate}, saltate) o None."""
        from .dialogs_shapes import ThicknessDialog, change_thickness, thickness_text

        sel = [s for s in self.editor.editable() if not isinstance(s, ImageShape)]
        if not sel:
            self.statusBar().showMessage(tr("Seleziona prima i pezzi con gli incastri"), 5000)
            return None
        if old is None or new is None:
            dlg = ThicknessDialog(self, sel)
            self.thickness_last_dialog = dlg
            ok = dlg.exec() if not os.environ.get("FLC_NO_DIALOGS") else False
            self.canvas.overlay_paths = []
            self.canvas.viewport().update()
            if not ok:
                return None
            old, new, tol = dlg.values()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = change_thickness(self.editor, sel, old, new, tol)
        finally:
            QApplication.restoreOverrideCursor()
        if res is None:
            return None
        done, skipped = res
        if not sum(done.values()):
            self.statusBar().showMessage(tr("Nessun incastro da {0:g} mm (± {1:g}) nella selezione", old, tol), 6000)
        else:
            msg = tr("Incastri adattati da {0:g} a {1:g} mm: {2}", old, new, thickness_text(done))
            if skipped:
                msg += " · " + tr("{0} restano come sono", skipped)
            self.statusBar().showMessage(msg, 8000)
        return done, skipped

    def _set_guides_opt(self, attr, on):
        """0.20.9: guide visibili / aggancio alle guide (restano nelle preferenze)."""
        setattr(self.canvas, attr, bool(on))
        self.qs.setValue(attr, bool(on))
        self.canvas.viewport().update()

    def add_guide_dialog(self, kind=None, pos=None):
        """Guida nel punto esatto. kind "h"|"v", pos in mm sul piano; senza: lo chiede. -> indice o None."""
        from ..core import guides as gd

        if kind is None or pos is None:
            from PySide6.QtWidgets import QInputDialog

            items = [tr("Orizzontale (a una Y)"), tr("Verticale (a una X)")]
            it, ok = QInputDialog.getItem(self, tr("Guida a misura"), tr("Che guida?"), items, 0, False)
            if not ok:
                return None
            kind = "h" if it == items[0] else "v"
            c = self.canvas.cursor_bed
            pos, ok = QInputDialog.getDouble(self, tr("Guida a misura"),
                                             tr("Posizione (mm)") + (" Y" if kind == "h" else " X"),
                                             round(c.y() if kind == "h" else c.x(), 1), -gd.LIMIT, gd.LIMIT, 2)
            if not ok:
                return None
        lst, idx = gd.add(self.editor.doc.guides, kind, pos)
        if idx is None:
            self.statusBar().showMessage(tr("C'è già una guida lì"), 4000)
            return None
        self.acts["guides_show"].setChecked(True)
        self._set_guides_opt("show_guides", True)
        self.canvas.set_guides(lst)
        return idx

    def clear_guides(self):
        n = len(self.editor.doc.guides)
        self.canvas.set_guides([])
        if n:
            self.statusBar().showMessage(tr("Guide tolte: {0}", n), 4000)
        return n

    def _toggle_trail(self, on):
        """0.20.7: accende o spegne la scia dell'incisione sul piano (resta nelle preferenze)."""
        self.canvas.set_trail_shown(on)
        self.qs.setValue("show_trail", bool(on))

    def _update_job_overlay(self):
        """0.20.7: mentre il laser incide un piano e si guarda un altro piano con «Mostra gli altri piani» spento,
        anteprima e scia del lavoro in corso non si vedono (tornano tornando sul piano del lavoro, o a lavoro finito).
        -> True se si vedono."""
        busy = (self.ctl.job_active or self.ctl.checking) and self._job_plate is not None \
            and self._job_plate != self.editor.doc.plate.uid
        shown = not (busy and not self.canvas.show_ghosts)
        self.canvas.set_job_overlay(shown)
        return shown

    def _toggle_light_bed(self, on):
        self.canvas.light_bed = on
        self.qs.setValue("light_bed", on)
        self.canvas.resetCachedContent()
        self.canvas.viewport().update()

    def _toggle_filled(self, on):
        self.canvas.filled_view = on
        self.canvas.sync()

    def _toggle_grid(self, on):
        self.canvas.show_grid = on
        self.canvas.viewport().update()

    def _toggle_dither(self, on):
        self.canvas.dither_preview = on
        self.canvas.sync()

    # ================================================================ file
    def _confirm_discard(self):
        if not self.editor.dirty or not self.editor.doc.all_shapes():
            return True
        r = QMessageBox.question(self, tr("Modifiche non salvate"), tr("Il progetto ha modifiche non salvate. Salvarle?"),
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.file_save()
        return r == QMessageBox.Discard

    def file_new(self):
        if self._confirm_discard():
            variables.from_dict(None)
            self.editor.set_document(Document())
            self._update_title()

    def file_open(self, path=None):
        if not self._confirm_discard():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("Apri progetto"), self.qs.value("last_dir", os.path.expanduser("~")),
                                                  OPEN_FILTER + ";;" + tr("Tutti i file (*)"))
        if not path:
            return
        warnings = None
        try:
            if path.lower().endswith((".lbrn2", ".lbrn")):
                from ..core import lbrn

                doc, warnings = lbrn.load(path)
                doc.from_frame()  # 0.19.3: un progetto è legato al piatto; con il piano ruotato si vede ruotato
            else:
                doc = Document.load(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, tr("Apri progetto"), tr("Impossibile aprire il file:\n{0}", exc))
            return
        self.qs.setValue("last_dir", os.path.dirname(path))
        self.editor.set_document(doc)
        self._add_recent(path)
        self._update_title()
        self.canvas.fit_bed()
        from . import zone_ui

        zone_ui.progetto_aperto(self)  # 0.23.10: zone fatte con un'altra macchina
        if warnings is not None:  # progetto .lbrn2/.lbrn: si salva come nuovo progetto FreeLaserCut
            n = len(doc.used_layers())
            msg = (tr("Progetto aperto: {0} oggetti, {1} livelli con le loro impostazioni (velocità convertite da mm/s a mm/min). Salvandolo diventa un progetto FreeLaserCut.", len(doc.shapes), n))
            if warnings:
                msg += tr("  Avvisi: ") + "; ".join(sorted(set(warnings)))
            self.statusBar().showMessage(msg, 15000)
            self.editor.doc.path = None
            self.editor.dirty = True
            self._update_title()

    def file_save(self):
        d = self.editor.doc
        if not d.path:
            if getattr(d, "drive", None):
                # 0.23.8 (Ale): un progetto aperto dal Google Drive, o salvato lì, senza un file sul disco:
                # «Salva» aggiorna il suo file sul Drive
                from . import dialogs_gdrive as dd

                return dd.salva_diretto(self)
            return self.file_save_as()
        try:
            d.save(d.path)
        except Exception as exc:  # noqa: BLE001  0.23.7: non solo gli errori del disco; il file di prima resta intatto
            QMessageBox.warning(self, tr("Salva"), tr("Impossibile salvare:\n{0}", exc))
            return False
        self.editor.dirty = False
        self._update_title()
        self.statusBar().showMessage(tr("Salvato: {0}", d.path), 4000)
        return True

    # ---- 0.22.0: Galleria dei lavori condivisi
    def gallery_share(self, *_):
        """File → Condividi nella Galleria: il modulo breve, poi l'invio. -> la finestra (per le prove), o None."""
        from .. import galleria
        from . import dialogs_galleria as dg

        if not [s for s in self.editor.doc.all_shapes() if not s.hidden]:
            dg.avviso(self, galleria.testo_errore("vuoto"), tr("Condividi nella Galleria"))
            return None
        dlg = dg.ShareDialog(self)
        if not os.environ.get("FLC_NO_DIALOGS"):
            dlg.exec()
        return dlg

    def gallery_open(self, *_):
        """File → Galleria FreeLaserCut: sfoglia i lavori degli altri. -> la finestra (per le prove)."""
        from . import dialogs_galleria as dg

        dlg = dg.GalleryDialog(self)
        if not os.environ.get("FLC_NO_DIALOGS"):
            dlg.exec()
        return dlg

    # ---- 0.23.8 (in prova): Google Drive
    def drive_open(self, *_):
        """File → Apri da Google Drive: un progetto si apre, un disegno o una foto si importa. -> la finestra."""
        from . import dialogs_gdrive as dd

        return dd.comando_apri(self)

    def drive_save(self, *_):
        """File → Salva su Google Drive. -> la finestra (per le prove), o None se il progetto è vuoto."""
        from . import dialogs_gdrive as dd

        return dd.comando_salva(self)

    def project_stem(self):
        """0.20.0: il nome del progetto per i file da salvare: quello del file aperto, o il nome dato dall'importazione;
        None se è ancora «Senza titolo»."""
        d = self.editor.doc
        if d.path:
            return os.path.splitext(os.path.basename(d.path))[0]
        return d.name if d.name and d.name not in (tr("Senza titolo"), "Senza titolo") else None

    def file_save_as(self):
        start = os.path.join(self.qs.value("last_dir", os.path.expanduser("~")),
                             (self.project_stem() or self.editor.doc.name or "progetto") + ".flcut")
        path, _ = QFileDialog.getSaveFileName(self, tr("Salva progetto"), start, FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(".flcut"):
            path = (path[:-5] if path.lower().endswith(".fbrn") else path) + ".flcut"
        self.qs.setValue("last_dir", os.path.dirname(path))
        self.editor.doc.path = path
        self.editor.doc.name = os.path.splitext(os.path.basename(path))[0]
        self.editor.doc.name_auto = False  # 0.20.1: ora il nome è quello del file
        ok = self.file_save()
        if ok:
            self._add_recent(path)
        return ok

    def _add_recent(self, path):
        rec = [p for p in impostazioni.elenco_testi(self.qs, "recent") if p != path]  # 0.23.12 (N3)
        rec.insert(0, path)
        self.qs.setValue("recent", rec[:10])
        self._refresh_recent()

    def _refresh_recent(self):
        self.m_recent.clear()
        for p in impostazioni.elenco_testi(self.qs, "recent"):  # 0.23.12 (N3): solo testi, mai altro
            if os.path.exists(p):
                a = self.m_recent.addAction(os.path.basename(p))
                a.setToolTip(p)
                a.triggered.connect(lambda _=False, p=p: self.file_open(p))
        self.m_recent.setEnabled(bool(self.m_recent.actions()))

    def file_import(self, turn=False):
        """turn=True (0.19.3, «Importa ruotato di 90°»): i disegni entrano girati di un quarto di giro."""
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Importa ruotato di 90°") if turn else tr("Importa"),
                                                self.qs.value("import_dir", os.path.expanduser("~")), IMPORT_FILTER)
        if paths:
            self.qs.setValue("import_dir", os.path.dirname(paths[0]))
            self.import_files(paths, turn=bool(turn))

    def import_gerber(self, paths, opts=None):
        """File Gerber/Excellon di una basetta (0.18.3): insieme, perché restino a registro. Ritorna le forme pronte
        (non ancora aggiunte), [] se non c'è niente da importare, None se la finestra viene annullata.
        opts = None: chiede con la finestra (senza finestre, o da Claude, valgono le scelte automatiche)."""
        from ..core import gerber

        files, errors = io_formats.load_gerber(paths)
        if not files:
            QMessageBox.warning(self, tr("Importa"), tr("Non riesco a importare {0}:\n{1}", ", ".join(n for n, _ in errors),
                                                        "\n".join(e for _, e in errors)))
            return []
        asked = False
        if opts is None and not os.environ.get("FLC_NO_DIALOGS"):
            from .dialogs_gerber import ask

            opts = ask(self, files, errors)
            if opts is None:
                return None
            asked = True
        self._gerber_bottom, self._gerber_asked = None, asked
        try:
            board = gerber.build(files, opts)
            shapes = io_formats.gerber_shapes(board, self.editor.doc)
            if board.two_sided:  # il lato sotto va su un altro piano di lavoro: lo aggiunge import_files, a registro
                self._gerber_bottom = io_formats.gerber_shapes(board, self.editor.doc, "bottom")
        except (gerber.GerberError, ValueError) as exc:
            QMessageBox.warning(self, tr("Importa"), tr("Non riesco a importare {0}:\n{1}",
                                                        ", ".join(os.path.basename(p) for p in paths), exc))
            return []
        self.gerber_last = board  # per chi importa senza finestra (Claude, prove): misure, avvisi, scelte applicate
        self.gerber_errors = errors
        if errors and not asked:
            QMessageBox.warning(self, tr("Importa"), "\n".join(tr("{0}: non importato ({1})", n, e) for n, e in errors))
        w, h = board.size
        note = tr("Circuito stampato importato: {0:.1f} × {1:.1f} mm", w, h)
        if board.mirrored:
            note += " · " + tr("specchiato")
        if board.two_sided:
            note += " · " + tr("due facce, una per piano di lavoro")
        if w > self.profile.bed_x or h > self.profile.bed_y:
            note += " · " + tr("più grande del piano di lavoro")
        self._import_note = note
        return shapes

    def _gerber_second_side(self, bottom, rename_top, select):
        """Basetta a due facce: il lato sotto (già specchiato e già nella stessa posizione del lato sopra) va su un
        piano di lavoro nuovo; si resta sul piano del lato sopra, che è il primo da incidere."""
        ed = self.editor
        top_i = ed.doc.current
        if rename_top:
            ed.rename_plate(top_i, tr("Lato sopra"))
        i = ed.add_plate()
        ed.rename_plate(i, tr("Lato sotto (specchiato)"))
        ed.add(bottom, tr("Importa"))
        ed.set_plate(top_i)
        ed.selection = [s for s in select if s in ed.doc.shapes]
        ed.selection_changed.emit()
        self.gerber_plates = (ed.doc.plate_name(top_i), ed.doc.plate_name(i))
        if self._gerber_asked and not os.environ.get("FLC_NO_DIALOGS"):
            from .dialogs_gerber import two_sided_text

            QMessageBox.information(self, tr("Circuito stampato a due facce"), two_sided_text(*self.gerber_plates))

    def import_turn(self):
        """Quarti di giro (antiorari) di «Importa ruotato di 90°»: lo stesso verso del piano mostrato, così un disegno
        fatto «in verticale» per la macchina entra dritto su un piano ruotato; con il piano non ruotato è un quarto
        di giro a sinistra."""
        return self.profile.rot() or 1

    def import_files(self, paths, at=None, gerber_opts=None, turn=False):
        doc = self.editor.doc
        was_empty = not doc.all_shapes()  # 0.20.0: il progetto prende il nome del primo file
        # 0.22.0 (Evoluzione2): un progetto .flcut aperto e poi svuotato del tutto, in cui si importa un altro file, è
        # un progetto nuovo: prende il nome del file importato e non è più legato al vecchio file (Salva chiede dove,
        # così non si sovrascrive per sbaglio il progetto di prima)
        # 0.22.1 (Evoluzione2): lo stesso per un progetto aperto dalla Galleria (ha il titolo della scheda, non un file):
        # un progetto svuotato del tutto non tiene il nome di quello che non c'è più
        emptied = was_empty and (bool(doc.path) or doc.name not in ("", tr("Senza titolo"), "Senza titolo", "Progetto"))
        added = []
        first_name = None
        self._import_note = ""
        self._gerber_bottom = None
        self.gerber_plates = None
        pcb = [p for p in paths if io_formats.is_gerber(p)]
        if pcb:  # i file di un circuito stampato si leggono insieme e non si ridimensionano mai
            shapes = self.import_gerber(pcb, gerber_opts)
            if shapes is None:
                return
            added += shapes
            paths = [p for p in paths if p not in pcb]
        for p in paths:
            ext = os.path.splitext(p)[1].lower()
            if ext in (".flcut", ".fbrn"):
                if not doc.all_shapes():  # progetto vuoto (tutti i piani): si apre come progetto, come sempre
                    self.file_open(p)
                    return
                self._import_project(p, at)  # 0.23.12 (Francesco): dentro il progetto aperto
                continue
            if ext in (".lbrn2", ".lbrn"):
                if not doc.all_shapes():  # progetto vuoto (tutti i piani): si apre come progetto
                    self.file_open(p)
                    return
                from ..core import lbrn

                try:
                    shapes = lbrn.import_shapes(p, doc)
                except Exception as exc:  # noqa: BLE001
                    QMessageBox.warning(self, tr("Importa"), tr("Non riesco a importare {0}:\n{1}", os.path.basename(p), exc))
                    continue
                set_origin(shapes, os.path.basename(p))
                doc.from_frame(shapes)  # 0.19.3: posizioni della macchina → piano come si vede
                self.editor.add(shapes, tr("Importa progetto .lbrn2"))  # posizioni originali, come nel progetto
                continue
            if ext in (".gcode", ".nc", ".gc", ".ngc"):
                self.run_gcode_file(p)
                return
            try:
                io_formats.LAST_NOTE = ""
                shapes = io_formats.import_file(p, doc, max_size=(self.profile.bed_x * 0.8, self.profile.bed_y * 0.8),
                                                photo_mm=io_formats.PHOTO_MM)
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, tr("Importa"), tr("Non riesco a importare {0}:\n{1}", os.path.basename(p), exc))
                continue
            if io_formats.LAST_NOTE:  # 0.19.6: per esempio i valori vuoti di un DXF scritto male
                self._import_note = io_formats.LAST_NOTE
            set_origin(shapes, os.path.basename(p))  # 0.20.0: da quale file viene ogni forma
            first_name = first_name or os.path.splitext(os.path.basename(p))[0]
            if os.path.basename(p) not in doc.import_order:  # 0.20.1
                doc.import_order.append(os.path.basename(p))
            added += shapes
        if not added:
            return
        if turn:  # 0.19.3: girati tutti insieme attorno all'origine, poi centrati come sempre
            from PySide6.QtGui import QTransform as _QT

            ops.transform_all(added, _QT().rotate(90.0 * self.import_turn()))
            if self._gerber_bottom:
                ops.transform_all(self._gerber_bottom, _QT().rotate(90.0 * self.import_turn()))
        b = ops.union_bounds(added)
        target = at if at is not None else QPointF(self.profile.bed_x / 2, self.profile.bed_y / 2)
        from PySide6.QtGui import QTransform

        shift = QTransform.fromTranslate(target.x() - b.center().x(), target.y() - b.center().y())
        ops.transform_all(added, shift)
        bottom, self._gerber_bottom = self._gerber_bottom, None
        if bottom:
            ops.transform_all(bottom, shift)  # lo stesso spostamento del lato sopra: le due facce restano a registro
        fresh_plate = not doc.shapes and not doc.plate.name
        self.editor.add(added, tr("Importa"))
        if bottom:
            self._gerber_second_side(bottom, fresh_plate, added)
        for s in added:
            for leaf, _ in s.leaves():
                if isinstance(leaf, ImageShape):
                    doc.layer(leaf.layer).mode = "image"
        if was_empty and first_name and added and (emptied or doc.name in ("", tr("Senza titolo"), "Senza titolo",
                                                                           "Progetto")):
            if emptied:
                doc.path = None
            doc.name = first_name  # 0.20.0: «Pippo.svg» in un progetto nuovo → progetto «Pippo» (titolo, Salva, Esporta)
            doc.name_auto = True  # 0.20.1: finché non si salva, il nome segue i file che restano
            self._update_title()
        self._update_origin()
        self.statusBar().showMessage(self._import_note or tr("Importati {0} oggetti", len(added)),
                                     10000 if self._import_note else 4000)

    def _import_project(self, path, at=None):
        """0.23.12 (Francesco, 4/12): un progetto .flcut dentro quello aperto, con i suoi livelli e parametri. Un'azione
        sola (Ctrl+Z la toglie). -> il piano dell'importazione, o None se il file non si legge."""
        nome = os.path.basename(path)
        try:
            src = Document.load(path, keep_variables=True)
        except Exception as exc:  # noqa: BLE001
            _diag.ignored("importazione di un progetto")
            QMessageBox.warning(self, tr("Importa"), tr("Non riesco a importare {0}:\n{1}", nome,
                                                        tr("il file non è un progetto di FreeLaserCut o è rovinato")
                                                        if isinstance(exc, (zipfile.BadZipFile, KeyError, ValueError))
                                                        else exc))
            return None
        if not src.shapes:
            self.statusBar().showMessage(tr("Il progetto «{0}» non ha oggetti sul piano di lavoro aperto: niente da "
                                            "importare.", os.path.splitext(nome)[0]), 8000)
            return {"shapes": []}
        set_origin(src.shapes, nome)
        doc = self.editor.doc
        plan = self.editor.import_project(src, at=at, bed=(self.profile.bed_x, self.profile.bed_y),
                                          label=tr("Importa progetto"))
        if nome not in doc.import_order:
            doc.import_order.append(nome)
        self._update_origin()

        def liv(i):
            return f"C{int(i):02d}"

        msg = tr("Importato il progetto «{0}»: {1} oggetti, con i loro livelli. Ctrl+Z lo toglie.",
                 os.path.splitext(nome)[0], len(plan["shapes"]))
        if plan["moved"]:
            msg += " " + tr("Livelli già usati qui con altre impostazioni: le forme importate sono passate su livelli "
                            "liberi ({0}).", ", ".join(f"{liv(a)} → {liv(b)}" for a, b in plan["moved"]))
        if plan["kept"]:
            msg += " " + tr("Nessun livello libero per {0}: lì le forme importate usano le impostazioni di questo "
                            "progetto.", ", ".join(liv(i) for i in plan["kept"]))
        if plan["plates"] > 1:
            msg += " " + tr("Il progetto ha {0} piani di lavoro: importato «{1}».", plan["plates"], plan["plate_name"])
        self._import_project_msg = msg  # per le prove
        self.statusBar().showMessage(msg, 15000)
        return plan

    def file_export(self):
        shapes = self.editor.selection or self.editor.doc.shapes
        if not shapes:
            return
        name = self.project_stem() or "disegno"  # 0.20.0: il nome del progetto, non sempre «disegno»
        path, _ = QFileDialog.getSaveFileName(self, tr("Esporta SVG"), os.path.join(
            self.qs.value("last_dir", os.path.expanduser("~")), name + ".svg"), tr("SVG (*.svg)"))
        if path:
            io_formats.export_svg(shapes, self.editor.doc, path)
            self.statusBar().showMessage(tr("Esportato: {0}", path), 4000)

    def file_export_dxf(self, *_, path=None):
        """0.23.5: File → Esporta DXF (le forme selezionate, o tutte). Le foto nel DXF non ci vanno: si avvisa."""
        shapes = self.editor.selection or self.editor.doc.shapes
        if not shapes:
            return
        if all(isinstance(leaf, ImageShape) for s in shapes for leaf, _tf in s.leaves()):
            QMessageBox.information(self, tr("Esporta DXF"), tr(
                "Il DXF contiene solo linee e forme, non le foto. Per salvare le foto usa «Esporta SVG»."))
            return
        if path is None:
            name = self.project_stem() or "disegno"
            path, _ = QFileDialog.getSaveFileName(self, tr("Esporta DXF"), os.path.join(
                self.qs.value("last_dir", os.path.expanduser("~")), name + ".dxf"), tr("DXF (*.dxf)"))
        if not path:
            return
        if not path.lower().endswith(".dxf"):
            path += ".dxf"
        try:
            _n, photos = io_formats.export_dxf(shapes, self.editor.doc, path)
        except Exception as ex:  # noqa: BLE001  disco pieno, cartella protetta…
            QMessageBox.warning(self, tr("Esporta DXF"), tr("Non riesco a salvare il file:\n{0}", ex))
            return
        if photos:
            self.statusBar().showMessage(tr("Esportato: {0} · le foto non vanno nel DXF ({1} saltate)", path, photos), 8000)
        else:
            self.statusBar().showMessage(tr("Esportato: {0}", path), 4000)

    def autosave(self):
        if not self.editor.dirty or not self.editor.doc.all_shapes():
            return
        try:
            d = self.editor.doc
            path0, name0 = d.path, d.name
            d.save(self._autosave_path())
            d.path, d.name = path0, name0
            if not self._window_token:  # il segno «da recuperare» è della finestra principale
                self.qs.setValue("autosave_pending", True)
        except Exception:  # noqa: BLE001
            _diag.ignored("salvataggio automatico")

    def _autosave_path(self):
        """0.22.9: ogni finestra ha il suo salvataggio automatico (prima era uno solo: due finestre se lo
        sovrascrivevano)."""
        from .. import single

        return single.autosave_path(config_dir(), getattr(self, "_window_token", ""))

    # ---------------------------------------------------------------- 0.22.9: un'altra finestra
    def new_window(self, paths=(), recover=False):
        """Apre un altro FreeLaserCut accanto a questo (processo a parte). -> True se è partito."""
        from .. import single

        try:
            single.open_window(list(paths), recover)
        except OSError as ex:
            QMessageBox.warning(self, tr("Apri un'altra finestra"), tr("Non riesco ad aprire un'altra finestra:\n{0}", ex))
            return False
        self.statusBar().showMessage(tr("Si sta aprendo un'altra finestra di FreeLaserCut: il laser resta collegato a "
                                        "una finestra alla volta"), 8000)
        return True

    def open_in_new_window(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Apri in un'altra finestra"),
                                              self.qs.value("last_dir", os.path.expanduser("~")),
                                              OPEN_FILTER + ";;" + tr("Tutti i file (*)"))
        if path:
            self.qs.setValue("last_dir", os.path.dirname(path))
            self.new_window([path])

    def _offer_window_recovery(self):
        """Progetti di altre finestre chiuse male (salvataggi automatici rimasti): si riaprono, ognuno nella sua
        finestra, oppure si buttano."""
        from .. import single

        files = single.orphans(config_dir())
        if not files:
            return
        r = QMessageBox.question(self, tr("Ripristino"), tr(
            "Ci sono {0} progetti di altre finestre di FreeLaserCut che non erano state chiuse correttamente.\n"
            "Vuoi riaprirli, ognuno nella sua finestra?", len(files)) if len(files) != 1 else tr(
            "C'è il progetto di un'altra finestra di FreeLaserCut che non era stata chiusa correttamente.\n"
            "Vuoi riaprirlo in un'altra finestra?"))
        for f in files:
            if r == QMessageBox.Yes:
                self.new_window([f], recover=True)  # la finestra nuova lo carica e poi toglie il file
            else:
                try:
                    os.remove(f)
                except OSError:
                    pass

    def open_recovered(self, path):
        """Finestra aperta per un progetto recuperato: lo carica senza nome di file e toglie il salvataggio rimasto."""
        try:
            doc = Document.load(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, tr("Ripristino"), tr("Impossibile aprire il file:\n{0}", exc))
            return False
        doc.path = None
        doc.name = tr("Progetto recuperato")
        self.editor.set_document(doc)
        self.editor.dirty = True
        self._update_title()
        try:
            os.remove(path)
        except OSError:
            pass
        return True

    def _offer_recovery(self):
        if getattr(self, "_window_token", ""):
            return  # una finestra in più non recupera: lo fa la finestra principale
        QTimer.singleShot(0, self._offer_window_recovery)
        p = os.path.join(config_dir(), "autosave.flcut")
        if self.qs.value("autosave_pending", False) in (True, "true") and os.path.exists(p):
            r = QMessageBox.question(self, tr("Ripristino"), tr("FreeLaserCut non è stato chiuso correttamente l'ultima volta.\n"
                                     "Vuoi recuperare il progetto salvato in automatico?"))
            self.qs.setValue("autosave_pending", False)
            if r == QMessageBox.Yes:
                try:
                    doc = Document.load(p)
                except Exception:  # noqa: BLE001
                    # 0.23.12 (riesame, N7): salvataggio automatico rovinato. Prima compariva un errore tecnico;
                    # ora una frase chiara, e il file viene messo da parte (il prossimo salvataggio lo coprirebbe)
                    _diag.ignored("recupero del salvataggio automatico")
                    tenuto = ""
                    try:
                        import shutil

                        tenuto = os.path.join(config_dir(), time.strftime("autosave-rovinato-%Y%m%d-%H%M%S.flcut"))
                        shutil.copyfile(p, tenuto)
                    except OSError:
                        tenuto = ""
                    msg = tr("Il progetto salvato in automatico è rovinato e non si può recuperare.")
                    if tenuto:
                        msg += "\n\n" + tr("Il file è stato messo da parte, se vuoi mandarlo all'assistenza:\n{0}", tenuto)
                    QMessageBox.warning(self, tr("Ripristino"), msg)
                    return
                doc.path = None
                doc.name = tr("Progetto recuperato")
                self.editor.set_document(doc)
                self.editor.dirty = True
                self._update_title()

    # ================================================================ dialoghi di modifica
    def cut_outline_dialog(self):
        """0.20.6: chiede lo scostamento del «Contorno da tagliare» (si ricorda l'ultimo) e lo crea."""
        last = float(self.qs.value("cut_outline_offset", 0.0) or 0.0)
        if os.environ.get("FLC_NO_DIALOGS"):
            d, ok = last, True
        else:
            d, ok = QInputDialog.getDouble(
                self, tr("Contorno da tagliare"),
                tr("Scostamento dal bordo della foto (mm):\n0 = proprio sul bordo; per esempio 0,1 per un filo di "
                   "margine fuori, un valore negativo per tagliare un po' dentro"), last, -20.0, 20.0, 2)
        if not ok:
            return []
        self.qs.setValue("cut_outline_offset", d)
        return self.editor.cut_outline(d)

    def offset_dialog(self):
        if not self.editor.selection:
            return
        dlg = OffsetDialog(self, self.editor, self.canvas)  # 0.20.5: con l'anteprima sul piano
        self._offset_dlg = dlg  # per le prove
        if dlg.exec() == QDialog.Accepted:
            d, direction, corner, keep, outer = dlg.values()
            self.editor.offset(d, direction, corner, keep, outer)
        return dlg

    def grid_array_dialog(self):
        if not self.editor.selection:
            return
        b = self.editor.selection_bounds()
        dlg = GridArrayDialog((b.width(), b.height()), self)
        if dlg.exec() == QDialog.Accepted:
            cols, rows, dx, dy, mode, shift, mirror, group = dlg.values()
            self.editor.grid_array(cols, rows, dx, dy, mode, shift, mirror, group)

    def circ_array_dialog(self):
        if not self.editor.selection:
            return
        b = self.editor.selection_bounds()
        dlg = CircularArrayDialog((b.center().x(), b.top() - 30), self)
        if dlg.exec() == QDialog.Accepted:
            count, center, start, end, rot, group = dlg.values()
            self.editor.circular_array(count, center, start, end, rot, group)

    def common_lines_cmd(self, *_):
        """Le linee di taglio sovrapposte fra pezzi a contatto (es. serie a griglia con distanza 0) diventano una."""
        from ..core import geom, nesting
        from ..core.document import ImageShape, PathShape, TextShape

        doc = self.editor.doc
        line_layers = {cs.index for cs in doc.used_layers() if cs.mode == "line"}
        sel = [s for s in self.editor.editable() if not isinstance(s, (TextShape, ImageShape)) and s.layer in line_layers]
        if len(sel) < 2:
            QMessageBox.information(self, tr("Linee di taglio comuni"), tr("Seleziona almeno due forme a contatto su un "
                                    "livello in modalità Linea (per esempio una serie a griglia con distanza 0)."))
            return 0.0
        total = {"saved": 0.0}
        new_shapes = []

        def do():
            for layer in sorted({s.layer for s in sel}):
                cut = [s for s in sel if s.layer == layer]
                merged, saved = nesting.merge_common_lines([p for s in cut for p in geom.flatten(s.path(), 0.01)])
                if saved <= 0.01:
                    continue
                total["saved"] += saved
                doc.remove(cut)
                ps = PathShape(geom.polys_to_path(merged), layer=layer)
                doc.add(ps)
                new_shapes.append(ps)
            self.editor.selection = list(new_shapes)
        self.editor.run(tr("Unisci le linee di taglio comuni"), do)
        self.editor.selection_changed.emit()
        if total["saved"] > 0.01:
            self.statusBar().showMessage(tr("Linee comuni unite: {0:.0f} mm di taglio in meno", total["saved"]), 8000)
        else:
            self.statusBar().showMessage(tr("Nessun lato in comune fra le forme selezionate"), 6000)
        return total["saved"]

    def nest_dialog(self, *_, mode=None):
        """Disponi → Ottimizza lo spazio. 0.18.16: prima la scelta fra nesting automatico e manuale (area disegnata
        sul piano, vedi nest_manual). mode: "auto" | "manual" per saltare la domanda (prove, comandi)."""
        from . import nest_manual
        from .dialogs_nest import NestDialog

        if getattr(self, "_nest_panel", None) is not None:  # sto già disegnando un'area
            self._nest_panel.raise_()
            return self._nest_panel
        mode = mode or nest_manual.choose_mode(self)
        if mode is None:
            return None
        if mode == "auto":
            dlg = NestDialog(self)
            dlg.exec()
            return dlg
        return self.nest_manual_start()

    def nest_manual_start(self, parts=None):
        """Nesting manuale: si disegna l'area sul piano e, nella stessa finestra, si dispongono i pezzi."""
        from . import nest_manual

        # 0.18.17: solo i pezzi selezionati prima di scegliere il comando; senza selezione non parte
        alive = set(self.editor.doc.shapes)
        parts = nest_manual.selected_parts(self.editor) if parts is None else [s for s in parts if s in alive]
        if not parts:
            nest_manual.need_selection(self)
            return None
        panel = nest_manual.NestAreaPanel(self, parts)
        self._nest_panel = panel
        panel.done.connect(self._nest_manual_done)
        self.statusBar().showMessage(tr("Nesting manuale: clicca sul piano lungo il bordo del materiale per disegnare "
                                        "l'area"), 10000)
        return panel.start()

    def _nest_manual_done(self, *_):
        """0.19.0: area e «Disponi» stanno nella stessa finestra (nest_manual.NestAreaPanel); qui arriva solo la
        fine del comando."""
        self._nest_panel = None

    def along_path_dialog(self):
        n, ok = QInputDialog.getInt(self, tr("Copia lungo un tracciato"), tr("Numero di copie:"), 10, 1, 1000)
        if ok:
            self.editor.copy_along_path(n, True)

    def _free_layers(self, n):
        """n livelli colorati liberi (nessuna forma sopra), dal più basso."""
        used = self.editor.doc.used_layer_indices()  # di tutti i piani: i livelli sono in comune
        free = [i for i in range(1, 30) if i not in used]
        return free[:n]

    def _unmirror_photo(self, img):
        """Foto con uno specchio nella trasformazione (es. da un progetto .lbrn2 aperto con una versione precedente):
        sposta lo specchio nei pixel, così «Prepara foto» la mostra come appare sul piano. Sul piano non cambia nulla."""
        import uuid

        from ..core.document import bake_mirror

        doc = self.editor.doc
        if img.source_id or img.tf.determinant() >= 0 or doc.images.get(img.image_id) is None:
            return
        pix, tf = bake_mirror(doc.images[img.image_id], img.w, img.h, img.tf)
        nid = uuid.uuid4().hex[:12]

        def do():
            from ..core import photo_clip

            doc.images[nid] = pix
            old = QTransform(img.tf)
            img.image_id = nid
            img.set_transform(tf)
            img.clip = photo_clip.map_local(img.clip, old, img.tf)  # 0.20.3: la sagoma resta dov'è sul piano
            img.invalidate()

        self.editor.run(tr("Raddrizza la foto"), do)

    def _clip_group_photo(self, sel):
        """0.20.3: un gruppo «foto ritagliata» selezionato da solo -> (gruppo, foto), con la trasformazione del gruppo
        passata ai figli (sul piano non cambia nulla): così la foto si prepara come se fosse da sola. Altrimenti None."""
        from ..core.ops import is_clip_group

        if len(sel) != 1 or not is_clip_group(sel[0]):
            return None
        g = sel[0]
        imgs = [c for c in g.children if isinstance(c, ImageShape)]
        if len(imgs) != 1:
            return None
        if not g.tf.isIdentity():
            def do():
                for c in g.children:
                    c.set_transform(c.tf * g.tf)
                g.set_transform(QTransform())
            self.editor.run(tr("Raddrizza la foto"), do)
        return g, imgs[0]

    def _photo_form_clip(self, img, mask):
        """0.20.9 (Evoluzione2, 19/11): Prepara foto con una forma (cuore, stella, ovale…) fa come «Ritaglia la foto con
        la forma» della pagina principale: la sagoma della forma ritaglia la foto, così misure, nesting e aggancio
        seguono il cuore e non il rettangolo, e col tasto destro c'è «Contorno da tagliare». Prima la forma
        imbiancava solo i pixel fuori e sul piano restava il rettangolo. Dentro l'azione di Prepara foto (un solo
        Annulla). -> il gruppo del ritaglio, o None se la forma non c'è."""
        from ..core import photo as photomod, photo_clip
        from ..core.document import PathShape
        from .editor import TOOL_LAYER

        local = photomod.outline_local(mask, img.w, img.h)
        if local is None:
            return None
        lay = self.editor.current_layer
        if not (0 <= lay < TOOL_LAYER) or self.editor.doc.layer(lay).mode == "image":
            lay = 1  # il livello che il Contorno da tagliare userà, se quello attivo è di foto
        ps = PathShape(img.tf.map(local), layer=lay)
        pieces = photo_clip.pieces_from([(ps, ps.tf)], img.tf)
        if not pieces:
            return None
        doc = self.editor.doc
        idx = doc.shapes.index(img) if img in doc.shapes else len(doc.shapes) - 1
        doc.shapes.insert(idx + 1, ps)
        doc.layer(lay)
        from ..core import ops

        ps.role = ops.CLIP_OUTLINE + str(lay) + ops.FORM_OUTLINE
        return self.editor.clip_into_group([img, ps], img, [(ps, ps.tf)], pieces)

    def _photo_form_update(self, g, img, mask):
        """0.20.9: foto già ritagliata con la forma di Prepara foto, riaperta: la sagoma segue la forma nuova; con
        «nessuna» il ritaglio si toglie e la foto torna sola. Una sagoma disegnata dalla persona non si tocca.
        -> il gruppo (o la foto, se il gruppo si è sciolto)."""
        from ..core import ops, photo as photomod, photo_clip

        auto = [c for c in g.children if ops.is_form_outline(c)]
        if len(auto) != 1:
            return None
        leaf = auto[0]
        local = photomod.outline_local(mask, img.w, img.h)
        doc = self.editor.doc
        if local is not None:
            leaf.set_transform(QTransform())
            leaf.set_path(img.tf.map(local))
            img.clip = photo_clip.pieces_from([(leaf, leaf.tf)], img.tf)
            img.invalidate()
            g.invalidate()
            return g
        img.clip = None
        img.invalidate()
        rest = [c for c in g.children if c is not leaf]
        for c in rest:
            c.set_transform(c.tf * g.tf)
        idx = doc.shapes.index(g)
        doc.shapes[idx:idx + 1] = rest
        self.editor.selection = [img] if img in rest else rest
        return img if img in rest else None

    def photo_dialog(self):
        """«Prepara foto»: elaborazione della foto, oppure conversione in linee e riempimenti, oppure prova foto."""
        import math
        import uuid

        from ..core import photo as photomod
        from ..core.document import DITHER_LABELS, PathShape
        from .dialogs_photo import PhotoDialog

        sel = self.editor.selection
        grp = self._clip_group_photo(sel)  # 0.20.3: anche la foto ritagliata con una forma (dentro il suo gruppo)
        if grp is not None:
            sel = [grp[1]]
        if len(sel) != 1 or not isinstance(sel[0], ImageShape):
            self.statusBar().showMessage(tr("Seleziona una foto (immagine) da preparare"), 4000)
            return
        img, doc = sel[0], self.editor.doc
        self._unmirror_photo(img)
        src_id = img.source_id or img.image_id
        original = doc.images.get(src_id)
        if original is None:
            return
        t = img.tf
        sx = math.hypot(t.m11(), t.m12()) or 1.0
        sy = math.hypot(t.m21(), t.m22()) or 1.0
        cs = doc.layer(img.layer)
        dlg = PhotoDialog(img, original, cs, (img.w * sx, img.h * sy), self)
        if dlg.exec() != QDialog.Accepted:
            return
        st, adj, lay, mode = dlg.settings(), dlg.adjust(), dlg.layer_values(), dlg.mode()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            proc = original if st.is_identity() else photomod.process(original, st)
            w_mm, h_mm = dlg.target_size(proc)
            center = t.map(QPointF(img.w / 2, img.h / 2))
            # orientamento della foto sul piano senza la scala (per mettere i nuovi oggetti al suo posto)
            rot = QTransform(t.m11() / sx, t.m12() / sx, t.m21() / sy, t.m22() / sy, 0, 0)

            def place(w, h, cx=center.x(), cy=center.y()):
                return QTransform.fromTranslate(-w / 2, -h / 2) * rot * QTransform.fromTranslate(cx, cy)

            if mode == "image":
                new_id = src_id if st.is_identity() else uuid.uuid4().hex[:12]
                doc.images[new_id] = proc if new_id != src_id else original

                def do():
                    from ..core import photo_clip

                    old_tf = QTransform(img.tf)
                    img.image_id = new_id
                    img.source_id = None if new_id == src_id else src_id
                    img.photo = None if st.is_identity() else st.to_dict()
                    img.brightness, img.contrast, img.gamma = adj["brightness"], adj["contrast"], adj["gamma"]
                    img.w, img.h = w_mm / sx, h_mm / sy
                    img.invalidate()
                    c2 = img.tf.map(QPointF(img.w / 2, img.h / 2))
                    img.set_transform(img.tf * QTransform.fromTranslate(center.x() - c2.x(), center.y() - c2.y()))
                    # 0.20.3: misure nuove, la sagoma del ritaglio resta dov'è sul piano (con la sua forma)
                    img.clip = photo_clip.map_local(img.clip, old_tf, img.tf)
                    c = doc.layer(img.layer)
                    c.mode = "image"
                    c.dither, c.dpi, c.negative = lay["dither"], lay["dpi"], lay["negative"]
                    for f_ in ("halftone_cell", "halftone_angle", "halftone_size"):  # 0.19.0: retino scelto nella finestra
                        setattr(c, f_, lay.get(f_, getattr(c, f_)))
                    c.burn_curve = lay.get("burn_curve", c.burn_curve)
                    if "power_max" in lay:  # potenza consigliata per il materiale imparato
                        c.power_min, c.power_max = lay["power_min"], lay["power_max"]
                    if grp is None and not img.clip:
                        return self._photo_form_clip(img, st.mask)
                    if grp is not None:
                        return self._photo_form_update(grp[0], img, st.mask)
                    return None
                made = self.editor.run(tr("Prepara foto"), do)
                self.editor.select([made if made is not None else grp[0] if grp is not None else img])
                self.statusBar().showMessage(tr("Foto preparata: {0:.1f} × {1:.1f} mm, {2}", w_mm, h_mm,
                                                DITHER_LABELS[lay["dither"]]), 6000)
            elif mode == "vector":
                p = dlg.vector_params()
                r = photomod.to_vectors(proc, w_mm, h_mm, tones=p["tones"], detail=p["detail"], smooth=p["smooth"],
                                        outlines=p["outlines"], edges=p["edges"], min_size_mm=p["min_size_mm"], **adj)
                parts = [("fill", path, dark) for path, dark in r["fills"]]
                if r["outline"] is not None:
                    parts.append(("outline", r["outline"], 1.0))
                if r["edges"] is not None:
                    parts.append(("edges", r["edges"], 1.0))
                if not parts:
                    self.statusBar().showMessage(tr("Nessuna forma trovata: prova a cambiare dettaglio o contrasto"), 5000)
                    return
                free = self._free_layers(len(parts))
                if len(free) < len(parts):
                    QMessageBox.warning(self, tr("Prepara foto"), tr("Servono {0} livelli liberi: liberane qualcuno e riprova.",
                                                                     len(parts)))
                    return
                tf = place(w_mm, h_mm)
                n_fill = len(r["fills"])
                shapes = []
                self.editor.begin(tr("Foto in linee e riempimenti"))
                for k, ((kind, path, dark), li) in enumerate(zip(parts, free)):
                    c = doc.layer(li)
                    if kind == "fill":
                        c.mode = "fill"
                        c.speed = cs.speed
                        c.power_max = round(max(cs.power_max, 1.0) * (0.4 + 0.6 * (k + 1) / max(n_fill, 1)), 1)
                        c.name = tr("Foto tono {0}", k + 1)
                    else:
                        c.mode = "line"
                        c.name = tr("Foto contorno") if kind == "outline" else tr("Foto dettagli")
                    ps = PathShape(path, li)
                    ps.set_transform(tf)
                    shapes.append(ps)
                if p["keep"] or grp is not None:  # 0.20.3: la foto ritagliata resta nel suo gruppo
                    self.editor.add(shapes, tr("Foto in linee e riempimenti"))
                else:
                    self.editor.replace([img], shapes, tr("Foto in linee e riempimenti"))
                self.editor.commit()
                self.statusBar().showMessage(tr("Creati {0} oggetti su {0} livelli: controlla velocità e potenza dei livelli "
                                                "nuovi prima di incidere", len(shapes)), 8000)
            else:  # prova foto: 4 metodi a confronto sulla zona centrale
                methods = [lay["dither"]] + [m for m in ("jarvis", "stucki", "floyd", "grayscale", "halftone")
                                             if m != lay["dither"]]
                methods = methods[:4]
                free = self._free_layers(len(methods))
                if len(free) < len(methods):
                    QMessageBox.warning(self, tr("Prepara foto"), tr("Servono {0} livelli liberi: liberane qualcuno e riprova.",
                                                                     len(methods)))
                    return
                side = min(30.0, w_mm, h_mm)
                ppm = proc.width / max(w_mm, 1e-6)
                half = side * ppm / 2
                cx, cy = proc.width / 2, proc.height / 2
                tile = proc.crop((int(cx - half), int(cy - half), int(cx + half), int(cy + half)))
                tid = uuid.uuid4().hex[:12]
                doc.images[tid] = tile
                b = img.bounds()
                x0, y0 = b.right() + 10.0, b.bottom() - side
                if x0 + 4 * (side + 5) > self.profile.bed_x:  # a destra non ci sta: sotto la foto
                    x0, y0 = b.left(), b.top() - side - 10.0
                tiles = []
                self.editor.begin(tr("Prova foto"))
                for k, (m, li) in enumerate(zip(methods, free)):
                    c = doc.layer(li)
                    for f_ in ("speed", "power_max", "power_min", "passes", "air", "dpi", "negative", "dot_correction",
                               "halftone_cell", "halftone_angle", "halftone_size", "bidirectional", "overscan",
                               "image_start", "burn_curve"):
                        setattr(c, f_, lay.get(f_, getattr(cs, f_)) if f_.startswith("halftone_") else getattr(cs, f_))
                    c.mode, c.dither, c.dpi, c.negative = "image", m, lay["dpi"], lay["negative"]
                    c.burn_curve = lay.get("burn_curve", c.burn_curve)
                    if "power_max" in lay:  # potenza consigliata per il materiale imparato
                        c.power_min, c.power_max = lay["power_min"], lay["power_max"]
                    c.name = DITHER_LABELS[m]
                    s = ImageShape(tid, side, side, layer=li)
                    s.brightness, s.contrast, s.gamma = adj["brightness"], adj["contrast"], adj["gamma"]
                    s.set_transform(QTransform.fromTranslate(x0 + k * (side + 5.0), y0))
                    tiles.append(s)
                self.editor.add(tiles, tr("Prova foto"))
                self.editor.commit()
                self.statusBar().showMessage(tr("Prova foto: da sinistra {0}. Incidila e scegli il metodo migliore.",
                                                ", ".join(DITHER_LABELS[m] for m in methods)), 10000)
        finally:
            QApplication.restoreOverrideCursor()

    def trace_dialog(self):
        sel = self.editor.selection
        if len(sel) != 1 or not isinstance(sel[0], ImageShape):
            self.statusBar().showMessage(tr("Seleziona un'immagine da vettorizzare"), 4000)
            return
        img = sel[0]
        pil = self.editor.doc.images.get(img.image_id)
        if pil is None:
            return
        from .dialogs_trace import TraceDialog
        from ..core.document import PathShape

        cur = self.layers._current_cs()
        dlg = TraceDialog(img, pil, cur.index if cur is not None and cur.mode != "image" else 1, self)
        if dlg.exec() != QDialog.Accepted:
            return
        path, layer, keep = dlg.values()
        if path is None or path.isEmpty():
            self.statusBar().showMessage(tr("Nessun tracciato trovato: prova a cambiare la soglia"), 5000)
            return
        ps = PathShape(path, layer)
        ps.set_transform(img.tf)
        if keep:
            self.editor.add(ps, tr("Vettorizza immagine"))
        else:
            self.editor.replace([img], [ps], "Vettorizza immagine")

    def exact_shape_dialog(self, *_):
        from .dialogs_shapes import ExactShapeDialog

        head = self.canvas.head_pos()
        c = (head.x(), head.y()) if head is not None else (self.profile.bed_x / 2, self.profile.bed_y / 2)
        dlg = ExactShapeDialog(c, self.editor.current_layer, self)
        if dlg.exec() == QDialog.Accepted:
            s = dlg.shape()
            self.editor.add([s], f"Crea {s.describe().lower()}")

    def _fill_layer(self):
        """Livello adatto ai codici (riempimento): quello attuale se va bene, altrimenti uno già in riempimento,
        altrimenti il primo colore libero (che verrà messo in riempimento). -> (indice, da_impostare)"""
        doc, cur = self.editor.doc, self.editor.current_layer
        if cur != 30 and doc.layer(cur).mode in ("fill", "offset_fill"):
            return cur, False
        for cs in doc.used_layers():
            if cs.index != 30 and cs.mode == "fill" and cs.output:
                return cs.index, False
        used = doc.used_layer_indices()  # libero in tutti i piani: le impostazioni dei livelli sono in comune
        for i in range(1, 30):
            if i not in used:
                return i, True
        return cur, False

    def code_dialog(self, *_):
        from ..core.document import CodeShape
        from .dialogs_code import CodeDialog

        sel = self.editor.selection
        shape = sel[0] if len(sel) == 1 and isinstance(sel[0], CodeShape) else None
        dlg = CodeDialog(self, shape)
        if dlg.exec() != QDialog.Accepted:
            return None
        v = dlg.values()
        if shape is not None:
            c = shape.bounds().center()
            self.editor.modify(shape, tr("Modifica codice"), **v)
            return shape
        idx, set_fill = self._fill_layer()
        if set_fill:
            self.editor.run(tr("Livello in riempimento"), lambda: setattr(self.editor.doc.layer(idx), "mode", "fill"))
        s = CodeShape(layer=idx, **v)
        b = s.bounds()
        vp = self.canvas.viewport().rect().center()
        c = self.canvas.to_bed(QPointF(vp))
        if not (0 <= c.x() <= self.profile.bed_x and 0 <= c.y() <= self.profile.bed_y):
            c = QPointF(self.profile.bed_x / 2, self.profile.bed_y / 2)
        s.apply(QTransform.fromTranslate(c.x() - b.center().x(), c.y() - b.center().y()))
        self.editor.add([s], tr("Crea codice"))
        return s

    def sculpt_dialog(self, *_):
        from .dialogs_sculpt import run_sculpt

        return run_sculpt(self)

    def puzzle_dialog(self, *_):
        from .dialogs_puzzle import run_puzzle

        return run_puzzle(self)

    def _air_from_board(self, on):
        """0.23.0 (rapporto 8595): la scheda dice com'è davvero l'aria (campo A: del report): il pulsante Aria (e la
        sua copia nel Banco) la segue, senza mandare comandi."""
        b = getattr(getattr(self, "laser", None), "b_air", None)
        if b is None or b.isChecked() == bool(on):
            return
        self.ctl._air_sync = True
        try:
            b.setChecked(bool(on))
        finally:
            self.ctl._air_sync = False

    def clear_ties(self, *_):
        """0.23.0: Disponi → Togli le quote (della selezione). -> quante tolte."""
        n = self.editor.remove_ties()
        self.editor.message.emit(tr("Tolte {0} quote", n) if n else
                                 tr("Gli oggetti selezionati non hanno quote"))
        return n

    def _toggle_ties(self, on):
        """0.23.0: quote visibili o no (resta nelle preferenze)."""
        self.canvas.show_ties = bool(on)
        self.qs.setValue("show_ties", bool(on))
        self.canvas.viewport().update()

    def text_path_dialog(self, *_):
        from .dialogs_textpath import run_text_path

        return run_text_path(self)

    def _plate_view_switch(self):
        """0.19.6: cambiando piano, quello lasciato ricorda zoom e posizione e quello nuovo riprende i suoi (la prima
        volta resta la vista di adesso)."""
        uid = self.editor.doc.plate.uid
        if uid == self._view_uid:
            return
        if self._view_uid is not None:
            self._plate_views[self._view_uid] = self.canvas.view_state()
        st = self._plate_views.get(uid)
        if st is not None:
            self.canvas.set_view_state(st)
        self._view_uid = uid

    def _laser_here(self, *_):
        p = self.canvas.cursor_bed
        if p is not None:
            self.goto_bed(p.x(), p.y())

    def _arrange(self, kind, axis=None, mode="gap"):
        """Allinea e Distribuisci (0.19.6): con lo strumento Nodi e nodi scelti agiscono sui nodi, altrimenti sulle
        forme come prima."""
        nt = self.canvas.tools.get("nodes")
        if nt is not None and self.canvas.tool is nt and nt.sel:
            nt.arrange_nodes(kind, axis)
            self.canvas.viewport().update()
            return
        if kind == "distribute":
            self.editor.distribute(axis, mode)
        else:
            self.editor.align(kind)

    def simplify_dialog(self, *_):
        """Modifica → Semplifica tracciati (0.19.6). Ritorna la finestra (già chiusa) o None se non c'è niente da fare."""
        from .dialogs_simplify import make_simplify_dialog

        dlg = make_simplify_dialog(self)
        if dlg is not None:
            dlg.exec()
        return dlg

    def close_paths_dialog(self):
        tol, ok = QInputDialog.getDouble(self, tr("Chiudi tracciati"), tr("Chiudi se gli estremi distano al massimo (mm):"), 0.5, 0.01, 50, 2)
        if ok:
            self.editor.close_paths(tol)

    # ================================================================ connessione
    def _ports_before_popup(self):
        """0.23.12: aprendo la tendina l'elenco è quello di adesso (collegati la tendina è spenta)."""
        if not self.ctl.connected:
            self.refresh_ports(keep=True)

    def refresh_ports(self, *_, keep=False):
        """keep (0.23.12): la porta scelta nella tendina resta scelta, se c'è ancora (il simulatore solo finché non
        c'è una porta con un laser, come dalla 0.23.11); senza, come sempre, si riparte dall'ultima porta usata."""
        last = self.qs.value("port", "")
        now = self.port_combo.currentData()
        kept = bool(keep and now and now != MANUAL_PORT)
        if kept:
            last = now
        self.port_combo.clear()
        best = None
        from .. import machines

        from .. import netport

        ports = [(p.device, p.label(), p.likely) for p in machines.describe_ports()]
        ports += [(p, netport.label(p, self.qs), False) for p in netport.saved(self.qs)]  # laser in Wi-Fi già usati
        have = {d for d, _l, _k in ports}
        # 0.20.9 (Gianni, 1D5D): porte scritte a mano, per quelle che il sistema non elenca
        ports += [(d, tr("{0} (scritta a mano)", d), False) for d in self.manual_ports() if d not in have]
        ports += self._k40_ports()
        ports.append((SIM_PORT, tr("Simulatore (senza macchina)"), False))
        # 0.23.11 (rapporto A04F): le porte dove c'è con buona probabilità un laser. Il simulatore usato l'ultima volta
        # non viene più riproposto prima di un laser vero (l'utente premeva Connetti e finiva sul simulatore)
        self._porte_laser = [(dev, label) for dev, label, likely in ports if likely and dev != SIM_PORT]
        if kept and last not in {d for d, _l, _k in ports}:  # la porta scelta non c'è più: ultima usata, come sempre
            last = self.qs.value("port", "")
        if last == SIM_PORT and self._porte_laser:
            last = self._porte_laser[0][0]
        for dev, label, likely in ports:
            self.port_combo.addItem(("★  " if likely else "") + label, dev)
            if dev == last:
                best = self.port_combo.count() - 1
            elif likely and best is None:
                best = self.port_combo.count() - 1
        self.port_combo.addItem(tr("Scrivi la porta a mano…"), MANUAL_PORT)
        if best is not None:
            self.port_combo.setCurrentIndex(best)
        self._port_idx = self.port_combo.currentIndex()

    def manual_ports(self):
        raw = self.qs.value("manual_ports", "") or ""
        if isinstance(raw, (list, tuple)):
            raw = "\n".join(str(x) for x in raw)
        return [x for x in str(raw).split("\n") if x.strip()]

    def _port_activated(self, i):
        if self.port_combo.itemData(i) == MANUAL_PORT:
            if self.add_manual_port() is None:  # annullato: torna la porta di prima
                prev = getattr(self, "_port_idx", 0)
                self.port_combo.setCurrentIndex(prev if 0 <= prev < self.port_combo.count() - 1 else 0)
        else:
            self._port_idx = i

    def add_manual_port(self, port=None):
        """0.20.9: una porta che il sistema non elenca (es. /dev/ttyCH341USB0 con il driver del produttore, o un
        collegamento particolare), scritta a mano. Si ricorda e resta nell'elenco. -> la porta, o None."""
        if port is None:
            from PySide6.QtWidgets import QInputDialog

            hint = "/dev/ttyCH341USB0" if sys.platform.startswith("linux") else "COM8"
            port, ok = QInputDialog.getText(self, tr("Porta del laser"),
                                            tr("Scrivi la porta come la chiama il sistema (per esempio {0}):", hint))
            if not ok:
                return None
        port = str(port or "").strip()
        why = manual_port_problem(port)
        if why:
            self.statusBar().showMessage(why, 8000)
            if not os.environ.get("FLC_NO_DIALOGS"):
                QMessageBox.warning(self, tr("Porta del laser"), why)
            return None
        lst = [p for p in self.manual_ports() if p != port] + [port]
        self.qs.setValue("manual_ports", "\n".join(lst[-8:]))
        self.qs.setValue("port", port)
        self.refresh_ports()
        i = self.port_combo.findData(port)
        if i >= 0:
            self.port_combo.setCurrentIndex(i)
            self._port_idx = i
        self.statusBar().showMessage(tr("Porta {0} aggiunta: premi Connetti", port), 6000)
        return port

    def board_backup_dialog(self, *_):
        from .dialogs_backup import BoardBackupDialog

        dlg = BoardBackupDialog(self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()
        return dlg

    def net_dialog(self, *_):
        """Laser via Wi-Fi: indirizzo della scheda, prova del collegamento, indirizzi ricordati."""
        from .dialogs_net import NetDialog

        dlg = NetDialog(self.qs, self)
        if dlg.exec() and dlg.port:
            self.refresh_ports()
            i = self.port_combo.findData(dlg.port)
            if i >= 0:
                self.port_combo.setCurrentIndex(i)
            return dlg.port
        return None

    def _auto_connect(self):
        """All'avvio si collega da solo alla porta usata l'ultima volta (se c'è ancora)."""
        from .dialogs_wifi import restore_pc_network

        restore_pc_network()  # 0.18.17: chiuso mentre il PC era sulla rete del laser? Prima lo riporto sulla sua rete
        if self.ctl.connected:
            return
        last = self.qs.value("port", "")
        if last and self.port_combo.findData(last) >= 0 and last != SIM_PORT:
            self.port_combo.setCurrentIndex(self.port_combo.findData(last))
            self.statusBar().showMessage(tr("Mi collego al laser su {0}…", last), 4000)
            self.toggle_connection(quiet=True)
            from .. import netport

            if not self.ctl.connected and netport.is_net(last):
                # 0.18.17: il laser non è più a quell'indirizzo (il router gliene ha dato un altro): lo cerco in rete
                from .dialogs_wifi import refind

                refind(self, last)

    def toggle_connection(self, quiet=False):
        if self.ctl.connected:
            if self.ctl.job_active:
                if QMessageBox.question(self, tr("Lavoro in corso"), tr("C'è un lavoro in corso. Fermarlo e disconnettere?")) != QMessageBox.Yes:
                    return
                self.ctl.stop_job()
            self.ctl.disconnect_port()
            return
        port = self.port_combo.currentData()
        if port == MANUAL_PORT:
            port = self.add_manual_port()
        if not port:
            return
        self.btn_connect.setEnabled(False)
        self.btn_connect.setText(tr("Connessione…"))
        QApplication.processEvents()
        self._quiet_connect = quiet
        self.ctl.sim_travel = self.profile.travel()  # 0.21.2: il simulatore ha la corsa del profilo attivo
        try:
            ok = self.ctl.connect_port(port, self.profile.baud)
        finally:
            self.ctl.sim_travel = None
        if ok:
            self.qs.setValue("port", port)
        self.btn_connect.setEnabled(True)

    k40_seen = None  # prove: funzione che dice se la K40 è collegata (al posto di studio.lihuiyu.trova)

    def _k40_ports(self):
        """La voce «K40» nell'elenco delle porte, quando la scheda 1a86:5512 è vista. 0.22.9: per tutti, senza dover
        accendere niente (fino alla 0.22.8 solo con le funzioni in prova sbloccate). La ricerca dura pochi millesimi
        e non fa domande alla scheda; se qualcosa va storto la voce semplicemente non c'è."""
        try:
            if self.k40_seen is not None:
                seen = self.k40_seen()
            else:
                from ..studio import lihuiyu

                seen = lihuiyu.vista_veloce()  # senza PowerShell: l'elenco delle porte si rifà spesso
        except Exception:  # noqa: BLE001
            seen = False
        return [(K40_PORT, tr("K40 (scheda M2 Nano, USB)"), True)] if seen else []

    def k40_enable(self, *_):
        """0.22.9: Laser → Configurazione della macchina → «Collega una K40 (scheda M2 Nano)…». Cerca subito la scheda e dice com'è andata (la K40
        collegata compare comunque da sola nell'elenco delle porte). -> True se la K40 è nell'elenco."""
        self.refresh_ports()
        i = self.port_combo.findData(K40_PORT)
        title = tr("K40 (scheda M2 Nano)")
        if i >= 0:
            if not self.ctl.connected:
                self.port_combo.setCurrentIndex(i)
            QMessageBox.information(self, title, tr(
                "K40 trovata: è nell'elenco delle porte. Premi Connetti, poi Homing.\n\n"
                "La potenza si regola dalla manopola della macchina: il programma accende e spegne il laser. "
                "Le prime volte resta vicino alla macchina, pronto a premere Stop."))
            return True
        QMessageBox.warning(self, title, tr(
            "Non vedo nessuna K40 con la scheda M2 Nano.\n\nControlla che sia accesa e collegata con il cavo USB, e "
            "che nessun altro programma la stia usando. Su Windows serve il driver della scheda: quello del "
            "programma originale della macchina oppure libusb-win32.\n\nQuando è collegata premi «Cerca di nuovo le "
            "porte USB»: la K40 comparirà nell'elenco."))
        return False

    def _k40_profile(self):
        """0.22.6: collegando la K40 il profilo diventa quello della K40 (salvato fra i profili, come gli altri)."""
        if getattr(self.profile, "k40_board", ""):
            return
        p = MachineProfile.k40()
        try:
            if os.path.exists(p.path()):
                saved = MachineProfile.load(p.path())
                if saved.k40_board:
                    p = saved
            path = p.save()
            self.qs.setValue("profile_path", path)
        except (OSError, ValueError, TypeError):
            pass
        self.on_profile(p)
        self.machine.profile = p
        self.statusBar().showMessage(tr("K40 collegata: uso il profilo «{0}» (300 × 200 mm, potenza dalla manopola)",
                                        p.name), 10000)

    def on_connection(self, ok, msg):
        if ok and self.ctl.port == K40_PORT:
            self._k40_profile()
        if not ok:
            self.rotary_z_tested = False  # 0.22.6: dopo uno scollegamento l'interruttore può essere stato spostato
        # 0.17.6: con il simulatore il profilo della macchina vera può cambiare solo in memoria (per provare la
        # configurazione guidata): staccando il simulatore torna quello salvato
        if ok:
            self._on_sim = self.ctl.port == SIM_PORT
        elif getattr(self, "_on_sim", False):
            self._on_sim = False
            p = self._load_active_profile()
            self.on_profile(p)
            self.machine.profile = p
            self._tell_profile_fallback()
        if not ok and self.ctl.job_active is False and not self.ctl.job_di_servizio and self.ctl.job_lines and 0 < self.ctl.job_acked < len(self.ctl.job_lines):
            self._interrupted = (list(self.ctl.job_lines), self.ctl.job_acked)
            self._interrupted_base = self.ctl.progress_base
            self._interrupted_raw = self._run_raw
            if self._interrupted_da is None:
                self._interrupted_da = self.ctl.job_stop_line()
            if self._job_plate is not None:  # la ripresa è del piano che si stava incidendo
                self._interrupted_plate = self._job_plate
        self.btn_connect.setText(tr("Disconnetti") if ok else tr("Connetti"))
        self.btn_connect.setObjectName("danger" if ok else "primary")
        self.btn_connect.setIcon(style.icon("disconnect" if ok else "connect", "#FFFFFF"))
        self.btn_connect.style().unpolish(self.btn_connect)
        self.btn_connect.style().polish(self.btn_connect)
        self.port_combo.setEnabled(not ok)
        self.btn_refresh.setEnabled(not ok)
        self.btn_wifi.setEnabled(not ok)
        if ok and self.ctl.port and self.ctl.port != SIM_PORT:  # 0.20.9: ogni laser ricorda la sua porta
            from .. import lasers

            lasers.remember_port(self.qs, self.profile, self.ctl.port)
        lp = getattr(self, "laser_pick", None)
        if lp is not None:
            lp.update_state()
        self.laser.set_connected(ok)
        self.move.set_connected(ok)
        self.machine.set_connected(ok)
        self.machine.refresh_profile()
        self.console.set_connected(ok)
        self.camera.update_state()
        for k in ("home", "unlock_m", "frame", "verify", "start", "pause", "stop"):
            self.acts[k].setEnabled(ok)
        if not ok:
            self.set_pill("Disconnesso")
            self.canvas.hide_head()
            self.lbl_head.setText("")
            self.lbl_fs.setText("")
            if msg and msg.startswith(("Impossibile", "Connessione persa", "Errore")) and not getattr(self, "_quiet_connect", False):
                QMessageBox.warning(self, tr("Connessione"), msg + tr("\n\nControlla il cavo USB, che la macchina sia accesa "
                                    "e che nessun altro programma usi la porta."))
        else:
            self._quiet_connect = False
            self._scheda_muta = False
            # 0.23.13: «Pronta» solo quando la scheda lo dice; fino al primo stato, «In attesa»
            self.set_pill("Attesa" if getattr(self.ctl, "board_silent", lambda: False)() else "Idle")
            self.statusBar().showMessage(msg, 4000)
            QTimer.singleShot(2500, self._after_connect)
            t0 = time.time()
            QTimer.singleShot(self.SILENT_MS, lambda: self._check_silent(t0))

    def _after_connect(self):
        if not self.ctl.connected:
            return
        if self._avviso_simulatore():
            return
        if self._corner_check():
            return
        if self._interrupted:
            lines, at = self._interrupted
            self.show_banner(tr("Un lavoro si è interrotto alla riga {0} di {1}. Fai l'homing, poi puoi riprenderlo da dove si era fermato.", at, len(lines)), "warn", [(tr("Homing"), self.home_user), (tr("Riprendi"), self.resume_job),
                                                                 (tr("Scarta"), self._drop_interrupted)])
        elif not self.ctl.homed and not self.banner.isVisible() and not (self.ctl.job_active or self.ctl.checking):
            # 0.23.12: mai a lavoro (o verifica) già partito: un pulsante «Homing» sopra un lavoro in corso non serve
            if not self.profile.homing:
                # senza finecorsa lo 0 è dove sta la testa all'accensione: lo ricordo, con l'angolo giusto
                self.show_banner(tr("Questa macchina non ha l'homing: conta le posizioni da dove si trova la testa quando "
                                    "la accendi. Prima di accenderla porta la testa nell'angolo dello 0 ({0}).",
                                    corner_name(self.profile.corner_now())), "info",
                                 [(tr("Configurazione guidata"), self.setup_wizard), (tr("Ok"), self.banner.hide)], hint=True)
            else:
                self.show_banner(tr("Fai l'homing: così testa, piano di lavoro e camera usano le stesse coordinate."), "info",
                                 [(tr("Homing"), self.home_user)], hint=True)

    def set_pill(self, state):
        sim = sul_simulatore(self.ctl)
        if (state, sim) == getattr(self, "_pill_state", None):  # lo stato arriva più volte al secondo: niente da rifare
            return
        self._pill_state = (state, sim)
        color = STATE_COLORS.get(state, "#4E5C7A")
        if sim and state == "Idle":  # 0.23.11: «Pronta» in verde faceva pensare al laser vero
            color = C["warn"]
        text = stato_testo(self.ctl, state)
        self.pill.setText(text)
        self.pill.setStyleSheet(fontscale.css(
            f"background:{color}; border-radius:9px; padding:1px 8px; font-weight:600; font-size:8pt; color:white;"))
        self.pill.ensurePolished()
        # larghezza dal testo, non da sizeHint(): sizeHint() tiene conto della larghezza minima già impostata
        # e a ogni stato la pastiglia (con tutto il pannello Laser) si allargava di qualche pixel
        self.pill.setMinimumWidth(max(64, self.pill.fontMetrics().horizontalAdvance(text) + 24))
        if hasattr(self, "sb_machine"):
            self.sb_machine.setText(("●  " + stato_testo(self.ctl, state, lungo=True)) if state != "Disconnesso"
                                    else tr("○  Laser non connesso"))
            self.sb_machine.setStyleSheet(f"color:{color if state != 'Disconnesso' else C['muted']}; font-weight:600;")

    def on_status(self, st):
        self._fine_contorno()
        state = st.get("state", "")
        self.set_pill(state)
        m = st.get("MPos", [0, 0, 0])
        w = st.get("WPos", [0, 0, 0])
        bx, by = self.profile.to_bed(m[0], m[1])
        self.canvas.set_head(bx, by, state, st.get("power", 0))
        cam = getattr(self, "camera", None)
        if cam is not None and hasattr(cam, "head"):
            cam.head.update_marker((bx, by))  # 0.20.0: il punto sotto il mirino della camera della testa
        ah = getattr(self, "_anchor_head", None)
        if ah is not None and state == "Idle" and abs(ah[0] - bx) + abs(ah[1] - by) > 0.05 and \
                not (self.ctl.job_active or self.ctl.checking) and self.job_preview is not None:
            # partenza dalla testa: il lavoro segue la testa. Sposto anteprima e rombo (niente da ricalcolare:
            # all'avvio il lavoro si rifà comunque dalla posizione vera)
            dx, dy = bx - ah[0], by - ah[1]
            ox, oy = self.job_preview_off or (0.0, 0.0)
            self.job_preview_off = (ox + dx, oy + dy)
            self.canvas.set_preview_offset(self.job_preview_off)
            self._anchor_head = (bx, by)
            self.canvas.set_anchor_marker(bx, by, tr("partenza: sulla testa"))
        self._barra_posizione(bx, by, w[0], w[1])
        pw = st.get("power", 0) / max(self.profile.s_max, 1) * 100
        self._barra_velocita(st.get('feed', 0) or 0, pw)
        if state == "Alarm" and (not self.banner.isVisible() or self._banner_kind == "info") and not self._alarm_dismissed:
            self.show_banner(tr("⚠  La macchina è bloccata (allarme): fai l'homing oppure sblocca."), "alarm",
                             [(tr("Sblocca"), self.ctl.unlock), (tr("Homing"), self.home_user)])
        elif state != "Alarm":
            self._alarm_dismissed = False
            if self._banner_kind == "alarm" and self.banner.isVisible() and state in ("Idle", "Run", "Jog"):
                self.banner.hide()

    def on_lid_paused(self):
        """0.23.10 (Roberto C., Falcon A1, rapporto 7A1E): la macchina ha messo il lavoro in pausa perché il coperchio
        o il cassetto sono stati aperti. Prima si vedeva solo «In pausa» e il pulsante restava «Pausa»."""
        self.show_banner(tr("Coperchio o cassetto aperti: la macchina ha messo in pausa il lavoro e spento il laser. "
                            "Chiudili, poi premi Riprendi (o il pulsante di avvio sulla macchina): il lavoro continua "
                            "dal punto in cui si è fermato."), "warn", [(tr("Riprendi"), self._lid_resume)])

    def _lid_resume(self):
        if self.laser.b_pause.isChecked():
            self.laser.b_pause.setChecked(False)  # manda la ripresa e rimette «Pausa» (anche nel Banco)
        else:
            self.ctl.resume()
        self._dismiss_banner()

    def home_user(self, *_):
        """0.23.11: homing chiesto dall'utente (pulsante, menu, avviso): dopo, se il profilo lo dice, la testa va al
        parcheggio. Gli homing fatti dentro altre procedure (calibrazione della camera, configurazione guidata) non
        parcheggiano: quelle procedure muovono la testa da sé."""
        # la richiesta vale solo per QUESTO homing: se non parte (guardia), se fallisce (allarme) o se non arriva
        # entro PARK_VALE_S, un homing fatto più tardi da un'altra procedura non deve parcheggiare la testa
        self._park_dopo_homing = time.monotonic()
        if self.ctl.home() is False:
            self._park_dopo_homing = 0.0

    def _park_after_home(self):
        """0.23.11 (Falcon A1: testa dietro a sinistra dopo l'homing, fuori dalla vista della camera sul coperchio)."""
        from . import area_gate

        if not self.ctl.connected or self.ctl.job_active or self.ctl.checking or not self.ctl.homed:
            return False
        if self.profile.park_point() is None or not area_gate.ready(self, self, "parcheggio dopo l'homing"):
            return False
        pt = self.profile.park_point()  # dopo la domanda: l'area può essere cambiata
        if pt is None:
            return False
        self.goto_bed(*pt)
        self.statusBar().showMessage(tr("Testa al parcheggio dopo l'homing (Macchina → Dopo l'homing)"), 5000)
        return True

    def on_homing_refused(self):
        """0.25.0 (#47): la scheda dice che l'homing non c'è: il profilo lo ricorda, così il programma non lo chiede più.
        Se un giorno la scheda dichiara $22=1 torna da solo (profile.from_machine)."""
        self._park_dopo_homing = 0.0
        if self.profile.homing:
            self.profile.homing = False
            if self.ctl.port != SIM_PORT:
                try:
                    self.profile.save()
                except OSError:
                    pass
            self.machine.refresh_profile()
        self.statusBar().showMessage(tr("La scheda dice che l'homing non c'è o è spento: FreeLaserCut conta le posizioni "
                                        "da dove si trova la testa quando accendi la macchina"), 8000)

    def on_homed(self, homed, negative):
        chiesto = float(getattr(self, "_park_dopo_homing", 0.0) or 0.0)
        if homed and chiesto and time.monotonic() - chiesto <= PARK_VALE_S:
            QTimer.singleShot(250, self._park_after_home)
        self._park_dopo_homing = 0.0
        if homed:
            p = self.profile
            if not p.homing or self.ctl.no_homing:  # 0.25.0: l'homing è riuscito, quindi c'è (finecorsa aggiunti dopo)
                self.ctl.no_homing = False
                if not p.homing:
                    p.homing = True
                    if self.ctl.port != SIM_PORT:
                        try:
                            p.save()
                        except OSError:
                            pass
                    self.machine.refresh_profile()
            if p.negative_space != negative:
                p.negative_space = negative
                # angolo dello 0 detto nella configurazione guidata: ora che so se le coordinate sono negative,
                # ricalcolo il verso degli assi NON provati con le frecce (quelli provati restano)
                if p.recompute_untested_axes():
                    self._sync_axes()
                self._machine_marks()  # 0.19.3: ora si sa da che parte contano le coordinate: lo 0 va al suo angolo
                if self.ctl.port != SIM_PORT:  # 0.17.6: con il simulatore non si salva (e allo stacco si ricarica)
                    try:
                        p.save()
                    except OSError:
                        pass
            if self._banner_kind == "info":
                self.banner.hide()
            self.machine.refresh_profile()
            self.statusBar().showMessage(tr("Homing completato: piano e macchina allineati"), 5000)
            if not self._corner_check():
                self._avviso_ripresa()  # 0.25.0
        self.camera.update_state()

    # ---- 0.21.1: angolo dello 0 e assi in contrasto (rapporto 2E95, Creality Falcon A1) --------------------------------
    def _corner_check(self):
        """Il profilo dice due cose diverse sull'angolo dello 0 (quello scelto nella configurazione guidata e quello
        degli assi provati con le frecce)? Lo chiedo con un avviso, una volta sola per profilo e per contrasto: con il
        profilo così testa, pallino verde e ritorno a fine lavoro finiscono nell'angolo sbagliato. -> True se mostrato."""
        p = self.profile
        chosen = p.corner_conflict()
        if not chosen or self.ctl.port == SIM_PORT:
            return False
        now = p.corner_now()
        key = f"{p.path()}|{chosen}|{now}"
        if self.qs.value("corner_conflict_asked", "") == key:
            return False
        if self.banner.isVisible() and self._banner_kind == "alarm":
            return False
        from .dialogs_setup import corner_name

        self.qs.setValue("corner_conflict_asked", key)  # una volta sola, anche se si chiude senza rispondere
        self.show_banner(tr("Il profilo «{0}» dice due cose diverse: nella configurazione hai scelto lo 0 {1}, ma gli assi "
                            "lo mettono {2}. Per questo testa, pallino verde e fine lavoro possono finire nell'angolo "
                            "sbagliato. Dove va la testa quando fai l'homing?", p.name, corner_name(chosen),
                            corner_name(now)), "warn",
                         [(corner_name(chosen).capitalize(), lambda: self.fix_corner(chosen)),
                          (corner_name(now).capitalize(), lambda: self.fix_corner(now)),
                          (tr("Configurazione guidata"), lambda: (self.banner.hide(), self.setup_wizard()))])
        return True

    def use_board_travel(self, tx=None, ty=None):
        """0.21.2 (rapporto 3802): il piano del profilo prende la corsa della scheda ($130/$131), quando il profilo è
        più grande e i limiti software della scheda rifiutano gli spostamenti verso il bordo. -> True se è cambiato."""
        if tx is None or ty is None:
            lim = self.ctl.soft_limits() if self.ctl.connected else None
            if not lim:
                return False
            tx, ty = lim
        p = self.profile
        p.area_board_ignored = []  # 0.23.17: chi chiede le misure della scheda torna a seguirla
        if abs(p.travel()[0] - tx) < 0.01 and abs(p.travel()[1] - ty) < 0.01:
            return False
        p.set_travel(float(tx), float(ty))
        if self.ctl.port != SIM_PORT:
            try:
                p.save()
            except OSError:
                pass
        self.on_profile(p)
        self.machine.refresh_profile()
        self.plane_changed()
        if self.job is not None and not getattr(self, "_job_is_external", False):
            self.build_job()
        if self.banner.isVisible() and self.banner_text.text() == getattr(self, "_banner_travel", None):
            self.banner.hide()
        self.statusBar().showMessage(tr("Piano del profilo: {0:g} × {1:g} mm, come la corsa della macchina",
                                        p.bed_x, p.bed_y), 8000)
        return True

    def _check_declared_travel(self):
        """0.25.0 (Roberto C., Falcon A1): limiti software spenti, ma la scheda dichiara una corsa più piccola del piano del
        profilo. Lo si dice già al collegamento; prima di ogni movimento lo chiede area_gate."""
        ex = self.profile.board_excess(self.ctl.board_travel())
        if ex is None or (self.banner.isVisible() and self._banner_kind != "info"):
            return False
        (tx, ty), (bx, by) = ex
        from . import area_gate

        def tieni():
            self.banner.hide()
            self.profile.area_kept_board = [tx, ty, bx, by]
            self.profile.area_board_ignored = area_gate.board_says(self, self.profile)
            area_gate._save(self, self.profile)

        text = tr("Il profilo dice {0:g} × {1:g} mm, ma la scheda dichiara {2:g} × {3:g} mm: verso il bordo la testa può andare "
                  "a sbattere.", tx, ty, bx, by)
        self._banner_travel = text
        self.show_banner(text, "warn", [(tr("Usa le misure della macchina"), lambda: self.use_board_travel(bx, by)),
                                        (tr("Tengo la mia area"), tieni)])
        return True

    def _check_board_travel(self, _settings=None):
        """0.21.2: al collegamento, se il piano del profilo è più grande della corsa che la scheda accetta (limiti
        software accesi), lo dice una volta per macchina e propone di usare le misure della macchina."""
        lim = self.ctl.soft_limits() if self.ctl.connected else None
        small = self.profile.board_smaller(lim)
        if not small:
            return self._check_declared_travel()
        tx, ty = self.profile.travel()
        tag = f"{self.profile.path()}|{tx:g}x{ty:g}|{small[0]:g}x{small[1]:g}"
        if self.qs.value("travel_dismissed", "") == tag or self.banner.isVisible():
            return False
        text = tr("Il piano del profilo ({0:g} × {1:g} mm) è più grande della corsa che la scheda accetta ({2:g} × {3:g} "
                  "mm, limiti software accesi): verso il bordo la macchina rifiuterebbe gli spostamenti.",
                  tx, ty, small[0], small[1])
        self._banner_travel = text
        self.show_banner(text, "warn",
                         [(tr("Usa le misure della macchina"), self.use_board_travel),
                          (tr("Ignora"), lambda: (self.qs.setValue("travel_dismissed", tag), self.banner.hide()))])
        return True

    FAST_TRAVEL_RATIO = 3.0  # quante volte la velocità del catalogo prima del consiglio
    FAST_TRAVEL_MIN = 15000.0  # mm/min: sotto, nessun consiglio

    def fast_travel(self):
        """0.23.18 (rapporto 03E9: testa che perde la posizione negli spostamenti a vuoto a 43 600 mm/min, scheda a
        $110 = 50 000 con un modello dato per 10 000). -> (velocità della scheda, velocità del catalogo) se la scheda
        fa gli spostamenti a vuoto molto più veloci del modello scelto e gli spostamenti lenti sono spenti; altrimenti
        None. Si guarda solo: niente cambia da solo."""
        from .. import machines

        p = self.profile
        if not self.ctl.connected or self.ctl.port == SIM_PORT or p.slow_travel is True:
            return None
        rate = next((c[5] for c in machines.CATALOG if c[0] == p.model), None)
        if not isinstance(rate, (int, float)) or rate <= 0:
            return None  # modello fuori catalogo: non si sa che cosa aspettarsi
        board = [self._board_num(n) for n in (110, 111)]
        board = [v for v in board if v is not None and v == v and v > 0]
        if not board:
            return None
        top = max(board)
        if top < self.FAST_TRAVEL_MIN or top < self.FAST_TRAVEL_RATIO * float(rate):
            return None
        return top, float(rate)

    def _check_fast_travel(self, _settings=None):
        """Il consiglio, una volta per macchina e per valore della scheda, con un pulsante. -> True se mostrato."""
        fast = self.fast_travel()
        if fast is None:
            return False
        tag = f"{self.profile.path()}|{fast[0]:g}"
        if self.qs.value("fast_travel_dismissed", "") == tag or self.banner.isVisible():
            return False
        self.show_banner(tr("La scheda fa gli spostamenti a vuoto fino a {0:g} mm/min; questo modello è dato per {1:g}. "
                            "Se la testa perde la posizione (pezzi spostati o accavallati), accendi gli spostamenti a "
                            "vuoto più lenti.", fast[0], fast[1]), "info",
                         [(tr("Spostamenti a vuoto più lenti"), self._fast_travel_fix),
                          (tr("Ignora"), lambda: (self.qs.setValue("fast_travel_dismissed", tag), self.banner.hide()))])
        return True

    def _fast_travel_fix(self):
        self.banner.hide()
        self.set_slow_travel(True)

    def fix_corner(self, corner):
        """Gli assi seguono l'angolo dove va la testa con l'homing (risposta all'avviso di _corner_check)."""
        from .dialogs_setup import corner_name

        p = self.profile
        changed = p.follow_corner(corner)
        if self.ctl.port != SIM_PORT:
            try:
                p.save()
            except OSError:
                pass
        if changed:
            self._sync_axes()
            self.plane_changed()
            self.machine.refresh_profile()
            if self.job is not None and not getattr(self, "_job_is_external", False):
                self.build_job()
        self.banner.hide()
        self.statusBar().showMessage(tr("Sistemato: lo 0 è {0}. Se vuoi, controllalo con la prova delle frecce "
                                        "(Impostazioni → Configurazione guidata della macchina).", corner_name(corner)),
                                     12000)

    def _load_active_profile(self):
        """Il profilo scelto l'ultima volta (Riconosci la macchina), altrimenti il Longer B1 40W."""
        path = impostazioni.testo(self.qs, "profile_path", "")  # 0.23.12 (N3)
        self._profile_fallback = None
        if path:
            try:
                return MachineProfile.load(path)
            except (OSError, ValueError, TypeError) as ex:
                # 0.23.12 (riesame, N4): prima si ripiegava sul profilo di partenza senza dirlo, con area e potenza
                # massima di un'altra macchina. Ora lo si dice (vedi _tell_profile_fallback)
                why = tr("il file non c'è più") if isinstance(ex, FileNotFoundError) else str(ex)[:120] or type(ex).__name__
                self._profile_fallback = (path, why)
        return MachineProfile.load_default()

    def _tell_profile_fallback(self):
        """0.23.12 (N4): il profilo scelto non si è potuto leggere e si sta usando quello di partenza: avviso chiaro."""
        fb = getattr(self, "_profile_fallback", None)
        if not fb:
            return
        self._profile_fallback = None
        self.show_banner(tr("Il profilo della macchina «{0}» non si può leggere ({1}). Sto usando il profilo di "
                            "partenza «{2}»: area di lavoro e potenza massima possono essere quelle di un'altra "
                            "macchina. Prima di lavorare rifai «Riconosci la macchina…».",
                            os.path.basename(fb[0]), fb[1], self.profile.name), "warn",
                         [(tr("Riconosci la macchina…"), self.identify_machine), (tr("Ok"), self.banner.hide)])

    def _profile_bed_fixed(self):
        """0.17.4: il profilo salvato aveva un'area non credibile (es. 365 × 32764): rimessa a posto, salvata e detta."""
        p = self.profile
        old = getattr(p, "bed_fixed", None)
        if not old:
            return
        try:
            p.save()
        except OSError:
            pass
        p.bed_fixed = None

        self.show_banner(tr("Il profilo «{0}» aveva un'area di lavoro non credibile ({1:g} × {2:g} mm, letta male dalla "
                            "scheda): ora è {3:g} × {4:g} mm. Se non è la misura giusta, correggila nel pannello Macchina.",
                            p.name, old[0], old[1], p.bed_x, p.bed_y), "warn",
                         [(tr("Area di lavoro"), lambda: self.show_machine_panel(self.machine.area_x)), (tr("Ok"), self.banner.hide)])

    def set_active_profile(self, p):
        self.qs.setValue("profile_path", p.path())
        self.on_profile(p)
        self.machine.profile = p
        self.machine.refresh_profile()
        lp = getattr(self, "laser_pick", None)
        if lp is not None:
            lp.refill()
        self.statusBar().showMessage(tr("Profilo macchina: {0}", p.name), 5000)

    # ================================================================ più laser (0.20.9)
    def switch_laser(self, path):
        """Passa a un altro laser configurato: profilo, piano e porta usata l'ultima volta da quel laser.
        Con un laser collegato no (prima si disconnette). -> True se è cambiato."""
        from .. import lasers

        lp = getattr(self, "laser_pick", None)
        if self.ctl.connected:
            self.statusBar().showMessage(tr("Disconnetti il laser collegato prima di passare a un altro"), 6000)
            if lp is not None:
                lp.refill()
            return False
        try:
            p = MachineProfile.load(path)
        except (OSError, ValueError, TypeError) as exc:
            if not os.environ.get("FLC_NO_DIALOGS"):
                QMessageBox.warning(self, tr("Laser"), tr("Impossibile leggere il profilo:\n{0}", exc))
            if lp is not None:
                lp.refill()
            return False
        self.set_active_profile(p)
        self._profile_bed_fixed()
        port = lasers.port_for(self.qs, p)
        i = self.port_combo.findData(port) if port else -1
        if i >= 0:
            self.port_combo.setCurrentIndex(i)
        self.statusBar().showMessage(tr("Laser in uso: {0}", p.name) +
                                     (tr(" · porta {0}", port) if i >= 0 else ""), 6000)
        return True

    def rename_laser(self, name=None):
        """Dà un nome al laser in uso (e sposta il suo file). -> il nome nuovo, o None."""
        from .. import lasers

        p = self.profile
        if name is None:
            from .laser_picker import ask_name

            name = ask_name(self, tr("Nome del laser"), tr("Come vuoi chiamare questo laser?"), p.name)
            if name is None:
                return None
        old_name = p.name
        try:
            new_path, old_path = lasers.rename(p, name)
        except ValueError as exc:
            self.statusBar().showMessage(str(exc), 6000)
            return None
        except OSError as exc:
            if not os.environ.get("FLC_NO_DIALOGS"):
                QMessageBox.warning(self, tr("Laser"), tr("Impossibile salvare il profilo:\n{0}", exc))
            return None
        lasers.move_port(self.qs, old_path, new_path)
        self.set_active_profile(p)
        self.statusBar().showMessage(tr("Il laser «{0}» ora si chiama «{1}»", old_name, p.name), 6000)
        return p.name

    def add_laser(self, name=None, model=None):
        """Configura un laser in più e passa a quello. model=None: copia del laser in uso (un secondo laser uguale);
        altrimenti un modello del catalogo. -> il profilo nuovo, o None."""
        from .. import lasers

        if self.ctl.connected:
            self.statusBar().showMessage(tr("Disconnetti il laser collegato prima di passare a un altro"), 6000)
            return None
        if name is None:
            from .laser_picker import AddLaserDialog

            dlg = AddLaserDialog(self)
            if not dlg.exec():
                return None
            name, model = dlg.values()
        try:
            p = lasers.create(name, model=model, like=None if model else self.profile)
        except ValueError as exc:
            self.statusBar().showMessage(str(exc), 6000)
            return None
        except OSError as exc:
            if not os.environ.get("FLC_NO_DIALOGS"):
                QMessageBox.warning(self, tr("Laser"), tr("Impossibile salvare il profilo:\n{0}", exc))
            return None
        self.set_active_profile(p)
        self.statusBar().showMessage(tr("Laser «{0}» aggiunto: ora è quello in uso. Collegalo e premi Riconosci "
                                        "per leggere i valori veri dalla scheda.", p.name), 8000)
        return p

    def remove_laser(self, confirm=True):
        """Toglie il laser in uso dall'elenco e passa al primo degli altri. Mai l'ultimo rimasto. -> True se tolto."""
        from .. import lasers

        if self.ctl.connected:
            return False
        cur = self.profile.path()
        others = [path for _n, path in lasers.saved() if not lasers._same_path(path, cur)]
        if not others:
            self.statusBar().showMessage(tr("È l'unico laser configurato: non si può togliere"), 6000)
            return False
        if confirm and QMessageBox.question(
                self, tr("Togli il laser"),
                tr("Togliere «{0}» dall'elenco dei laser? Le sue impostazioni (area, assi, aria, correzioni) si "
                   "perdono; i progetti e i materiali restano.", self.profile.name)) != QMessageBox.Yes:
            return False
        name = self.profile.name
        if not self.switch_laser(others[0]):
            return False
        if not lasers.remove(cur, self.qs):
            self.statusBar().showMessage(tr("Impossibile togliere il file del laser «{0}»", name), 6000)
            return False
        self.laser_pick.refill()
        self.statusBar().showMessage(tr("Laser «{0}» tolto dall'elenco", name), 6000)
        return True

    def _connect_menu(self, pos):
        m = QMenu(self)
        for k in self._connect_menu_keys():
            m.addAction(self.acts[k])
        m.exec(self.btn_connect.mapToGlobal(pos))

    @staticmethod
    def _connect_menu_keys():
        """Tasto destro su «Collega». 0.23.18 (rapporto C5A5, K40 nel Banco): anche «Collega una K40», che nel Banco
        (senza barra dei menu) si trovava solo cercando il comando."""
        return ("identify", "serial_speed", "k40_connect")

    # ================================================================ menu del tasto destro (0.18.6)
    def context_menu_keys(self, view_pt=None):
        """Comandi del menu del tasto destro sul piano (interfaccia classica; il Banco ha il menu radiale).
        Su un oggetto non selezionato: prima lo seleziona. -> elenco di nomi di azioni, "-" = separatore."""
        ed, cv = self.editor, self.canvas
        if view_pt is not None:
            bed = cv.to_bed(view_pt)
            cv.cursor_bed = bed  # «Incolla» mette gli oggetti dove hai fatto clic
            hit = cv.hit_shape(bed)
            if hit is not None and hit not in ed.selection:
                ed.select([hit])
            elif hit is None and ed.selection and not ops.union_bounds(ed.selection).adjusted(-1, -1, 1, 1).contains(bed):
                ed.select([])  # clic nel vuoto, lontano dalla selezione: menu del piano
        nt = cv.tools.get("nodes")
        if cv.tool is nt and nt is not None and nt.items:
            # 0.19.5: strumento Nodi: prima le voci dei nodi (la selezione delle forme resta quella dello strumento)
            # 0.22.6: e i comandi del nodo o del tratto su cui si è fatto clic
            on_node, on_seg = nt.context_target(view_pt) if view_pt is not None else (bool(nt.sel), False)
            keys = []
            if on_node:
                keys += ["node_break", "node_delete", "node_corner", "node_smooth", "node_symmetric", "node_nohandles",
                         "node_fillet", "-"]
            elif on_seg:
                keys += ["node_insert", "node_mid", "node_straight", "node_curve", "node_cut_seg", "-"]
            keys += ["node_join", "node_connect", "-"]
            if len(nt.sel) >= 2:  # 0.19.6: Allinea e Distribuisci sui nodi scelti
                keys += ["align_left", "align_hcenter", "align_right", "align_top", "align_vcenter", "align_bottom",
                         "-", "dist_h", "dist_v", "-"]
            return keys + ["undo", "redo", "-", "fit_sel"]
        sel = ed.selection
        head = []  # 0.19.6/0.20.0: laser (macchina connessa) e camera della testa (calibrata) nel punto del clic
        if self.ctl.connected and not (self.ctl.job_active or self.ctl.checking):
            head = ["-", "laser_here"]
            hc_card = getattr(getattr(self, "camera", None), "head", None)
            if hc_card is not None and hc_card.ready():
                head.append("head_camera_here")
            if self.acts["laser_on_cross"].isVisible():
                head.append("cross_here")
        if not sel:
            return ["paste", "paste_in_place", "-", "undo", "redo", "-", "select_all", "-", "import", "-", "fit"] + head
        keys = ["cut", "copy", "paste", "duplicate", "delete", "-"]
        if len(sel) == 1 and isinstance(sel[0], ImageShape):
            # 0.20.6 (Ale, 17/11): tasto destro su una foto: i due comandi che servono subito, senza cercarli nei menu
            keys += ["photo", "trace", "-"]
        elif self._clip_group_photo_ok(sel):
            # 0.21.1 (France_o): anche sulla foto ritagliata con una forma, che è un gruppo; prima Prepara foto c'era solo
            # nel menu in alto, e sembrava sparito
            keys += ["photo", "-"]
        if len(sel) > 1:
            keys.append("group")
        # 0.21.0: Separa anche sui tracciati fatti di più figure staccate; Scomponi anche dal tasto destro
        multi = [s for s in sel[:50] if not isinstance(s, (ImageShape, GroupShape)) and not s.role
                 and len(ops.world_subpaths(s)) > 1]
        if any(s.kind == "group" for s in sel) or multi:
            keys.append("ungroup")
        if multi or any(s.kind == "group" for s in sel):
            keys.append("break")
        if keys[-1] != "-":
            keys.append("-")
        keys += ["flip_h", "flip_v", "front", "back", "-"]
        if any(not s.locked for s in sel):
            keys.append("lock")
        if any(s.locked for s in sel):
            keys.append("unlock")
        keys += ["-", "to_path", "offset"]
        clip_ok, unclip_ok = self._clip_states(sel)  # 0.20.3: foto ritagliata con una forma
        keys += ["photo_clip"] if clip_ok else []
        keys += ["photo_unclip", "photo_cut_outline"] if unclip_ok else []
        if any(isinstance(leaf, PathShape) for s in sel for leaf, _ in s.leaves()):
            keys.append("simplify")
        keys += ["-", "fit_sel"]
        # 0.19.6: «Sposta su un altro piano» anche dal tasto destro, quando un altro piano c'è già;
        # 0.23.19 (Ale, 21/12): «Sposta su un piano nuovo» sempre, così si trova anche con un piano solo
        keys[-2:-2] = (["plate_move"] if len(self.editor.doc.plates) > 1 else []) + ["plate_move_new"]
        return keys + head

    def _node_cmd(self, key):
        """0.22.6: un comando dei nodi dal menu del tasto destro (lo stesso della lettera)."""
        nt = self.canvas.tools.get("nodes")
        if nt is None or self.canvas.tool is not nt:
            self.statusBar().showMessage(tr("Usa lo strumento Nodi (N) e fai clic destro su un nodo o su un tratto"), 5000)
            return False
        return nt.command(key)

    def _node_run(self, cmd):
        """0.23.18: un comando dei nodi per nome (tasto destro): agisce sul nodo o sul tratto del clic destro."""
        nt = self.canvas.tools.get("nodes")
        if nt is None or self.canvas.tool is not nt:
            self.statusBar().showMessage(tr("Usa lo strumento Nodi (N) e fai clic destro su un nodo o su un tratto"), 5000)
            return False
        done = nt.run(cmd)
        self.canvas.viewport().update()
        return done

    def _node_join(self, mode):
        """Voci «Unisci nodi» / «Collega nodi»: passano allo strumento Nodi (servono due estremi selezionati)."""
        nt = self.canvas.tools.get("nodes")
        if nt is None or self.canvas.tool is not nt:
            self.statusBar().showMessage(tr("Unisci nodi: usa lo strumento Nodi (N) e seleziona due estremi"), 5000)
            return
        nt.join_selected(mode)
        self.canvas.viewport().update()

    def open_context_menu(self, view_pt, global_pt):
        if self.banco is not None:
            return None
        m = QMenu(self)
        for k in self.context_menu_keys(view_pt):
            if k == "-":
                m.addSeparator()
            elif k == "plate_move":  # 0.19.6: il sottomenu «Sposta la selezione su un altro piano»
                self.plate_bar.move_menu(self.m_plate_move)
                m.addMenu(self.m_plate_move)
            else:
                m.addAction(self.acts[k])
        self._ctx_menu = m  # resta vivo finché è aperto
        m.popup(global_pt)
        return m

    # ================================================================ funzioni in prova (0.17.16)
    def _buffer_probe_setup(self, on):
        """0.23.15 (rapporto 1FAA, in prova): le schede che dichiarano un buffer grande ma non sono fra quelle note
        lo usano solo dopo aver superato la prova del buffer. L'esito si ricorda per scheda (firma = [VER] e [OPT])."""
        import json

        ctl = self.ctl
        ctl.buffer_probe_on = bool(on)
        try:
            mem = json.loads(self.qs.value("buffer_probe", "") or "{}")
        except (TypeError, ValueError):
            mem = {}
        ctl.buffer_memory = {str(k): v for k, v in mem.items() if v in ("ok", "no")} if isinstance(mem, dict) else {}
        if not getattr(self, "_buffer_probe_wired", False):
            self._buffer_probe_wired = True
            ctl.buffer_probed.connect(lambda _firma, _ok: self.qs.setValue(
                "buffer_probe", json.dumps(self.ctl.buffer_memory, ensure_ascii=False)))

    def _apply_admin(self):
        from .. import admin

        self.acts["relief"].setVisible(admin.unlocked(self.qs))
        self._buffer_probe_setup(admin.unlocked(self.qs))  # 0.23.15: prova del buffer della scheda, in prova
        self.acts["cook"].setVisible(admin.unlocked(self.qs))  # 0.20.7: Free Laser Cook, in prova
        self.acts["study_machine"].setVisible(admin.unlocked(self.qs))  # 0.22.3: Studia la macchina, in prova
        self.acts["usb_recorder"].setVisible(admin.unlocked(self.qs))  # 0.23.6: registratore USB, in prova
        self.acts["rilevatore"].setVisible(admin.unlocked(self.qs))  # 0.23.7: rilevatore in testa, in prova
        self.acts["taratura"].setVisible(admin.unlocked(self.qs))  # 0.23.11: Tara il materiale, in prova
        from . import dialogs_kerf

        self.acts["kerf_test"].setVisible(dialogs_kerf.PER_TUTTI or admin.unlocked(self.qs))  # 0.25.0, in prova
        from . import dialogs_calibra_assi

        self.acts["axis_calib"].setVisible(dialogs_calibra_assi.PER_TUTTI or admin.unlocked(self.qs))
        self.pointer_visible()
        from . import autocal_ui

        if not admin.unlocked(self.qs) and getattr(self, "_riordino", None) is not None:
            self._riordino.spegni()
            self._riordino = None
        self.acts["calibra_piano"].setVisible(autocal_ui.calibra_adesso_ok(self))  # 0.23.19: tre modi nuovi, in prova
        from .. import gdrive

        for k in ("drive_open", "drive_save"):  # 0.23.8: Google Drive, in prova; 0.23.11: per tutti con l'app verificata
            self.acts[k].setVisible(admin.unlocked(self.qs) or gdrive.per_tutti())
        # 0.19.2: MakerHub non è più fra le funzioni in prova: le sue voci si vedono sempre
        # 0.19.5: nemmeno Stampa e taglia (resta in prova solo il Rilievo 3D)

    def admin_dialog(self, *_, code=None):
        """Impostazioni → Funzioni in prova: il codice amministratore le sblocca (o le nasconde di nuovo)."""
        from PySide6.QtWidgets import QInputDialog, QLineEdit

        from .. import admin

        if admin.unlocked(self.qs) and code is None:
            r = QMessageBox.question(self, tr("Funzioni in prova"), tr("Le funzioni in prova sono sbloccate. "
                                                                       "Nasconderle di nuovo?"))
            if r == QMessageBox.Yes:
                admin.set_unlocked(self.qs, False)
                self._apply_admin()
            return admin.unlocked(self.qs)
        if code is None:
            code, ok = QInputDialog.getText(self, tr("Funzioni in prova"), tr("Codice amministratore:"),
                                            QLineEdit.Password)
            if not ok:
                return False
        if admin.check(code):
            admin.set_unlocked(self.qs, True)
            self._apply_admin()
            self.statusBar().showMessage(tr("Funzioni in prova sbloccate: nel menu Strumenti trovi Rilievo 3D su tavola e Stampa e taglia"), 8000)
            return True
        QMessageBox.warning(self, tr("Funzioni in prova"), tr("Codice non valido."))
        return False

    # ================================================================ barra personalizzabile (0.20.7)
    def fav_candidates(self):
        """I comandi che si possono aggiungere alla barra in alto: quelli con un'icona che non ci sono già."""
        fixed = set(self.MAIN_BAR) | {"identify", "help_mode", "fav_bar"}
        return [k for k, act in self.acts.items() if k not in fixed and not act.icon().isNull() and act.text()]

    def clean_fav_keys(self, keys):
        """Elenco pulito: solo comandi che esistono e si possono aggiungere, senza doppioni, al massimo FAV_MAX."""
        if isinstance(keys, str):
            keys = [keys] if keys else []
        ok, out = set(self.fav_candidates()), []
        for k in keys or []:
            if isinstance(k, str) and k in ok and k not in out:
                out.append(k)
        return out[:self.FAV_MAX]

    def fav_bar_keys(self):
        return self.clean_fav_keys(self.qs.value("fav_bar") or [])

    def apply_fav_bar(self, keys):
        """Mette nella barra in alto i comandi scelti, dopo quelli di sempre e un separatore."""
        tb = self.main_bar
        for act in self._fav_acts:
            tb.removeAction(act)
        if self._fav_sep is not None:
            tb.removeAction(self._fav_sep)
            self._fav_sep = None
        row = getattr(self, "fav_row", None)
        if row is not None:
            row.clear()
        self._fav_acts = [self.acts[k] for k in self.clean_fav_keys(keys)]
        self._fav_in_row = False
        if self._fav_acts and row is not None and not self._fav_fit():
            # 0.23.16 (rapporto LUCIO-…-051E): con la finestra stretta i comandi scelti finivano sotto la «»» della
            # barra e sembrava che «Personalizza la barra» non facesse niente: ora vanno su una riga loro, sotto
            for act in self._fav_acts:
                row.addAction(act)
            self._fav_in_row = True
        elif self._fav_acts:
            self._fav_sep = tb.insertSeparator(self._fav_anchor)
            for act in self._fav_acts:
                tb.insertAction(self._fav_anchor, act)
        if row is not None:
            row.setVisible(self._fav_in_row)
        return [k for k, v in self.acts.items() if v in self._fav_acts]

    def _fav_fit(self):
        """True se i comandi scelti stanno nella barra in alto, dopo quelli di sempre, senza finire sotto la «»»."""
        tb = self.main_bar
        probe = tb.widgetForAction(self.acts["new"])
        button = probe.sizeHint().width() if probe is not None else 26
        spacing = max(tb.layout().spacing(), 0) if tb.layout() is not None else 0
        need_fav = len(self._fav_acts) * (button + spacing) + 12  # 12: il separatore
        base = tb.sizeHint().width()  # adesso la barra ha solo i comandi di sempre (i scelti sono stati tolti)
        room = self.width() if self.isVisible() else max(self.width(), self.screen().availableGeometry().width())
        return base + need_fav <= room - 4

    def _fav_place(self):
        """Dopo un cambio di larghezza: i comandi scelti tornano nella barra o vanno nella riga sotto, se serve."""
        self._fav_timer_on = False
        if getattr(self, "banco", None) is not None or not self._fav_acts or getattr(self, "fav_row", None) is None:
            return
        keys = [k for k, v in self.acts.items() if v in self._fav_acts]
        keys.sort(key=lambda k: self._fav_acts.index(self.acts[k]))
        self.apply_fav_bar(keys)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_fav_acts", None) and not getattr(self, "_fav_timer_on", False):
            self._fav_timer_on = True
            QTimer.singleShot(0, self._fav_place)

    def set_fav_bar(self, keys):
        """Salva e applica la scelta. -> l'elenco salvato."""
        keys = self.clean_fav_keys(keys)
        self.qs.setValue("fav_bar", keys)
        self.apply_fav_bar(keys)
        return keys

    def fav_bar_dialog(self):
        if self.banco is not None:
            return None
        from .dialogs_favbar import FavBarDialog

        dlg = FavBarDialog(self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.open()
        return dlg

    def createPopupMenu(self):
        """Tasto destro sulle barre: quelle da mostrare o nascondere e, dalla 0.20.7, «Personalizza la barra…»."""
        m = super().createPopupMenu() or QMenu(self)
        if self.banco is None:
            m.addSeparator()
            m.addAction(self.acts["fav_bar"])
        return m

    # ================================================================ Free Laser Cook (0.20.7, in prova)
    def cook_dialog(self, *_):
        """Strumenti → Free Laser Cook (solo con le funzioni in prova sbloccate)."""
        from .. import admin

        if not admin.unlocked(self.qs):
            return None
        if getattr(self, "_cook_dlg", None) is not None:
            self._cook_dlg.raise_()
            self._cook_dlg.activateWindow()
            return self._cook_dlg
        from .dialogs_cook import CookDialog

        head = self.canvas.head_pos()
        dlg = CookDialog(self.profile, (head.x(), head.y()) if head is not None else None, self, self.qs)
        self._head_live(dlg)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "free-laser-cook"))
        dlg.destroyed.connect(lambda *_: setattr(self, "_cook_dlg", None))
        self._cook_dlg = dlg
        dlg.show()
        return dlg

    def usb_recorder_dialog(self, *_):
        """Strumenti → Registratore USB dell'incisore (0.23.6, solo con le funzioni in prova sbloccate)."""
        from .. import admin

        if not admin.unlocked(self.qs):
            return None
        if getattr(self, "_usbrec_dlg", None) is not None:
            self._usbrec_dlg.raise_()
            self._usbrec_dlg.activateWindow()
            return self._usbrec_dlg
        from .dialogs_usbrec import UsbRecorderDialog

        dlg = UsbRecorderDialog(self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_usbrec_dlg", None))
        self._usbrec_dlg = dlg
        dlg.show()
        return dlg

    def rilevatore_dialog(self, *_, lavoratore=None, imp=None):
        """Strumenti → Rilevatore in testa: prova e taratura (0.23.7, solo con le funzioni in prova sbloccate)."""
        from .. import admin

        if not admin.unlocked(self.qs):
            return None
        if getattr(self, "_rilevatore_dlg", None) is not None:
            self._rilevatore_dlg.raise_()
            self._rilevatore_dlg.activateWindow()
            return self._rilevatore_dlg
        from .dialogs_rilevatore import RilevatoreDialog

        dlg = RilevatoreDialog(self, lavoratore=lavoratore, imp=imp)
        dlg.setModal(False)
        self._rilevatore_dlg = dlg
        dlg.show()
        return dlg

    def study_machine_dialog(self, *_):
        """Strumenti → Studia la macchina (0.22.3, solo con le funzioni in prova sbloccate)."""
        from .. import admin

        if not admin.unlocked(self.qs):
            return None
        if getattr(self, "_study_dlg", None) is not None:
            self._study_dlg.raise_()
            self._study_dlg.activateWindow()
            return self._study_dlg
        from .dialogs_studio import StudioDialog

        dlg = StudioDialog(self, self.qs)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_study_dlg", None))
        self._study_dlg = dlg
        dlg.show()
        return dlg

    # ================================================================ MakerHub (0.18.14)
    def miei_siti_dialog(self, *_):
        from .miei_siti_ui import MieiSitiDialog

        dlg = MieiSitiDialog(self.qs, self)
        if not os.environ.get("FLC_NO_DIALOGS"):
            dlg.exec()  # con OK salva e rifà il sottomenu (MieiSitiDialog.accept)
        return dlg

    def miei_siti_apri(self, sito):
        return self.miei_siti.apri(sito)

    def makerhub_open(self, *_):
        """Strumenti MakerHub (menu Strumenti e barra di sinistra; dalla 0.19.2 per tutti, non più fra le funzioni
        in prova): apre nel browser il loro sito, dove si sceglie lo strumento, e si mette in ascolto del pulsante
        «Manda a FreeLaserCut». FreeLaserCut non chiama il loro sito."""
        from .. import makerhub

        listening = self._makerhub_start() if self.qs.value("makerhub/receive", "true") in (True, "true") else False
        self.qs.setValue("makerhub/used", True)
        if not makerhub.open_site():
            self.statusBar().showMessage(tr("Non riesco ad aprire il browser. L'indirizzo è: {0}", makerhub.SITE_URL),
                                         20000)
            return False
        self.statusBar().showMessage(
            tr("Sul sito di MakerHub scegli lo strumento, prepara il disegno e premi «Manda a FreeLaserCut»: arriva "
               "qui da solo.") if listening
            else tr("Sul sito di MakerHub scegli lo strumento, scarica il file e importalo qui con File → Importa."),
            30000)
        return True

    def makerhub_receive(self, on=None):
        """Strumenti → MakerHub: ricevi qui i disegni. Accende o spegne l'ascolto (solo su questo computer)."""
        act = self.acts["makerhub_receive"]
        on = act.isChecked() if on is None else bool(on)
        self.qs.setValue("makerhub/receive", on)
        if on:
            on = self._makerhub_start()
            if on:
                self.statusBar().showMessage(tr("In ascolto: i disegni mandati dagli strumenti di MakerHub arrivano "
                                                "qui. Si ascolta solo questo computer, mai la rete."), 10000)
        else:
            self._makerhub_stop()
            self.statusBar().showMessage(tr("Non ricevo più i disegni da MakerHub."), 6000)
        act.setChecked(bool(on))
        return bool(on)

    def _makerhub_start(self):
        """Accende il ricevitore. -> True se è in ascolto."""
        from .. import __version__, admin, makerhub_link

        if self.mh_link is None:
            # i disegni da una pagina aperta dal disco (chi prova gli strumenti in sviluppo) restano legati al codice
            self.mh_link = makerhub_link.Receiver(self._makerhub_arrived, __version__,
                                                  lambda: admin.unlocked(self.qs))
        ok = self.mh_link.start()
        self.acts["makerhub_receive"].setChecked(ok)
        if not ok:
            self.statusBar().showMessage(tr("Non posso ricevere i disegni da MakerHub: la porta {0} è occupata da un "
                                            "altro programma. Scarica il file dal sito e importalo con File → Importa.",
                                            self.mh_link.port), 20000)
        return ok

    def _makerhub_resume(self):
        """All'avvio: chi ha già usato gli strumenti di MakerHub (e non ha spento la ricezione) ritrova l'ascolto
        acceso, così il pulsante sul sito funziona anche se la pagina era rimasta aperta."""
        if self.qs.value("makerhub/used") in (True, "true") \
                and self.qs.value("makerhub/receive", "true") in (True, "true"):
            self._makerhub_start()

    def _makerhub_stop(self):
        if getattr(self, "mh_link", None) is not None:
            self.mh_link.stop()
        self._mh_queue = []
        if "makerhub_receive" in getattr(self, "acts", {}):
            self.acts["makerhub_receive"].setChecked(False)

    def _makerhub_busy(self):
        """Non è il momento di aggiungere forme: una finestra di dialogo aperta, un trascinamento a metà."""
        from PySide6.QtWidgets import QApplication

        return (QApplication.activeModalWidget() is not None or QApplication.mouseButtons() != Qt.NoButton
                or self.editor._pending is not None)

    def _makerhub_arrived(self, arrival):
        """Un disegno mandato da uno strumento di MakerHub (vedi makerhub_link). Lo legge subito, così a chi l'ha
        mandato si può dire se è buono; sul piano va subito, oppure appena il programma è libero.
        -> (riuscito, messaggio per il browser)"""
        doc = self.editor.doc
        groups, texts, unreadable = [], 0, []
        for d in arrival.drawings:
            try:
                shapes = io_formats.import_svg(d.data, doc)
            except Exception:  # noqa: BLE001 — un file rovinato non deve fermare gli altri
                shapes = []
            if not shapes:
                unreadable.append(d.name)
                continue
            texts += len(re.findall(rb"<text[\s>]", d.data))
            groups.append((d, shapes))
        if not groups:
            return False, tr("Non riesco a leggere il disegno arrivato ({0}).", ", ".join(unreadable[:3]))
        self._mh_queue.append((arrival, groups, texts))
        if self._makerhub_flush():
            return True, tr("Fatto: il disegno è in FreeLaserCut.")
        return True, tr("FreeLaserCut è occupato: il disegno entrerà appena chiudi la finestra aperta nel programma.")

    def _makerhub_flush(self):
        """Mette sul piano i disegni in attesa, se il programma è libero. -> True se non ne restano."""
        if self._mh_queue and self._makerhub_busy():
            QTimer.singleShot(400, self._makerhub_flush)
            return False
        while self._mh_queue:
            self._makerhub_place(*self._mh_queue.pop(0))
        return True

    def _makerhub_place(self, arrival, groups, texts):
        """Un disegno solo (anche un foglio solo): sul piano attivo, al centro, come File → Importa. Più fogli
        (piano-1.svg, piano-2.svg…): un piano di lavoro per foglio. Più pezzi sciolti: affiancati sullo stesso piano,
        senza sovrapporli."""
        from PySide6.QtGui import QTransform

        ed, doc = self.editor, self.editor.doc
        bed_x, bed_y = self.profile.bed_x, self.profile.bed_y
        label = tr("Importa da MakerHub")
        sheets = [(d, s) for d, s in groups if d.sheet is not None]
        pieces = [(d, s) for d, s in groups if d.sheet is None]
        loads = [(f"{arrival.tool} {d.sheet}", s) for d, s in sheets]
        if pieces:
            row_x = row_y = row_h = 0.0
            flat = []
            for _d, shapes in sorted(pieces, key=lambda g: -ops.union_bounds(g[1]).height()):
                b = ops.union_bounds(shapes)
                if row_x > 0 and row_x + b.width() > bed_x:  # non ci sta più in larghezza: a capo
                    row_x, row_y, row_h = 0.0, row_y + row_h + 5.0, 0.0
                ops.transform_all(shapes, QTransform.fromTranslate(row_x - b.left(), row_y - b.top()))
                row_x += b.width() + 5.0
                row_h = max(row_h, b.height())
                flat += shapes
            loads.append((arrival.tool if sheets else "", flat))
        first = None
        too_big = False
        for n, (name, shapes) in enumerate(loads):
            b = ops.union_bounds(shapes)
            too_big = too_big or b.width() > bed_x + 0.01 or b.height() > bed_y + 0.01
            ops.transform_all(shapes, QTransform.fromTranslate(bed_x / 2 - b.center().x(), bed_y / 2 - b.center().y()))
            if len(loads) > 1:
                if n > 0 or doc.shapes:
                    ed.add_plate()
                ed.rename_plate(doc.current, name)
            ed.add(shapes, label)
            for s in shapes:
                for leaf, _ in s.leaves():
                    if isinstance(leaf, ImageShape):
                        doc.layer(leaf.layer).mode = "image"
            if first is None:
                first = (doc.current, list(shapes))
        if len(loads) > 1:  # si resta sul primo foglio, che è il primo da tagliare
            ed.set_plate(first[0])
            ed.selection = [s for s in first[1] if s in doc.shapes]
            ed.selection_changed.emit()
        msg = (tr("Arrivati da MakerHub ({0}) {1} fogli: uno per piano di lavoro.", arrival.tool, len(loads))
               if len(loads) > 1 else tr("Disegno arrivato da MakerHub ({0}).", arrival.tool))
        if any(n.lower().startswith("mappa") for n in arrival.skipped):
            msg += " " + tr("La mappa di montaggio non è da tagliare: resta sul sito.")
        if texts:
            msg += " " + tr("Le scritte non sono arrivate: sul sito vanno convertite in tracciati.")
        if too_big:
            msg += " · " + tr("più grande del piano di lavoro")
        self.statusBar().showMessage(msg, 20000)
        self.mh_last = (arrival.tool, len(loads), msg)
        from PySide6.QtWidgets import QApplication

        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        QApplication.alert(self)  # se il sistema non lascia venire avanti la finestra, almeno lampeggia

    def print_cut_dialog(self, *_):
        """Strumenti → Stampa e taglia (0.18.5; per tutti dalla 0.19.5). La finestra resta aperta accanto al piano: si
        continua a disegnare e a muovere la testa."""
        if getattr(self, "_print_cut_dlg", None) is not None:
            self._print_cut_dlg.raise_()
            self._print_cut_dlg.activateWindow()
            return self._print_cut_dlg
        from .dialogs_printcut import PrintCutDialog

        dlg = PrintCutDialog(self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_print_cut_dlg", None))
        self._print_cut_dlg = dlg
        dlg.show()
        return dlg

    def relief_dialog(self, *_):
        """Strumenti → Rilievo 3D su tavola (solo con le funzioni in prova sbloccate)."""
        from .. import admin

        if not admin.unlocked(self.qs):
            return None
        if getattr(self, "_relief_dlg", None) is not None:
            self._relief_dlg.raise_()
            self._relief_dlg.activateWindow()
            return self._relief_dlg
        from .dialogs_relief import ReliefDialog

        head = self.canvas.head_pos()
        dlg = ReliefDialog(self.profile, (head.x(), head.y()) if head is not None else None, self, self.qs)
        self._head_live(dlg)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "rilievo-3d"))
        dlg.destroyed.connect(lambda *_: setattr(self, "_relief_dlg", None))
        self._relief_dlg = dlg
        dlg.show()
        return dlg

    def autofocus_dialog(self, *_):
        from .dialogs_autofocus import AutofocusDialog

        dlg = AutofocusDialog(self)
        self._af_dlg = dlg
        dlg.exec()
        self._af_dlg = None
        self.move._z_visible()

    def _autofocus_done(self, ok, msg, z):
        self.statusBar().showMessage(msg if ok else tr("Autofocus non riuscito: {0}", msg), 15000)

    def serial_speed_dialog(self, *_):
        from .dialogs_serial import SerialSpeedDialog

        dlg = SerialSpeedDialog(self)
        self._serial_dlg = dlg
        dlg.exec()
        self._serial_dlg = None

    def _avviso_simulatore(self):
        """0.23.11 (rapporto A04F, 1/12/2026: «a video la testa va, ma fisicamente non fa homing»): collegati al
        simulatore mentre al PC c'è una porta con un laser. Lo si dice e si offre di passare al laser con un clic."""
        if not sul_simulatore(self.ctl):
            return False
        vere = list(getattr(self, "_porte_laser", []) or [])
        if not vere:
            return False
        dev, label = vere[0]
        self.show_banner(tr("Sei collegato al simulatore: sullo schermo si muove tutto, ma il laser vero resta fermo. "
                            "Il laser sembra collegato a {0}.", label), "warn",
                         [(tr("Collega il laser su {0}", dev), lambda _c=False, d=dev: self.passa_al_laser(d)),
                          (tr("Resta sul simulatore"), self.banner.hide)])
        return True

    def passa_al_laser(self, dev):
        """Dal simulatore alla porta del laser vero."""
        if self.ctl.connected:
            if self.ctl.job_active:
                return
            self.ctl.disconnect_port()
        i = self.port_combo.findData(dev)
        if i < 0:
            self.refresh_ports()
            i = self.port_combo.findData(dev)
        if i < 0:
            return
        self.port_combo.setCurrentIndex(i)
        self.banner.hide()
        self.toggle_connection()

    def _check_silent(self, t0):
        """Collegato ma la scheda non ha mai risposto: quasi sempre velocità sbagliata (o non è una scheda GRBL)."""
        from .. import netport

        ctl = self.ctl
        port = ctl.port or ""
        if not ctl.connected or ctl.status_time >= t0 or ctl.last_reply > t0 + 0.5 or port == SIM_PORT \
                or netport.is_net(port):
            return
        self._scheda_muta = True  # 0.23.13: anche per la pastiglia del Banco
        self.set_pill("Muta")
        b = getattr(self, "banco", None)
        if b is not None and hasattr(b, "_status"):
            b._status(None)
        self.show_banner(tr("Collegato a {0}, ma la scheda non risponde a {1} baud. Di solito è la velocità della porta: "
                            "«Riconosci la macchina» prova da solo quelle più comuni; se sai quale usa la tua scheda, "
                            "sceglila a mano.", port, self.profile.baud), "warn",
                         [(tr("Riconosci la macchina"), self.identify_machine),
                          (tr("Velocità a mano…"), self.serial_speed_dialog), (tr("Ok"), self.banner.hide)])

    def identify_machine(self, *_):
        from .dialogs_machine import MachineWizard

        before = self.qs.value("port", "")
        MachineWizard(self).exec()
        # 0.23.12 (Francesco): le porte che la finestra ha visto ci sono anche nella scheda Laser; se lì si è scelta
        # una porta, è quella proposta
        if not self.ctl.connected:
            self.refresh_ports(keep=self.qs.value("port", "") == before)

    def _travel_suspect(self, bad):
        """0.17.2: $130/$131 non credibili anche alla seconda lettura (visto 400 × 234500): il piano resta quello del
        profilo e lo dico, con la strada per correggere il valore sulla scheda."""
        vals = ", ".join(f"${n}={v}" for n, v in bad)

        self.show_banner(tr("La scheda dice {0}: non è un'area di lavoro credibile. FreeLaserCut tiene il piano del profilo "
                            "({1:g} × {2:g} mm). Correggi il valore sulla scheda con la misura vera, in mm.", vals,
                            self.profile.bed_x, self.profile.bed_y), "warn",
                         [(tr("Impostazioni della scheda"), self.show_machine_panel), (tr("Rileggi"), self.ctl.request_settings)])

    def _auto_identify(self, settings):
        """Dopo ogni lettura di $$: se la scheda collegata non corrisponde al profilo attivo, lo dice e propone
        il riconoscimento (una sola volta per firmware)."""
        from .. import machines

        if self.ctl.port == SIM_PORT:  # il simulatore non è una macchina da riconoscere
            return

        port = next((p for p in machines.describe_ports() if p.device == self.ctl.port), None)
        ident = machines.identify((), self.machine.info, settings, port, self.profile.baud)
        if not ident.vendor and not ident.family:
            return
        same = (ident.model and ident.model == self.profile.model) or (
            ident.vendor and ident.vendor.lower() in self.profile.name.lower())
        bx, by = ident.bed
        size_ok = not (bx and by) or (abs(bx - self.profile.bed_x) < 5 and abs(by - self.profile.bed_y) < 5)
        if same and size_ok:
            return
        tag = f"{ident.vendor_fw}|{ident.version}|{bx:g}x{by:g}"
        if self.qs.value("ident_dismissed", "") == tag or self.banner.isVisible():
            return
        self.show_banner(tr("Collegata: {0} ({1}). Il profilo attivo è «{2}».", ident.name(), ident.summary(), self.profile.name),
                         "info", [(tr("Riconosci e adatta"), self.identify_machine),
                                  (tr("Ignora"), lambda: (self.qs.setValue("ident_dismissed", tag), self.banner.hide()))])

    def _laser_profile(self, p):
        """Il pannello Laser e il collegamento seguono il profilo: potenza massima, tetto della Lucciola, manopola,
        raggio invisibile, occhiali. 1.0: anche appena aperto il programma; prima solo dal primo cambio di profilo."""
        self.laser.s_max = p.s_max
        from ..grbl import glow_limits

        from .. import occhiali

        occhiali.usa(p)  # 1.0: gli avvisi sugli occhiali seguono il tipo di laser
        self.ctl.beam_invisible = occhiali.invisibile(p)
        self.laser.set_glow_limits(*glow_limits(p.optical_power))  # 0.18.7: tetto della Lucciola per questo laser
        if hasattr(self.laser, "set_power_knob"):
            self.laser.set_power_knob(bool(getattr(p, "power_knob", False)))  # 0.22.6: K40
        self.laser.set_beam()  # 1.0: dopo il tetto e la manopola, che riscrivono i suggerimenti

    def on_profile(self, p):
        self.profile = p
        self._laser_profile(p)
        # 0.22.9: i campi della potenza (impostazioni rapide, strati del Banco) seguono la manopola del profilo
        if getattr(self, "layers", None) is not None and hasattr(self.layers, "_load_quick"):
            self.layers._load_quick()
        rail = getattr(getattr(self, "banco", None), "rail", None)
        if rail is not None:
            rail.schedule()
        if getattr(self, "acts", None) and "pointer" in self.acts:
            self.pointer_visible()  # 0.25.1: lo scarto della croce è di questa macchina
        if getattr(self, "acts", None) and hasattr(self, "move"):
            self.update_rotary_state()  # 0.22.6: il rotativo sulla Z vale solo con la Z motorizzata del profilo
        self._sync_axes()
        self.cool_refresh()  # 0.23.16
        if (self.canvas.bed_x, self.canvas.bed_y) != (p.bed_x, p.bed_y):
            self.canvas.set_bed(p.bed_x, p.bed_y)
        self.plane_changed()

    def pin_identity(self):
        """Windows: scrive sulla finestra come rilanciare FreeLaserCut e con quale icona, così fissandolo sulla barra
        delle applicazioni non compare «pythonw.exe» con l'icona di Python. -> True se Windows ha accettato."""
        try:
            from .. import taskbar

            return taskbar.set_relaunch(int(self.winId()))
        except Exception:  # noqa: BLE001 — è solo l'icona sulla barra
            return False

    def _machine_marks(self):
        """Pallino verde dello 0 della macchina (e freccette degli assi con il piano ruotato) al posto giusto."""
        p = self.profile
        # il pallino è «casa», l'angolo dove l'homing lascia la testa (con le coordinate positive coincide con lo 0)
        self.canvas.set_machine_marks(p.home_corner(), p.from_machine_delta(1.0, 0.0), p.from_machine_delta(0.0, 1.0),
                                      p.rot())

    @staticmethod
    def _plane_state(p):
        rot = getattr(p, "rot", None)
        return (rot() if callable(rot) else 0, float(p.bed_x), float(p.bed_y))

    def plane_changed(self):
        """0.19.3 — piano ruotato. Da chiamare ogni volta che il profilo in uso cambia (un altro profilo, l'area,
        l'orientamento scelto nella configurazione guidata). Il disegno è legato al piatto: se il piano mostrato ha
        cambiato orientamento (o misura, mentre è ruotato), le forme aperte si rigirano per restare dove sono sulla
        macchina. Non è una modifica del progetto: il file resta nelle coordinate della macchina.
        -> True se il disegno è stato rigirato."""
        from ..core import document as docmod

        p = self.profile
        docmod.set_door(p)
        before, now = getattr(self, "_plane_was", None), self._plane_state(p)
        self._plane_was = now
        from .. import camera_calib

        camera_calib.PLANE_ROT = now[0]
        cam = getattr(self, "camera", None)
        if cam is not None and hasattr(cam, "_target_load"):
            cam._target_load()  # 1.0: potenza dei dischi, velocità e margini sono di ogni macchina
        if cam is not None and before is not None and before[0] != now[0]:
            # la calibrazione della telecamera e la foto dal telefono valgono per il piano com'era
            had = cam.model is not None or getattr(cam, "phone_top", None) is not None
            cam.model, cam.saved, cam.phone_top, cam.phone_corners = None, None, None, None
            self.canvas.clear_camera()
            cam.update_state()
            if had:
                self.statusBar().showMessage(tr("Il piano ha cambiato orientamento: la calibrazione della telecamera "
                                                "va rifatta"), 12000)
        if (self.canvas.bed_x, self.canvas.bed_y) != (p.bed_x, p.bed_y):
            self.canvas.set_bed(p.bed_x, p.bed_y)
        self._machine_marks()
        if before is None or before == now or not (before[0] or now[0]):
            self.canvas.viewport().update()
            return False
        old = MachineProfile(bed_x=before[1], bed_y=before[2], view_rot=before[0])
        _, to_frame = docmod.plane_transforms(old)
        to_plane, _ = docmod.plane_transforms(p)
        tf = (to_frame or QTransform()) * (to_plane or QTransform())
        if tf.isIdentity():
            return False
        ed = self.editor
        dirty = ed.dirty
        ed._pending = None
        ed.doc.replane(tf)
        ed._hist = {}  # i passi di prima sono nelle coordinate del piano di prima: non si possono più annullare
        ed.dirty = dirty
        ed.history_changed.emit()
        ed.selection_changed.emit()
        ed.changed.emit()
        ed.dirty = dirty
        self._update_title()
        self.canvas.fit_bed()
        return True

    def _place_later(self, anchor_only):
        # più cambi prima che scatti il timer: basta che uno sia della partenza per rifare il lavoro
        if not self._place_timer.isActive():
            self._place_anchor_only = True
        self._place_anchor_only = self._place_anchor_only and anchor_only
        self._place_timer.start()

    def _placement_changed(self):
        """Partenza o punto di riferimento cambiati: rifà l'anteprima, così sul piano si vede dove inciderà."""
        if self.ctl.job_active or self.ctl.checking or getattr(self, "_job_is_external", False):
            return
        if not self.editor.doc.shapes:
            return
        mode = self.laser.start_from.currentData()
        anchor_only, self._place_anchor_only = self._place_anchor_only, False
        if anchor_only and mode == "absolute" and self.rotary_settings() is None:
            # 0.23.1 (Evoluzione2): con la partenza dal disegno il punto scelto non cambia il lavoro (serve a «Porta la
            # testa sul punto» e al rombo): niente lavoro da rifare, che con una foto voleva dire qualche secondo di
            # «Preparo il lavoro…» a ogni clic sui pallini. Si sposta solo il rombo
            self._update_anchor_marker()
            return
        if mode == "current" and self.canvas.head_pos() is None:
            self.statusBar().showMessage(tr("Partenza dalla posizione della testa: connetti la macchina per vedere "
                                            "dove inciderà"), 5000)
            return
        if self._photo_dots() > BIG_PHOTO_DOTS and not getattr(self, "_big_photo_ok", False):
            return  # foto enorme: l'anteprima la chiede la persona (Anteprima), non la faccio da sola
        self.build_job()
        names = [tr("in basso a sinistra"), tr("in basso al centro"), tr("in basso a destra"), tr("al centro a sinistra"),
                 tr("al centro"), tr("al centro a destra"), tr("in alto a sinistra"), tr("in alto al centro"),
                 tr("in alto a destra")]
        if mode != "absolute":
            where = tr("sulla testa") if mode == "current" else tr("sull'origine utente")
            self.statusBar().showMessage(tr("Il punto {0} del lavoro va {1}: l'anteprima mostra dove inciderà",
                                            names[self.laser.anchor.value], where), 6000)

    def _sync_axes(self):
        """Spunte «Inverti l'asse X/Y» del pannello Laser ↔ profilo della macchina, e verso dei jog."""
        p = self.profile
        self.ctl.axis_sign = p.axis_sign()
        self.ctl.axis_rot = p.rot()  # 0.19.3: le frecce seguono il piano come si vede
        self.ctl.air_cmds = p.air_cmds()
        self._machine_marks()
        lp = getattr(self, "laser", None)
        if lp is None or not hasattr(lp, "inv_x"):
            return
        for w, val in ((lp.inv_x, p.invert_x), (lp.inv_y, p.invert_y)):
            w.blockSignals(True)
            w.setChecked(bool(val))
            w.blockSignals(False)
        if hasattr(lp, "slow_travel"):  # 0.21.2
            ws = (lp.slow_travel, lp.travel_feed, lp.slow_approach)
            for w in ws:
                w.blockSignals(True)
            lp.slow_travel.setChecked(p.slow_travel is True)
            lp.slow_approach.setChecked(getattr(p, "slow_approach", False) is True)  # 0.23.9
            lp.travel_feed.setValue(float(p.approach_speed() or p.travel_feed or 3000.0))
            lp.travel_feed.setEnabled(p.slow_travel is True or getattr(p, "slow_approach", False) is True)
            for w in ws:
                w.blockSignals(False)

    def set_slow_travel(self, on=None, feed=None):
        """0.21.2: «Spostamenti a vuoto più lenti» del pannello Laser: si salva nel profilo della macchina e rifà
        l'anteprima del lavoro. Durante il lavoro non cambia niente."""
        lp = self.laser
        if self.ctl.job_active or self.ctl.checking:
            self._sync_axes()
            return
        p = self.profile
        on = lp.slow_travel.isChecked() if on is None else bool(on)
        near = lp.slow_approach.isChecked()  # 0.23.9: solo l'avvicinamento al disegno
        feed = lp.travel_feed.value() if feed is None else float(feed)
        if p.slow_travel is on and p.slow_approach is near and abs(float(p.travel_feed) - feed) < 0.5:
            return
        p.slow_travel, p.slow_approach, p.travel_feed = on, near, feed
        p.approach_note = False  # 0.25.2: ci ha messo mano la persona: non serve più dirglielo
        try:
            p.save()
        except OSError:
            pass
        self._sync_axes()
        if on:
            msg = tr("Spostamenti a vuoto a {0:g} mm/min nel lavoro e nel Contorno", p.travel_speed())
        elif near:
            msg = tr("Avvicinamento al disegno a {0:g} mm/min; dentro il lavoro spostamenti veloci", p.approach_speed())
        else:
            msg = tr("Spostamenti a vuoto alla velocità massima della macchina")
        self.statusBar().showMessage(msg, 6000)
        if self.job is not None and not getattr(self, "_job_is_external", False):
            self.build_job()

    def _approach_da_dire(self):
        """0.25.2: l'«Avvicinamento lento» si è acceso da solo su questa macchina e la persona non lo sa ancora?"""
        p = self.profile
        return p.approach_note is True and p.slow_approach is True and p.slow_travel is not True

    def _approach_detto(self, tieni):
        """La persona l'ha letto e ha avviato: non si ripete più. tieni=False: l'ha tolto. -> resta acceso?"""
        p = self.profile
        p.approach_note, p.slow_approach = False, bool(tieni)
        try:
            p.save()
        except OSError:
            pass
        self._sync_axes()
        return bool(tieni)

    def set_axis_inverted(self, axis, on):
        """Spunta «Inverti l'asse»: si salva nel profilo della macchina e rifà l'anteprima del lavoro."""
        if self.ctl.job_active or self.ctl.checking:
            self._sync_axes()
            return
        setattr(self.profile, "invert_x" if axis == "x" else "invert_y", bool(on))
        # scelta a mano: quell'asse è deciso, l'homing non lo ricalcola più
        if axis == "x":
            self.profile.tested_x = True
        else:
            self.profile.tested_y = True
        self.profile.axes_tested = self.profile.tested_x and self.profile.tested_y
        try:
            self.profile.save()
        except OSError:
            pass
        self._sync_axes()
        self.statusBar().showMessage(tr("Asse {0} {1}: vale da subito per jog, posizione della testa e lavori",
                                        axis.upper(), tr("invertito") if on else tr("normale")), 6000)
        if self.job is not None and not getattr(self, "_job_is_external", False):
            self.build_job()

    def work_origin_on_bed(self):
        wx, wy = self.ctl.wco
        return self.profile.to_bed(wx, wy)

    def design_bounds(self):
        """Ingombro del disegno che verrà inciso (solo la selezione se «Solo gli oggetti selezionati»)."""
        from .editor import TOOL_LAYER

        if self.laser.only_sel.isChecked() and self.editor.selection:
            shapes = list(self.editor.selection)
        else:
            shapes = list(self.editor.doc.shapes)
        shapes = [s for s in shapes if not s.hidden and getattr(s, "layer", 0) != TOOL_LAYER
                  and self.editor.doc.layer(s.layer).output]
        return self.editor.doc.bounds(shapes) if shapes else None

    def goto_anchor(self, *_):
        """Porta la testa (laser spento) sul punto del disegno scelto con i 9 pallini, com'è disegnato sul piano."""
        b = self.design_bounds()
        if b is None or b.isNull():
            self.statusBar().showMessage(tr("Non c'è niente da incidere: disegna o importa qualcosa"), 5000)
            return None
        names = [tr("in basso a sinistra"), tr("in basso al centro"), tr("in basso a destra"), tr("al centro a sinistra"),
                 tr("al centro"), tr("al centro a destra"), tr("in alto a sinistra"), tr("in alto al centro"),
                 tr("in alto a destra")]
        a = self.laser.anchor.value
        if self.laser.start_from.currentData() == "origin":
            # con «Origine utente» il punto scelto del lavoro cade sull'origine, non dove il disegno è disegnato:
            # la testa va lì, dove inciderà davvero (lo stesso posto del rombo magenta)
            ox, oy = self.work_origin_on_bed()
            x = min(max(ox, 0.0), self.profile.bed_x)
            y = min(max(oy, 0.0), self.profile.bed_y)
            if not self.ctl.connected:
                self.statusBar().showMessage(tr("Connetti la macchina per muovere la testa"), 3000)
                return (x, y)
            self.goto_bed(x, y)
            self.statusBar().showMessage(tr("La testa va sull'origine utente: lì cade il punto {0} del lavoro "
                                            "({1:.1f}, {2:.1f} mm)", names[a], x, y), 8000)
            return (x, y)
        p = geom.rect_anchor(b, a)
        x = min(max(p.x(), 0.0), self.profile.bed_x)
        y = min(max(p.y(), 0.0), self.profile.bed_y)
        if not self.ctl.connected:
            self.statusBar().showMessage(tr("Connetti la macchina per muovere la testa"), 3000)
            return (x, y)
        self.goto_bed(x, y)
        msg = tr("La testa va sul punto {0} del disegno ({1:.1f}, {2:.1f} mm)", names[a], x, y)
        if (x, y) != (p.x(), p.y()):
            msg += " · " + tr("il punto era fuori dal piano: mi fermo al bordo")
        self.statusBar().showMessage(msg, 8000)
        return (x, y)

    # ================================================================ 0.20.0: camera della testa
    def head_camera_window(self):
        """Laser → Telecamere → Vista della testa…: apre la vista della testa (o le impostazioni se non ne è scelta una)."""
        card_ = self.camera.head
        if card_.src is None:
            self.head_camera_setup()
            self.statusBar().showMessage(tr("Scegli la camera della testa in Impostazioni → Camera della testa…"), 8000)
            return None
        return card_.open_window()

    def zones_dialog(self, select=None):
        """0.23.9: Laser (o Impostazioni) → Zone vietate alla testa…"""
        from . import zone_ui

        return zone_ui.apri(self, select)

    def camera_calibration(self, area=None):
        """0.23.9: Laser (o Impostazioni) → Calibrazione delle telecamere…: le due camere in una finestra sola."""
        from . import dialogs_calibrazione

        return dialogs_calibrazione.apri(self, area)

    def head_camera_setup(self):
        """0.20.0: Impostazioni → Camera della testa…: scelta della telecamera, stato e calibrazione. Il riquadro è lo
        stesso oggetto che tiene aperta la camera (camera_panel.head): la finestra lo ospita e resta viva."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout

        dlg = getattr(self, "_head_setup_dlg", None)
        if dlg is None:
            dlg = QDialog(self)
            dlg.setWindowTitle(tr("Camera della testa"))
            dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
            dlg.setMinimumWidth(460)
            lay = QVBoxLayout(dlg)
            lay.addWidget(self.camera.head)
            self.camera.head.show()
            bb = QDialogButtonBox(QDialogButtonBox.Close)
            bb.rejected.connect(dlg.close)
            lay.addWidget(bb)
            self._head_setup_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def head_here(self, what):
        """Menu del tasto destro: laser o camera della testa nel punto del clic."""
        p = getattr(self.canvas, "cursor_bed", None)
        if p is None:
            return None
        card_ = self.camera.head
        return card_.laser_to(p.x(), p.y()) if what == "laser" else card_.camera_to(p.x(), p.y())

    # ================================================================ 0.25.1: puntatore rosso a croce (in prova)
    def pointer_dialog(self):
        from . import puntatore_ui

        return puntatore_ui.apri(self)

    def pointer_ready(self):
        """Funzioni in prova sbloccate e scarto della croce misurato."""
        from .. import admin
        from . import puntatore_ui

        return admin.unlocked(self.qs) and puntatore_ui.scarto(self.profile) is not None

    def pointer_visible(self):
        from .. import admin

        self.acts["pointer"].setVisible(admin.unlocked(self.qs))
        for k in ("laser_on_cross", "cross_here"):
            self.acts[k].setVisible(self.pointer_ready())

    def laser_on_cross(self):
        from . import puntatore_ui

        return puntatore_ui.laser_sulla_croce(self)

    def cross_here(self):
        """Menu del tasto destro: la croce rossa nel punto del clic."""
        from . import puntatore_ui

        p = getattr(self.canvas, "cursor_bed", None)
        return None if p is None else puntatore_ui.croce_qui(self, p.x(), p.y())

    def goto_bed(self, x, y):
        """-> True se il movimento è partito."""
        if not self.ctl.connected:
            self.statusBar().showMessage(tr("Connetti la macchina per muovere la testa"), 3000)
            return False
        if self.ctl.job_active or self.ctl.checking:
            return False
        from . import area_gate

        if not area_gate.ready(self, self, "spostamento della testa"):  # 0.25.0
            return False
        x = min(max(x, 0.0), self.profile.bed_x)
        y = min(max(y, 0.0), self.profile.bed_y)
        mx, my = self.profile.to_machine(x, y)
        v, lento = max(self.move.feed.value(), 3000), self.profile.approach_speed()
        self.ctl.goto_machine(mx, my, min(v, lento) if lento else v)  # 1.0: anche qui vale la velocità scelta
        return True

    def head_to_selection(self, anchor):
        b = self.editor.selection_bounds()
        if b.isNull():
            return
        p = geom.rect_anchor(b, anchor)
        self.goto_bed(p.x(), p.y())

    # ================================================================ lavoro
    def job_options(self):
        lp = self.laser
        mode = lp.start_from.currentData()
        head = self.canvas.head_pos()
        opts = gcode.JobOptions(start_from=mode, anchor=lp.anchor.value, anchor_all=lp.anchor_all.isChecked(),
                                current_pos=(head.x(), head.y()) if head is not None else (0.0, 0.0),
                                work_origin=self.work_origin_on_bed(), laser_cmd="M4",
                                no_g55=bool(getattr(self.profile, "no_g55", False)), g54_offset=self.ctl.wco,
                                finish=self._finish_mode(),
                                optimize=lp.optimize.isChecked(), inner_first=lp.optimize.isChecked(),
                                only_ids={s.id for s in self.editor.selection} if lp.only_sel.isChecked() else None,
                                name=self.editor.doc.name, rotary=self.rotary_settings())
        return opts

    def _niente_selezionato(self):
        """«Solo gli oggetti selezionati» acceso e niente selezionato: non c'è niente da fare."""
        only = getattr(self.laser, "only_sel", None)
        return bool(only is not None and only.isChecked() and not self.editor.selection)

    def _testo_niente_selezionato(self):
        return tr("Niente di selezionato: seleziona gli oggetti da incidere oppure togli la spunta «Solo gli oggetti "
                  "selezionati».")

    def _finish_mode(self):
        """Che cosa fa la testa a fine lavoro: "park" (0.23.18) se è spuntato «va al parcheggio» e il profilo ha un
        parcheggio; altrimenti come sempre: "origin" o "stay"."""
        lp = self.laser
        park = getattr(lp, "finish_park", None)
        if park is not None and park.isChecked() and self.profile.park_point() is not None:
            return "park"
        return "origin" if lp.finish_origin.isChecked() else "stay"

    def _k40_attiva(self):
        """0.22.7: K40 collegata (funzione in prova). 0.23.3: il ritorno a fine lavoro vale di nuovo anche per la K40
        (era tolto per il rapporto C71A, quando la posizione si perdeva; dalla 0.22.8 la posizione è giusta)."""
        return bool(getattr(self.profile, "k40_board", "")) or self.ctl.port == K40_PORT

    def rotary_settings(self):
        """Impostazioni del rotativo (None se spento): restano nelle preferenze, non nel progetto."""
        qs = self.qs
        if qs.value("rotary_on", "false") not in (True, "true"):
            return None
        axis = "Z" if str(qs.value("rotary_axis", "Y")) == "Z" and getattr(self.profile, "z_motor", False) else "Y"
        return {"kind": qs.value("rotary_kind", "roller"), "mm_per_rev": float(qs.value("rotary_mm_rev", 100.0)),
                "roller_d": float(qs.value("rotary_roller_d", 25.0)), "object_d": float(qs.value("rotary_object_d", 70.0)),
                "axis": axis, "invert": qs.value("rotary_invert", "false") in (True, "true")}

    def rotary_on_z(self):
        r = self.rotary_settings()
        return bool(r) and r.get("axis") == "Z"

    def _board_num(self, n):
        try:
            return float(self.ctl.board_settings.get(n))
        except (TypeError, ValueError):
            return None

    def _home_guard(self):
        """0.22.6: con il rotativo sulla Z e l'homing acceso ($22=1) l'homing può far girare il mandrino fino
        all'allarme: si chiede prima. Ritorna True se l'homing può partire."""
        n22 = self._board_num(22)  # non letto = non si sa: si chiede lo stesso
        if not self.rotary_on_z() or (n22 is not None and n22 < 1):
            return True
        from .dialogs_rotary import ask

        return ask(self, tr("Homing con il rotativo sulla Z"),
                   tr("Il rotativo è sul motore della Z: durante l'homing il mandrino potrebbe girare fino "
                      "all'allarme.<br>Fai l'homing lo stesso?"), (tr("Fai l'homing"), tr("Annulla"))) == 0

    def rotary_z_problems(self, job):
        """0.22.6: controlli del rotativo sulla Z prima di partire. Ritorna (bloccanti, avvisi)."""
        block, warn = [], []
        if getattr(job, "rotary_axis", "") != "Z":
            return block, warn
        if not getattr(self, "rotary_z_tested", False):
            block.append(tr("Rotativo sulla Z: prima fai «Prova: un giro» (Laser → Rotativo) con la macchina "
                            "collegata. Serve anche a vedere che l'interruttore sia su «Rotary»."))
        z102 = self._board_num(102)
        saved = self.qs.value("rotary_z_102", None)
        try:
            saved = float(saved) if saved not in (None, "") else None
        except (TypeError, ValueError):
            saved = None
        if z102 is None:
            block.append(tr("Rotativo sulla Z: non ho le impostazioni della scheda ($$). Scollega e ricollega la "
                            "macchina, poi riprova."))
        elif saved is None or abs(z102 - saved) > 1e-3:
            block.append(tr("Rotativo sulla Z: le impostazioni della scheda sono cambiate dalla taratura (passi della "
                            "Z, $102 = {0:g}): rifai «Prova: un giro».", z102))
        if (self._board_num(20) or 0) >= 1:
            warn.append(tr("Rotativo sulla Z: i limiti software sono accesi ($20=1): se il giro è più lungo della corsa "
                           "della Z ($132) la scheda si ferma in allarme"))
        z_rate = self._board_num(112)
        feeds = [float(t[1:]) for l in job.lines if l.startswith("G1")  # ogni tratto può essere lungo il giro
                 for t in l.split() if t[:1] == "F" and t[1:].replace(".", "", 1).isdigit()]
        if z_rate and feeds and max(feeds) > z_rate * 1.01:
            warn.append(tr("Rotativo sulla Z: la scheda muove la Z al massimo a {0:g} mm/min ($112), il lavoro chiede "
                           "fino a {1:g}: i tratti lungo il giro andranno più piano (e più scuri)", z_rate, max(feeds)))
        return block, warn

    def rotary_dialog(self, *_):
        from .dialogs_rotary import RotaryDialog

        RotaryDialog(self).exec()
        self.update_rotary_state()

    def update_rotary_state(self):
        r = self.rotary_settings()
        rz = bool(r) and r.get("axis") == "Z"
        self.ctl.rotary_z = rz
        # 0.23.3: senso di rotazione invertito. Frecce, joystick e «Prova: un giro» muovono il rotativo nel verso del
        # disegno (il lavoro e il contorno lo prendono dal segno del fattore, gcode.rotary_scale)
        self.ctl.rotary_sign = -1.0 if r and r.get("invert") else 1.0
        self.ctl.rotary_y = bool(r) and not rz
        if not rz:
            self.rotary_z_tested = False
        if hasattr(self, "sb_rotary"):
            self.sb_rotary.setVisible(r is not None)
            self.sb_rotary.setText(tr("⟳ Rotativo sulla Z") if rz else tr("⟳ Rotativo attivo"))
            self.sb_rotary.setToolTip(tr("Il motore della Z comanda il rotativo (autofocus e frecce della Z spenti). "
                                         "Clic per le impostazioni") if rz
                                      else tr("L'asse Y comanda il rotativo. Clic per le impostazioni"))
        if hasattr(self, "move") and hasattr(self.move, "_z_visible"):
            self.move._z_visible()
        a = self.acts.get("rotary")
        if a is not None:
            a.setChecked(r is not None)
        if getattr(self, "banco", None) is not None:
            self.banco.flow.refresh()

    def build_job(self, show=True, compact=False):
        """Genera il G-code; se show mostra l'anteprima sul piano e il riepilogo.
        compact: foto con punti molto fitti unite in tratti più lunghi dove la porta non ce la farebbe (0.17.2)."""
        opts = self.job_options()
        opts.compact_raster = bool(compact)
        if opts.start_from == "current" and self.canvas.head_pos() is None:
            QMessageBox.information(self, tr("Posizione attuale"), tr("Per partire dalla posizione attuale la macchina deve "
                                    "essere connessa (FreeLaserCut deve sapere dov'è la testa)."))
            return None
        dots = self._photo_dots()
        if dots > BIG_PHOTO_DOTS and not getattr(self, "_big_photo_ok", False):
            r = QMessageBox.question(self, tr("Foto molto grande"), tr(
                "Le foto da incidere sono {0:.1f} milioni di punti: preparare il lavoro richiede tempo e molta memoria, "
                "e l'incisione dura ore.\n\nDi solito conviene rimpicciolire la foto o abbassare la risoluzione "
                "(punti per pollice) nel livello. Preparare comunque il lavoro?", dots / 1e6))
            if r != QMessageBox.Yes:
                return None
            self._big_photo_ok = True  # fino alla prossima modifica del disegno
        # 0.23.18: se niente è cambiato dall'ultima preparazione (impronta di disegno, livelli, foto, macchina, opzioni,
        # testo variabile: core/riuso) si riusa quel lavoro, in copia. Con qualunque dubbio si prepara da capo
        mem = self._riuso
        chiave = mem.calcola(self.editor.doc, self.profile, opts) if self.acts["job_reuse"].isChecked() else None
        tenuto = mem.prendi(chiave)
        if tenuto is not None:
            job, pv, pv_off = tenuto
            if riuso.in_prova():  # prove automatiche: il lavoro riusato deve essere identico a uno preparato adesso
                self._riuso_confronta(job, pv, pv_off, opts)
        else:
            prepared = self._prepare_job(opts, dots)
            if prepared is None:
                return None
            job, pv, pv_off = prepared
            # si tiene solo se l'impronta è la stessa di prima della preparazione: mentre si prepara la finestra
            # resta viva (avanzamento, Annulla) e un dato potrebbe essere cambiato sotto
            if chiave is not None and mem.calcola(self.editor.doc, self.profile, opts) == chiave:
                mem.tieni(chiave, job, pv, pv_off, job.gen_ms)
            else:
                mem.tieni(None, job, pv, pv_off)
        self.job, self.job_preview, self.job_preview_off = job, pv, pv_off
        # 0.23.10: come parte il lavoro, per mostrare sempre il percorso vero con le zone vietate (zone_ui.reale)
        job.zone_assoluto, job.zone_rotativo = opts.start_from == "absolute", bool(opts.rotary)
        if show:
            # durante un lavoro sul piano resta il percorso del lavoro in corso (si può preparare un altro piano
            # e guardarne l'anteprima, ma il segno arancione sulla tela è quello che il laser sta facendo)
            busy = (self.ctl.job_active or self.ctl.checking) and self._job_plate is not None \
                and self._job_plate != self.editor.doc.plate.uid
            if not busy:
                # 0.23.9 (rapporto 750D: «gli oggetti vengono mostrati con un offset»): con la partenza dalla testa
                # o dall'origine utente l'anteprima sta dove il laser inciderà, non sopra il disegno. Sembrava una
                # copia sbagliata degli oggetti: ora ha il suo cartellino
                note = "" if opts.start_from == "absolute" else tr("qui verrà inciso")
                self.mostra_anteprima(job, pv, pv_off, note)
            self.laser.show_job(job, self.profile)
            if not busy:
                self._update_anchor_marker(opts)
        return job

    def _prepare_job(self, opts, dots=0.0):
        """Prepara davvero il lavoro (gcode.generate) -> (lavoro, anteprima, scarto dell'anteprima), oppure None se
        annullato o se la memoria non basta (già detto alla persona)."""
        # 0.19.2: un lavoro lungo non blocca più la finestra: avanzamento e Annulla dopo un attimo (vedi ui/busy.py)
        from . import busy as _busy

        work = _busy.start(self, tr("Preparo il lavoro…"))
        tick = work.tick if work is not None else None
        no_memory = False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            job, pv, pv_off = self._generate_job(opts, tick)
        except _busy.Cancelled:
            self.statusBar().showMessage(tr("Preparazione del lavoro annullata"), 6000)
            return None  # il lavoro di prima (self.job) resta com'era
        except MemoryError:
            # 0.23.12 (rapporto di Marcello, 1306): una foto enorme finiva la memoria e il programma dava un errore
            # che non diceva cosa fare. Il lavoro di prima resta com'era
            no_memory = True
        finally:
            QApplication.restoreOverrideCursor()
            if work is not None:
                work.close()
        if no_memory:
            self._riuso.butta()  # 0.23.18: anche il lavoro tenuto da parte lascia la memoria
            self._job_no_memory(dots)
            return None
        return job, pv, pv_off

    def _generate_job(self, opts, tick=None):
        """gcode.generate con la sua anteprima -> (lavoro, anteprima, scarto dell'anteprima). Senza finestre."""
        job = gcode.generate(self.editor.doc, self.profile, opts, tick=tick)
        if opts.rotary:  # anteprima: il disegno com'è sul piano, non l'asse Y scalato del rotativo
            from dataclasses import replace as _dc_replace

            flat = gcode.generate(self.editor.doc, self.profile, _dc_replace(opts, rotary=None), tick=tick)
            pv, pv_off = flat.preview, flat.out_to_bed  # spostamento della SUA anteprima (con Y invertito cambia)
        else:
            pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=self.profile)
            pv_off = job.out_to_bed
        return job, pv, pv_off

    def _riuso_confronta(self, job, pv, pv_off, opts):
        """Solo nelle prove automatiche (FLC_PROVA_RIUSO=1): il lavoro riusato contro uno preparato adesso da zero.
        Una differenza qualsiasi (righe, avvisi, ingombri, tempi, anteprima) fa fallire la prova."""
        riuso.conta_confronto()
        fresco, pv_f, off_f = self._generate_job(opts)
        diff = riuso.differenze(job, fresco)
        if not diff and pv is not job.preview:
            diff = riuso.differenze(pv, pv_f)
        if not diff and tuple(pv_off) != tuple(off_f):
            diff = [f"scarto dell'anteprima: {tuple(pv_off)} / {tuple(off_f)}"]
        if diff:
            riuso.segnala_diverso("build_job", diff)

    def _set_job_reuse(self, on):
        self.qs.setValue("job_reuse", "true" if on else "false")
        if not on:
            self._riuso.butta()

    def anchor_point(self, opts=None):
        """Dove finisce sul piano il punto scelto con i 9 pallini: sul disegno (assolute), sulla testa o sull'origine."""
        opts = opts or self.job_options()
        if opts.start_from == "current":
            return opts.current_pos
        if opts.start_from == "origin":
            return tuple(opts.work_origin)
        b = self.design_bounds()
        if b is None or b.isNull():
            return None
        p = geom.rect_anchor(b, self.laser.anchor.value)
        return (p.x(), p.y())

    def _update_anchor_marker(self, opts=None):
        pt = self.anchor_point(opts)
        if pt is None:
            self.canvas.set_anchor_marker(None, None)
            return
        mode = (opts or self.job_options()).start_from
        label = {"current": tr("partenza: sulla testa"), "origin": tr("partenza: origine utente")}.get(
            mode, tr("punto scelto del disegno"))
        self.canvas.set_anchor_marker(pt[0], pt[1], label)
        # partenza dalla testa: se poi la testa si sposta (frecce, «Porta la testa qui»), anteprima e rombo la seguono
        self._anchor_head = tuple(pt) if mode == "current" else None

    def _job_no_memory(self, dots):
        """0.23.12: la memoria del computer non è bastata a preparare il lavoro. Dice perché e cosa fare."""
        import gc

        gc.collect()
        self._big_photo_ok = False
        if dots >= 1e6:
            text = tr("La memoria del computer non basta per preparare questo lavoro: le foto da incidere sono {0:.1f} "
                      "milioni di punti.\n\nRimpicciolisci la foto o abbassa la risoluzione (punti per pollice) nel "
                      "livello, poi riprova.", dots / 1e6)
        else:
            text = tr("La memoria del computer non basta per preparare questo lavoro.\n\nChiudi gli altri programmi "
                      "aperti e riprova; se succede ancora, dividi il disegno in più lavori.")
        self.last_no_memory = text
        self.statusBar().showMessage(tr("Lavoro non preparato: memoria insufficiente"), 10000)
        if not os.environ.get("FLC_NO_DIALOGS"):
            QMessageBox.warning(self, tr("Memoria insufficiente"), text)

    def _photo_dots(self):
        """Punti che il laser farà sulle foto (livelli Immagine con uscita attiva)."""
        doc = self.editor.doc
        n = 0.0
        for s in doc.shapes:
            if s.hidden:
                continue
            for leaf, tf in s.leaves():
                if not isinstance(leaf, ImageShape) or leaf.hidden:
                    continue
                cs = doc.layer(leaf.layer)
                if cs.mode != "image" or not cs.output:
                    continue
                step = 25.4 / max(cs.dpi, 10.0)
                r = tf.map(leaf.photo_path()).boundingRect()  # 0.20.6: come la griglia del G-code
                n += (r.width() / step) * (r.height() / step)
        return n

    def calibrazione_in_corso(self):
        """Una procedura delle telecamere sta usando la testa (del piano: AutoCam e i giri dell'Autocalibrazione;
        della testa: la griglia, il controllo, l'allineamento, la foto a mosaico)."""
        cam = getattr(self, "camera", None)
        head = getattr(cam, "head", None)
        return bool(getattr(cam, "autocam", None) is not None or (head is not None and head.busy()))

    def _ferma_per_calibrazione(self):
        """True (e lo dice in basso) se una calibrazione sta usando la testa: adesso non deve partire niente."""
        if not self.calibrazione_in_corso():
            return False
        self.statusBar().showMessage(tr("C'è una calibrazione in corso: aspetta che finisca, o fermala."), 8000)
        return True

    def preflight(self, job):
        """Controlli prima di partire. Ritorna (bloccanti, avvisi)."""
        block, warn = [], []
        st = self.ctl.last_status.get("state")
        if self.calibrazione_in_corso():
            # 0.23.19: fra uno spostamento e l'altro di una calibrazione la macchina è «ferma» e il lavoro partiva
            block.append(tr("C'è una calibrazione in corso: aspetta che finisca, o fermala."))
        if not self.ctl.connected:
            block.append(tr("La macchina non è connessa."))
        if st == "Alarm":
            block.append(tr("La macchina è in allarme: sblocca o fai l'homing."))
        elif st in ("Run", "Jog", "Hold", "Door", "Home") and self.ctl.connected:
            block.append(tr("La macchina non è ferma (contorno, spostamento o pausa in corso): aspetta che si fermi, poi "
                            "riprova."))
        if job is not None and getattr(job, "refused", ""):
            block.append(job.refused)  # 0.22.6: il lavoro non si è preparato, e il motivo è questo
        elif job is None or not job.lines or job.bounds is None:
            block.append(tr("Il lavoro è vuoto: nessuna forma su livelli con uscita attiva."))
        else:
            # 0.23.7: il blocco «esce dall'area di lavoro» si decide dal campo del lavoro (job.out_of_area). Prima si
            # cercavano le parole italiane dentro l'avviso, che è tradotto: in inglese, tedesco, spagnolo, francese e
            # portoghese restava un semplice avviso e il lavoro si poteva avviare
            out = getattr(job, "out_of_area", "") or ""
            for w in job.warnings:
                # (le parole italiane restano valide per i lavori che non hanno il campo: moduli aggiuntivi, prove)
                (block if (out and w == out) or "esce dall'area" in w else warn).append(w)
            if out and out not in block:
                block.append(out)
            lim = self._soft_limit_problem(job)
            if lim and not out and not any("esce dall'area" in w for w in job.warnings):
                block.append(lim)
        lost = self._lost_after_reboot()
        if lost and self._lost_blocks():
            block.append(lost)  # 0.23.18: dopo un riavvio da sola la posizione non è garantita
        elif lost:
            warn.append(tr("La scheda si è riavviata da sola dopo l'homing: il lavoro parte dalla testa o dall'origine "
                           "scelta, controlla con il Contorno dove si trova."))
        elif job is not None and self.laser.start_from.currentData() == "absolute" and not self.ctl.homed and self.profile.homing:
            warn.append(tr("Non hai fatto l'homing in questa sessione: la posizione sul piano potrebbe non corrispondere."))
        n = self._doppie_da_incidere() if job is not None and job.lines else 0
        if n:
            warn.append(tr("{0} forme sono identiche ad altre dello stesso livello e stanno una sopra l'altra: verranno "
                           "incise due volte. Se non lo vuoi: Modifica → Elimina duplicati (Alt+D).", n))
        if not self.profile.laser_mode:
            warn.append(tr("La modalità laser della scheda è disattivata ($32=0): attivala nella scheda Macchina."))
        if job is not None and job.lines:
            rb, rw = self.rotary_z_problems(job)
            block += rb
            warn += rw
        return block, warn

    def _doppie_da_incidere(self):
        """0.25.1 (rapporto 4A91, «passate a 1 ma ne fa due»): quante forme da incidere ne ripetono un'altra, uguale,
        nello stesso posto e sullo stesso livello. Su livelli diversi è voluto (riempimento e contorno); nei
        riempimenti due forme uguali non fanno due passate."""
        from .editor import TOOL_LAYER

        doc = self.editor.doc
        scelte = self.editor.selection if self.laser.only_sel.isChecked() else doc.shapes
        per = {}
        for s in scelte:
            if s.hidden or isinstance(s, ImageShape):
                continue
            # di un gruppo contano i livelli delle forme che ha dentro, non il suo
            suoi = tuple(leaf.layer for leaf, _tf in s.leaves() if not isinstance(leaf, ImageShape))
            if any(k != TOOL_LAYER and doc.layer(k).output and doc.layer(k).mode == "line" for k in set(suoi)):
                per.setdefault(suoi, []).append(s)
        if sum(map(len, per.values())) > DOPPIE_MAX:
            return 0  # disegno enorme: il controllo non deve far aspettare l'avvio
        return sum(len(ops.find_duplicates(v)) for v in per.values() if len(v) > 1)

    def _lost_after_reboot(self):
        """0.23.18 (riavvii da soli del Falcon A1 di Roberto C., rapporto 7DE2): la scheda si è riavviata senza che lo
        chiedessimo dopo l'homing di questo collegamento, su una macchina con l'homing. Ritorna il messaggio, o ""."""
        if not (self.ctl.connected and getattr(self.ctl, "lost_after_reboot", False) and self.profile.homing):
            return ""
        return tr("La scheda si è riavviata da sola dopo l'homing: la posizione della testa non è più sicura. Fai "
                  "l'homing, poi riprova.")

    def _lost_blocks(self):
        """0.23.18: il riavvio blocca solo con la partenza dalle coordinate della macchina (lì conta lo zero). Dalla testa
        o dall'origine scelta conta dov'è la testa: solo un avviso."""
        return self.laser.start_from.currentData() == "absolute"

    def _ask_home_after_reboot(self, title, text):
        """0.23.18: il messaggio del blocco con il pulsante «Homing» (lo stesso del menu Laser)."""
        self._home_block_text = text  # per le prove e per il rapporto
        self.statusBar().showMessage(text.lstrip("• "), 10000)
        if os.environ.get("FLC_NO_DIALOGS"):
            return False
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        home = box.addButton(tr("Homing"), QMessageBox.AcceptRole)
        box.addButton(tr("Annulla"), QMessageBox.RejectRole)
        box.setDefaultButton(home)
        box.exec()
        if box.clickedButton() is home:
            self.home_user()
            return True
        return False

    def _soft_limit_problem(self, job):
        """Con i limiti software attivi ($20=1) la scheda accetta solo la corsa $130×$131 letta da lei:
        se il lavoro ci esce, GRBL va in allarme 2. Ritorna il messaggio, oppure None."""
        lim = self.ctl.soft_limits() if self.ctl.connected else None
        if lim is None or job is None:
            return None
        tx, ty = lim
        box = None
        pv = getattr(job, "preview", None)
        segs = getattr(pv, "segs", None)
        if segs is not None and len(segs):
            ox, oy = job.out_to_bed
            xs = (float(min(segs[:, 0].min(), segs[:, 2].min())) + ox, float(max(segs[:, 0].max(), segs[:, 2].max())) + ox)
            ys = (float(min(segs[:, 1].min(), segs[:, 3].min())) + oy, float(max(segs[:, 1].max(), segs[:, 3].max())) + oy)
            box = (xs[0], ys[0], xs[1], ys[1])
        elif job.motion_bounds is not None:
            m = job.motion_bounds
            box = (m.left(), m.top(), m.right(), m.bottom())
        if box is None:
            return None
        if getattr(job, "rotary_axis", "") == "Z":
            # 0.22.6: con il rotativo sulla Z la Y della macchina non si muove (il giro lo fa la Z): della Y conta solo
            # dov'è la testa adesso
            box = (box[0], job.rotary_ref[1], box[2], job.rotary_ref[1])
        neg = self.profile.negative_space
        if neg is None:
            neg = self.ctl.negative_space
        # angoli del lavoro (coordinate del piano) → coordinate macchina, con assi invertiti e coordinate negative
        prof = self.profile
        if prof.negative_space is None and neg is not None:
            import copy

            prof = copy.copy(prof)
            prof.negative_space = neg
        corners = [prof.to_machine(x, y) for x in (box[0], box[2]) for y in (box[1], box[3])]
        x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners)
        y0, y1 = min(c[1] for c in corners), max(c[1] for c in corners)
        from ..profile import neg_axes

        nx, ny = neg_axes(neg)  # coordinate macchina negative: la scheda accetta -$130..0, asse per asse
        lo, hi = (-tx if nx else 0.0, -ty if ny else 0.0), (0.0 if nx else tx, 0.0 if ny else ty)
        eps = 0.01
        if x0 < lo[0] - eps or y0 < lo[1] - eps or x1 > hi[0] + eps or y1 > hi[1] + eps:
            return tr("La scheda ha i limiti software attivi ($20=1) e accetta solo {0:g} × {1:g} mm ($130/$131): "
                      "il lavoro ne esce e la macchina andrebbe in allarme. Sposta il disegno o l'origine.", tx, ty)
        return None

    def start_job(self, job=None):
        if self.ctl.job_active or self.ctl.checking:
            return
        self.ore.avvisa_prima()  # 0.23.15: un promemoria di manutenzione scaduto si dice qui; il lavoro parte comunque
        if not isinstance(job, gcode.GcodeJob):
            self._job_is_external = False
        # il piano che verrà inciso (un G-code esterno o una prova non vengono da un piano)
        plate = None if isinstance(job, gcode.GcodeJob) else self.editor.doc.plate.uid
        if plate is not None and self._niente_selezionato():
            # 0.23.19 (Daniel): prima l'avviso parlava di livelli senza uscita, che non era il motivo
            QMessageBox.warning(self, tr("Non posso avviare il lavoro"), self._testo_niente_selezionato())
            return
        from . import area_gate

        if not area_gate.ready(self, self, "Avvio"):  # 0.25.0: prima di preparare il lavoro, che dipende dall'area
            return
        job = job if isinstance(job, gcode.GcodeJob) else self.build_job()
        if job is None:
            return
        scelta = self._chiedi_ripresa(job) if self._interrupted is not None and self.ctl.connected else "capo"
        if scelta == "riprendi":
            self.resume_job()
            return
        if scelta == "annulla":
            return
        if (getattr(job, "rotary_axis", "") == "Z" and self.ctl.connected
                and time.time() - getattr(self, "_rz_settings_t", 0.0) > 3.0):
            # 0.22.6: i passi della Z si rileggono adesso dalla scheda (possono essere cambiati da un altro programma)
            self._reread_settings(lambda: self.start_job(job if plate is None else None))
            return
        block, warn = self.preflight(job)
        if not block and not self._zone_dopo_calibrazione(job):  # 0.23.19
            return
        if block:
            lost = self._lost_after_reboot()
            if lost and lost in block:
                self._ask_home_after_reboot(tr("Non posso avviare il lavoro"), "\n".join("• " + b for b in block))
                return
            QMessageBox.warning(self, tr("Non posso avviare il lavoro"), "\n".join("• " + b for b in block))
            return
        b = job.bounds
        baud = self.ctl.stream_baud(self.profile.baud)
        choppy = job.choppy(baud)
        # 0.17.2: foto troppo fitte per la porta a quella velocità. Si può compattare solo un lavoro fatto dal disegno
        can_compact = bool(choppy) and plate is not None and not job.compacted
        stream = ""
        if choppy:
            stream = "".join("⚠ " + choppy_text(c) + "<br>" for c in choppy)
            if can_compact:
                stream += tr("<br><b>Compatta</b> unisce i punti vicini con la stessa potenza in tratti più lunghi: meno "
                             "comandi, stessi toni, i dettagli più fini un po' meno netti lungo la riga.<br>Se preferisci "
                             "non compattare: annulla e abbassa la risoluzione (punti per pollice) o la velocità del "
                             "livello, oppure alza la velocità della porta (menu Laser → Configurazione della macchina → Velocità della porta seriale), "
                             "se la scheda la regge.<br>")
            else:
                stream += tr("Per evitarlo: abbassa la risoluzione (punti per pollice) o la velocità del livello, oppure "
                             "alza la velocità della porta (menu Laser → Configurazione della macchina → Velocità della porta seriale), se la scheda la "
                             "regge.<br>")
            stream += "<br>"
        from . import zone_ui

        zw = zone_ui.avviso_partenza(self, self.laser.start_from.currentData()) if plate is not None else ""
        if zw:  # 0.23.10: zone del progetto ferme sul piano, disegno che parte dalla testa
            warn = list(warn) + [zw]
        dillo = plate is not None and self._approach_da_dire()  # 0.25.2
        from .. import occhiali

        if self.ctl.port != K40_PORT and any(x.startswith("M3") for x in job.lines):
            # 1.0: con M3 la scheda tiene la potenza anche a testa ferma (documentazione di Grbl 1.1, «Laser Mode»)
            warn = list(warn) + [tr("Potenza costante (M3): se il cavo o il Wi-Fi si staccano a metà lavoro, il laser "
                                    "può restare acceso fermo in un punto. Resta vicino alla macchina, pronto a "
                                    "spegnerla.")]
        # 0.23.13 (Tutorial 8): la prima riga era fuori da tr(): restava in italiano in tutte le lingue
        txt = (tr("<b>Tempo stimato {0}</b> · {1:.1f} × {2:.1f} mm · {3} righe", _hms(job.seconds), b.width(),
                  b.height(), len(job.lines)) + "<br><br>"
               + ("".join(f"⚠ {w}<br>" for w in warn) + "<br>" if warn else "")
               + stream
               + (tr("<b>⟳ Rotativo sulla Z: l'interruttore della macchina è su «Rotary»? Il piano non deve "
                     "muoversi.</b><br><br>") if getattr(job, "rotary_axis", "") == "Z" else "")
               + (tr("<b>Avvicinamento lento:</b> su questa macchina la testa va piano fino all'inizio del disegno "
                     "({0:g} mm/min), così è più difficile che perda passi. Se non lo vuoi togli la spunta qui sotto; "
                     "lo ritrovi quando vuoi nella scheda Laser, in «Spostamenti a vuoto».",
                     self.profile.approach_speed()) + "<br><br>" if dillo else "")
               + tr("Prima di partire:<br>• occhiali protettivi per {0} indossati da chi è vicino<br>"
                 "• materiale fissato e a fuoco<br>• air assist e aspirazione fumi attivi<br>"
                 "• non lasciare la macchina incustodita", occhiali.per()))
        box = QMessageBox(self)
        box.setWindowTitle(tr("Avvio del lavoro"))
        box.setTextFormat(Qt.RichText)
        box.setText(txt)
        verify = self.laser.verify_first.isChecked() and self._check_fits(job.lines)
        squeeze = None
        if can_compact:
            squeeze = box.addButton(tr("Compatta, verifica e avvia") if self.laser.verify_first.isChecked()
                                    else tr("Compatta e avvia"), QMessageBox.AcceptRole)
        go = box.addButton((tr("Verifica e avvia così") if verify else tr("Avvia così")) if can_compact
                           else (tr("Verifica e avvia") if verify else tr("Avvia")), QMessageBox.AcceptRole)
        box.addButton(tr("Annulla"), QMessageBox.RejectRole)
        if squeeze is not None:
            box.setDefaultButton(squeeze)
        lento = None
        if dillo:
            lento = QCheckBox(tr("Avvicinamento lento al disegno"))
            lento.setChecked(True)
            box.setCheckBox(lento)
        box.exec()
        clicked = box.clickedButton()
        if clicked is not go and (squeeze is None or clicked is not squeeze):
            return
        if lento is not None and not self._approach_detto(lento.isChecked()):
            job = self.build_job()  # tolto adesso: il lavoro si rifà senza
            if job is None or not job.lines:
                return
            verify = self.laser.verify_first.isChecked() and self._check_fits(job.lines)
        if squeeze is not None and clicked is squeeze:
            job = self.build_job(compact=True)
            if job is None or not job.lines:
                return
            verify = self.laser.verify_first.isChecked() and self._check_fits(job.lines)
            still = job.choppy(baud)
            if still:
                self.statusBar().showMessage(tr("Anche compattato, oltre circa {0:g} mm/min la testa può andare a scatti: "
                                                "abbassa la risoluzione o la velocità del livello",
                                                round(min(c[2] for c in still), -2)), 12000)
        self._start_ctx = (plate, tuple(s.id for s in self.editor.selection))  # cosa è stato confermato
        if verify:
            self._pending_start = job
            self._pending_plate = plate
            self._check_lines = list(job.lines)  # 0.23.17: le stesse righe, se la verifica in Wi-Fi va rifatta
            self._net_recheck = None
            self.laser.start_progress("check")
            if not self.ctl.check_job(job.lines):  # macchina non ferma, riga troppo lunga…: lo dice la barra di stato
                self._pending_start = None
                self.laser.update_running()
        else:
            self._run(job.lines, plate)

    def _reread_settings(self, then, wait_ms=4000, fail=None):
        """0.22.6: rilegge $$ e poi chiama then(); se la scheda non risponde lo dice (o chiama fail(testo)) e non
        chiama then."""
        ctl = self.ctl
        done = [False]

        def finish(ok):
            if done[0]:
                return
            done[0] = True
            try:
                ctl.settings_ready.disconnect(got)
            except (RuntimeError, TypeError):
                pass
            if ok:
                self._rz_settings_t = time.time()
                then()
            else:
                msg = tr("La scheda non ha mandato le impostazioni ($$): riprova")
                self.statusBar().showMessage(msg, 8000)
                if fail is not None:
                    fail(msg)

        def got(_settings):
            QTimer.singleShot(0, lambda: finish(True))

        ctl.settings_ready.connect(got)
        ctl.request_settings()
        QTimer.singleShot(wait_ms, lambda: finish(False))

    def _run(self, lines, plate=None, preview=None, raw=None):
        """plate: uid del piano di lavoro da cui viene il lavoro (None: G-code esterno, prove).
        preview: stima delle stesse righe (gcode_preview.parse); se manca si usa quella del lavoro preparato, quando
        le righe sono proprio le sue (0.23.5: tempo che manca pesato riga per riga)."""
        if self._ferma_per_calibrazione():  # 0.23.19: la porta unica di ogni lavoro (Avvia, ripresa, «Parti da qui», file)
            self.laser.update_running()
            return
        self._job_plate = plate
        # 0.25.0: una ripresa o un «Parti da qui» vengono dallo stesso disegno del lavoro intero
        self._run_raw = raw if raw is not None else lines
        self._interrupted_da = None
        # 0.25.0 (Ale): l'avanzamento di una ripresa continua da dove il lavoro si era fermato
        self.ctl.progress_base, self._ripresa_prossima = max(0, int(getattr(self, "_ripresa_prossima", 0) or 0)), 0
        if self._interrupted is not None:
            self._interrupted = None
            if self._banner_kind != "alarm":
                self.banner.hide()
        self.canvas.clear_trail()
        self.canvas.set_job_overlay(True)  # 0.20.7: si parte dal piano che si sta guardando
        self.laser.start_progress("job")
        self._cool_setup()  # 0.23.16: pause di raffreddamento di questa macchina, per questo lavoro
        from . import autocal_ui  # 0.23.19: foto «prima» per l'Autocalibrazione (se attiva); non tocca l'invio

        autocal_ui.inizio(self, lines)
        from . import autocal_testa_ui  # 0.25.1: solo un riferimento al lavoro, non tocca l'invio

        autocal_testa_ui.inizio(self, lines)
        self.ctl.stream_job(lines)
        if preview is None:
            job = getattr(self, "job", None)
            if job is not None and getattr(job, "lines", None) is lines:
                preview = getattr(job, "preview", None)
        if preview is not None:
            self.ctl.set_job_estimate(preview)
        self.ore.inizio(lines, preview)  # 0.23.15: ore di lavoro (solo lettura: non tocca l'invio)
        self._marks_begin(lines, plate)
        self.laser.update_running()
        self.plate_bar.job_started()
        self._job_save_start(plate, self.ore.tratti_puliti())

    # ------------------------------------------------------------- 0.23.12: segno del livello in incisione
    # Idea di Schivo (5/12/2026). Solo lettura: guarda il lavoro preparato e la riga che il controllo stima in
    # esecuzione (job_layers.py); non tocca G-code né invio. Nel pannello Livelli (e negli strati del Banco) un simbolo
    # arancione sul livello in incisione e una spunta grigia su quelli finiti; la riga evidenziata resta la selezione.
    MARKS_MS = 400

    def _marks_begin(self, lines, plate):
        """Il lavoro appena partito viene dai livelli del progetto? Allora si seguono i suoi livelli. Per un G-code
        esterno, una prova o una taratura non c'è niente da segnare."""
        from .. import job_layers

        marks = None
        try:
            job = getattr(self, "job", None)
            mine = job is not None and not getattr(self, "_job_is_external", False)
            if not self.ctl.job_active:
                marks = None
            elif mine and getattr(job, "lines", None) is lines:
                marks = job_layers.LayerProgress.from_job(job)
                # per una ripresa o un «Parti da qui» dello stesso lavoro
                self._marks_source = (lines, marks, getattr(job, "preview", None))
            else:
                src = getattr(self, "_marks_source", None)
                sh = job_layers.program_shift(lines, src[0]) if src and src[1] is not None else None
                if sh is not None:
                    marks = src[1].moved_to(*sh)
                    if src[2] is not None and not self.ctl.job_clock.has_estimate:
                        # la stima dei tempi del lavoro intero vale anche per la sua coda (serve al segno; il tempo
                        # che manca di una ripresa diventa pesato riga per riga, come quello di un lavoro intero)
                        self.ctl.set_job_estimate(src[2], sh[0])
        except Exception:  # noqa: BLE001 — è un'indicazione: non deve mai fermare un lavoro
            _diag.ignored("segno del livello in incisione")
            marks = None
        self._marks, self._marks_plate, self._marks_seen = marks, plate, None
        t = getattr(self, "_marks_timer", None)
        if marks is None:
            if t is not None:
                t.stop()
        else:
            if t is None:
                t = self._marks_timer = QTimer(self)
                t.timeout.connect(self._marks_tick)
            t.start(self.MARKS_MS)
        self._marks_show()

    def _marks_tick(self):
        marks = getattr(self, "_marks", None)
        if marks is None or not self.ctl.job_active:
            self._marks_timer.stop()
            return
        marks.see(getattr(self.ctl, "job_line_now", lambda: None)())
        self._marks_show()

    def _marks_end(self, ok):
        marks = getattr(self, "_marks", None)
        t = getattr(self, "_marks_timer", None)
        if t is not None:
            t.stop()
        if marks is not None:
            if not ok:
                marks.see(getattr(self.ctl, "job_line_now", lambda: None)())
            marks.finish(ok)
            self._marks_show()

    def _marks_clear(self):
        """Il disegno è cambiato o parte un altro lavoro: le spunte del lavoro di prima non dicono più niente."""
        if getattr(self, "_marks", None) is not None and not self.ctl.job_active:
            self._marks = None
            self._marks_source = None
            self._marks_show()

    def job_marks(self):
        """-> (livello in incisione o None, insieme dei livelli finiti, posizione, quanti) per il piano che si guarda;
        (None, vuoto, 0, 0) se non c'è niente da segnare qui."""
        marks = getattr(self, "_marks", None)
        plate = getattr(self, "_marks_plate", None)
        if marks is None or (plate is not None and plate != self.editor.doc.plate.uid):
            return None, frozenset(), 0, 0
        return marks.state()

    def job_layer_text(self):
        """«In incisione: C07 · livello 2 di 3», o "" (anche quando il lavoro è di un altro piano di lavoro)."""
        marks = getattr(self, "_marks", None)
        if marks is None or marks.closed is not None or not self.ctl.job_active:
            return ""
        cur, _done, pos, n = marks.state()
        if cur is None:
            return ""
        return tr("In incisione: {0} · livello {1} di {2}", marks.label(cur), pos, n)

    def _marks_show(self):
        cur, done, _pos, _n = state = self.job_marks()
        text = self.job_layer_text()
        if (state, text) == getattr(self, "_marks_seen", None):
            return
        self._marks_seen = (state, text)
        self.layers.set_job_marks(cur, done)
        rail = getattr(getattr(self, "banco", None), "rail", None)
        if rail is not None and hasattr(rail, "set_job_marks"):
            rail.set_job_marks(cur, done)
        lab = getattr(self, "lbl_job_layer", None)
        if lab is not None:
            lab.setText(text)
            lab.setVisible(bool(text))

    def verify_job(self):
        if not self.ctl.connected or self.ctl.job_active or self._ferma_per_calibrazione():
            return
        job = self.build_job()
        if job is None or not job.lines:
            return
        self._pending_start = None
        self._check_lines = list(job.lines)
        self._net_recheck = None  # una verifica chiesta a mano è sempre una prima passata
        self.laser.start_progress("check")
        if not self.ctl.check_job(job.lines):
            self.laser.update_running()

    # ------------------------------------------------------------------ 0.23.17 (I): verifica in Wi-Fi
    @staticmethod
    def _net_garbled_only(errors):
        """Tutti gli errori della verifica sono di quelli che lascia una riga arrivata rovinata (error:1, error:2)."""
        from .. import grbl

        return bool(errors) and all(isinstance(e[2], int) and e[2] in grbl.NET_GARBLED for e in errors)

    @staticmethod
    def _check_key(errors):
        """Le righe rifiutate, per confrontare due passate: (numero della riga, riga, codice)."""
        return {(e[0], str(e[1]).strip(), e[2]) for e in errors}

    def _net_check_again(self, errors, job):
        """I2: la verifica su una porta di rete è fallita solo con errori «da riga rovinata» ed era la prima passata:
        da ora una riga per volta, e si rifà la verifica delle STESSE righe, una volta sola. -> True se la rifaccio."""
        from .. import netport

        lines = getattr(self, "_check_lines", None)
        if (getattr(self, "_net_recheck", None) is not None or not lines or not netport.is_net(self.ctl.port or "")
                or not self._net_garbled_only(errors)):
            return False
        self.ctl.net_lines = 1
        self._net_recheck = {"first": self._check_key(errors), "n": len(errors), "job": job, "lines": lines,
                             "ctx": (self.editor.doc.plate.uid, tuple(s.id for s in self.editor.selection)),
                             "plate": getattr(self, "_pending_plate", None)}
        self.ctl.note.emit(f"verifica in rete: {len(errors)} righe rifiutate con error:1/2: la rifaccio una riga per volta")
        self.statusBar().showMessage(tr("Una riga è arrivata rovinata alla scheda: rifaccio la verifica una riga per "
                                        "volta"), 10000)
        self.laser.eta.setText(tr("Rifaccio la verifica…"))
        # la scheda sta uscendo dalla modalità di prova (reset morbido): le stesse attese della verifica rifatta per G55
        QTimer.singleShot(1500, lambda: self._net_check_send(3))
        return True

    def _net_check_send(self, tries):
        rc = getattr(self, "_net_recheck", None)
        if rc is None or rc.get("sent"):
            return
        ctl = self.ctl
        ctx = (self.editor.doc.plate.uid, tuple(s.id for s in self.editor.selection))
        if not ctl.connected or ctl.job_active:
            self._net_recheck = None
            self.laser.update_running()
            return
        if rc["job"] is not None and ctx != rc["ctx"]:
            # nel frattempo si è passati a un altro piano (o cambiata la selezione): non parte da solo un lavoro
            # diverso da quello confermato
            self._net_recheck = None
            self.laser.update_running()
            self.statusBar().showMessage(tr("Il lavoro va riavviato: torna sul piano da incidere e premi di nuovo "
                                            "Avvia."), 12000)
            return
        self._pending_start = rc["job"]
        self._pending_plate = rc["plate"]
        self.laser.start_progress("check")
        if ctl.check_job(rc["lines"]):
            rc["sent"] = True
            return
        self._pending_start = None
        self.laser.update_running()
        if tries > 1:  # scheda non ancora pronta (sta uscendo dalla modalità di prova): riprovo fra poco
            QTimer.singleShot(2500, lambda: self._net_check_send(tries - 1))
        else:
            self._net_recheck = None

    def _net_unreliable(self, n1, n2):
        """I3: due passate, righe rifiutate diverse: le righe sono giuste e arrivano rovinate. Il lavoro non parte."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("Collegamento Wi-Fi non affidabile"))
        box.setText(tr("<b>La verifica è fallita due volte, su righe diverse</b> ({0} righe rifiutate la prima volta, "
                       "{1} la seconda, una riga per volta).<br><br>Le righe del lavoro sono giuste: arrivano rovinate "
                       "alla scheda. <b>Il lavoro non è stato avviato</b>: una riga rovinata può anche restare valida "
                       "(una cifra persa) e la scheda la eseguirebbe senza accorgersene.", n1, n2))
        box.setInformativeText(tr(
            "Succede con il Wi-Fi disturbato o con disturbi elettrici (pompa dell'aria, compressore, aspiratore sulla "
            "stessa presa). Collega il laser con il cavo USB; oppure avvicina il laser al router, alimenta pompa e "
            "compressore da un'altra presa e rifai la verifica."))
        box.addButton(QMessageBox.Ok)
        box.exec()

    def _check_done(self, errors):
        self.laser.update_running()
        job = self._pending_start
        self._pending_start = None
        if errors and self.ctl.no_g55 and not getattr(self.profile, "no_g55", False):
            # la scheda non conosce G55 (firmware Acmer e altri): da ora il sistema «assoluto» si fa in G54
            self.profile.no_g55 = True
            try:
                self.profile.save()
            except OSError:
                pass
            # 0.18.15: conta qualsiasi errore sulla riga G55; e se dopo quel rifiuto la scheda ha smesso di rispondere
            # (OMTech K40), anche quel silenzio è colpa di G55: si riprova senza
            stalled = any(e[2] == "NO_RISPOSTA" for e in errors)
            rest = [e for e in errors if str(e[1]).strip().upper() != "G55" and e[2] != "NO_RISPOSTA"]
            if not rest and not getattr(self, "_job_is_external", False):
                self.statusBar().showMessage(tr("La scheda non conosce G55: rifaccio il lavoro senza e lo verifico di nuovo"),
                                             8000)
                # dopo un silenzio la scheda sta ancora uscendo dalla modalità di prova: le lascio il tempo
                QTimer.singleShot(6500 if stalled else 1500, lambda: self._reverify(job is not None))
                return
        if errors and any(e[2] == "NO_RISPOSTA" for e in errors):
            self.statusBar().showMessage(tr("La scheda ha smesso di rispondere durante la verifica"), 10000)
        # 0.23.17 (I, rapporto FLC-20261213-1340-FBC3): in Wi-Fi una riga giusta può arrivare rovinata alla scheda
        rc = getattr(self, "_net_recheck", None)
        self._net_recheck = None
        if errors is None:  # Stop, Disconnetti o reset della scheda a metà verifica
            self.laser.eta.setText(tr("Verifica interrotta"))
            self.statusBar().showMessage(tr("Verifica interrotta: il lavoro non è stato avviato"), 6000)
            return
        if rc is None and errors and self._net_check_again(errors, job):
            return  # I2: una sola seconda passata, una riga per volta
        garbled = 0
        if rc is not None and rc.get("sent"):
            if not errors:  # I3: la seconda passata è pulita: erano righe rovinate in viaggio
                garbled = rc["n"]
                self.ctl.garbled_lines += garbled  # nel rapporto, insieme a quelle rovinate durante un lavoro
                self.ctl.note.emit(f"verifica in rete: seconda passata pulita ({garbled} righe rovinate alla prima)")
            elif self._net_garbled_only(errors) and not (self._check_key(errors) & rc["first"]):
                # I3: ancora errori, ma su righe diverse: il collegamento non è affidabile, il lavoro non parte
                self.ctl.note.emit(f"verifica in rete: seconda passata con {len(errors)} righe rifiutate, diverse dalla "
                                   "prima: collegamento non affidabile, lavoro non avviato")
                self.laser.eta.setText(tr("Verifica: Wi-Fi non affidabile"))
                self._net_unreliable(rc["n"], len(errors))
                return
            else:  # la stessa riga con lo stesso codice (o un altro tipo di errore): è un errore vero, come sempre
                self.ctl.note.emit("verifica in rete: seconda passata, stessa riga rifiutata: errore vero")
        if garbled:
            # la scheda sta uscendo dalla modalità di prova e il suo saluto passa sulla barra di stato: il messaggio
            # si rimette anche dopo, così resta da leggere
            msg = tr("Il Wi-Fi ha rovinato {0} righe durante la verifica: rifatta una riga per volta, è passata. Il "
                     "lavoro parte più lento, una riga per volta. Con il cavo USB non succede.", garbled)
            self.statusBar().showMessage(msg, 20000)
            QTimer.singleShot(3000, lambda: self.statusBar().showMessage(msg, 20000))
        if job is not None and not errors:
            if not garbled:
                self.statusBar().showMessage(tr("Verifica superata: avvio il lavoro"), 4000)
            plate = getattr(self, "_pending_plate", None)
            # la scheda ha appena fatto il reset del check mode. 0.22.6 (rapporto 08D5): si parte quando è davvero
            # ripartita, non dopo un tempo fisso (una Ortur con GrblHAL ci mette circa 2 s)
            resets = self.ctl.reset_count
            QTimer.singleShot(1200, lambda: self._run_after_check(job.lines, plate, None, resets))
            return
        n = len(self.job.lines) if self.job else 0
        self.laser.eta.setText(tr("Verifica superata") if not errors else tr("Verifica: {0} errori", len(errors)))
        CheckResultDialog(errors, n, self).exec()

    CHECK_MAX_LINES = 40000  # oltre, la verifica (a circa 480 righe al secondo su un GRBL vero) non si fa

    def _check_fits(self, lines):
        """0.23.9: conta le righe che andranno davvero alla scheda (verifica rapida), non quelle del lavoro."""
        if len(lines) <= self.CHECK_MAX_LINES:
            return True
        return self.ctl.check_size(lines) <= self.CHECK_MAX_LINES

    CHECK_START_WAIT_S = 10.0  # 0.22.6: al massimo così, dopo la verifica, si aspetta che la scheda sia ripartita

    def _run_after_check(self, lines, plate, t0=None, resets=None):
        """0.22.6: dopo una verifica superata il lavoro parte appena la scheda ha mandato uno stato nuovo e non è più in
        prova. Se nel frattempo la macchina si è scollegata, è partito altro o è stato premuto Stop, non parte niente."""
        t0 = time.monotonic() if t0 is None else t0
        ctl = self.ctl
        stopped = resets is not None and ctl.reset_count != resets
        if not ctl.connected or ctl.job_active or ctl.checking or stopped:
            self.laser.update_running()
            if stopped:
                self.statusBar().showMessage(tr("Avvio annullato"), 5000)
            return
        if ctl.ready_after_check() or time.monotonic() - t0 > self.CHECK_START_WAIT_S:
            self._run(lines, plate)
            return
        if time.monotonic() - t0 > 1.5:
            self.statusBar().showMessage(tr("Verifica superata: aspetto che la scheda riparta…"), 3000)
        QTimer.singleShot(200, lambda: self._run_after_check(lines, plate, t0, resets))

    def _reverify(self, then_start, tries=3):
        """Rifà il lavoro (per esempio senza G55) e lo fa verificare di nuovo alla scheda."""
        ctx = (self.editor.doc.plate.uid, tuple(s.id for s in self.editor.selection))
        want = getattr(self, "_start_ctx", None)
        if then_start and want is not None and ctx != want:
            # nel frattempo si è passati a un altro piano (o cambiata la selezione): non parte da solo un lavoro
            # diverso da quello confermato
            self.statusBar().showMessage(tr("La scheda non conosce G55: il lavoro va riavviato. Torna sul piano da "
                                            "incidere e premi di nuovo Avvia."), 12000)
            return
        job = self.build_job()
        if job is None or not job.lines or not self.ctl.connected or self._ferma_per_calibrazione():
            return
        self._pending_start = job if then_start else None
        self._pending_plate = ctx[0]
        self._check_lines = list(job.lines)  # 0.23.17
        self._net_recheck = None
        self.laser.start_progress("check")
        if not self.ctl.check_job(job.lines):
            self._pending_start = None
            self.laser.update_running()
            if tries > 1 and self.ctl.connected and not self.ctl.job_active:
                # scheda non ancora pronta (sta uscendo dalla modalità di prova): riprovo fra poco
                QTimer.singleShot(2500, lambda: self._reverify(then_start, tries - 1))

    def _job_error(self, index, line, code, text):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(tr("Lavoro in pausa"))
        box.setText(tr("<b>La scheda ha rifiutato la riga {0}</b>: <code>{1}</code><br>error:{2} — {3}<br><br>Il lavoro è stato messo in pausa per sicurezza.", index + 1, line, code, text))
        from .. import grbl, netport

        if code in grbl.NET_GARBLED and netport.is_net(self.ctl.port or ""):
            # 0.20.6 (rapporto FLC-20261118-1316-895B): in Wi-Fi una riga giusta arrivata rovinata alla scheda
            box.setInformativeText(tr(
                "La riga è giusta: è arrivata rovinata alla scheda. Succede con il Wi-Fi disturbato o con disturbi "
                "elettrici (pompa dell'aria, compressore, aspiratore sulla stessa presa). Da ora FreeLaserCut manda "
                "una riga per volta, più lentamente. Controlla il pezzo: la riga saltata può aver lasciato un segno "
                "sbagliato. Se succede ancora, prova con il cavo USB e alimenta pompa e compressore da un'altra "
                "presa."))
        elif code in grbl.NET_GARBLED and not getattr(self, "_job_is_external", False):
            # 0.25.0 (rapporto 2BCD, Deborah): lo stesso con il cavo
            box.setInformativeText(tr(
                "La riga è giusta: si è rovinata lungo il cavo USB. Se continui e succede ancora, la macchina può fermarsi "
                "o lasciare un segno sbagliato. Usa un cavo corto e buono attaccato direttamente al computer, senza hub, "
                "lontano dall'alimentatore del laser e dal compressore."))
        stop = box.addButton(tr("Ferma il lavoro"), QMessageBox.RejectRole)
        box.addButton(tr("Continua comunque"), QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is stop:
            self.ctl.stop_job()
        else:
            self.ctl.resume()

    def _user_pause(self, msg):
        """0.20.2: il lavoro è fermo a una pausa fra i livelli (laser e aria spenti). Finestra non bloccante: il resto
        del programma resta usabile (frecce, Lucciola per controllare il pezzo)."""
        from PySide6.QtWidgets import QMessageBox

        box = getattr(self, "_pause_box", None)
        if box is not None:
            box.hide()  # (close() su una QMessageBox senza tasto Esc viene ignorato)
            box.deleteLater()
        box = QMessageBox(self)
        box.setWindowTitle(tr("Lavoro in pausa"))
        box.setIcon(QMessageBox.Information)
        box.setText(msg)
        box.setInformativeText(tr("La macchina è ferma, laser e aria spenti. Quando hai finito premi Riprendi: il "
                                  "lavoro continua dal livello successivo."))
        b_go = box.addButton(tr("Riprendi"), QMessageBox.AcceptRole)
        b_stop = box.addButton(tr("Annulla il lavoro"), QMessageBox.DestructiveRole)
        box.setModal(False)

        def done(btn):
            self._pause_box = None
            if btn is b_go:
                if not self.ctl.resume_user_pause():
                    self.statusBar().showMessage(tr("Il lavoro non è più in pausa"), 6000)
            elif btn is b_stop:
                self.ctl.stop_job()

        box.buttonClicked.connect(done)
        self._pause_box = box
        self.statusBar().showMessage(tr("In pausa: {0}", msg), 0)
        box.show()
        QApplication.beep()
        return box

    def _user_resumed(self):
        """Ripreso (anche con «Riprendi» della barra o dal telefono): la finestra della pausa non serve più."""
        box = getattr(self, "_pause_box", None)
        if box is not None:
            self._pause_box = None
            box.hide()
            box.deleteLater()
        self.statusBar().clearMessage()

    def _g55_refused(self, how):
        """0.19.2: nel lavoro la scheda ha rifiutato G55, o proprio su quella riga ha smesso di rispondere (un OMTech
        K40 fa l'una o l'altra cosa). G55 sta nell'intestazione, prima di ogni incisione. Il lavoro è già fermato, il profilo viene segnato «senza G55» e lo si dice: al
        prossimo Avvia il lavoro è fatto in G54. Non riparte da solo: riparte chi è davanti alla macchina."""
        external = bool(getattr(self, "_job_is_external", False))
        self._g55_stop = True  # il lavoro (già fermato dal controllo) non va offerto per la ripresa: contiene G55
        if not getattr(self.profile, "no_g55", False):
            self.profile.no_g55 = True
            try:
                self.profile.save()
            except OSError:
                pass
        if external:
            msg = tr("Lavoro fermato: questo file G-code usa il comando G55 e la scheda del laser non lo conosce. "
                     "Con questa scheda il file non si può eseguire così com'è.")
        else:
            msg = tr("Lavoro fermato all'inizio, prima di incidere: la scheda del laser non conosce il comando G55, "
                     "che serve per le coordinate assolute. L'ho annotato nel profilo della macchina: premi di nuovo "
                     "Avvia e il lavoro parte senza quel comando.")
        self.statusBar().showMessage(msg, 30000)
        QMessageBox.information(self, tr("Lavoro fermato"), msg)

    def _job_finished(self, ok, msg):
        box = getattr(self, "_pause_box", None)
        if box is not None:  # lavoro finito o fermato durante la pausa: la finestra non serve più
            self._pause_box = None
            box.hide()
            box.deleteLater()
        # 0.23.15: le ore di questo lavoro (finito o fermato) nei contatori; se un promemoria è scaduto lo dice dopo
        scaduti = self.ore.testo_scaduti(self.ore.fine(ok))
        if scaduti:
            QTimer.singleShot(9000 if ok else 200, lambda: self.statusBar().showMessage(scaduti, 15000))
        self.laser.update_running()
        self._marks_end(ok)  # 0.23.12
        plate, self._job_plate = self._job_plate, None
        self.plate_bar.refresh()
        self._update_job_overlay()  # 0.20.7: lavoro finito, anteprima e scia di nuovo come prima
        da = None if ok else self.ctl.job_stop_line()  # 0.25.0: dove si è fermata davvero la testa
        if self.ctl.job_di_servizio:
            # 1.0: un disco di una calibrazione non è un lavoro: fermato a metà si ricomincia la calibrazione (prima si
            # proponeva «Riprendi»), e il lavoro della persona rimasto da riprendere resta dov'è
            return
        self._job_save_end(ok, da)  # 0.21.0
        from . import autocal_ui  # 0.23.19: Autocalibrazione, a lavoro finito bene foto «dopo» e misura in sottofondo

        autocal_ui.fine(self, ok)
        from . import autocal_testa_ui  # 0.25.1: l'ultimo lavoro inciso, per la camera della testa (in prova)

        autocal_testa_ui.fine(self, ok)
        if getattr(self, "_g55_stop", False) and not ok:
            self._g55_stop = False
            self._interrupted = None
            return
        if ok:
            self._interrupted = None
            self.statusBar().showMessage(msg, 8000)
            QApplication.beep()
            # 0.23.12 (rapporto 87C5: «mi rimane questa sovrapposizione arancione»): a lavoro finito bene anteprima e
            # scia arancioni lasciano libero il piano (e la foto della camera, dove si vede l'incisione vera). Dopo
            # uno Stop o un'interruzione restano: mostrano fin dove è arrivato. Con Avvia l'anteprima torna.
            self.canvas.clear_preview()
            self.canvas.clear_trail()
            self._advance_variables(plate)
        elif self._a_meta(da):
            self._interrupted = (list(self.ctl.job_lines), self._a_meta(da))
            self._interrupted_base = self.ctl.progress_base  # era già una ripresa: l'avanzamento tiene anche quella
            self._interrupted_plate = plate
            self._interrupted_raw, self._interrupted_da = self._run_raw, da
            QTimer.singleShot(400, self._avviso_ripresa)  # 0.25.0

    def _a_meta(self, da=None):
        """La riga raggiunta da un lavoro fermato, o 0 se non c'è niente da riprendere. 0.25.0: anche quando la scheda aveva
        già confermato tutto ma la testa stava ancora incidendo (lavori corti, schede con tanti posti in coda)."""
        n, at = len(self.ctl.job_lines or []), int(self.ctl.job_acked or 0)
        if 0 < at < n:
            return at
        return n - 1 if n > 2 and at >= n and da is not None and da < n - 1 else 0

    # ------------------------------------------------------------- 0.21.0: il lavoro in corso sul disco
    JOB_SAVE_MS = 2000

    def _job_save_start(self, plate=None, tratti=None):
        """Il lavoro appena partito va sul disco (G-code e scheda); poi la scheda si aggiorna ogni 2 secondi.
        tratti (0.23.15): dove incide e dove taglia, per il contaore di una ripresa dopo un riavvio."""
        from ..core import job_save

        lines = list(self.ctl.job_lines or [])
        if not self.ctl.job_active or not lines:
            return
        self._job_card = job_save.start(config_dir(), lines, plate=plate, name=self.editor.doc.name or "",
                                        tratti=tratti)
        t = getattr(self, "_job_save_timer", None)
        if t is None:
            t = self._job_save_timer = QTimer(self)
            t.timeout.connect(self._job_save_tick)
        t.start(self.JOB_SAVE_MS)

    def _job_save_tick(self):
        from ..core import job_save

        card = getattr(self, "_job_card", None)
        if card is None:
            self._job_save_timer.stop()
            return
        acked = int(self.ctl.job_acked or 0)
        if acked != card.get("acked"):
            job_save.progress(config_dir(), card, acked)
        if not self.ctl.job_active:
            self._job_save_timer.stop()

    def _job_save_end(self, ok, da=None):
        """Finito bene: il lavoro salvato si cancella. Fermato o interrotto: resta, con la riga raggiunta."""
        from ..core import job_save

        t = getattr(self, "_job_save_timer", None)
        if t is not None:
            t.stop()
        card = getattr(self, "_job_card", None)
        if ok:
            job_save.clear(config_dir())
            self._job_card = None
        elif card is not None:
            if da is not None:
                card["da"] = int(da)
            job_save.progress(config_dir(), card, self._a_meta(da) or int(self.ctl.job_acked or 0))

    def _offer_saved_job(self):
        """All'avvio: un lavoro rimasto a metà (corrente mancata anche al PC, programma chiuso di colpo)."""
        from ..core import job_save

        got = job_save.load(config_dir())
        if got is None or self._interrupted:
            return None
        lines, at, card = got
        self._interrupted = (lines, at)
        self._interrupted_base = 0
        self._interrupted_raw = None
        self._interrupted_da = card.get("da") if isinstance(card.get("da"), int) else None
        plate = card.get("plate")
        self._interrupted_plate = plate if self.editor.doc.plate_index(plate) is not None else None
        self._job_card = card
        when = time.strftime("%d/%m %H:%M", time.localtime(float(card.get("updated") or 0)))
        self.show_banner(tr("L'ultimo lavoro non è finito ({0}): si è fermato alla riga {1} di {2}. Collega il laser e "
                            "fai l'homing: poi puoi riprenderlo da dove si era fermato.", when, at, len(lines)), "warn",
                         [(tr("Scarta"), self._drop_interrupted)])
        return at

    def start_from_line(self, job, line, plate=None):
        """0.21.0, «Parti da qui» dell'anteprima: il lavoro parte dalla riga `line` (indice nelle righe del lavoro),
        con la testa portata lì a laser spento e lo stato del laser ricostruito."""
        lines = list(getattr(job, "lines", None) or [])
        if not lines or not 0 <= line < len(lines):
            return None
        if not self.ctl.connected:
            QMessageBox.information(self, tr("Parti da qui"), tr("Collega il laser per far partire il lavoro."))
            return None
        if self.ctl.job_active or self.ctl.checking:
            QMessageBox.information(self, tr("Parti da qui"), tr("C'è già un lavoro in corso."))
            return None
        if self._ferma_per_calibrazione():  # 0.23.19
            return None
        stop = getattr(job, "refused", "") or getattr(job, "out_of_area", "")
        if stop:  # 0.23.7: un lavoro che non si può avviare non parte nemmeno da metà
            QMessageBox.information(self, tr("Parti da qui"), stop)
            return None
        if not self._area_per_ripresa(tr("Parti da qui")):
            return None
        ok, why = resume.can_resume(lines, line)
        if ok and self.ctl.zone_z_pending is not None:  # 0.23.9: Z rimasta alzata da un lavoro interrotto
            from . import zone_ui

            ok, why = False, zone_ui.testo_z(self.ctl.zone_z_pending)
        if not ok:
            QMessageBox.information(self, tr("Parti da qui"), why)
            return None
        if self.profile.homing and not self.ctl.homed:
            QMessageBox.information(self, tr("Parti da qui"), tr("Prima fai l'homing: serve a ritrovare la posizione "
                                                                 "esatta della testa."))
            return None
        done = 100.0 * line / max(1, len(lines))
        r = QMessageBox.question(self, tr("Parti da qui"), tr(
            "Il lavoro parte dalla riga {0} di {1} (circa il {2:.0f} %), come dal cursore dell'anteprima.\nIl "
            "materiale deve essere dove era la prima volta.\n\nOcchiali indossati, aspirazione accesa? Avvio?",
            line + 1, len(lines), done))
        if r != QMessageBox.Yes:
            return None
        if self._ferma_per_calibrazione():  # partita mentre la domanda era aperta: il lavoro interrotto non si perde
            return None
        prog = resume.resume_program(lines, line, 0, feed=self.profile.approach_speed())
        self.banner.hide()
        self._interrupted = None
        self._ripresa_prossima = self._base_interrotto(lines) + len(lines) - len(prog)
        self._run(prog, plate, raw=job.lines)
        return prog

    def _base_interrotto(self, lines):
        """Righe già fatte prima del lavoro rimasto a metà, se era a sua volta una ripresa di questa finestra (solo per
        mostrare l'avanzamento). Lavoro ritrovato sul disco dopo un riavvio: 0."""
        base = int(getattr(self, "_interrupted_base", 0) or 0)
        self._interrupted_base = 0
        return max(0, base)

    def _righe_da_rifare(self):
        """Quante righe prima dell'ultima confermata rifà la ripresa. Almeno 40; 0.25.0: e almeno quante ne tiene la
        scheda nella coda dei movimenti. Sono confermate ma non ancora incise, e uno Stop le butta: sulle schede con 127
        posti (Falcon A1) ne restavano fuori un'ottantina."""
        try:
            return max(40, min(int(self.ctl.planner_blocks or 0), 512) + 10)
        except (TypeError, ValueError):
            return 40

    def _stesso_lavoro(self, job):
        """0.25.0: il lavoro preparato è quello rimasto a metà (stesso disegno, stesse impostazioni)?"""
        if self._interrupted is None or job is None or not getattr(job, "lines", None):
            return False
        raw = self._interrupted_raw
        if raw is not None:
            return raw is job.lines or (len(raw) == len(job.lines) and list(raw) == list(job.lines))
        lines = self._interrupted[0]  # ritrovato sul disco all'avvio: ci sono solo le righe pulite
        if not len(lines) <= len(job.lines) <= len(lines) + 5000:
            return False
        from ..grbl import _clean_lines

        return list(_clean_lines(job.lines)) == list(lines)

    def _chiedi_ripresa(self, job):
        """0.25.0 (rapporto 2BCD, Deborah): Avvia dopo un lavoro interrotto dello stesso disegno ricominciava da capo sul pezzo
        già inciso, e il punto raggiunto andava perso. -> "riprendi", "capo" o "annulla"."""
        if not self._stesso_lavoro(job) or not self.profile.homing:
            return "capo"
        lines, at = self._interrupted
        if not resume.can_resume(lines, at)[0]:
            return "capo"
        if RIPRESA_ANSWER is not None or os.environ.get("FLC_NO_DIALOGS"):
            return RIPRESA_ANSWER or "capo"
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Lavoro rimasto a metà"))
        box.setText(tr("<b>Questo lavoro si era fermato al {0} %.</b><br><br>Vuoi riprenderlo da lì o ricominciare da capo?",
                       self._percento(at, len(lines))))
        box.setInformativeText(tr("Per riprendere, il materiale deve essere rimasto fermo. Da capo ripassa anche dove ha già "
                                  "inciso."))
        go = box.addButton(tr("Riprendi"), QMessageBox.AcceptRole)
        new = box.addButton(tr("Da capo"), QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(go)
        box.exec()
        b = box.clickedButton()
        return "riprendi" if b is go else "capo" if b is new else "annulla"

    @staticmethod
    def _percento(at, n):
        return max(1, min(99, int(100 * at / max(1, n))))

    def _avviso_ripresa(self):
        """0.25.0: dopo uno Stop o un'interruzione «Riprendi» si vede subito, senza ricollegare la macchina."""
        if self._interrupted is None or not self.ctl.connected or self.ctl.job_active or not self.profile.homing:
            return False
        if self.banner.isVisible() and self._banner_kind == "alarm":
            return False  # prima l'allarme: dopo l'homing l'avviso compare
        lines, at = self._interrupted
        if not resume.can_resume(lines, at)[0]:
            return False
        pct = self._percento(at, len(lines))
        if self.ctl.homed:
            text = tr("Il lavoro si è fermato al {0} %. Se il materiale non si è mosso puoi riprenderlo da lì.", pct)
            buttons = [(tr("Riprendi"), self.resume_job), (tr("Scarta"), self._drop_interrupted)]
        else:
            text = tr("Il lavoro si è fermato al {0} %. Fai l'homing, poi puoi riprenderlo da lì.", pct)
            buttons = [(tr("Homing"), self.home_user), (tr("Scarta"), self._drop_interrupted)]
        self.show_banner(text, "warn", buttons)
        return True

    def _area_per_ripresa(self, title):
        """0.25.0: coperchio e area prima di riprendere un lavoro. Se l'area viene corretta il lavoro non riparte: le sue
        righe erano state preparate con quella di prima."""
        from . import area_gate

        prima = self.profile.travel()
        if not area_gate.ready(self, self, title):
            return False
        if tuple(self.profile.travel()) != tuple(prima):
            QMessageBox.information(self, title, tr(
                "L'area di lavoro è cambiata: questo lavoro era stato preparato con quella di prima. Controlla la posizione del "
                "disegno sul piano e il Contorno prima di farlo ripartire."))
            return False
        return True

    def resume_job(self):
        if not self._interrupted or not self.ctl.connected or self._ferma_per_calibrazione():  # 0.23.19
            return
        if not self._area_per_ripresa(tr("Ripresa")):
            return
        lines, at = self._interrupted
        ok, why = resume.can_resume(lines, at)
        if ok and self.ctl.zone_z_pending is not None:  # 0.23.9: prima la Z dov'era, poi la ripresa
            from . import zone_ui

            ok, why = False, zone_ui.testo_z(self.ctl.zone_z_pending)
        if not ok:
            QMessageBox.information(self, tr("Ripresa"), why)
            return
        if not self.ctl.homed:
            QMessageBox.information(self, tr("Ripresa"), tr("Prima fai l'homing: serve a ritrovare la posizione esatta della testa."))
            return
        da = self._interrupted_da
        # 0.25.0: dalla riga che la testa stava facendo (e un paio prima); se non si sa, un numero fisso di righe
        back = at - da + 2 if da is not None and 0 <= da <= at else self._righe_da_rifare()
        back = max(0, min(at, back))
        r = QMessageBox.question(self, tr("Ripresa del lavoro"), tr("Riprendo dalla riga {0} di {1}.\nIl materiale NON deve essere stato spostato. Procedo?", at - back + 1, len(lines)))
        if r != QMessageBox.Yes:
            return
        if self._ferma_per_calibrazione():  # partita mentre la domanda era aperta: resta da riprendere
            return
        prog = resume.resume_program(lines, at, back, feed=self.profile.approach_speed())
        raw = self._interrupted_raw if self._interrupted_raw is not None else lines
        self.banner.hide()
        self._interrupted = None
        stima = self._stima_per_ripresa(prog, lines)
        self._ripresa_prossima = self._base_interrotto(lines) + len(lines) - len(prog)
        self._run(prog, self._interrupted_plate, raw=raw)
        if stima is not None and self.ctl.job_clock is not None and not self.ctl.job_clock.has_estimate:
            self.ctl.set_job_estimate(*stima)  # tempo che manca pesato riga per riga, come per un lavoro intero

    RIPRESA_MAX_RIGHE = 4000000  # oltre, la stima non si ricalcola (si contano le righe, come prima)

    def _stima_per_ripresa(self, prog, lines):
        """0.23.15 (rapporto 111C): la ripresa di un lavoro di cui questa finestra non ha più la stima — programma
        chiuso e riaperto (riavvio del PC), oppure G-code aperto da fuori. Si ricalcola l'anteprima del lavoro
        salvato (circa 2 s per un milione di righe) e la si dà al contaore, che così conta anche il laser acceso
        diviso in incisione e taglio (i tratti stanno nella scheda del lavoro salvato).
        -> (anteprima, spostamento delle righe) da dare a set_job_estimate dopo l'avvio, o None se la stima c'è già
        o non si può fare. Solo lettura: non cambia il programma della ripresa né l'invio."""
        try:
            from .. import gcode_preview, job_layers
            from ..core import job_save

            src = getattr(self, "_marks_source", None)
            if src and src[2] is not None and job_layers.program_shift(prog, src[0]) is not None:
                return None  # stessa finestra del lavoro intero: la stima c'è già (0.23.12)
            sh = job_layers.program_shift(prog, lines)
            if sh is None or len(lines) > self.RIPRESA_MAX_RIGHE:
                return None
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                pv = gcode_preview.parse(lines, profile=self.profile)
            finally:
                QApplication.restoreOverrideCursor()
            if not len(getattr(pv, "seg_times", ())):
                return None
            card = getattr(self, "_job_card", None)
            tratti = job_save.tratti_validi(card.get("tratti"), len(lines)) if isinstance(card, dict) \
                and card.get("lines") == len(lines) else []
            vecchia = self.ore._sorgente
            if not (vecchia and job_layers.program_shift(prog, vecchia[0]) is not None):
                self.ore.sorgente_salvata(lines, tratti, pv)
            return pv, sh[0]
        except Exception:  # noqa: BLE001 — è una stima: non deve mai fermare una ripresa
            _diag.ignored("stima per la ripresa")
            return None

    def _drop_interrupted(self):
        from ..core import job_save

        self._interrupted = None
        self.banner.hide()
        job_save.clear(config_dir())  # 0.21.0: scartato anche quello salvato sul disco
        self._job_card = None

    def _toggle_pause(self):
        self.laser.b_pause.toggle()

    # ------------------------------------------------------------- 0.21.0: la testa con la tastiera
    def _kb_ready(self):
        """None se la testa si può muovere con la tastiera, altrimenti il motivo (detto nella barra di stato)."""
        if not self.ctl.connected:
            return tr("Laser non collegato")
        if self.ctl.job_active or self.ctl.checking:
            return tr("Durante il lavoro la testa non si muove con la tastiera")
        return None

    def kb_jog(self, dx, dy):
        why = self._kb_ready()
        if why:
            self.statusBar().showMessage(why, 3000)
            return False
        dlg = getattr(self, "_print_cut_dlg", None)
        if dlg is not None and dlg.isActiveWindow():
            dlg.jog(dx, dy)  # il passo scelto nella finestra Stampa e taglia
            return True
        self.move.kb_jog_t = time.monotonic()  # 0.21.2: la tastiera ha la precedenza sul joystick fisico
        self._jog_passo(dx, dy)
        return True

    def _jog_passo(self, dx, dy):
        """0.23.18: un passo (passo e velocità della scheda Movimento) dalle frecce della tastiera. Dopo l'homing non
        porta la testa oltre i bordi del piano (registro di Roberto C., Falcon A1: freccia oltre lo 0, finecorsa,
        riavvio). Lo stesso aiuto delle frecce sullo schermo e del telefono."""
        from .jogpad import clamp_step, step_note

        s, feed = self.move.step(), self.move.feed.value()
        ddx, ddy, why = clamp_step(self.ctl, self.profile, self.canvas.head_pos(), dx * s, dy * s, feed)
        if why:
            self.statusBar().showMessage(step_note(why, dx, dy, self.ctl, self.profile), 5000)
        if why == "bordo":
            return False
        self.ctl.jog(ddx, ddy, feed)
        return True

    def kb_jog_z(self, sign):
        why = self._kb_ready()
        if why is None and not getattr(self.profile, "z_motor", False):
            why = tr("Questo laser non ha l'asse Z motorizzato (Laser → profilo)")
        if why:
            self.statusBar().showMessage(why, 3000)
            return False
        self.move._jog_z(sign)
        return True

    def kb_glow(self):
        """0.21.2 (un amico di Ale con un comando a distanza): accende o spegne la Lucciola come il pulsante della
        scheda Laser: stessa potenza con il tetto del laser, stessi controlli, stesso avviso degli occhiali alla prima
        accensione. È l'unica scorciatoia che accende il raggio. -> True se adesso è accesa"""
        lz = self.laser
        if lz._glow_on:
            lz.glow_stop()
            self.statusBar().showMessage(tr("Lucciola spenta"), 3000)
            return False
        why = self._kb_ready()
        if why is None and self.ctl.last_status.get("state") in ("Alarm", "Door"):
            why = tr("La macchina è in allarme o con lo sportello aperto: la Lucciola resta spenta")
        if why:
            self.statusBar().showMessage(why, 3000)
            return False
        on = lz.glow_start_on()
        self.statusBar().showMessage(tr("Lucciola accesa: Alt+Maiusc+L o Stop (Maiusc+Esc) per spegnerla") if on
                                     else tr("Lucciola non accesa"), 4000)
        return on

    def kb_goto0(self):
        why = self._kb_ready()
        if why:
            self.statusBar().showMessage(why, 3000)
            return False
        self.ctl.go_to_origin(self.move.feed.value())
        return True

    def kb_step(self, st):
        ok = self.move.pad.set_step(st)
        dlg = getattr(self, "_print_cut_dlg", None)
        if dlg is not None:
            dlg.pad.set_step(st)
        self.statusBar().showMessage(tr("Passo del jog: {0:g} mm", st), 3000)
        return ok

    def _frame_kind(self):
        """Il Contorno come lo fa il pulsante del pannello Laser: "box_laser" (con il puntino) o "box"."""
        a = getattr(getattr(self, "laser", None), "a_frame_laser", None)
        return "box_laser" if a is not None and a.isChecked() else "box"

    def frame_job(self, kind="box", job=None, laser_off=False):
        """laser_off=True (0.21.2, dal joystick fisico): il Contorno sempre a laser spento."""
        if not self.ctl.connected or self.ctl.job_active:
            return
        if self._ferma_per_calibrazione():  # 0.23.19: come l'Avvio
            return
        lost = self._lost_after_reboot()
        if lost and self._lost_blocks():
            # 0.23.18: come l'Avvio. Il Contorno della 0.23.17 partiva: con la posizione persa girava nel posto sbagliato
            self._ask_home_after_reboot(tr("Contorno"), lost)
            return
        from . import area_gate

        if not area_gate.ready(self, self, "Contorno"):  # 0.25.0
            return
        if getattr(self.profile, "power_knob", False) and kind.endswith("_laser") and not laser_off:
            laser_off = True  # 0.22.6 (K40): la potenza è sulla manopola, un filo di laser non si può chiedere
            self.statusBar().showMessage(tr("Su questa macchina la potenza si regola con la manopola: contorno a laser "
                                            "spento"), 6000)
        # 0.23.19 (rapporto FLC-20261218-1051-4C49): il Contorno prepara il lavoro e ne mostra l'anteprima arancione;
        # se prima non c'era, a giro finito si toglie (prima restava fino alla modifica successiva del disegno)
        pv_prima = self.canvas.has_preview()
        if not isinstance(job, gcode.GcodeJob) and self._niente_selezionato():
            # 0.23.19 (Daniel): prima il Contorno non faceva niente e non diceva niente
            self.statusBar().showMessage(self._testo_niente_selezionato(), 10000)
            return
        if isinstance(job, gcode.GcodeJob):
            self.show_external_job(job)
        else:
            job = self.build_job()
        self._pv_del_contorno = not pv_prima and self.canvas.has_preview()
        if job is not None and getattr(job, "refused", ""):
            self.statusBar().showMessage(job.refused, 10000)  # 0.22.6: perché il contorno non parte
        if job is None or job.bounds is None:
            return
        rz_block, _rz_warn = self.rotary_z_problems(job)
        if rz_block:
            # 0.22.6: anche il contorno muove la Z. Senza la prova del giro (interruttore su «Rotary»? passi della Z
            # giusti?) potrebbe muovere il piano: non parte, come il lavoro
            QMessageBox.warning(self, tr("Contorno"), "\n".join("• " + b for b in rz_block))
            return
        pv = self.job_preview
        ox, oy = self._preview_offset(job)
        if kind.startswith("hull"):
            import cv2
            import numpy as np

            b = pv.segs[pv.segs[:, 5] > 0] if pv is not None and len(pv.segs) else np.zeros((0, 7))
            pts = np.concatenate([b[:, 0:2], b[:, 2:4]]).astype(np.float32) + np.float32([ox, oy])
            if len(pts) < 3:
                return
            hull = cv2.convexHull(pts).reshape(-1, 2)
            bed_pts = [(float(x), float(y)) for x, y in hull] + [(float(hull[0][0]), float(hull[0][1]))]
        else:
            b = job.bounds
            bed_pts = [(b.left(), b.top()), (b.right(), b.top()), (b.right(), b.bottom()), (b.left(), b.bottom()),
                       (b.left(), b.top())]
        bed_pts = [(min(max(x, 0.0), self.profile.bed_x), min(max(y, 0.0), self.profile.bed_y)) for x, y in bed_pts]
        bed_pts = bed_pts + bed_pts[1:] * (self.laser.frame_repeats() - 1)
        mpts = [self.profile.to_machine(x, y) for x, y in bed_pts]
        axes = "XY"
        if getattr(job, "rotary_k", 1.0) != 1.0:  # rotativo: il contorno gira l'oggetto come farà il lavoro
            _, ry = self.profile.to_machine(*job.rotary_ref)
            if getattr(job, "rotary_axis", "") == "Z":
                # 0.22.6: rotativo sulla Z. Il lavoro parte dalla testa (G92): la Z di adesso è l'inizio del giro.
                # Il contorno va in X e Z; la Y non si muove
                m = (self.ctl.last_status or {}).get("MPos")
                if not m or len(m) < 3:
                    self.statusBar().showMessage(tr("Non so ancora dov'è la testa: aspetta un attimo e riprova"), 6000)
                    return
                z0 = float(m[2])
                mpts = [(mx, z0 + (my - ry) * job.rotary_k) for mx, my in mpts]
                axes = "XZ"
            else:
                mpts = [(mx, ry + (my - ry) * job.rotary_k) for mx, my in mpts]
        laser = self.laser.fire_pct.value() if kind.endswith("_laser") and not laser_off else 0.0
        # 0.22.2 (maurodani76): con la partenza dalla posizione della testa, finito il giro la testa torna da dove è
        # partita. Prima restava sul primo angolo e il lavoro, che segue la testa, si spostava a ogni contorno (non
        # si vedeva con il pallino in alto a sinistra, perché il giro finisce lì)
        back = None
        if self.laser.start_from.currentData() == "current":
            m = (self.ctl.last_status or {}).get("MPos")
            if m and len(m) >= 2:
                back = (float(m[0]), float(m[1])) if axes == "XY" else (float(m[0]), float(m[2]))
        self._contorno_partito = True  # 0.23.19: a giro finito (on_status) si toglie l'anteprima accesa qui
        self.ctl.frame_path(mpts, max(self.move.feed.value(), 3000), laser, self.profile.s_max,
                            travel_feed=self.profile.travel_speed(), back=back, axes=axes,  # 0.21.2
                            approach_feed=self.profile.approach_speed())  # 0.23.9
        self.statusBar().showMessage(tr("Contorno con il puntino al %g%%: Stop per interrompere") % laser if laser
                                     else tr("Contorno a laser spento"), 5000)

    def _fine_contorno(self):
        """0.23.19 (rapporto 4C49): finito il Contorno (anche con Stop), l'anteprima che ha acceso lui si spegne se sta
        sopra il disegno (lo copre d'arancione e non dice niente di più). Se sta altrove (partenza dalla testa o
        dall'origine utente, cartellino «qui verrà inciso») resta: mostra dove inciderà (0.23.9, rapporto 750D)."""
        if not getattr(self, "_contorno_partito", False) or getattr(self.ctl, "_frame_kind", None):
            return
        self._contorno_partito = False
        if (getattr(self, "_pv_del_contorno", False) and not self.canvas.preview_note
                and not (self.ctl.job_active or self.ctl.checking)):
            self.canvas.clear_preview()
        self._pv_del_contorno = False

    def preview_job(self, job=None):
        self._pv_del_contorno = False  # 0.23.19: l'anteprima chiesta dalla persona resta
        job = job if isinstance(job, gcode.GcodeJob) else self.build_job()
        if job is None or not job.lines:
            return
        if job is self.job and self.job_preview is not None:
            pv = self.job_preview  # già letta da build_job (per il rotativo è il disegno com'è sul piano)
        else:
            pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=self.profile)
        pv = self.anteprima_reale(job, pv)  # 0.23.10: il percorso vero, con le zone vietate di adesso
        ox, oy = self._preview_offset(job) if job is self.job else job.out_to_bed
        pv = gcode_preview.shifted(pv, ox, oy)  # anteprima in coordinate piano; l'originale resta per il piano
        dlg = PreviewDialog(pv, job, self.profile, (self.profile.bed_x, self.profile.bed_y), self)
        dlg.exec()
        if dlg.start_line is not None:  # 0.21.0: «Parti da qui»
            plate = None if job is not self.job else self.editor.doc.plate.uid
            self.start_from_line(job, dlg.start_line, plate)
        # chiusa l'anteprima, il percorso arancione non resta sopra il disegno (con una foto la copriva tutta);
        # riappare quando si avvia il lavoro
        if not (self.ctl.job_active or self.ctl.checking):
            self.canvas.clear_preview()

    def save_gcode(self, job=None, name=None):
        job = job if isinstance(job, gcode.GcodeJob) else self.build_job()
        if job is None or not job.lines:
            return
        start = os.path.join(self.qs.value("gcode_dir", os.path.expanduser("~")), (name or self.editor.doc.name or "lavoro") + ".gcode")
        path, _ = QFileDialog.getSaveFileName(self, tr("Salva G-code"), start, tr("G-code (*.gcode *.nc)"))
        if not path:
            return
        self.qs.setValue("gcode_dir", os.path.dirname(path))
        gcode.write_file(path, job.lines, crlf=self.acts["gcode_crlf"].isChecked())  # 0.19.6: CRLF a scelta
        self.statusBar().showMessage(tr("G-code salvato: {0} ({1} righe, ~{2})", path, len(job.lines), _hms(job.seconds)), 6000)

    def run_gcode_file(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("Esegui file G-code"), self.qs.value("gcode_dir", os.path.expanduser("~")),
                                                  tr("G-code (*.gcode *.nc *.gc *.ngc *.txt);;Tutti i file (*)"))
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
        from ..core import plane_gcode

        plane_note = ""
        if plane_gcode.is_plane(lines):  # 0.20.7: G-code «del piano» (da un ponte), funzione in prova
            lines, plane_note = self._plane_gcode(lines, os.path.basename(path))
            if lines is None:
                return None
        pv = gcode_preview.parse(lines, profile=self.profile)
        gcode.unmap_preview(pv, self.profile)  # assi invertiti: piano = origine - uscita; 0.19.3: piano ruotato
        off = self.work_origin_on_bed()
        self.mostra_anteprima(None, pv, off, "", lines=lines, assoluto=True)
        if not self.ctl.connected:
            self.statusBar().showMessage(tr("Anteprima di {0}: connetti la macchina per eseguirlo", os.path.basename(path)), 6000)
            return
        if self._ferma_per_calibrazione():  # 0.23.19
            return
        r = QMessageBox.question(self, tr("Esegui file G-code"), tr("{0}\n{1} righe · tempo stimato {2}\n\nOcchiali indossati, materiale fissato e a fuoco?\nAvvio?", os.path.basename(path), len(lines), _hms(pv.seconds))
                                 + (("\n\n" + plane_note) if plane_note else ""))
        if r == QMessageBox.Yes:
            self._run(lines, preview=pv)
        return lines

    def _plane_gcode(self, lines, name):
        """0.20.7, funzioni in prova: un G-code «del piano» diventa il G-code di questa macchina (profilo, sistema
        assoluto, potenza riportata ai watt del laser). -> (righe, nota da mostrare) o (None, "") se non si può."""
        from .. import admin
        from ..core import plane_gcode

        title = tr("Esegui file G-code")
        if not admin.unlocked(self.qs):
            QMessageBox.information(self, title, tr("{0} è un G-code «del piano», da adattare al laser: è una funzione "
                                                    "in prova, non ancora disponibile.", name))
            return None, ""
        try:
            out, rep = plane_gcode.convert(lines, self.profile, no_g55=bool(getattr(self.profile, "no_g55", False)),
                                           g54_offset=self.ctl.wco)
        except plane_gcode.OutsideBed:
            QMessageBox.warning(self, title, tr("{0}: una parte da incidere esce dal piano di questa macchina ({1:g} × "
                                                "{2:g} mm). Il lavoro non parte.", name, self.profile.bed_x,
                                                self.profile.bed_y))
            return None, ""
        except ValueError:
            QMessageBox.warning(self, title, tr("{0}: nel file non c'è niente da incidere.", name))
            return None, ""
        notes = [tr("G-code del piano, adattato a «{0}».", self.profile.name)]
        if rep["watts_from"] and rep["watts_to"]:
            notes.append(tr("Potenze pensate per {0:g} W, riportate ai {1:g} W di questo laser (× {2:.2f}).",
                            rep["watts_from"], rep["watts_to"], rep["ratio"]))
        elif rep["watts_from"]:
            notes.append(tr("Il profilo non dice i watt del laser: potenze lasciate come nel file (pensate per {0:g} "
                            "W).", rep["watts_from"]))
        if rep["capped"]:
            notes.append(tr("{0} tratti oltre la velocità massima della macchina: rallentati, con la potenza "
                            "abbassata nella stessa proporzione.", rep["capped"]))
        if rep["s_limited"]:
            notes.append(tr("{0} tratti chiederebbero più del 100 %: limitati al 100 % (il risultato sarà più "
                            "chiaro).", rep["s_limited"]))
        if rep["clamped"]:
            notes.append(tr("{0} spostamenti a laser spento fuori dal piano: portati sul bordo.", rep["clamped"]))
        return out, "\n".join(notes)

    def show_external_job(self, job):
        """Un lavoro generato fuori dal documento (test materiale): anteprima sul piano e riepilogo."""
        pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=self.profile)
        self.job, self.job_preview, self.job_preview_off = job, pv, job.out_to_bed
        self.mostra_anteprima(job, pv, job.out_to_bed, "")
        self.laser.show_job(job, self.profile)
        return pv

    # ------------------------------------------------------------------ anteprima vera (0.23.10)
    # Ale, 1/12: «L'anteprima deve essere sempre legata alla realtà del progetto, fai in modo che questi errori non
    # accadano!». Ogni anteprima di un lavoro (piano e «Anteprima…») passa da qui e da zone_ui.reale: la prova
    # test_v2310_zone_anteprima_vera controlla anche che nel codice non ci siano altre strade.
    def anteprima_reale(self, job, pv, lines=None, assoluto=None):
        from . import zone_ui

        if assoluto is None:
            assoluto = bool(getattr(job, "zone_assoluto", False))
        q, _strade = zone_ui.reale(self, lines if lines is not None else job.lines, pv, assoluto,
                                   bool(getattr(job, "zone_rotativo", False)))
        return q

    def mostra_anteprima(self, job, pv, off, note, lines=None, assoluto=None):
        """L'anteprima sul piano, con il percorso vero (zone vietate comprese) e le strade evidenziate."""
        from . import zone_ui

        if assoluto is None:
            assoluto = bool(getattr(job, "zone_assoluto", False))
        lines = lines if lines is not None else job.lines
        rot = bool(getattr(job, "zone_rotativo", False))
        q, strade = zone_ui.reale(self, lines, pv, assoluto, rot)
        self._pv_sul_piano = {"pv": pv, "off": off, "note": note, "lines": lines, "assoluto": assoluto, "rot": rot}
        self.canvas.set_preview(q, off, note)
        zone_ui.mostra_strade(self, strade)
        if getattr(q, "zone_nota", ""):
            self.statusBar().showMessage(q.zone_nota, 10000)
        return q

    def rinfresca_anteprima(self):
        """Le zone vietate sono cambiate: l'anteprima sul piano (se c'è e non è quella di un lavoro in corso) si
        rifà con le zone nuove, così non mostra mai un percorso che la testa non farà."""
        ctx = getattr(self, "_pv_sul_piano", None)
        if not ctx or self.ctl.job_active or self.ctl.checking or not self.canvas.has_preview():
            return False
        from . import zone_ui

        q, strade = zone_ui.reale(self, ctx["lines"], ctx["pv"], ctx["assoluto"], ctx["rot"])
        self.canvas.set_preview(q, ctx["off"], ctx["note"])
        zone_ui.mostra_strade(self, strade)
        return True

    def _preview_offset(self, job):
        """Spostamento dell'anteprima salvata (con il rotativo è quella del disegno piatto, che ha il suo)."""
        if job is self.job and getattr(self, "job_preview_off", None) is not None:
            return self.job_preview_off
        return job.out_to_bed

    # ================================================================ testo variabile
    def _variable_texts(self, output_only=False, shapes=None):
        out = []
        for s in (self.editor.doc.shapes if shapes is None else shapes):
            cs = self.editor.doc.layers.get(s.layer)
            if output_only and (s.hidden or cs is None or not cs.output):
                continue
            out.extend(ops.variable_texts(s))
        return out

    def _vars_changed(self):
        for t in self._variable_texts():
            t.invalidate()
        for s in self.editor.doc.all_shapes():  # anche negli altri piani (si vedono in grigio)
            for t in ops.variable_texts(s):
                t.invalidate()
            if any(True for _ in ops.variable_texts(s)):
                s.invalidate()
        self.editor.preview_changed()

    def _advance_variables(self, plate=None):
        """plate: uid del piano inciso (i suoi testi variabili), anche se intanto se ne sta preparando un altro."""
        if not variables.STATE.get("auto") or getattr(self, "_job_is_external", False):
            return
        i = self.editor.doc.plate_index(plate) if plate is not None else None
        texts = self._variable_texts(output_only=True, shapes=None if i is None else self.editor.doc.plates[i].shapes)
        if not texts:
            return
        copies = max(t.var_offset for t in texts) + 1
        variables.advance(copies)
        self.statusBar().showMessage(tr("Testo variabile: prossimo numero {0}", variables.STATE['serial'])
                                     + (tr(", riga CSV {0}", variables.STATE['row'] + 1) if variables.STATE.get("rows") else ""),
                                     10000)

    def variables_dialog(self, *_):
        from .dialogs_vars import VariablesDialog

        dlg = VariablesDialog(self._variable_texts(), self)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()

    # ================================================================ materiali
    # -- livelli di partenza dei progetti nuovi (0.23.4, Richmond)
    LAYER_DEFAULTS_KEY = "layer_defaults"

    def _load_layer_defaults(self):
        """Legge dalle preferenze i livelli di partenza dei progetti nuovi. Preferenza rovinata: valori di fabbrica."""
        import json

        from ..core import document as _doc

        raw = self.qs.value(self.LAYER_DEFAULTS_KEY, "")
        try:
            data = json.loads(raw) if isinstance(raw, str) and raw else {}
        except ValueError:
            data = {}
        _doc.set_user_layers(data if isinstance(data, dict) else {})

    def _layers_to_remember(self):
        """-> {indice: dict} dei livelli di questo progetto diversi da quelli di fabbrica (strumenti esclusi)."""
        from ..core.document import USER_LAYER_MAX, default_layer

        out = {}
        for i, cs in sorted(self.editor.doc.layers.items()):
            if not 0 <= i < USER_LAYER_MAX:
                continue
            # 0.23.18: il materiale applicato vale per questo progetto, non per i progetti nuovi
            d = {k: v for k, v in cs.to_dict().items() if k not in ("index", "material")}
            if d != {k: v for k, v in default_layer(i).to_dict().items() if k not in ("index", "material")}:
                out[i] = d
        return out

    def layers_as_default(self, *_):
        """«Usa questi livelli per i progetti nuovi»: le impostazioni dei livelli di questo progetto (quelle cambiate
        rispetto alla fabbrica) diventano quelle di partenza. Gli altri livelli già ricordati restano. -> livelli salvati."""
        import json

        from ..core import document as _doc

        new = self._layers_to_remember()
        title = tr("Livelli dei progetti nuovi")
        if not new:
            self._info(title, tr("I livelli di questo progetto hanno ancora i valori di fabbrica: cambia velocità, "
                                 "potenza o modalità dei livelli che usi, poi ripeti."))
            return []
        merged = _doc.user_layers()
        merged.update(new)
        self.qs.setValue(self.LAYER_DEFAULTS_KEY, json.dumps({str(k): v for k, v in merged.items()}))
        _doc.set_user_layers(merged)
        names = ", ".join(_doc.default_layer(i, user=True).label() for i in sorted(new))
        self._info(title, tr("I progetti nuovi e i file importati partono con questi livelli: {0}.\n\n"
                             "I livelli di questo progetto non cambiano. Per tornare ai valori di fabbrica: "
                             "Laser → Livelli → «Livelli dei progetti nuovi come di fabbrica».", names))
        return sorted(new)

    def layers_factory(self, *_):
        """I progetti nuovi tornano a partire dai valori di fabbrica dei livelli."""
        from ..core import document as _doc

        had = bool(_doc.user_layers())
        self.qs.remove(self.LAYER_DEFAULTS_KEY)
        _doc.set_user_layers({})
        self._info(tr("Livelli dei progetti nuovi"),
                   tr("I progetti nuovi partono di nuovo con i valori di fabbrica dei livelli.") if had else
                   tr("I progetti nuovi partono già con i valori di fabbrica dei livelli."))
        return had

    def _info(self, title, text):
        """Messaggio informativo; nelle prove senza finestre (FLC_NO_DIALOGS) va solo nella barra di stato."""
        self.statusBar().showMessage(text.split("\n")[0], 8000)
        if not os.environ.get("FLC_NO_DIALOGS"):
            QMessageBox.information(self, title, text)

    def _materials_export(self, *_):
        from .dialogs_materials import export_library

        msg = export_library(self)
        if msg:
            self.statusBar().showMessage(msg, 8000)
        return msg

    def _materials_import(self, *_):
        from .dialogs_materials import import_library

        msg = import_library(self)
        if msg:
            self.statusBar().showMessage(msg, 12000)
        return msg

    def material_library(self, *_):
        cs = self.layers._current_cs()
        dlg = MaterialLibraryDialog(cs, self)
        dlg.apply_requested.connect(lambda m: self.apply_material(cs, m))
        dlg.test_requested.connect(lambda m: QTimer.singleShot(0, lambda: self.material_test(m)))
        dlg.exec()

    # -- libreria materiali e potenza del laser (0.19.2)
    def material_watts(self):
        """Potenza ottica (W) da usare per adattare la libreria materiali, oppure None.
        None = la macchina è il B1 40W della tabella, oppure la potenza non si sa (profilo con una forbice come
        «20–40 W» e nessun valore scritto dall'utente): in quel caso i valori restano quelli della tabella."""
        from ..grbl import optical_watts

        p = self.profile
        if str(getattr(p, "optical_power", "")) == MachineProfile().optical_power:
            return None  # è la macchina della tabella
        try:
            saved = float(self.qs.value(self._watts_key(), 0) or 0)
        except (TypeError, ValueError):
            saved = 0.0
        if saved > 0:
            return saved
        text = str(getattr(p, "optical_power", "") or "")
        nums = re.findall(r"\d+(?:[.,]\d+)?", text.split("(")[0])
        if len(nums) == 1:  # un valore solo: si sa qual è. Una forbice («5–20 W») no: lo dice l'utente
            return optical_watts(text)
        return None

    def set_material_watts(self, watts):
        self.qs.setValue(self._watts_key(), float(watts or 0))

    def _watts_key(self):
        return "material_watts/" + re.sub(r"[^\w.-]+", "_", str(self.profile.name))

    def material_reference(self):
        """La macchina attiva è quella della tabella dei materiali (Longer B1 40W)?"""
        return str(getattr(self.profile, "optical_power", "")) == MachineProfile().optical_power

    def material_ratio(self):
        from ..grbl import optical_watts

        w = self.material_watts()
        ref = optical_watts(MachineProfile().optical_power)
        return (w / ref) if w and ref else None

    def apply_material(self, cs, m):
        if cs is None:
            return
        self.editor.run(f"Materiale: {m.name}", materials.apply_to_layer, m, cs)
        msg = f"{cs.label()}: {m.summary()}"
        if m.thickness > 0:  # 0.23.19: la foto del piano segue lo spessore del pezzo
            from . import autocal_ui

            autocal_ui.cambia_spessore(self, m.thickness)
        if m.defocus:
            msg += tr(" — ricordati di abbassare il fuoco di {0:g} mm", m.defocus)
        self.statusBar().showMessage(msg, 10000)

    def autocal_dialog(self, *_):
        """Laser → Telecamere → Autocalibrazione (0.23.19): spunta, spiegazione, ultimo lavoro, torna indietro."""
        from . import autocal_ui

        return autocal_ui.mostra(self)

    def calibra_piano_dialog(self, *_):
        """Laser → Telecamere → Calibra la telecamera del piano… (0.23.19): tutti i modi in una finestra."""
        from . import calibra_piano

        return calibra_piano.mostra(self)

    def taratura_dialog(self, *_):
        """0.23.11 (funzione in prova): Tara il materiale (in un colpo con la camera, telefono, a occhio, tabella)."""
        if getattr(self, "_tar_dlg", None) is not None:
            self._tar_dlg.raise_()
            self._tar_dlg.activateWindow()
            return self._tar_dlg
        from .dialogs_taratura import TaraturaDialog

        dlg = TaraturaDialog(self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_tar_dlg", None))
        self._tar_dlg = dlg
        dlg.show()
        return dlg

    def learned_materials(self, *_):
        from .dialogs_curves import CurvesDialog

        dlg = CurvesDialog(self)
        dlg.test_requested.connect(lambda: QTimer.singleShot(0, self.material_test))
        self._curves_dlg = dlg
        dlg.exec()
        self._curves_dlg = None

    def material_test(self, seed=None):
        if getattr(self, "_mt_dlg", None) is not None:
            self._mt_dlg.raise_()
            self._mt_dlg.activateWindow()
            if isinstance(seed, materials.Material):
                self._mt_dlg.seed(seed)
            return self._mt_dlg
        head = self.canvas.head_pos()
        dlg = MaterialTestDialog(self.profile, (head.x(), head.y()) if head is not None else None,
                                 seed if isinstance(seed, materials.Material) else None, self,
                                 selection=lambda: (list(self.editor.selection), self.editor.doc))
        self._head_live(dlg)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)

        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "test-materiale"))
        dlg.destroyed.connect(lambda *_: setattr(self, "_mt_dlg", None))
        dlg.finished.connect(self._prova_chiusa)
        self._mt_dlg = dlg
        dlg.show()
        return dlg

    def kerf_dialog(self):
        """Laser → Materiali → Test del kerf (0.25.0, in prova). -> la finestra, oppure None."""
        from .. import admin
        from . import dialogs_kerf

        if not (dialogs_kerf.PER_TUTTI or admin.unlocked(self.qs)):
            return None
        if getattr(self, "_kt_dlg", None) is not None:
            self._kt_dlg.raise_()
            self._kt_dlg.activateWindow()
            return self._kt_dlg
        dlg = dialogs_kerf.KerfDialog(self)
        self._head_live(dlg)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "test-kerf"))
        dlg.destroyed.connect(lambda *_: setattr(self, "_kt_dlg", None))
        dlg.finished.connect(self._prova_chiusa)
        self._kt_dlg = dlg
        dlg.show()
        return dlg

    def _head_bed_now(self):
        """Dove si trova ora la testa sul piano (mm), o None se non si sa (macchina non collegata)."""
        head = self.canvas.head_pos()
        return (head.x(), head.y()) if head is not None else None

    def _head_live(self, dlg):
        """0.23.18 (rapporto 7DE2): il pulsante «dove si trova ora la testa» della finestra segue la macchina."""
        from .head_here import HeadHere

        return HeadHere(dlg, self._head_bed_now)

    def _prova_chiusa(self, *_):
        """0.25.0: chiusa la finestra di una prova, la sua anteprima non resta sul piano."""
        if getattr(self, "_prova_mostrata", False):
            self._prova_mostrata = False
            if not (self.ctl.job_active or self.ctl.checking):
                self.canvas.clear_preview()

    def _test_job_action(self, kind, job, name):
        """Anteprima / contorno / salva / avvia di un lavoro di prova (test materiale, prova della scansione)."""
        if kind == "show":  # 0.25.0: solo l'anteprima sul piano; il lavoro da avviare non cambia
            if not (self.ctl.job_active or self.ctl.checking) and job.lines:
                pv = job.preview if job.preview is not None else gcode_preview.parse(job.lines, profile=self.profile)
                self.mostra_anteprima(job, pv, job.out_to_bed, tr("qui verrà inciso"))
                self._prova_mostrata = True
        elif kind == "preview":
            self.preview_job(job)
        elif kind == "frame":
            if not self.ctl.connected:
                self.show_external_job(job)
                self.statusBar().showMessage(tr("Connetti la macchina per il contorno: intanto il test è mostrato sul piano"), 5000)
            else:
                self.frame_job("box", job)
        elif kind == "save":
            self.save_gcode(job, name)
        elif kind == "start":
            self.show_external_job(job)
            self._job_is_external = True
            self.start_job(job)

    def scan_offset_dialog(self, *_):
        """Laser → Configurazione della macchina → Correzione della scansione avanti e indietro (tabella del profilo e prova da incidere)."""
        if getattr(self, "_so_dlg", None) is not None:
            self._so_dlg.raise_()
            self._so_dlg.activateWindow()
            return self._so_dlg
        from .dialogs_scan import ScanOffsetDialog

        head = self.canvas.head_pos()
        dlg = ScanOffsetDialog(self.profile, (head.x(), head.y()) if head is not None else None, self)
        self._head_live(dlg)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "prova-scansione"))
        dlg.saved.connect(lambda: self.statusBar().showMessage(
            tr("Correzione della scansione salvata nel profilo «{0}»", self.profile.name), 5000))
        dlg.destroyed.connect(lambda *_: setattr(self, "_so_dlg", None))
        self._so_dlg = dlg
        dlg.show()
        return dlg

    # ================================================================ 0.23.19: Calibra gli assi (per tutti dalla 1.0)
    def calibra_assi_dialog(self):
        """Laser → Configurazione della macchina → Calibra gli assi: la finestra scrive $100/$101
        nella scheda. -> la finestra, oppure None."""
        from .. import admin
        from . import dialogs_calibra_assi

        if not (dialogs_calibra_assi.PER_TUTTI or admin.unlocked(self.qs)):
            return None
        if getattr(self, "_ca_dlg", None) is not None:
            self._ca_dlg.raise_()
            self._ca_dlg.activateWindow()
            return self._ca_dlg
        from .dialogs_calibra_assi import CalibraAssiDialog

        dlg = CalibraAssiDialog(self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.action.connect(lambda kind, job: self._test_job_action(kind, job, "calibra-assi"))
        dlg.destroyed.connect(lambda *_: setattr(self, "_ca_dlg", None))
        self._ca_dlg = dlg
        dlg.show()
        return dlg

    def calibrazioni_esistenti(self):
        """Le calibrazioni che dipendono dai passi della macchina e che ci sono su questo PC (per «da ricontrollare»)."""
        out = set()
        try:
            from ..camera import camera_file
            if os.path.exists(camera_file()):
                out.add("camera_piano")
        except Exception:  # noqa: BLE001
            pass
        try:
            from ..head_camera import head_file
            if os.path.exists(head_file()):
                out.add("camera_testa")
        except Exception:  # noqa: BLE001
            pass
        return out

    def _axis_cal_alla_connessione(self, settings=None):
        if getattr(self, "_axis_cal_visto", False):
            return None
        self._axis_cal_visto = True
        return self._check_axis_cal(settings)

    def _check_axis_cal(self, settings=None):
        """0.23.19: la scheda ha conservato la calibrazione degli assi? -> "persa" | "tenuta" | "altro" |
        None. Persa: avviso non bloccante. Altri valori ancora: qualcuno li ha cambiati, la memoria si cancella."""
        cal = getattr(self.profile, "axis_cal", None) or {}
        if not cal.get("prima") or not cal.get("dopo"):
            return None
        s = settings if settings is not None else self.ctl.board_settings
        try:
            ora = (float(s[100]), float(s[101]))
        except (KeyError, TypeError, ValueError):
            return None
        toll = 0.0015
        if all(abs(a - b) <= toll for a, b in zip(ora, cal["dopo"])):
            return "tenuta"
        if all(abs(a - b) <= toll for a, b in zip(ora, cal["prima"])):
            # 1.0: «Fai l'homing» è solo un suggerimento e dopo un'accensione c'è sempre: non deve coprire questo avviso
            if not self.banner.isVisible() or getattr(self, "_banner_hint", False):
                self.show_banner(tr("La scheda non ha conservato la calibrazione degli assi (X è tornato a {0:.3f}).",
                                    ora[0]), "info", [(tr("Apri Calibra gli assi"), lambda: (self.banner.hide(),
                                                                                            self.calibra_assi_dialog()))])
            return "persa"
        self.profile.axis_cal, self.profile.axis_redo = {}, []
        if self.ctl.port != SIM_PORT:
            try:
                self.profile.save()
            except OSError:
                pass
        return "altro"

    def _zone_dopo_calibrazione(self, job):
        """0.23.19: zone disegnate prima della calibrazione degli assi: all'avvio di un lavoro lo si dice
        una volta. -> True per andare avanti."""
        p = self.profile
        if "zone" not in (getattr(p, "axis_redo", None) or []) or not getattr(p, "zones", None):
            return True
        from .dialogs_calibra_assi import spostamento_mm

        cal = getattr(p, "axis_cal", None) or {}
        n = spostamento_mm(p, cal.get("correzione") or (0.0, 0.0))
        box = QMessageBox(QMessageBox.Warning, tr("Zone vietate"), tr(
            "Le zone vietate sono state disegnate prima della calibrazione degli assi: possono essere spostate fino a "
            "{0} mm.", f"{n:g}".replace(".", ",")), QMessageBox.NoButton, self)
        b_zone = box.addButton(tr("Controlla le zone"), QMessageBox.RejectRole)
        b_ok = box.addButton(tr("Sono giuste, avvia"), QMessageBox.AcceptRole)
        box.setDefaultButton(b_zone)
        box.exec()
        if box.clickedButton() is b_ok:
            p.axis_redo = [k for k in p.axis_redo if k != "zone"]
            if self.ctl.port != SIM_PORT:
                try:
                    p.save()
                except OSError:
                    pass
            return True
        if box.clickedButton() is b_zone:
            self.zones_dialog()
        return False

    HELP_LEVELS = ("principiante", "normale", "esperto")

    def help_level(self):
        """Impostazioni → Livello di aiuto. Chi aggiorna dalla 0.12: nomi accesi → principiante, esperto → esperto."""
        v = self.qs.value("help_level", "")
        if v in self.HELP_LEVELS:
            return v
        if self.qs.value("expert_mode", False) in (True, "true", "1", 1):
            return "esperto"
        if self.qs.value("cmd_labels", False) in (True, "true", "1", 1):
            return "principiante"
        return "normale"

    def set_help_level(self, level, quiet=False):
        """principiante: nomi sotto i comandi e accanto ai segni, spiegazioni, suggerimenti;
        normale: spiegazioni e suggerimenti; esperto: nessuno dei tre. Gli avvisi di sicurezza restano sempre."""
        from . import cmd_labels

        level = level if level in self.HELP_LEVELS else "normale"
        self.qs.setValue("help_level", level)
        for k, lv in (("help_beginner", "principiante"), ("help_normal", "normale"), ("help_expert", "esperto")):
            if self.acts[k].isChecked() != (lv == level):
                self.acts[k].setChecked(lv == level)
        names = level == "principiante"
        if names or getattr(self, "_names_applied", False):
            cmd_labels.apply(self, names)
        self._names_applied = names
        self.canvas.set_marker_labels(names)
        self.canvas.hide_marker_hint()
        if level == "esperto" and getattr(self, "_banner_hint", False) and self.banner.isVisible():
            self.banner.hide()
        if not quiet:
            self.statusBar().showMessage({
                "principiante": tr("Livello di aiuto: principiante (nomi sotto i comandi e spiegazioni)"),
                "normale": tr("Livello di aiuto: normale (spiegazioni passando sui segni)"),
                "esperto": tr("Livello di aiuto: esperto (meno scritte; gli avvisi di sicurezza restano)")}[level], 5000)

    def expert_mode(self):
        return self.help_level() == "esperto"

    def wifi_wizard(self, *_):
        """Impostazioni → Collegamento Wi-Fi del laser… (0.18.17). -> l'indirizzo salvato («tcp://…») o None."""
        from .dialogs_wifi import WifiWizard

        dlg = WifiWizard(self)
        self._wifi_dlg = dlg
        dlg.start()
        if not os.environ.get("FLC_NO_DIALOGS"):
            dlg.exec()
            self._wifi_dlg = None
            self.refresh_ports()
            return dlg.result
        return dlg

    def setup_wizard(self, *_, first=False):
        """Impostazioni → Configurazione guidata della macchina (anche al primo avvio)."""
        from .dialogs_setup import SetupWizard

        dlg = SetupWizard(self, first=first)
        self._setup_dlg = dlg
        res = dlg.exec()
        self._setup_dlg = None
        return res

    def phone_dialog(self, *_):
        """Laser → Controllo dal telefono (acceso/spento, codice QR, mini guida)."""
        if getattr(self, "_ph_dlg", None) is not None:
            if self._ph_dlg.isMinimized():
                self._ph_dlg.showNormal()
            self._ph_dlg.raise_()
            self._ph_dlg.activateWindow()
            return self._ph_dlg
        from .phone_ui import PhoneDialog

        dlg = PhoneDialog(self.phone, self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_ph_dlg", None))
        self._ph_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def photo_from_phone(self, data):
        """Foto del test materiale arrivata dal telefono: apre il Test materiale e la legge."""
        from .dialogs_testphoto import decode_image

        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        dlg = self.material_test()
        if dlg is None:
            return None
        dlg.raise_()
        return dlg.analyze_image(decode_image(data))

    def plate_from_phone(self, data):
        """0.19.0: foto del piano di lavoro arrivata dal telefono: va al pannello Camera, che la fa allineare sui 4
        angoli e la mette sotto il piano."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        return self.camera.plate_photo(data)

    # ------------------------------------------------------------- 0.23.16: pause di raffreddamento
    def _cool_setup(self):
        from .. import raffreddamento

        p = self.profile
        self.ctl.cool = raffreddamento.settings(p)
        park = None
        try:
            bed = p.park_point(10.0) or p.home_point(10.0)
            if bed is not None:
                park = p.to_machine(*bed)
        except Exception:  # noqa: BLE001 — senza punto la testa resta dov'è
            park = None
        self.ctl.cool_park = park

    def cool_dialog(self, *_):
        """Laser → Sicurezza → Pause di raffreddamento… (anche in Impostazioni → Preferenze → Macchina)."""
        from .raffreddamento_ui import CoolDialog

        dlg = CoolDialog(self)
        if dlg.exec() == QDialog.Accepted:
            dlg.apply()
            self.cool_refresh()
        return dlg

    def cool_refresh(self):
        """0.23.16: la riga delle pause di raffreddamento nel pannello Laser e nel Banco."""
        for owner in (getattr(self, "laser", None), getattr(getattr(self, "banco", None), "flow", None)):
            if owner is not None and hasattr(owner, "cool_refresh"):
                try:
                    owner.cool_refresh(self.profile)
                except Exception:  # noqa: BLE001
                    from .. import diag

                    diag.ignored("riga delle pause di raffreddamento")

    def _cool_paused(self, info):
        from .raffreddamento_ui import show_pause

        return show_pause(self, info)

    def _cool_note(self, text):
        box = getattr(self, "_pause_box", None)
        if box is not None and hasattr(box, "set_note"):
            box.set_note(text)
        self.statusBar().showMessage(text, 10000)

    def aggiorna_icona_costi(self, valuta=None):
        """0.23.19 (issue #38): la monetina dei costi diventa il simbolo della valuta scelta nella finestra dei costi
        (€ di serie), in basso a sinistra e nel menu."""
        try:
            if valuta is None:
                from .. import costi
                from ..profile import config_dir

                arch = getattr(self, "costi", None) or costi.Archivio(config_dir())
                valuta = arch.generali.get("valuta") or costi.VALUTA_DEF
            if getattr(self, "sb_costs", None) is not None:
                self.sb_costs.setIcon(style.icon_valuta(valuta, size=16))
            act = getattr(self, "acts", {}).get("costs")
            if act is not None:
                act.setIcon(style.icon_valuta(valuta, size=20))
        except Exception:  # noqa: BLE001
            pass  # un'icona non vale un errore all'avvio

    def costs_dialog(self, *_):
        """Laser → Ore, costi e manutenzione → Costi e preventivo del lavoro (0.23.16)."""
        from .costi_ui import apri

        return apri(self)

    def hours_dialog(self, *_):
        """Laser → Ore, costi e manutenzione → Ore di lavoro e manutenzione (0.23.15)."""
        if getattr(self, "_ore_dlg", None) is not None:
            self._ore_dlg.raise_()
            return self._ore_dlg
        from .contaore_ui import ContaoreDialog

        dlg = ContaoreDialog(self, self.ore)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_ore_dlg", None))
        self._ore_dlg = dlg
        dlg.show()
        return dlg

    def fire_guard_dialog(self, *_):
        """Laser → Sicurezza → Guardia fiamme (attivazione, sensibilità e prova dal vivo con la camera)."""
        if getattr(self, "_fg_dlg", None) is not None:
            self._fg_dlg.raise_()
            return self._fg_dlg
        from .fire_ui import FireGuardDialog

        dlg = FireGuardDialog(self.fire, self)
        dlg.setModal(False)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.destroyed.connect(lambda *_: setattr(self, "_fg_dlg", None))
        self._fg_dlg = dlg
        dlg.show()
        return dlg

    # ================================================================ aiuto
    def claude_dialog(self, *_):
        from .dialogs_claude import ClaudeDialog

        ClaudeDialog(self.remote, self).exec()

    def imposta_collegamento_claude(self, on):
        """0.23.19: accende o spegne il collegamento con Claude e ricorda la scelta. -> True se ora è come chiesto."""
        from .. import remote

        if self.remote is None:
            return not on
        remote.scrivi_scelta(on)
        if on:
            return self.remote.accendi()
        self.remote.spegni()
        return True

    def _chiedi_collegamento_claude(self):
        """0.23.19: una volta sola, per chi aveva già collegato FreeLaserCut a Claude prima di questa versione."""
        from .. import remote

        if remote.leggi_scelta() is not None:
            return
        box = QMessageBox(QMessageBox.Question, tr("Collegamento con Claude"), tr(
            "Su questo PC FreeLaserCut era collegato a Claude (MCP). Da questa versione il collegamento è spento "
            "finché non lo accendi tu, così nessun altro programma può comandare FreeLaserCut senza che tu lo "
            "sappia.\n\nVuoi tenerlo acceso? Puoi cambiare idea quando vuoi da Aiuto → Collega a Claude (MCP)."),
            QMessageBox.NoButton, self)
        tieni = box.addButton(tr("Tienilo acceso"), QMessageBox.AcceptRole)
        box.addButton(tr("Spegnilo"), QMessageBox.RejectRole)
        box.setDefaultButton(tieni)
        box.exec()
        scelto = box.clickedButton()
        if scelto is None:  # finestra chiusa senza scegliere: resta com'era e lo si richiede al prossimo avvio
            return
        self.imposta_collegamento_claude(scelto is tieni)

    @staticmethod
    def _real_screen():
        return QGuiApplication.platformName() not in ("offscreen", "minimal")

    def _camera_default_first_install(self):
        """0.23.6 (Ale, dopo la domanda di Schivo): su un PC dove FreeLaserCut non è mai stato usato si parte con
        «Nessuna telecamera», così all'avvio non si accende la webcam del PC; chi ha una camera sul piano o sulla
        testa la sceglie con ⟳. Chi lo usava già (avviso di sicurezza già letto, configurazione guidata già proposta
        o una camera già scelta) non cambia niente."""
        from ..profile import FIRST_RUN_FLAG

        qs = self.qs
        # le stesse condizioni dell'avviso di sicurezza del primo avvio: mai nelle prove automatiche (senza schermo),
        # che partono sempre da una cartella vuota e la ricerca delle camere la devono trovare com'era
        if os.environ.get("FLC_NO_FIRST_RUN") or os.path.exists(os.path.join(config_dir(), FIRST_RUN_FLAG)) \
                or not self._real_screen():
            return
        if any(qs.value(k) not in (None, "") for k in ("camera_choice", "head_camera_choice", "setup_wizard_offered",
                                                         "setup_wizard_done")):
            return
        qs.setValue("camera_choice", "none")
        qs.setValue("camera_none_default", True)  # per la scritta nel pannello: non è una scelta della persona

    def _first_run_notice(self):
        """Una volta sola, su un PC nuovo: la configurazione guidata. 1.0: le regole di sicurezza sono nelle
        avvertenze, accettate prima che si apra questa finestra (ui/dialogs_avvertenze.py)."""
        from ..profile import FIRST_RUN_FLAG

        flag = os.path.join(config_dir(), FIRST_RUN_FLAG)
        if os.path.exists(flag) or os.environ.get("FLC_NO_FIRST_RUN") \
                or QGuiApplication.platformName() in ("offscreen", "minimal"):
            return
        try:
            with open(flag, "w", encoding="utf-8") as fh:
                fh.write("avviso letto\n")
        except OSError:
            pass
        if not self.qs.value("setup_wizard_done", False) in (True, "true", "1", 1):
            self.qs.setValue("setup_wizard_offered", True)
            self.setup_wizard(first=True)

    def _offer_setup(self):
        """Chi aggiorna da una versione precedente: una volta sola propongo la configurazione guidata."""
        if self.qs.value("setup_wizard_done", False) in (True, "true", "1", 1) or \
                self.qs.value("setup_wizard_offered", False) in (True, "true", "1", 1) or self.banner.isVisible():
            return
        if os.environ.get("FLC_NO_FIRST_RUN") or QGuiApplication.platformName() in ("offscreen", "minimal"):
            return
        from ..profile import FIRST_RUN_FLAG

        # PC nuovo: ci pensa il primo avvio (avviso di sicurezza, poi la configurazione). Questo timer scatta anche
        # mentre l'avviso è aperto, e la striscia «Novità» resterebbe sotto la configurazione appena fatta.
        if not os.path.exists(os.path.join(config_dir(), FIRST_RUN_FLAG)) or getattr(self, "_setup_dlg", None):
            return
        self.qs.setValue("setup_wizard_offered", True)
        self.show_banner(tr("Novità: la configurazione guidata della macchina. Poche domande (modello, angolo dello 0, "
                            "prova delle frecce) perché testa e lavoro compaiano nel punto giusto del piano."), "info",
                         [(tr("Apri"), lambda: (self.banner.hide(), self.setup_wizard())),
                          (tr("Più tardi"), self.banner.hide)], hint=True)

    # ---------------------------------------------------------------- versione per Linux (0.18.0)
    def linux_notice_dialog(self):
        """Finestra che spiega come si collauda la versione per Linux (senza aprirla: la usano anche le prove)."""
        from .. import linux

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle(tr("FreeLaserCut per Linux"))
        box.setTextFormat(Qt.RichText)
        box.setText(tr(
            "<b>Questa è la versione di FreeLaserCut per Linux.</b><br><br>"
            "È lo stesso programma della versione per Windows: viene costruita dallo stesso codice, esce insieme a lei "
            "con lo stesso numero di versione e passa le stesse prove automatiche.<br><br>"
            "<b>Una differenza importante:</b> lo sviluppo e le prove con il laser e la camera veri si fanno su "
            "Windows. Su Linux non si possono ripetere a ogni versione, perché distribuzioni, desktop e "
            "configurazioni sono troppi. Per questo <b>il collaudo su Linux lo fa chi installa il programma, sul "
            "proprio computer</b>.<br><br>"
            "Se qualcosa non va come dovrebbe (porta USB, camera, finestre, lavoro sulla macchina, aggiornamento…) "
            "segnalalo da <i>Aiuto → Invia un rapporto all'assistenza</i>. Il rapporto contiene già la distribuzione, "
            "il desktop e le informazioni tecniche: basta raccontare cosa è successo. Ogni rapporto serve a "
            "correggere il problema per tutti nelle versioni successive.<br><br>"
            "Questo messaggio compare una volta sola: lo ritrovi in <i>Aiuto → FreeLaserCut per Linux: collaudo e "
            "segnalazioni</i>."))
        box.desktop_check = None
        app = linux.appimage_path()
        if app and not linux.desktop_installed_for(app):
            from PySide6.QtWidgets import QCheckBox

            cb = QCheckBox(tr("Aggiungi FreeLaserCut al menu delle applicazioni e apri con FreeLaserCut i progetti .flcut"))
            cb.setChecked(True)
            box.setCheckBox(cb)
            box.desktop_check = cb
        box.report_btn = box.addButton(tr("Invia un rapporto…"), QMessageBox.ActionRole)
        ok = box.addButton(tr("Ho capito"), QMessageBox.AcceptRole)
        box.setDefaultButton(ok)
        return box

    def linux_notice(self, force=False):
        """Su Linux, una volta sola (o da Aiuto): come si collauda e come si segnala un problema."""
        from .. import linux

        if not linux.is_linux():
            return None
        if not force:
            if self.qs.value("linux_notice_seen", False) in (True, "true", "1", 1) or os.environ.get("FLC_NO_FIRST_RUN") \
                    or QGuiApplication.platformName() in ("offscreen", "minimal"):
                return None
            if QApplication.activeModalWidget() is not None or not self.isVisible():
                QTimer.singleShot(3000, self.linux_notice)  # c'è già l'avviso di sicurezza o la configurazione
                return None
        box = self.linux_notice_dialog()
        box.exec()
        self.qs.setValue("linux_notice_seen", True)
        if box.desktop_check is not None and box.desktop_check.isChecked():
            self.linux_add_to_menu(quiet=True)
        if box.clickedButton() is box.report_btn:
            QTimer.singleShot(0, self.send_report_dialog)
        return box

    def linux_add_to_menu(self, *_, quiet=False):
        """Aiuto → Aggiungi FreeLaserCut al menu delle applicazioni (solo AppImage)."""
        from .. import linux

        app = linux.appimage_path()
        if not app:
            return None
        try:
            files = linux.install_desktop(app, os.path.join(ASSETS, "logo.png"))
        except OSError as exc:
            QMessageBox.warning(self, tr("Menu delle applicazioni"), tr("Non riesco a scrivere i file del menu:\n{0}", exc))
            return None
        if not quiet:
            QMessageBox.information(self, tr("Menu delle applicazioni"), tr(
                "FreeLaserCut è nel menu delle applicazioni e apre i progetti .flcut con il doppio clic. Se sposti il "
                "file AppImage, ripeti questo comando.\n\nFile scritti:\n{0}", "\n".join(files)))
        else:
            self.statusBar().showMessage(tr("FreeLaserCut aggiunto al menu delle applicazioni"), 6000)
        return files

    def send_report_dialog(self, *_):
        """Aiuto → Invia un rapporto all'assistenza (0.17.7)."""
        from .dialogs_report import ReportDialog

        dlg = ReportDialog(self)
        self._report_dlg = dlg
        dlg.exec()
        self._report_dlg = None
        return dlg

    def request_laser_dialog(self, *_):
        """Aiuto → Chiedi di aggiungere il tuo laser (0.23.7)."""
        from .dialogs_laser_request import open_request

        return open_request(self, self)

    def make_support_report(self, path=None):
        """Aiuto → Crea rapporto per l'assistenza: un .zip da allegare a una segnalazione."""
        from .. import diag

        if not path:
            base = os.path.join(os.path.expanduser("~"), "Desktop")
            if not os.path.isdir(base):
                base = os.path.expanduser("~")
            start = os.path.join(base, time.strftime("FreeLaserCut-rapporto-%Y%m%d-%H%M.zip"))
            path, _ = QFileDialog.getSaveFileName(self, tr("Crea rapporto per l'assistenza"), start, tr("Archivio zip (*.zip)"))
        if not path:
            return None
        try:
            names = diag.make_report(path, self, self.comm_log)
        except OSError as ex:
            QMessageBox.warning(self, tr("Crea rapporto per l'assistenza"), tr("Non riesco a creare il file:\n{0}", ex))
            return None
        box = QMessageBox(self)
        box.setWindowTitle(tr("Rapporto creato"))
        box.setIcon(QMessageBox.Information)
        box.setText(tr("<b>Rapporto pronto</b><br>{0}", html.escape(path)))
        box.setInformativeText(tr("Allegalo a una segnalazione su GitHub (Issues) o mandalo a chi ti aiuta. "
                                  "Contiene: {0}.\nNiente progetti, immagini o dati personali.", ", ".join(names)))
        open_b = box.addButton(tr("Apri la cartella"), QMessageBox.ActionRole)
        box.addButton(QMessageBox.Ok)
        box.exec()
        if box.clickedButton() is open_b:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
        return path

    def _job_stalled(self, msg, path):
        """Il lavoro non avanza e la macchina è ferma: lo dico e salvo il registro (resta tutto com'è)."""
        self.statusBar().showMessage(tr("Il lavoro sembra fermo ({0}). Registro salvato: per farti aiutare usa "
                                        "Aiuto → Crea rapporto per l'assistenza.", msg), 20000)

    YOUTUBE = "https://www.youtube.com/@FreeLaserCut"

    def open_youtube(self, *_):
        """Aiuto → Video tutorial su YouTube (si apre nel browser)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl(self.YOUTUBE))

    def export_profile(self, *_, path=None):
        """Laser → Configurazione della macchina → Esporta il profilo della macchina (file .flcprofile)."""
        from .. import profile_share

        if not path:
            start = os.path.join(os.path.expanduser("~"), re.sub(r"[^\w\- ]+", "_", self.profile.name).strip() +
                                 profile_share.EXT)
            path, _ = QFileDialog.getSaveFileName(self, tr("Esporta il profilo della macchina"), start,
                                                  tr("Profilo FreeLaserCut (*{0})", profile_share.EXT))
        if not path:
            return None
        if not path.lower().endswith(profile_share.EXT):
            path += profile_share.EXT
        try:
            profile_share.export_profile(self.profile, path)
        except OSError as ex:
            QMessageBox.warning(self, tr("Esporta il profilo della macchina"), tr("Non riesco a salvare il file:\n{0}", ex))
            return None
        self.statusBar().showMessage(tr("Profilo «{0}» esportato: {1}", self.profile.name, path), 8000)
        return path

    def import_profile(self, *_, path=None):
        """Laser → Configurazione della macchina → Importa un profilo macchina: controllato, segnato «dalla comunità», assi da provare."""
        from .. import profile_share

        if not path:
            path, _ = QFileDialog.getOpenFileName(
                self, tr("Importa un profilo macchina"), os.path.expanduser("~"),
                tr("Profili macchina (*{0} *{1});;Profilo FreeLaserCut (*{0});;Profilo del produttore (*{1})",
                   profile_share.EXT, profile_share.DEVICE_EXT))
        if not path:
            return None
        try:
            p = profile_share.read_any(path)
        except ValueError as ex:
            QMessageBox.warning(self, tr("Importa un profilo macchina"), tr("Profilo non importato: {0}", ex))
            return None
        base, n = p.name, 2
        while os.path.exists(p.path()):  # non sovrascrivo un profilo che c'è già
            p.name = f"{base} ({n})"
            n += 1
        if p.source == profile_share.MAKER:  # 0.25.2: quello di un altro utente resta come l'ha provato lui
            p.nuova_macchina()
        try:
            os.makedirs(os.path.dirname(p.path()), exist_ok=True)
            p.save()
        except OSError as ex:
            QMessageBox.warning(self, tr("Importa un profilo macchina"), tr("Non riesco a salvare il profilo:\n{0}", ex))
            return None
        if p.source == profile_share.MAKER:
            msg = tr("Profilo «{0}» importato dal file del produttore ({1:g} × {2:g} mm, {3} baud, potenza S0–S{4:g}"
                     "{5}).\n\nCollegando la macchina, area di lavoro e velocità si rileggono dalla scheda. Prima di "
                     "incidere fai la prova delle frecce (Impostazioni → Configurazione guidata).\n\nUsarlo adesso?",
                     p.name, p.bed_x, p.bed_y, p.baud, p.s_max,
                     tr(", correzione della scansione per {0} velocità", len(p.scan_offsets)) if p.scan_offsets else "")
        else:
            msg = tr("Profilo «{0}» importato ({1:g} × {2:g} mm, {3}).\n\nViene da un altro utente: prima di incidere "
                     "controlla area di lavoro e potenza e fai la prova delle frecce (Impostazioni → Configurazione "
                     "guidata).\n\nUsarlo adesso?", p.name, p.bed_x, p.bed_y, profile_share.COMMUNITY)
        r = QMessageBox.question(self, tr("Importa un profilo macchina"), msg)
        if r == QMessageBox.Yes:
            self.set_active_profile(p)
        return p

    def show_support(self):
        from .dialogs_support import SupportDialog

        SupportDialog(self).exec()

    def show_shortcuts(self):
        """0.19.5: una finestra con l'elenco ordinato (una scorciatoia per riga, tasto in grassetto) e la ricerca."""
        from .shortcuts import ShortcutsDialog

        dlg = getattr(self, "_shortcuts_dlg", None)
        if dlg is None:
            dlg = self._shortcuts_dlg = ShortcutsDialog(self)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def show_about(self):
        from .. import __codename__

        name = f"{__version__} «{__codename__}»" if __codename__ else __version__
        self._novita_link()
        QMessageBox.about(self, tr("FreeLaserCut"), tr("<h3>FreeLaserCut (FLC) {0}</h3>Software libero di incisione laser per macchine GRBL, con profilo nativo per il Longer B1 40W.<br>Di fringuello79 · licenza GNU GPL 3.0 o successiva · nessuna garanzia.<br>Ti è utile? Puoi sostenerne lo sviluppo da <i>Aiuto → Sostieni FreeLaserCut</i>.<br><br>Caratteri Inter e JetBrains Mono (SIL OFL) · icone Lucide (ISC) · font a linea singola Hershey.", name)
                          + "<br>" + self.codev_line()  # 0.22.2
                          + "<br><br><a href=\"flc:novita\">" + tr("Novità delle versioni") + "</a>"  # 0.23.12
                          + (tr("<br><br><b>Versione per macOS (anteprima).</b> Stesso codice e stesse prove "
                                "automatiche della versione per Windows; è la prima per Mac e il collaudo con laser e "
                                "camera veri lo fa chi la usa. Problemi? <i>Aiuto → Invia un rapporto "
                                "all'assistenza</i>.") if sys.platform == "darwin" else "")
                          + (tr("<br><br><b>Versione per Linux.</b> Stesso codice e stesse prove automatiche della versione "
                                "per Windows; il collaudo con laser e camera veri lo fa chi la usa. Problemi? "
                                "<i>Aiuto → Invia un rapporto all'assistenza</i>.") if _is_linux() else ""))

    # ------------------------------------------------------------------ 0.23.12: Novità delle versioni
    def show_whats_new(self, *_):
        """Aiuto → Novità delle versioni. -> la finestra (non modale, una sola)."""
        from . import dialogs_novita

        return dialogs_novita.apri(self)

    def _novita_link(self):
        """Il collegamento «Novità delle versioni» della finestra Informazioni: un indirizzo interno («flc:novita»)
        che chiude la finestra Informazioni e apre l'elenco. Non passa dalla rete."""
        if getattr(MainWindow, "_novita_handler", None) is None:
            from PySide6.QtCore import QObject, Slot
            from PySide6.QtGui import QDesktopServices

            class _Apri(QObject):
                @Slot("QUrl")
                def apri(self, url):
                    win = getattr(MainWindow, "_novita_win", None)
                    if win is None or url.path() != "novita":
                        return
                    m = QApplication.activeModalWidget()
                    if m is not None:
                        m.close()
                    QTimer.singleShot(0, win.show_whats_new)

            MainWindow._novita_handler = _Apri()
            QDesktopServices.setUrlHandler("flc", MainWindow._novita_handler, "apri")
        MainWindow._novita_win = self

    def _novita_avvio(self):
        """All'avvio: solo numeri di versione, il file delle novità non si legge. Se il programma è appena stato
        aggiornato, la striscia si decide più tardi, a finestra aperta (_novita_striscia)."""
        from .. import novita

        if getattr(self, "_window_token", ""):
            return  # una finestra in più non racconta di nuovo l'aggiornamento
        try:
            def letta(chiave):
                return novita.numero(impostazioni.testo(self.qs, chiave, ""))

            attuale = novita.numero(__version__)
            vista0, ultima0 = letta(novita.CHIAVE_VISTA), letta(novita.CHIAVE_ULTIMA)
            vista, ultima, agg = novita.all_avvio(attuale, vista0, ultima0, letta(novita.CHIAVE_NOTE),
                                                  getattr(self, "_novita_prima", False))
            for chiave, prima, dopo in ((novita.CHIAVE_VISTA, vista0, vista), (novita.CHIAVE_ULTIMA, ultima0, ultima)):
                if dopo and dopo != prima:
                    self.qs.setValue(chiave, ".".join(str(x) for x in dopo))
            if agg is not None:
                QTimer.singleShot(self.NOVITA_STRISCIA_MS, lambda: self._novita_striscia(agg[0], agg[1]))
        except Exception:  # noqa: BLE001 — è un'informazione in più: non deve mai disturbare l'avvio
            _diag.ignored("novità delle versioni all'avvio")

    NOVITA_STRISCIA_MS = 2500

    def _novita_striscia(self, da, dal_programma):
        """«FreeLaserCut aggiornato alla …»: solo dopo un aggiornamento, solo con due o più versioni saltate o se le
        note non sono già state mostrate dal programma, e mai sopra un'altra striscia (prima quelle di sicurezza)."""
        from .. import novita

        try:
            if self.banner.isVisible() or self.ctl.job_active:
                return None
            attuale = novita.numero(__version__)
            versioni, _motivo = novita.carica()
            r = novita.striscia(versioni, da, attuale, dal_programma)
            if r is None:
                return None
            n, sicurezza = r
            nome = ".".join(str(x) for x in attuale)
            text = (tr("FreeLaserCut aggiornato alla {0}: {1} versioni dall'ultima volta.", nome, n) if n and n >= 2
                    else tr("FreeLaserCut aggiornato alla {0}.", nome))
            if sicurezza:
                text += " " + tr("Comprende correzioni di sicurezza.")
            self.show_banner(text, "info", [(tr("Guarda le novità"), lambda: (self.banner.hide(), self.show_whats_new())),
                                            (tr("Ok"), self.banner.hide)])
            return text
        except Exception:  # noqa: BLE001
            _diag.ignored("striscia delle novità")
            return None

    # ------------------------------------------------------------------ 0.22.2: il Banco non si è aperto
    def banco_fallback_banner(self, reason):
        """La fascia quando la rete del Banco è intervenuta (0.23.18, K2). reason: "gradino2" (Banco aperto senza la
        disposizione salvata), "gradino3" (anche senza l'Officina sul secondo monitor), "scala" (non si è aperto nemmeno
        così: da ora la Classica)."""
        if reason == "gradino2":
            text = tr("L'ultima volta l'interfaccia Banco non si è aperta: questa volta l'ho aperta senza la disposizione "
                      "salvata della finestra (quella di prima è messa da parte). Mandaci un rapporto, così capiamo perché.")
        elif reason == "gradino3":
            text = tr("L'interfaccia Banco non si apriva: questa volta l'ho aperta senza la disposizione salvata e con "
                      "l'Officina sul secondo monitor spenta (la riaccendi da Impostazioni). Mandaci un rapporto, così "
                      "capiamo perché.")
        else:
            text = tr("FreeLaserCut non è riuscito ad aprirsi con l'interfaccia Banco, nemmeno senza la disposizione "
                      "salvata: da ora usa la Classica. Mandaci un rapporto, così capiamo perché.")
        buttons = [(tr("Manda un rapporto"), self.acts["send_report"].trigger)]
        if reason == "scala":
            buttons.append((tr("Riprova il Banco"), self.retry_banco))
        self.banco_fallback = reason
        self.show_banner(text, "warn", buttons)

    def retry_banco(self):
        from . import banco

        banco.guard_retry(self.qs)
        self._restart = True
        if not self.close():
            self._restart = False

    def keep_classic(self):
        from . import banco

        banco.guard_keep_classic(self.qs)
        self.banner.hide()

    @staticmethod
    def codev_line():
        """0.22.2: «Co-sviluppatori: Evoluzione2 e Stefano Modena» (i nomi stanno solo in thanks.CODEV)."""
        from .. import thanks

        return tr("Co-sviluppatori: {0}", thanks.codev_text(" " + tr("e") + " "))

    def show_thanks(self, *_):
        """Aiuto → Ringraziamenti (0.20.5). -> la finestra (già chiusa)."""
        from .dialogs_thanks import ThanksDialog

        dlg = ThanksDialog(self)
        self._thanks_dlg = dlg  # per le prove
        if os.environ.get("FLC_NO_DIALOGS") != "1":
            dlg.exec()
        return dlg

    def show_avvertenze(self, *_):
        """Aiuto → Avvertenze e responsabilità (1.0), solo da leggere. -> la finestra (già chiusa)."""
        from .dialogs_avvertenze import AvvertenzeDialog

        dlg = AvvertenzeDialog(self, chiedi=False)
        if os.environ.get("FLC_NO_DIALOGS") != "1":
            dlg.exec()
        return dlg

    def _build_language_menu(self, parent):
        """Visualizza → Lingua: la scelta vale dal riavvio (il titolo resta riconoscibile anche in inglese)."""
        from .. import i18n

        title = tr("Lingua") if i18n.language() == "en" else tr("Lingua") + " / Language"
        sub = parent.addMenu(title)
        self.m_language = sub
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for code, name in i18n.LANGUAGES.items():
            act = sub.addAction(name)
            act.setCheckable(True)
            act.setChecked(code == i18n.language())
            grp.addAction(act)
            act.triggered.connect(lambda _=False, c=code: self.choose_language(c))

    def choose_language(self, code):
        from .. import i18n

        i18n.save_language(code)
        if code == i18n.language():
            return
        r = QMessageBox.question(self, tr("Lingua"), tr("La nuova lingua sarà usata dal prossimo avvio di FreeLaserCut. "
                                                         "Riavviare adesso?"))
        if r == QMessageBox.Yes:
            self._restart = True
            if not self.close():
                self._restart = False

    def closeEvent(self, e):
        if self.ctl.job_active:
            if QMessageBox.question(self, tr("Lavoro in corso"), tr("C'è un lavoro in corso. Fermarlo e uscire?")) != QMessageBox.Yes:
                e.ignore()
                return
            self.ctl.stop_job()
        if not self._confirm_discard():
            e.ignore()
            return
        if getattr(self, "phone", None) is not None:
            self.phone.stop()
        self._makerhub_stop()
        if getattr(self, "miei_siti", None) is not None:
            self.miei_siti.ferma()  # 0.23.18: la cartella dei download non si guarda più
        self.laser.glow_stop()  # 0.18.7: uscendo la Lucciola si spegne
        self.move.pjoy.disable()  # 0.21.2
        if getattr(self, "banco", None) is None:
            self.qs.setValue("win_state_v5", self.saveState(5))
        else:
            self.banco.shutdown()
        self.qs.setValue("win_geom", self.saveGeometry())
        if getattr(self, "_window_token", ""):
            # 0.22.9: finestra in più chiusa bene: via il suo salvataggio automatico e il segno «sono viva»
            try:
                os.remove(self._autosave_path())
            except OSError:
                pass
            if self._window_lock is not None:
                self._window_lock.unlock()
        else:
            self.qs.setValue("autosave_pending", False)
        self.camera.shutdown()
        self.ctl.disconnect_port()
        if self.remote is not None:
            from .. import remote

            remote.stop(self.remote)
        super().closeEvent(e)
        if e.isAccepted():
            from .update_ui import run_installer_on_exit

            run_installer_on_exit(self)  # aggiornamento scaricato: l'installatore parte ora che FreeLaserCut si chiude
        if getattr(self, "_restart", False):
            from PySide6.QtCore import QProcess

            lst = getattr(QApplication.instance(), "_flc_single", None)
            if lst is not None:  # smetto di ascoltare: la nuova copia non deve trovare «già aperto» questa che si chiude
                lst.close()

            from .. import linux

            cmd, env = linux.relaunch_command()
            if env is None:
                QProcess.startDetached(cmd[0], cmd[1:])
            else:  # AppImage: si riparte dal file .AppImage, la cartella montata di questa copia sparisce
                import subprocess

                subprocess.Popen(cmd, env=env, start_new_session=True, close_fds=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _is_linux():
    return sys.platform.startswith("linux")


def _hms(sec):
    sec = int(round(sec))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"





def run_startup_dialog(dlg):
    """0.21.2 (rapporto E698, Mac M1): una finestra aperta in main() prima della finestra principale. La si tiene in
    una variabile e la si distrugge del tutto (deleteLater + giro degli eventi) prima di andare avanti: con
    «ChoiceDialog().exec()» la finestra restava a metà, e la pulizia della memoria di Python la raccoglieva mentre
    nasceva la finestra principale (Segmentation fault su Mac ARM, in PaletteBar.__init__). -> risultato di exec()"""
    from PySide6.QtCore import QCoreApplication, QEvent

    try:
        return dlg.exec()
    finally:
        dlg.hide()
        dlg.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QCoreApplication.processEvents()


def avvio_di_riserva(exc, chiedi=None, factory=None):
    """0.23.12 (riesame della 0.23.11, N3): la finestra principale non è nata. Una impostazione salvata rovinata
    bastava a impedire l'avvio per sempre, senza via d'uscita. Qui si propone di avviare con le impostazioni
    predefinite: quelle di adesso vengono messe da parte in un file (mai cancellate), poi si riprova UNA volta.
    Se anche così la finestra non nasce, la causa era un'altra: le impostazioni tornano com'erano.
    `chiedi()` -> True per riprovare (di serie la domanda all'utente; con FLC_NO_DIALOGS nessuna domanda: no).
    -> la finestra, oppure None (non voluto o non riuscito: chi chiama mostra l'errore ed esce come prima)."""
    from .. import impostazioni
    from ..profile import config_dir

    _diag.ignored("finestra principale non nata con le impostazioni salvate")  # la causa resta nel rapporto
    if chiedi is None:
        if os.environ.get("FLC_NO_DIALOGS"):
            return None

        def chiedi():
            box = QMessageBox(QMessageBox.Warning, tr("FreeLaserCut non riesce ad aprirsi"),
                              tr("FreeLaserCut non riesce ad aprire la finestra con le impostazioni salvate: una di "
                                 "queste potrebbe essersi rovinata.\n\nPuoi avviarlo con le impostazioni predefinite, "
                                 "come appena installato. Quelle di adesso non vengono cancellate: vengono messe da "
                                 "parte in un file. Progetti, profili della macchina e materiali non vengono toccati."))
            si = box.addButton(tr("Avvia con le impostazioni predefinite"), QMessageBox.AcceptRole)
            box.addButton(tr("Chiudi"), QMessageBox.RejectRole)
            box.exec()
            return box.clickedButton() is si

    try:
        if not chiedi():
            return None
        from ..settings_store import app_settings

        qs = app_settings()
        messe = impostazioni.metti_da_parte(qs, config_dir())
        qs.setValue("_migrato_da_freeburn", 1)  # niente ripescaggio delle preferenze del vecchio nome
        qs.sync()
    except Exception:  # noqa: BLE001 — niente copia, niente azzeramento: si esce come prima
        _diag.ignored("avvio con le impostazioni predefinite: copia non riuscita")
        return None
    try:
        win = build_main_window(factory)
    except Exception:  # noqa: BLE001 — non erano le impostazioni: tornano com'erano
        _diag.ignored("finestra principale non nata nemmeno con le impostazioni predefinite")
        try:
            impostazioni.rimetti(qs, messe)
        except Exception:  # noqa: BLE001
            _diag.ignored("impostazioni messe da parte non rimesse")
        return None
    try:
        win.statusBar().showMessage(tr("Avviato con le impostazioni predefinite. Quelle di prima sono in: {0}", messe),
                                    30000)
    except Exception:  # noqa: BLE001 — il messaggio è un aiuto, la finestra c'è
        _diag.ignored("messaggio dell'avvio con le impostazioni predefinite")
    return win


def build_main_window(factory=None):
    """0.21.2 (rapporto E698): la finestra principale si costruisce con la pulizia automatica della memoria di Python
    sospesa, poi una raccolta sola, a finestra fatta (un punto sicuro). Se la costruzione fallisce la pulizia torna
    comunque attiva. -> la finestra"""
    import gc

    was = gc.isenabled()
    gc.disable()
    try:
        return (factory or MainWindow)()
    finally:
        if was:
            gc.enable()
        gc.collect()


def screen_font_dpi(app):
    """Punti per pollice che lo schermo principale dichiara per i caratteri (96 su Windows e Linux, 72 sul Mac)."""
    try:
        scr = app.primaryScreen()
        return float(scr.logicalDotsPerInchY()) if scr is not None else fontscale.BASE_DPI
    except Exception:  # noqa: BLE001
        return fontscale.BASE_DPI


def apply_look(app, qs=None):
    """Stile, caratteri e foglio di stile dell'applicazione. 0.22.4: prima di tutto la grandezza dei caratteri
    (scelta della persona e correzione per gli schermi che contano 72 punti per pollice, cioè il Mac)."""
    from ..settings_store import app_settings

    try:
        pct = fontscale.saved_percent(qs if qs is not None else app_settings())
    except Exception:  # noqa: BLE001
        pct = fontscale.DEFAULT
    fontscale.setup(pct, screen_font_dpi(app))
    app.setStyle("Fusion")
    style.fast_ui(app)  # suggerimenti pronti e senza scatti, niente animazioni dei menu
    style.load_fonts()
    app.setFont(style.ui_font(9))
    app.setStyleSheet(fontscale.css(
        QSS.replace("'Segoe UI', 'Inter'", f"'{style.UI_FONT}', 'Segoe UI'") + style.QSS_EXTRA))


def main(app=None, splash=None):
    from ..app import _install_crash_log

    _install_crash_log()

    def say(text):
        if splash is not None:
            try:
                splash.say(text)
            except Exception:  # noqa: BLE001
                pass

    from .. import linux

    if app is None:
        linux.startup()  # Linux: certificati per HTTPS, X11 su Wayland (non fa niente su Windows)
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("fringuello79.FreeLaserCut")
            except Exception:  # noqa: BLE001
                pass
        app = QApplication(sys.argv)
    app.setApplicationName("FreeLaserCut")
    linux.after_qapp(app)
    apply_look(app)
    app.setWindowIcon(style.app_icon())
    say(tr("Preparo il motore delle immagini…"))
    try:
        from ..core import imaging

        imaging.warmup()
    except Exception:  # noqa: BLE001
        _diag.ignored("motore delle immagini")
    from . import dialogs_avvertenze

    if dialogs_avvertenze.serve():  # 1.0: prima di tutto il resto; senza le due conferme il programma non si apre
        if splash is not None:
            splash.hide()
        if not dialogs_avvertenze.chiedi(run_startup_dialog):
            from .. import startup_guard as _sg

            _sg.done()  # una scelta della persona, non un avvio andato male
            if splash is not None:
                splash.close()
            return
        if splash is not None:
            splash.show()
    from .banco import ChoiceDialog, needs_choice

    if needs_choice(migrate_qsettings()) and QGuiApplication.platformName() not in ("offscreen", "minimal"):
        if splash is not None:
            splash.hide()
        run_startup_dialog(ChoiceDialog())  # 0.21.2: tenuta in vita e distrutta del tutto prima di andare avanti
        if splash is not None:
            splash.show()
    say(tr("Apro il piano di lavoro…"))
    from .. import startup_guard

    startup_guard.stage("apri")
    from . import banco as _banco

    banco_reason = _banco.guard_start()  # 0.22.2: se il Banco l'ultima volta non si è aperto, questa volta Classica
    try:
        win = build_main_window()  # 0.21.2: senza la pulizia della memoria a metà costruzione (rapporto E698)
    except Exception:  # noqa: BLE001 — prima chiudo lo splash, poi registro e mostro l'errore, poi esco
        if splash is not None:
            try:
                splash.close()
            except RuntimeError:
                pass
        win = avvio_di_riserva(sys.exc_info())  # 0.23.12 (N3): con le impostazioni predefinite, se l'utente vuole
        if win is None:
            sys.excepthook(*sys.exc_info())
            sys.exit(1)
    if splash is not None:  # 0.20.5: sui PC veloci la schermata con i ringraziamenti resta almeno 3 secondi
        try:
            splash.wait_min()
        except Exception:  # noqa: BLE001 — la finestra si apre comunque
            _diag.ignored("attesa della schermata d'avvio")
    startup_guard.note_start(win)  # 0.23.17 (K1): con che cosa si apre davvero la finestra, subito prima di mostrarla
    startup_guard.stage("mostra")  # 0.23.18 (K2): la fase in cui si chiude il Banco sui PC dei rapporti 9A10 e F057
    win.show()
    startup_guard.done()  # 0.18.16: la finestra c'è, l'avvio è finito (il segno dell'avvio in corso si toglie)
    from .. import memoria

    # 0.23.19, in prova: la memoria si riordina solo nel filo della finestra (chiusure di colpo del 22/12)
    win._riordino = memoria.attiva(win)
    QTimer.singleShot(_banco.GUARD_OK_MS, _banco.guard_ok)  # 0.22.2: il Banco è aperto e regge: via il suo segno
    if banco_reason:
        win.banco_fallback_banner(banco_reason)
    win.pin_identity()  # 0.19.3: fissata sulla barra di Windows tiene l'icona e riapre FreeLaserCut
    if splash is not None:
        splash.finish(win)
    listener = getattr(app, "_flc_single", None)
    if listener is not None:  # istanza unica: d'ora in poi un secondo avvio porta qui
        listener.attach(win)
    open_paths(win, sys.argv[1:])
    try:  # 0.18.8: se la finestra si pianta, il registro dice dov'era ferma
        from ..app import _HANG, start_hang_watch

        start_hang_watch(app)
        # 0.23.6: le fermate della finestra finiscono sulla linea del tempo della scatola nera dell'invio
        _HANG["on_slow"] = lambda d: win.ctl.box.mark("finestra_ferma_ms", int(d * 1000))
    except Exception:  # noqa: BLE001 — è solo un aiuto per l'assistenza
        pass
    code = app.exec()
    try:  # 0.18.9: finestra chiusa = programma chiuso, sempre (vedi app.finish_exit)
        win.qs.sync()
        from ..app import finish_exit

        finish_exit(code)
    except Exception:  # noqa: BLE001
        pass
    sys.exit(code)


def open_paths(win, paths):
    """Apre i file passati all'avvio (o da un secondo avvio): progetti con Apri, il resto con Importa."""
    recover = os.environ.get("FLC_RECOVER") == "1"  # 0.22.9: finestra aperta per un progetto recuperato
    for p in paths:
        if os.path.exists(p):
            if recover and p.lower().endswith(".flcut"):
                win.open_recovered(p)
                continue
            win.import_files([p]) if not p.lower().endswith((".flcut", ".fbrn")) else win.file_open(p)
