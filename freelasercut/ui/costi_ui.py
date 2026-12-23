# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Laser → Ore, costi e manutenzione → Costi e preventivo del lavoro (0.23.16, richiesta di universalecinema-boop).
I conti stanno in `costi.py`; qui c'è la finestra.

La finestra guarda soltanto: prepara il lavoro come l'anteprima (stesso tempo stimato), non manda niente alla
macchina, non cambia disegno, livelli né profilo. Scrive solo: i costi della macchina e i generali nel suo archivio
locale (costi.json), il preventivo nel progetto (segnato «da salvare», fuori da Annulla/Ripeti) e, a richiesta, una
riga nelle note del progetto.
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout,
                               QWidget)

from .. import contaore, costi, diag as _diag, raffreddamento
from ..i18n import language, tr


def nomi_voci():
    return {"macchina": tr("Macchina"), "energia": tr("Energia"), "sorgente": tr("Usura della sorgente laser"),
            "materiale": tr("Materiale"), "lavoro": tr("Lavoro a mano"), "extra": tr("Extra")}


def durata(sec):
    m = int(round(max(0.0, float(sec or 0)) / 60.0))
    h, m = divmod(m, 60)
    return tr("{0} h {1:02d} min", h, m) if h else tr("{0} min", m)


def _spin(lo, hi, dec=2, suff="", step=None):
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(dec)
    if suff:
        w.setSuffix(suff)
    if step:
        w.setSingleStep(step)
    w.setKeyboardTracking(False)
    return w


class Auto(QWidget):
    """0.23.17: il segno accanto a un campo che il programma riempie da solo. «auto» (o «stimato») finché lo segue il
    programma; scritto a mano, compare ↺ che lo riporta al valore calcolato."""

    def __init__(self, campo, testo, torna):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        h.addWidget(campo, 1)
        self.segno = QLabel(testo)
        self.segno.setObjectName("hint")
        self.segno.setToolTip(tr("Calcolato dal programma: scrivici sopra per metterlo a mano"))
        self.indietro = QToolButton()
        self.indietro.setText("↺")
        self.indietro.setAutoRaise(True)
        self.indietro.setToolTip(tr("Torna al valore calcolato dal programma"))
        self.indietro.clicked.connect(lambda *_: torna())
        h.addWidget(self.segno)
        h.addWidget(self.indietro)
        self.mostra(True, False)

    def mostra(self, auto, si_puo):
        self.segno.setVisible(auto and si_puo)
        self.indietro.setVisible(not auto and si_puo)


def _ispin(lo, hi, suff=""):
    w = QSpinBox()
    w.setRange(lo, hi)
    if suff:
        w.setSuffix(suff)
    w.setKeyboardTracking(False)
    return w


class CostiDialog(QDialog):
    def __init__(self, win, archivio):
        super().__init__(win)
        self.win, self.arch = win, archivio
        self.key = contaore.chiave(win.profile)
        self._doc = None
        self._carico = True  # mentre si riempiono i campi non si scrive niente
        self.t = {"tempo": 0.0, "acceso": None, "w": 0.0, "h": 0.0, "pause_s": 0.0}
        self.pause_n = 0
        self.righe = 0  # righe del lavoro preparato qui (per riconoscere l'ultimo lavoro finito, riesame 3, 2b)
        self.ris = None
        # 0.23.17 (proposta E): pezzi e watt li propone il programma, finché non li scrivi tu
        self.pezzi_auto = True
        self.watt_auto = True
        self.conto = None  # costi.pezzi(...) dell'ultimo disegno letto
        self._contorni = []  # contorni (punti) dei livelli di taglio, per «Mostra i pezzi»
        self._overlay = None
        self.setWindowTitle(tr("Costi e preventivo del lavoro"))
        self.setMinimumWidth(820)
        v = QVBoxLayout(self)
        self.tempi = QLabel("")
        self.tempi.setWordWrap(True)
        self.tempi.setObjectName("hint")
        v.addWidget(self.tempi)
        lr = QHBoxLayout()
        self.letto = QLabel("")
        self.letto.setWordWrap(True)
        self.letto.setObjectName("hint")
        self.b_mostra = QPushButton(tr("Mostra i pezzi"))
        self.b_mostra.setToolTip(tr("Accende per qualche secondo sul piano i contorni contati come pezzi"))
        self.b_mostra.clicked.connect(lambda *_: self.mostra_pezzi())
        lr.addWidget(self.letto, 1)
        lr.addWidget(self.b_mostra)
        v.addLayout(lr)
        top = QHBoxLayout()
        v.addLayout(top, 1)
        # ---------------------------------------------------------------- a sinistra: che cosa si fa
        sx = QFormLayout()
        top.addLayout(sx, 1)
        self.q = _ispin(*costi.PREVENTIVO["quantita"][:2])
        self.q.setToolTip(tr("Quanti pezzi chiede il cliente"))
        sx.addRow(tr("Quantità"), self.q)
        self.pl = _ispin(*costi.PREVENTIVO["pezzi_lavoro"][:2])
        self.pl.setToolTip(tr("Quanti pezzi escono da un solo lavoro (per esempio 6 portachiavi sullo stesso piano): "
                              "il lavoro si ripete finché la quantità è fatta"))
        self.pl_auto = Auto(self.pl, tr("auto"), lambda: self.torna_auto("pezzi"))
        sx.addRow(tr("Pezzi in un lavoro"), self.pl_auto)
        self.mat = QComboBox()
        self.mat.setEditable(True)
        self.mat.setInsertPolicy(QComboBox.NoInsert)
        self.mat.lineEdit().setPlaceholderText(tr("per esempio «Compensato 3 mm»"))
        self.mat.setToolTip(tr("Il prezzo di ogni materiale viene ricordato su questo computer"))
        sx.addRow(tr("Materiale"), self.mat)
        h = QHBoxLayout()
        self.prezzo = _spin(*costi.PREVENTIVO["prezzo_materiale"][:2])
        self.unita = QComboBox()
        self.unita.addItem(tr("al m²"), "m2")
        self.unita.addItem(tr("al foglio"), "foglio")
        self.unita.setToolTip(tr("Al foglio: un foglio intero per ogni lavoro (lo sfrido non conta)"))
        h.addWidget(self.prezzo, 1)
        h.addWidget(self.unita)
        sx.addRow(tr("Prezzo del materiale"), h)
        h = QHBoxLayout()
        self.sup = QComboBox()
        self.sup.addItem(tr("Rettangolo del lavoro + margine"), "lavoro")
        self.sup.addItem(tr("Scritta a mano"), "mano")
        self.margine = _spin(*costi.PREVENTIVO["margine_mm"][:2], dec=1, suff=" mm")
        self.margine.setToolTip(tr("Margine per lato attorno al disegno"))
        self.area = _spin(*costi.PREVENTIVO["area_m2"][:2], dec=4, suff=" m²", step=0.01)
        h.addWidget(self.sup, 1)
        h.addWidget(self.margine)
        h.addWidget(self.area)
        sx.addRow(tr("Superficie"), h)
        self.sfrido = _spin(*costi.PREVENTIVO["sfrido"][:2], dec=1, suff=" %")
        self.sfrido.setToolTip(tr("Prove e pezzi buttati (il materiale fra i pezzi è già contato nella superficie)"))
        sx.addRow(tr("Sfrido"), self.sfrido)
        self.prep = _spin(*costi.PREVENTIVO["preparazione_min"][:2], dec=0, suff=tr(" min per l'ordine"))
        self.prep.setToolTip(tr("Disegno, prove, messa a punto: una volta sola per tutto l'ordine"))
        sx.addRow(tr("Preparazione"), self.prep)
        self.rif = _spin(*costi.PREVENTIVO["rifinitura_min"][:2], dec=1, suff=tr(" min per pezzo"))
        self.rif.setToolTip(tr("Pulizia, carteggiatura, montaggio, imballo di ogni pezzo"))
        sx.addRow(tr("Rifinitura"), self.rif)
        self.extra = _spin(*costi.PREVENTIVO["extra"][:2])
        self.extra.setToolTip(tr("Anelli, colla, scatole e altro per ogni pezzo"))
        sx.addRow(tr("Extra per pezzo"), self.extra)
        self.ricarico = _spin(*costi.GENERALI["ricarico"][:2], dec=1, suff=" %")
        self.ricarico.setToolTip(tr("Quanto aggiungere al costo per avere il prezzo (vale per tutti i preventivi)"))
        sx.addRow(tr("Ricarico"), self.ricarico)
        self.sconto = _spin(*costi.PREVENTIVO["sconto"][:2], dec=1, suff=" %")
        sx.addRow(tr("Sconto"), self.sconto)
        # ---------------------------------------------------------------- a destra: il risultato
        dx = QVBoxLayout()
        top.addLayout(dx, 1)
        self.l_pezzo = QLabel("")
        f = self.l_pezzo.font()
        f.setPointSizeF(f.pointSizeF() * 1.9)
        f.setBold(True)
        self.l_pezzo.setFont(f)
        dx.addWidget(self.l_pezzo)
        self.l_ordine = QLabel("")
        self.l_ordine.setWordWrap(True)
        dx.addWidget(self.l_ordine)
        self.l_guadagno = QLabel("")
        fg = self.l_guadagno.font()
        fg.setBold(True)
        self.l_guadagno.setFont(fg)
        dx.addWidget(self.l_guadagno)
        g = QGridLayout()
        g.setColumnStretch(1, 1)
        self.barre = {}
        for i, k in enumerate(costi.VOCI):
            nome = QLabel(nomi_voci()[k])
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setTextVisible(False)
            bar.setMaximumHeight(10)
            val = QLabel("")
            val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(nome, i, 0)
            g.addWidget(bar, i, 1)
            g.addWidget(val, i, 2)
            self.barre[k] = (bar, val)
        dx.addLayout(g)
        self.l_costo = QLabel("")
        dx.addWidget(self.l_costo)
        self.l_ultimo = QLabel("")
        self.l_ultimo.setWordWrap(True)
        self.l_ultimo.setObjectName("hint")
        dx.addWidget(self.l_ultimo)
        dx.addStretch(1)
        # ---------------------------------------------------------------- più dettagli
        self.b_piu = QPushButton(tr("Più dettagli"))
        self.b_piu.setCheckable(True)
        self.piu = QWidget()
        pg = QGridLayout(self.piu)
        pg.setContentsMargins(0, 0, 0, 0)
        fm = QFormLayout()
        titolo = QLabel(tr("Questa macchina"))
        titolo.setFont(fg)
        fm.addRow(titolo)
        self.orario = _spin(*costi.MACCHINA["costo_orario"][:2], suff=tr(" all'ora"))
        self.orario.setToolTip(tr("Ammortamento, affitto o quota della macchina per ogni ora in cui è occupata "
                                  "(pause di raffreddamento comprese)"))
        fm.addRow(tr("Costo orario"), self.orario)
        self.watt = _spin(*costi.MACCHINA["watt_presa"][:2], dec=0, suff=" W", step=10)
        self.watt.setToolTip(tr("Potenza presa dalla corrente con aria, aspiratore e refrigeratore accesi: dalla "
                                "targhetta o con un misuratore da presa. È una stima per eccesso: a laser spento la "
                                "macchina consuma meno."))
        self.watt_mark = Auto(self.watt, tr("stimato"), lambda: self.torna_auto("watt"))
        fm.addRow(tr("Watt alla presa"), self.watt_mark)
        self.s_prezzo = _spin(*costi.MACCHINA["sorgente_prezzo"][:2])
        self.s_prezzo.setToolTip(tr("Prezzo di un tubo o di un modulo laser nuovo"))
        fm.addRow(tr("Prezzo della sorgente laser"), self.s_prezzo)
        self.s_ore = _spin(*costi.MACCHINA["sorgente_ore"][:2], dec=0, suff=" h", step=100)
        self.s_ore.setToolTip(tr("Ore di vita dichiarate dal produttore (a laser acceso). 0 = non contare l'usura"))
        fm.addRow(tr("Ore di vita della sorgente"), self.s_ore)
        self.l_sorgente = QLabel("")
        self.l_sorgente.setObjectName("hint")
        self.l_sorgente.setWordWrap(True)
        fm.addRow(self.l_sorgente)
        pg.addLayout(fm, 0, 0)
        fg2 = QFormLayout()
        titolo = QLabel(tr("Per tutti i preventivi"))
        titolo.setFont(fg)
        fg2.addRow(titolo)
        self.kwh = _spin(*costi.GENERALI["prezzo_kwh"][:2], dec=3, step=0.01)
        fg2.addRow(tr("Prezzo dell'energia (al kWh)"), self.kwh)
        self.tariffa = _spin(*costi.GENERALI["tariffa_h"][:2], suff=tr(" all'ora"))
        self.tariffa.setToolTip(tr("Quanto vale un'ora del tuo lavoro a mano (preparazione e rifinitura)"))
        fg2.addRow(tr("Tariffa del lavoro a mano"), self.tariffa)
        self.iva = _spin(*costi.GENERALI["iva"][:2], dec=1, suff=" %")
        self.iva.setToolTip(tr("0 = non mostrarla"))
        fg2.addRow(tr("IVA"), self.iva)
        self.arr = QComboBox()
        for p in costi.PASSI:
            self.arr.addItem(tr("al centesimo") if not p else costi.soldi(p, "", language()), p)
        self.arr.setToolTip(tr("Il prezzo per pezzo si arrotonda per eccesso; il totale è prezzo per pezzo × quantità"))
        fg2.addRow(tr("Arrotonda il prezzo per pezzo"), self.arr)
        self.valuta = QLineEdit()
        self.valuta.setMaxLength(6)
        self.valuta.setMaximumWidth(80)
        self.valuta.setToolTip(tr("Solo il simbolo: il programma non converte le valute"))
        fg2.addRow(tr("Valuta"), self.valuta)
        pg.addLayout(fg2, 0, 1)
        self.tab = QTableWidget(0, 4)
        self.tab.setHorizontalHeaderLabels([tr("Quantità"), tr("Prezzo per pezzo"), tr("Totale dell'ordine"),
                                            tr("Guadagno")])
        self.tab.verticalHeader().setVisible(False)
        self.tab.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tab.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tab.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        pg.addWidget(self.tab, 1, 0, 1, 2)
        self.piu.setVisible(False)
        v.addWidget(self.piu)
        self.b_piu.toggled.connect(self._piu)
        riga = QFrame()
        riga.setFrameShape(QFrame.HLine)
        v.addWidget(riga)
        self.nota = QLabel(tr("Il preventivo si salva nel progetto: se passi il file a qualcuno, lo vede anche lui. "
                              "I costi della macchina e i prezzi dei materiali restano solo su questo computer. IVA e "
                              "prezzi li decide chi vende: questa è solo una stima."))
        self.nota.setWordWrap(True)
        self.nota.setObjectName("hint")
        v.addWidget(self.nota)
        self.avviso = QLabel("")
        self.avviso.setWordWrap(True)
        v.addWidget(self.avviso)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        self.b_tempo = QPushButton(tr("Ricalcola il tempo"))
        self.b_tempo.setToolTip(tr("Prepara di nuovo il lavoro, come l'anteprima, dopo aver cambiato il disegno"))
        self.b_note = QPushButton(tr("Salva nelle note del progetto"))
        self.b_copia = QPushButton(tr("Copia"))
        self.b_csv = QPushButton(tr("Salva CSV…"))
        for b in (self.b_piu, self.b_tempo, self.b_note, self.b_copia, self.b_csv):
            box.addButton(b, QDialogButtonBox.ActionRole)
        self.b_tempo.clicked.connect(lambda *_: self.ricalcola_tempo())
        self.b_note.clicked.connect(lambda *_: self.nelle_note())
        self.b_copia.clicked.connect(lambda *_: self.copia())
        self.b_csv.clicked.connect(lambda *_: self.salva_csv())
        box.rejected.connect(self.reject)
        v.addWidget(box)
        # ---------------------------------------------------------------- collegamenti
        for w in (self.q, self.pl, self.prezzo, self.margine, self.area, self.sfrido, self.prep, self.rif, self.extra,
                  self.sconto, self.ricarico, self.orario, self.watt, self.s_prezzo, self.s_ore, self.kwh,
                  self.tariffa, self.iva):
            w.valueChanged.connect(self._cambiato)
        # scritti a mano: da qui il programma non li cambia più (invariante 1 della proposta E)
        self.pl.valueChanged.connect(lambda *_: self._a_mano("pezzi"))
        self.watt.valueChanged.connect(lambda *_: self._a_mano("watt"))
        for w in (self.unita, self.sup, self.arr):
            w.currentIndexChanged.connect(self._cambiato)
        self.valuta.textChanged.connect(self._cambiato)
        self.mat.currentTextChanged.connect(self._materiale)
        self._salva_t = QTimer(self)  # l'archivio si scrive poco dopo l'ultima modifica, non a ogni tasto
        self._salva_t.setSingleShot(True)
        self._salva_t.setInterval(700)
        self._salva_t.timeout.connect(lambda: self.salva_archivio(materiale=False))
        self._guarda = QTimer(self)  # progetto aperto o macchina cambiata mentre la finestra è aperta
        self._guarda.timeout.connect(self._controlla)
        self._guarda.start(1000)
        self.carica()
        self.ricalcola_tempo()

    # ---------------------------------------------------------------- dati
    def doc(self):
        return self.win.editor.doc

    def carica(self):
        """Riempie i campi dal progetto aperto, dall'archivio e dalla macchina scelta."""
        self._carico = True
        try:
            self._doc = self.doc()
            self.key = contaore.chiave(self.win.profile)
            p = costi.pulisci_preventivo(getattr(self._doc, "preventivo", None) or {})
            m, g = self.arch.macchina(self.key), self.arch.generali
            self.q.setValue(p["quantita"])
            self.pl.setValue(p["pezzi_lavoro"])
            self.pezzi_auto, self.watt_auto = p["pezzi_auto"], m["watt_auto"]
            self.mat.clear()
            self.mat.addItems(self.arch.nomi_materiali())
            self.mat.setEditText(p["materiale"])
            self.prezzo.setValue(p["prezzo_materiale"])
            self.unita.setCurrentIndex(max(0, self.unita.findData(p["unita"])))
            self.mat_suggerito = ""
            if not p["materiale"]:  # 0.23.18: il materiale che i livelli ricordano, con il prezzo già usato per lui
                sug = costi.materiale_dai_livelli(self._doc.used_layers()) if hasattr(self._doc, "used_layers") else ""
                if sug:
                    self.mat_suggerito = sug
                    self.mat.setEditText(sug)
                    old = self.arch.materiale(sug)
                    if old:
                        self.prezzo.setValue(old["prezzo"])
                        self.unita.setCurrentIndex(max(0, self.unita.findData(old["unita"])))
            self.sup.setCurrentIndex(max(0, self.sup.findData(p["superficie"])))
            self.margine.setValue(p["margine_mm"])
            self.area.setValue(p["area_m2"])
            self.sfrido.setValue(p["sfrido"])
            self.prep.setValue(p["preparazione_min"])
            self.rif.setValue(p["rifinitura_min"])
            self.extra.setValue(p["extra"])
            self.sconto.setValue(p["sconto"])
            self.ricarico.setValue(g["ricarico"])
            self.orario.setValue(m["costo_orario"])
            self.watt.setValue(m["watt_presa"])
            self.s_prezzo.setValue(m["sorgente_prezzo"])
            self.s_ore.setValue(m["sorgente_ore"])
            self.kwh.setValue(g["prezzo_kwh"])
            self.tariffa.setValue(g["tariffa_h"])
            self.iva.setValue(g["iva"])
            self.arr.setCurrentIndex(max(0, self.arr.findData(g["arrotonda"])))
            self.valuta.setText(g["valuta"])
            self._metti_auto()
        finally:
            self._carico = False
        self.aggiorna()

    # ---------------------------------------------------------------- automatici (0.23.17)
    def watt_stima(self):
        return costi.watt_stimati(self.win.profile)

    def _metti_auto(self):
        """I campi automatici prendono il valore calcolato (senza contare come modifica a mano)."""
        old, self._carico = self._carico, True
        try:
            if self.pezzi_auto and self.conto is not None and self.conto.get("n"):
                self.pl.setValue(int(self.conto["n"]))
            if self.watt_auto:
                self.watt.setValue(self.watt_stima() or 0.0)
        finally:
            self._carico = old
        self.pl_auto.mostra(self.pezzi_auto, self.conto is not None and bool(self.conto.get("n")))
        self.watt_mark.mostra(self.watt_auto, self.watt_stima() is not None)

    def _a_mano(self, quale):
        if self._carico:
            return
        if quale == "pezzi" and self.pezzi_auto:
            self.pezzi_auto = False
            self._cambiato()
        elif quale == "watt" and self.watt_auto:
            self.watt_auto = False
            self._salva_t.start()
        self._metti_auto()

    def torna_auto(self, quale):
        """↺: il campo torna a seguire il programma."""
        if quale == "pezzi":
            self.pezzi_auto = True
        else:
            self.watt_auto = True
        self._metti_auto()
        self._cambiato()

    def preventivo(self):
        return costi.pulisci_preventivo({
            "quantita": self.q.value(), "pezzi_lavoro": self.pl.value(), "materiale": self.mat.currentText(),
            "prezzo_materiale": self.prezzo.value(), "unita": self.unita.currentData(),
            "superficie": self.sup.currentData(), "margine_mm": self.margine.value(), "area_m2": self.area.value(),
            "sfrido": self.sfrido.value(), "preparazione_min": self.prep.value(), "rifinitura_min": self.rif.value(),
            "extra": self.extra.value(), "sconto": self.sconto.value(), "pezzi_auto": self.pezzi_auto})

    def macchina(self):
        return costi.pulisci_macchina({"costo_orario": self.orario.value(), "watt_presa": self.watt.value(),
                                       "sorgente_prezzo": self.s_prezzo.value(), "sorgente_ore": self.s_ore.value(),
                                       "watt_auto": self.watt_auto})

    def generali(self):
        return costi.pulisci_generali({"prezzo_kwh": self.kwh.value(), "tariffa_h": self.tariffa.value(),
                                       "ricarico": self.ricarico.value(), "iva": self.iva.value(),
                                       "arrotonda": self.arr.currentData(), "valuta": self.valuta.text()})

    def _materiale(self, nome):
        if self._carico:
            return
        m = self.arch.materiale(nome)
        if m:  # un materiale già usato: il suo prezzo
            self._carico = True
            try:
                self.prezzo.setValue(m["prezzo"])
                self.unita.setCurrentIndex(max(0, self.unita.findData(m["unita"])))
            finally:
                self._carico = False
        self._cambiato()

    def _cambiato(self, *_):
        if self._carico:
            return
        doc = self.doc()
        if doc is self._doc:
            nuovo = self.preventivo()
            vecchio = costi.pulisci_preventivo(getattr(doc, "preventivo", None) or {})
            if nuovo != vecchio:  # nel progetto, «da salvare», ma non in Annulla/Ripeti (riesame E.4)
                doc.preventivo = {} if costi.preventivo_vuoto(nuovo) else nuovo
                self.win.editor.dirty = True
                if hasattr(self.win, "_update_title"):
                    self.win._update_title()
        self._salva_t.start()
        self.aggiorna()

    def salva_archivio(self, materiale=True):
        """materiale=False dal salvataggio ritardato mentre si scrive: il prezzo del materiale si ricorda solo
        uscendo (chiusura, Copia, CSV, note, altro progetto), così non restano nomi a metà (riesame 3, 3a)."""
        self._salva_t.stop()
        try:
            m = self.macchina()
            if m["watt_auto"]:  # la stima non si scrive: si rifà ogni volta dal profilo (0 = «da stimare»)
                m["watt_presa"] = 0.0
            self.arch.set_macchina(self.key, m)
            self.arch.set_generali(self.generali())
            if hasattr(self.win, "aggiorna_icona_costi"):
                self.win.aggiorna_icona_costi(self.arch.generali.get("valuta"))  # 0.23.19 (#38)
            p = self.preventivo()
            if materiale and p["materiale"]:
                self.arch.ricorda_materiale(p["materiale"], p["prezzo_materiale"], p["unita"])
        except Exception:  # noqa: BLE001
            _diag.ignored("costi: salvataggio dell'archivio")

    def _controlla(self):
        if self.doc() is not self._doc or contaore.chiave(self.win.profile) != self.key:
            self.salva_archivio()
            self.carica()
            self.ricalcola_tempo()

    # ---------------------------------------------------------------- tempo del lavoro
    def _prepara(self):
        """Il lavoro del disegno, preparato come l'anteprima (stessa funzione: stesso tempo) ma tutto per sé: non
        cambia il lavoro della finestra principale e non chiede niente (riesame 3, 5a). Il punto di partenza non
        conta per i costi: con «Posizione attuale» e la testa non nota si prepara dal piano. -> lavoro o None."""
        from dataclasses import replace as _replace

        from ..core import gcode
        from . import busy as _busy

        win = self.win
        opts = win.job_options()
        if opts.start_from == "current" and win.canvas.head_pos() is None:
            opts = _replace(opts, start_from="absolute")
        work = _busy.start(self, tr("Preparo il lavoro…"))
        try:
            return gcode.generate(win.editor.doc, win.profile, opts, tick=work.tick if work is not None else None)
        except (_busy.Cancelled, MemoryError):
            return None
        finally:
            if work is not None:
                work.close()

    def ricalcola_tempo(self):
        """Tempo del lavoro come l'anteprima. Durante un lavoro non prepara niente (toglierebbe tempo all'invio delle
        righe, riesame 3, 5b): usa l'ultimo lavoro preparato, se c'è."""
        win = self.win
        self.avviso.setText("")
        job = None
        ctl = getattr(win, "ctl", None)
        try:
            b = win.design_bounds()
            if ctl is not None and (ctl.job_active or ctl.checking):
                ext = getattr(win, "_job_is_external", False)
                job = None if ext else getattr(win, "job", None)
                self.avviso.setText(tr("Lavoro in corso: tempo dell'ultimo lavoro preparato. A lavoro finito premi "
                                       "«Ricalcola il tempo»."))
            elif b is None or b.isNull():
                self.avviso.setText(tr("Nessun disegno da incidere: i costi della macchina restano a zero."))
            else:
                job = self._prepara()
                if job is None:
                    self.avviso.setText(tr("Non riesco a preparare il lavoro: il tempo della macchina resta a zero."))
        except Exception:  # noqa: BLE001
            _diag.ignored("costi: preparazione del lavoro")
            self.avviso.setText(tr("Non riesco a preparare il lavoro: il tempo della macchina resta a zero."))
            job = None
        self.righe = len(getattr(job, "lines", None) or ()) if job is not None else 0
        if not (ctl is not None and (ctl.job_active or ctl.checking)):  # durante un lavoro restano gli ultimi valori
            self.leggi_disegno()
        self.t = costi.tempi(job)
        self.pause_n, self.t["pause_s"] = costi.pause(self.t["tempo"], raffreddamento.settings(win.profile))
        self.aggiorna()

    def contorni(self):
        """Contorni delle forme che il lavoro taglia: stesse forme e stessi livelli accesi di gcode.generate, solo i
        livelli in modo Linea. -> lista di (punti Nx2 in mm, chiuso). Non cambia niente."""
        import numpy as np

        from ..core import gcode, geom
        from ..core.document import ImageShape

        win = self.win
        doc = win.editor.doc
        try:
            opts = win.job_options()
        except Exception:  # noqa: BLE001
            opts = gcode.JobOptions()
        by_layer = gcode._collect(doc, opts)
        out = []
        for cs in doc.used_layers():
            if not cs.output or cs.mode != "line" or cs.index not in by_layer or cs.index >= gcode.TOOL_LAYER:
                continue
            for leaf, tf in by_layer[cs.index]:
                if isinstance(leaf, ImageShape):
                    continue
                for poly in geom.flatten(tf.map(leaf.local_path()), geom.FLATTEN_TOL):
                    out.append((np.asarray(poly.pts, float).reshape(-1, 2), bool(poly.closed)))
                if len(out) > costi.MAX_CONTORNI * 4:
                    return out
        return out

    def leggi_disegno(self):
        try:
            self._contorni = self.contorni()
            self.conto = costi.pezzi(self._contorni)
        except Exception:  # noqa: BLE001
            _diag.ignored("costi: lettura dei pezzi")
            self._contorni, self.conto = [], None
        self._metti_auto()

    def mostra_pezzi(self, ms=4000):
        """I contorni contati come pezzi, sul piano per qualche secondo (sopra il disegno, non si incidono)."""
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPainterPath

        cv = getattr(self.win, "canvas", None)
        if cv is None or not self.conto:
            return []
        paths = []
        for k in self.conto.get("scelti") or []:
            pts = self._contorni[k][0]
            pp = QPainterPath(QPointF(*pts[0]))
            for x, y in pts[1:]:
                pp.lineTo(x, y)
            pp.closeSubpath()
            paths.append(pp)
        cv.set_overlay(paths)
        self._overlay = cv.overlay_paths
        QTimer.singleShot(ms, self._togli_overlay)
        return paths

    def _togli_overlay(self):
        cv = getattr(self.win, "canvas", None)
        if cv is not None and self._overlay is not None and cv.overlay_paths is self._overlay:
            cv.set_overlay([])  # solo i miei: un'altra finestra può avere i suoi
        self._overlay = None

    def _riga_letto(self, p, r):
        c = self.conto
        if not c:
            return ""
        if c.get("troppi"):
            return tr("Più di {0} contorni: i pezzi non li conto, scrivili tu", costi.MAX_CONTORNI)
        if c.get("nessuno"):
            return tr("Non trovo contorni chiusi da tagliare: scrivi tu quanti pezzi escono da un lavoro")
        dec = "," if language() != "en" else "."
        testo = tr("Letto dal disegno: {0} pezzi", c["n"])
        if p["superficie"] == "lavoro":
            testo += " · " + tr("{0} m² occupati", f"{r['area_m2']:.3f}".replace(".", dec))
            rs = costi.resa(c["area_mm2"], self.t.get("w"), self.t.get("h"), p["margine_mm"])
            if rs is not None:
                testo += " · " + tr("i pezzi usano il {0:.0f} %", rs * 100.0)
        return testo

    # ---------------------------------------------------------------- risultato
    def _soldi(self, v):
        return costi.soldi(v, self.valuta.text() or costi.VALUTA_DEF, language())

    def aggiorna(self):
        if self._carico:
            return
        p, m, g = self.preventivo(), self.macchina(), self.generali()
        r = self.ris = costi.calcola(p, m, g, self.t)
        t = self.t
        riga = tr("Un lavoro: {0}", durata(t["tempo"]))
        if t.get("acceso") is not None:
            riga += " " + tr("(laser acceso {0})", durata(t["acceso"]))
        if self.pause_n:
            riga += " · " + tr("+ {0} pause di raffreddamento ({1})", self.pause_n, durata(t["pause_s"]))
        if r["lavori"] > 1:
            riga += " · " + tr("{0} lavori: macchina occupata {1}", r["lavori"], durata(r["occupata"]))
        if p["superficie"] == "lavoro" and p["unita"] == "m2":
            riga += " · " + tr("superficie {0} m²", f"{r['area_m2']:.4f}".replace(".", "," if language() != "en"
                                                                                else "."))
        self.tempi.setText(f"{self.win.profile.name or ''} · {riga}")
        self.letto.setText(self._riga_letto(p, r))
        self.b_mostra.setEnabled(bool(self.conto and self.conto.get("scelti")))
        self.margine.setVisible(p["superficie"] == "lavoro")
        self.area.setVisible(p["superficie"] == "mano")
        self.sfrido.setEnabled(p["unita"] == "m2")
        self.l_pezzo.setText(tr("{0} al pezzo", self._soldi(r["pezzo"])))
        ordine = tr("Ordine di {0} pezzi: {1}", r["quantita"], self._soldi(r["netto"]))
        if r["iva_pct"] > 0:
            ordine += " " + tr("+ IVA {0} = {1}", self._soldi(r["iva"]), self._soldi(r["totale"]))
        self.l_ordine.setText(ordine)
        self.l_guadagno.setText(tr("Guadagno {0}", self._soldi(r["guadagno"])))
        self.l_guadagno.setStyleSheet("color:#d9534f" if r["guadagno"] < -0.004 else "")
        top = max([r["voci"][k] for k in costi.VOCI] + [1e-9])
        for k in costi.VOCI:
            bar, val = self.barre[k]
            bar.setValue(int(round(1000 * r["voci"][k] / top)) if top > 1e-9 else 0)
            val.setText(self._soldi(r["voci"][k]))
        self.l_costo.setText(tr("Costo {0} ({1} al pezzo)", self._soldi(r["costo"]), self._soldi(r["costo_pezzo"])))
        self._sorgente(m)
        self._ultimo(p, m, g)
        if self.b_piu.isChecked():
            self._tabella(p, m, g)

    def _sorgente(self, m):
        try:
            c = self.win.ore.store.conti(self.key, "laser")
            usate = c["acceso"] / 3600.0
        except Exception:  # noqa: BLE001
            usate = None
        if usate is None:
            self.l_sorgente.setText("")
        elif m["sorgente_ore"] > 0:
            resto = m["sorgente_ore"] - usate
            self.l_sorgente.setText(tr("Laser acceso finora: {0:.0f} h su {1:.0f} (ne restano circa {2:.0f})", usate,
                                       m["sorgente_ore"], max(0.0, resto)))
        else:
            self.l_sorgente.setText(tr("Laser acceso finora: {0:.0f} h", usate))

    def _ultimo(self, p, m, g):
        u = getattr(getattr(self.win, "ore", None), "ultimo", None)
        stesso = bool(u) and u.get("righe") == self.righe and self.righe > 0 \
            and abs(float(u.get("stima") or 0.0) - float(self.t.get("tempo") or 0.0)) < 1.0
        if not u or u.get("key") != self.key or not u.get("tempo") or not stesso:
            self.l_ultimo.setText("")
            return
        vero = dict(self.t, tempo=u["tempo"], acceso=u.get("acceso"))
        r = costi.calcola(p, m, g, vero)
        self.l_ultimo.setText(tr("Ultimo lavoro finito su questa macchina: {0} veri (stima {1}). Con quel tempo: {2} "
                                 "al pezzo.", durata(u["tempo"]), durata(self.t["tempo"]), self._soldi(r["pezzo"])))

    def _tabella(self, p, m, g):
        righe = costi.scala(p, m, g, self.t)
        self.tab.setRowCount(len(righe))
        for i, r in enumerate(righe):
            for j, txt in enumerate((str(r["quantita"]), self._soldi(r["pezzo"]), self._soldi(r["netto"]),
                                     self._soldi(r["guadagno"]))):
                it = QTableWidgetItem(txt)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if r["quantita"] == p["quantita"]:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.tab.setItem(i, j, it)
        self.tab.resizeRowsToContents()
        h = self.tab.horizontalHeader().height() + sum(self.tab.rowHeight(i) for i in range(len(righe))) + 4
        self.tab.setFixedHeight(h)

    def _piu(self, on):
        self.piu.setVisible(on)
        self.b_piu.setText(tr("Meno dettagli") if on else tr("Più dettagli"))
        self.aggiorna()
        self.adjustSize()

    # ---------------------------------------------------------------- uscite
    def testo(self):
        r = self.ris or costi.calcola(self.preventivo(), self.macchina(), self.generali(), self.t)
        p = self.preventivo()
        nomi = nomi_voci()
        righe = [tr("Preventivo · {0}", getattr(self.doc(), "name", "") or tr("progetto")),
                 tr("Quantità {0} · un lavoro {1}", r["quantita"], durata(r["tempo"]))]
        if p["materiale"]:
            righe.append(tr("Materiale: {0}", p["materiale"]))
        for k in costi.VOCI:
            if r["voci"][k] > 0.004:
                righe.append(f"  {nomi[k]}: {self._soldi(r['voci'][k])}")
        righe.append(tr("Costo {0} ({1} al pezzo)", self._soldi(r["costo"]), self._soldi(r["costo_pezzo"])))
        righe.append(tr("Prezzo: {0} al pezzo · ordine {1}", self._soldi(r["pezzo"]), self._soldi(r["netto"])))
        if r["iva_pct"] > 0:
            righe.append(tr("+ IVA {0} = {1}", self._soldi(r["iva"]), self._soldi(r["totale"])))
        righe.append(tr("Guadagno {0}", self._soldi(r["guadagno"])))
        return "\n".join(righe)

    def copia(self):
        self.salva_archivio()
        QGuiApplication.clipboard().setText(self.testo())
        self.win.statusBar().showMessage(tr("Preventivo copiato"), 4000)

    def salva_csv(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Salva il preventivo in CSV"), tr("preventivo.csv"),
                                                  "CSV (*.csv)")
        if not path:
            return False
        self.salva_archivio()
        r = self.ris or costi.calcola(self.preventivo(), self.macchina(), self.generali(), self.t)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                fh.write(costi.csv(r, nomi_voci(), tr))
        except OSError as exc:
            self.avviso.setText(tr("Non riesco a salvare il file: {0}", exc))
            return False
        return True

    def nelle_note(self):
        """Il preventivo in fondo alle note del progetto, con la data (come una modifica a mano: Ctrl+Z nel foglietto
        la annulla)."""
        import time

        from ..core.document import NOTES_MAX

        self.salva_archivio()
        doc = self.doc()
        old = getattr(doc, "notes", "") or ""
        add = time.strftime("%d/%m/%Y") + " — " + self.testo()
        new = old + ("" if not old or old.endswith("\n") else "\n") + ("\n" if old else "") + add + "\n"
        if len(new) > NOTES_MAX:
            self.avviso.setText(tr("Le note del progetto sono piene: il preventivo non ci sta."))
            return False
        nt = getattr(self.win, "notes_tab", None)
        if nt is not None:
            from PySide6.QtGui import QTextCursor

            nt.sync()
            cur = QTextCursor(nt.edit.document())
            cur.beginEditBlock()
            cur.movePosition(QTextCursor.End)
            cur.insertText(new[len(old):])
            cur.endEditBlock()
        if (getattr(doc, "notes", "") or "") != new:
            doc.notes = new
            self.win.editor.dirty = True
            if hasattr(self.win, "_update_title"):
                self.win._update_title()
            if nt is not None:
                nt._doc = None
                nt.sync()
        self.win.statusBar().showMessage(tr("Preventivo aggiunto alle note del progetto"), 5000)
        return True

    def done(self, r):
        self._togli_overlay()
        self.salva_archivio()
        self._guarda.stop()
        super().done(r)

    def closeEvent(self, e):
        self.salva_archivio()
        super().closeEvent(e)


def apri(win):
    """Laser → Ore, costi e manutenzione → Costi e preventivo del lavoro."""
    dlg = getattr(win, "_costi_dlg", None)
    if dlg is not None:
        dlg.raise_()
        dlg.activateWindow()
        return dlg
    from ..profile import config_dir

    if getattr(win, "costi", None) is None:
        win.costi = costi.Archivio(config_dir())
    else:
        win.costi.aggiorna_da_file()  # un'altra finestra di FLC può aver salvato prezzi o macchine nel frattempo
    dlg = CostiDialog(win, win.costi)
    dlg.setModal(False)
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    dlg.destroyed.connect(lambda *_: setattr(win, "_costi_dlg", None))
    win._costi_dlg = dlg
    dlg.show()
    return dlg
