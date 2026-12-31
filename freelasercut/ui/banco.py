# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Interfaccia «Banco»: il piano al centro, i comandi dove servono.

Riusa tutti i comandi, i pannelli e la logica della finestra classica e cambia solo la disposizione:
- barra superiore sottile: progetto, ricerca di tutti i comandi (Ctrl+F), stato della macchina, Officina, impostazioni;
- strati a sinistra come «ricette» nell'ordine di lavoro, modificabili sul posto;
- a destra le proprietà della selezione e il percorso «dal disegno al pezzo», con avvio a pressione prolungata;
- isola degli strumenti in basso; barra contestuale accanto alla selezione; menu radiale col tasto destro;
- cabina durante il lavoro (Pausa e Stop grandi, tempo rimanente, regolazioni dal vivo);
- Officina (laser, movimento, camera, macchina, console, tabella strati): cassetto a destra con un monitor,
  finestra sul secondo monitor quando c'è.
La finestra classica resta disponibile: l'interfaccia si sceglie al primo avvio e in Impostazioni → Interfaccia.
"""
import os
import sys
import time
import unicodedata

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QGuiApplication, QKeySequence, QPainter, QPen, QRegion
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QStyledItemDelegate,
    QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget,
)

from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402
from .. import units
from ..job_clock import round_left
from .. import heartbeat

from . import style
from ..theme import css, tc
from .canvas import RULER
from .panels_machine import OVERRIDE_TIP
from .editor import TOOL_LAYER

OFF_W = 520  # larghezza dell'Officina a cassetto
MODES = ("banco", "classica")
ORANGE = "#FF7A2E"

BANCO_QSS = css(f"""
QToolBar#bcTopBar {{ background: #0A0E17; border: none; border-bottom: 1px solid #1A2234; padding: 0; spacing: 0; }}
QFrame#bcTop {{ background: #0A0E17; }}
QFrame#bcCard, QFrame#bcIsland, QFrame#bcCtx, QFrame#bcOfficina {{
    background: #121826; border: 1px solid #263048; border-radius: 14px; }}
QFrame#bcIsland {{ border-radius: 18px; }}
QFrame#bcCardOn {{ background: #161E30; border: 1px solid {ORANGE}; border-radius: 14px; }}
QFrame#bcCockpitTop {{ background: #3A1D08; border: 1px solid {ORANGE}; border-radius: 16px; }}
QLabel#bcSection {{ color: #94A0B8; font-size: 7.5pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#bcMuted {{ color: #94A0B8; }}
QLabel#bcTitle {{ font-weight: 700; }}
QLabel#bcBig {{ font-size: 30pt; font-weight: 700; }}
QLabel#bcOff {{ color: #FFB347; font-size: 8pt; font-weight: 600; }}
QLabel#bcTag {{ color: #C9D3E6; border: 1px solid #2E3A56; border-radius: 6px; padding: 1px 6px; font-size: 7.5pt; font-weight: 700; }}
QToolButton#bcTool {{ min-width: 40px; min-height: 40px; max-width: 40px; max-height: 40px; border-radius: 11px;
    background: transparent; border: none; padding: 0; }}
QToolButton#bcTool:hover {{ background: #1E2638; }}
QToolButton#bcTool:checked {{ background: {ORANGE}; }}
QToolButton#bcTool:disabled {{ background: transparent; }}
QPushButton#bcChip, QToolButton#bcChip {{ background: #172034; border: 1px solid #2A3550; border-radius: 9px;
    padding: 4px 10px; color: #DDE5F3; font-weight: 600; min-height: 22px; }}
QPushButton#bcChip:hover, QToolButton#bcChip:hover {{ border-color: #4FB4FF; }}
QPushButton#bcChip:disabled, QToolButton#bcChip:disabled {{ color: #55627E; border-color: #1A253C; }}
QToolButton#bcChip::menu-indicator {{ image: none; width: 0; }}
QPushButton#bcSearch {{ background: #111827; border: 1px solid #263048; border-radius: 10px; color: #94A0B8;
    text-align: left; padding: 6px 12px; min-height: 22px; }}
QPushButton#bcSearch:hover {{ border-color: #4FB4FF; color: #C9D3E6; }}
QPushButton#bcPill {{ border-radius: 15px; padding: 5px 12px; font-weight: 600; text-align: left; }}
QPushButton#bcSupport {{ background: #FFFFFF; color: #0E1734; border: 1px solid #FFFFFF; border-radius: 9px;
    padding: 5px 12px; font-weight: 700; }}
QPushButton#bcSupport:hover {{ background: #FFF3EA; border-color: #FF9A4D; }}
QPushButton#bcStart {{ background: {ORANGE}; color: #1A0E05; border: none; border-radius: 14px; font-size: 11pt;
    font-weight: 800; min-height: 52px; }}
QPushButton#bcStart:disabled {{ background: #2A2018; color: #7A6A5A; }}
QPushButton#bcPause {{ background: #FFB347; color: #1A0E05; border: none; border-radius: 16px; font-size: 13pt;
    font-weight: 800; min-height: 60px; min-width: 200px; }}
QPushButton#bcStop {{ background: #E5484D; color: #FFFFFF; border: none; border-radius: 16px; font-size: 13pt;
    font-weight: 800; min-height: 60px; min-width: 200px; }}
QPushButton#bcStep {{ background: #172034; border: 1px solid #2A3550; border-radius: 12px; font-size: 14pt;
    min-width: 44px; min-height: 44px; max-width: 44px; }}
QToolButton#bcFold {{ background: transparent; border: none; border-radius: 6px; padding: 0; }}
QToolButton#bcFold:hover {{ background: #1E2638; }}
QFrame#bcLayerHead {{ background: transparent; border: none; }}
QFrame#bcLayerHead:focus {{ border: 1px dotted #4FB4FF; border-radius: 6px; }}
QListWidget#bcPalList {{ background: transparent; border: none; outline: none; }}
QListWidget#bcPalList::item {{ border-radius: 8px; padding: 0; }}
QListWidget#bcPalList::item:selected {{ background: #22304D; }}
QLineEdit#bcPalEdit, QLineEdit#bcPalEdit:focus, QLineEdit#bcPalEdit:hover {{ background: transparent; color: #E8EDF7;
    border: none; border-bottom: 1px solid #263048; font-size: 13pt; padding: 8px 6px; selection-background-color: #2E7CF6; }}
QFrame#bcPalette {{ background: #121826; border: 1px solid #2E3A56; border-radius: 16px; }}
""")

# 0.19.2: la ricerca dei comandi c'è anche nell'interfaccia classica, che non carica il foglio di stile del Banco
PALETTE_QSS = css("""
QFrame#bcPalette { background: #121826; border: 1px solid #2E3A56; border-radius: 16px; }
QFrame#bcPalette QLabel#bcMuted { color: #94A0B8; }
QListWidget#bcPalList { background: transparent; border: none; outline: none; }
QListWidget#bcPalList::item { border-radius: 8px; padding: 0; }
QListWidget#bcPalList::item:selected { background: #22304D; }
QLineEdit#bcPalEdit, QLineEdit#bcPalEdit:focus, QLineEdit#bcPalEdit:hover { background: transparent; color: #E8EDF7;
    border: none; border-bottom: 1px solid #263048; font-size: 13pt; padding: 8px 6px; selection-background-color: #2E7CF6; }
""")


# ============================================================ scelta dell'interfaccia
def settings():
    from ..settings_store import app_settings

    return app_settings()


def ui_mode(qs=None):
    """Interfaccia da usare: variabile FLC_UI, poi la scelta salvata, altrimenti Banco. 0.22.2: se il Banco non è
    riuscito ad aprirsi, per questo avvio vale la Classica (vedi guard_start)."""
    env = os.environ.get("FLC_UI")
    if env in MODES:
        return env
    if _guard["forced"] in MODES:
        return _guard["forced"]
    v = (qs or settings()).value("ui_mode")
    return v if v in MODES else "banco"


# ------------------------------------------------------------ rete di sicurezza del Banco (0.22.2)
# rinosp (GitHub, Mac): passato al Banco, il programma si chiudeva a ogni avvio e non c'era più modo di entrare, nemmeno
# per mandare un rapporto. Ora ogni avvio nel Banco lascia un segno (banco-avvio.txt nella cartella dei dati) che si
# toglie quando la finestra è aperta da qualche secondo, o alla chiusura normale. Se all'avvio dopo il segno c'è ancora,
# il Banco non ce l'ha fatta. Vale solo per l'avvio vero del programma (main), non per le prove.
# 0.23.18 (K2, rapporti 9A10 e F057 di Salvatore: Banco chiuso dentro win.show(), anche con un solo schermo): prima di
# arrendersi alla Classica si prova il Banco a gradini, uno per avvio:
#   gradino 1 = come sempre;
#   gradino 2 = senza la disposizione salvata della finestra (win_geom, win_state_v5: messe da parte, non cancellate);
#   gradino 3 = come il 2 e senza l'Officina sul secondo monitor;
#   poi la Classica, e la scelta salvata diventa Classica (motivo «scala»).
# Il segno dice il gradino tentato: «1» (scritto come prima della 0.23.18), «2 gradino=2», «3 gradino=3». Chi non ha mai
# avuto una chiusura passa solo dal gradino 1, con lo stesso segno di prima. «Riprova il Banco» ricomincia dal gradino 1:
# ogni giro nuovo della scala parte solo da un clic della persona, quindi non c'è un ciclo senza fine.
GUARD_FILE = "banco-avvio.txt"
GUARD_OK_MS = 8000  # la finestra aperta da tanto: il Banco ce l'ha fatta
GUARD_STEPS = 3  # gradini del Banco prima della Classica
ASIDE = "banco_accantonato/"  # dove finisce la disposizione messa da parte (si può rimettere a mano: guard_put_back)
ASIDE_KEYS = ("win_geom", "win_state_v5")
SECOND_SCREEN_KEY = "officina_second_screen"  # l'unico posto dove è scritto il nome di questa impostazione
_guard = {"forced": None, "open": False, "reason": None, "step": 1}


def _guard_path():
    from ..profile import config_dir

    return os.path.join(config_dir(), GUARD_FILE)


def _guard_parse():
    """-> (avvii nel Banco di seguito non andati a buon fine, ultimo avvio in Classica per questo?, gradino tentato)."""
    try:
        with open(_guard_path(), encoding="utf-8") as fh:
            parts = fh.read().split()
        fails = max(0, int(parts[0]))
    except (OSError, ValueError, IndexError):
        return 0, False, 0
    step = 0
    for p in parts[1:]:
        if p.startswith("gradino="):
            try:
                step = int(p.split("=", 1)[1])
            except ValueError:
                step = 0
    if not 1 <= step <= GUARD_STEPS:
        step = min(max(fails, 1), GUARD_STEPS) if fails else 0  # segni di prima della 0.23.18: «1», «2», «1 classica»
    return fails, "classica" in parts[1:], step


def guard_read():
    """-> (avvii nel Banco di seguito non andati a buon fine, l'ultimo avvio è stato in Classica per questo?)."""
    fails, fallback, _step = _guard_parse()
    return fails, fallback


def _guard_write(fails, fallback, step=1):
    try:
        with open(_guard_path(), "w", encoding="utf-8") as fh:
            fh.write(f"{int(fails)}" + (" classica" if fallback else "")
                     + (f" gradino={int(step)}" if step > 1 else "") + "\n")
        return True
    except OSError:
        return False


def guard_clear():
    try:
        os.remove(_guard_path())
    except OSError:
        pass


def _set_aside(qs, step):
    """Gradini 2 e 3: la disposizione salvata va da parte (una copia sola: la prima, quella con cui il Banco non si apriva);
    al gradino 3 anche l'Officina sul secondo monitor si spegne (il valore di prima resta da parte)."""
    for key in ASIDE_KEYS:
        v = qs.value(key)
        if v is not None:
            if qs.value(ASIDE + key) is None:
                qs.setValue(ASIDE + key, v)
            qs.remove(key)
    if step >= 3:
        if qs.value(ASIDE + SECOND_SCREEN_KEY) is None:
            qs.setValue(ASIDE + SECOND_SCREEN_KEY, bool(second_screen_on(qs)))
        qs.setValue(SECOND_SCREEN_KEY, False)
    try:
        qs.sync()
    except Exception:  # noqa: BLE001 — se non si scrive, il gradino si prova lo stesso
        pass


def guard_start(qs=None):
    """Da chiamare una volta, all'avvio vero, prima di costruire la finestra. -> None se si parte nel Banco come sempre;
    "gradino2" / "gradino3" se si prova il Banco senza disposizione salvata (e senza secondo monitor); "scala" se il Banco
    non si è aperto nemmeno così (per questo avvio e da ora: Classica)."""
    _guard.update(forced=None, open=False, reason=None, step=1)
    if os.environ.get("FLC_UI") in MODES:  # interfaccia imposta da fuori: niente rete
        return None
    qs = qs or settings()
    if ui_mode(qs) != "banco":
        guard_clear()
        return None
    fails, _fallback, step = _guard_parse()
    nxt = 1 if fails == 0 else step + 1
    if nxt > GUARD_STEPS:
        save_mode("classica", qs)
        guard_clear()
        _guard.update(forced="classica", reason="scala")
        return "scala"
    if nxt > 1:
        _set_aside(qs, nxt)
    if _guard_write(fails + 1, False, nxt):  # se il segno non si può scrivere la rete resta spenta, senza danni
        _guard["open"] = True
        _guard["step"] = nxt
        if nxt > 1:
            _guard["reason"] = f"gradino{nxt}"
    return _guard["reason"]


def guard_reason():
    return _guard["reason"]


def guard_step():
    """Gradino della rete con cui si apre il Banco in questo avvio (1 = come sempre)."""
    return _guard.get("step", 1)


def guard_ok():
    """Il Banco si è aperto e ha retto (o il programma è stato chiuso in modo normale): via il segno."""
    if _guard["open"]:
        _guard["open"] = False
        guard_clear()


def guard_retry(qs=None):
    """«Riprova il Banco»: al prossimo avvio si prova di nuovo il Banco dal gradino 1 (se non va, ricomincia la scala)."""
    save_mode("banco", qs)
    guard_clear()


def guard_keep_classic(qs=None):
    """«Resta in Classica»: la scelta salvata diventa Classica e il segno si toglie."""
    save_mode("classica", qs)
    guard_clear()


def guard_put_back(qs=None):
    """Rimette la disposizione messa da parte dalla rete (per l'assistenza: se il Banco ora si apre, la causa era altrove).
    -> quante voci sono tornate."""
    qs = qs or settings()
    n = 0
    for key in ASIDE_KEYS + (SECOND_SCREEN_KEY,):
        v = qs.value(ASIDE + key)
        if v is not None:
            qs.setValue(key, v)
            qs.remove(ASIDE + key)
            n += 1
    return n


def second_screen_on(qs=None):
    """«Officina sul secondo monitor, se c'è». 0.22.2: sul Mac parte spenta (non è mai stata provata su un Mac con
    due schermi, ed è la prima cosa che il Banco fa dopo l'avvio); chi vuole la accende da Impostazioni."""
    default = "false" if sys.platform == "darwin" else "true"
    return (qs or settings()).value(SECOND_SCREEN_KEY, default) in (True, "true")


def needs_choice(qs=None):
    return os.environ.get("FLC_UI") not in MODES and (qs or settings()).value("ui_mode") not in MODES


def save_mode(mode, qs=None):
    qs = qs or settings()
    qs.setValue("ui_mode", mode)
    qs.sync()



def tasti_mac(testo, piattaforma=None):
    """1.0 (rinosp): sul Mac la ricerca si apre con ⌘F: Qt sposta da sé «Ctrl» sul tasto Comando, ma i testi
    dicevano ancora Ctrl+F (in tedesco Strg+F). Sugli altri sistemi il testo resta com'è."""
    if (piattaforma or sys.platform) != "darwin":
        return testo
    return testo.replace("Ctrl+F", "⌘F").replace("Strg+F", "⌘F")

class ChoiceDialog(QDialog):
    """Primo avvio: Banco o Classica (si cambia poi da Impostazioni → Interfaccia)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Scegli l'interfaccia"))
        self.setMinimumWidth(640)
        self.choice = "banco"
        v = QVBoxLayout(self)
        v.setSpacing(14)
        head = QLabel(fontscale.css(tr("<b style='font-size:14pt'>Come preferisci lavorare?</b><br>"
                                       "Le due interfacce hanno gli stessi comandi: cambia solo la disposizione.")))
        head.setWordWrap(True)
        v.addWidget(head)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.b_banco = self._card(tr("Banco"), tr("consigliata"),
                                  tr("Il piano di lavoro a tutto schermo. Strati a sinistra, percorso guidato «dal "
                                     "disegno al pezzo» a destra, strumenti in un'isola in basso, ricerca di tutti i "
                                     "comandi con Ctrl+F, menu radiale col tasto destro. Con un secondo monitor, "
                                     "laser e camera vanno da soli sull'altro schermo."))
        self.b_classic = self._card(tr("Classica"), tr("menu e pannelli"),
                                    tr("Barra dei menu, barre di strumenti e pannelli laterali come nei programmi "
                                       "di incisione tradizionali. Comoda se arrivi da altri software."))
        self.b_banco._fn = lambda: self._pick("banco")
        self.b_classic._fn = lambda: self._pick("classica")
        # doppio clic su una scheda: la sceglie e parte subito, come «Inizia»
        self.b_banco._dbl = lambda: self._start("banco")
        self.b_classic._dbl = lambda: self._start("classica")
        self.setStyleSheet(css("QFrame#bcChoice { border-radius: 14px; border: 1px solid #2A3550; background: #121826; }"
                           "QFrame#bcChoice:focus { border-color: #4FB4FF; }"
                           "QFrame#bcChoice[on=\"true\"] { border: 2px solid " + ORANGE + "; background: #1A1410; }"))
        row.addWidget(self.b_banco, 1)
        row.addWidget(self.b_classic, 1)
        v.addLayout(row)
        # il laser: solo alla prima installazione (chi aggiorna ha già il suo profilo)
        self.machine = None
        qs = settings()
        from .. import impostazioni

        if not impostazioni.testo(qs, "profile_path", ""):  # 0.23.12 (N3)
            from .. import machines

            mr = QHBoxLayout()
            ml = QLabel(tr("<b>Il tuo laser</b>"))
            mr.addWidget(ml)
            self.machine = QComboBox()
            self.machine.addItems(machines.catalog_names())
            self.machine.setToolTip(tr("Area di lavoro e velocità di targa. Quando colleghi la macchina, FreeLaserCut "
                                       "rilegge i valori veri dalla scheda (Laser → Configurazione della macchina → Riconosci la macchina)."))
            mr.addWidget(self.machine, 1)
            v.addLayout(mr)
            from .dialogs_laser_request import link_button

            self.request_link = link_button(None, self)  # 0.23.7: «Il tuo laser non c'è?»
            v.addWidget(self.request_link, 0, Qt.AlignRight)
        note = QLabel(tr("Puoi cambiarla in qualsiasi momento da <b>Impostazioni → Interfaccia</b> "
                         "(nel Banco: pulsante ⚙ in alto a destra)."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        v.addWidget(note)
        hint = QLabel(tr("Doppio clic su una scheda per iniziare subito."))
        hint.setObjectName("muted")
        ok = QPushButton(tr("Inizia"))
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.setMinimumHeight(38)
        ok.setMinimumWidth(220)
        f = ok.font()
        f.setBold(True)
        ok.setFont(f)
        ok.clicked.connect(self.accept)
        self.ok = ok
        h = QHBoxLayout()
        h.addWidget(hint)
        h.addStretch(1)
        h.addWidget(ok)
        v.addLayout(h)
        self._pick("banco")

    def _card(self, title, tag, text):
        b = _ClickFrame(None)
        b.setObjectName("bcChoice")
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(170)
        lay = QVBoxLayout(b)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        t = QLabel(fontscale.css(f"<b style='font-size:12pt'>{title}</b> &nbsp;<span style='color:#94A0B8'>{tag}</span>"))
        d = QLabel(text)
        d.setWordWrap(True)
        for w in (t, d):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            lay.addWidget(w)
        lay.addStretch(1)
        return b

    def _pick(self, mode):
        self.choice = mode
        for b, m in ((self.b_banco, "banco"), (self.b_classic, "classica")):
            b.setProperty("on", m == mode)
            b.style().unpolish(b)
            b.style().polish(b)
        if hasattr(self, "ok"):
            self.ok.setText(tr("Inizia con {0}  ▶", tr("Banco") if mode == "banco" else tr("Classica")))

    def _start(self, mode):
        self._pick(mode)
        self.accept()

    def _save_machine(self):
        if self.machine is not None:
            from .dialogs_machine import use_preset

            use_preset(settings(), self.machine.currentText())

    def accept(self):
        save_mode(self.choice)
        self._save_machine()
        super().accept()

    def reject(self):  # chiusa con la X: vale la scelta evidenziata
        save_mode(self.choice)
        self._save_machine()
        super().reject()


# ============================================================ piccoli componenti
def _norm(s):
    s = unicodedata.normalize("NFKD", s.replace("&", "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _clean(text):
    return text.replace("&&", "\x00").replace("&", "").replace("\x00", "&").replace("…", "").strip()


def _label(text, name=None, wrap=False):
    heartbeat.beat()
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


class _ElideLabel(QLabel):
    """0.22.10 (Rino, Ale 25/11): una riga che non allarga mai chi la contiene. Se il testo non ci sta finisce con «…»
    (il testo intero resta in fulltext, per il suggerimento di chi la usa). Fino alla 0.22.9 la riga sotto il nome di
    uno strato, con « · non inciso», « · aria» o « · pausa prima», allargava la scheda oltre il bordo del riquadro
    degli strati e ne faceva uscire le caselle."""

    def __init__(self, text, name=None):
        super().__init__()
        heartbeat.beat()
        if name:
            self.setObjectName(name)
        self.fulltext = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self._elide()

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        w = self.width() if self.isVisible() or self.width() > 0 else 0
        t = self.fulltext if w <= 0 else self.fontMetrics().elidedText(self.fulltext, Qt.ElideRight, w)
        if t != self.text():
            super().setText(t)


class _TitleLabel(_ElideLabel):
    """0.23.17: il nome del progetto nella barra in alto del Banco. Larga quanto il nome, ma al massimo MAX_W; un nome
    più lungo finisce con «…» (intero nel suggerimento) invece di togliere spazio alla ricerca e allargare la finestra."""

    MAX_W = 280

    def __init__(self, name=None):
        super().__init__("", name)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

    def set_full(self, t):
        self.fulltext = t or ""
        self.setToolTip(self.fulltext)
        self._elide()
        self.updateGeometry()

    def text(self):  # noqa: D401 — il nome intero
        return self.fulltext

    def sizeHint(self):
        return QSize(min(self.fontMetrics().horizontalAdvance(self.fulltext) + 4, self.MAX_W),
                     super().sizeHint().height())


class _ElideButton(QPushButton):
    """0.23.17 (rapporti C769 e 4D6C): un pulsante della barra in alto che non allarga mai la finestra. La larghezza
    minima è fissa (min_w), quella desiderata è fissa anch'essa (pref_w, o quella del testo intero se manca): così né il
    testo che cambia né la lingua spostano gli altri pulsanti o allargano la finestra. Se il testo non ci sta finisce
    con «…» e il testo intero va nel suggerimento. text() restituisce sempre il testo intero."""

    PAD = 30  # imbottitura del foglio di stile (12 + 12), bordo e un margine: la larghezza utile per il testo

    def __init__(self, text="", min_w=110, pref_w=None, tip="", short=""):
        super().__init__()
        heartbeat.beat()
        self._full = ""
        self._short = short  # testo più corto da provare prima di accorciare con «…»
        self._min_w = min_w
        self._pref_w = pref_w
        self._tip = tip
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setText(text)

    def text(self):  # noqa: D401 — il testo intero, anche quando sul pulsante si vede accorciato
        return self._full

    def setText(self, t):
        self._full = t or ""
        self._refresh()

    def _variants(self):
        return [self._full] + ([self._short] if self._short else [])

    def _fits(self, t, avail):
        return self.fontMetrics().horizontalAdvance(t) <= avail

    def _refresh(self):
        avail = self.width() - self.PAD - (self.iconSize().width() + 6 if not self.icon().isNull() else 0)
        shown = self._full
        if self.isVisible() and avail > 0 and not self._fits(self._full, avail):
            shown = None
            for v in self._variants()[1:]:
                if self._fits(v, avail):
                    shown = v
                    break
            if shown is None:
                shown = self._elided(avail)
        if shown != super().text():
            super().setText(shown)
        tip = self._tip if shown == self._full else (self._full + ("\n" + self._tip if self._tip else ""))
        if tip != self.toolTip():
            self.setToolTip(tip)

    def _elided(self, avail):
        return self.fontMetrics().elidedText(self._short or self._full, Qt.ElideRight, max(0, avail))

    def set_base_tip(self, t):
        self._tip = t
        self._refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refresh()

    def showEvent(self, e):
        super().showEvent(e)
        self._refresh()

    def _hint_h(self):
        return super().sizeHint().height()

    def sizeHint(self):
        w = self._pref_w() if callable(self._pref_w) else self._pref_w
        if w is None:
            w = self.fontMetrics().horizontalAdvance(self._full) + self.PAD + \
                (self.iconSize().width() + 6 if not self.icon().isNull() else 0)
        return QSize(max(int(w), self._min_w), self._hint_h())

    def minimumSizeHint(self):
        return QSize(self._min_w, self._hint_h())


class _StatusPill(_ElideButton):
    """0.23.17: la pillola dello stato della macchina nel Banco. Fino alla 0.23.16 il suo testo (nome della macchina,
    stato e posizione della testa) ne fissava la larghezza minima, e con essa quella della finestra: dopo l'homing,
    più la testa era lontana dall'origine più la finestra si allargava, fino a uscire dagli schermi da 1366 px.
    Ora la larghezza è fissa; se non ci sta tutto si toglie prima la posizione, poi si accorcia il nome della
    macchina; lo stato resta sempre intero."""

    def __init__(self, tip=""):
        super().__init__("", min_w=120, pref_w=self._pref, tip=tip)

    def _pref(self):
        ref = "●  " + "n" * 18 + " · " + tr("Pronta") + "   X -000.0  Y -000.0"
        return self.fontMetrics().horizontalAdvance(ref) + self.PAD

    def setText(self, t):
        self._parts = None
        super().setText(t)

    def set_status(self, lead, name, state, pos=""):
        """lead: «●  »; name: nome della macchina; state: stato in parole; pos: «   X …  Y …» o vuoto."""
        self._parts = (lead, name, state, pos)
        super().setText(f"{lead}{name} · {state}{pos}")

    def _variants(self):
        if not self._parts:
            return [self._full]
        lead, name, state, pos = self._parts
        return [self._full, f"{lead}{name} · {state}"]

    def _elided(self, avail):
        if not self._parts:
            return super()._elided(avail)
        lead, name, state, _pos = self._parts
        fm = self.fontMetrics()
        rest = fm.horizontalAdvance(f"{lead} · {state}")
        if avail - rest >= fm.horizontalAdvance("M…"):
            return f"{lead}{fm.elidedText(name, Qt.ElideRight, avail - rest)} · {state}"
        return fm.elidedText(f"{lead}{state}", Qt.ElideRight, avail)


def _chip(text, fn=None, tip=None):
    b = QPushButton(text)
    b.setObjectName("bcChip")
    b.setCursor(Qt.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    if fn is not None:
        b.clicked.connect(fn)
    return b


def _act_button(act, name="bcTool", icon_size=20, text_beside=False):
    b = QToolButton()
    b.setObjectName(name)
    b.setDefaultAction(act)
    b.setIconSize(QSize(icon_size, icon_size))
    b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text_beside else Qt.ToolButtonIconOnly)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoRaise(True)
    return b


def _menu_button(text, actions, tip=None):
    b = QToolButton()
    b.setObjectName("bcChip")
    b.setText(text + " ▾")
    b.setPopupMode(QToolButton.InstantPopup)
    b.setCursor(Qt.PointingHandCursor)
    m = QMenu(b)
    for a in actions:
        if a is None:
            m.addSeparator()
        else:
            m.addAction(a)
    b.setMenu(m)
    if tip:
        b.setToolTip(tip)
    return b


def _sep(vertical=True):
    f = QFrame()
    f.setFixedSize(1, 28) if vertical else f.setFixedHeight(1)
    f.setStyleSheet(css("background: #2A3550;"))
    return f


def _hms(sec):
    sec = max(0, int(round(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class HoldButton(QPushButton):
    """Pulsante che agisce solo dopo una pressione prolungata: evita gli avvii per sbaglio."""
    held = Signal()

    def __init__(self, text, ms=900, parent=None):
        super().__init__(text, parent)
        self._ms = ms
        self._p = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)

    def _begin(self):
        if self.isEnabled():
            self._p = 0.0
            self._timer.start()

    def _end(self):
        self._timer.stop()
        self._p = 0.0
        self.update()

    def _tick(self):
        self._p += 30.0 / self._ms
        self.update()
        if self._p >= 1.0:
            self._end()
            self.held.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._begin()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._end()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and not e.isAutoRepeat():
            self._begin()
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and not e.isAutoRepeat():
            self._end()
            return
        super().keyReleaseEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._p > 0:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 90))
            r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
            r.setWidth(r.width() * min(self._p, 1.0))
            p.drawRoundedRect(r, 12, 12)
            p.end()


# ============================================================ ricerca di tutti i comandi
class _PalDelegate(QStyledItemDelegate):
    def paint(self, p, option, index):
        super().paint(p, option, index)
        path = index.data(Qt.UserRole + 1) or ""
        key = index.data(Qt.UserRole + 2) or ""
        r = option.rect.adjusted(12, 0, -12, 0)
        p.save()
        p.setPen(QColor(tc("#94A0B8")))
        p.setFont(style.ui_font(8))
        if key:
            p.setFont(style.mono_font(8))
            p.drawText(r, Qt.AlignRight | Qt.AlignVCenter, key)
            r.setRight(r.right() - 130)
            p.setFont(style.ui_font(8))
        p.drawText(r, Qt.AlignRight | Qt.AlignVCenter, path)
        p.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width(), 34)


class CommandPalette(QFrame):
    """Tutti i comandi del programma, trovati scrivendo (Ctrl+F). Nessun comando resta nascosto nei menu."""

    def __init__(self, win):
        super().__init__(win, Qt.Popup | Qt.FramelessWindowHint)
        self.win = win
        self.setObjectName("bcPalette")
        self.resize(700, 480)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 12)
        v.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setObjectName("bcPalEdit")
        self.edit.setPlaceholderText(tr("Cosa vuoi fare? Scrivi una parola: offset, testo, contorno, homing…"))
        self.edit.textChanged.connect(self._filter)
        self.edit.installEventFilter(self)
        v.addWidget(self.edit)
        self.list = QListWidget()
        self.list.setObjectName("bcPalList")
        self.list.setItemDelegate(_PalDelegate(self.list))
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.itemActivated.connect(self._run)
        self.list.itemClicked.connect(self._run)
        v.addWidget(self.list, 1)
        self.hint = _label(tr("Invio: esegue · ↑↓: scorre · Esc: chiude"), "bcMuted")
        v.addWidget(self.hint)
        self.entries = []

    # -- elenco di tutti i comandi, preso dai menu (anche nascosti) e dagli strumenti
    def collect(self):
        out, seen = [], set()

        def walk(menu, path):
            for a in menu.actions():
                if a.isSeparator():
                    continue
                if a.menu() is not None:
                    walk(a.menu(), path + [_clean(a.text())])
                    continue
                if id(a) in seen or not _clean(a.text()) or not a.isVisible():
                    continue  # 0.17.16: le funzioni nascoste (es. in prova, non sbloccate) non si cercano
                seen.add(id(a))
                out.append((a, " › ".join(path)))

        for a in self.win.menuBar().actions():
            if a.menu() is not None:
                walk(a.menu(), [_clean(a.text())])
        extra = getattr(self.win.banco, "extra_actions", []) if getattr(self.win, "banco", None) else []
        for a, path in extra:
            if id(a) not in seen:
                seen.add(id(a))
                out.append((a, path))
        self.entries = out

    def open(self):
        self.collect()
        g = self.win.geometry()
        self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 70)
        self.edit.clear()
        self._filter("")
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def _filter(self, text):
        words = _norm(text).split()
        rows = []
        for a, path in self.entries:
            name = _norm(a.text())
            hay = name + " " + _norm(path)
            if words and not all(w in hay for w in words):
                continue
            score = 0
            if words:
                score -= 3 if name.startswith(words[0]) else 0
                score -= 2 if any(t.startswith(words[0]) for t in name.split()) else 0
                score -= 1 if words[0] in name else 0
            rows.append((score, a, path))
        if not words:  # niente scritto: in cima i comandi usati per ultimi (0.19.2), poi tutti gli altri come prima
            recent = self.recent()
            rank = {key: i for i, key in enumerate(recent)}
            rows = [(rank.get(self.key_of(a), len(recent)) - len(recent), a, path) for _s, a, path in rows]
        rows.sort(key=lambda r: r[0])
        self.list.clear()
        for _score, a, path in rows[:80]:
            it = QListWidgetItem(a.icon(), _clean(a.text()) + ("  ✓" if a.isCheckable() and a.isChecked() else ""))
            it.setData(Qt.UserRole, a)
            it.setData(Qt.UserRole + 1, path if a.isEnabled() else tr("{0} · non disponibile ora", path))
            it.setData(Qt.UserRole + 2, a.shortcut().toString(QKeySequence.NativeText))
            if not a.isEnabled():
                it.setForeground(QColor(tc("#55627E")))
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run(self, it):
        a = it.data(Qt.UserRole) if it is not None else None
        if a is None or not a.isEnabled():
            return
        self.remember(a)
        self.hide()
        QTimer.singleShot(0, a.trigger)

    # -- comandi usati per ultimi (0.19.2): si ricordano per nome interno, quindi valgono in ogni lingua
    RECENT_MAX = 6

    def key_of(self, a):
        for k, v in getattr(self.win, "acts", {}).items():
            if v is a:
                return "a:" + k
        for k, v in getattr(self.win, "tool_actions", {}).items():
            if v is a:
                return "t:" + k
        return "x:" + _norm(a.text())

    def recent(self):
        v = self.win.qs.value("palette_recent", [])
        v = [v] if isinstance(v, str) else list(v or [])
        return [str(x) for x in v][: self.RECENT_MAX]

    def remember(self, a):
        key = self.key_of(a)
        self.win.qs.setValue("palette_recent", ([key] + [k for k in self.recent() if k != key])[: self.RECENT_MAX])

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.KeyPress:
            k = e.key()
            if k in (Qt.Key_Down, Qt.Key_Up):
                r = self.list.currentRow() + (1 if k == Qt.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(r, self.list.count() - 1)))
                return True
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self._run(self.list.currentItem())
                return True
            if k == Qt.Key_Escape:
                self.hide()
                return True
        return super().eventFilter(obj, e)


# ============================================================ menu radiale (tasto destro)
class RadialMenu(QWidget):
    """Otto azioni in cerchio intorno al cursore: si raggiungono con un gesto breve, senza leggere una lista."""
    R = 104
    SIZE = 300

    def __init__(self, parent, title, items, center=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.title = title
        import math

        c = self.SIZE / 2
        self.buttons = []
        for i, (label, act) in enumerate(items[:8]):
            a = -math.pi / 2 + i * 2 * math.pi / min(len(items), 8)
            b = QToolButton(self)
            b.setObjectName("bcRad")
            b.setIcon(act.icon())
            b.setIconSize(QSize(20, 20))
            b.setText(label)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(80, 80)
            b.setEnabled(act.isEnabled())
            b.setToolTip(_clean(act.text()))
            b.setStyleSheet(fontscale.css(css(
                            "QToolButton { background: #141B2B; border: 1px solid #2E3A56; border-radius: 40px; "
                            "color: #E8EDF7; font-size: 7.5pt; font-weight: 600; } "
                            "QToolButton:hover { background: " + ORANGE + "; color: #1A0E05; border-color: " + ORANGE + "; } "
                            "QToolButton:disabled { color: #55627E; }")))
            b.move(int(c + self.R * math.cos(a) - 40), int(c + self.R * math.sin(a) - 40))
            b.clicked.connect(lambda _=False, act=act: self._go(act))
            self.buttons.append(b)
        # 0.23.13: con una selezione, al centro c'è il livello (colore) degli oggetti: un clic e lo si cambia
        self.center = None
        if center is not None:
            label, act, icon = center
            b = QToolButton(self)
            b.setObjectName("bcRadC")
            b.setIcon(icon)
            b.setIconSize(QSize(18, 18))
            b.setText(label)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(84, 84)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"{title} · {_clean(act.text())}")
            b.setStyleSheet(fontscale.css(css(
                            "QToolButton { background: #0D1320; border: 1px solid #2E3A56; border-radius: 42px; "
                            "color: #E8EDF7; font-size: 7.5pt; font-weight: 700; } "
                            "QToolButton:hover { background: " + ORANGE + "; color: #1A0E05; border-color: " + ORANGE + "; }")))
            b.move(int(c - 42), int(c - 42))
            b.clicked.connect(lambda _=False, act=act: self._go(act))
            self.center = b

    def _go(self, act):
        self.close()
        QTimer.singleShot(0, act.trigger)

    def popup_at(self, global_pt):
        self.move(global_pt - QPoint(self.SIZE // 2, self.SIZE // 2))
        self.show()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.SIZE / 2, self.SIZE / 2)
        p.setPen(QPen(QColor(tc("#2E3A56")), 1))
        p.setBrush(QColor(10, 14, 23, 225))
        p.drawEllipse(c, 148, 148)
        p.setBrush(QColor(tc("#0D1320")))
        p.drawEllipse(c, 46, 46)
        if self.center is None:  # con il pulsante del livello al centro il titolo sta nel suo suggerimento
            p.setPen(QColor(tc("#C9D3E6")))
            p.setFont(style.ui_font(8, QFont.Weight.Bold))
            p.drawText(QRectF(c.x() - 44, c.y() - 20, 88, 40), Qt.AlignCenter | Qt.TextWordWrap, self.title)
        p.end()


# ============================================================ strati come «ricette»
class _ClickFrame(QFrame):
    """Riquadro che si comporta come un pulsante (clic o Invio/spazio) ma calcola l'altezza dal contenuto."""

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self.setFocusPolicy(Qt.StrongFocus)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            QTimer.singleShot(0, self._fn)
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            QTimer.singleShot(0, self._fn)
            return
        super().keyPressEvent(e)

    def mouseDoubleClickEvent(self, e):
        fn = getattr(self, "_dbl", None)
        if fn is not None and e.button() == Qt.LeftButton:
            QTimer.singleShot(0, fn)
            return
        super().mouseDoubleClickEvent(e)


class _ColorBar(QToolButton):
    """0.23.13 (Ale, 6/12): il colore accanto al nome dello strato è un pulsante. Un clic apre la scelta dei colori:
    con degli oggetti selezionati cambia livello a quelli, senza selezione a tutto lo strato. Prima l'unico modo, nel
    Banco, era la casella «Livello» della barra delle misure, che sugli schermi stretti finiva dietro la freccetta."""

    W, H = 24, 34

    def __init__(self, color, fn):
        super().__init__()
        self.color = color
        self.setObjectName("bcColorBar")
        # le misure anche nel foglio di stile: quello del Banco dà ai pulsanti un'altezza sua, che qui non deve valere
        self.setStyleSheet(f"QToolButton#bcColorBar {{ min-width: {self.W}px; max-width: {self.W}px; "
                           f"min-height: {self.H}px; max-height: {self.H}px; padding: 0; margin: 0; border: none; "
                           "background: transparent; }")
        self.setFixedSize(self.W, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setProperty("help_key", "banco:strato_colore")
        self.setAccessibleName(tr("Cambia colore"))
        self.setToolTip(tr("Cambia colore: con degli oggetti selezionati sposta quelli su un altro livello, senza "
                           "selezione tutto lo strato"))
        self.clicked.connect(fn)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.underMouse() or self.hasFocus()
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setPen(QPen(QColor("#FFFFFF" if on else "#3A4868"), 2 if on else 1))
        p.setBrush(QColor(self.color))
        p.drawRoundedRect(r, 6, 6)
        # la freccetta dice «qui si sceglie»: bianca con il bordo scuro, si legge su tutti i colori
        cx, cy = r.center().x(), r.bottom() - 7.0
        for col, wd in (("#0A0E17", 3.4), ("#FFFFFF", 1.6)):
            pen = QPen(QColor(col), wd)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPointF(cx - 3.5, cy - 1.5), QPointF(cx, cy + 2.0), QPointF(cx + 3.5, cy - 1.5)])


class ColorPicker(QFrame):
    """La scelta dei colori di uno strato (0.23.13): i 30 livelli e il livello strumenti T1, in una finestrella che si
    chiude da sola. Il titolo dice a che cosa si applica la scelta."""

    picked = Signal(int)
    COLS = 6

    def __init__(self, parent, title, current, used, note):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        from ..core.document import LAYER_COLORS
        from .canvas import TOOL_LAYER_COLOR
        from .widgets import Swatch

        self.setObjectName("bcColorPick")
        self.setStyleSheet(css(
            "QFrame#bcColorPick { background: #121826; border: 1px solid #2E3A56; } "
            "QFrame#bcColorPick QLabel { color: #E8EDF7; background: transparent; } "
            "QFrame#bcColorPick QLabel#bcMuted { color: #94A0B8; }"))
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 10, 12, 12)
        v.setSpacing(8)
        head = _label(title, "bcTitle", True)
        v.addWidget(head)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.swatches = {}
        for i, col in enumerate(LAYER_COLORS):
            sw = Swatch(col, f"{i:02d}", tr("Livello {0:02d}: già usato, gli oggetti si uniscono a questo strato", i)
                        if i in used else tr("Livello {0:02d}: libero", i))
            sw.setFixedSize(36, 28)
            sw.current, sw.used = (i == current), (i in used)
            sw.clicked.connect(lambda _=False, i=i: self._pick(i))
            grid.addWidget(sw, i // self.COLS, i % self.COLS)
            self.swatches[i] = sw
        v.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(8)
        t1 = Swatch(TOOL_LAYER_COLOR, "T1", tr("Livello strumenti T1: guide e contorni che non vengono mai incisi"))
        t1.setFixedSize(36, 28)
        t1.current, t1.used = (current == TOOL_LAYER), (TOOL_LAYER in used)
        t1.clicked.connect(lambda: self._pick(TOOL_LAYER))
        self.swatches[TOOL_LAYER] = t1
        row.addWidget(t1)
        row.addWidget(_label(tr("Strumenti: non viene mai inciso"), "bcMuted"), 1)
        v.addLayout(row)
        foot = _label(note, "bcMuted", True)
        v.addWidget(foot)
        self.setFixedWidth(self.COLS * 36 + (self.COLS - 1) * 4 + 26)

    def _pick(self, i):
        self.close()
        self.picked.emit(i)

    def open_at(self, anchor):
        """Sotto il pulsante, senza uscire dallo schermo."""
        self.adjustSize()
        pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        scr = anchor.screen() or QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            pos.setX(max(g.left() + 4, min(pos.x(), g.right() - self.width() - 4)))
            if pos.y() + self.height() > g.bottom() - 4:
                pos.setY(max(g.top() + 4, anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 4))
        self.move(pos)
        self.show()

    def open_near(self, pos=None):
        """Vicino al puntatore (comando dal menu, dalla ricerca o dal menu radiale), dentro lo schermo."""
        from PySide6.QtGui import QCursor

        self.adjustSize()
        pos = QPoint(pos) if pos is not None else QCursor.pos()
        scr = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        pos -= QPoint(self.width() // 2, 24)
        if scr is not None:
            g = scr.availableGeometry()
            pos.setX(max(g.left() + 4, min(pos.x(), g.right() - self.width() - 4)))
            pos.setY(max(g.top() + 4, min(pos.y(), g.bottom() - self.height() - 4)))
        self.move(pos)
        self.show()


def layer_swatch(colors, size=14):
    """Quadratino del livello: un colore pieno, oppure a strisce quando gli oggetti stanno su più livelli."""
    from PySide6.QtGui import QIcon, QPainterPath, QPixmap

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size, size), 3, 3)
    p.setClipPath(clip)
    p.setPen(Qt.NoPen)
    colors = list(colors)[:4] or ["#55627E"]
    step = size / len(colors)
    for i, col in enumerate(colors):
        p.setBrush(QColor(col))
        p.drawRect(QRectF(i * step, 0, step + 0.5, size))
    p.end()
    return QIcon(pm)


def selection_layers(ed):
    """I livelli degli oggetti selezionati che si possono modificare, in ordine."""
    return sorted({leaf.layer for s in ed.editable() for leaf, _ in s.leaves()})


def choose_layer(win, anchor=None, strato=None, pos=None):
    """0.23.13 (Ale, 6/12: «la gestione dei livelli facile da raggiungere ovunque»): la scelta del colore, la stessa
    da ogni punto del programma (colore di uno strato, «Nuovo strato», barra della selezione, centro del menu radiale,
    comando «Cambia livello (colore)…», anche nell'interfaccia Classica). A che cosa si applica lo dice il titolo:
    - degli oggetti selezionati → quegli oggetti;
    - niente di selezionato e uno strato (clic sul suo colore) → tutto lo strato;
    - niente di selezionato e nessuno strato → i prossimi disegni.
    -> la finestrella, o None se non c'è niente da fare."""
    from ..core.document import default_layer

    ed = win.editor
    sel = ed.editable()
    if ed.selection and not sel:
        win.statusBar().showMessage(tr("Gli oggetti selezionati sono bloccati: sbloccali per cambiare loro "
                                       "il livello"), 6000)
        return None
    used = ed.doc.used_layer_indices()
    if sel:
        title = (tr("Colore per i {0} oggetti selezionati", len(sel)) if len(sel) != 1
                 else tr("Colore per l'oggetto selezionato"))
        mine = selection_layers(ed)
        current = mine[0] if len(mine) == 1 else None
    elif strato is not None:
        cs = ed.doc.layers.get(strato) or default_layer(strato, user=True)
        title = tr("Colore per tutto lo strato {0}", cs.label())
        current = strato
    else:
        title = tr("Colore per i prossimi disegni")
        current = ed.current_layer
    note = tr("Ogni colore è un livello, con la sua velocità e la sua potenza. Il pallino bianco segna i colori già "
              "usati.")
    rail = getattr(getattr(win, "banco", None), "rail", None)
    pop = ColorPicker(rail if rail is not None else win, title, current, used, note)
    pop.picked.connect(lambda j: apply_layer(win, strato, j))
    win._layer_pop = pop
    if rail is not None:
        rail._color_pop = pop
    if anchor is not None:
        pop.open_at(anchor)
    else:
        pop.open_near(pos)
    return pop


def apply_layer(win, strato, j):
    """La scelta fatta nella finestrella (vedi choose_layer)."""
    ed = win.editor
    bar = win.statusBar()
    rail = getattr(getattr(win, "banco", None), "rail", None)
    sel = ed.editable()
    if ed.selection and not sel:
        return
    if sel:
        if all(leaf.layer == j for s in sel for leaf, _ in s.leaves()):
            return
        new = j != TOOL_LAYER and j not in ed.doc.used_layer_indices()
        ed.set_layer(j)
        name = ed.doc.layer(j).label()
        if j == TOOL_LAYER:
            bar.showMessage(tr("Oggetti selezionati sul livello strumenti T1: non verranno incisi"), 6000)
        elif new:
            bar.showMessage(tr("Nuovo strato {0}: regola qui a sinistra velocità e potenza", name) if rail is not None
                            else tr("Oggetti selezionati spostati sullo strato {0}", name), 8000)
            if rail is not None:
                rail.open_index = j
        else:
            bar.showMessage(tr("Oggetti selezionati spostati sullo strato {0}", name), 6000)
    elif strato is not None and (rail is None or strato != rail.pending):
        n, how, left = ed.recolor_layer(strato, j)
        if not n:
            if left:
                bar.showMessage(tr("Gli oggetti di questo strato sono bloccati: sbloccali per cambiare colore"), 6000)
            return
        name = ed.doc.layer(j).label()
        if j == TOOL_LAYER:
            text = tr("Strato spostato sul livello strumenti T1: non verrà inciso")
        elif how == "colore":
            text = tr("Lo strato ha cambiato colore: ora è {0}, con le stesse impostazioni", name)
        else:
            text = tr("Strato unito a {0}: valgono velocità e potenza di {0}", name)
        if left:
            text += " · " + tr("{0} oggetti bloccati sono rimasti dov'erano", left)
        bar.showMessage(text, 8000)
        if rail is not None and rail.open_index == strato:
            rail.open_index = j if j != TOOL_LAYER else None
    else:  # i prossimi disegni: nel Banco lo strato scelto si vede subito nella colonna, anche se è ancora vuoto
        ed.set_layer(j)
        for name in ("palette", "numeric"):  # Classica: la barra dei colori e la casella del livello segnano la scelta
            refresh = getattr(getattr(win, name, None), "refresh", None)
            if callable(refresh):
                refresh()
        if j == TOOL_LAYER:
            bar.showMessage(tr("I prossimi disegni vanno sul livello strumenti T1: non verranno incisi"), 8000)
        else:
            from ..core.document import default_layer

            # il livello entra nel progetto solo quando ci si disegna o lo si apre: qui serve solo il suo nome
            cs = ed.doc.layers.get(j) or default_layer(j, user=True)
            bar.showMessage(tr("I prossimi disegni nascono sullo strato {0}", cs.label()), 8000)
        if rail is not None:
            rail.pending = j if j != TOOL_LAYER else None
    if rail is not None:
        rail.schedule()


class LayerRail(QWidget):
    def __init__(self, win):
        super().__init__(win.canvas)
        self.pending = None  # 0.23.13: lo strato scelto per i prossimi disegni, finché è vuoto
        self.win, self.ed = win, win.editor
        self.open_index = None
        self.compact = win.qs.value("banco_rail_compact", "false") in (True, "true")
        self._pending = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QHBoxLayout()
        self.title = _label(tr("STRATI · IN ORDINE DI LAVORO"), "bcSection")
        head.addWidget(self.title, 1)
        self.b_compact = QToolButton()
        self.b_compact.setObjectName("bcChip")
        self.b_compact.setCursor(Qt.PointingHandCursor)
        self.b_compact.clicked.connect(self.toggle_compact)
        head.addWidget(self.b_compact)
        v.addLayout(head)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.inner = QWidget()
        self.box = QVBoxLayout(self.inner)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(8)
        self.area.setWidget(self.inner)
        v.addWidget(self.area, 1)
        self.foot = QWidget()
        fl = QVBoxLayout(self.foot)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(6)
        self.b_new = _chip(tr("+ Nuovo strato…"), lambda: self.pick_color(None),
                           tr("Scegli un colore: gli oggetti selezionati passano su quello strato; senza selezione ci "
                              "nascono i prossimi disegni"))
        self.b_new.setProperty("help_key", "banco:strato_nuovo")
        fl.addWidget(self.b_new)
        self.color_hint = _label(tr("Clic sul colore di uno strato per cambiarlo. Con degli oggetti selezionati "
                                    "cambia solo quelli: così nasce uno strato nuovo."), "bcMuted", True)
        fl.addWidget(self.color_hint)
        fl.addWidget(_chip(tr("Libreria materiali…"), win.material_library,
                           tr("Applica i valori di un materiale agli strati")))
        fl.addWidget(_chip(tr("Tabella completa degli strati"), lambda: win.banco.officina_show("layers")))
        v.addWidget(self.foot)
        self.ed.changed.connect(self.schedule)
        self.ed.selection_changed.connect(self.schedule)
        self.rebuild()

    def schedule(self):
        if not self._pending:
            self._pending = True
            QTimer.singleShot(0, self.rebuild)

    def set_job_marks(self, current, done):
        """0.23.12: lo strato in incisione adesso e quelli già incisi (li decide la finestra principale)."""
        new = (current, frozenset(done or ()))
        if new != getattr(self, "_job_marks", (None, frozenset())):
            self._job_marks = new
            self.schedule()

    def _job_mark(self, cs, parent=None):
        """Il segno del lavoro in corso per questo strato (una piccola etichetta), o None."""
        from . import job_marks

        cur, done = getattr(self, "_job_marks", (None, frozenset()))
        kind = job_marks.kind_of(cs.index, cur, done)
        if kind is None:
            return None
        lab = QLabel(parent)
        lab.setObjectName("bcJobMark")
        lab.setProperty("job_mark", kind)
        lab.setPixmap(job_marks.pixmap(kind, 14, self.devicePixelRatioF()))
        lab.setFixedSize(16, 16)
        lab.setToolTip(job_marks.tip(kind))
        lab.setAccessibleName(job_marks.tip(kind))
        lab.setAttribute(Qt.WA_TransparentForMouseEvents)
        return lab

    def toggle_compact(self):
        self.compact = not self.compact
        self.win.qs.setValue("banco_rail_compact", self.compact)
        self.rebuild()
        self.win.banco.relayout()

    def width_hint(self):
        return 64 if self.compact else 300

    def desired_height(self):
        """Solo l'altezza che serve: sotto le schede il piano resta cliccabile."""
        w = self.width_hint()

        def hfw(widget):
            lay = widget.layout()
            if lay is not None and lay.hasHeightForWidth():
                return lay.heightForWidth(w)
            return widget.sizeHint().height()

        h = max(self.title.sizeHint().height(), self.b_compact.sizeHint().height()) + 8 + hfw(self.inner) + 6
        if not self.compact:
            h += hfw(self.foot) + 8
        return h + 4

    def rebuild(self):
        self._pending = False
        while self.box.count():
            it = self.box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.title.setVisible(not self.compact)
        self.foot.setVisible(not self.compact)
        self.b_compact.setText("»" if self.compact else "«")
        self.b_compact.setToolTip(tr("Allarga gli strati") if self.compact else tr("Riduci gli strati a una colonna di colori"))
        layers = [cs for cs in self.ed.doc.used_layers() if cs.index != TOOL_LAYER]
        if not layers and not self.compact:
            hint = _label(tr("Ancora nessuno strato. Disegna o importa qualcosa: ogni colore diventa uno strato, "
                             "con velocità, potenza e passate."), "bcMuted", True)
            card = QFrame()
            card.setObjectName("bcCard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            cl.addWidget(hint)
            self.box.addWidget(card)
        for cs in layers:
            self.box.addWidget(self._compact_card(cs) if self.compact else self._card(cs))
        # 0.23.13: lo strato scelto con «Nuovo strato» si vede subito, anche prima di disegnarci
        if self.pending is not None and (self.pending != self.ed.current_layer
                                         or self.pending in self.ed.doc.used_layer_indices()):
            self.pending = None
        if self.pending is not None and not self.compact:
            self.box.addWidget(self._card(self._pending_settings(), empty=True))
        self.box.addStretch(1)
        banco = getattr(self.win, "banco", None)
        if banco is not None:
            QTimer.singleShot(0, banco.relayout)

    def _compact_card(self, cs):
        b = QPushButton()
        b.setFixedSize(56, 52)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(f"{cs.label()} · {units.fmt(cs.speed)} · {cs.power_max:g}% · {cs.passes}×")
        b.setStyleSheet(css("QPushButton { background: #121826; border: 1px solid #263048; border-radius: 14px; } "
                        "QPushButton:hover { border-color: #4FB4FF; }"))
        sw = QLabel(b)
        sw.setGeometry(15, 13, 26, 26)
        sw.setStyleSheet(css(f"background: {cs.color}; border-radius: 8px;" + ("" if cs.output else "border: 2px dashed #94A0B8;")))
        sw.setAttribute(Qt.WA_TransparentForMouseEvents)
        mark = self._job_mark(cs, b)  # 0.23.12: in alto a destra del colore
        if mark is not None:
            mark.move(38, 2)
            b.setToolTip(b.toolTip() + "\n" + mark.toolTip())

        def open_full():
            self.open_index = cs.index
            self.toggle_compact()
        b.clicked.connect(open_full)
        return b

    def _pending_settings(self):
        """Le impostazioni dello strato ancora vuoto: quelle del progetto se ci sono già, altrimenti quelle di partenza
        (il livello entra nel progetto solo quando lo si apre per regolarlo o ci si disegna)."""
        from ..core.document import default_layer

        return self.ed.doc.layers.get(self.pending) or default_layer(self.pending, user=True)

    def _card(self, cs, empty=False):
        from ..core.document import MODE_LABELS

        is_open = self.open_index == cs.index
        card = QFrame()
        card.setObjectName("bcCardOn" if is_open else "bcCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(8)
        head = _ClickFrame(lambda: self._toggle_open(cs.index))
        head.setObjectName("bcLayerHead")
        head.setCursor(Qt.PointingHandCursor)
        hl = QHBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        # 0.23.13: clic = scegli il colore (di uno strato vuoto: il colore dei prossimi disegni)
        bar = _ColorBar(cs.color, lambda: self.pick_color(None if empty else cs.index))
        bar.setProperty("layer_index", cs.index)
        card.setProperty("strato_vuoto", bool(empty))
        txt = QVBoxLayout()
        txt.setSpacing(0)
        # 0.22.10 (Rino; Ale 25/11): «non inciso» sta sulla riga del nome, dove c'è spazio, e nessuna delle due righe
        # può allargare la scheda (prima « · non inciso» in fondo alla riga sotto faceva uscire le caselle)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        name = _ElideLabel(cs.label(), "bcTitle")
        top.addWidget(name, 1)
        mark = self._job_mark(cs)  # 0.23.12: in incisione adesso / già inciso
        if mark is not None:
            top.addWidget(mark)
        off = None
        if not cs.output:
            off = _label(tr("non inciso"), "bcOff")
            top.addWidget(off)
        summ = _ElideLabel(tr("Vuoto · i prossimi disegni") if empty else
                           tr("{0} · {1:g}% · {2}×", units.fmt(cs.speed), cs.power_max, cs.passes)
                           + (tr(" · aria") if cs.air else "")
                           + (tr(" · pausa prima") if getattr(cs, "pause_before", False) else ""), "bcMuted")
        txt.addLayout(top)
        txt.addWidget(summ)
        head.setToolTip(name.fulltext + (" · " + tr("non inciso") if off is not None else "") + "\n" + summ.fulltext
                        + ("\n" + mark.toolTip() if mark is not None else ""))
        tag = _label(MODE_LABELS.get(cs.mode, cs.mode).upper(), "bcTag")
        for w in (name, summ, tag) + ((off,) if off is not None else ()):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        hl.addWidget(bar)
        hl.addLayout(txt, 1)
        hl.addWidget(tag)
        v.addWidget(head)
        if is_open:
            v.addWidget(self._editor(cs))
        return card

    def _toggle_open(self, idx):
        self.open_index = None if self.open_index == idx else idx
        if self.open_index is not None and idx == self.pending:
            self.ed.doc.layer(idx)  # lo strato vuoto entra nel progetto quando lo si apre per regolarlo
        self.rebuild()

    # ------------------------------------------------------------ 0.23.13: il colore dello strato
    def _color_bar(self, idx):
        for b in self.inner.findChildren(_ColorBar):
            if b.property("layer_index") == idx:
                return b
        return None

    def pick_color(self, idx):
        """Apre la scelta dei colori dal colore dello strato idx (None = «Nuovo strato»): vedi choose_layer."""
        anchor = self._color_bar(idx) if idx is not None else self.b_new
        return choose_layer(self.win, anchor=anchor or self, strato=idx)

    def apply_color(self, idx, j):
        apply_layer(self.win, idx, j)

    def _apply(self, idx, vals, label):
        def later():
            cs = self.ed.doc.layers.get(idx)
            if cs is None:
                return
            todo = {k: v for k, v in vals.items() if getattr(cs, k) != v}
            if not todo:
                return

            def do():
                for k, v in todo.items():
                    setattr(cs, k, v)
            self.ed.run(label, do)
        QTimer.singleShot(0, later)

    def _editor(self, cs):
        from ..core.document import MODE_LABELS

        w = QWidget()
        g = QVBoxLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        mode = QComboBox()
        for k, lab in MODE_LABELS.items():
            mode.addItem(lab, k)
        mode.setCurrentIndex(max(0, mode.findData(cs.mode)))
        mode.activated.connect(lambda _i: self._apply(cs.index, {"mode": mode.currentData()}, tr("Modalità livello")))
        g.addWidget(mode)

        def slider_row(label, lo, hi, val, step, suffix, key, undo_label):
            box = QVBoxLayout()
            box.setSpacing(2)
            top = QHBoxLayout()
            top.addWidget(_label(label, "bcMuted"), 1)
            sp = units.SpeedIntSpin() if key == "speed" else QSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setValue(int(round(val)))
            sp.setSuffix(suffix)
            sp.setKeyboardTracking(False)
            sp.setFixedWidth(118)
            top.addWidget(sp)
            box.addLayout(top)
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            sl.setSingleStep(step)
            sl.setValue(int(round(val)))
            sl.valueChanged.connect(lambda x: (sp.blockSignals(True), sp.setValue(x), sp.blockSignals(False)))
            sl.sliderReleased.connect(lambda: self._apply(cs.index, {key: float(sl.value())}, undo_label))
            sp.valueChanged.connect(lambda x: (sl.blockSignals(True), sl.setValue(x), sl.blockSignals(False),
                                               self._apply(cs.index, {key: float(x)}, undo_label)))
            box.addWidget(sl)
            if key == "power_max" and getattr(self.win.profile, "power_knob", False):
                # 0.22.9 (Evo, K40): la potenza è sulla manopola della macchina
                for wdg in (sp, sl):
                    wdg.setEnabled(False)
                    wdg.setToolTip(tr("Su questa macchina la potenza si regola con la manopola: il lavoro accende e "
                                      "spegne soltanto (la potenza dei livelli non conta)"))
            return box

        g.addLayout(slider_row(tr("Velocità"), 10, 36000, cs.speed, 60 if units.per_s() else 100, units.suffix(), "speed",
                               tr("Velocità livello")))
        g.addLayout(slider_row(tr("Potenza"), 0, 100, cs.power_max, 1, " %", "power_max", tr("Potenza livello")))
        row = QHBoxLayout()
        row.addWidget(_label(tr("Passate"), "bcMuted"))
        ps = QSpinBox()
        ps.setRange(1, 99)
        ps.setValue(cs.passes)
        ps.setKeyboardTracking(False)
        ps.valueChanged.connect(lambda x: self._apply(cs.index, {"passes": int(x)}, tr("Passate livello")))
        row.addWidget(ps)
        row.addStretch(1)
        g.addLayout(row)
        checks = QHBoxLayout()
        out = QCheckBox(tr("Incidi"))
        out.setChecked(cs.output)
        out.toggled.connect(lambda x: self._apply(cs.index, {"output": bool(x)}, tr("Incidi livello")))
        air = QCheckBox(tr("Aria"))
        air.setChecked(cs.air)
        air.toggled.connect(lambda x: self._apply(cs.index, {"air": bool(x)}, tr("Aria livello")))
        checks.addWidget(out)
        checks.addWidget(air)
        checks.addStretch(1)
        g.addLayout(checks)
        btns = QHBoxLayout()
        btns.addWidget(_chip(tr("Tutte le impostazioni…"), lambda: self._full(cs.index)))
        btns.addWidget(_chip(tr("Seleziona"), lambda: self._select(cs.index), tr("Seleziona le forme di questo strato")))
        g.addLayout(btns)
        return w

    def _full(self, idx):
        from .panels_design import CutSettingsDialog

        cs = self.ed.doc.layers.get(idx)
        if cs is None:
            return
        dlg = CutSettingsDialog(cs, self.win.profile, self.win)
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.values()

            def do():
                for k, v in vals.items():
                    setattr(cs, k, v)
            self.ed.run(tr("Impostazioni di taglio"), do)

    def _select(self, idx):
        shapes = [s for s in self.ed.doc.shapes if any(leaf.layer == idx for leaf, _ in s.leaves())]
        self.ed.select(shapes)


# ============================================================ percorso «dal disegno al pezzo»
SCROLL_GAP = 6  # px fra i pulsanti dei passi e la barra di scorrimento


class JobFlow(QFrame):
    def cool_refresh(self, profile=None):
        """0.23.16: la riga delle pause di raffreddamento (nascosta se sono spente)."""
        from .. import raffreddamento

        txt = raffreddamento.riassunto(profile if profile is not None else self.win.profile)
        self.cool_line.setText(f"{txt} · <a href='cool'>{tr('Cambia…')}</a>" if txt else "")
        self.cool_line.setVisible(bool(txt))

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("bcCard")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)
        # 0.19.2: i quattro passi stanno in un'area che scorre quando lo schermo è basso; le due spunte di
        # sicurezza e il pulsante di avvio restano fuori, in fondo, sempre visibili e sempre nello stesso punto
        self.steps_host = QWidget()
        self.steps_host.setObjectName("bcSteps")
        v = QVBoxLayout(self.steps_host)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("bcStepsScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea#bcStepsScroll, QWidget#bcSteps { background: transparent; border: none; }")
        self.scroll.setWidget(self.steps_host)
        # 0.25.1 (rinosp, #48): quando c'è, la barra di scorrimento non si appoggia più ai pulsanti
        self.scroll.verticalScrollBar().rangeChanged.connect(
            lambda _a, b: v.setContentsMargins(0, 0, SCROLL_GAP if b > 0 else 0, 0))
        outer.addWidget(self.scroll, 1)
        v.addWidget(_label(tr("DAL DISEGNO AL PEZZO"), "bcSection"))
        self.steps = []
        for n in range(4):
            row = QHBoxLayout()
            row.setSpacing(10)
            dot = QLabel(str(n + 1))
            dot.setFixedSize(24, 24)
            dot.setAlignment(Qt.AlignCenter)
            col = QVBoxLayout()
            col.setSpacing(1)
            t = _label("", "bcTitle")
            d = _label("", "bcMuted", True)
            col.addWidget(t)
            col.addWidget(d)
            row.addWidget(dot, 0, Qt.AlignTop)
            row.addLayout(col, 1)
            v.addLayout(row)
            self.steps.append((dot, t, d))
            if n == 1:
                r2 = QHBoxLayout()
                r2.addWidget(_chip(tr("Materiali…"), win.material_library))
                r2.addWidget(_chip(tr("Test materiale…"), win.material_test))
                v.addLayout(r2)
            if n == 2:
                r3 = QHBoxLayout()
                r3.addWidget(_chip(tr("Anteprima"), win.preview_job, tr("Simula il percorso del laser e calcola il tempo")))
                self.b_verify = _chip(tr("Verifica"), win.verify_job, tr("La scheda controlla tutto il G-code prima di partire"))
                r3.addWidget(self.b_verify)
                v.addLayout(r3)
            if n == 3:
                r4 = QHBoxLayout()
                self.b_frame = _chip(tr("Contorno"), self._frame_or_stop, tr("La testa percorre il bordo del lavoro"))
                r4.addWidget(self.b_frame)
                r4.addWidget(_chip(tr("Camera"), lambda: win.banco.officina_show("camera")))
                r4.addWidget(_chip(tr("Origine"), lambda: win.banco.officina_show("laser"),
                                   tr("Da dove parte il lavoro: piano, posizione attuale, origine utente")))
                v.addLayout(r4)
        v.addWidget(_chip(tr("Guardia fiamme…"), win.fire_guard_dialog,
                          tr("La camera sorveglia il lavoro e lo ferma se vede una fiamma (spenta di partenza)")))
        # 0.23.16: le pause di raffreddamento accese per questa macchina, in una riga (come nella Classica)
        self.cool_line = _label("", "bcMuted", True)
        self.cool_line.setVisible(False)
        self.cool_line.linkActivated.connect(lambda *_: win.cool_dialog())
        v.addWidget(self.cool_line)
        v.addWidget(_chip(tr("Controllo dal telefono…"), win.phone_dialog,
                          tr("Pausa, stop, avanzamento e camera dal telefono sulla rete di casa")))
        v.addStretch(1)
        safety = QFrame()
        safety.setStyleSheet(css("QFrame { background: #0D1320; border-radius: 12px; }"))
        sl = QVBoxLayout(safety)
        sl.setContentsMargins(10, 8, 10, 8)
        self.c_glasses = QCheckBox(tr("Occhiali protettivi indossati"))
        self.c_air = QCheckBox(tr("Aria e aspirazione accese"))
        for c in (self.c_glasses, self.c_air):
            c.toggled.connect(self.refresh)
            sl.addWidget(c)
        self.safety = safety
        outer.addWidget(safety)
        self.b_start = HoldButton(tr("Tieni premuto per incidere"))
        self.b_start.setObjectName("bcStart")
        self.b_start.setCursor(Qt.PointingHandCursor)
        self.b_start.held.connect(self._start)
        self.b_start.clicked.connect(self._click_start)
        outer.addWidget(self.b_start)
        self.note = _label("", "bcMuted", True)
        self.note.setAlignment(Qt.AlignCenter)
        self.note.setMinimumHeight(self.note.fontMetrics().lineSpacing() * 2 + 2)  # due righe sempre: l'avvio non si sposta
        outer.addWidget(self.note)
        win.editor.changed.connect(self.refresh)
        win.ctl.connection_changed.connect(self._refresh_any)  # 0.21.2: metodi, non lambda (si staccano da soli)
        win.ctl.job_finished.connect(self._refresh_any)
        win.ctl.status_changed.connect(self._frame_state)  # 0.23.16: «Contorno» / «Ferma»
        win.ctl.connection_changed.connect(self._frame_state)
        self._timer = QTimer(self)  # tempo stimato dopo un'anteprima, stato della macchina
        self._timer.timeout.connect(self.refresh)
        self._timer.start(1500)
        self.refresh()

    def _refresh_any(self, *_):
        self.refresh()

    def _click_start(self):
        if not self.win.ctl.connected:
            self.win.toggle_connection()

    # -- altezze per la disposizione (0.19.2)
    def pinned_height(self):
        """Margini + spunte di sicurezza + pulsante di avvio + nota: la parte che non scorre mai."""
        lay = self.layout()
        m = lay.contentsMargins()
        start_h = max(self.b_start.sizeHint().height(), self.b_start.minimumSizeHint().height(), 52)
        note_h = max(self.note.minimumHeight(), self.note.sizeHint().height())
        return m.top() + m.bottom() + self.safety.sizeHint().height() + start_h + note_h + 3 * lay.spacing()

    def steps_height(self, width):
        """Altezza che serve ai quattro passi per stare tutti in vista, alla larghezza data."""
        m = self.layout().contentsMargins()
        inner = max(120, width - m.left() - m.right())
        lay = self.steps_host.layout()
        return lay.heightForWidth(inner) if lay.hasHeightForWidth() else self.steps_host.sizeHint().height()

    def natural_height(self, width):
        return self.pinned_height() + self.steps_height(width)

    def steps_needed(self):
        """Altezza che serve ai passi alla larghezza che hanno adesso nell'area che scorre."""
        lay = self.steps_host.layout()
        w = self.scroll.viewport().width()
        return lay.heightForWidth(w) if lay.hasHeightForWidth() and w > 0 else self.steps_host.sizeHint().height()

    MIN_STEPS = 96  # sotto questa altezza i passi non si leggono più: piuttosto si stringono le proprietà

    def _start(self):
        if self.win.ctl.connected and self.c_glasses.isChecked() and self.c_air.isChecked():
            self.win.start_job()

    def _set(self, n, state, title, text):
        dot, t, d = self.steps[n]
        colors = {"ok": ("#3DD68C", "✓"), "todo": ("#FFB37A", str(n + 1)), "warn": ("#E5484D", "!")}
        col, sym = colors[state]
        dot.setText(sym)
        dot.setStyleSheet(f"background: {col}; color: #0B0B0B; border-radius: 12px; font-weight: 800;")  # testo scuro sul pallino colorato, in entrambi i temi
        t.setText(title)
        d.setText(text)

    # 0.23.16 (Stefano Modena, Falcon): nel Banco lo Stop sta nella cabina, che si apre solo con un lavoro: durante il
    # Contorno non c'era niente da cliccare per fermare la testa. Ora, finché la testa si muove (o è ferma a metà)
    # fuori da un lavoro, «Contorno» diventa «Ferma» e fa lo stesso Stop di sempre.
    def _frame_moving(self):
        from .panels_machine import MOVING, board_state

        ctl = self.win.ctl
        # niente «Door»: con il coperchio aperto a macchina ferma (Falcon) il pulsante resta «Contorno» (riesame)
        return not ctl.job_active and not ctl.checking and board_state(ctl) in MOVING + ("Hold",)

    def _frame_or_stop(self):
        if self._frame_moving():
            self.win.ctl.stop_job()
        else:
            self.win.frame_job("box")

    def _frame_state(self, *_):
        stop = self._frame_moving()
        if stop == getattr(self, "_frame_stop", None):
            return
        self._frame_stop = stop
        b = self.b_frame
        b.setText(tr("■  Ferma") if stop else tr("Contorno"))
        b.setToolTip(tr("Ferma la testa: laser spento, buffer svuotato") if stop
                     else tr("La testa percorre il bordo del lavoro"))

    def refresh(self, *_):
        win = self.win
        doc = win.editor.doc
        shapes = [s for s in doc.shapes if not s.hidden]
        layers = [cs for cs in doc.used_layers() if cs.index != TOOL_LAYER]
        out = [cs for cs in layers if cs.output]
        if not shapes:
            self._set(0, "todo", tr("Disegno"), tr("Ancora vuoto: disegna, scrivi o importa (Ctrl+I)"))
        else:
            b = doc.bounds()
            inside = b.isNull() or (b.left() >= -0.01 and b.top() >= -0.01 and b.right() <= win.profile.bed_x + 0.01
                                    and b.bottom() <= win.profile.bed_y + 0.01)
            self._set(0, "ok" if inside else "warn", tr("Disegno"),
                      (tr("{0} oggetti su {1} strati", len(shapes), len(layers)) if len(layers) != 1
                       else tr("{0} oggetti su 1 strato", len(shapes)) if len(shapes) != 1 else tr("1 oggetto su 1 strato"))
                      + ("" if inside else tr(" · qualcosa esce dal piano")))
        if not out:
            self._set(1, "todo", tr("Strati e materiale"), tr("Nessuno strato da incidere"))
        else:
            self._set(1, "ok", tr("Strati e materiale"), (tr("{0} strati da incidere · valori dalla libreria o a mano", len(out)) if len(out) != 1
                       else tr("1 strato da incidere · valori dalla libreria o a mano")))
        job = win.job
        if job is not None and job.lines:
            self._set(2, "ok", tr("Controllo"), tr("Lavoro pronto · tempo stimato {0}", _hms(job.seconds)))
        else:
            self._set(2, "todo", tr("Controllo"), tr("Guarda l'anteprima: calcola percorso e tempo"))
        rot = win.rotary_settings() if hasattr(win, "rotary_settings") else None
        rot_txt = tr(" · rotativo attivo") if rot else ""
        if win.ctl.connected:
            self._set(3, "todo", tr("Posiziona sul materiale"), tr("Fai il contorno o guarda la foto del piano") + rot_txt)
        else:
            self._set(3, "warn", tr("Posiziona sul materiale"), tr("Laser non connesso") + rot_txt)
        connected = win.ctl.connected
        self.b_verify.setEnabled(connected)
        self.b_frame.setEnabled(connected)
        ready = connected and bool(out) and not win.ctl.job_active
        safe = self.c_glasses.isChecked() and self.c_air.isChecked()
        if not connected:
            self.b_start.setText(tr("Collega il laser"))
            self.b_start.setEnabled(True)
            self.note.setText(tr("Clic per connettere la macchina sull'ultima porta usata"))
        else:
            self.b_start.setText(tr("Tieni premuto per incidere"))
            self.b_start.setEnabled(ready and safe)
            self.note.setText(tr("Spunta le due voci di sicurezza per abilitare l'avvio") if not safe else
                              (tr("Tieni premuto un secondo: si apre la conferma finale") if ready else ""))


# ============================================================ barra contestuale accanto alla selezione
class _CtxGrip(QWidget):
    """0.25.1: un bordo della barra delle misure che si trascina (a sinistra la sposta, a destra la allarga). Sta nel
    margine della barra: non toglie posto alle caselle."""

    W = 8

    def __init__(self, bar, resize):
        super().__init__(bar)
        self.bar, self.resize_grip = bar, resize
        self.setCursor(Qt.SizeHorCursor if resize else Qt.SizeAllCursor)
        self.setToolTip(tr("Trascina per allargare o stringere la barra. Doppio clic: larghezza automatica") if resize else
                        tr("Trascina per spostare la barra. Doppio clic: torna accanto alla selezione"))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tc("#6F7D9C")))
        for k in (-1, 0, 1):
            p.drawEllipse(QPointF(self.width() / 2, self.height() / 2 + 5 * k), 1.3, 1.3)
        p.end()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.bar.presa(e.globalPosition(), self.resize_grip)

    def mouseMoveEvent(self, e):
        self.bar.trascina(e.globalPosition())

    def mouseReleaseEvent(self, _e):
        self.bar.lascia()

    def mouseDoubleClickEvent(self, _e):
        self.bar.automatica(larghezza=self.resize_grip, posto=not self.resize_grip)


class ContextBar(QFrame):
    """Misure e comandi della selezione, accanto alla selezione.

    0.19.2: non è mai più larga dello spazio fra gli strati e la colonna destra (prima, sugli schermi piccoli,
    copriva gli uni e l'altra); la riga dei comandi si può richiudere con la freccetta, e sugli schermi bassi parte
    richiusa: resta una riga sola e il piano si vede meglio. Tutti i comandi restano nel menu radiale (tasto destro)
    e nella ricerca (Ctrl+F)."""

    MIN_W = 320  # px: più stretta non si legge niente
    FOLD_BELOW = 700  # altezza del piano (px) sotto la quale la riga dei comandi parte richiusa

    def __init__(self, win):
        super().__init__(win.canvas)
        self.win = win
        self.setObjectName("bcCtx")
        a = win.acts
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 8)
        v.setSpacing(4)
        win.removeToolBar(win.numeric)
        win.numeric.setParent(self)
        # 0.18.2: etichette X, Y, L, A, R chiare: sul pannello scuro il grigio del tema chiaro quasi non si leggeva
        # 0.20.3: i campi si sono allargati perché il numero si legga intero (la prima cifra usciva tagliata); il
        # posto in più si prende da etichette e separatori, così nella barra entra quello che entrava prima
        win.numeric.setStyleSheet(css("QToolBar { background: transparent; border: none; } "
                                  "QLabel#numlabel { color: #C3CEE3; padding: 0 2px 0 3px; } "
                                  "QToolBar::separator { margin: 4px 3px; } "
                                  # 0.23.13: la freccetta delle altre misure si deve vedere (era larga 12 px e grigia)
                                  "QToolBar QToolButton#qt_toolbar_ext_button { background: #22304D; border: 1px solid "
                                  "#3A4868; border-radius: 5px; min-width: 16px; } "
                                  "QToolBar QToolButton#qt_toolbar_ext_button:hover { border-color: #4FB4FF; }"))
        win.numeric.set_compact(True)
        acts_num = win.numeric.actions()
        for k, act in enumerate(acts_num):  # il tipo di forma è già scritto nella scheda Proprietà: qui toglie posto
            if win.numeric.widgetForAction(act) is getattr(win.numeric, "info", None):
                act.setVisible(False)
            # 0.23.13: il livello della selezione sta nel pulsante qui accanto, sempre in vista (la casella della barra
            # finiva dietro la freccetta sugli schermi stretti); la casella e la sua etichetta escono dalla barra
            if win.numeric.widgetForAction(act) is getattr(win.numeric, "layer_combo", None):
                act.setVisible(False)
                if k and isinstance(win.numeric.widgetForAction(acts_num[k - 1]), QLabel):
                    acts_num[k - 1].setVisible(False)
        self.chip = QToolButton()
        self.chip.setObjectName("bcLayerChip")
        self.chip.setCursor(Qt.PointingHandCursor)
        self.chip.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.chip.setIconSize(QSize(14, 14))
        self.chip.setFixedHeight(22)
        self.chip.setProperty("help_key", "banco:strato_colore")
        self.chip.setAccessibleName(tr("Cambia colore"))
        self.chip.setStyleSheet(fontscale.css(css(
            "QToolButton#bcLayerChip { background: #172034; border: 1px solid #2A3550; border-radius: 6px; "
            "color: #E8EDF7; padding: 0 6px; font-size: 8pt; font-weight: 600; } "
            "QToolButton#bcLayerChip:hover, QToolButton#bcLayerChip:focus { border-color: #4FB4FF; }")))
        self.chip.clicked.connect(lambda: choose_layer(win, anchor=self.chip))
        self.expanded = False  # 0.23.13: la freccetta delle misure allarga davvero la barra
        self.b_less = QToolButton()
        self.b_less.setObjectName("bcFold")
        self.b_less.setCursor(Qt.PointingHandCursor)
        self.b_less.setAutoRaise(True)
        self.b_less.setFixedSize(22, 22)
        self.b_less.setIconSize(QSize(14, 14))
        self.b_less.setIcon(style.icon("chevron_left", tc("#C3CEE3"), 14))
        self.b_less.setToolTip(tr("Riduci la barra delle misure"))
        self.b_less.clicked.connect(lambda: self.set_expanded(False))
        self.b_less.hide()
        self.b_fold = QToolButton()
        self.b_fold.setObjectName("bcFold")
        self.b_fold.setCursor(Qt.PointingHandCursor)
        self.b_fold.setAutoRaise(True)
        self.b_fold.setFixedSize(22, 22)
        self.b_fold.setIconSize(QSize(14, 14))
        self.b_fold.clicked.connect(self.toggle_fold)
        ext = win.numeric.findChild(QToolButton, "qt_toolbar_ext_button")
        self._ext = ext
        if ext is not None:  # «»» delle misure che non entrano: l'icona di Qt è scura, sul pannello scuro non si vede
            ext.setIcon(style.icon("chevron_right", tc("#E8EDF7"), 16))  # chiara sul fondo scuro, scura nel tema chiaro
            ext.setToolTip(tr("Le altre misure della selezione"))
            ext.setCursor(Qt.PointingHandCursor)
            # 0.23.13 (Ale, 6/12): fuori dalla finestra principale il pulsante di Qt non fa niente (il suo menu non può
            # mostrare le caselle). Il clic lo prende la barra, che si allarga quanto serve sopra i pannelli di fianco
            ext.installEventFilter(self)
        win.numeric.show()
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(4)
        top.addWidget(self.chip, 0, Qt.AlignVCenter)
        top.addWidget(win.numeric, 1)
        top.addWidget(self.b_less, 0, Qt.AlignVCenter)
        top.addWidget(self.b_fold, 0, Qt.AlignVCenter)
        v.addLayout(top)
        self.row2 = QWidget()
        row = QHBoxLayout(self.row2)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for k in ("duplicate", "group", "ungroup", "weld"):
            row.addWidget(_act_button(a[k], "bcTool", 18))
        row.addWidget(_sep())
        row.addWidget(_menu_button(tr("Allinea"), [a["align_left"], a["align_hcenter"], a["align_right"], None, a["align_top"],
                                                   a["align_vcenter"], a["align_bottom"], None, a["align_center"], None,
                                                   a["dist_h"], a["dist_v"], a["dist_hc"], a["dist_vc"], None,
                                                   a["same_w"], a["same_h"], None, self.win.tool_actions["quota"],
                                                   a["ties_clear"]]))
        row.addWidget(_menu_button(tr("Combina"), [a["union"], a["difference"], a["intersection"], a["xor"], None,
                                                   a["crop_shape"], a["crop_bed"], None,  # 0.21.0
                                                   a["photo_clip"], a["photo_unclip"], a["photo_cut_outline"]]))  # 0.20.3
        row.addWidget(_menu_button(tr("Serie"), [a["grid_array"], a["circ_array"], a["along_path"]]))
        self.wide_only = [_act_button(a[k], "bcTool", 18) for k in ("nest", "offset", "to_path")]
        for b in self.wide_only:
            row.addWidget(b)
        self._more_base = [a["flip_h"], a["flip_v"], a["rot_cw"], a["rot_ccw"], None, a["front"], a["back"],
                           None, a["break"], a["join"], a["close_paths"], a["reverse"], a["duplicates"],
                           None, a["lock"], a["unlock"], None, a["fit_sel"]]
        self._more_narrow = [a["nest"], a["offset"], a["to_path"], None]
        self.b_more = _menu_button(tr("Altro"), self._more_base)
        row.addWidget(self.b_more)
        row.addStretch(1)
        row.addWidget(_act_button(a["delete"], "bcTool", 18))
        v.addWidget(self.row2)
        # 0.25.1 (rinosp, #48): la barra si sposta (dal bordo sinistro o da uno spazio vuoto) e si allarga (dal bordo
        # destro). Vale finché non si rimette in automatico, anche al prossimo avvio
        self.posto = self._leggi_numeri("banco_ctx_pos", 2, 0.0, 1.0)  # frazioni dello spazio libero, o None
        larga = self._leggi_numeri("banco_ctx_w", 1, self.MIN_W, 10000)
        self.larga = int(larga[0]) if larga else None
        self._presa = None  # (allarga?, punto dello schermo, x, y, larghezza) mentre si trascina
        self._mossa = False
        self.g_move, self.g_size = _CtxGrip(self, False), _CtxGrip(self, True)
        self.narrow = False
        self._fold_choice = win.qs.value("banco_ctx_fold", "auto")  # auto | open | closed
        self._apply_fold()
        self.hide()

    # -- 0.25.1: spostata e allargata a mano
    def _leggi_numeri(self, chiave, quanti, minimo, massimo):
        try:
            v = [float(x) for x in str(self.win.qs.value(chiave, "") or "").split(";")]
        except ValueError:
            return None
        return tuple(v) if len(v) == quanti and all(minimo <= x <= massimo for x in v) else None

    def _spazio(self):
        """(x più a sinistra, y più in alto, quanto si può andare a destra, quanto in basso) per la barra com'è adesso."""
        cv = self.win.canvas
        return RULER + 8, 8, max(cv.width() - self.width() - 8 - (RULER + 8), 0), max(cv.height() - self.height() - 96 - 8, 0)

    def presa(self, punto, allarga):
        self._presa, self._mossa = (allarga, punto, self.x(), self.y(), self.width()), False

    def trascina(self, punto):
        if self._presa is None:
            return
        allarga, da, x, y, w = self._presa
        d = punto - da
        if not self._mossa and abs(d.x()) + abs(d.y()) < 5:
            return  # un clic non sposta niente
        self._mossa = True
        x0, y0, dx, dy = self._spazio()
        if allarga:
            self.larga = int(max(self.MIN_W, min(w + d.x(), self.win.canvas.width() - 8 - x)))
            self.expanded = False
            self._ferma_a = (x, y)  # mentre si allarga il bordo sinistro sta fermo
        else:
            self.posto = (min(max((x + d.x() - x0) / dx, 0.0), 1.0) if dx else 0.0,
                          min(max((y + d.y() - y0) / dy, 0.0), 1.0) if dy else 0.0)
        self.place(self.win.canvas, *getattr(self, "_last_insets", (300, 300)))

    def lascia(self):
        mossa, self._presa, self._mossa, self._ferma_a = self._mossa, None, False, None
        if mossa:
            self._ricorda()

    def automatica(self, larghezza=False, posto=False):
        """Di nuovo la larghezza che serve, o di nuovo accanto alla selezione."""
        self._presa, self._mossa, self._ferma_a = None, False, None
        if larghezza:
            self.larga = None
        if posto:
            self.posto = None
        self._ricorda()
        self.place(self.win.canvas, *getattr(self, "_last_insets", (300, 300)))

    def _ricorda(self):
        self.win.qs.setValue("banco_ctx_pos", "" if self.posto is None else f"{self.posto[0]:.4f};{self.posto[1]:.4f}")
        self.win.qs.setValue("banco_ctx_w", "" if self.larga is None else str(self.larga))

    def mousePressEvent(self, e):  # uno spazio vuoto della barra
        if e.button() == Qt.LeftButton:
            self.presa(e.globalPosition(), False)
        e.accept()

    def mouseMoveEvent(self, e):
        self.trascina(e.globalPosition())
        e.accept()

    def mouseReleaseEvent(self, e):
        self.lascia()
        e.accept()

    def mouseDoubleClickEvent(self, e):
        self.automatica(posto=True)
        e.accept()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for g, x in ((self.g_move, 0), (self.g_size, self.width() - _CtxGrip.W)):
            g.setGeometry(x, 6, _CtxGrip.W, max(self.height() - 12, 10))
            g.raise_()

    # -- 0.23.13: la freccetta delle misure che non entrano
    def eventFilter(self, obj, e):
        if obj is getattr(self, "_ext", None):
            t = e.type()
            if t in (QEvent.Move, QEvent.Resize):  # 0.25.1 (#48): Qt le lascia meno posto della sua larghezza: era tagliata
                fuori = obj.x() + obj.width() - self.win.numeric.width()
                if fuori > 0:
                    obj.move(obj.x() - fuori, obj.y())
                return False
            if t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
                if e.button() == Qt.LeftButton:
                    QTimer.singleShot(0, lambda: self.set_expanded(not self.expanded))
                return True
            if t == QEvent.MouseButtonRelease:
                return True
            if t == QEvent.KeyPress and e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
                QTimer.singleShot(0, lambda: self.set_expanded(not self.expanded))
                return True
        return super().eventFilter(obj, e)

    def set_expanded(self, on):
        """Barra larga quanto serve a tutte le misure (anche sopra i pannelli di fianco), o di nuovo stretta."""
        self.expanded = bool(on)
        self.place(self.win.canvas, *getattr(self, "_last_insets", (300, 300)))

    def sync_layer(self):
        """Il pulsante del livello: colore e nome del livello della selezione (a strisce se sono più d'uno)."""
        ed = self.win.editor
        mine = selection_layers(ed) or sorted({leaf.layer for s in ed.selection for leaf, _ in s.leaves()})
        from ..core.document import default_layer

        def cs(i):
            return ed.doc.layers.get(i) or default_layer(i, user=True)
        key = tuple((i, cs(i).label()) for i in mine)
        if key == getattr(self, "_chip_key", None):
            return
        self._chip_key = key
        from .canvas import TOOL_LAYER_COLOR

        cols = [TOOL_LAYER_COLOR if i == TOOL_LAYER else cs(i).color for i in mine]
        self.chip.setIcon(layer_swatch(cols))
        if len(mine) == 1:
            name = "T1" if mine[0] == TOOL_LAYER else cs(mine[0]).label()
            self.chip.setText((name if len(name) <= 10 else name[:9] + "…") + " ▾")
            self.chip.setToolTip(tr("Livello della selezione: {0}. Clic per cambiare colore", name))
        else:
            self.chip.setText(tr("Più livelli") + " ▾")
            self.chip.setToolTip(tr("La selezione sta su più livelli. Clic per metterla tutta su un colore"))

    # -- riga dei comandi richiudibile
    def folded(self):
        if self._fold_choice in ("open", "closed"):
            return self._fold_choice == "closed"
        return self.win.canvas.height() < self.FOLD_BELOW

    def toggle_fold(self):
        self._fold_choice = "open" if self.folded() else "closed"
        self.win.qs.setValue("banco_ctx_fold", self._fold_choice)
        self._apply_fold()
        self.place(self.win.canvas, *getattr(self, "_last_insets", (300, 300)))

    def _apply_fold(self):
        closed = self.folded()
        self.row2.setVisible(not closed)
        self.b_fold.setIcon(style.icon("chevron_down" if closed else "chevron_up", tc("#C3CEE3"), 14))
        self.b_fold.setToolTip(tr("Mostra i comandi sulla selezione") if closed else
                               tr("Nascondi i comandi: resta una riga sola e il piano si vede meglio"))

    def _set_narrow(self, narrow):
        if narrow == self.narrow:
            return
        self.narrow = narrow
        for b in self.wide_only:
            b.setVisible(not narrow)
        m = self.b_more.menu()
        m.clear()
        for act in (self._more_narrow if narrow else []) + self._more_base:
            m.addSeparator() if act is None else m.addAction(act)

    def place(self, canvas, rail_w, right_w):
        ed = self.win.editor
        self._last_insets = (rail_w, right_w)
        if not ed.selection or self.win.banco.dragging or self.win.banco.locked():
            if not ed.selection:
                self.expanded = False  # la prossima selezione riparte dalla barra stretta
            self.hide()
            return
        self.sync_layer()
        r = ed.selection_bounds()
        cv = canvas
        pts = [cv.to_view(QPointF(x, y)) for x in (r.left(), r.right()) for y in (r.top(), r.bottom())]
        off = cv.viewport().pos()
        left = min(p.x() for p in pts) + off.x()
        right = max(p.x() for p in pts) + off.x()
        top = min(p.y() for p in pts) + off.y()
        bottom = max(p.y() for p in pts) + off.y()
        lo = RULER + 10 + rail_w + 12  # a destra degli strati
        band = cv.width() - right_w - 14 - 12 - lo  # fino alla colonna destra
        self._apply_fold()
        self._set_narrow(False)
        self.b_less.setVisible(False)
        self.adjustSize()
        if self.sizeHint().width() <= band:
            self.expanded = False  # ci sta tutto: non c'è niente da allargare
        # 0.23.13: allargata con la freccetta, la barra può stare sopra gli strati e la colonna destra (finché la
        # persona non la riduce o cambia selezione); lo spazio è tutto il piano
        room = cv.width() - RULER - 16
        if self.expanded:
            self.b_less.setVisible(True)
            self.adjustSize()
            band_now = room
        else:
            band_now = band if self.larga is None else min(self.larga, room)
        if self.sizeHint().width() > band_now:  # non ci sta: i tre comandi in più passano nel menu «Altro»
            self._set_narrow(True)
            self.adjustSize()
        # mai più larga dello spazio libero: la riga delle misure, se serve, mostra il resto con la freccetta «›»
        w = min(self.sizeHint().width(), max(band_now, self.MIN_W))
        self.resize(w, self.sizeHint().height())
        h = self.height()
        x = int((left + right) / 2 - w / 2)
        y = int(bottom + 16)
        if y + h > cv.height() - 96:
            y = int(top - h - 16)
        y = max(8, min(y, cv.height() - h - 96))
        if getattr(self, "_ferma_a", None):
            x, y = self._ferma_a
        elif self.posto is not None:
            x0, y0, dx, dy = self._spazio()
            x, y = int(round(x0 + self.posto[0] * dx)), int(round(y0 + self.posto[1] * dy))
        elif self.expanded or self.larga is not None:
            x = max(RULER + 8, min(x, cv.width() - w - 8))
        else:
            hi = lo + band - w
            x = max(lo, min(x, hi)) if hi >= lo else max(RULER + 8, hi)
        if self._ext is not None:
            self._ext.setToolTip(tr("Riduci la barra delle misure") if self.expanded
                                 else tr("Le altre misure della selezione"))
        self.move(x, y)
        self.show()
        self.raise_()


# ============================================================ cabina durante il lavoro
class Cockpit:
    def __init__(self, win):
        self.win = win
        cv = win.canvas
        self.top = QFrame(cv)
        self.top.setObjectName("bcCockpitTop")
        tl = QHBoxLayout(self.top)
        tl.setContentsMargins(16, 8, 16, 8)
        self.state = _label(tr("INCISIONE IN CORSO"))
        self.state.setStyleSheet(css("color: #FFD3B3; font-weight: 800; letter-spacing: 1px;"))
        self.detail = _label("")
        self.detail.setStyleSheet(css("color: #FFE8D6;"))
        tl.addWidget(self.state)
        tl.addSpacing(14)
        tl.addWidget(self.detail)
        self.side = QFrame(cv)
        self.side.setObjectName("bcCard")
        sv = QVBoxLayout(self.side)
        sv.setContentsMargins(16, 14, 16, 16)
        sv.setSpacing(10)
        sv.addWidget(_label(tr("TEMPO RIMANENTE"), "bcSection"))
        self.left = _label("—", "bcBig")
        self.left.setFont(style.mono_font(28))
        sv.addWidget(self.left)
        self.eta = _label("", "bcMuted")
        sv.addWidget(self.eta)
        self.lines = _label("", "bcMuted")
        self.lines.setFont(style.mono_font(8.5))
        sv.addWidget(self.lines)
        sv.addSpacing(6)
        sv.addWidget(_label(tr("REGOLA SENZA FERMARTI"), "bcSection"))
        self.ov = {}
        for kind, label in (("feed", tr("Velocità")), ("power", tr("Potenza"))):
            r = QHBoxLayout()
            r.addWidget(_label(label, "bcTitle"), 1)
            minus = QPushButton("−")
            minus.setObjectName("bcStep")
            minus.setToolTip(tr("Riduci del 10%"))
            plus = QPushButton("+")
            plus.setObjectName("bcStep")
            plus.setToolTip(tr("Aumenta del 10%") + "\n" + OVERRIDE_TIP[kind]())
            val = _label("100%")
            val.setFont(style.mono_font(11))
            val.setFixedWidth(60)
            val.setAlignment(Qt.AlignCenter)
            minus.clicked.connect(lambda _=False, k=kind: self._ov(k, -10))
            plus.clicked.connect(lambda _=False, k=kind: self._ov(k, +10))
            r.addWidget(minus)
            r.addWidget(val)
            r.addWidget(plus)
            sv.addLayout(r)
            self.ov[kind] = val
        self.b_air = QPushButton(tr("Aria"))
        self.b_air.setObjectName("bcChip")
        self.b_air.setCheckable(True)
        self.b_air.setMinimumHeight(40)
        self.b_air.clicked.connect(lambda: win.laser.b_air.toggle())
        win.laser.b_air.toggled.connect(self._air_state)
        sv.addWidget(self.b_air)
        self.bottom = QFrame(cv)
        self.bottom.setObjectName("bcIsland")
        bl = QHBoxLayout(self.bottom)
        bl.setContentsMargins(10, 10, 10, 10)
        bl.setSpacing(12)
        self.b_pause = QPushButton(tr("Pausa"))
        self.b_pause.setObjectName("bcPause")
        self.b_pause.setIcon(style.icon("pause", "#1A0E05"))
        self.b_pause.setIconSize(QSize(22, 22))
        self.b_pause.clicked.connect(lambda: win.laser.b_pause.toggle())
        win.laser.b_pause.toggled.connect(self._pause_state)
        self.b_stop = QPushButton(tr("Stop"))
        self.b_stop.setObjectName("bcStop")
        self.b_stop.setIcon(style.icon("stop", "#FFFFFF"))
        self.b_stop.setIconSize(QSize(20, 20))
        self.b_stop.clicked.connect(win.ctl.stop_job)
        bl.addWidget(self.b_pause)
        bl.addWidget(self.b_stop)
        self.widgets = (self.top, self.side, self.bottom)
        for w in self.widgets:
            w.hide()
        self._t0 = 0.0
        self._air_state(win.laser.b_air.isChecked())

    def _air_state(self, on):
        self.b_air.setChecked(bool(on))
        self.b_air.setText(tr("Aria accesa") if on else tr("Aria spenta"))

    def _pause_state(self, paused):
        self.b_pause.setText(tr("Riprendi") if paused else tr("Pausa"))
        self.b_pause.setIcon(style.icon("play" if paused else "pause", "#1A0E05"))
        self.state.setText(tr("IN PAUSA") if paused else tr("INCISIONE IN CORSO"))

    def _ov(self, kind, delta):
        lp = self.win.laser
        sl = lp.ov_speed if kind == "feed" else lp.ov_power
        val = max(10, min(200, sl.value() + delta))
        sl.setValue(val)
        lp._override(kind, val)  # come il cursore: sopra il 100% dice se la scheda può salire (0.17.2)
        self.ov[kind].setText(f"{val}%")

    def enter(self):
        self._t0 = time.time()
        lp = self.win.laser
        self.ov["feed"].setText(f"{lp.ov_speed.value()}%")
        self.ov["power"].setText(f"{lp.ov_power.value()}%")
        self._pause_state(lp.b_pause.isChecked())
        for w in self.widgets:
            w.show()
            w.raise_()

    def leave(self):
        for w in self.widgets:
            w.hide()

    def progress(self, done, total):
        base = max(0, int(getattr(self.win.ctl, "progress_base", 0) or 0))  # 0.25.0: ripresa, dal punto dello Stop
        done, total = done + base, total + base
        pct = 100.0 * done / max(total, 1)
        doc = self.win.editor.doc
        i = doc.plate_index(getattr(self.win, "_job_plate", None))
        where = doc.plate_name(i) + " · " if i is not None and len(doc.plates) > 1 else ""  # quale piano di lavoro
        self._detail = where + tr("{0:.0f}% · riga {1} di {2}", pct, done, total)
        self._show_detail()
        self._place_top(self.win.canvas)
        self.tick()

    def _show_detail(self):
        """0.23.12: alla riga di dettaglio si aggiunge il livello in incisione («In incisione: C07 · livello 2 di
        3»). Nel Banco, mentre il laser lavora, la colonna degli strati è nascosta: il livello si legge qui."""
        layer = getattr(self.win, "job_layer_text", lambda: "")()
        text = getattr(self, "_detail", "") + (" · " + layer if layer else "")
        if text != self.detail.text():
            self.detail.setText(text)
            self._place_top(self.win.canvas)

    def tick(self):
        """0.23.5 (Deborah K.): tempo che manca dal controllo (pesato riga per riga, senza le pause, che scende piano
        invece di saltare); lo chiamano le righe confermate e i report di stato."""
        if not self._t0:
            return
        self._show_detail()  # 0.23.12: il livello cambia anche quando non arrivano righe confermate
        rest = self.win.ctl.job_time_left() if self.win.ctl.job_active else None
        if rest is not None:
            self.left.setText(_hms(round_left(rest)))
            ctl = self.win.ctl
            n, sec = ctl.cool_left(rest) if hasattr(ctl, "cool_left") else (0, 0.0)
            # 0.23.18: durante una pausa di raffreddamento conta anche quello che ne resta
            sec += ctl.cool_pause_left() if hasattr(ctl, "cool_pause_left") else 0.0
            fine = time.strftime("%H:%M", time.localtime(time.time() + rest + sec))
            # 0.23.16: con le pause di raffreddamento l'ora della fine le conta, e si dice quante ne restano
            self.eta.setText(tr("finisce verso le {0} (+ {1} pause)", fine, n) if n
                             else tr("finisce verso le {0}", fine))
        else:  # 1.0 (Schivo): non si sa ancora: mai il numero rimasto dal lavoro di prima
            self.left.setText("—")
            self.eta.setText("")
        self.lines.setText(tr("trascorso {0}", _hms(time.time() - self._t0)))

    def _place_top(self, cv):
        """La scritta «Incisione in corso» in alto al centro, ma mai sopra le linguette dei piani di lavoro."""
        self.top.adjustSize()
        x, y = (cv.width() - self.top.width()) // 2, RULER + 10
        bar = getattr(self.win, "plate_bar", None)
        if bar is not None and bar.isVisible():
            g = bar.geometry().translated(cv.viewport().pos())
            if g.right() + 12 > x and g.top() < y + self.top.height() and g.bottom() > y:
                x = g.right() + 12
                right = cv.width() - getattr(cv, "fit_insets", (0, 0, 0, 0))[2]
                if x + self.top.width() > right:  # tante linguette: la scritta va sotto, senza coprire i pannelli
                    x, y = (cv.width() - self.top.width()) // 2, g.bottom() + 8
        self.top.move(x, y)

    def place(self, cv, editing=False, above=None):
        """editing: si sta preparando un altro piano di lavoro; la scheda dei tempi si nasconde (lascia il posto
        alle proprietà) e Pausa/Stop salgono sopra la barra degli strumenti."""
        self._place_top(cv)
        self.side.setFixedWidth(300)
        self.side.adjustSize()
        self.side.move(cv.width() - 316, 70)
        self.side.setVisible(not editing)
        self.bottom.adjustSize()
        y = cv.height() - self.bottom.height() - 18
        if editing and above is not None:
            y = above - self.bottom.height() - 10
        self.bottom.move((cv.width() - self.bottom.width()) // 2, y)
        for w in (self.top, self.bottom):
            w.raise_()


# ============================================================ Officina (laser, camera, console…)
class Officina(QFrame):
    TABS = (("laser", "Laser", "laser"), ("move", "Movimento", "move"), ("camera", "Camera", "camera"),
            ("machine", "Macchina", "machine"), ("console", "Console", "console"), ("layers", "Strati (tabella)", "layers"))

    def __init__(self, win):
        super().__init__(win.canvas)
        self.win = win
        self.setObjectName("bcOfficina")
        self.window_mode = False
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(6)
        head = QHBoxLayout()
        self.title = _label(tr("OFFICINA · laser, camera e macchina"), "bcSection")
        head.addWidget(self.title, 1)
        self.b_close = QToolButton()
        self.b_close.setObjectName("bcChip")
        self.b_close.setText("✕")
        self.b_close.setToolTip(tr("Chiudi l'Officina (resta tutto attivo)"))
        self.b_close.clicked.connect(self.hide_drawer)
        head.addWidget(self.b_close)
        v.addLayout(head)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.index = {}
        for key, title, icon in self.TABS:
            d = win.docks[key]
            w = d.widget()
            d.setWidget(QWidget())
            w.setParent(None)
            self.index[key] = self.tabs.addTab(w, style.icon(icon), tr(title))
        v.addWidget(self.tabs, 1)
        self.hide()

    def show_tab(self, key):
        if key in self.index:
            self.tabs.setCurrentIndex(self.index[key])
        self.show()
        self.raise_()
        if self.window_mode:
            self.activateWindow()
        else:
            self.win.banco.relayout()

    def hide_drawer(self):
        if self.window_mode:
            return
        self.hide()
        self.win.banco.relayout()

    def to_window(self, screen):
        self.window_mode = True
        self.hide()
        self.setParent(self.win, Qt.Window)
        self.setWindowTitle(tr("FreeLaserCut — Officina"))
        self.b_close.hide()
        self.title.setText(tr("OFFICINA · secondo monitor"))
        self.setStyleSheet(css("QFrame#bcOfficina { border-radius: 0; border: none; background: #0A0E17; }"))
        self.show()
        h = self.windowHandle()
        if h is not None:
            h.setScreen(screen)
        self.setGeometry(screen.availableGeometry())
        self.showMaximized()

    def to_drawer(self):
        if not self.window_mode:
            return
        self.window_mode = False
        self.hide()
        self.setParent(self.win.canvas, Qt.Widget)
        self.setStyleSheet("")
        self.b_close.show()
        self.title.setText(tr("OFFICINA · laser, camera e macchina"))
        self.hide()
        self.win.banco.relayout()

    def closeEvent(self, e):
        if self.window_mode:  # chiusa a mano sul secondo monitor: torna come cassetto
            e.ignore()
            self.win.banco.officina_screen = None
            QTimer.singleShot(0, self.to_drawer)
            return
        super().closeEvent(e)


# ============================================================ l'interfaccia Banco
class Banco(QObject):
    PROPS_MIN = 110  # altezza minima utile della scheda Proprietà

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.dragging = False
        self.cockpit_on = False
        self.officina_screen = None
        self._rpress = None
        cv = win.canvas
        heartbeat.beat()
        win.setStyleSheet(win.styleSheet() + fontscale.css(BANCO_QSS))
        heartbeat.beat()
        # --- via la disposizione classica (i comandi restano tutti, anche le scorciatoie)
        # con la barra dei menu e le barre nascoste Qt non attiverebbe più le loro scorciatoie:
        # le azioni vengono agganciate anche alla finestra, così Ctrl+S, Ctrl+K, R, E… restano tutte vive
        keep = list(win.actions())
        # PySide 6.9 può invalidare i menu quando si liberano i wrapper delle loro azioni.
        top_actions = win.menuBar().actions()
        self._menu_actions = list(top_actions)

        def hook(menu):
            actions = menu.actions()
            self._menu_actions.extend(actions)
            for a in actions:
                if a.menu() is not None:
                    hook(a.menu())
                elif not a.isSeparator() and a not in keep:
                    keep.append(a)
                    win.addAction(a)

        for a in top_actions:
            if a.menu() is not None:
                hook(a.menu())
        for tb in win.findChildren(QToolBar):
            if tb.parent() is win and tb is not win.numeric:
                for a in tb.actions():
                    if not a.isSeparator() and a not in keep and a.shortcut().toString():
                        keep.append(a)
                        win.addAction(a)
        win.menuBar().hide()
        for tb in win.findChildren(QToolBar):
            if tb.parent() is win and tb is not win.numeric:
                tb.hide()
        # --- pannelli: proprietà nella colonna destra, il resto nell'Officina
        self.props_card = QFrame()
        self.props_card.setObjectName("bcCard")
        pl = QVBoxLayout(self.props_card)
        pl.setContentsMargins(8, 8, 8, 8)
        pl.setSpacing(4)
        self.props_title = _label(tr("PROPRIETÀ"), "bcSection")
        pl.addWidget(self.props_title)
        win.docks["props"].setWidget(QWidget())
        win.props.setParent(None)
        win.props.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        pl.addWidget(win.props, 1)
        win.props.show()
        heartbeat.beat()
        self.officina = Officina(win)
        heartbeat.beat()
        for d in win.docks.values():
            win.removeDockWidget(d)
            d.hide()
        win.show_panel = self._show_panel
        win.reset_layout = self.reset_layout
        # --- comandi in più del Banco
        self.act_palette = QAction(style.icon("zoom_in"), tr("Cerca un comando…"), win)
        self.act_palette.setShortcuts([QKeySequence("Ctrl+F"), QKeySequence("F3")])
        self.act_palette.triggered.connect(self.open_palette)
        win.addAction(self.act_palette)
        self.act_officina = QAction(style.icon("machine"), tr("Apri / chiudi l'Officina"), win)
        self.act_officina.setShortcut(QKeySequence("Ctrl+Shift+W"))
        self.act_officina.triggered.connect(self.toggle_officina)
        win.addAction(self.act_officina)
        self.extra_actions = [(self.act_officina, tr("Banco"))]
        # --- barra superiore
        heartbeat.beat()
        self._build_top()
        heartbeat.beat()
        # --- sovrapposizioni sul piano
        heartbeat.beat()
        self.rail = LayerRail(win)
        heartbeat.beat()
        self.right = QWidget(cv)
        rv = QVBoxLayout(self.right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(10)
        rv.addWidget(self.props_card, 0)
        rv.addStretch(1)  # il vuoto sta in mezzo: il percorso del lavoro resta appoggiato in basso
        heartbeat.beat()
        self.flow = JobFlow(win)
        heartbeat.beat()
        rv.addWidget(self.flow, 0)
        heartbeat.beat()
        self._build_island()
        heartbeat.beat()
        heartbeat.beat()
        self.ctx = ContextBar(win)
        heartbeat.beat()
        heartbeat.beat()
        self.cockpit = Cockpit(win)
        heartbeat.beat()
        heartbeat.beat()
        self.palette = CommandPalette(win)
        heartbeat.beat()
        # --- collegamenti
        self._closing = False
        cv.installEventFilter(self)
        cv.viewport().installEventFilter(self)
        ed = win.editor
        ed.selection_changed.connect(self._sel_changed)
        ed.changed.connect(self._place_ctx_later)
        cv.zoom_changed.connect(lambda *_: self._place_ctx_later())
        cv.horizontalScrollBar().valueChanged.connect(lambda *_: self._place_ctx_later())
        cv.verticalScrollBar().valueChanged.connect(lambda *_: self._place_ctx_later())
        cv.tool_changed.connect(self._tool_changed)
        win.ctl.job_progress.connect(self._job_progress)
        win.ctl.job_finished.connect(self._job_finished)
        ed.plates_changed.connect(self._plate_changed)
        win.ctl.status_changed.connect(self._status)
        win.ctl.connection_changed.connect(self._connection_status)  # 0.21.2: metodo, non lambda
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda *_: QTimer.singleShot(400, self.check_screens))
        app.screenRemoved.connect(lambda *_: QTimer.singleShot(400, self.check_screens))
        self._status(None)
        QTimer.singleShot(0, self.relayout)
        QTimer.singleShot(600, self.check_screens)

    def _connection_status(self, *_):
        self._status(None)

    # ---------------------------------------------------------- barra superiore

    def _build_top(self):
        win = self.win
        tb = QToolBar(tr("Banco"))
        tb.setObjectName("bcTopBar")
        tb.setMovable(False)
        tb.setFloatable(False)
        top = QFrame()
        top.setObjectName("bcTop")
        h = QHBoxLayout(top)
        h.setContentsMargins(12, 6, 12, 6)
        h.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(style.app_icon().pixmap(26, 26))
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.proj = _TitleLabel("bcTitle")
        self.proj_sub = _label("", "bcMuted")
        self.proj_sub.setFont(style.ui_font(7.5))
        col.addWidget(self.proj)
        col.addWidget(self.proj_sub)
        left = QWidget()
        left.setLayout(col)
        left.setMinimumWidth(120)  # 0.23.17: era 220; il nome lungo del progetto si accorcia
        h.addWidget(left)
        h.addStretch(1)
        self.search = _ElideButton(tr("Cosa vuoi fare? Cerca tra tutti i comandi…") + "      " + tasti_mac("Ctrl+F"), min_w=150,
                                   short=tr("Cosa vuoi fare? Cerca tra tutti i comandi…"))
        self.search.setObjectName("bcSearch")
        self.search.setIcon(style.icon("zoom_in", tc("#94A0B8")))
        self.search.setCursor(Qt.PointingHandCursor)
        self.search.setMaximumWidth(560)  # 0.23.17: niente più minimo di 420 px, si accorcia con «…»
        self.search.clicked.connect(self.open_palette)
        h.addWidget(self.search)  # 0.23.17: senza fattore 2, prima arriva alla sua misura, poi lo spazio va ai lati
        h.addStretch(1)
        self.pill = _StatusPill(tr("Clic: connetti / disconnetti il laser"))
        self.pill.setObjectName("bcPill")
        self.pill.setCursor(Qt.PointingHandCursor)
        self.pill.clicked.connect(lambda: win.toggle_connection())
        h.addWidget(self.pill)
        self.b_off = QPushButton(tr("Officina"))
        self.b_off.setObjectName("bcChip")
        self.b_off.setIcon(style.icon("machine"))
        self.b_off.setToolTip(tr("Laser, movimento, camera, macchina e console (Ctrl+Shift+W)"))
        self.b_off.clicked.connect(self.toggle_officina)
        h.addWidget(self.b_off)
        gear = QToolButton()
        gear.setObjectName("bcChip")
        gear.setIcon(style.icon("settings"))
        gear.setToolTip(tr("Impostazioni: interfaccia, lingua, vista"))
        gear.setPopupMode(QToolButton.InstantPopup)
        gear.setMenu(win.m_settings)
        h.addWidget(gear)
        self.gear = gear
        help_b = QToolButton()
        help_b.setObjectName("bcChip")
        help_b.setDefaultAction(win.acts["help_mode"])
        help_b.setProperty("help_toggle", True)
        h.addWidget(help_b)
        sup = QPushButton(tr("Sostieni"))
        sup.setObjectName("bcSupport")
        sup.setIcon(style.icon("heart", color="#E5484D", active="#E5484D"))
        sup.setIconSize(QSize(13, 13))
        sup.setCursor(Qt.PointingHandCursor)
        sup.setToolTip(tr("Sostieni FreeLaserCut: contributo volontario allo sviluppo"))
        sup.clicked.connect(win.show_support)
        h.addWidget(sup)
        self.support = sup
        tb.addWidget(top)
        win.addToolBar(Qt.TopToolBarArea, tb)
        self.topbar = tb
        win.editor.history_changed.connect(self._update_project)
        win.editor.changed.connect(self._update_project)
        self._update_project()

    def _update_project(self, *_):
        d = self.win.editor.doc
        name = os.path.basename(d.path) if d.path else d.name
        self.proj.set_full(name)
        self.proj_sub.setText(tr("modifiche non salvate") if self.win.editor.dirty else
                              (tr("salvato") if d.path else tr("nuovo progetto")))

    def _status(self, st):
        from .main_window import sul_simulatore, stato_testo

        ctl = self.win.ctl
        if self.cockpit_on and ctl.job_active:  # 0.23.5: il tempo che manca scende anche fra una riga e l'altra
            self.cockpit.tick()
        if not ctl.connected:
            self.pill.setText(tr("○  Laser non connesso"))
            self.pill.setStyleSheet(css("QPushButton#bcPill { background: #161B26; border: 1px solid #2A3550; color: #C9D3E6; }"))
            return
        st = st or getattr(ctl, "last_status", None) or {}
        state = st.get("state", "Idle") if isinstance(st, dict) else "Idle"
        if getattr(ctl, "board_silent", lambda: False)():  # 0.23.13: niente «Pronta» finché la scheda non risponde
            st = {}
            state = "Muta" if getattr(self.win, "_scheda_muta", False) else "Attesa"
        pos = st.get("MPos") if isinstance(st, dict) else None
        name = getattr(self.win.profile, "name", "")
        ptxt = ""
        if pos:
            try:
                bx, by = self.win.profile.to_bed(pos[0], pos[1])
                ptxt = f"   X {bx:.1f}  Y {by:.1f}"
            except Exception:  # noqa: BLE001
                pass
        # 0.23.11: «· simulatore» quando non è il laser vero. 0.23.17: la pillola non allarga più la finestra
        self.pill.set_status("●  ", name, stato_testo(ctl, state), ptxt)
        col = {"Alarm": ("#3A1418", "#E5484D", "#FFD9DA"), "Run": ("#3A1D08", ORANGE, "#FFD3B3"),
               "Hold": ("#3A2A0A", "#F5A524", "#FFE8B8"), "Muta": ("#3A2A0A", "#F5A524", "#FFE8B8"),
               "Attesa": ("#161B26", "#2A3550", "#C9D3E6")}.get(state, ("#0F2A1E", "#1D5A3C", "#BFF2D6"))
        if sul_simulatore(ctl) and state == "Idle":
            col = ("#3A2A0A", "#F5A524", "#FFE8B8")
        col = tuple(tc(x) for x in col)
        self.pill.setStyleSheet(f"QPushButton#bcPill {{ background: {col[0]}; border: 1px solid {col[1]}; color: {col[2]}; }}")

    # ---------------------------------------------------------- isola degli strumenti
    def _build_island(self):
        win = self.win
        f = QFrame(win.canvas)
        f.setObjectName("bcIsland")
        h = QHBoxLayout(f)
        h.setContentsMargins(8, 7, 8, 7)
        h.setSpacing(3)
        for k in ("undo", "redo"):
            h.addWidget(_act_button(win.acts[k]))
        h.addWidget(_sep())
        for name in ("select", "nodes", "trim", "line", "freehand", "rect", "ellipse", "polygon", "star", "special",
                     "text"):
            btn = _act_button(win.tool_actions[name])
            h.addWidget(btn)
            if name == "nodes":
                # 0.23.18 (Ale, 16/12): passando sul pulsante Nodi, sopra, la barretta con tutti i comandi dei nodi
                from .nodi_barra import NodeBar
                self.node_bar = NodeBar(win, btn, "top")
        h.addWidget(_sep())
        for k in ("import", "photo", "trace", "exact_shape", "code", "text_path", "puzzle", "sculpt", "variables"):
            h.addWidget(_act_button(win.acts[k]))
        h.addWidget(_sep())
        from .righello_barra import RulerButton
        self.ruler = RulerButton(win, "top")  # 1.0: un pulsante per i due righelli, Misura e Quota
        self.ruler.setObjectName("bcTool")
        self.ruler.setIconSize(QSize(20, 20))
        h.addWidget(self.ruler)
        h.addWidget(_act_button(win.tool_actions["position"]))
        h.addWidget(_sep())
        self.tool_label = _label("", "bcMuted")
        self.tool_label.setMinimumWidth(150)
        self.tool_label.setAlignment(Qt.AlignCenter)
        h.addWidget(self.tool_label)
        self.island = f
        g = QFrame(win.canvas)  # vista, in basso a destra
        g.setObjectName("bcIsland")
        gh = QHBoxLayout(g)
        gh.setContentsMargins(6, 6, 6, 6)
        gh.setSpacing(3)
        for k in ("zoom_out", "fit", "zoom_in"):
            gh.addWidget(_act_button(win.acts[k], "bcTool", 18))
        self.view_box = g
        self.hint = _label(tasti_mac(tr("Tasto destro sul piano: menu radiale · Ctrl+F: tutti i comandi")), "bcMuted")
        self.hint.setParent(win.canvas)
        self.hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hint.setFont(style.ui_font(7.5))
        self._update_tool_label()

    def current_tool(self):
        cv = self.win.canvas
        return next((k for k, v in cv.tools.items() if v is cv.tool), "select")

    def _update_tool_label(self):
        act = self.win.tool_actions.get(self.current_tool())
        self.tool_label.setText(_clean(act.text()).split(":")[0] if act else "")

    def _tool_changed(self, name):
        self._update_tool_label()
        QTimer.singleShot(0, self.relayout)

    # ---------------------------------------------------------- disposizione
    def relayout(self):
        cv = self.win.canvas
        W, H = cv.width(), cv.height()
        top_pad = RULER + 10  # i pannelli non coprono i righelli
        rail_w = self.rail.width_hint()
        self.rail.setGeometry(RULER + 10, top_pad + 4, rail_w, min(self.rail.desired_height(), max(160, H - top_pad - 20 - 110)))
        right_w = 300
        drawer = self.officina.isVisible() and not self.officina.window_mode
        if drawer:
            self.officina.setGeometry(W - OFF_W - 14, top_pad, OFF_W, H - top_pad - 96)
            self.officina.raise_()
        props_on = self._props_visible()
        self.props_card.setVisible(props_on)
        full_h = max(120, H - top_pad - 96)
        # 0.19.2: la colonna destra è ancorata IN BASSO e il percorso del lavoro ha un'altezza che non dipende dalla
        # selezione: il pulsante di avvio resta sempre nello stesso punto. Le proprietà compaiono sopra, nello spazio
        # che c'è; se lo schermo è basso sono i quattro passi a scorrere, mai l'avvio a uscire dallo schermo.
        natural = self.flow.natural_height(right_w)
        floor_h = self.flow.pinned_height() + self.flow.MIN_STEPS
        props_h = 0
        if props_on:  # le proprietà prendono solo lo spazio che serve (al massimo quello che resta)
            host = self.win.props.widget()
            hl = host.layout() if host is not None else None
            inner = (hl.heightForWidth(right_w - 16) if hl is not None and hl.hasHeightForWidth()
                     else host.sizeHint().height() if host is not None else 200)
            want = 8 + self.props_title.sizeHint().height() + 4 + inner + 8 + 4
            room_full = full_h - 10 - natural  # spazio sopra il percorso quando sta tutto in vista
            room_max = full_h - 10 - floor_h  # spazio sopra il percorso ridotto al minimo (i passi scorrono)
            # quello che avanza sopra il percorso intero; se è poco, almeno PROPS_MIN (e allora scorrono i passi)
            props_h = min(want, max(self.PROPS_MIN, room_full), room_max)
            if props_h < 60:  # finestra davvero minuscola: meglio niente proprietà che un pulsante di avvio tagliato
                props_h = 0
                self.props_card.setVisible(False)
        flow_h = max(min(natural, full_h - (props_h + 10 if props_h else 0)), min(floor_h, full_h))
        self.flow.setFixedHeight(flow_h)
        if props_h:
            self.props_card.setFixedHeight(props_h)
        col_x, col_y = W - right_w - 14, top_pad
        self.right.setGeometry(col_x, col_y, right_w, full_h)
        self.right.layout().activate()
        # le altezze sopra sono previste; qui si misura: se ai passi manca qualche pixel e c'è posto, il percorso
        # si allunga, così la barra di scorrimento compare solo quando lo schermo è davvero basso
        sc = self.flow.scroll
        sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.flow.layout().activate()
        cap = full_h - (props_h + 10 if props_h else 0)
        missing = self.flow.steps_needed() - sc.viewport().height()
        if missing > 0 and flow_h < cap:
            flow_h = min(flow_h + missing, cap)
            self.flow.setFixedHeight(flow_h)
            self.right.layout().activate()
            self.flow.layout().activate()
            missing = self.flow.steps_needed() - sc.viewport().height()
        sc.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if missing > 0 else Qt.ScrollBarAlwaysOff)
        # la colonna occupa tutta l'altezza ma «esiste» solo dove ci sono le schede: nel vuoto sopra il percorso
        # il piano resta cliccabile
        region = QRegion(self.flow.geometry())
        if props_h:
            region = region.united(QRegion(self.props_card.geometry()))
        self.right.setMask(region)
        locked = self.locked()
        self.right.setVisible(not drawer and not locked)
        # isole in basso: strumenti al centro, vista a destra; su una finestra stretta non devono sovrapporsi
        self.view_box.adjustSize()
        vb_x = W - self.view_box.width() - 14
        self.tool_label.setVisible(True)
        self.island.adjustSize()
        ix = (W - self.island.width()) // 2
        if ix + self.island.width() > vb_x - 10:  # non c'è posto per tutti e due: via la scritta dello strumento
            self.tool_label.setVisible(False)
            self.island.adjustSize()
            ix = min((W - self.island.width()) // 2, vb_x - 10 - self.island.width())
        view_fits = ix >= 8
        if not view_fits:  # più stretta ancora: resta l'isola degli strumenti (lo zoom si fa con rotella e Ctrl+0)
            ix = max(8, (W - self.island.width()) // 2)
        self.island.move(ix, H - self.island.height() - 16)
        self.view_box.move(vb_x, H - self.view_box.height() - 16)
        self.hint.adjustSize()
        self.hint.move((W - self.hint.width()) // 2, self.island.y() - self.hint.height() - 6)
        self.island.setVisible(not locked)
        self.view_box.setVisible(not locked and view_fits)
        for w in (self.island, self.view_box):
            w.raise_()
        self.hint.setVisible(not self.cockpit_on and W > 900)
        self.rail.setVisible(not locked)
        cv.fit_insets = (rail_w + 24, 0, (OFF_W if drawer else right_w) + 24, 110)
        if getattr(self.win, "plate_bar", None) is not None:
            QTimer.singleShot(0, self.win.plate_bar, self.win.plate_bar.place)  # linguette dei piani fuori dai pannelli
        if getattr(self.win, "notes_tab", None) is not None:  # 0.23.5: anche la linguetta delle note
            QTimer.singleShot(0, self.win.notes_tab, self.win.notes_tab.place)
        if not getattr(cv, "_user_zoomed", False):
            cv.fit_bed()
        if self.cockpit_on:
            self.cockpit.place(cv, editing=not locked, above=self.island.y())
        self._place_ctx()

    def locked(self):
        """Durante l'incisione il piano in lavoro non si tocca col mouse (cabina di comando). Su un altro piano di
        lavoro invece si disegna: restano in vista solo l'avanzamento in alto e Pausa/Stop."""
        if not self.cockpit_on:
            return False
        uid = getattr(self.win, "_job_plate", None)
        return uid is None or self.win.editor.doc.plate.uid == uid

    def _plate_changed(self):
        if self.cockpit_on:
            self.relayout()

    def _props_visible(self):
        return bool(self.win.editor.selection) or self.current_tool() in ("rect", "ellipse", "polygon", "star", "special", "text")

    def _place_ctx_later(self, *_):
        QTimer.singleShot(0, self._place_ctx)

    def _place_ctx(self):
        drawer = self.officina.isVisible() and not self.officina.window_mode
        self.ctx.place(self.win.canvas, self.rail.width_hint(), OFF_W if drawer else 300)

    def _sel_changed(self):
        QTimer.singleShot(0, self.relayout)  # le proprietà cambiano altezza con la selezione
        self._place_ctx_later()

    # ---------------------------------------------------------- eventi sul piano: tasto destro, trascinamenti
    def eventFilter(self, obj, e):
        if self._closing or not isinstance(e, QEvent):  # 0.22.5: PySide6 6.9, vedi help_mode.eventFilter
            return False
        try:
            cv = self.win.canvas
            vp = cv.viewport()
        except RuntimeError:  # finestra già distrutta (uscita dal programma)
            self._closing = True
            return False
        t = e.type()
        if obj is cv and t == QEvent.Resize:
            QTimer.singleShot(0, self.relayout)
        elif obj is vp:
            if t == QEvent.MouseButtonPress:
                if self.locked() and e.button() == Qt.LeftButton:
                    return True  # durante il lavoro il piano non si modifica col mouse
                if e.button() == Qt.LeftButton:
                    self.dragging = True
                    self.ctx.hide()
                if e.button() == Qt.RightButton:
                    self._rpress = e.position()
            elif t == QEvent.MouseButtonRelease:
                if e.button() == Qt.LeftButton and self.dragging:
                    self.dragging = False
                    self._place_ctx_later()
                if e.button() == Qt.RightButton and not self.locked():
                    p0 = self._rpress
                    if p0 is not None and self.current_tool() in ("select", "nodes") \
                            and (e.position() - p0).manhattanLength() < 6:
                        self.open_radial(e.position(), e.globalPosition().toPoint())
                        return True
        return False

    def radial_items(self, view_pt=None):
        win, ed, cv = self.win, self.win.editor, self.win.canvas
        a = win.acts
        nt = cv.tools.get("nodes")
        if view_pt is not None and nt is not None and cv.tool is nt and nt.items:
            # 0.22.6 (rapporto 0573): con lo strumento Nodi, tasto destro su un nodo o su un tratto = i suoi comandi
            on_node, on_seg = nt.context_target(view_pt)
            if on_node:
                return tr("Nodo"), [(tr("Spezza"), a["node_break"]), (tr("Elimina"), a["node_delete"]),
                                    (tr("Angolo"), a["node_corner"]), (tr("Morbido"), a["node_smooth"]),
                                    (tr("Raccorda"), a["node_fillet"]), (tr("Unisci"), a["node_join"]),
                                    (tr("Collega"), a["node_connect"])]
            if on_seg:
                return tr("Tratto"), [(tr("Inserisci nodo"), a["node_insert"]), (tr("Nodo a metà"), a["node_mid"]),
                                      (tr("Raddrizza"), a["node_straight"]), (tr("Togli il tratto"), a["node_cut_seg"])]
        if view_pt is not None:
            hit = cv.hit_shape(cv.to_bed(view_pt))
            if hit is not None and hit not in ed.selection:
                ed.select([hit])
        self._radial_center = bool(ed.selection)  # 0.23.13: al centro, il livello (colore) della selezione
        if ed.selection:
            n = len(ed.selection)
            title = tr("{0} oggetti", n) if n > 1 else tr("Selezione")
            items = [(tr("Duplica"), a["duplicate"]),
                     (tr("Raggruppa"), a["group"]) if n > 1 else (tr("Separa"), a["ungroup"]),
                     (tr("Offset"), a["offset"]), (tr("Serie"), a["grid_array"]), (tr("In tracciato"), a["to_path"]),
                     (tr("Rifletti"), a["flip_h"]), (tr("Elimina"), a["delete"]), (tr("Inquadra"), a["fit_sel"])]
            # 0.20.3: foto e forma chiusa → «Ritaglia»; foto ritagliata → «Foto intera» (al posto di In tracciato)
            clip_ok, unclip_ok = win._clip_states(ed.selection)
            if clip_ok or unclip_ok:
                items[4] = (tr("Foto intera"), a["photo_unclip"]) if unclip_ok else (tr("Ritaglia"), a["photo_clip"])
        else:
            title = tr("Piano")
            items = [(tr("Incolla"), a["paste"]), (tr("Tutto"), a["select_all"]), (tr("Forme"), win.tool_actions["special"]),
                     (tr("Testo"), win.tool_actions["text"]), (tr("Importa"), a["import"]), (tr("Annulla {0}", "").strip(), a["undo"]),
                     (tr("Ottimizza"), a["nest"]), (tr("Adatta"), a["fit"])]
        return title, items

    def open_radial(self, view_pt, global_pt):
        self._radial_center = False
        title, items = self.radial_items(view_pt)
        center = None
        if self._radial_center:
            from ..core.document import default_layer
            from .canvas import TOOL_LAYER_COLOR

            ed = self.win.editor
            mine = sorted({leaf.layer for s in ed.selection for leaf, _ in s.leaves()})
            cols = [TOOL_LAYER_COLOR if i == TOOL_LAYER else (ed.doc.layers.get(i) or default_layer(i, user=True)).color
                    for i in mine]
            center = (tr("Livello"), self.win.acts["change_layer"], layer_swatch(cols, 18))
        m = RadialMenu(self.win, title, items, center)
        m.popup_at(global_pt)
        self.radial = m
        return m

    # ---------------------------------------------------------- comandi
    def open_palette(self):
        self.palette.open()

    def toggle_officina(self):
        if self.officina.window_mode:
            self.officina.show()
            self.officina.raise_()
            self.officina.activateWindow()
            return
        if self.officina.isVisible():
            self.officina.hide_drawer()
        else:
            self.officina.show_tab(self.officina_current())

    def officina_current(self):
        for k, i in self.officina.index.items():
            if i == self.officina.tabs.currentIndex():
                return k
        return "laser"

    def officina_show(self, key):
        self.officina.show_tab(key)

    def _show_panel(self, dock):
        for key, d in self.win.docks.items():
            if d is dock:
                if key == "props":
                    self.relayout()
                else:
                    self.officina_show(key)
                return

    def reset_layout(self):
        self.win.canvas._user_zoomed = False
        if self.officina.isVisible() and not self.officina.window_mode:
            self.officina.hide_drawer()
        self.relayout()

    # ---------------------------------------------------------- secondo monitor
    def check_screens(self):
        win = self.win
        if not second_screen_on(win.qs):
            if self.officina.window_mode:
                self.officina.to_drawer()
            return
        mine = win.screen() or QGuiApplication.primaryScreen()
        others = [s for s in QGuiApplication.screens() if mine is None or s.name() != mine.name()]
        if others and not self.officina.window_mode:
            self.officina_screen = others[0]
            self.officina.to_window(others[0])
            self.relayout()
        elif not others and self.officina.window_mode:
            self.officina.to_drawer()

    def shutdown(self):
        """Alla chiusura del programma: l'Officina sul secondo monitor si chiude con la finestra principale."""
        self._closing = True
        guard_ok()  # 0.22.2: chiusura normale, il Banco ha funzionato
        try:
            self.win.canvas.removeEventFilter(self)
            self.win.canvas.viewport().removeEventFilter(self)
        except RuntimeError:
            pass
        if self.officina.window_mode:
            self.officina.window_mode = False
            self.officina.hide()
        self.palette.hide()

    # ---------------------------------------------------------- cabina
    def _job_progress(self, done, total):
        if self.win.ctl.job_active and not self.cockpit_on:
            self.cockpit_on = True
            self.ctx.hide()
            self.cockpit.enter()
            self.relayout()
        if self.cockpit_on:
            self.cockpit.progress(done, total)

    def _job_finished(self, ok, msg):
        if self.cockpit_on:
            self.cockpit_on = False
            self.cockpit.leave()
            self.relayout()
