# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Libreria materiali e test materiale.

La libreria parte dalla tabella ufficiale Longer per il B1 40W; le voci proprie
(salvate dai livelli o dal risultato di un test) hanno la precedenza e si possono
modificare o eliminare. Il test incide una griglia potenza × velocità e alla fine
si sceglie il quadrato migliore: diventa una voce della libreria in un clic.
"""
import json
from dataclasses import asdict, fields, replace

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..core import material_test as mtest, materials as mats
from ..core.materials import shown
from ..theme import C
from . import style
from .widgets import section
from freelasercut.i18n import tr  # noqa: E402
from freelasercut import fontscale  # noqa: E402
from .. import units


def _dspin(lo, hi, val, dec=1, step=1.0, suffix=""):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    w.setSingleStep(step)
    w.setValue(val)
    w.setSuffix(suffix)
    return w


def _ispin(lo, hi, val, suffix=""):
    w = QSpinBox()
    w.setRange(lo, hi)
    w.setValue(val)
    w.setSuffix(suffix)
    return w


# ===================================================================== libreria
class MaterialLibraryDialog(QDialog):
    """Sfoglia, cerca, applica e salva i materiali. `layer` è il CutSettings corrente (o None)."""

    apply_requested = Signal(object)  # Material
    test_requested = Signal(object)  # Material

    def __init__(self, layer=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Libreria materiali"))
        self.resize(860, 560)
        self.layer = layer
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Cerca: tiglio, acrilico 3, pelle…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.op = QComboBox()
        for k, lab in (("", tr("Tutte le operazioni")), ("incisione", tr("Incisione")), ("taglio", tr("Taglio"))):
            self.op.addItem(lab, k)
        self.op.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.search, 1)
        top.addWidget(self.op)
        v.addLayout(top)
        # 0.19.2: la tabella è del Longer B1 40W. Con un altro laser i valori si adattano alla sua potenza (stima)
        self.watts_row = QWidget()
        wr = QHBoxLayout(self.watts_row)
        wr.setContentsMargins(0, 0, 0, 0)
        wr.addWidget(QLabel(tr("Potenza ottica del tuo laser")))
        self.e_watts = _dspin(0, 200, 0, 1, 1, " W")
        self.e_watts.setSpecialValueText(tr("non indicata"))
        self.e_watts.setToolTip(tr("La potenza ottica scritta dal produttore (per esempio 10 W). Serve ad adattare i "
                                   "valori della tabella, che sono per un laser da 40 W. Si ricorda per questa macchina."))
        wr.addWidget(self.e_watts)
        self.watts_note = QLabel("")
        self.watts_note.setObjectName("muted")
        self.watts_note.setWordWrap(True)
        wr.addWidget(self.watts_note, 1)
        v.addWidget(self.watts_row)
        win = self.parent()
        reference = not hasattr(win, "material_watts") or win.material_reference()
        self.watts_row.setVisible(not reference)
        if not reference:
            self.e_watts.setValue(win.material_watts() or 0)
        self.e_watts.valueChanged.connect(self._watts_changed)
        split = QSplitter()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Materiale"), tr("Potenza"), tr("Velocità"), "×"])
        hh = self.tree.header()
        hh.setStretchLastSection(False)
        hh.setSectionResizeMode(0, hh.ResizeMode.Stretch)
        for i in (1, 2, 3):
            hh.setSectionResizeMode(i, hh.ResizeMode.ResizeToContents)
        self.tree.currentItemChanged.connect(lambda *_: self._show())
        self.tree.itemDoubleClicked.connect(lambda it, c: self._apply())
        split.addWidget(self.tree)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(12, 0, 0, 0)
        self.title = QLabel("")
        self.title.setStyleSheet(fontscale.css("font-size: 13pt; font-weight: 600;"))
        self.title.setWordWrap(True)
        rv.addWidget(self.title)
        self.src = QLabel("")
        self.src.setObjectName("muted")
        rv.addWidget(self.src)
        f = QFormLayout()
        self.e_name = QLineEdit()
        self.e_op = QComboBox()
        for k, lab in (("incisione", tr("Incisione")), ("taglio", tr("Taglio"))):
            self.e_op.addItem(lab, k)  # 0.23.5: si vede tradotta, il dato resta «incisione»/«taglio»
        self.e_th = _dspin(0, 100, 0, 2, 0.5, " mm")
        self.e_th.setSpecialValueText("superficie")
        self.e_mode = QComboBox()
        for k, lab in (("fill", tr("Riempimento")), ("line", tr("Linea")), ("image", tr("Immagine"))):
            self.e_mode.addItem(lab, k)
        self.e_power = _dspin(0, 100, 30, 1, 1, " %")
        self.e_speed = units.SpeedSpin(1, 36000, 1000, 100)
        self.e_passes = _ispin(1, 100, 1)
        self.e_interval = _dspin(0.01, 2, 0.1, 3, 0.01, " mm")
        self.e_defocus = _dspin(0, 30, 0, 1, 0.5, " mm")
        self.e_defocus.setToolTip(tr("Quanto abbassare il fuoco sotto la superficie (lo si fa a mano: la lente è fissa)"))
        self.e_note = QLineEdit()
        for lab, w in ((tr("Nome"), self.e_name), (tr("Operazione"), self.e_op), (tr("Spessore"), self.e_th), (tr("Modalità"), self.e_mode),
                       (tr("Potenza"), self.e_power), (tr("Velocità"), self.e_speed), (tr("Passate"), self.e_passes),
                       (tr("Interlinea"), self.e_interval), (tr("Sfocatura"), self.e_defocus), (tr("Note"), self.e_note)):
            f.addRow(lab, w)
        rv.addLayout(f)
        self.hint = QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color: {C['muted']};")
        rv.addWidget(self.hint)
        rv.addStretch(1)
        b1 = QHBoxLayout()
        self.b_apply = QPushButton(style.icon("check"), tr("Applica al livello"))
        self.b_apply.setObjectName("primary")
        self.b_apply.clicked.connect(self._apply)
        self.b_test = QPushButton(style.icon("grid"), tr("Test intorno a questi valori…"))
        self.b_test.clicked.connect(self._test)
        b1.addWidget(self.b_apply)
        b1.addWidget(self.b_test)
        rv.addLayout(b1)
        b2 = QHBoxLayout()
        self.b_save = QPushButton(style.icon("save"), tr("Salva come voce mia"))
        self.b_save.setToolTip(tr("Salva i valori a destra nella tua libreria (sostituisce la voce con lo stesso nome, "
                               "operazione, spessore e modalità; con una modalità diversa se ne aggiunge una nuova)"))
        self.b_save.clicked.connect(self._save)
        self.b_from_layer = QPushButton(style.icon("layers"), tr("Dal livello"))
        self.b_from_layer.setToolTip(tr("Riempie i campi con le impostazioni del livello corrente"))
        self.b_from_layer.clicked.connect(self._from_layer)
        self.b_from_layer.setEnabled(layer is not None)
        self.b_del = QPushButton(style.icon("delete"), tr("Elimina"))
        self.b_del.clicked.connect(self._delete)
        b2.addWidget(self.b_save)
        b2.addWidget(self.b_from_layer)
        b2.addWidget(self.b_del)
        rv.addLayout(b2)
        split.addWidget(right)
        split.setSizes([480, 380])
        v.addWidget(split, 1)
        bottom = QHBoxLayout()
        lab = QLabel(tr("Valori Longer per il B1 40W: sono un punto di partenza. Lotti e legni diversi cambiano: "
                     "un test materiale su uno scarto ti dà i valori giusti per il tuo pezzo."))
        lab.setWordWrap(True)
        lab.setObjectName("muted")
        self.source_note = lab
        bottom.addWidget(lab, 1)
        # 0.23.18: la propria libreria in un file (cambio di PC, copia di sicurezza, scambio fra laboratori)
        self.b_lib_export = QPushButton(tr("Esporta la libreria…"))
        self.b_lib_export.setToolTip(tr("Salva in un file le tue voci (non le tabelle dei produttori), per ritrovarle "
                                        "dopo un cambio di computer o darle a qualcuno"))
        self.b_lib_export.clicked.connect(lambda: self._lib_done(export_library(self)))
        self.b_lib_import = QPushButton(tr("Importa una libreria…"))
        self.b_lib_import.setToolTip(tr("Aggiunge le voci di un file di libreria alle tue, oppure le sostituisce. Prima "
                                        "di scrivere FreeLaserCut fa da solo una copia della libreria di adesso"))
        self.b_lib_import.clicked.connect(lambda: self._lib_done(import_library(self)))
        self.lib_note = QLabel("")
        self.lib_note.setObjectName("muted")
        self.lib_note.setWordWrap(True)
        self.lib_note.setVisible(False)
        v.addWidget(self.lib_note)
        bottom.addWidget(self.b_lib_export)
        bottom.addWidget(self.b_lib_import)
        close = QPushButton(tr("Chiudi"))
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        v.addLayout(bottom)
        if layer is None:
            self.b_apply.setEnabled(False)
            self.b_apply.setToolTip(tr("Seleziona prima un livello nel pannello Livelli"))
        else:
            self.b_apply.setText(tr("Applica a «{0}»", layer.label()))
        self.refresh()

    # ---------------------------------------------------------------- potenza del laser (0.19.2)
    def ratio(self):
        """Rapporto fra la potenza del laser attivo e quella del B1 40W della tabella (None = valori della tabella)."""
        win = self.parent()
        return win.material_ratio() if hasattr(win, "material_ratio") else None

    def reference(self):
        """0.23.12: la macchina attiva è il B1 40W della tabella di base? (per le voci di altre tabelle: betulla)"""
        win = self.parent()
        return bool(hasattr(win, "material_reference") and win.material_reference())

    def model(self):
        """0.19.5: modello della macchina attiva, per la tabella ufficiale del produttore (oggi la Sculpfun E1)."""
        prof = getattr(self.parent(), "profile", None)
        return getattr(prof, "model", None)

    def official(self):
        return bool(mats.official(self.model()))

    def _watts_changed(self, value):
        win = self.parent()
        if hasattr(win, "set_material_watts"):
            win.set_material_watts(value)
        self.refresh()

    def _watts_text(self):
        if not self.watts_row.isVisibleTo(self):
            return
        w = self.e_watts.value()
        if self.official():
            self.watts_note.setText(tr("Valori dalla tabella ufficiale Sculpfun per la {0} (le voci ★ sono tue e restano "
                                       "come sono). Sono di partenza, non provati con FreeLaserCut: fai un test materiale "
                                       "prima del pezzo buono.", self.model()))
        elif self.ratio():
            self.watts_note.setText(tr("Valori stimati per {0:g} W dalla tabella del Longer B1 40W (le voci ★ sono tue e "
                                       "restano come sono). È una stima: fai un test materiale prima del pezzo buono.", w))
        else:
            self.watts_note.setText(tr("La tabella è per il Longer B1 40W: scrivi la potenza del tuo laser e i valori "
                                       "vengono adattati."))

    # ---------------------------------------------------------------- elenco
    def refresh(self):
        self._watts_text()
        q = self.search.text().strip().lower().split()
        op = self.op.currentData()
        cur = self._current()
        self.tree.clear()
        user_keys = {m.key() for m in mats.load_user()}
        groups = {}
        mono = style.mono_font(9)
        voci = mats.library(self.ratio(), self.model(), self.reference())
        # 0.23.18: due voci con lo stesso materiale, operazione e spessore e modalità diversa (es. incisione a linea e a
        # riempimento) si distinguono scrivendo la modalità
        conta = {}
        for m in voci:
            k = (m.name.lower(), m.label())
            conta[k] = conta.get(k, 0) + 1
        for m in voci:
            hay = f"{m.name} {m.shown_name()} {m.operation} {m.label()} {m.thickness:g} {m.note} {m.shown_note()}"
            hay = hay.lower()
            if op and m.operation != op or any(t not in hay for t in q):
                continue
            g = groups.get(m.name)
            if g is None:
                g = groups[m.name] = QTreeWidgetItem([m.shown_name()])
                g.setFlags(g.flags() & ~Qt.ItemIsSelectable)
                f = g.font(0)
                f.setWeight(f.Weight.DemiBold)
                g.setFont(0, f)
                self.tree.addTopLevelItem(g)
            riga = m.label() + (f" · {m.mode_label()}" if conta[(m.name.lower(), m.label())] > 1 else "")
            it = QTreeWidgetItem([("★ " if m.key() in user_keys else "") + riga, f"{m.power:g}%", f"{m.speed:g}",
                                  f"{m.passes}"])
            for c in (1, 2, 3):
                it.setFont(c, mono)
            it.setData(0, Qt.UserRole, m)
            it.setToolTip(0, m.shown_note() or m.summary())
            g.addChild(it)
            if cur is not None and m.key() == cur.key():
                self.tree.setCurrentItem(it)
        self.tree.expandAll() if q or len(groups) < 8 else None
        if self.tree.currentItem() is None and self.tree.topLevelItemCount():
            g = self.tree.topLevelItem(0)
            g.setExpanded(True)
            if g.childCount():
                self.tree.setCurrentItem(g.child(0))
        self._show()

    def _current(self):
        it = self.tree.currentItem() if hasattr(self, "tree") else None
        return it.data(0, Qt.UserRole) if it is not None else None

    def _show(self):
        m = self._current()
        on = m is not None
        for w in (self.b_apply, self.b_test, self.b_save, self.b_del):
            w.setEnabled(on and (w is not self.b_apply or self.layer is not None))
        if not on:
            self.title.setText("")
            return
        user = m.key() in {u.key() for u in mats.load_user()}
        self.b_del.setEnabled(user)
        self.title.setText(f"{m.shown_name()} — {m.label()} · {m.mode_label()}")
        # 0.23.12: le voci di un'altra tabella (betulla, AlgoLaser) sul B1 sono adattate ai suoi watt: è una stima
        other_on_b1 = not self.ratio() and self.reference() and m.source == mats._AL
        self.src.setText(tr("Voce tua") if user else
                         tr("Stima per {0:g} W dalla tabella {1}", mats.REFERENCE_WATTS, m.source) if other_on_b1 else
                         tr("Stima per {0:g} W dalla tabella {1}", self.e_watts.value(), m.source)
                         if self.ratio() and not self.official() else
                         mats.shown(m.source) if m.source.startswith("Tabella ") else tr("Tabella {0}", m.source))
        self.e_name.setText(m.shown_name())
        self.e_op.setCurrentIndex(max(0, self.e_op.findData(m.operation)))
        self.e_th.setValue(m.thickness)
        self.e_mode.setCurrentIndex(max(0, self.e_mode.findData(m.mode)))
        self.e_power.setValue(m.power)
        self.e_speed.setValue(m.speed)
        self.e_passes.setValue(m.passes)
        self.e_interval.setValue(m.interval)
        self.e_defocus.setValue(m.defocus)
        self.e_note.setText(m.shown_note())
        hints = []
        if m.defocus:
            hints.append(tr("Sfocatura {0:g} mm: abbassa il fuoco di {1:g} mm sotto la superficie (il raggio resta stretto anche a metà spessore).", m.defocus, m.defocus))
        if m.passes > 3:
            hints.append(tr("Tante passate: controlla che il materiale non si incendi e che l'aria sia accesa."))
        if m.operation == "taglio":
            hints.append(tr("Per i tagli FreeLaserCut accende sempre l'aria. Usa \"Tagli per ultimi\" se c'è anche un'incisione."))
        self.hint.setText("\n".join(hints))

    def edited(self):
        m = self._current() or mats.Material(tr("Nuovo materiale"), "incisione")
        name, note = self.e_name.text().strip(), self.e_note.text().strip()
        # 0.23.5: il nome e la nota si vedono tradotti; se non li hai cambiati resta il dato originale (stessa chiave)
        name = m.name if name == m.shown_name() else name
        note = m.note if note == (m.shown_note() or "") else note
        return replace(m, name=name or m.name, operation=self.e_op.currentData(),
                       thickness=self.e_th.value(), mode=self.e_mode.currentData(), power=self.e_power.value(),
                       speed=self.e_speed.value(), passes=self.e_passes.value(), interval=self.e_interval.value(),
                       defocus=self.e_defocus.value(), note=note, source="Personale")

    # ---------------------------------------------------------------- azioni
    def _apply(self):
        if self.layer is None or self._current() is None:
            return
        self.apply_requested.emit(self.edited())
        self.accept()

    def _test(self):
        if self._current() is not None:
            self.test_requested.emit(self.edited())
            self.accept()

    def _save(self):
        m = self.edited()
        user = [u for u in mats.load_user() if u.key() != m.key()]
        user.insert(0, m)
        mats.save_user(user)
        self.search.clear()
        self.refresh()
        self._select(m)

    def _select(self, m):
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                if g.child(j).data(0, Qt.UserRole).key() == m.key():
                    g.setExpanded(True)
                    self.tree.setCurrentItem(g.child(j))
                    return

    def _from_layer(self):
        cs = self.layer
        if cs is None:
            return
        self.e_mode.setCurrentIndex(max(0, self.e_mode.findData(cs.mode if cs.mode != "offset_fill" else "fill")))
        op = "taglio" if cs.mode == "line" and cs.power_max >= 80 else "incisione"
        self.e_op.setCurrentIndex(self.e_op.findData(op))
        self.e_power.setValue(cs.power_max)
        self.e_speed.setValue(cs.speed)
        self.e_passes.setValue(cs.passes)
        self.e_interval.setValue(cs.interval)
        if cs.name:
            self.e_name.setText(cs.name.split(" · ")[0])

    def _delete(self):
        m = self._current()
        if m is None:
            return
        user = [u for u in mats.load_user() if u.key() != m.key()]
        mats.save_user(user)
        self.refresh()

    def _lib_done(self, msg):
        if msg:
            self.lib_note.setText(msg)
            self.lib_note.setVisible(True)
        self.refresh()


# ===================================================================== 0.23.18: esporta / importa la libreria
def _ask(parent, title, text, buttons, default=0):
    """Domanda con pulsanti scritti -> indice del pulsante scelto (None = annullato). Senza finestre (prove): default."""
    import os

    if os.environ.get("FLC_NO_DIALOGS"):
        return default
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    made = [box.addButton(b, QMessageBox.AcceptRole) for b in buttons]
    cancel = box.addButton(tr("Annulla"), QMessageBox.RejectRole)
    box.setDefaultButton(made[default])
    box.exec()
    got = box.clickedButton()
    return None if got is cancel or got not in made else made.index(got)


def export_library(parent, path=None, with_curves=None):
    """Le voci dell'utente in un file -> testo dell'esito ("" se annullato). with_curves: anche i materiali imparati
    (None = lo si chiede, se ce ne sono)."""
    import os

    from ..core import burn_curve
    from PySide6.QtWidgets import QFileDialog

    items = mats.load_user()
    curves = [c for c in burn_curve.load_all() if c.ok]
    if not items and not curves:
        return tr("Non c'è niente da esportare: la tua libreria è vuota.")
    if with_curves is None:
        with_curves = bool(curves) and _ask(parent, tr("Esporta la libreria"), tr(
            "Metto nel file anche i tuoi {0} materiali imparati (le curve delle foto)?", len(curves)),
            [tr("Sì, anche quelli"), tr("Solo le voci")]) == 0
    if path is None:
        if os.environ.get("FLC_NO_DIALOGS"):
            return ""
        path, _ = QFileDialog.getSaveFileName(parent, tr("Esporta la libreria"), tr("materiali") + mats.LIB_EXT,
                                              tr("Libreria di materiali di FreeLaserCut (*{0})", mats.LIB_EXT))
    if not path:
        return ""
    if not path.lower().endswith(mats.LIB_EXT):
        path += mats.LIB_EXT
    try:
        from .. import safe_write

        safe_write.write_text(path, mats.export_library_text(items, curves if with_curves else None))
    except OSError as exc:
        return tr("Non riesco a salvare il file: {0}", exc)
    if with_curves and curves:
        return tr("Esportate {0} voci e {1} materiali imparati.", len(items), len(curves))
    return tr("Esportate {0} voci.", len(items))


def import_library(parent, path=None, mode=None, keep=None):
    """Le voci di un file di libreria -> testo dell'esito ("" se annullato). mode "add" | "replace" e keep "mine" |
    "theirs" (None = lo si chiede). Prima di scrivere: copia della libreria di adesso. Niente va alla macchina."""
    import os
    import uuid

    from ..core import burn_curve
    from PySide6.QtWidgets import QFileDialog

    if path is None:
        if os.environ.get("FLC_NO_DIALOGS"):
            return ""
        path, _ = QFileDialog.getOpenFileName(parent, tr("Importa una libreria"), "", tr(
            "Libreria di materiali di FreeLaserCut (*{0});;Tutti i file (*)", mats.LIB_EXT))
    if not path:
        return ""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            raw = fh.read(mats.MAX_LIB_FILE + 1) if size <= mats.MAX_LIB_FILE else b"x" * (mats.MAX_LIB_FILE + 1)
    except OSError as exc:
        return tr("Non riesco a leggere il file: {0}", exc)
    have = mats.load_user()
    res = mats.read_library(raw, have)
    if res["error"]:
        if not os.environ.get("FLC_NO_DIALOGS"):
            QMessageBox.warning(parent, tr("Importa una libreria"), res["error"])
        return res["error"]
    if not res["entries"] and not res["curves"]:
        msg = tr("Nel file non c'è nessuna voce valida.")
        if res["discarded"]:
            msg += " " + tr("Scartate perché sbagliate: {0}.", "; ".join(f"«{n}» ({w})" for n, w in res["discarded"][:6]))
        return msg
    if mode is None:
        if not have:
            mode = "add"
        else:
            k = _ask(parent, tr("Importa una libreria"), tr(
                "Nel file ci sono {0} voci; tu ne hai già {1}. Che cosa faccio?", len(res["entries"]), len(have)),
                [tr("Aggiungi alle mie voci"), tr("Sostituisci tutta la libreria")])
            if k is None:
                return ""
            mode = ("add", "replace")[k]
    if mode == "add" and res["duplicates"] and keep is None:
        nomi = ", ".join(f"«{shown(k_[0])}»" for k_ in res["duplicates"][:5]) + (" …" if len(res["duplicates"]) > 5 else "")
        k = _ask(parent, tr("Importa una libreria"), tr(
            "{0} voci del file ci sono già anche fra le tue (stesso materiale, operazione, spessore e modalità): {1}. Quali tengo?",
            len(res["duplicates"]), nomi), [tr("Tengo le mie"), tr("Uso quelle del file")])
        if k is None:
            return ""
        keep = ("mine", "theirs")[k]
    new = mats.merge_library(have, res["entries"], mode, keep or "mine")
    try:
        copia = mats.backup_user()
        mats.save_user(new)
        n_curve = 0
        if res["curves"]:
            uids = {c.uid for c in burn_curve.load_all()}
            for c in res["curves"]:
                if c.uid in uids:
                    c.uid = uuid.uuid4().hex[:12]
                burn_curve.put(c)
                uids.add(c.uid)
                n_curve += 1
    except OSError as exc:
        return tr("Non riesco a scrivere la libreria: {0}. La libreria di prima è rimasta com'era.", exc)
    if parent is not None:
        parent._lib_backup = copia  # per «Rimetti la libreria di prima» (assistenza e prove)
    nuove = len([m for m in res["entries"] if m.key() not in {h.key() for h in have}])
    msg = [tr("Libreria sostituita: {0} voci.", len(new)) if mode == "replace" else
           tr("Aggiunte {0} voci: ora ne hai {1}.", nuove, len(new))]
    if mode == "add" and keep == "theirs" and res["duplicates"]:
        msg.append(tr("Sostituite con quelle del file: {0}.", len(res["duplicates"])))
    if n_curve:
        msg.append(tr("Materiali imparati aggiunti: {0}.", n_curve))
    if res["discarded"]:
        msg.append(tr("Scartate perché sbagliate: {0}.", "; ".join(f"«{n}» ({w})" for n, w in res["discarded"][:6])))
    if res["over"]:
        msg.append(tr("{0} voci non entrano: al massimo {1}.", res["over"], mats.MAX_USER))
    if copia:
        msg.append(tr("La libreria di prima è salvata in «{0}».", os.path.basename(copia)))
    return " ".join(msg)


# ===================================================================== test materiale
def _qimage_of(pil):
    """PIL -> QImage in grigi (per le miniature)."""
    from PySide6.QtGui import QImage

    g = pil.convert("L")
    data = g.tobytes()
    img = QImage(data, g.width, g.height, g.width, QImage.Format_Grayscale8)
    return img.copy()


class _ZonePicker(QWidget):
    """0.22.5: miniatura della foto con la zona del test. Clic o trascinamento: sposta la zona."""

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(200, 130)
        self.setCursor(Qt.CrossCursor)
        self.thumb = None  # QImage
        self.size_frac = 0.35  # lato della zona / lato corto della foto
        self.zone = (0.0, 0.0, 1.0, 1.0)  # frazioni, origine in alto a sinistra

    def set_image(self, qimg):
        self.thumb = qimg
        self.update()

    def _place(self):
        if self.thumb is None or self.thumb.isNull():
            return QRectF()
        W, H = self.thumb.width(), self.thumb.height()
        k = min((self.width() - 8) / W, (self.height() - 8) / H)
        return QRectF((self.width() - W * k) / 2, (self.height() - H * k) / 2, W * k, H * k)

    def zone_at(self, fx, fy):
        """Zona quadrata (sulla foto) centrata in (fx, fy), dentro la foto."""
        if self.thumb is None or self.thumb.isNull():
            return
        W, H = self.thumb.width(), self.thumb.height()
        side = min(W, H) * self.size_frac
        zw, zh = side / W, side / H
        x0 = min(max(fx - zw / 2, 0.0), 1.0 - zw)
        y0 = min(max(fy - zh / 2, 0.0), 1.0 - zh)
        self.zone = (x0, y0, x0 + zw, y0 + zh)
        self.update()
        self.changed.emit()

    def _pick(self, pos):
        r = self._place()
        if r.isEmpty():
            return
        self.zone_at((pos.x() - r.left()) / r.width(), (pos.y() - r.top()) / r.height())

    def mousePressEvent(self, e):
        self._pick(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._pick(e.position())

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(C["bg"]))
        r = self._place()
        if r.isEmpty():
            p.end()
            return
        p.drawImage(r, self.thumb)
        x0, y0, x1, y1 = self.zone
        z = QRectF(r.left() + x0 * r.width(), r.top() + y0 * r.height(), (x1 - x0) * r.width(), (y1 - y0) * r.height())
        p.fillRect(QRectF(r.left(), r.top(), r.width(), z.top() - r.top()), QColor(0, 0, 0, 110))
        p.fillRect(QRectF(r.left(), z.bottom(), r.width(), r.bottom() - z.bottom()), QColor(0, 0, 0, 110))
        p.fillRect(QRectF(r.left(), z.top(), z.left() - r.left(), z.height()), QColor(0, 0, 0, 110))
        p.fillRect(QRectF(z.right(), z.top(), r.right() - z.right(), z.height()), QColor(0, 0, 0, 110))
        p.setPen(QPen(QColor(C["accent_hi"]), 2))
        p.drawRect(z)
        p.end()


class _GridPreview(QWidget):
    """Schema della griglia: celle sfumate per energia, ordine di incisione numerato."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 260)
        self.spec = mtest.TestSpec()
        self.pick = None  # (riga, colonna) scelta come migliore
        self.thumb = None  # 0.22.5: miniatura del pezzo di foto (QImage) o
        self.outline = None  # …della forma (QPainterPath, Y in giù), disegnata in ogni quadrato

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(C["bg"]))
        s = self.spec
        rows, cols = max(1, s.rows), max(1, s.cols)
        lab = 42
        W, H = self.width() - lab - 12, self.height() - 34 - 12
        cell = min(W / cols, H / rows)
        gap = cell * 0.18
        x0, y0 = lab, 12
        rws = mtest.grid_rows(s)
        speeds = mtest._steps(s.s_min, s.s_max, cols)
        en_of = {(r, c): mtest.weight(s, *rws[r], speeds[c]) for r in range(rows) for c in range(cols)}
        emax = max(en_of.values())
        order = sorted((en, r, c) for (r, c), en in en_of.items())
        num = {(r, c): i + 1 for i, (_, r, c) in enumerate(order)}
        p.setFont(style.mono_font(7.5))
        for r in range(rows):
            for c in range(cols):
                en = en_of[(r, c)] / max(emax, 1e-9)
                d = 1 - pow(2.718, -3.2 * en)
                col = QColor.fromRgbF(0.86 - 0.62 * d, 0.70 - 0.55 * d, 0.50 - 0.42 * d)
                rect = QRectF(x0 + c * cell + gap / 2, y0 + (rows - 1 - r) * cell + gap / 2, cell - gap, cell - gap)
                p.setPen(Qt.NoPen)
                if self.thumb is not None or self.outline is not None:
                    self._draw_content(p, rect, d)
                else:
                    p.setBrush(col)
                    p.drawRoundedRect(rect, 3, 3)
                if self.pick == (r, c):
                    p.setPen(QPen(QColor(C["accent_hi"]), 2.5))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), 5, 5)
                if cell > 26:
                    p.setPen(QColor(255, 255, 255, 150) if d > 0.45 else QColor(0, 0, 0, 120))
                    p.drawText(rect, Qt.AlignCenter, str(num[(r, c)]))
        p.setPen(QColor(C["muted"]))
        for r in range(rows):
            p.drawText(QRectF(0, y0 + (rows - 1 - r) * cell, lab - 6, cell), Qt.AlignRight | Qt.AlignVCenter,
                       mtest.row_label(s, *rws[r]))
        for c in range(cols):
            p.drawText(QRectF(x0 + c * cell - 6, y0 + rows * cell + 2, cell + 12, 16), Qt.AlignCenter,
                       mtest.speed_label(speeds[c]))
        p.drawText(QRectF(x0, y0 + rows * cell + 16, cols * cell, 16), Qt.AlignRight, units.speed_unit())
        p.end()

    def _draw_content(self, p, rect, d):
        """Il contenuto del quadrato, più scuro dove l'energia è più alta (come verrà più o meno sul materiale)."""
        p.save()
        p.setBrush(QColor(236, 214, 178))
        p.drawRoundedRect(rect, 3, 3)
        if self.thumb is not None and not self.thumb.isNull():
            W, H = self.thumb.width(), self.thumb.height()
            k = min(rect.width() / W, rect.height() / H)
            t = QRectF(rect.center().x() - W * k / 2, rect.center().y() - H * k / 2, W * k, H * k)
            p.setOpacity(0.25 + 0.75 * d)
            p.setCompositionMode(QPainter.CompositionMode_Multiply)
            p.drawImage(t, self.thumb)
        elif self.outline is not None:
            b = self.outline.boundingRect()
            k = min(rect.width() / max(b.width(), 1e-9), rect.height() / max(b.height(), 1e-9)) * 0.96
            from PySide6.QtGui import QTransform

            tf = QTransform().translate(rect.center().x(), rect.center().y()).scale(k, k).translate(
                -b.center().x(), -b.center().y())
            col = QColor.fromRgbF(0.86 - 0.62 * d, 0.70 - 0.55 * d, 0.50 - 0.42 * d)
            if self.spec.mode == "line":
                p.setPen(QPen(col.darker(130), 1.5))
                p.setBrush(Qt.NoBrush)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(col.darker(115))
            p.drawPath(tf.map(self.outline))
        p.restore()


class MaterialTestDialog(QDialog):
    """Imposta la griglia. Il dialogo resta aperto: Anteprima / Contorno / Avvia passano dalla finestra principale."""

    action = Signal(str, object)  # ("preview"|"frame"|"start"|"save", GcodeJob)

    def __init__(self, profile, head_bed=None, seed=None, parent=None, selection=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Test materiale"))
        self.profile = profile
        self.head_bed = head_bed
        self.job = None
        # 0.22.5: selection() -> (forme selezionate, documento): da lì la forma o la foto da mettere nei quadrati
        self.selection = selection
        self._src = None  # ("shape", [Poly]) oppure ("image", leaf, tf, PIL, impostazioni del livello)
        h = QHBoxLayout(self)
        left = QVBoxLayout()
        h.addLayout(left, 0)
        f = QFormLayout()
        self.title = QLineEdit()
        self.title.setPlaceholderText(tr("Es. Tiglio 3 mm"))
        # 0.23.13 (MicheleM): una riga libera sotto il titolo, incisa con le scritte
        self.notes = QLineEdit()
        self.notes.setPlaceholderText(tr("Es. 7/12, aria accesa, fuoco a 50 mm"))
        self.notes.setToolTip(tr("Una riga incisa sotto il titolo: materiale, data, impostazioni particolari"))
        self.mode = QComboBox()
        self.mode.addItem(tr("Riempimento (incisione)"), "fill")
        self.mode.addItem(tr("Linea (taglio / contorno)"), "line")
        # 0.22.5 (Stefano Modena): nei quadrati la forma scelta o un pezzo di foto, invece del quadrato pieno
        self.content = QComboBox()
        self.content.addItem(tr("Quadrati pieni"), "square")
        self.content.addItem(tr("Forma selezionata sul piano"), "shape")
        self.content.addItem(tr("Pezzo della foto selezionata"), "image")
        self.content.setToolTip(tr("Seleziona sul piano una forma o una foto, poi scegli qui: ogni quadrato del test "
                                   "la incide rimpicciolita, con la sua potenza e la sua velocità"))
        self.b_take = QPushButton(tr("Prendi dalla selezione"))
        self.b_take.setToolTip(tr("Usa la forma o la foto selezionata adesso sul piano"))
        self.b_take.clicked.connect(self.take_selection)
        self.zone = _ZonePicker()
        self.zone.setToolTip(tr("Clicca o trascina sulla foto per scegliere il pezzo da incidere nei quadrati"))
        self.zone_size = _ispin(10, 100, 35, " %")
        self.zone_size.setToolTip(tr("Grandezza del pezzo di foto, rispetto al lato corto della foto"))
        self.b_auto = QPushButton(tr("Zona con più grigi"))
        self.b_auto.setToolTip(tr("Trova da solo il pezzo della foto con più toni di grigio diversi: lì si vede "
                                  "meglio quale potenza e quale velocità rendono"))
        self.b_auto.clicked.connect(self.auto_zone)
        self.zone_note = QLabel(tr("Risoluzione, retino e regolazioni della foto vengono dal suo livello: il test "
                                   "cambia solo potenza e velocità."))
        self.zone_note.setWordWrap(True)
        self.p_min, self.p_max = _dspin(0.5, 100, 10, 1, 5, " %"), _dspin(0.5, 100, 100, 1, 5, " %")
        self.rows = _ispin(1, 10, 5)
        self.s_min, self.s_max = units.SpeedSpin(10, 36000, 1000, 250), units.SpeedSpin(10, 36000, 10000, 250)
        self.cols = _ispin(1, 10, 5)
        self.cell = _dspin(3, 40, 10, 1, 1, " mm")
        self.gap = _dspin(0.5, 20, 3, 1, 0.5, " mm")
        self.interval = _dspin(0.02, 1, 0.1, 3, 0.01, " mm")
        self.passes = _ispin(1, 50, 1)
        # 0.23.19 (Michele D.): le righe possono essere numeri di passate, con una potenza sola
        self.vary = QCheckBox(tr("Prova più passate"))
        self.vary.setToolTip(tr("Ogni riga del test ha un numero di passate diverso, con la stessa potenza: vedi subito "
                                "quante ne servono per tagliare. Con una sola colonna la velocità è una sola"))
        self.n_min, self.n_max = _ispin(1, 50, 1), _ispin(1, 50, 10)
        self.x0 = _dspin(0, 2000, 20, 1, 5, " mm")
        self.y0 = _dspin(0, 2000, 20, 1, 5, " mm")
        self.labels = QCheckBox(tr("Etichette (potenza e velocità)"))
        self.labels.setChecked(True)
        # 0.20.6 (rapporto FLC-20261118-0900-681F): potenza e velocità con cui si incidono le scritte. Prima erano
        # fisse (25 %, 3000 mm/min) e su un diodo debole o un materiale scuro venivano troppo leggere. Si ricordano.
        qs = self._qs_of(parent)
        try:
            lp = float(qs.value("material_test_label_power", 25.0))
            ls = float(qs.value("material_test_label_speed", 3000.0))
        except (TypeError, ValueError):
            lp, ls = 25.0, 3000.0
        self.label_power = _dspin(0.5, 100, min(max(lp, 0.5), 100.0), 1, 5, " %")
        self.label_speed = units.SpeedSpin(10, 36000, min(max(ls, 10.0), 36000.0), 250)
        self.label_power.setToolTip(tr("Potenza delle scritte del test: alzala se vengono troppo leggere"))
        self.label_speed.setToolTip(tr("Velocità delle scritte del test: abbassala se vengono troppo leggere"))
        lr = QHBoxLayout()
        lr.addWidget(self.label_power)
        lr.addWidget(self.label_speed)
        # 0.23.13 (MicheleM): altezza delle scritte (con quadrati piccoli il test si stringe) e cornice regolabile.
        # Prima: scritte sempre alte 2,6 mm, cornice sempre al 100 %, 600 mm/min, una passata. Si ricordano.
        def _f(key, dflt, lo, hi):
            try:
                v = float(qs.value(key, dflt))
            except (TypeError, ValueError):
                return dflt
            return min(max(v, lo), hi) if v == v else dflt

        self.text_size = _dspin(mtest.TEXT_MIN, mtest.TEXT_MAX, _f("material_test_text_size", mtest.TEXT_STD,
                                                                   mtest.TEXT_MIN, mtest.TEXT_MAX), 1, 0.2, " mm")
        self.text_size.setToolTip(tr("Altezza dei numeri: più piccola per i quadrati piccoli. Titolo, note e spazi "
                                     "cambiano in proporzione"))
        self.text_size_row = QLabel(tr("Altezza delle scritte"))
        self.border = QCheckBox(tr("Ritaglia il test con una cornice"))
        self.border_power = _dspin(0.5, 100, _f("material_test_border_power", 100.0, 0.5, 100.0), 1, 5, " %")
        self.border_speed = units.SpeedSpin(10, 36000, _f("material_test_border_speed", 600.0, 10.0, 36000.0), 50)
        self.border_passes = _ispin(1, 50, int(_f("material_test_border_passes", 1, 1, 50)))
        self.border_power.setToolTip(tr("Potenza della cornice"))
        self.border_speed.setToolTip(tr("Velocità della cornice"))
        self.border_passes.setToolTip(tr("Passate della cornice: aumentale per tagliare i materiali spessi"))
        br = QHBoxLayout()
        br.addWidget(self.border_power)
        br.addWidget(self.border_speed)
        br.addWidget(QLabel("×"))
        br.addWidget(self.border_passes)
        self.border_row = QLabel(tr("Cornice"))
        self.markers = QCheckBox(tr("Riferimenti per leggere la foto (4 quadratini agli angoli)"))
        self.markers.setToolTip(tr("Servono per la taratura da foto: FreeLaserCut ritrova la griglia nella foto e "
                                   "misura quanto è scuro ogni quadrato"))
        pr = QHBoxLayout()
        self._pow_only = [self.p_min, QLabel("→"), QLabel("in"), self.rows]  # nascosti con «Prova più passate»
        for x in (self.p_min, self._pow_only[1], self.p_max, self._pow_only[2], self.rows):
            pr.addWidget(x)
        sr = QHBoxLayout()
        sr.addWidget(self.s_min)
        sr.addWidget(QLabel("→"))
        sr.addWidget(self.s_max)
        sr.addWidget(QLabel("in"))
        sr.addWidget(self.cols)
        nr = QHBoxLayout()
        self._n_arrow = QLabel("→")
        for x in (self.passes, self.n_min, self._n_arrow, self.n_max):
            nr.addWidget(x)
        nr.addWidget(self.vary, 1)
        cr = QHBoxLayout()
        cr.addWidget(self.cell)
        cr.addWidget(QLabel("spazio"))
        cr.addWidget(self.gap)
        posr = QHBoxLayout()
        posr.addWidget(QLabel("X"))
        posr.addWidget(self.x0)
        posr.addWidget(QLabel("Y"))
        posr.addWidget(self.y0)
        self.b_head = QPushButton(style.icon("position"), "")
        self.b_head.setToolTip(tr("Metti il test dove si trova ora la testa"))
        self.b_head.setEnabled(head_bed is not None)
        self.b_head.clicked.connect(self._at_head)
        posr.addWidget(self.b_head)
        f.addRow(tr("Titolo"), self.title)
        self.notes_row = QLabel(tr("Note"))
        f.addRow(self.notes_row, self.notes)
        f.addRow(tr("Tipo"), self.mode)
        cr0 = QHBoxLayout()
        cr0.addWidget(self.content, 1)
        cr0.addWidget(self.b_take)
        f.addRow(tr("Nei quadrati"), cr0)
        self.zone_box = QWidget()
        zl = QVBoxLayout(self.zone_box)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.addWidget(self.zone)
        zr = QHBoxLayout()
        zr.addWidget(QLabel(tr("Grandezza")))
        zr.addWidget(self.zone_size)
        zr.addWidget(self.b_auto, 1)
        zl.addLayout(zr)
        zl.addWidget(self.zone_note)
        f.addRow("", self.zone_box)
        f.addRow(tr("Potenza"), pr)
        f.addRow(tr("Velocità"), sr)
        f.addRow(tr("Quadrato"), cr)
        f.addRow(tr("Interlinea"), self.interval)
        f.addRow(tr("Passate"), nr)
        f.addRow(tr("Angolo in basso a sinistra"), posr)
        # 0.23.18 (rapporto 7DE2): chi sceglie «Partenza» nel pannello Laser si aspetta che valga anche qui
        self.pos_note = QLabel(tr("Il test parte da questo angolo del piano: «Partenza» del pannello Laser qui non "
                                  "conta. Il pulsante con il mirino mette la posizione della testa."))
        self.pos_note.setObjectName("muted")
        self.pos_note.setWordWrap(True)
        f.addRow("", self.pos_note)
        f.addRow("", self.labels)
        self.label_row = QLabel(tr("Scritte"))
        f.addRow(self.label_row, lr)
        f.addRow(self.text_size_row, self.text_size)
        f.addRow("", self.border)
        f.addRow(self.border_row, br)
        f.addRow("", self.markers)
        left.addWidget(section(tr("Griglia")))
        left.addLayout(f)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        left.addStretch(1)
        btn = QGridLayout()
        self.b_prev = QPushButton(style.icon("preview"), tr("Anteprima"))
        self.b_frame = QPushButton(style.icon("frame"), tr("Contorno"))
        self.b_save = QPushButton(style.icon("gcode"), tr("Salva G-code"))
        self.b_start = QPushButton(style.icon("play"), tr("Avvia il test"))
        self.b_start.setObjectName("primary")
        for i, (b, k) in enumerate(((self.b_prev, "preview"), (self.b_frame, "frame"), (self.b_save, "save"),
                                    (self.b_start, "start"))):
            b.clicked.connect(lambda _=False, k=k: self._emit(k))
            btn.addWidget(b, i // 2, i % 2)
        left.addLayout(btn)
        right = QVBoxLayout()
        h.addLayout(right, 1)
        right.addWidget(section(tr("Schema · i numeri sono l'ordine di incisione, dal più leggero")))
        self.grid = _GridPreview()
        right.addWidget(self.grid, 1)
        right.addWidget(section(tr("Dopo il test: quale quadrato è venuto meglio?")))
        pick = QHBoxLayout()
        self.pick_r = QComboBox()
        self.pick_c = QComboBox()
        self.pick_r_row = QLabel(tr("Potenza"))
        pick.addWidget(self.pick_r_row)
        pick.addWidget(self.pick_r, 1)
        pick.addWidget(QLabel(tr("Velocità")))
        pick.addWidget(self.pick_c, 1)
        right.addLayout(pick)
        self.pick_r.currentIndexChanged.connect(self._pick_changed)
        self.pick_c.currentIndexChanged.connect(self._pick_changed)
        sv = QHBoxLayout()
        self.th = _dspin(0, 100, 0, 1, 0.5, " mm")
        self.th.setSpecialValueText("superficie")
        sv.addWidget(QLabel(tr("Spessore")))
        sv.addWidget(self.th)
        self.b_lib = QPushButton(style.icon("library"), tr("Salva in libreria"))
        self.b_lib.clicked.connect(self._save_material)
        sv.addWidget(self.b_lib, 1)
        right.addLayout(sv)
        ph = QHBoxLayout()
        self.b_photo = QPushButton(style.icon("camera"), tr("Leggi la foto del test…"))
        self.b_photo.setToolTip(tr("Taratura da foto: misura quanto è scuro ogni quadrato e propone i valori"))
        from PySide6.QtWidgets import QMenu

        pm = QMenu(self.b_photo)
        pm.addAction(tr("Da un file…"), self.photo_from_file)
        pm.addAction(tr("Dalla camera"), self.photo_from_camera)
        pm.addAction(tr("Dal telefono…"), self.photo_from_phone)
        self.b_photo.setMenu(pm)
        self.b_guide = QPushButton(tr("Come si fa?"))
        self.b_guide.clicked.connect(self.show_guide)
        ph.addWidget(self.b_photo, 1)
        ph.addWidget(self.b_guide)
        right.addLayout(ph)
        for w in (self.p_min, self.p_max, self.s_min, self.s_max, self.cell, self.gap, self.interval, self.x0, self.y0):
            w.valueChanged.connect(self._changed)
        for w in (self.rows, self.cols, self.passes, self.n_min, self.n_max):
            w.valueChanged.connect(self._changed)
        self._show_t = QTimer(self, singleShot=True, timeout=self._show_now)
        for w in (self.x0, self.y0):
            w.valueChanged.connect(self._show_soon)
        self.b_head.clicked.connect(self._show_soon)
        self._cols_before = None  # colonne di prima di «Prova più passate»
        self.vary.toggled.connect(self._vary_toggled)
        self._show_vary(False)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.content.currentIndexChanged.connect(self._content_changed)
        self.zone.changed.connect(self._changed)
        self.zone_size.valueChanged.connect(self._zone_size_changed)
        self.labels.toggled.connect(self._changed)
        self.labels.toggled.connect(self._labels_toggled)
        for w in (self.label_power, self.label_speed):
            w.valueChanged.connect(self._changed)
        self.label_power.valueChanged.connect(lambda v: self._qs().setValue("material_test_label_power", v))
        self.label_speed.valueChanged.connect(lambda v: self._qs().setValue("material_test_label_speed", v))
        self.border.toggled.connect(self._changed)
        self.border.toggled.connect(self._border_toggled)
        self._border_toggled(False)
        for w, key in ((self.text_size, "material_test_text_size"), (self.border_power, "material_test_border_power"),
                       (self.border_speed, "material_test_border_speed"),
                       (self.border_passes, "material_test_border_passes")):
            w.valueChanged.connect(self._changed)
            w.valueChanged.connect(lambda v, key=key: self._qs().setValue(key, v))
        self.markers.toggled.connect(self._changed)
        self.title.textChanged.connect(self._changed)
        self.notes.textChanged.connect(self._changed)
        if seed is not None:
            self.seed(seed)
        self._content_changed()

    def seed(self, m):
        """Griglia intorno ai valori di un materiale: potenza ±40%, velocità ±50%."""
        name = m.shown_name()
        self.vary.setChecked(False)
        self.title.setText(tr("{0} {1:g} mm", name, m.thickness) if m.thickness else name)
        self.mode.setCurrentIndex(1 if m.mode == "line" else 0)
        self.p_min.setValue(max(1.0, round(m.power * 0.6)))
        self.p_max.setValue(min(100.0, round(m.power * 1.4)) if m.power < 100 else 100.0)
        if m.power >= 100:
            self.p_min.setValue(70)
        self.s_min.setValue(max(50.0, round(m.speed * 0.5, -1)))
        self.s_max.setValue(min(36000.0, round(m.speed * 1.5, -1)))
        self.passes.setValue(m.passes)
        self.th.setValue(m.thickness)
        if m.mode == "line":
            self.rows.setValue(3)
            self.cols.setValue(4)

    def _labels_toggled(self, on):
        # 0.23.13: anche le note e l'altezza vanno con le scritte (senza etichette non si incidono)
        for w in (self.label_row, self.label_power, self.label_speed, self.text_size_row, self.text_size,
                  self.notes_row, self.notes):
            w.setEnabled(on)

    def _border_toggled(self, on):
        for w in (self.border_row, self.border_power, self.border_speed, self.border_passes):
            w.setEnabled(on)

    def _show_vary(self, on):
        for w in self._pow_only + [self.passes]:
            w.setVisible(not on)
        for w in (self.n_min, self._n_arrow, self.n_max):
            w.setVisible(on)
        self.pick_r_row.setText(tr("Passate") if on else tr("Potenza"))

    def _vary_toggled(self, on):
        """Si parte da una velocità sola (una colonna); togliendo la spunta tornano le colonne di prima."""
        self._show_vary(on)
        self.pick_r.setCurrentIndex(0)  # la riga scelta voleva dire un'altra cosa
        cols = 1 if on else self._cols_before
        self._cols_before = self.cols.value() if on else None
        if cols:
            self.cols.setValue(cols)
        self._mode_changed()

    def _mode_changed(self):
        fill = self.mode.currentData() == "fill"
        image = self.content.currentData() == "image"
        self.mode.setEnabled(not image)
        self.interval.setEnabled(fill and not image)
        square = self.content.currentData() == "square"
        photo = fill and square and not self.vary.isChecked()  # la foto si legge solo con le righe di potenza
        self.markers.setEnabled(photo)
        self.b_photo.setEnabled(photo)
        self._changed()

    # ---------------------------------------------------------------- 0.22.5: forma o foto nei quadrati
    def take_selection(self):
        """Prende dalla selezione del piano la forma (o le forme) o la foto. -> True se c'era qualcosa da prendere."""
        from ..core import geom
        from ..core.document import ImageShape

        shapes, doc = self.selection() if self.selection is not None else ([], None)
        shapes = list(shapes or [])
        images, polys = [], []
        for sh in shapes:
            for leaf, tf in sh.leaves():
                if isinstance(leaf, ImageShape):
                    images.append((leaf, tf))
                else:
                    polys.extend(geom.flatten(tf.map(leaf.local_path()), 0.02))
        want = self.content.currentData()
        if images and doc is not None and (want == "image" or not polys):
            leaf, tf = images[0]
            pil = doc.images.get(leaf.image_id)
            if pil is not None:
                cs = doc.layer(leaf.layer) if hasattr(doc, "layer") else None
                self._src = ("image", leaf, tf, pil, cs)
                small = pil.copy()
                small.thumbnail((360, 360))
                self.zone.set_image(_qimage_of(small))
                self.auto_zone()
                self._set_content("image")
                return True
        if polys:
            self._src = ("shape", polys)
            self._set_content("shape")
            return True
        self._src = None
        self._set_content("square")
        self.info.setText(tr("Seleziona prima sul piano una forma o una foto, poi premi «Prendi dalla selezione»."))
        return False

    def _set_content(self, kind):
        i = self.content.findData(kind)
        if self.content.currentIndex() != i:
            self.content.blockSignals(True)
            self.content.setCurrentIndex(i)
            self.content.blockSignals(False)
        self._content_changed(take=False)

    def _content_changed(self, *_, take=True):
        kind = self.content.currentData()
        if take and kind != "square" and (self._src is None or self._src[0] != kind):
            if not self.take_selection():
                return
            return
        self.zone_box.setVisible(kind == "image")
        self._mode_changed()

    def _zone_size_changed(self, v):
        self.zone.size_frac = v / 100.0
        x0, y0, x1, y1 = self.zone.zone
        self.zone.zone_at((x0 + x1) / 2, (y0 + y1) / 2)

    def auto_zone(self):
        """Mette la zona dove la foto ha più toni di grigio."""
        if self._src is None or self._src[0] != "image":
            return
        from ..core import imaging

        pil = self._src[3]
        small = pil.copy()
        small.thumbnail((480, 480))
        x0, y0, x1, y1 = mtest.best_gray_region(imaging.to_dark(small), self.zone_size.value() / 100.0)
        self.zone.size_frac = self.zone_size.value() / 100.0
        self.zone.zone_at((x0 + x1) / 2, (y0 + y1) / 2)

    def cell_content(self):
        """CellContent per il test, o None con i quadrati pieni."""
        kind = self.content.currentData()
        if kind == "square" or self._src is None or self._src[0] != kind:
            return None
        if kind == "shape":
            return mtest.CellContent(kind="shape", polys=self._src[1])
        _k, leaf, tf, pil, cs = self._src
        x0, y0, x1, y1 = self.zone.zone
        W, H = pil.size
        box = (int(round(x0 * W)), int(round(y0 * H)), max(int(round(x1 * W)), int(round(x0 * W)) + 1),
               max(int(round(y1 * H)), int(round(y0 * H)) + 1))
        piece = pil.crop(box)
        return mtest.CellContent(kind="image", image=piece, w=leaf.w * (box[2] - box[0]) / W,
                                 h=leaf.h * (box[3] - box[1]) / H, lin=(tf.m11(), tf.m12(), tf.m21(), tf.m22()),
                                 brightness=leaf.brightness, contrast=leaf.contrast, gamma=leaf.gamma, cs=cs)

    def _show_soon(self, *_):
        """0.24.0 (Roberto C.): cambiato il posto del test, il piano lo mostra dove verrà inciso."""
        if self.isVisible():
            self._show_t.start(250)

    def _show_now(self):
        try:
            self.action.emit("show", self.build())
        except Exception:  # noqa: BLE001 — l'errore è già scritto nella finestra
            pass

    def _at_head(self):
        from . import head_here

        head_here.refresh(self)  # 0.23.18: la posizione di adesso, non quella dell'apertura
        if self.head_bed is not None:
            self.x0.setValue(max(0.0, self.head_bed[0]))
            self.y0.setValue(max(0.0, self.head_bed[1]))

    def spec(self):
        return mtest.normal(mtest.TestSpec(vary_passes=self.vary.isChecked(), n_min=self.n_min.value(),
                              n_max=self.n_max.value(),
                              mode=self.mode.currentData(), p_min=self.p_min.value(), p_max=self.p_max.value(),
                              rows=self.rows.value(), s_min=self.s_min.value(), s_max=self.s_max.value(),
                              cols=self.cols.value(), cell=self.cell.value(), gap=self.gap.value(),
                              interval=self.interval.value(), passes=self.passes.value(), x0=self.x0.value(),
                              y0=self.y0.value(), labels=self.labels.isChecked(), border=self.border.isChecked(),
                              title=self.title.text().strip(), markers=self.markers.isChecked(),
                              label_power=self.label_power.value(), label_speed=self.label_speed.value(),
                              notes=self.notes.text().strip(), text_size=self.text_size.value(),
                              border_power=self.border_power.value(), border_speed=self.border_speed.value(),
                              border_passes=self.border_passes.value(), content=self.cell_content()))

    def _changed(self, *_):
        s = self.spec()
        self.grid.spec = s
        self.grid.thumb, self.grid.outline = None, None
        if s.content is not None and s.content.kind == "image":
            self.grid.thumb = _qimage_of(s.content.image.copy().resize(
                (max(1, min(160, s.content.image.width)), max(1, min(160, s.content.image.height)))))
        elif s.content is not None:
            from PySide6.QtGui import QPainterPath

            path = QPainterPath()
            for poly in s.content.polys:
                if not poly.pts:
                    continue
                path.moveTo(poly.pts[0][0], -poly.pts[0][1])  # Y in giù sullo schermo
                for x, y in poly.pts[1:]:
                    path.lineTo(x, -y)
                if poly.closed:
                    path.closeSubpath()
            self.grid.outline = path
        self.grid.update()
        self.job = None
        self.s_max.setEnabled(not (s.vary_passes and s.cols == 1))  # una colonna: vale solo la prima velocità
        rws = mtest.grid_rows(s)
        for cb, vals, fmt in ((self.pick_r, [n for _p, n in rws], "{:g}") if s.vary_passes else
                              (self.pick_r, [p for p, _n in rws], "{:g} %"),
                              (self.pick_c, mtest._steps(s.s_min, s.s_max, s.cols), None)):
            cur = cb.currentIndex()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem("—", None)
            for i, v in enumerate(vals):
                cb.addItem(fmt.format(round(v, 1)) if fmt else units.fmt(round(v)), i)
            cb.setCurrentIndex(min(cur, cb.count() - 1) if cur > 0 else 0)
            cb.blockSignals(False)
        self._pick_changed()
        try:
            job = self.build()
        except Exception as ex:  # noqa: BLE001 — mostra l'errore invece di chiudere
            self.info.setText(tr("Errore: {0}", ex))
            return
        b = job.bounds
        txt = f"<b>{b.width():.0f} × {b.height():.0f} mm</b> · tempo stimato <b>{_mmss(job.seconds)}</b>"
        if job.warnings:
            txt += "<br><span style='color:%s'>⚠ %s</span>" % (C["warn"] if "warn" in C else "#F5A524", job.warnings[0])
        self.info.setText(txt)
        self.b_start.setEnabled(not job.warnings)

    def build(self):
        if self.job is None:
            self.job = mtest.build(self.spec(), self.profile)
        return self.job

    def _emit(self, kind):
        if kind in ("start", "save"):
            self.remember_spec()
        self.action.emit(kind, self.build())

    # ---------------------------------------------------------------- taratura da foto
    def _qs(self):
        return self._qs_of(self.parent())

    @staticmethod
    def _qs_of(parent):
        qs = getattr(parent, "qs", None)
        return qs if qs is not None else QSettings()

    def remember_spec(self):
        """Griglia dell'ultimo test inciso (o salvato): serve per leggere la sua foto anche dopo."""
        self._qs().setValue("material_test_last", json.dumps(asdict(replace(self.spec(), content=None))))

    def photo_spec(self):
        """Griglia con cui leggere la foto: l'ultima incisa con i riferimenti, altrimenti quella della finestra."""
        cur = self.spec()
        try:
            d = json.loads(str(self._qs().value("material_test_last", "") or "{}"))
            names = {f.name for f in fields(mtest.TestSpec)}
            last = mtest.TestSpec(**{k: v for k, v in d.items() if k in names})
        except (TypeError, ValueError):
            last = None
        if last is not None and last.markers and last.mode == "fill":
            return last
        return cur

    def show_guide(self):
        from .dialogs_testphoto import GuideDialog

        GuideDialog(self).exec()

    def photo_from_file(self):
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, tr("Foto del test"), "",
                                              tr("Immagini (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"))
        if not path:
            return None
        import cv2
        import numpy as np

        try:
            data = np.fromfile(path, np.uint8)  # anche con percorsi con lettere accentate (Windows)
            img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        except OSError:
            img = None
        return self.analyze_image(img)

    def photo_from_camera(self):
        cam = getattr(self.parent(), "camera", None)
        src = getattr(cam, "src", None)
        if src is None:
            QMessageBox.information(self, tr("Foto del test"), tr("Nessuna camera: sceglila nel pannello Camera."))
            return None
        frame = src.get(after=0, timeout=2.0)
        return self.analyze_image(frame)

    def photo_from_phone(self):
        # prima la spiegazione, poi la finestra con il codice QR: aperta dopo, resta davanti (su Windows il messaggio
        # riportava in primo piano questa finestra e il codice QR restava nascosto dietro)
        QMessageBox.information(self, tr("Foto del test dal telefono"), tr(
            "Apri la pagina di controllo sul telefono (inquadra il codice QR) e tocca «Invia la foto del test»: "
            "la foto arriva qui da sola."))
        win = self.parent()
        dlg = win.phone_dialog() if win is not None and hasattr(win, "phone_dialog") else None
        if dlg is not None:
            dlg.raise_()
            dlg.activateWindow()
        return dlg

    def analyze_image(self, img):
        from ..core import test_photo
        from .dialogs_testphoto import PhotoResultDialog

        spec = self.photo_spec()
        try:
            res = test_photo.analyze(img, spec)
        except test_photo.PhotoError as ex:
            QMessageBox.warning(self, tr("Foto del test"), str(ex) + "\n\n" + tr("Premi «Come si fa?» per i consigli."))
            return None
        if spec != self.spec():
            self.apply_spec(spec)
        dlg = PhotoResultDialog(res, spec, self)
        dlg.use.connect(self.pick_cell)
        self._photo_dlg = dlg
        dlg.open()
        return res

    def apply_spec(self, s):
        """Rimette nella finestra la griglia del test letto nella foto."""
        self.vary.setChecked(False)
        self.title.setText(s.title)
        self.mode.setCurrentIndex(1 if s.mode == "line" else 0)
        for w, val in ((self.p_min, s.p_min), (self.p_max, s.p_max), (self.rows, s.rows), (self.s_min, s.s_min),
                       (self.s_max, s.s_max), (self.cols, s.cols), (self.cell, s.cell), (self.gap, s.gap),
                       (self.interval, s.interval), (self.passes, s.passes), (self.x0, s.x0), (self.y0, s.y0)):
            w.setValue(val)
        self.labels.setChecked(s.labels)
        self.border.setChecked(s.border)
        self.markers.setChecked(s.markers)

    def pick_cell(self, r, c):
        self.pick_r.setCurrentIndex(r + 1)
        self.pick_c.setCurrentIndex(c + 1)

    def _pick_changed(self, *_):
        r, c = self.pick_r.currentData(), self.pick_c.currentData()
        self.grid.pick = (r, c) if r is not None and c is not None else None
        self.b_lib.setEnabled(self.grid.pick is not None)
        self.grid.update()

    def _save_material(self):
        if self.grid.pick is None:
            return
        s = self.spec()
        r, c = self.grid.pick
        pw, passes = mtest.grid_rows(s)[r]
        pw = round(pw, 1)
        sp = round(mtest._steps(s.s_min, s.s_max, s.cols)[c])
        name = s.title or tr("Materiale provato")
        th = self.th.value()
        if th and name.endswith(f" {th:g} mm"):
            name = name[: -len(f" {th:g} mm")]
        m = mats.Material(name, "taglio" if s.mode == "line" else "incisione", th, pw, sp, passes, 0.0,
                          s.mode, s.interval, tr("Dal test materiale"), tr("Personale"))
        user = [u for u in mats.load_user() if u.key() != m.key()]
        mats.save_user([m] + user)
        QMessageBox.information(self, tr("Libreria materiali"), tr("Salvato: {0} — {1}\n{2}", m.name, m.label(), m.summary()))


def _mmss(sec):
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"
