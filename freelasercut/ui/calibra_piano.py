# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""«Calibra la telecamera del piano…» (0.23.19): una finestra sola con tutti i modi, dal più semplice al più preciso.

Da sola (la testa si muove e la telecamera la segue), con cinque clic, a mano (quattro maniglie sulla foto, anche a
macchina spenta) e, sotto, i metodi di precisione di sempre. I primi tre danno una calibrazione approssimata che
l'Autocalibrazione affina dal primo lavoro. Se un modo non riesce, la finestra propone il successivo.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout)

from ..core import autocal_lavori as AL
from ..i18n import tr
from . import autocal_ui as AU
from ..theme import C


def mostra(win):
    vecchia = getattr(win, "_calibra_dlg", None)
    if vecchia is not None:
        try:
            if getattr(vecchia, "_giro", None) is not None:
                # un giro in corso resta nella sua finestra (con il suo «Ferma»): non se ne apre un'altra sopra
                vecchia.show()
                vecchia.raise_()
                vecchia.activateWindow()
                return vecchia
            vecchia.close()
            AU.butta_dopo(vecchia)
        except RuntimeError:
            pass
    dlg = CalibraPianoDialog(win)
    win._calibra_dlg = dlg
    dlg.show()
    return dlg


class CalibraPianoDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self._giro = None
        self.setWindowTitle(tr("Calibra la telecamera del piano"))
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        self.stato.setTextFormat(Qt.RichText)
        lay.addWidget(self.stato)
        titolo = QLabel("<b>" + tr("Come vuoi calibrare?") + "</b>")
        titolo.setTextFormat(Qt.RichText)
        lay.addWidget(titolo)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        g.setColumnStretch(1, 1)
        self.b_adesso = self._voce(g, 0, tr("Da sola"), tr(
            "Consigliata: la testa si muove su tutto il piano a laser spento e la telecamera la segue. Un paio di minuti."),
            lambda: self.calibra_adesso("testa"))
        self.b_clic = self._voce(g, 1, tr("Con cinque clic…"), tr(
            "La testa va in cinque punti a laser spento e tu la indichi nella foto. Circa un minuto."),
            lambda: self.calibra_adesso("clic"))
        self.b_mano = self._voce(g, 2, tr("A mano…"), tr(
            "Trascini la foto finché combacia con il piano. Va bene anche a macchina spenta."), self.a_mano)
        lay.addLayout(g)
        nota = QLabel(tr("Questi tre modi sono approssimati: li perfeziona l'Autocalibrazione, dal primo lavoro."))
        nota.setWordWrap(True)
        nota.setStyleSheet("color: %s;" % C["muted"])
        lay.addWidget(nota)
        riga = QFrame()
        riga.setFrameShape(QFrame.HLine)
        lay.addWidget(riga)
        g2 = QGridLayout()
        g2.setHorizontalSpacing(14)
        g2.setColumnStretch(1, 1)
        self.b_calibra = self._voce(g2, 0, tr("Di precisione…"), tr(
            "Con il puntino laser, con i dischi incisi su un cartone o con i punti messi a mano: precisa da subito."),
            lambda: self.win.camera_calibration("alto"))
        lay.addLayout(g2)
        self.giro = QLabel()
        self.giro.setWordWrap(True)
        self.giro.setTextFormat(Qt.RichText)
        self.giro.hide()
        lay.addWidget(self.giro)
        bot = QHBoxLayout()
        self.b_ferma = QPushButton(tr("Ferma"))
        self.b_ferma.setObjectName("danger")
        self.b_ferma.clicked.connect(self._ferma)
        self.b_ferma.hide()
        self.b_dopo = QPushButton()
        self.b_dopo.setObjectName("primary")
        self.b_dopo.clicked.connect(self._prova_il_successivo)
        self.b_dopo.hide()
        self._dopo = None
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.close)
        bot.addWidget(self.b_ferma)
        bot.addWidget(self.b_dopo)
        bot.addStretch(1)
        bot.addWidget(chiudi)
        lay.addLayout(bot)
        self.aggiorna()

    def _voce(self, griglia, riga, nome, spiega, fai):
        b = QPushButton(nome)
        b.setMinimumWidth(170)
        b.clicked.connect(lambda: fai())
        t = QLabel(spiega)
        t.setWordWrap(True)
        t.setStyleSheet("color: %s;" % C["muted"])
        griglia.addWidget(b, riga, 0, Qt.AlignTop)
        griglia.addWidget(t, riga, 1)
        return b

    def aggiorna(self):
        cam = getattr(self.win, "camera", None)
        in_corso = self._giro is not None
        if getattr(cam, "model", None) is None:
            testo = "<b>" + tr("La telecamera dall'alto non è ancora calibrata.") + "</b>"
        elif AU.grossolana_di(cam):
            testo = "<b>" + tr("Calibrazione approssimata") + "</b>: " + tr(
                "può sbagliare di qualche centimetro. Si sistema da sola con il primo lavoro misurato: usa un "
                "materiale chiaro.")
        else:
            testo = tr("La telecamera è già calibrata: se rifai la calibrazione, quella di adesso resta da parte.")
        self.stato.setText(testo)
        for b in (self.b_adesso, self.b_clic, self.b_mano, self.b_calibra, self.b_dopo):
            b.setEnabled(not in_corso)

    def _proponi(self, quale):
        """Il modo successivo, dopo uno che non è riuscito (None = niente da proporre)."""
        self._dopo = quale
        nomi = {"clic": tr("Prova con cinque clic…"), "mano": tr("Prova a mano…")}
        self.b_dopo.setText(nomi.get(quale, ""))
        self.b_dopo.setVisible(quale is not None)

    def _prova_il_successivo(self):
        quale = self._dopo
        self._proponi(None)
        if quale == "clic":
            self.calibra_adesso("clic")
        elif quale == "mano":
            self.a_mano()

    def a_mano(self):
        from . import autocal_mano_ui

        if self._giro is not None or not AU.calibra_adesso_ok(self.win):
            return
        if autocal_mano_ui.apri(self.win, self):
            self._proponi(None)
            self.giro.setText("<b>" + tr("Prima calibrazione fatta.") + "</b> " + tr(
                "È approssimata: la sistema da sola l'Autocalibrazione, già dal primo lavoro. Usa un materiale chiaro e "
                "un disegno grande."))
            self.giro.show()
        self.aggiorna()

    def calibra_adesso(self, metodo="testa"):
        """Controlli, poi il giro della testa a laser spento (AutoCam, metodo «testa»; con «clic» la persona indica
        la testa in cinque foto)."""
        from .. import camera as camera_mod
        from . import area_gate

        win, ctl, prof = self.win, self.win.ctl, self.win.profile
        if metodo not in AU.METODI_GIRO or not AU.calibra_adesso_ok(win) or getattr(self, "_giro", None) is not None:
            return
        cam = win.camera
        if getattr(cam, "_searching", False):  # la ricerca può ancora cambiare la telecamera scelta
            QMessageBox.information(self, tr("Autocalibrazione"), tr(
                "Sto ancora cercando le telecamere: aspetta qualche secondo e riprova."))
            return
        if cam is None or cam.src is None or cam.is_phone():
            QMessageBox.information(self, tr("Autocalibrazione"), tr(
                "Scegli prima la telecamera che guarda il piano dall'alto, nel pannello Camera."))
            return
        if not ctl.connected:
            QMessageBox.information(self, tr("Autocalibrazione"), tr("Collega prima la macchina."))
            return
        if ctl.job_active or ctl.checking:  # anche durante la verifica: dopo, il lavoro parte da solo
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("C'è un lavoro in corso."))
            return
        if win.calibrazione_in_corso():
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("C'è una calibrazione in corso: aspetta che finisca, o fermala."))
            return
        if getattr(prof, "galvo", False) or win.rotary_settings():
            QMessageBox.information(self, tr("Autocalibrazione"), tr(
                "Con il galvo o con il rotativo la testa non si muove sul piano: qui non si può usare."))
            return
        if ctl.last_status.get("state") == "Alarm":
            QMessageBox.warning(self, tr("Autocalibrazione"), tr(
                "La macchina è in allarme: sblocca o fai l'homing prima."))
            return
        if not cam._camera_del_piano_ok() or not area_gate.check(self, win, "autocalibrazione"):
            return
        if prof.homing and not ctl.homed:
            if QMessageBox.question(self, tr("Autocalibrazione"), tr(
                    "Prima serve l'homing, così la testa sa dove si trova.\n\nFaccio l'homing adesso? Al termine "
                    "premi di nuovo il pulsante della calibrazione.")) == QMessageBox.Yes:
                win.home_user()
            return
        bx, by = prof.travel() if hasattr(prof, "travel") else (prof.bed_x, prof.bed_y)
        if not prof.homing:
            from .dialogs_setup import corner_name

            muove = (tr("Poi la testa andrà in cinque punti del piano, a laser spento, e tu la indicherai con un clic "
                        "nella foto. Va bene?") if metodo == "clic" else
                     tr("Poi la testa si muoverà piano su tutto il piano, a laser spento: tieni il mouse su «Ferma». "
                        "Va bene?"))

            testo = (tr("La tua macchina non ha i finecorsa: conta le posizioni da dove si trova la testa quando la "
                        "accendi.") + "\n\n" +
                     tr("1. Se non l'hai fatto, spegni la macchina, porta la testa a mano nell'angolo dello 0 ({0}) e "
                        "riaccendila.", corner_name(prof.corner_now())) + "\n" +
                     tr("2. Controlla che l'area della macchina sia quella vera: {0:g} × {1:g} mm (si cambia nella "
                        "scheda Macchina).", bx, by) + "\n\n" +
                     muove)
            feed = 2500
        elif metodo == "clic":
            testo = (tr("La testa andrà in cinque punti del piano, a laser spento. Ogni volta clicca sulla testa nella "
                        "foto, sempre nello stesso punto: scegline uno in alto e facile da riconoscere, per esempio il "
                        "centro della ventola.") + "\n\n" +
                     tr("Togli dal piano gli oggetti alti e controlla che i cavi della testa siano liberi. Alla fine "
                        "la macchina rifà l'homing da sola.") + "\n\n" + tr("Va bene?"))
        else:
            testo = (tr("La testa si muoverà su tutto il piano a laser spento, per un paio di minuti, e la "
                        "telecamera la seguirà. Togli dal piano gli oggetti alti, controlla che i cavi della testa "
                        "siano liberi e non passare davanti alla telecamera.") + "\n\n" +
                     tr("Alla fine la macchina rifà l'homing da sola.") + "\n\n" + tr("Va bene?"))
        if prof.homing:
            # la velocità dei movimenti a vuoto del profilo, mai di più: è quella con cui la macchina lavora sempre
            # (B1 del 20/12: a 6000 mm/min, il doppio della sua, perdeva 15 mm in X a ogni giro)
            try:
                feed = int(min(6000.0, max(1500.0, float(getattr(prof, "travel_feed", 0) or 6000.0))))
            except (TypeError, ValueError):
                feed = 3000
        if prof.homing:
            va_bene = QMessageBox.question(self, tr("Autocalibrazione"), testo) == QMessageBox.Yes
        else:  # senza finecorsa lo 0 lo garantisce la persona: di partenza è scelto «No»
            va_bene = QMessageBox.question(self, tr("Autocalibrazione"), testo, QMessageBox.Yes | QMessageBox.No,
                                           QMessageBox.No) == QMessageBox.Yes
        if not va_bene:
            return
        if ctl.job_active or ctl.checking or not ctl.connected or cam.src is None or win.calibrazione_in_corso():
            # cambiato mentre si rispondeva (per esempio un lavoro partito dal telefono)
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("C'è un lavoro in corso.") if ctl.job_active or ctl.checking
                                else tr("Nel frattempo qualcosa è cambiato: riprova."))
            return
        ac = camera_mod.AutoCam(ctl, cam.src, prof, method=metodo)
        ac.feed = feed
        ac.zero_a_mano = not prof.homing  # 0.25.0: prima un giro di prova a passi crescenti
        ac.progress.connect(self._avanza)
        ac.finished.connect(self._finito)
        ac.clic_needed.connect(self._chiedi_clic)
        ac.need_user.connect(self._domanda_imprevista)
        self._giro = ac
        self._proponi(None)
        cam.autocam = ac  # una sola procedura per volta in tutto il programma: il pannello Camera lo sa da qui
        cam.update_state()
        self._rif_clic = None
        self.giro.setText(tr("Porto la testa al primo punto…") if metodo == "clic" else tr("Guardo la testa…"))
        self.giro.show()
        self.b_ferma.show()
        self.aggiorna()
        cam.combo.setEnabled(False)  # la telecamera non si cambia a metà giro, come nel pannello Camera
        cam.method.setEnabled(False)
        try:
            ac.start()
        except Exception as exc:  # noqa: BLE001 — il giro non è partito: niente deve restare «in corso»
            self._finito(None, tr("Calibrazione interrotta: {0}", exc))

    def _chiedi_clic(self, rich):
        """Il giro con i clic chiede dove sta la testa in una foto: si apre la finestra del clic."""
        ac = getattr(self, "_giro", None)
        if ac is None:
            return
        dlg = AU.ClicDialog(self, rich, getattr(self, "_rif_clic", None))
        risposta = dlg.chiedi()
        AU.butta(dlg)
        if risposta is None:
            ac.cancel()
            return
        if risposta != ac.NON_SI_VEDE and getattr(self, "_rif_clic", None) is None:
            self._rif_clic = AU.ritaglio(rich["foto"], risposta)
        ac.risposta = risposta
        ac.continue_()

    def _domanda_imprevista(self, _testo):
        """I giri di questa finestra non fanno domande: una procedura che ne fa una non è la loro, e si ferma."""
        self._ferma()

    def _ferma(self):
        ac = getattr(self, "_giro", None)
        if ac is not None:
            ac.cancel()

    def done(self, r):
        """Finestra chiusa con un giro in corso: il giro si ferma (senza la finestra non c'è più «Ferma»)."""
        self._ferma()
        super().done(r)

    def closeEvent(self, ev):
        self._ferma()
        super().closeEvent(ev)

    def _avanza(self, i, n, testo):
        self.giro.setText(testo)

    def _finito(self, modello, msg):
        from ..camera import camera_file

        ac, self._giro = getattr(self, "_giro", None), None
        pannello = getattr(self.win, "camera", None)
        if pannello is not None and getattr(pannello, "autocam", None) is ac:
            pannello.autocam = None
            pannello.combo.setEnabled(not getattr(pannello, "_searching", False))
            pannello.update_state()
        self.b_ferma.hide()
        es = getattr(ac, "esito_clic", None) if getattr(ac, "method", "") == "clic" else getattr(ac, "esito_testa", None)
        # a giro arrivato in fondo, comunque sia andato, la macchina rifà l'homing: se durante il giro ha perso la
        # posizione, il lavoro dopo non parte da una posizione sbagliata (B1 del 20/12: inciso 15 mm più in là e
        # testa contro il finecorsa)
        coda = ""
        try:
            prof, ctl = self.win.profile, self.win.ctl
            if es is not None and prof.homing and ctl.connected and ctl.last_status.get("state") != "Alarm":
                self.win.home_user()
                coda = "<br>" + tr("Rifaccio l'homing: aspetta che la testa si fermi.")
        except Exception:  # noqa: BLE001
            pass
        if modello is None or es is None or not es.ok:
            fermato = ac is not None and ac._cancel.is_set()
            self._proponi(None if fermato else {"testa": "clic", "clic": "mano"}.get(getattr(ac, "method", "")))
            self.giro.setText("<b>" + tr("Calibrazione non riuscita") + "</b>: " + (msg or tr("annullata")) + coda)
            self.aggiorna()
            return
        cam = self.win.camera
        extra = {"camera_index": cam.combo.currentData()} if getattr(cam, "combo", None) is not None else {}
        extra.update(es.extra())
        try:
            AL.sostituisci(camera_file(), modello, extra)
        except (OSError, ValueError) as exc:
            self.giro.setText(tr("Non riesco a salvare: {0}", exc))
            self.aggiorna()  # i pulsanti tornano accesi
            return
        AU.ricarica(self.win)
        AU.accendi(self.win)
        avvisi = "".join("<br>⚠ " + tr(t[0], *t[1:]) for t in es.avvisi)
        self.giro.setText("<b>" + tr("Prima calibrazione fatta.") + "</b> " + tr(
            "È approssimata: può sbagliare di qualche centimetro. Si sistema da sola già dal primo lavoro: usa un "
            "materiale chiaro, su cui le incisioni si vedono bene.") + " " + tr(
            "Per il primo lavoro meglio un disegno grande, che copra buona parte del piano: così la correzione vale "
            "per tutto il piano.") + avvisi + coda + "<br>" + tr(
            "Se la foto non combacia con il piano, sistemala con «A mano»."))
        self.aggiorna()
