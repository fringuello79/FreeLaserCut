# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione: la telecamera dall'alto si ricalibra dai lavori fatti (0.23.19, per tutti, spenta di serie;
si accende dalla finestra Laser → Telecamere → Autocalibrazione…). I conti stanno in core/autocal_lavori.py.
Corregge una calibrazione che c'è già: senza calibrazione della telecamera dall'alto non misura.

Avvio del lavoro: una foto della camera del piano («prima») e i tratti accesi del lavoro, in mm del piano.
Fine del lavoro (solo se finito bene): dopo un attimo una seconda foto («dopo»), la misura in sottofondo, poi una
finestra con lo scarto e la calibrazione proposta. La calibrazione salvata cambia solo con «Usa questa»; quella di
prima resta da parte e si riprende con «Riprendi la calibrazione di prima» (anche dal menu Laser → Telecamere).

Invarianti: il G-code e l'invio sono identici con la funzione accesa o spenta; nessun movimento né accensione in
più; qualunque errore qui dentro non ferma né rallenta il lavoro (tutto in try/except, misura in un filo a parte).
"""
import json
import math
import os
import threading
import time

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
)

from ..core import autocal_lavori as AL
from ..theme import C
from freelasercut.i18n import tr  # noqa: E402

ATTESA_MS = 1500  # a macchina ferma, prima della foto «dopo» (il fumo si dirada, la camera si aggiorna)
FERMA_MS = 1000  # la testa deve restare nello stesso punto per questo tempo, con la scheda a riposo
FERMA_MAX_S = 180.0  # oltre, niente misura (la testa non è mai tornata ferma)
CHIAVE_ACCESA = "autocal_lavori_on"
CHIAVE_SPESSORE = "autocal_spessore"


def _config():
    from ..profile import config_dir

    return config_dir()


def accesa(win):
    """Solo con la spunta «Attiva l'autocalibrazione» della sua finestra (spenta di serie)."""
    try:
        return win.qs.value(CHIAVE_ACCESA, False) in (True, "true")
    except Exception:  # noqa: BLE001
        return False


def _sorgente(win):
    cam = getattr(win, "camera", None)
    if cam is None or cam.src is None or cam.is_phone():
        return None, None
    return cam, cam.src


def _testa(win):
    try:
        p = win.canvas.head_pos()
        return None if p is None else (float(p.x()), float(p.y()))
    except Exception:  # noqa: BLE001
        return None


def inizio(win, lines):
    """Chiamata appena prima dell'invio: foto «prima» e tratti del lavoro. Se la funzione è accesa dice nella barra
    in basso se questo lavoro verrà misurato, o perché no. Non tocca l'invio."""
    win._autocal = None
    try:
        if not accesa(win):
            return
        motivo = _prepara(win, lines)
        if motivo:
            testo = tr("Autocalibrazione: questo lavoro non viene misurato ({0})", tr(motivo))
        else:
            testo = tr("Autocalibrazione: foto di prima fatta, a fine lavoro misuro la camera")
        win._autocal_nota = testo
        # un attimo dopo, perché all'avvio la barra in basso mostra già altri messaggi
        QTimer.singleShot(1500, lambda: win.statusBar().showMessage(testo, 10000))
    except Exception:  # noqa: BLE001 — la misura non deve mai disturbare il lavoro
        win._autocal = None


def _prepara(win, lines):
    """Foto «prima» e tratti in win._autocal. Ritorna "" se è andata, altrimenti perché no (frase da tradurre)."""
    job = getattr(win, "job", None)
    pv = getattr(win, "job_preview", None)
    righe = getattr(job, "lines", None)
    if job is None or pv is None or righe is None or (righe is not lines and list(righe) != list(lines)):
        return "non è un lavoro intero preparato dal disegno"  # prova, ripartenza da una riga, G-code esterno
    if getattr(job, "rotary_k", 1.0) != 1.0:
        return "lavoro con il rotativo"
    cam, src = _sorgente(win)
    if src is None:
        return "la camera del piano è spenta"
    if getattr(cam, "model", None) is None:
        return "la telecamera dall'alto non è ancora calibrata"
    frame = src.get(after=0, timeout=1.0)
    if frame is None:
        return "la camera del piano non manda immagini"
    ox, oy = win._preview_offset(job)
    tratti = AL.tratti_accesi(pv.segs, ox, oy)
    if not len(tratti):
        return "nel lavoro non ci sono tratti col laser acceso"
    win._autocal = {"prima": frame.copy(), "tratti": tratti, "teste": [_testa(win)], "t": time.time()}
    return ""


def fine(win, ok):
    """Chiamata alla fine del lavoro. Solo se finito bene: si aspetta che la macchina sia davvero ferma (le ultime
    righe e il ritorno all'origine o al parcheggio sono ancora in corso), poi foto «dopo» e misura in sottofondo."""
    stato = getattr(win, "_autocal", None)
    win._autocal = None
    if not ok or not stato:
        return
    try:
        _aspetta_ferma(win, stato)
    except Exception:  # noqa: BLE001
        pass


def _posizione_scheda(win):
    """(a riposo?, posizione) dallo stato della scheda; posizione None se non si sa."""
    st = getattr(win.ctl, "last_status", None) or {}
    pos = st.get("MPos") or st.get("WPos")
    return st.get("state") == "Idle", None if not pos else tuple(round(float(v), 2) for v in pos[:2])


def _aspetta_ferma(win, stato):
    t0 = time.monotonic()
    visto = {"pos": None, "da": t0}
    timer = QTimer(win)

    def guarda():
        try:
            riposo, pos = _posizione_scheda(win)
        except Exception:  # noqa: BLE001
            riposo, pos = False, None
        ora = time.monotonic()
        if not riposo or pos != visto["pos"]:
            visto["pos"], visto["da"] = pos, ora
        if riposo and (ora - visto["da"]) * 1000.0 >= FERMA_MS:
            timer.stop()
            timer.deleteLater()
            QTimer.singleShot(ATTESA_MS, lambda: _dopo(win, stato))
        elif ora - t0 > FERMA_MAX_S:
            timer.stop()
            timer.deleteLater()
            win.statusBar().showMessage(tr("Autocalibrazione: la macchina non si è fermata, niente misura"),
                                        8000)

    timer.timeout.connect(guarda)
    timer.start(200)


def _dopo(win, stato):
    try:
        cam, src = _sorgente(win)
        if src is None:
            return
        stato["teste"].append(_testa(win))
        modello = cam.model
        bed = (float(win.profile.bed_x), float(win.profile.bed_y))
        spessore = float(win.qs.value(CHIAVE_SPESSORE, 3.0) or 0.0)
    except Exception:  # noqa: BLE001
        return
    risultato = {}

    def lavora():
        try:
            dopo = src.get(after=time.time(), timeout=6.0)
            if dopo is None:
                risultato["esito"] = _vuoto("la camera non ha mandato la foto di dopo")
                return
            stato["dopo"] = dopo.copy()
            teste = [t for t in stato["teste"] if t is not None]
            risultato["esito"] = AL.misura(stato["prima"], dopo, stato["tratti"], bed, modello, teste, spessore)
        except Exception as exc:  # noqa: BLE001
            risultato["esito"] = _vuoto("errore nella misura")
            risultato["esito"].dati["errore"] = str(exc)[:200]

    th = threading.Thread(target=lavora, daemon=True)
    th.start()
    win.statusBar().showMessage(tr("Autocalibrazione: misuro lo scarto della camera…"), 8000)
    timer = QTimer(win)

    def guarda():
        if th.is_alive():
            return
        timer.stop()
        timer.deleteLater()
        es = risultato.get("esito")
        if es is None:
            return
        _salva_ultima(win, stato, es)
        mostra(win, es, stato, spessore)

    timer.timeout.connect(guarda)
    timer.start(200)


def _frasi_della_misura():
    """Le frasi che core/autocal_lavori.py restituisce (motivi e avvisi): qui solo perché si vedano nei cataloghi
    delle lingue. La finestra le traduce con tr(es.motivo) e tr(testo, *valori)."""
    return (tr("manca la foto di prima o di dopo"), tr("le due foto hanno misure diverse"), tr("foto troppo scura"),
            tr("la luce è cambiata troppo fra prima e dopo"), tr("la camera o il pezzo si sono mossi fra prima e dopo"),
            tr("nel lavoro non ci sono tratti col laser acceso"),
            tr("nella foto non si vedono abbastanza segni del lavoro"), tr("il disegno è troppo piccolo per misurare"),
            tr("il disegno non si sovrappone a ciò che vede la camera"),
            tr("il disegno non si sovrappone bene a ciò che vede la camera (pezzo mosso, testa davanti o segni poco "
               "visibili?)"),
            tr("il disegno è simmetrico: da zero non si capisce come è girata la camera. Serve una calibrazione di "
               "partenza o un lavoro non simmetrico (per esempio una «L» o una scritta)"),
            tr("il lavoro è quasi una riga sola: per agganciare da zero serve un disegno largo nelle due direzioni"),
            tr("la calibrazione di adesso va già bene su questo lavoro: niente da cambiare"),
            tr("la calibrazione di adesso è di un'altra risoluzione: rifaccio da zero"),
            tr("calibrazione buona nella zona del lavoro, solo stimata nel resto del piano"),
            tr("lo scarto è grande ({0:.1f} mm): se il pezzo è stato spostato dopo il lavoro, non usare questa "
               "calibrazione"),
            tr("una parte del disegno non si vede nella foto (circa il {0} %): testa davanti, pezzo non inciso o fuori "
               "dall'inquadratura?"),
            tr("la camera non ha mandato la foto di dopo"), tr("errore nella misura"),
            tr("la testa o il braccio coprono gran parte del disegno: per misurare, a fine lavoro la testa deve andare "
               "fuori dall'inquadratura (per esempio al parcheggio)"),
            tr("la testa o il braccio coprono circa il {0} % del disegno: misurato sul resto"),
            tr("non è un lavoro intero preparato dal disegno"), tr("lavoro con il rotativo"),
            tr("la camera del piano è spenta"), tr("la camera del piano non manda immagini"),
            tr("la telecamera dall'alto non è ancora calibrata"))


def _vuoto(motivo):
    es = AL.Esito()
    es.motivo = motivo
    return es


def _salva_ultima(win, stato, es):
    """Registro (solo numeri) e, solo su questo PC, le due foto dell'ultima misura (per i rapporti dei tester)."""
    try:
        from ..camera import camera_file

        AL.registra(os.path.join(_config(), "autocal_lavori.jsonl"), es, getattr(win.profile, "name", ""),
                    AL.impronta(camera_file()))
        cart = os.path.join(_config(), "autocal_ultimo")
        os.makedirs(cart, exist_ok=True)
        cv2.imwrite(os.path.join(cart, "prima.png"), stato["prima"])
        if stato.get("dopo") is not None:
            cv2.imwrite(os.path.join(cart, "dopo.png"), stato["dopo"])
        np.save(os.path.join(cart, "tratti.npy"), stato["tratti"])
        with open(os.path.join(cart, "misura.json"), "w", encoding="utf-8") as fh:
            json.dump({"teste": stato["teste"], **es.per_registro()}, fh, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


def mostra(win, es=None, stato=None, spessore=None):
    """La finestra dell'ultima misura (anche dal menu: senza misura dice come si usa)."""
    if es is None:
        es, stato = getattr(win, "_autocal_ultima", (None, None))
    else:
        win._autocal_ultima = (es, stato)
    vecchia = getattr(win, "_autocal_dlg", None)
    if vecchia is not None:
        try:
            vecchia.close()
        except RuntimeError:
            pass
    dlg = AutoCalDialog(win, es, stato)
    win._autocal_dlg = dlg
    dlg.show()
    return dlg


def _mm(v):
    return "{0:+.1f}".format(float(v))


GIA_BENE_MM = 0.5  # scarto medio sotto cui la calibrazione di adesso va già bene, anche con una misura poco sicura


class AutoCalDialog(QDialog):
    """Una finestra sola: spunta per attivarla, come funziona, esito dell'ultimo lavoro, «Usa questa» e «Torna alla
    calibrazione precedente»."""

    def __init__(self, win, es, stato):
        super().__init__(win)
        self.win, self.es, self.stato = win, es, stato
        self.setWindowTitle(tr("Autocalibrazione"))
        self.setMinimumWidth(580)
        lay = QVBoxLayout(self)
        # 1) la spunta, ben visibile
        self.chk = QCheckBox(tr("Attiva l'autocalibrazione"))
        self.chk.setObjectName("autocal_attiva")
        self.chk.setStyleSheet("QCheckBox { font-size: 15px; font-weight: 600; padding: 6px 2px; }"
                               "QCheckBox::indicator { width: 22px; height: 22px; }")
        self.chk.setChecked(accesa(win))
        self.chk.setToolTip(tr("Foto prima e dopo ogni lavoro, nessun movimento in più"))
        self.chk.toggled.connect(self._attiva)
        lay.addWidget(self.chk)
        # 2) come funziona, in breve
        spiega = QLabel("<br>".join([
            tr("A fine lavoro FreeLaserCut confronta l'incisione vista dalla telecamera con il disegno e, se non "
               "coincidono, prepara una calibrazione corretta. Non muove la testa e non cambia il lavoro: la nuova "
               "calibrazione entra solo se premi «Usa questa»."),
            "• " + tr("Serve una telecamera dall'alto, fissa, che guarda il piano, già calibrata una volta."),
            "• " + tr("Buona luce, uguale prima e dopo; a fine lavoro la testa non deve coprire il disegno."),
            "• " + tr("Nei primi lavori usa materiale chiaro (legno chiaro, cartone): le incisioni si vedono meglio."),
        ]))
        spiega.setWordWrap(True)
        spiega.setTextFormat(Qt.RichText)
        spiega.setStyleSheet("color: %s;" % C["muted"])
        lay.addWidget(spiega)
        self.b_calibra = QPushButton(tr("Calibrazione delle telecamere…"))
        self.b_calibra.clicked.connect(lambda: self.win.camera_calibration())
        lay.addWidget(self.b_calibra, 0, Qt.AlignLeft)
        linea = QFrame()
        linea.setFrameShape(QFrame.HLine)
        lay.addWidget(linea)
        # 3) l'ultimo lavoro
        self.testo = QLabel()
        self.testo.setWordWrap(True)
        self.testo.setTextFormat(Qt.RichText)
        lay.addWidget(self.testo)
        self.foto = QLabel()
        self.foto.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.foto)
        riga = QHBoxLayout()
        riga.addWidget(QLabel(tr("Spessore del pezzo:")))
        self.spessore = QDoubleSpinBox()
        self.spessore.setRange(0.0, 100.0)
        self.spessore.setDecimals(1)
        self.spessore.setSuffix(" mm")
        self.spessore.setValue(float(win.qs.value(CHIAVE_SPESSORE, 3.0) or 0.0))
        self.spessore.setToolTip(tr("La calibrazione vale per pezzi di questo spessore: si ricorda per la prossima "
                                    "misura"))
        self.spessore.valueChanged.connect(lambda v: win.qs.setValue(CHIAVE_SPESSORE, float(v)))
        riga.addWidget(self.spessore)
        riga.addStretch(1)
        lay.addLayout(riga)
        bot = QHBoxLayout()
        self.b_usa = QPushButton(tr("Usa questa"))
        self.b_usa.setObjectName("primary")
        self.b_usa.setToolTip(tr("La calibrazione proposta prende il posto di quella di adesso, che resta da parte"))
        self.b_usa.clicked.connect(self.usa)
        self.b_prima = QPushButton(tr("Torna alla calibrazione precedente"))
        self.b_prima.setToolTip(tr("Se l'ultima non è andata bene: rimette quella di prima (un altro clic torna a "
                                   "questa)"))
        self.b_prima.clicked.connect(self.riprendi)
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.close)
        bot.addWidget(self.b_usa)
        bot.addWidget(self.b_prima)
        bot.addStretch(1)
        bot.addWidget(chiudi)
        lay.addLayout(bot)
        self.aggiorna()

    def _attiva(self, on):
        self.win.qs.setValue(CHIAVE_ACCESA, bool(on))
        self.aggiorna()

    # ------------------------------------------------------------------ contenuto
    def aggiorna(self):
        from ..camera import camera_file

        es = self.es
        cam = getattr(self.win, "camera", None)
        calibrata = getattr(cam, "model", None) is not None
        self.b_calibra.setVisible(not calibrata)
        righe = []
        if not calibrata:
            righe.append("<b>" + tr("Prima calibra la telecamera dall'alto una volta") + "</b>: " + tr(
                "l'autocalibrazione corregge una calibrazione che c'è già."))
        if es is None:
            if self.chk.isChecked():
                righe.append(tr("Nessuna misura ancora: fai un lavoro con la telecamera accesa."))
            if getattr(self.win, "_autocal_nota", ""):
                righe.append(tr("Ultimo lavoro:") + " " + self.win._autocal_nota)
        else:
            righe.append("<b>" + tr("Ultimo lavoro") + "</b>")
            if es.scarto is not None:
                righe.append(tr("Scarto della calibrazione di adesso su questo lavoro: X {0} mm, Y {1} mm (al massimo "
                                "{2:.1f} mm).", _mm(es.scarto[0]), _mm(es.scarto[1]), es.scarto_max or 0.0))
            if es.ok:
                righe.append("<b>" + tr("Calibrazione proposta pronta") + "</b> — " + tr(
                    "errore che resta sul lavoro: {0:.2f} mm; fiducia: {1}.", es.dopo_mm or 0.0, tr(es.fiducia)))
                if es.zona:
                    righe.append(tr("Misurata nella zona X {0:.0f}–{1:.0f} mm, Y {2:.0f}–{3:.0f} mm: lì è affidabile, "
                                    "altrove è stimata.", es.zona[0], es.zona[0] + es.zona[2], es.zona[1],
                                    es.zona[1] + es.zona[3]))
            elif es.scarto is not None and math.hypot(*es.scarto) < GIA_BENE_MM:
                # anche con poca fiducia nella proposta: misura e calibrazione di adesso dicono la stessa cosa
                righe.append("<b>" + tr("La calibrazione di adesso va già bene su questo lavoro") + "</b> — " + tr(
                    "niente da cambiare."))
            else:
                righe.append("<b>" + tr("Nessuna proposta") + "</b>: " + tr(es.motivo))
            for t in es.avvisi:
                righe.append("⚠ " + tr(t[0], *t[1:]))
        if AL.c_e_prima(camera_file()):
            righe.append("<span style='color:%s'>%s</span>" % (C["muted"], tr(
                "La calibrazione precedente è da parte: «Torna alla calibrazione precedente» la rimette.")))
        self.testo.setText("<br><br>".join(righe))
        self.testo.setVisible(bool(righe))
        self.b_usa.setEnabled(bool(es is not None and es.ok and es.proposta is not None
                                   and not getattr(self, "usata", False)))
        self.b_prima.setEnabled(AL.c_e_prima(camera_file()))
        self._disegna()

    def _disegna(self):
        """La foto di dopo con il disegno sopra: arancio con la calibrazione di adesso, verde con la proposta."""
        es, st = self.es, self.stato or {}
        dopo = st.get("dopo")
        if es is None or dopo is None or es.punti is None or not len(es.punti):
            self.foto.hide()
            return
        img = dopo.copy()
        modelli = []
        vecchio = getattr(self.win.camera, "model", None)
        if vecchio is not None and tuple(vecchio.frame_size) == (img.shape[1], img.shape[0]):
            modelli.append((vecchio, (61, 138, 255)))  # arancio (BGR)
        if es.proposta is not None:
            modelli.append((es.proposta, (90, 200, 80)))  # verde
        sel = []
        for mod, col in modelli:
            P = mod.bed_to_img(es.punti)
            ok = np.all(np.isfinite(P), axis=1)
            for u, v in P[ok]:
                cv2.circle(img, (int(round(u)), int(round(v))), 1, col, -1, cv2.LINE_AA)
            sel.append(P[ok])
        if not sel:
            self.foto.hide()
            return
        P = np.concatenate(sel)
        h, w = img.shape[:2]
        x0, y0 = np.clip(P.min(axis=0) - 40, 0, [w - 1, h - 1]).astype(int)
        x1, y1 = np.clip(P.max(axis=0) + 40, 1, [w, h]).astype(int)
        crop = np.ascontiguousarray(img[y0:y1, x0:x1])
        if crop.size == 0:
            self.foto.hide()
            return
        q = QImage(crop.data, crop.shape[1], crop.shape[0], crop.strides[0], QImage.Format_BGR888).copy()
        self.foto.setPixmap(QPixmap.fromImage(q).scaled(520, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.foto.setToolTip(tr("Arancio: il disegno secondo la calibrazione di adesso. Verde: secondo quella proposta."))
        self.foto.show()

    # ------------------------------------------------------------------ azioni (solo su clic della persona)
    def usa(self):
        from ..camera import camera_file

        es = self.es
        if es is None or not es.ok or es.proposta is None:
            return
        cam = self.win.camera
        extra = {k: v for k, v in (cam.saved or {}).items() if k in ("camera_index", "park")}
        extra["method"] = "dai lavori"
        extra["dai_lavori"] = {"spessore_mm": float(self.spessore.value()), "fiducia": es.fiducia,
                               "zona": None if es.zona is None else [round(float(v), 1) for v in es.zona],
                               "modo": es.modo, "data": time.strftime("%Y-%m-%d %H:%M")}
        try:
            AL.sostituisci(camera_file(), es.proposta, extra)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("Non riesco a salvare: {0}", exc))
            return
        ricarica(self.win)
        self.win.statusBar().showMessage(tr("Autocalibrazione in uso. Quella precedente è da parte."), 8000)
        self.usata = True
        self.aggiorna()

    def riprendi(self):
        from ..camera import camera_file

        try:
            fatto = AL.riprendi(camera_file())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("Non riesco: {0}", exc))
            return
        if fatto:
            ricarica(self.win)
            self.win.statusBar().showMessage(tr("Rimessa la calibrazione precedente (un altro clic torna "
                                                "indietro)."), 8000)
        self.aggiorna()


def ricarica(win):
    """Il pannello della camera rilegge la calibrazione dal file (o resta senza, se è stata tolta)."""
    from ..camera import camera_file
    from ..camera_calib import CameraModel

    cam = win.camera
    try:
        if os.path.exists(camera_file()):
            cam.model, cam.saved = CameraModel.load(camera_file())
        else:
            cam.model, cam.saved = None, None
    except (OSError, ValueError, KeyError, TypeError):
        cam.model, cam.saved = None, None
    try:
        cam.set_align(None)  # la correzione della camera della testa apparteneva alla calibrazione di prima
        cam.update_state()
        if cam.chk_live.isChecked():
            cam.snapshot()
    except Exception:  # noqa: BLE001
        pass
