# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.11 (funzione in prova): «Tara il materiale…» — una finestra con i quattro modi di tarare.

In un colpo (camera) · Con il telefono · A occhio · Dalla tabella. I tre ultimi aprono le finestre di sempre; «In un
colpo» è nuovo (core/taratura.py, progetto in freeburn/proposta-taratura-in-un-colpo.md): una tessera piccola incisa
sul pezzo, con le impostazioni del livello scelto, letta dalla camera del piano prima e dopo ogni giro.

Sicurezza: ogni giro è un lavoro normale (verifica, zone vietate, guardia antincendio, Pausa/Stop) che parte solo con
un clic qui e la conferma di sempre; la finestra resta aperta finché la taratura non è finita; i materiali vietati non
si tarano.
"""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from ..core import taratura as T
from ..core.document import MODE_LABELS
from ..theme import C
from freelasercut.i18n import tr  # noqa: E402

TIPI = (("legno", tr("Legno, compensato")), ("mdf", tr("MDF")), ("cartone", tr("Cartone")), ("carta", tr("Carta")),
        ("pelle", tr("Pelle vera")), ("sughero", tr("Sughero")), ("acrilico_scuro", tr("Acrilico scuro o colorato")),
        ("ardesia", tr("Ardesia, pietra scura")), ("anodizzato", tr("Alluminio anodizzato o verniciato")),
        ("altro", tr("Altro")))
SCATTI = 5  # foto mediate per ogni scatto (A17)


class Grafico(QWidget):
    """Contrasto misurato per ogni potenza (scala logaritmica), con il pieno, la soglia e il punto scelto."""

    def __init__(self):
        super().__init__()
        self.an = None
        self.setMinimumHeight(120)

    def mostra(self, an):
        self.an = an
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(36, 8, -10, -22)
        p.setPen(QPen(QColor(C["muted"]), 1))
        p.drawRect(r)
        an = self.an
        if an is None or not an.punti:
            p.drawText(r, Qt.AlignCenter, tr("Qui compare il risultato dei giri"))
            return
        ps = [q for q, _c, _n in an.punti]
        cmax = max(max(c for _q, c, _n in an.punti), 1e-6) * 1.1
        lo, hi = math.log(min(ps)) - 0.1, math.log(max(ps)) + 0.1

        def X(q):
            return r.left() + (math.log(q) - lo) / (hi - lo) * r.width()

        def Y(c):
            return r.bottom() - max(c, 0.0) / cmax * r.height()

        if an.plateau:
            p.setPen(QPen(QColor(C["muted"]), 1, Qt.DashLine))
            p.drawLine(QPointF(r.left(), Y(an.c_plateau)), QPointF(r.right(), Y(an.c_plateau)))
        p.setPen(QPen(QColor(C["accent"]), 2))
        pts = [QPointF(X(q), Y(c)) for q, c, _n in an.punti]
        for a, b in zip(pts, pts[1:]):
            p.drawLine(a, b)
        p.setBrush(QColor(C["accent"]))
        for pt in pts:
            p.drawEllipse(pt, 3, 3)
        if an.ginocchio is not None:
            p.setPen(QPen(QColor(C["success"]), 2))
            x = X(an.ginocchio)
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        p.setPen(QColor(C["muted"]))
        for q in ps[:: max(1, len(ps) // 6)]:
            p.drawText(QPointF(X(q) - 12, r.bottom() + 15), f"{q:g}%")
        p.drawText(QPointF(2, r.top() + 10), "ΔL*")


class TaraturaDialog(QDialog):
    """Tara il materiale: i quattro modi, e «In un colpo» passo per passo."""

    applicata = Signal(str)

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(tr("Tara il materiale"))
        self.setMinimumWidth(560)  # 0.23.11 (Ale, 2/12): più stretta, le scritte vanno a capo
        self.tessera = None
        self.piano = None
        self.giro = 0
        self.misure = []
        self.analisi = None
        self.prima = None
        self.zona = None
        self.ppm = None
        self.cs = None
        self._aspetta = None
        self.avviato = False  # True dal primo giro partito: da lì tessera, livello e posto restano fissi
        self.fotografa = self._fotografa_camera  # (zona, ppm) -> immagine BGR raddrizzata; le prove la cambiano
        v = QVBoxLayout(self)
        intro = QLabel(tr("Scegli come trovare la potenza giusta per il tuo materiale. «In un colpo» incide una piccola "
                          "tessera sul pezzo e la legge con la camera, con le impostazioni dello strato che usi: vale "
                          "per l'incisione, cioè per gli strati in Riempimento o Immagine.") if self._banco() else
                       tr("Scegli come trovare la potenza giusta per il tuo materiale. «In un colpo» incide una piccola "
                          "tessera sul pezzo e la legge con la camera, con le impostazioni del livello che usi: vale per "
                          "l'incisione, cioè per i livelli in Riempimento o Immagine."))
        intro.setWordWrap(True)
        v.addWidget(intro)
        modi = QHBoxLayout()
        self.b_colpo = self._modo(tr("In un colpo"), tr("camera · 2–6 minuti"), self.mostra_colpo)
        b_tel = self._modo(tr("Con il telefono"), tr("riferimenti e foto"), self.con_telefono)
        b_occ = self._modo(tr("A occhio"), tr("potenza × velocità"), self.a_occhio)
        b_tab = self._modo(tr("Dalla tabella"), tr("dalla libreria"), self.dalla_tabella)
        self.modi = (self.b_colpo, b_tel, b_occ, b_tab)
        for b in self.modi:
            modi.addWidget(b, 1)  # 0.23.11 (Ale, 2/12): i quattro pulsanti larghi uguali
        v.addLayout(modi)
        self.pagine = QStackedWidget()
        self.pagine.addWidget(QWidget())
        self.pagine.addWidget(self._pagina_colpo())
        v.addWidget(self.pagine)
        basso = QHBoxLayout()
        basso.addStretch(1)
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.close)
        basso.addWidget(chiudi)
        v.addLayout(basso)
        self.win.ctl.job_finished.connect(self._fine_lavoro)
        self.win.editor.changed.connect(self._livelli_cambiati)
        # 0.23.11 (Ale, 2/12 07:23): si apre già su «In un colpo» (prima metà finestra restava vuota finché non
        # si sceglieva un modo); gli altri tre modi aprono le loro finestre come prima
        self.mostra_colpo()
        self.resize(600, self.sizeHint().height())

    # ------------------------------------------------------------------ i quattro modi
    def _modo(self, titolo, sotto, fn):
        """0.23.11 (Ale, 2/12): i quattro pulsanti larghi uguali, con una riga sotto corta che ci sta."""
        b = QPushButton(f"{titolo}\n{sotto}")
        b.setToolTip(sotto)
        b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)  # larghezza dal riquadro, non dalla scritta
        b.clicked.connect(fn)
        return b

    def con_telefono(self):
        dlg = self.win.material_test()
        if dlg is not None and hasattr(dlg, "markers"):
            dlg.markers.setChecked(True)  # riferimenti agli angoli per leggere la foto
        return dlg

    def a_occhio(self):
        return self.win.material_test()

    def dalla_tabella(self):
        QTimer.singleShot(0, self.win.material_library)

    def mostra_colpo(self):
        self.pagine.setCurrentIndex(1)
        self.aggiorna()

    def showEvent(self, ev):
        """0.23.11 (Ale, 2/12 07:23): il foglio di stile del programma riscrive l'altezza minima dei pulsanti quando
        la finestra si apre: i quattro modi (due righe) si misurano qui, con il carattere vero, e la finestra cresce
        quanto serve."""
        super().showEvent(ev)
        for b in self.modi:
            fm = b.fontMetrics()
            b.setFixedHeight(2 * fm.lineSpacing() + 14)
        self._adatta()

    def _adatta(self):
        """0.23.11: le scritte che vanno a capo chiedono più altezza di quella minima che Qt calcola: la finestra
        cresce quanto serve (mai più corta), così le righe non si sovrappongono."""
        lay = self.layout()
        if lay is None:
            return
        larg = max(self.width(), self.minimumWidth())
        h = lay.totalHeightForWidth(larg) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        h = max(h, lay.totalSizeHint().height())
        if self.height() < h:
            self.resize(larg, h)

    # ------------------------------------------------------------------ «In un colpo»
    def _pagina_colpo(self):
        w = QWidget()
        v = QVBoxLayout(w)
        f = QFormLayout()
        self.livello = QComboBox()
        # 0.23.11 (Ale, 2/12): in un progetto vuoto l'elenco era vuoto senza spiegazione
        self.livello.setPlaceholderText(tr("nessuno strato nel progetto") if self._banco()
                                        else tr("nessun livello nel progetto"))
        self.livello.currentIndexChanged.connect(self.aggiorna)
        self.cond_lbl = QLabel()
        self.cond_lbl.setObjectName("muted")
        self.cond_lbl.setWordWrap(True)
        self.cond_lbl.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.cond_lbl.ensurePolished()  # il carattere vero (foglio di stile) prima di misurare
        self.cond_lbl.setMinimumHeight(2 * self.cond_lbl.fontMetrics().lineSpacing() + 4)  # due righe sempre
        # 0.23.11: elenco e spiegazione nella stessa cella, così la riga cresce con le righe della spiegazione
        liv = QWidget()
        lv = QVBoxLayout(liv)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(3)
        lv.addWidget(self.livello)
        lv.addWidget(self.cond_lbl)
        f.addRow(tr("Strato del lavoro") if self._banco() else tr("Livello del lavoro"), liv)
        self.nome = QLineEdit()
        self.nome.setPlaceholderText(tr("per esempio: tiglio 3 mm"))
        self.nome.textChanged.connect(self.aggiorna)
        f.addRow(tr("Materiale"), self.nome)
        self.tipo = QComboBox()
        for k, t in TIPI:
            self.tipo.addItem(t, k)
        tipo_sp = QHBoxLayout()
        tipo_sp.addWidget(self.tipo, 1)
        self.spessore = QDoubleSpinBox()
        self.spessore.setRange(0, 50)
        self.spessore.setDecimals(1)
        self.spessore.setSuffix(" mm")
        self.spessore.setToolTip(tr("Spessore"))
        tipo_sp.addWidget(self.spessore)
        f.addRow(tr("Tipo e spessore"), tipo_sp)
        pos = QHBoxLayout()
        self.x0, self.y0 = QDoubleSpinBox(), QDoubleSpinBox()
        for s, lab in ((self.x0, "X"), (self.y0, "Y")):
            s.setRange(0, 2000)
            s.setDecimals(1)
            s.setSuffix(" mm")
            s.valueChanged.connect(self.aggiorna)
            pos.addWidget(QLabel(lab))
            pos.addWidget(s)
        self.b_proponi = QPushButton(tr("Posto libero"))
        self.b_proponi.setToolTip(tr("Proponi un posto libero"))
        self.b_proponi.clicked.connect(self.proponi)
        pos.addWidget(self.b_proponi)
        f.addRow(tr("Posizione"), pos)
        for s in (self.x0, self.y0):
            s.setToolTip(tr("Angolo in basso a sinistra della tessera sul piano"))
        v.addLayout(f)
        self.stato = QLabel()
        self.stato.setWordWrap(True)
        v.addWidget(self.stato)
        self.grafico = Grafico()
        v.addWidget(self.grafico)
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        self.esito.setTextFormat(Qt.RichText)
        v.addWidget(self.esito)
        bb = QHBoxLayout()
        self.b_mostra = QPushButton(tr("Mostra sul piano"))
        self.b_mostra.clicked.connect(self.mostra_sul_piano)
        self.b_giro = QPushButton(tr("Foto e giro 1"))
        self.b_giro.setDefault(True)
        self.b_giro.clicked.connect(self.avvia_giro)
        self.b_applica = QPushButton(tr("Applica al livello"))
        self.b_applica.clicked.connect(self.applica)
        self.b_salva = QPushButton(tr("Salva nella libreria"))
        self.b_salva.clicked.connect(self.salva)
        for b in (self.b_mostra, self.b_giro, self.b_applica, self.b_salva):
            bb.addWidget(b)
        v.addLayout(bb)
        nota = QLabel(tr("Resta vicino alla macchina durante i giri, con gli occhiali di protezione. Non spostare il pezzo "
                         "e non aprire il coperchio fra una foto e l'altra."))
        nota.setObjectName("muted")
        nota.setWordWrap(True)
        v.addWidget(nota)
        return w

    def _livelli(self):
        doc = self.win.editor.doc
        used = [cs for cs in doc.used_layers() if cs.index < 30]
        cur = None
        try:
            cur = self.win.layers._current_cs()
        except Exception:  # noqa: BLE001
            cur = None
        if cur is not None and cur not in used:
            used.insert(0, cur)
        return used, cur

    def _banco(self):
        """True nell'interfaccia Banco: lì i livelli si chiamano «strati» e si cambiano dalla colonna di sinistra."""
        return getattr(self.win, "banco", None) is not None

    def _come_riempimento(self):
        """0.23.11 (Ale, 2/12 07:58): dove si mette un livello in Riempimento, con i nomi dell'interfaccia in uso."""
        if self._banco():
            return tr("Serve uno strato in Riempimento o Immagine (incisione). Per cambiarlo: negli Strati a sinistra "
                      "clicca lo strato e nel primo menu scegli «Riempimento».")
        return tr("Serve un livello in Riempimento o Immagine (incisione). Per cambiarlo: nel pannello Livelli "
                  "seleziona il livello e in «Impostazioni rapide» metti Modalità «Riempimento».")

    def _firma_livelli(self):
        used, _cur = self._livelli()
        return [(cs.index, cs.mode, cs.label() if hasattr(cs, "label") else "") for cs in used]

    def _livelli_cambiati(self):
        """0.23.11: la finestra resta aperta mentre si cambiano i livelli: l'elenco si aggiorna da solo (non durante
        i giri, quando livello e tessera restano fissi)."""
        if self.avviato or not self.isVisible():
            return
        if self._firma_livelli() != getattr(self, "_firma", None):
            self.riempi_livelli()
        self.aggiorna()

    def riempi_livelli(self):
        used, cur = self._livelli()
        prima = self.livello.currentData()
        self._firma = self._firma_livelli()
        self.livello.blockSignals(True)
        self.livello.clear()
        for cs in used:
            pm = QPixmap(12, 12)
            pm.fill(QColor(getattr(cs, "color", "#888888")))
            nome = cs.label() if hasattr(cs, "label") else f"C{cs.index:02d}"
            self.livello.addItem(QIcon(pm), f"{nome} · {MODE_LABELS.get(cs.mode, cs.mode)}", cs.index)
        k = self.livello.findData(prima) if prima is not None else -1
        if k < 0 and prima is None:
            # la prima volta: il livello scelto nel pannello se si può tarare, altrimenti il primo che si può tarare
            adatti = [cs.index for cs in used if T.livello_adatto(cs) is None]
            pref = cur.index if cur is not None and T.livello_adatto(cur) is None else (adatti[0] if adatti else
                                                                                      (cur.index if cur else None))
            k = self.livello.findData(pref) if pref is not None else -1
        if k < 0 and cur is not None:
            k = self.livello.findData(cur.index)
        self.livello.setCurrentIndex(max(0, k) if self.livello.count() else -1)
        self.livello.blockSignals(False)

    def livello_scelto(self):
        k = self.livello.currentData()
        return self.win.editor.doc.layer(k) if k is not None else None

    def camera(self):
        """(modello, sorgente) della camera del piano calibrata, o il motivo per cui non va."""
        cam = getattr(self.win, "camera", None)
        if cam is None or getattr(cam, "src", None) is None:
            return tr("Serve la camera del piano: sceglila nel pannello Camera. Senza camera usa «Con il telefono».")
        if cam.is_phone() or cam.is_raw() or getattr(cam, "model", None) is None:
            return tr("La camera del piano non è calibrata: calibrala (Laser → Calibra la camera) o usa «Con il "
                      "telefono».")
        return cam.model, cam.src

    def _problemi(self, per_partire=True):
        """Il primo motivo per cui non si può partire, o None."""
        p = self.win.profile
        why = T.macchina_adatta(p, rotativo=self.win.rotary_settings() is not None)
        if why:
            return why
        cs = self.livello_scelto()
        if cs is None and self.livello.count() == 0:
            if self._banco():
                return tr("Nel progetto non c'è ancora nessuno strato: disegna o importa il lavoro, mettilo su uno "
                          "strato in Riempimento o Immagine e poi taralo qui.")
            return tr("Nel progetto non c'è ancora nessun livello: disegna o importa il lavoro, mettilo su un livello "
                      "in Riempimento o Immagine e poi taralo qui.")
        if cs is not None and cs.mode == "line":  # 0.23.11 (Ale, 2/12 07:58): che cosa fare, non solo che cosa manca
            return tr("«{0}» è in Linea (taglio o contorno): «In un colpo» tara l'incisione. Se vuoi incidere la "
                      "forma piena, mettilo in Riempimento (come dice qui sopra); per un taglio usa «A occhio».",
                      cs.label() if hasattr(cs, "label") else "")
        why = T.livello_adatto(cs)
        if why:
            return why
        why = T.materiale_vietato(self.nome.text())
        if why:
            return why
        cam = self.camera()
        if isinstance(cam, str):
            return cam
        if self.tessera is None:
            return tr("Scegli dove mettere la tessera sul pezzo.")
        x, y, w, h = self.tessera.rect
        if x < 2 or y < 2 or x + w > p.bed_x - 2 or y + h > p.bed_y - 2:
            return tr("La tessera esce dal piano: spostala.")
        if not T.dentro_camera(cam[0], T.zona_foto(self.tessera)):
            return tr("La tessera è fuori dalla zona che la camera vede bene: spostala più al centro.")
        if per_partire:
            ctl = self.win.ctl
            if not ctl.connected:
                return tr("Collega la macchina.")
            if getattr(p, "homing", True) and not (ctl.homed_once and ctl.homed):
                return tr("Fai l'homing: la tessera va incisa esattamente dove la camera la cerca.")
            if ctl.job_active or ctl.checking:
                return tr("C'è un lavoro in corso.")
        return None

    def aggiorna(self, *_):
        if self.livello.count() == 0:
            self.riempi_livelli()
        cs = self.livello_scelto()
        self.cs = cs
        adatto = cs is not None and T.livello_adatto(cs) is None
        if adatto:
            self.cond_lbl.setText(T.Condizioni.dal_livello(cs).testo())
        else:  # il motivo lo dice la riga di stato; qui che cosa serve e dove si cambia
            self.cond_lbl.setText(self._come_riempimento())
        cam = self.camera()
        poco = None
        if isinstance(cam, str) and not self.avviato:
            # 0.23.11 (Ale, 2/12): senza camera la tessera si mostra lo stesso sul piano, con le celle più piccole
            # possibili; la misura vera delle celle si decide quando c'è la camera
            self.ppm = None
            cond = T.Condizioni.dal_livello(cs) if adatto else T.Condizioni()
            h = T.misura_cella(1e6, cond.interlinea)
            if self.tessera is None or (self.tessera.x0, self.tessera.y0, self.tessera.h) != \
                    (self.x0.value(), self.y0.value(), h):
                self.tessera = T.tessera(self.x0.value(), self.y0.value(), h)
        if not isinstance(cam, str) and not self.avviato:
            model = cam[0]
            ppm = T.ppm_camera(model, self.x0.value() + 20, self.y0.value() + 15)
            cond = T.Condizioni.dal_livello(cs) if cs is not None and T.livello_adatto(cs) is None else T.Condizioni()
            h = T.misura_cella(ppm, cond.interlinea)
            self.ppm = ppm
            if h is None:
                self.tessera = None
                poco = tr("La camera vede {0:.1f} pixel per mm: troppo pochi per leggere le celle. Usa «Con il "
                          "telefono».", ppm)
            elif self.tessera is None or (self.tessera.x0, self.tessera.y0, self.tessera.h) != \
                    (self.x0.value(), self.y0.value(), h):
                self.tessera = T.tessera(self.x0.value(), self.y0.value(), h)
        why = poco or self._problemi(per_partire=False)
        if not self.avviato:
            if why:
                self.stato.setText(why)
            elif self.tessera is not None:
                self.stato.setText(tr("Tessera {0:.0f} × {1:.0f} mm, celle {2:g} × {3:g} mm (la camera vede {4:.1f} "
                                      "pixel per mm).", self.tessera.larghezza, self.tessera.altezza, self.tessera.w,
                                      self.tessera.h, self.ppm or 0))
        self.b_giro.setEnabled(why is None and self.piano is not False and not self.win.ctl.job_active)
        self.b_mostra.setEnabled(adatto and self.tessera is not None and not self.avviato)
        self.b_applica.setEnabled(self.analisi is not None and T.risultato(self.analisi, self._cond()) is not None)
        self.b_salva.setEnabled(self.b_applica.isEnabled())
        for wdg in (self.x0, self.y0, self.b_proponi, self.livello):
            wdg.setEnabled(not self.avviato)
        self._adatta()

    def _cond(self):
        return T.Condizioni.dal_livello(self.cs) if self.cs is not None else T.Condizioni()

    def proponi(self):
        """Un posto libero per la tessera: dentro il piano e la zona della camera, lontano dalle forme del progetto,
        vicino al disegno (lo stesso pezzo di materiale)."""
        cam = self.camera()
        p = self.win.profile
        if self.tessera is None:
            self.aggiorna()
        t = self.tessera or T.tessera(0, 0, 5.0)
        w, h = t.larghezza, t.altezza
        doc = self.win.editor.doc
        rects = [s.bounds().adjusted(-5, -5, 5, 5) for s in doc.shapes if not getattr(s, "hidden", False)]
        cx, cy = p.bed_x / 2, p.bed_y / 2
        if rects:
            u = rects[0]
            for r in rects[1:]:
                u = u.united(r)
            cx, cy = u.center().x(), u.center().y()
        best = None
        for y in range(5, int(p.bed_y - h - 5), 5):
            for x in range(5, int(p.bed_x - w - 5), 5):
                q = QRectF(x, y, w, h)
                if any(q.intersects(r) for r in rects):
                    continue
                if not isinstance(cam, str) and not T.dentro_camera(cam[0], T.zona_foto(T.tessera(x, y, t.h))):
                    continue
                d = math.hypot(x + w / 2 - cx, y + h / 2 - cy)
                if best is None or d < best[0]:
                    best = (d, x, y)
        if best is None:
            self.stato.setText(tr("Non trovo un posto libero abbastanza grande: scegli tu X e Y."))
            return False
        self.x0.setValue(best[1])
        self.y0.setValue(best[2])
        self.aggiorna()
        return True

    def _prepara_giro(self):
        cond = self._cond()
        tetto = T.MATERIALI.get(self.tipo.currentData(), 100.0)
        if self.giro == 0:
            self.piano = T.giro1(cond, tetto)
        piano = self.piano
        ordine = T.assegna(self.tessera, self.giro, piano.potenze, piano.passate, piano.ripeti)
        return T.lavoro(self.win.profile, self.cs, ordine, self.win.job_options())

    def mostra_sul_piano(self):
        if self.tessera is None or self.cs is None or T.livello_adatto(self.cs) is not None:
            return None
        if self.piano is None or self.giro == 0:
            self.piano = None
        job = self._prepara_giro()
        self.win.show_external_job(job)
        return job

    # ------------------------------------------------------------------ foto
    def _fotografa_camera(self, zona, ppm):
        cam = self.camera()
        if isinstance(cam, str):
            raise T.ErroreMisura(cam)
        model, src = cam
        frames = src.frames(SCATTI, after=time.time())
        frame = T.mediana_scatti(frames)
        if frame is None:
            raise T.ErroreMisura(tr("La camera non manda immagini: controlla il cavo e riprova."))
        return T.raddrizza(frame, model, zona, ppm)

    def _parcheggia(self, poi):
        """La testa lontano dalla tessera (non copre la foto), poi poi(). Senza macchina o già lontana: subito."""
        ctl = self.win.ctl
        p = self.win.profile
        x, y, w, h = self.tessera.rect
        cx, cy = x + w / 2, y + h / 2
        head = self.win.canvas.head_pos()
        angoli = [(15, 15), (p.bed_x - 15, 15), (15, p.bed_y - 15), (p.bed_x - 15, p.bed_y - 15)]
        ax, ay = max(angoli, key=lambda a: math.hypot(a[0] - cx, a[1] - cy))
        lontana = head is not None and math.hypot(head.x() - cx, head.y() - cy) > max(w, h) + 60
        if not ctl.connected or lontana:
            poi()
            return
        self.win.goto_bed(ax, ay)
        t0 = time.time()

        def guarda():
            st = ctl.last_status.get("state") if isinstance(ctl.last_status, dict) else None
            hp = self.win.canvas.head_pos()
            if (st == "Idle" and hp is not None and math.hypot(hp.x() - ax, hp.y() - ay) < 2) or time.time() - t0 > 40:
                poi()
            else:
                QTimer.singleShot(150, guarda)

        QTimer.singleShot(300, guarda)

    def avvia_giro(self):
        why = self._problemi()
        if why:
            QMessageBox.information(self, tr("Tara il materiale"), why)
            return False
        if self.giro >= T.MAX_GIRI or self.piano is False:
            return False
        self.b_giro.setEnabled(False)
        cond = self._cond()
        self.zona = T.zona_foto(self.tessera)
        self.ppm_foto = float(min(max(self.ppm or 4.0, 2.0), 8.0))
        job = self._prepara_giro()
        self.stato.setText(tr("Giro {0}: la testa si sposta e scatto la foto di prima…", self.giro + 1))

        def scatta_e_parti():
            try:
                self.prima = self.fotografa(self.zona, self.ppm_foto)
            except T.ErroreMisura as e:
                self._errore(str(e))
                return
            self.stato.setText(tr("Giro {0}: {1} celle a {2}. Conferma l'avvio del lavoro.", self.giro + 1,
                                  sum(1 for c in self.tessera.blocco(self.giro) if c.tipo in ("scala", "ripetuta")),
                                  cond.testo()))
            self._aspetta = self.giro
            self.win._test_job_action("start", job, "taratura")
            if not self.win.ctl.job_active and not self.win.ctl.checking:  # avvio annullato: si può riprovare
                self._aspetta = None
                self.aggiorna()
                self.stato.setText(tr("Il giro non è partito. Quando vuoi, premi di nuovo il pulsante."))
                return
            self.avviato = True
            self.aggiorna()

        self._parcheggia(scatta_e_parti)
        return True

    def _fine_lavoro(self, ok, msg):
        if self._aspetta is None:
            return
        self._aspetta = None
        if not ok:
            # il blocco è sporco: il giro dopo usa il blocco successivo
            self.giro += 1
            if self.giro >= T.MAX_GIRI:
                self.piano = False
            self.aggiorna()
            self.stato.setText(f"<span style='color:{C['danger']}'>" + tr(
                "Il giro si è fermato ({0}): la taratura riparte da questo giro quando vuoi. Le celle già incise di "
                "questo giro non contano.", msg or tr("interrotto")) + "</span>")
            return
        self.stato.setText(tr("Giro {0} finito: foto di dopo…", self.giro + 1))
        self._parcheggia(self._leggi)

    def _leggi(self):
        try:
            dopo = self.fotografa(self.zona, self.ppm_foto)
            m = T.misura(self.prima, dopo, self.tessera, self.giro, self.zona, self.ppm_foto)
        except T.ErroreMisura as e:
            self.giro += 1
            if self.giro >= T.MAX_GIRI:
                self.piano = False
            self._errore(str(e))
            return
        self.misure.append(m)
        self.analisi = T.analizza(self.misure)
        self.giro += 1
        tetto = T.MATERIALI.get(self.tipo.currentData(), 100.0)
        dopo_piano = T.prossimo(self.analisi, self.piano, self.giro, tetto)
        self.piano = dopo_piano if dopo_piano is not None else False
        self.aggiorna()
        self.mostra_esito()

    def mostra_esito(self):
        an = self.analisi
        self.grafico.mostra(an)
        ris = T.risultato(an, self._cond())
        col = {"alta": C["success"], "media": C["warn"], "bassa": C["danger"]}.get(an.fiducia, C["muted"])
        fid = {"alta": tr("alta"), "media": tr("media"), "bassa": tr("bassa")}.get(an.fiducia, an.fiducia)
        righe = []
        if ris is not None:
            righe.append(f"<b>{tr('Potenza consigliata')}: {ris.potenza:g} %</b>"
                         + (f" · {tr('minima')} {ris.potenza_min:g} %" if ris.potenza_min is not None else "")
                         + (f" · {ris.passate} " + tr("passate") if ris.passate > 1 else ""))
            righe.append(ris.testo)
        else:
            righe.append(tr("Il materiale non ha preso nessun segno visibile."))
        righe.append(f"<span style='color:{col}'>{tr('Fiducia')}: {fid}</span>"
                     + (" — " + "; ".join(an.motivi) if an.motivi else ""))
        if self.piano:
            righe.append(tr("Prossimo giro: {0} ({1} celle).", self.piano.perche, len(self.piano.potenze) + 1))
            self.b_giro.setText(tr("Foto e giro {0}", self.giro + 1))
        else:
            self.b_giro.setText(tr("Taratura finita"))
        self.esito.setText("<br>".join(righe))
        self.stato.setText(tr("Giro {0} letto: spostamento {1:.2f} mm, luce {2:+.1f}.", self.giro,
                              math.hypot(*self.misure[-1].spostamento), self.misure[-1].deriva))

    def _errore(self, testo):
        self.aggiorna()
        self.stato.setText(f"<span style='color:{C['danger']}'>{testo}</span>")

    # ------------------------------------------------------------------ risultato
    def applica(self):
        an = self.analisi
        ris = T.risultato(an, self._cond()) if an is not None else None
        if ris is None or self.cs is None:
            return False
        if an.fiducia == "bassa":
            if QMessageBox.question(self, tr("Tara il materiale"), tr(
                    "La fiducia è bassa ({0}). Applico lo stesso?", "; ".join(an.motivi) or "—")) != QMessageBox.Yes:
                return False
        cs = self.cs

        def fai(cs=cs):
            cs.power_max = ris.potenza
            if ris.potenza_min is not None:
                cs.power_min = ris.potenza_min
            cs.passes = ris.passate

        self.win.editor.run(tr("Taratura del materiale"), fai)
        msg = tr("{0}: potenza {1:g} % (taratura in un colpo, fiducia {2})", cs.label() if hasattr(cs, "label") else "",
                 ris.potenza, an.fiducia)
        self.win.statusBar().showMessage(msg, 8000)
        self.applicata.emit(msg)
        return True

    def salva(self):
        an = self.analisi
        cond = self._cond()
        ris = T.risultato(an, cond) if an is not None else None
        if ris is None:
            return None
        nome = self.nome.text().strip() or tr("Materiale tarato")
        v = T.salva(T.voce(self.win.profile, nome, self.tipo.currentData(), self.spessore.value(), cond, an, ris))
        from ..core import materials as mats

        m = mats.Material(nome, "incisione", self.spessore.value(), ris.potenza, cond.velocita, ris.passate, 0.0,
                          "image" if cond.modo == "image" else "fill", cond.interlinea,
                          tr("Taratura in un colpo, fiducia {0}: vale a {1}", an.fiducia, cond.testo()),
                          tr("Personale"), str(getattr(self.win.profile, "name", "")))
        user = [u for u in mats.load_user() if u.key() != m.key()]
        mats.save_user([m] + user)
        self.win.statusBar().showMessage(tr("Salvato nella libreria: {0}", nome), 6000)
        return v

    def closeEvent(self, e):
        if self.win.ctl.job_active and self._aspetta is not None:
            QMessageBox.information(self, tr("Tara il materiale"), tr(
                "C'è un giro in corso: aspetta che finisca (o fermalo con Stop) prima di chiudere."))
            e.ignore()
            return
        try:
            self.win.ctl.job_finished.disconnect(self._fine_lavoro)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(e)
