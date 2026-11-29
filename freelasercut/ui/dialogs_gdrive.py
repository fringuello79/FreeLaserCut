# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.8 (in prova): le finestre di Google Drive (File → «Apri da Google Drive…» e «Salva su Google Drive…»).

Tutto quello che parla con Google sta in freelasercut/gdrive.py e gira in un filo a parte: la finestra non si ferma
mai ad aspettare la rete. Il browser si apre dal filo della finestra. I nomi dei file che arrivano dal Drive si
mostrano sempre come testo semplice.
"""
import json
import os
import shutil
import tempfile
import threading

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
    QStyle, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .. import gdrive
from ..i18n import tr
from . import bg

TITOLO = "Google Drive"


# ====================================================================== attrezzi
class _Compito(QObject):
    finito = Signal(object, object)  # (risultato, gdrive.Errore oppure None)
    passo = Signal(object, object)


def avvia(finestra, lavoro, quando, passo=None):
    """lavoro(compito) gira in un filo a parte; quando(risultato, errore) arriva nel filo della finestra."""
    c = _Compito(finestra)
    c.finito.connect(quando)
    if passo is not None:
        c.passo.connect(passo)

    def filo():
        try:
            r, e = lavoro(c), None
        except gdrive.Errore as exc:
            r, e = None, exc
        except Exception:  # noqa: BLE001  un errore qui non deve chiudere il programma
            r, e = None, gdrive.Errore("interno")
        try:
            c.finito.emit(r, e)
        except RuntimeError:
            pass  # la finestra è stata chiusa nel frattempo

    bg.run(filo, finestra, c, name="flc-gdrive")
    return c


def avviso(finestra, testo):
    """Un messaggio alla persona. Nelle prove automatiche resta in `finestra.ultimo_avviso` e non ferma niente."""
    finestra.ultimo_avviso = testo
    if not os.environ.get("FLC_NO_DIALOGS"):
        QMessageBox.information(finestra, TITOLO, testo)


def chiedi(finestra, testo):
    finestra.ultima_domanda = testo
    if os.environ.get("FLC_NO_DIALOGS"):
        return getattr(finestra, "risposta_prova", True)
    return QMessageBox.question(finestra, TITOLO, testo) == QMessageBox.Yes


def apri_browser(url):
    """Apre l'indirizzo nel browser della persona. -> True se il sistema l'ha preso. (Le prove la sostituiscono.)"""
    return bool(QDesktopServices.openUrl(QUrl.fromEncoded(url.encode("ascii"))))


def _semplice(lab, a_capo=True):
    lab.setTextFormat(Qt.PlainText)
    lab.setWordWrap(a_capo)
    return lab


def _grandezza(n):
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    return f"{max(1, round(n / 1024))} kB" if n else ""


def _data(testo):
    """La data di Google (2026-11-29T16:20:11.000Z) nell'ora di questo computer, corta. Se non si capisce, com'è."""
    from PySide6.QtCore import QDateTime, QLocale

    d = QDateTime.fromString(testo, Qt.ISODateWithMs)
    if not d.isValid():
        d = QDateTime.fromString(testo, Qt.ISODate)
    return QLocale().toString(d.toLocalTime(), QLocale.ShortFormat) if d.isValid() else testo[:16]


def salva_copia(doc, percorso):
    """Scrive il progetto in `percorso` senza cambiare il file a cui il progetto è legato."""
    prima = doc.path
    try:
        doc.save(percorso)
    finally:
        doc.path = prima


# ====================================================================== base: collegamento dentro la finestra
class _Finestra(QDialog):
    """Una finestra di Google Drive. Finché il Drive non è collegato mostra solo la parte «Collega»; poi il
    contenuto. `scegli`: stato della richiesta di scelta dei file con il selettore di Google."""

    def __init__(self, win, titolo):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(titolo)
        self.setMinimumWidth(520)
        self._chiusa = False
        self._acc = None       # richiesta di permesso in corso
        self._annulla = None   # threading.Event della richiesta o del lavoro in corso
        self.occupata = False
        self.ultimo_avviso = ""
        self.indirizzo = ""    # l'indirizzo della richiesta in corso, per «Copia l'indirizzo»
        lay = QVBoxLayout(self)

        # --- parte «Collega»
        self.p_collega = QWidget()
        v = QVBoxLayout(self.p_collega)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(_semplice(QLabel(tr(
            "Collega il tuo Google Drive per aprire e salvare i file da qui. Si apre il browser sulla pagina di "
            "Google: accetti lì, e FreeLaserCut non vede mai la tua password.\n\n"
            "FreeLaserCut vede solo i file che crea lui o che scegli tu, non il resto del tuo Drive. Il collegamento "
            "resta su questo computer e lo togli quando vuoi con «Scollega»."))))
        self.l_nonattivo = _semplice(QLabel(gdrive.testo_errore("non_configurato")))
        v.addWidget(self.l_nonattivo)
        r = QHBoxLayout()
        self.b_collega = QPushButton(tr("Collega Google Drive"))
        self.b_collega.clicked.connect(lambda: self.collega())
        self.b_copia = QPushButton(tr("Copia l'indirizzo"))
        self.b_copia.setToolTip(tr("Se il browser non si apre, copia l'indirizzo e incollalo tu nel browser"))
        self.b_copia.clicked.connect(self.copia_indirizzo)
        self.b_client = QPushButton(tr("Carica il file del client…"))
        self.b_client.clicked.connect(lambda: self.carica_client())
        for b in (self.b_collega, self.b_client):
            r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        lay.addWidget(self.p_collega)

        # --- contenuto (lo riempie la finestra vera)
        self.p_dentro = QWidget()
        self.dentro = QVBoxLayout(self.p_dentro)
        self.dentro.setContentsMargins(0, 0, 0, 0)
        r = QHBoxLayout()
        self.l_account = _semplice(QLabel(""), a_capo=False)
        self.b_scollega = QPushButton(tr("Scollega"))
        self.b_scollega.setToolTip(tr("Toglie il collegamento con Google Drive da questo computer"))
        self.b_scollega.clicked.connect(lambda: self.scollega())
        r.addWidget(self.l_account, 1)
        r.addWidget(self.b_scollega)
        self.dentro.addLayout(r)
        lay.addWidget(self.p_dentro, 1)

        # --- in basso: stato, avanzamento, pulsanti
        self.stato = _semplice(QLabel(""))
        lay.addWidget(self.stato)
        self.barra = QProgressBar()
        self.barra.setVisible(False)
        lay.addWidget(self.barra)
        self.pulsanti = QHBoxLayout()
        self.pulsanti.addStretch(1)
        self.b_annulla = QPushButton(tr("Annulla"))
        self.b_annulla.clicked.connect(self.annulla)
        self.b_chiudi = QPushButton(tr("Chiudi"))
        self.b_chiudi.clicked.connect(self.reject)
        for b in (self.b_copia, self.b_annulla, self.b_chiudi):  # «Copia l'indirizzo» serve anche per il selettore
            self.pulsanti.addWidget(b)
        lay.addLayout(self.pulsanti)

    # ---- stato della finestra
    def aggiorna(self):
        """Mostra la parte giusta (collega / contenuto) e accende i pulsanti che si possono usare adesso."""
        from .. import admin

        dentro = gdrive.collegato()
        attivo = gdrive.configurato()
        self.p_collega.setVisible(not dentro)
        self.p_dentro.setVisible(dentro)
        self.l_nonattivo.setVisible(not attivo)
        self.b_collega.setEnabled(attivo and not self.occupata)
        self.b_copia.setVisible(bool(self.indirizzo) and self._acc is not None)
        # finché il programma non ha tutto il client (ID e, se Google lo vuole, segreto), chi ha le funzioni in prova
        # può caricare il file scaricato da Google
        self.b_client.setVisible(not dentro and not (gdrive.CLIENT_ID and gdrive.CLIENT_SECRET)
                                 and admin.unlocked(self.win.qs))
        self.b_client.setEnabled(not self.occupata)
        a = gdrive.account()
        self.l_account.setText(tr("Collegato come {0}", a.get("email") or a.get("nome") or "Google Drive") if dentro else "")
        self.b_scollega.setEnabled(not self.occupata)
        self.b_annulla.setVisible(self.occupata)
        self.accendi(dentro and not self.occupata)

    def accendi(self, si):
        """Da ridefinire: accende o spegne i comandi del contenuto."""

    def collegata(self):
        """Da ridefinire: il Drive è appena stato collegato (o era già collegato all'apertura)."""

    def lavora(self, testo, occupata=True):
        self.occupata = occupata
        self.stato.setText(testo)
        if not occupata:
            self.barra.setVisible(False)
            self._annulla = None
        self.aggiorna()

    def avanza(self, fatti, totale):
        self.barra.setVisible(True)
        self.barra.setRange(0, 1000 if totale else 0)
        if totale:
            self.barra.setValue(min(1000, int(1000 * fatti / totale)))

    def errore(self, exc):
        """Mostra l'errore; se il collegamento non vale più torna alla parte «Collega»."""
        testo = gdrive.testo_errore(exc.codice)
        if getattr(exc, "dettaglio", ""):  # le parole di Google, per capire un errore che il programma non spiega
            testo += f"\n({exc.dettaglio})"
        self.lavora("" if exc.codice == "annullato" else testo, occupata=False)
        if exc.codice != "annullato":
            avviso(self, testo)

    # ---- collegare e scollegare
    def carica_client(self, percorso=None):
        if not percorso:
            percorso, _ = QFileDialog.getOpenFileName(self, tr("Carica il file del client…"), os.path.expanduser("~"),
                                                      "JSON (*.json)")
        if not percorso:
            return False
        try:
            gdrive.importa_client(percorso)
        except gdrive.Errore as exc:
            avviso(self, gdrive.testo_errore(exc.codice))
            return False
        self.aggiorna()
        return True

    def copia_indirizzo(self):
        if self.indirizzo:
            QApplication.clipboard().setText(self.indirizzo)
            self.stato.setText(tr("Indirizzo copiato: incollalo nel browser."))

    def collega(self, scegli=False, cartelle=False, dopo=None):
        """Chiede il permesso nel browser. scegli=True: nella stessa pagina la persona sceglie anche dei file;
        cartelle=True: sceglie una cartella. dopo(esito): che cosa fare a collegamento riuscito (senza, si mostra
        il contenuto)."""
        if self.occupata:
            return False
        try:
            acc = gdrive.Accesso(scegli, cartelle)
        except gdrive.Errore as exc:
            self.errore(exc)
            return False
        self._acc, self.indirizzo = acc, acc.url
        self._annulla = annulla = threading.Event()
        aperto = False
        try:
            aperto = bool(apri_browser(acc.url))
        except Exception:  # noqa: BLE001
            aperto = False
        self.lavora(tr("Continua nel browser: accetta nella pagina di Google, poi torna qui.") if aperto
                    else gdrive.testo_errore("browser"))

        def fine(r, e):
            if self._chiusa:
                return
            self._acc, self.indirizzo = None, ""
            if e is not None:
                return self.errore(e)
            self.lavora("", occupata=False)
            if r["cambiato"]:
                avviso(self, tr("Ora sei collegato come {0}.", r["account"].get("email") or r["account"].get("nome") or "?"))
            (dopo or (lambda _r: self.collegata()))(r)

        avvia(self, lambda _c: gdrive.completa(acc, annulla), fine)
        return True

    def scollega(self):
        if self.occupata or not chiedi(self, tr("Togliere il collegamento con Google Drive da questo computer? I file "
                                                "sul Drive restano dove sono.")):
            return False
        self.lavora(tr("Tolgo il collegamento…"))

        def fine(confermato, e):
            if self._chiusa:
                return
            self.lavora("", occupata=False)
            if e is not None or not confermato:
                avviso(self, tr("Il collegamento è stato tolto da questo computer, ma Google non ha confermato: se vuoi "
                                "puoi toglierlo anche dal tuo account Google, alla voce delle app con accesso."))
            self.scollegata()

        avvia(self, lambda _c: gdrive.scollega(), fine)
        return True

    def scollegata(self):
        """Da ridefinire: il collegamento è appena stato tolto."""

    def annulla(self):
        if self._annulla is not None:
            self._annulla.set()

    def done(self, r):
        self._chiusa = True
        self.annulla()
        if self._acc is not None:
            self._acc.chiudi()
        super().done(r)


# ====================================================================== aprire un file scaricato
def apri_progetto(win, percorso, scheda):
    """Apre come progetto il file scaricato. Il progetto non è legato a un file del disco: ricorda il file del Drive
    da cui viene, così «Salva» lo aggiorna lì. -> True se aperto."""
    from ..core import variables
    from ..core.document import Document

    lbrn_file = percorso.lower().endswith((".lbrn2", ".lbrn"))
    prima = variables.to_dict()
    try:
        if lbrn_file:
            from ..core import lbrn

            doc, _avvisi = lbrn.load(percorso)
            doc.from_frame()
        else:
            doc = Document.load(percorso)
    except Exception:  # noqa: BLE001  non è un progetto, o è rovinato
        variables.from_dict(prima)  # il caricamento può aver già cambiato le variabili del progetto aperto
        avviso(win, tr("Non riesco ad aprire «{0}»: non è un progetto che FreeLaserCut sa leggere.", scheda["nome"]))
        return False
    doc.path = None
    doc.name = os.path.splitext(scheda["nome"])[0] or tr("Senza titolo")
    doc.name_auto = False
    if not lbrn_file:
        doc.drive = {"id": scheda["id"], "nome": scheda["nome"], "cartella": (scheda.get("cartelle") or [None])[0]}
    win.editor.set_document(doc)
    win.editor.dirty = lbrn_file  # un progetto di un altro programma diventa un progetto nuovo, ancora da salvare
    win._update_title()
    win.canvas.fit_bed()
    win.statusBar().showMessage(tr("Aperto da Google Drive: {0}", scheda["nome"]), 6000)
    return True


# ====================================================================== la finestra con le cartelle
QS_PERCORSO = "gdrive/percorso"  # l'ultima cartella usata: [[id, nome], …] dalla radice in giù (niente di riservato)


class DriveDialog(_Finestra):
    """«Apri da Google Drive» e «Salva su Google Drive»: la stessa finestra. A sinistra le cartelle (quella di
    FreeLaserCut e quelle che la persona ha collegato), a destra il contenuto della cartella scelta."""

    def __init__(self, win, modo):
        super().__init__(win, tr("Salva su Google Drive") if modo == "salva" else tr("Apri da Google Drive"))
        self.modo = modo
        self.setMinimumSize(720, 460)
        self.radici = []       # [{"id", "nome", "predefinita"}]
        self.percorso = []     # [(id, nome), …] dalla radice alla cartella mostrata
        self.sotto, self.file = [], []  # contenuto della cartella mostrata: sottocartelle, file
        self.aperti = 0        # quanti file sono entrati nel programma (per le prove)
        self.salvato = None    # {"id", "nome", "nuovo", "cartella"} a salvataggio riuscito
        self._nodi = {}        # id della cartella -> voce dell'albero

        corpo = QHBoxLayout()
        sinistra = QVBoxLayout()
        sinistra.addWidget(QLabel(tr("Le tue cartelle")))
        self.albero = QTreeWidget()
        self.albero.setHeaderHidden(True)
        self.albero.setFixedWidth(220)
        self.albero.itemClicked.connect(lambda it, _c: self.vai(json.loads(it.data(0, Qt.UserRole))))
        sinistra.addWidget(self.albero, 1)
        self.b_collega_cartella = QPushButton(tr("Collega una cartella del Drive…"))
        self.b_collega_cartella.setToolTip(tr("Scegli una cartella del tuo Drive con la finestra di Google: resta "
                                              "in questo elenco e ci puoi salvare senza ripassare dal browser"))
        self.b_collega_cartella.clicked.connect(lambda: self.collega_cartella())
        self.b_togli = QPushButton(tr("Togli dall'elenco"))
        self.b_togli.setToolTip(tr("Toglie la cartella da questo elenco. Sul Drive non cambia niente"))
        self.b_togli.clicked.connect(lambda: self.togli_cartella())
        sinistra.addWidget(self.b_collega_cartella)
        sinistra.addWidget(self.b_togli)
        corpo.addLayout(sinistra)

        destra = QVBoxLayout()
        r = QHBoxLayout()
        self.b_su = QPushButton("↑")
        self.b_su.setFixedWidth(32)
        self.b_su.setToolTip(tr("Alla cartella sopra"))
        self.b_su.clicked.connect(lambda: self.su())
        self.l_percorso = _semplice(QLabel(""), a_capo=False)
        self.b_nuova = QPushButton(tr("Nuova cartella…"))
        self.b_nuova.clicked.connect(lambda: self.nuova_cartella())
        self.b_aggiorna = QPushButton(tr("Aggiorna"))
        self.b_aggiorna.clicked.connect(lambda: self.vai(self.percorso))
        r.addWidget(self.b_su)
        r.addWidget(self.l_percorso, 1)
        r.addWidget(self.b_nuova)
        r.addWidget(self.b_aggiorna)
        destra.addLayout(r)
        self.lista = QTreeWidget()
        self.lista.setRootIsDecorated(False)
        self.lista.setHeaderLabels([tr("Nome"), tr("Modificato"), tr("Grandezza")])
        self.lista.setColumnWidth(0, 280)
        self.lista.setColumnWidth(1, 120)
        self.lista.itemDoubleClicked.connect(lambda it, _c: self.doppio_clic(it))
        self.lista.itemSelectionChanged.connect(self._scelta)
        destra.addWidget(self.lista, 1)
        self.l_nota = _semplice(QLabel(tr(
            "Qui vedi le cartelle e i file che FreeLaserCut ha salvato. Un file messo sul Drive in un altro modo non "
            "compare: Google non lo mostra finché non lo indichi tu.")))
        destra.addWidget(self.l_nota)
        corpo.addLayout(destra, 1)
        self.dentro.addLayout(corpo, 1)

        if modo == "salva":
            doc = win.editor.doc
            rif = getattr(doc, "drive", None)
            r = QHBoxLayout()
            r.addWidget(QLabel(tr("Nome:")))
            self.nome = QLineEdit(os.path.splitext(rif["nome"])[0] if rif else (win.project_stem() or tr("progetto")))
            self.nome.setMaxLength(gdrive.MAX_NOME)
            r.addWidget(self.nome, 1)
            r.addWidget(QLabel(".flcut"))
            self.dentro.addLayout(r)
            self.b_salva = QPushButton(tr("Salva"))
            self.b_salva.setDefault(True)
            self.b_salva.clicked.connect(lambda: self.salva())
            self.pulsanti.insertWidget(0, self.b_salva)
        else:
            self.b_apri = QPushButton(tr("Apri"))
            self.b_apri.setDefault(True)
            self.b_apri.clicked.connect(lambda: self.apri())
            self.b_scegli = QPushButton(tr("Scegli altri file sul Drive…"))
            self.b_scegli.setToolTip(tr("Per un file che non vedi nell'elenco: apre nel browser la finestra di "
                                        "Google, scegli i file e torni qui"))
            self.b_scegli.clicked.connect(lambda: self.scegli())
            self.pulsanti.insertWidget(0, self.b_apri)
            self.pulsanti.insertWidget(1, self.b_scegli)
        self.aggiorna()
        if gdrive.collegato():
            self.carica_radici()

    # ---- stato
    def corrente(self):
        """(id, nome) della cartella mostrata, o None."""
        return tuple(self.percorso[-1]) if self.percorso else None

    def _radice(self, cartella_id):
        return next((x for x in self.radici if x["id"] == cartella_id), None)

    def _scelta(self):
        if self.modo == "salva":
            s = self._file_scelto()
            if s is not None and gdrive.tipo_file(s["nome"]) == "progetto":
                self.nome.setText(os.path.splitext(s["nome"])[0])  # un clic su un progetto: si salva sopra quello
        self.aggiorna()

    def _file_scelto(self):
        it = self.lista.currentItem()
        if it is None or it.data(0, Qt.UserRole) != "f":
            return None
        return next((s for s in self.file if s["id"] == it.data(0, Qt.UserRole + 1)), None)

    def accendi(self, si):
        qui = si and bool(self.percorso)
        radice = self._radice(self.percorso[0][0]) if self.percorso else None
        for b in (self.albero, self.lista, self.b_collega_cartella):
            b.setEnabled(si)
        for b in (self.b_nuova, self.b_aggiorna):
            b.setEnabled(qui)
        self.b_su.setEnabled(qui and len(self.percorso) > 1)
        self.b_togli.setEnabled(qui and radice is not None and not radice["predefinita"])
        if self.modo == "salva":
            self.b_salva.setEnabled(qui)
            self.nome.setEnabled(si)
        else:
            self.b_apri.setEnabled(si and self.lista.currentItem() is not None)
            self.b_scegli.setEnabled(si)

    def collegata(self):
        self.aggiorna()
        self.carica_radici()

    def scollegata(self):
        self.radici, self.percorso, self.sotto, self.file, self._nodi = [], [], [], [], {}
        self.albero.clear()
        self.lista.clear()
        self.l_percorso.setText("")
        self.aggiorna()

    # ---- cartelle
    def carica_radici(self, poi=None):
        """Legge l'elenco delle cartelle di partenza, poi mostra `poi` (un percorso) o l'ultima cartella usata."""
        if self.occupata or not gdrive.collegato():
            return False
        self.lavora(tr("Leggo le cartelle dal Drive…"))

        def fine(r, e):
            if self._chiusa:
                return
            if e is not None:
                return self.errore(e)
            self.radici = r
            vive = {x["id"] for x in r}
            for k in reversed(range(self.albero.topLevelItemCount())):  # le cartelle tolte dall'elenco spariscono;
                if json.loads(self.albero.topLevelItem(k).data(0, Qt.UserRole))[0][0] not in vive:
                    self.albero.takeTopLevelItem(k)  # quelle già visitate restano aperte come sono
            self._rileggi_nodi()
            for x in r:
                self._nodo(None, [(x["id"], x["nome"])])
            self.lavora("", occupata=False)
            dove = poi or self._ultimo()
            if not dove or self._radice(dove[0][0]) is None:
                dove = [(r[0]["id"], r[0]["nome"])]
            self.vai(dove)

        avvia(self, lambda _c: gdrive.radici(), fine)
        return True

    def _ultimo(self):
        try:
            p = json.loads(self.win.qs.value(QS_PERCORSO, "") or "[]")
            return [(str(a), str(b)) for a, b in p][:30]
        except (ValueError, TypeError):
            return []

    def _nodo(self, genitore, percorso):
        """La voce dell'albero per l'ultima cartella di `percorso` (creata se manca)."""
        cid, nome = percorso[-1]
        it = self._nodi.get(cid)
        if it is None:
            it = QTreeWidgetItem([nome])
            it.setIcon(0, self.style().standardIcon(QStyle.SP_DirIcon))
            it.setData(0, Qt.UserRole, json.dumps([list(x) for x in percorso]))
            (genitore.addChild if genitore is not None else self.albero.addTopLevelItem)(it)
            self._nodi[cid] = it
        return it

    def _rileggi_nodi(self):
        """Rifà l'indice delle voci dell'albero da quello che c'è davvero nell'albero."""
        self._nodi = {}

        def giu(it):
            self._nodi[json.loads(it.data(0, Qt.UserRole))[-1][0]] = it
            for k in range(it.childCount()):
                giu(it.child(k))

        for k in range(self.albero.topLevelItemCount()):
            giu(self.albero.topLevelItem(k))

    def vai(self, percorso):
        """Mostra il contenuto di una cartella. Se non c'è più si torna alla cartella di FreeLaserCut."""
        percorso = [tuple(x) for x in percorso]
        if self.occupata or not percorso:
            return False
        self.lavora(tr("Leggo la cartella…"))
        cid = percorso[-1][0]

        def fine(r, e):
            if self._chiusa:
                return
            if e is not None:
                self.errore(e)
                if e.codice == "non_trovato" and self.radici and percorso != [(self.radici[0]["id"], self.radici[0]["nome"])]:
                    self.vai([(self.radici[0]["id"], self.radici[0]["nome"])])
                return
            self.percorso = percorso
            self.sotto, self.file = r
            self.win.qs.setValue(QS_PERCORSO, json.dumps([list(x) for x in percorso]))
            nodo = None
            for i in range(len(percorso)):  # l'albero impara le cartelle man mano che si visitano
                nodo = self._nodo(nodo, percorso[:i + 1])
            ci_sono = {s["id"] for s in self.sotto}
            for k in reversed(range(nodo.childCount())):  # le sottocartelle che sul Drive non ci sono più
                if json.loads(nodo.child(k).data(0, Qt.UserRole))[-1][0] not in ci_sono:
                    nodo.takeChild(k)
            self._rileggi_nodi()
            for s in self.sotto:
                self._nodo(nodo, percorso + [(s["id"], s["nome"])])
            nodo.setExpanded(True)
            self.albero.setCurrentItem(nodo)
            self.l_percorso.setText("  ›  ".join(n for _i, n in percorso))
            self.lista.clear()
            for s in self.sotto:
                it = QTreeWidgetItem([s["nome"], _data(s["modificato"]), ""])
                it.setIcon(0, self.style().standardIcon(QStyle.SP_DirIcon))
                it.setData(0, Qt.UserRole, "c")
                it.setData(0, Qt.UserRole + 1, s["id"])
                self.lista.addTopLevelItem(it)
            for s in self.file:
                it = QTreeWidgetItem([s["nome"], _data(s["modificato"]), _grandezza(s["grandezza"])])
                it.setIcon(0, self.style().standardIcon(QStyle.SP_FileIcon))
                it.setData(0, Qt.UserRole, "f")
                it.setData(0, Qt.UserRole + 1, s["id"])
                self.lista.addTopLevelItem(it)
            self.lavora("" if (self.sotto or self.file) else tr("Questa cartella è vuota."), occupata=False)

        avvia(self, lambda _c: gdrive.contenuto(cid), fine)
        return True

    def su(self):
        return self.vai(self.percorso[:-1]) if len(self.percorso) > 1 else False

    def doppio_clic(self, it):
        if it.data(0, Qt.UserRole) == "c":
            s = next((x for x in self.sotto if x["id"] == it.data(0, Qt.UserRole + 1)), None)
            return self.vai(self.percorso + [(s["id"], s["nome"])]) if s else False
        return self.salva() if self.modo == "salva" else self.apri()

    def nuova_cartella(self, nome=None):
        if self.occupata or not self.percorso:
            return False
        if nome is None:
            from PySide6.QtWidgets import QInputDialog

            nome, ok = QInputDialog.getText(self, tr("Nuova cartella"), tr("Nome della cartella:"))
            if not ok:
                return False
        try:
            nome = gdrive.nome_cartella(nome)
        except gdrive.Errore as exc:
            avviso(self, gdrive.testo_errore(exc.codice))
            return False
        if any(s["nome"].casefold() == nome.casefold() for s in self.sotto):
            avviso(self, tr("Qui c'è già una cartella «{0}».", nome))
            return False
        qui = list(self.percorso)
        self.lavora(tr("Creo la cartella…"))

        def fine(r, e):
            if self._chiusa:
                return
            if e is not None:
                return self.errore(e)
            self.lavora("", occupata=False)
            self.vai(qui + [(r["id"], r["nome"])])  # si entra nella cartella nuova: di solito è lì che si vuole salvare

        avvia(self, lambda _c: gdrive.nuova_cartella(nome, qui[-1][0]), fine)
        return True

    def collega_cartella(self):
        """La finestra di Google nel browser, per scegliere una cartella del Drive da tenere in elenco."""
        def dopo(r):
            self.aggiorna()
            if not r["file_ids"]:
                self.lavora(tr("Nessuna cartella scelta."), occupata=False)
                return
            self.lavora(tr("Collego la cartella…"))

            def fine(esito, e):
                if self._chiusa:
                    return
                if e is not None:
                    return self.errore(e)
                self.lavora("", occupata=False)
                aggiunte, scartate = esito
                for nome, motivo in scartate:
                    avviso(self, tr("«{0}» è un file, non una cartella: non l'ho messa in elenco.", nome) if motivo == "file"
                           else tr("Nella cartella «{0}» non hai il permesso di salvare: non l'ho messa in elenco.", nome))
                self.carica_radici([(aggiunte[-1]["id"], aggiunte[-1]["nome"])] if aggiunte else list(self.percorso))

            avvia(self, lambda _c: gdrive.collega_cartelle(r["file_ids"]), fine)

        return self.collega(cartelle=True, dopo=dopo)

    def togli_cartella(self):
        radice = self._radice(self.percorso[0][0]) if self.percorso else None
        if self.occupata or radice is None or radice["predefinita"]:
            return False
        if not chiedi(self, tr("Togliere «{0}» da questo elenco? Sul Drive la cartella e i suoi file restano dove sono.",
                               radice["nome"])):
            return False
        gdrive.scollega_cartella(radice["id"])
        return self.carica_radici([(self.radici[0]["id"], self.radici[0]["nome"])])

    # ---- aprire
    def apri(self):
        it = self.lista.currentItem()
        if it is None or self.occupata:
            return False
        if it.data(0, Qt.UserRole) == "c":
            return self.doppio_clic(it)
        s = self._file_scelto()
        return self.prendi([s["id"]], [s["nome"]]) if s else False

    def scegli(self):
        """Il selettore di Google nel browser: al ritorno i file scelti si aprono."""
        def dopo(r):
            self.aggiorna()
            if not r["file_ids"]:
                self.lavora(tr("Nessun file scelto."), occupata=False)
                return
            self.prendi(r["file_ids"], None)

        return self.collega(scegli=True, dopo=dopo)

    def prendi(self, ids, nomi):
        """Scarica i file e li fa entrare nel programma: un progetto si apre (uno solo, il primo), i disegni e le
        foto si importano nel progetto aperto. nomi (se si conoscono già) serve per chiedere prima di scaricare."""
        if self.occupata:
            return False
        if nomi and any(gdrive.tipo_file(n) == "progetto" for n in nomi) and not self.win._confirm_discard():
            return False
        cartella = tempfile.mkdtemp(prefix="flc-drive-")
        self._annulla = annulla = threading.Event()
        self.lavora(tr("Scarico dal Drive…"))

        def lavoro(c):
            presi = []
            for i in ids:
                presi.append(gdrive.scarica(i, cartella, lambda f, t: c.passo.emit(f, t), annulla))
                if gdrive.tipo_file(presi[-1][1]["nome"]) == "progetto":
                    return presi[-1:]  # un progetto: si apre quello e basta
            return presi

        def fine(presi, e):
            try:
                if self._chiusa:
                    return
                if e is not None:
                    return self.errore(e)
                self.lavora("", occupata=False)
                self.porta_dentro(presi, chiesto=bool(nomi))
            finally:
                shutil.rmtree(cartella, ignore_errors=True)

        avvia(self, lavoro, fine, self.avanza)
        return True

    def porta_dentro(self, presi, chiesto):
        if not presi:
            return
        percorso, scheda = presi[0]
        if gdrive.tipo_file(scheda["nome"]) == "progetto":
            if not chiesto and not self.win._confirm_discard():
                return
            if apri_progetto(self.win, percorso, scheda):
                self.aperti += 1
                self.accept()
            return
        prima = len(self.win.editor.doc.all_shapes())
        self.win.import_files([p for p, _s in presi])
        if len(self.win.editor.doc.all_shapes()) > prima:
            self.aperti += len(presi)
            self.win.statusBar().showMessage(tr("Importato da Google Drive: {0}", ", ".join(s["nome"] for _p, s in presi)), 6000)
            self.accept()

    # ---- salvare
    def salva(self):
        if self.modo != "salva" or self.occupata or not gdrive.collegato() or not self.percorso:
            return False
        doc = self.win.editor.doc
        nome = gdrive.nome_progetto(self.nome.text())
        qui = self.percorso[-1][0]
        rif = getattr(doc, "drive", None)
        # il file da cui viene il progetto si aggiorna se nome e cartella sono ancora quelli
        stesso = rif["id"] if rif and rif.get("cartella") == qui and gdrive.nome_progetto(rif["nome"]) == nome else None
        cartella = tempfile.mkdtemp(prefix="flc-drive-")
        percorso = os.path.join(cartella, "progetto.flcut")
        try:
            salva_copia(doc, percorso)
        except Exception as exc:  # noqa: BLE001
            shutil.rmtree(cartella, ignore_errors=True)
            avviso(self, tr("Impossibile salvare:\n{0}", exc))
            return False
        self._annulla = annulla = threading.Event()
        self.lavora(tr("Salvo sul Drive…"))

        def manda(c, file_id):
            return gdrive.salva(percorso, nome, file_id, lambda f, t: c.passo.emit(f, t), annulla, cartella_id=qui)

        def lavoro(c):
            if stesso:
                return manda(c, stesso)
            gia = gdrive.trova_in_cartella(nome, qui)
            return ("esiste", gia) if gia else manda(c, None)

        def fine(r, e):
            if self._chiusa:
                return shutil.rmtree(cartella, ignore_errors=True)
            if e is None and isinstance(r, tuple):  # c'è già un file con questo nome: si chiede, poi si sostituisce
                self.lavora("", occupata=False)
                if not chiedi(self, tr("In questa cartella c'è già «{0}». Sostituirlo?", nome)):
                    return shutil.rmtree(cartella, ignore_errors=True)
                self._annulla = threading.Event()
                self.lavora(tr("Salvo sul Drive…"))
                gia = r[1]["id"]
                return avvia(self, lambda c: manda(c, gia), fine, self.avanza)
            shutil.rmtree(cartella, ignore_errors=True)
            if e is not None:
                return self.errore(e)
            self.lavora("", occupata=False)
            self.salvato = r
            salvato_sul_drive(self.win, doc, r, qui)
            self.accept()

        avvia(self, lavoro, fine, self.avanza)
        return True


def salvato_sul_drive(win, doc, r, cartella_id=None):
    """Dopo un salvataggio riuscito: il progetto ricorda il suo file del Drive; se non ha un file sul disco prende
    quel nome e risulta salvato."""
    if win.editor.doc is doc:
        prima = getattr(doc, "drive", None) or {}
        doc.drive = {"id": r["id"], "nome": r["nome"], "cartella": r.get("cartella") or cartella_id or prima.get("cartella")}
        if not doc.path:
            doc.name = os.path.splitext(r["nome"])[0]
            doc.name_auto = False
            win.editor.dirty = False
        win._update_title()
    win.statusBar().showMessage(tr("Salvato su Google Drive: {0}", r["nome"]), 6000)


# ====================================================================== «Salva» per un progetto che vive sul Drive
class _Attesa(QDialog):
    """Una finestrella che resta finché il salvataggio sul Drive non è finito, con «Annulla»."""

    def __init__(self, win, testo):
        super().__init__(win)
        self.setWindowTitle(TITOLO)
        self.fermo = threading.Event()
        self.esito = None  # (risultato, errore) quando è finito
        lay = QVBoxLayout(self)
        lay.addWidget(_semplice(QLabel(testo)))
        self.barra = QProgressBar()
        self.barra.setRange(0, 0)
        lay.addWidget(self.barra)
        b = QPushButton(tr("Annulla"))
        b.clicked.connect(self.fermo.set)
        lay.addWidget(b, 0, Qt.AlignRight)

    def avanza(self, fatti, totale):
        self.barra.setRange(0, 1000 if totale else 0)
        if totale:
            self.barra.setValue(min(1000, int(1000 * fatti / totale)))

    def finito(self, r, e):
        self.esito = (r, e)
        self.accept()

    def reject(self):  # la chiusura della finestrella vale come «Annulla»: si aspetta comunque la fine
        self.fermo.set()


def salva_diretto(win):
    """«Salva» (Ctrl+S) per un progetto aperto dal Drive o già salvato lì, senza un file sul disco: aggiorna quel
    file del Drive. Si aspetta la fine, perché chi chiama deve sapere se il lavoro è al sicuro. -> True se salvato."""
    import time

    doc = win.editor.doc
    rif = doc.drive

    def non_riuscito(testo):
        win.ultimo_avviso = testo
        if not os.environ.get("FLC_NO_DIALOGS"):
            QMessageBox.warning(win, TITOLO, testo)
        return False

    resto = tr("Il progetto non è stato salvato. Per non perdere il lavoro puoi usare «Salva con nome…» e tenerlo sul disco.")
    if not gdrive.collegato():
        return non_riuscito(gdrive.testo_errore("non_collegato") + "\n" + resto)
    cartella = tempfile.mkdtemp(prefix="flc-drive-")
    percorso = os.path.join(cartella, "progetto.flcut")
    try:
        try:
            salva_copia(doc, percorso)
        except Exception as exc:  # noqa: BLE001
            return non_riuscito(tr("Impossibile salvare:\n{0}", exc))
        att = _Attesa(win, tr("Salvo sul Drive…"))
        avvia(att, lambda c: gdrive.salva(percorso, rif["nome"], rif["id"], lambda f, t: c.passo.emit(f, t), att.fermo,
                                         cartella_id=rif.get("cartella")), att.finito, att.avanza)
        if os.environ.get("FLC_NO_DIALOGS"):
            fine = time.time() + 120
            while att.esito is None and time.time() < fine:
                QApplication.processEvents()
                time.sleep(0.005)
        else:
            att.exec()
        r, e = att.esito or (None, gdrive.Errore("tempo"))
    finally:
        shutil.rmtree(cartella, ignore_errors=True)
    if e is not None:
        if e.codice == "annullato":
            win.statusBar().showMessage(gdrive.testo_errore("annullato"), 4000)
            return False
        testo = gdrive.testo_errore(e.codice)
        if getattr(e, "dettaglio", ""):
            testo += f"\n({e.dettaglio})"
        return non_riuscito(testo + "\n" + resto)
    salvato_sul_drive(win, doc, r)
    return True


# ====================================================================== comandi del menu File
def comando_apri(win):
    """File → Apri da Google Drive. -> la finestra (per le prove)."""
    dlg = DriveDialog(win, "apri")
    if not os.environ.get("FLC_NO_DIALOGS"):
        dlg.exec()
    return dlg


def comando_salva(win):
    """File → Salva su Google Drive. -> la finestra (per le prove), o None se non c'è niente da salvare."""
    if not [s for s in win.editor.doc.all_shapes() if not s.hidden]:
        win.ultimo_avviso = gdrive.testo_errore("vuoto")
        if not os.environ.get("FLC_NO_DIALOGS"):
            QMessageBox.information(win, TITOLO, win.ultimo_avviso)
        return None
    dlg = DriveDialog(win, "salva")
    if not os.environ.get("FLC_NO_DIALOGS"):
        dlg.exec()
    return dlg
