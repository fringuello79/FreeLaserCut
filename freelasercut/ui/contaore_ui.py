# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Laser → Ore, costi e manutenzione → Ore di lavoro e manutenzione (0.23.15, richiesta di Costanzo). I conti stanno in `contaore.py`; qui c'è
chi li collega ai lavori (OreLavoro) e la finestra.

OreLavoro guarda soltanto: legge l'orologio del lavoro e la riga in esecuzione che il controllo ha già, non manda
niente alla macchina e non cambia l'invio. Ogni suo passo è protetto: un errore qui non deve mai toccare un lavoro.
"""
import os
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)  # noqa: F401

from .. import contaore, diag as _diag
from ..i18n import tr
from ..job_clock import RIGHE_NEL_BUFFER

SALVA_MS = 60000  # durante un lavoro la parte fatta si salva ogni minuto
MAX_RIGHE_STIMA = 300000  # un lavoro senza stima più lungo di così si conta solo come tempo


def nome_conta(conta):
    return {"incisione": tr("incisione"), "taglio": tr("taglio"), "acceso": tr("laser acceso"),
            "lavoro": tr("lavoro")}.get(conta, conta)


def data_testo(iso):
    iso = str(iso or "")
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso) >= 10 else iso


class OreLavoro:
    """Segue i lavori della finestra principale e ne scrive le ore nell'archivio."""

    def __init__(self, win, folder):
        self.win = win

        def viva(sigla):
            """La finestra in più con quella sigla c'è ancora? (tiene un suo file di blocco finché vive)"""
            if sigla == "principale":
                return True  # non si può sapere da qui: il suo lavoro lo raccoglie lei al prossimo avvio
            from .. import single

            lock = single._lock(os.path.join(folder, f"autosave-{sigla}.lock"))
            if lock.tryLock(0):
                lock.unlock()
                return False
            return True

        self.store = contaore.Contaore(folder, getattr(win, "_window_token", "") or "", viva)
        self.conta_sim = False  # il simulatore non conta (le prove automatiche lo accendono)
        self._sorgente = None  # (righe, tratti, anteprima) dell'ultimo lavoro intero partito dai livelli
        self._corrente = None
        self._contato = None  # orologio dell'ultimo lavoro già contato (ogni lavoro una volta sola)
        self.ultimo = None  # 0.23.16: {key, tempo, acceso, quando} dell'ultimo lavoro intero finito (costi_ui)
        self._timer = None

    # ------------------------------------------------------------------ dati della macchina
    def chiave(self):
        return contaore.chiave(self.win.profile)

    def _conta(self):
        from ..grbl import SIM_PORT

        ctl = self.win.ctl
        return self.conta_sim or getattr(ctl, "port", None) != SIM_PORT

    # ------------------------------------------------------------------ un lavoro
    def inizio(self, lines, preview=None):
        """Chiamata da MainWindow._run subito dopo stream_job: il lavoro appena partito e la sua stima."""
        try:
            self._inizio(lines, preview)
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: inizio")
            self._corrente = None

    def _inizio(self, lines, preview):
        win, ctl = self.win, self.win.ctl
        self._corrente = None
        clk = ctl.job_clock
        if clk is None or not ctl.job_active or not self._conta():
            return
        from .. import job_layers

        job = getattr(win, "job", None)
        mine = job is not None and not getattr(win, "_job_is_external", False)
        shift = first = 0
        if mine and getattr(job, "lines", None) is lines:
            tratti = contaore.tratti_dai_livelli(getattr(job, "layers", None))
            pv = preview if preview is not None else getattr(job, "preview", None)
            self._sorgente = (lines, tratti, pv)
            fare = ("livelli", tratti, pv, len(lines))
        else:
            src = self._sorgente
            sh = job_layers.program_shift(lines, src[0]) if src else None
            if sh is not None:  # ripresa o «Parti da qui» dello stesso lavoro: la stima è quella del lavoro intero
                shift, first = sh
                fare = ("livelli", src[1], src[2], len(src[0]))
            else:
                fare = ("commenti", lines, preview, len(lines))
        self._corrente = {"clk": clk, "idx": ctl._job_raw_index, "fare": fare, "shift": int(shift), "first": int(first),
                          "intero": fare[0] == "livelli" and not shift and not first,  # 0.23.16, costi_ui
                          "stima": float(getattr(job, "seconds", 0.0) or 0.0) if mine else 0.0, "righe": len(lines),
                          "piano": None, "pronto": False, "key": self.chiave(), "nome": str(win.profile.name or "")}
        if self._timer is None:
            self._timer = QTimer(win)
            self._timer.timeout.connect(self.tick)
        self._timer.start(SALVA_MS)

    def tratti_puliti(self):
        """0.23.15: dove il lavoro appena partito incide e dove taglia, contato nelle righe pulite (senza commenti:
        quelle che il programma salva sul disco per la ripresa). -> [[da, a, categoria]] o None. Serve alla ripresa
        fatta dopo aver chiuso e riaperto il programma (vedi sorgente_salvata). Solo lettura."""
        try:
            import numpy as np

            cor, ctl = self._corrente, self.win.ctl
            if not cor or cor.get("fare") is None or getattr(ctl, "_job_origin", None) is not None:
                return None  # con le strade intorno alle zone vietate le righe mandate non sono quelle salvate
            come, a, _pv, _n = cor["fare"]
            if come == "livelli":
                tratti = [(x + cor["shift"], y + cor["shift"], c) for x, y, c in a]
            else:
                tratti = contaore.tratti_dai_commenti(a)
            idx = np.asarray(cor["idx"], dtype=np.int64)
            out = []
            for x, y, c in tratti:
                i = int(np.searchsorted(idx, max(int(x), 0), side="left"))
                j = int(np.searchsorted(idx, max(int(y), 0), side="left"))
                if j > i:
                    out.append([i, j, str(c)])
            return out or None
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: tratti da salvare")
            return None

    def sorgente_salvata(self, righe, tratti, anteprima):
        """0.23.15: la ripresa di un lavoro di cui questa finestra non ha più la stima (programma chiuso e riaperto,
        G-code da fuori): le righe del lavoro intero, i suoi tratti e la sua anteprima ricalcolata. Da chiamare
        prima di far partire la ripresa: _inizio la riconosce come la coda di questo lavoro."""
        try:
            self._sorgente = (righe, [tuple(t) for t in (tratti or [])], anteprima)
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: lavoro salvato")

    def _piano(self, cor):
        if cor["pronto"]:
            return cor["piano"]
        cor["pronto"] = True
        come, a, pv, n = cor["fare"]
        cor["fare"] = None  # le righe non servono più: non si tengono in memoria
        if come == "commenti":
            tratti = contaore.tratti_dai_commenti(a)
            if pv is None and len(a) <= MAX_RIGHE_STIMA:
                from .. import gcode_preview

                pv = gcode_preview.parse(a, profile=self.win.profile)
        else:
            tratti = a
        cor["piano"] = contaore.Piano.da_anteprima(pv, n, tratti) if pv is not None else None
        return cor["piano"]

    def _parte(self, cor, finito):
        """La parte fatta finora dal lavoro in corso (o appena finito)."""
        clk = cor["clk"]
        secondi = float(clk.active)
        piano = self._piano(cor)
        if piano is None:
            return contaore.senza_piano(secondi)
        riga = None
        if not finito:
            ctl = self.win.ctl
            p = getattr(ctl, "planner_blocks", 0)
            buf = (min(max(int(p), 15), 250) if p else RIGHE_NEL_BUFFER) + 1
            i = clk.executing(now=clk._last, buffer=buf)  # now = ultimo istante contato: l'orologio non avanza
            idx = cor["idx"]
            if i is None or idx is None or not len(idx):
                return contaore.senza_piano(secondi)  # non è ancora stata eseguita nessuna riga
            riga = int(idx[min(max(int(i), 0), len(idx) - 1)]) - cor["shift"]
        return piano.dividi(secondi, riga, cor["first"])

    def tick(self):
        """Ogni minuto, a lavoro in corso: la parte fatta finora va sul disco (se il programma si chiude male, resta)."""
        cor = self._corrente
        try:
            if cor is None or not self.win.ctl.job_active or self.win.ctl.job_clock is not cor["clk"]:
                if self._timer is not None:
                    self._timer.stop()
                return
            self.store.in_corso(cor["key"], self._parte(cor, False), cor["nome"])
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: salvataggio durante il lavoro")

    def fine(self, ok):
        """Chiamata da MainWindow._job_finished. -> i promemoria scaduti da dire (anche nessuno)."""
        try:
            return self._fine(bool(ok))
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: fine")
            return []
        finally:
            self._corrente = None
            if self._timer is not None:
                self._timer.stop()

    def _fine(self, ok):
        ctl = self.win.ctl
        clk = ctl.job_clock
        if clk is None or clk is self._contato or not self._conta():
            return []
        self._contato = clk
        cor = self._corrente
        if cor is None or cor["clk"] is not clk:
            # un lavoro partito da un'altra strada (puntini e griglie delle calibrazioni): poche righe, tutto «altro»
            righe = list(getattr(ctl, "job_lines", None) or [])
            pv = None
            if 0 < len(righe) <= MAX_RIGHE_STIMA:
                from .. import gcode_preview

                pv = gcode_preview.parse(righe, profile=self.win.profile)
            piano = contaore.Piano.da_anteprima(pv, len(righe), ()) if pv is not None else None
            secondi = float(clk.active)
            if piano is None:
                parte = contaore.senza_piano(secondi)
            else:
                fatta = None if ok or not clk.total else int(len(righe) * min(1.0, clk.done / max(1, clk.total))) - 1
                parte = piano.dividi(secondi, fatta)
            return self.store.fine_lavoro(self.chiave(), parte, ok, str(self.win.profile.name or ""))
        parte = self._parte(cor, ok)
        scaduti = self.store.fine_lavoro(cor["key"], parte, ok, cor["nome"])
        if ok and cor.get("intero"):
            # 0.23.16: tempo vero dell'ultimo lavoro intero finito, per il consuntivo della finestra dei costi. Dopo il
            # conto delle ore e protetto: niente dei costi può far saltare le ore (riesame 3, 2a). Con la stima e le
            # righe del lavoro, così la finestra lo mostra solo per lo stesso lavoro (2b)
            try:
                self.ultimo = {"key": cor["key"], "tempo": float(parte.get("lavoro") or 0.0),
                               "acceso": float(parte.get("acceso") or 0.0), "stima": float(cor.get("stima") or 0.0),
                               "righe": int(cor.get("righe") or 0), "quando": time.time()}
            except Exception:  # noqa: BLE001
                _diag.ignored("ore di lavoro: ultimo lavoro per i costi")
        return scaduti

    # ------------------------------------------------------------------ promemoria
    def testo_scaduti(self, scaduti):
        if not scaduti:
            return ""
        return tr("Promemoria di manutenzione: {0}", ", ".join(
            tr("{0} ({1} di {2})", p["nome"], contaore.ore_testo(p["passati"]), nome_conta(p["conta"]))
            for p in scaduti))

    def avvisa_prima(self):
        """Prima di un lavoro nuovo: se un promemoria è scaduto lo dice una volta («Fatto» o «Più tardi»). Non ferma
        mai l'avvio: qualunque risposta, il lavoro parte."""
        try:
            if not self.win.ctl.connected or not self._conta():
                return []  # senza macchina il lavoro non parte, e il simulatore non conta: non è il momento
            key = self.chiave()
            scaduti = self.store.scaduti(key)
            if not scaduti or os.environ.get("FLC_NO_DIALOGS"):
                return scaduti
            box = QMessageBox(self.win)
            box.setIcon(QMessageBox.Information)
            box.setWindowTitle(tr("Promemoria di manutenzione"))
            box.setText("\n".join(tr("{0}: sono passate {1} di {2} (ogni {3}).", p["nome"],
                                     contaore.ore_testo(p["passati"]), nome_conta(p["conta"]),
                                     contaore.ore_testo(p["ogni"])) for p in scaduti))
            box.setInformativeText(tr("Il lavoro parte in ogni caso. «Fatto» fa ripartire il conto da adesso; «Più "
                                      "tardi» te lo ricorda dopo un'altra ora di lavoro."))
            fatto = box.addButton(tr("Fatto"), QMessageBox.AcceptRole)
            box.addButton(tr("Più tardi"), QMessageBox.RejectRole)
            box.exec()
            for p in scaduti:
                (self.store.fatto if box.clickedButton() is fatto else self.store.piu_tardi)(key, p["id"])
            return scaduti
        except Exception:  # noqa: BLE001
            _diag.ignored("ore di lavoro: promemoria prima del lavoro")
            return []


# ======================================================================= finestra
class PromemoriaDialog(QDialog):
    """Un promemoria: che cosa fare, su quale contatore e ogni quante ore."""

    @staticmethod
    def nomi():
        return [tr("Pulizia della lente"), tr("Controllo della lente"), tr("Pulizia delle guide"),
                tr("Controllo delle cinghie"), tr("Pulizia degli specchi")]

    def __init__(self, parent, nome="", conta="incisione", ore=10.0):
        super().__init__(parent)
        self.setWindowTitle(tr("Promemoria di manutenzione"))
        f = QFormLayout(self)
        self.nome = QComboBox()
        self.nome.setEditable(True)
        self.nome.addItems(self.nomi())
        self.nome.setEditText(nome or self.nomi()[0])
        self.nome.setToolTip(tr("Scegli un nome dall'elenco o scrivine uno tuo"))
        f.addRow(tr("Che cosa fare"), self.nome)
        self.conta = QComboBox()
        for k, t in (("incisione", tr("Ore di incisione")), ("taglio", tr("Ore di taglio")),
                     ("acceso", tr("Ore di laser acceso (incisione e taglio)")), ("lavoro", tr("Ore di lavoro"))):
            self.conta.addItem(t, k)
        self.conta.setCurrentIndex(max(0, self.conta.findData(conta)))
        f.addRow(tr("Conta le"), self.conta)
        self.ore = QDoubleSpinBox()
        self.ore.setRange(0.5, 10000.0)
        self.ore.setDecimals(1)
        self.ore.setSingleStep(1.0)
        self.ore.setSuffix(" h")
        self.ore.setValue(float(ore))
        f.addRow(tr("Ricordamelo ogni"), self.ore)
        nota = QLabel(tr("Quante ore dipende dal tuo laser e da che cosa lavori: guarda il manuale del produttore."))
        nota.setWordWrap(True)
        nota.setObjectName("hint")
        f.addRow(nota)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        f.addRow(box)

    def valori(self):
        return self.nome.currentText().strip(), self.conta.currentData(), float(self.ore.value())


class ContaoreDialog(QDialog):
    """Laser → Ore, costi e manutenzione → Ore di lavoro e manutenzione. In alto i numeri, sotto i promemoria; il resto solo con «Avanzate»."""

    def __init__(self, win, ore):
        super().__init__(win)
        self.win, self.ore, self.store = win, ore, ore.store
        self.key = ore.chiave()
        self.store.macchina(self.key, str(win.profile.name or ""))
        self.setWindowTitle(tr("Ore di lavoro e manutenzione"))
        self.setMinimumWidth(660)
        v = QVBoxLayout(self)
        self.titolo = QLabel("")
        self.titolo.setObjectName("hint")
        v.addWidget(self.titolo)
        self.acceso = QLabel("")
        f = self.acceso.font()
        f.setPointSizeF(f.pointSizeF() * 2.0)
        f.setBold(True)
        self.acceso.setFont(f)
        self.acceso.setToolTip(tr("Il tempo in cui il raggio è stato acceso nei lavori: è quello che consuma il laser "
                                  "e sporca la lente. Spostamenti a vuoto e pause non contano."))
        v.addWidget(self.acceso)
        self.parti = QLabel("")
        self.parti.setToolTip(tr("Incisione: livelli in Riempimento, Riempimento offset e Immagine. Taglio: livelli "
                                 "in Linea. Altro: file G-code aperti da fuori, prove e calibrazioni."))
        v.addWidget(self.parti)
        self.lavoro = QLabel("")
        self.lavoro.setObjectName("hint")
        v.addWidget(self.lavoro)
        riga = QFrame()
        riga.setFrameShape(QFrame.HLine)
        v.addWidget(riga)
        h = QHBoxLayout()
        t = QLabel(tr("Promemoria di manutenzione"))
        ft = t.font()
        ft.setBold(True)
        t.setFont(ft)
        h.addWidget(t, 1)
        self.b_nuovo = QPushButton(tr("Aggiungi…"))
        self.b_nuovo.setToolTip(tr("Per esempio «Pulizia della lente» ogni tot ore di incisione"))
        self.b_nuovo.clicked.connect(self.nuovo)
        h.addWidget(self.b_nuovo)
        v.addLayout(h)
        self.lista_l = QGridLayout()
        self.lista_l.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self.lista_l)
        self.vuoto = QLabel(tr("Nessun promemoria. Con «Aggiungi…» il programma ti avvisa quando è ora di pulire la "
                               "lente o di fare un controllo: mai durante un lavoro, e senza mai bloccare l'avvio."))
        self.vuoto.setWordWrap(True)
        self.vuoto.setObjectName("hint")
        v.addWidget(self.vuoto)
        # ---- avanzate
        self.b_avanzate = QPushButton(tr("Avanzate"))
        self.b_avanzate.setCheckable(True)
        self.b_avanzate.toggled.connect(self._avanzate)
        self.avanzate = QWidget()
        g = QGridLayout(self.avanzate)
        g.setContentsMargins(0, 0, 0, 0)
        self.macchine = QComboBox()
        self.macchine.setToolTip(tr("Le macchine di cui ci sono ore contate (ogni profilo ha le sue)"))
        self.macchine.currentIndexChanged.connect(self._macchina_scelta)
        g.addWidget(QLabel(tr("Macchina")), 0, 0)
        g.addWidget(self.macchine, 0, 1, 1, 2)
        self.parziale = QLabel("")
        self.parziale.setWordWrap(True)
        g.addWidget(self.parziale, 1, 0, 1, 2)
        self.b_parziale = QPushButton(tr("Azzera il parziale"))
        self.b_parziale.setToolTip(tr("Il parziale riparte da zero, come il contachilometri parziale: utile per "
                                      "contare le ore di una serie di lavori. Il totale non cambia."))
        self.b_parziale.clicked.connect(self.azzera_parziale)
        g.addWidget(self.b_parziale, 1, 2)
        self.totale = QLabel("")
        self.totale.setWordWrap(True)
        g.addWidget(self.totale, 2, 0, 1, 2)
        self.b_laser = QPushButton(tr("Ho cambiato il laser…"))
        self.b_laser.setToolTip(tr("Modulo laser o tubo nuovo: le ore di «questo laser» ripartono da zero. Il totale "
                                   "della macchina resta."))
        self.b_laser.clicked.connect(self.laser_cambiato)
        g.addWidget(self.b_laser, 2, 2)
        g.addWidget(QLabel(tr("Ore già fatte prima di FreeLaserCut")), 3, 0)
        g.setColumnStretch(0, 1)
        self.iniziali = QDoubleSpinBox()
        self.iniziali.setRange(0.0, contaore.MAX_ORE)
        self.iniziali.setDecimals(1)
        self.iniziali.setSuffix(" h")
        self.iniziali.setToolTip(tr("Se questo laser ha già lavorato prima che FreeLaserCut cominciasse a contare, "
                                    "scrivi qui le ore: si sommano al laser acceso."))
        self.iniziali.editingFinished.connect(self._iniziali)
        g.addWidget(self.iniziali, 3, 1)
        self.b_csv = QPushButton(tr("Esporta in CSV…"))
        self.b_csv.clicked.connect(self.esporta)
        g.addWidget(self.b_csv, 3, 2)
        self.avanzate.setVisible(False)
        v.addWidget(self.avanzate)
        self.nota = QLabel("")
        self.nota.setWordWrap(True)
        self.nota.setObjectName("hint")
        v.addWidget(self.nota)
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.addButton(self.b_avanzate, QDialogButtonBox.ActionRole)
        self.b_costi = QPushButton(tr("Costi…"))  # 0.23.16: costo orario della macchina e preventivi
        self.b_costi.setToolTip(tr("Costi e preventivo del lavoro: costo orario della macchina, energia, usura del laser"))
        self.b_costi.clicked.connect(lambda *_: win.costs_dialog() if hasattr(win, "costs_dialog") else None)
        box.addButton(self.b_costi, QDialogButtonBox.ActionRole)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)
        v.addWidget(box)
        self._timer = QTimer(self)  # a lavoro finito i numeri si aggiornano da soli
        self._timer.timeout.connect(self.aggiorna)
        self._timer.start(2000)
        self.aggiorna()

    # ---------------------------------------------------------------- numeri
    def aggiorna(self):
        st, key = self.store, self.key
        if st.aggiorna_da_file():
            self._firma = None  # un'altra finestra del programma ha cambiato le ore
        c = st.conti(key, "laser")
        m = st.macchine.get(key) or {}
        self.titolo.setText(tr("{0} · questo laser, dal {1}", m.get("nome") or key, data_testo(c["dal"])))
        self.acceso.setText(tr("Laser acceso: {0}", contaore.ore_testo(c["acceso"])))
        parti = tr("Incisione {0}  ·  Taglio {1}  ·  Altro {2}", contaore.ore_testo(c["incisione"]),
                   contaore.ore_testo(c["taglio"]), contaore.ore_testo(c["altro"]))
        if c["iniziali"] > 0:
            parti += "  ·  " + tr("scritte a mano {0}", contaore.ore_testo(c["iniziali"]))
        self.parti.setText(parti)
        self.lavoro.setText(tr("Tempo dei lavori (senza le pause): {0}  ·  {1} lavori, {2} arrivati in fondo",
                               contaore.ore_testo(c["lavoro"]), c["lavori"], c["finiti"]))
        p = st.conti(key, "parziale")
        self.parziale.setText(tr("Parziale dal {0}: laser acceso {1} (incisione {2}, taglio {3})", data_testo(p["dal"]),
                                 contaore.ore_testo(p["acceso"]), contaore.ore_testo(p["incisione"]),
                                 contaore.ore_testo(p["taglio"])))
        t = st.conti(key, "tot")
        self.totale.setText(tr("Tutta la macchina dal {0}: laser acceso {1}, lavoro {2}", data_testo(t["dal"]),
                               contaore.ore_testo(t["acceso"]), contaore.ore_testo(t["lavoro"])))
        if not self.iniziali.hasFocus():
            self.iniziali.blockSignals(True)
            self.iniziali.setValue(float(m.get("iniziali", 0.0)) / 3600.0)
            self.iniziali.blockSignals(False)
        chiavi = st.chiavi()
        if [self.macchine.itemData(i) for i in range(self.macchine.count())] != chiavi:
            self.macchine.blockSignals(True)
            self.macchine.clear()
            for k in chiavi:
                self.macchine.addItem(st.macchine[k].get("nome") or k, k)
            self.macchine.setCurrentIndex(max(0, self.macchine.findData(key)))
            self.macchine.blockSignals(False)
        self._promemoria()
        if st.errore:
            self.nota.setText(tr("Non riesco a scrivere il file delle ore ({0}): i numeri di questa sessione "
                                 "potrebbero andare persi.", st.errore))
        elif key != self.ore.chiave():
            self.nota.setText(tr("Stai guardando un'altra macchina: i lavori di adesso vanno a «{0}».",
                                 str(self.win.profile.name or "")))
        elif self.win.ctl.connected and not self.ore._conta():
            self.nota.setText(tr("Sei collegato al simulatore: i lavori fatti con il simulatore non contano."))
        else:
            self.nota.setText("")

    def _promemoria(self):
        righe = self.store.promemoria(self.key)
        firma = [(p["id"], p["nome"], p["conta"], p["ogni"], int(p["passati"] // 60), p["fatto"]) for p in righe]
        if firma == getattr(self, "_firma", None):
            return
        self._firma = firma
        while self.lista_l.count():
            w = self.lista_l.takeAt(0).widget()
            if w is not None:
                w.hide()  # subito fuori dalla finestra: la cancellazione vera arriva al prossimo giro degli eventi
                w.setParent(None)
                w.deleteLater()
        self.righe = {}
        for r, p in enumerate(righe):
            nome = QLabel(p["nome"])
            nome.setToolTip(tr("Ogni {0} di {1}", contaore.ore_testo(p["ogni"]), nome_conta(p["conta"]))
                            + ("\n" + tr("Fatto l'ultima volta il {0}", data_testo(p["fatto"])) if p["fatto"] else ""))
            barra = QProgressBar()
            barra.setRange(0, 1000)
            barra.setValue(int(min(1.0, p["passati"] / max(p["ogni"], 1.0)) * 1000))
            barra.setTextVisible(False)
            barra.setFixedHeight(10)
            if p["scaduto"]:
                stato = QLabel(tr("da fare (passate {0})", contaore.ore_testo(p["passati"])))
                stato.setStyleSheet("color:#E8590C; font-weight:600;")
            else:
                stato = QLabel(tr("mancano {0}", contaore.ore_testo(p["mancano"])))
            fatto = QPushButton(tr("Fatto"))
            fatto.setToolTip(tr("Manutenzione fatta: il conto riparte da adesso"))
            fatto.clicked.connect(lambda _=False, i=p["id"]: self.fatto(i))
            cambia = QPushButton(tr("Cambia…"))
            cambia.clicked.connect(lambda _=False, i=p["id"]: self.cambia(i))
            togli = QPushButton(tr("Togli"))
            togli.clicked.connect(lambda _=False, i=p["id"]: self.togli(i))
            for c, w in enumerate((nome, barra, stato, fatto, cambia, togli)):
                if c != 1:  # i testi interi: a stringersi è solo la barra
                    w.setMinimumWidth(w.sizeHint().width())
                self.lista_l.addWidget(w, r, c)
            self.righe[p["id"]] = (nome, barra, stato, fatto, cambia, togli)
        self.lista_l.setColumnStretch(1, 1)
        self.lista_l.setColumnMinimumWidth(1, 80)
        self.vuoto.setVisible(not righe)
        self.b_nuovo.setEnabled(len(righe) < contaore.MAX_PROMEMORIA)
        QTimer.singleShot(0, self.adjustSize)

    # ---------------------------------------------------------------- comandi
    def nuovo(self, *_, valori=None):
        if valori is None:
            dlg = PromemoriaDialog(self)
            if dlg.exec() != QDialog.Accepted:
                return None
            valori = dlg.valori()
        pid = self.store.aggiungi_promemoria(self.key, *valori)
        self.aggiorna()
        return pid

    def cambia(self, pid, valori=None):
        p = next((q for q in self.store.promemoria(self.key) if q["id"] == pid), None)
        if p is None:
            return False
        if valori is None:
            dlg = PromemoriaDialog(self, p["nome"], p["conta"], p["ogni"] / 3600.0)
            if dlg.exec() != QDialog.Accepted:
                return False
            valori = dlg.valori()
        ok = self.store.cambia_promemoria(self.key, pid, *valori)
        self.aggiorna()
        return ok

    def fatto(self, pid):
        self.store.fatto(self.key, pid)
        self.aggiorna()

    def togli(self, pid, chiedi=True):
        if chiedi and not os.environ.get("FLC_NO_DIALOGS") and QMessageBox.question(
                self, tr("Promemoria di manutenzione"), tr("Tolgo questo promemoria?")) != QMessageBox.Yes:
            return
        self.store.togli_promemoria(self.key, pid)
        self.aggiorna()

    def azzera_parziale(self, *_):
        self.store.azzera_parziale(self.key)
        self.aggiorna()

    def laser_cambiato(self, *_, chiedi=True):
        if chiedi and not os.environ.get("FLC_NO_DIALOGS") and QMessageBox.question(
                self, tr("Ho cambiato il laser"),
                tr("Hai montato un modulo laser (o un tubo) nuovo? Le ore di «questo laser» ripartono da zero, "
                   "comprese quelle scritte a mano. Il totale della macchina e i promemoria restano.")) != QMessageBox.Yes:
            return
        self.store.laser_cambiato(self.key)
        self.aggiorna()

    def _iniziali(self):
        self.store.set_iniziali(self.key, self.iniziali.value())
        self.aggiorna()

    def esporta(self, *_, path=None):
        if path is None:
            path, _f = QFileDialog.getSaveFileName(self, tr("Esporta in CSV…"), "ore-laser.csv", "CSV (*.csv)")
        if not path:
            return False
        try:
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(self.store.csv(self.key))
        except OSError as exc:
            self.nota.setText(tr("Non riesco a scrivere il file: {0}", exc))
            return False
        return True

    def _avanzate(self, on):
        self.avanzate.setVisible(bool(on))
        self.adjustSize()

    def _macchina_scelta(self, *_):
        k = self.macchine.currentData()
        if k and k != self.key:
            self.key = k
            self._firma = None
            self.aggiorna()
