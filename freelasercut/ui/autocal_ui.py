# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione: la telecamera dall'alto si ricalibra dai lavori fatti (0.23.19, per tutti, spenta di serie;
si accende dalla finestra Laser → Telecamere → Autocalibrazione…). I conti stanno in core/autocal_lavori.py.
Corregge una calibrazione che c'è già: senza calibrazione della telecamera dall'alto non misura. Chi non l'ha mai
calibrata preme «Calibra adesso»: la testa gira sul piano a laser spento e ne esce una calibrazione grossolana
(core/autocal_testa.py), segnata «grossolana» nel file; il primo lavoro misurato bene la affina e la correzione entra
da sola (una volta sola, con fiducia media o alta). Dopo, come sempre: solo con «Usa questa».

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
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)

from ..core import autocal_lavori as AL
from .. import fontscale
from ..theme import C
from freelasercut.i18n import tr  # noqa: E402

ATTESA_MS = 1500  # a macchina ferma, prima della foto «dopo» (il fumo si dirada, la camera si aggiorna)
FERMA_MS = 1000  # la testa deve restare nello stesso punto per questo tempo, con la scheda a riposo
FERMA_MAX_S = 180.0  # oltre, niente misura (la testa non è mai tornata ferma)
CHIAVE_ACCESA = "autocal_lavori_on"
CHIAVE_SPESSORE = "autocal_spessore"
# «Calibra adesso» muove la testa su tutto il piano: finché non è provato su una macchina vera resta per chi ha
# sbloccato le funzioni in prova (gli altri trovano «Calibrazione delle telecamere…»)
CALIBRA_ADESSO_PER_TUTTI = False
METODI_GIRO = ("testa", "clic")  # i soli metodi che questa finestra fa partire: a laser spento, senza domande


def calibra_adesso_ok(win):
    if CALIBRA_ADESSO_PER_TUTTI:
        return True
    from .. import admin

    try:
        return bool(admin.unlocked(win.qs))
    except Exception:  # noqa: BLE001
        return False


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
        _avviso_foto(win, True)
        _aspetta_ferma(win, stato)
    except Exception:  # noqa: BLE001
        pass


def _testo_avviso_foto():
    return tr("Autocalibrazione: non toccare il pezzo e non passare davanti alla telecamera, fotografo il lavoro…")


def _avviso_foto(win, mostra):
    """L'avviso in alto fra la fine del lavoro e la foto «dopo»: chi toglie il pezzo in quei secondi rovina la
    misura. Si toglie solo se è ancora il nostro (un allarme arrivato nel frattempo resta)."""
    try:
        if mostra:
            win.show_banner(_testo_avviso_foto(), "info")
        elif win.banner.isVisible() and win.banner_text.text() == _testo_avviso_foto():
            win.banner.hide()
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
            _avviso_foto(win, False)
            win.statusBar().showMessage(tr("Autocalibrazione: la macchina non si è fermata, niente misura"),
                                        8000)

    timer.timeout.connect(guarda)
    timer.start(200)


def _dopo(win, stato):
    try:
        cam, src = _sorgente(win)
        if src is None:
            _avviso_foto(win, False)
            return
        stato["teste"].append(_testa(win))
        modello = cam.model
        grossolana = grossolana_di(cam)
        bed = (float(win.profile.bed_x), float(win.profile.bed_y))
        spessore = float(win.qs.value(CHIAVE_SPESSORE, 3.0) or 0.0)
    except Exception:  # noqa: BLE001
        _avviso_foto(win, False)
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
            risultato["esito"] = AL.misura(stato["prima"], dopo, stato["tratti"], bed, modello, teste, spessore,
                                           grossolana=grossolana)
        except Exception as exc:  # noqa: BLE001
            risultato["esito"] = _vuoto("errore nella misura")
            risultato["esito"].dati["errore"] = str(exc)[:200]

    th = threading.Thread(target=lavora, daemon=True)
    th.start()
    timer = QTimer(win)
    detto = {"foto": False}

    def guarda():
        if not detto["foto"] and ("dopo" in stato or not th.is_alive()):
            # foto fatta: da qui il pezzo si può togliere, la misura continua da sola
            detto["foto"] = True
            _avviso_foto(win, False)
            win.statusBar().showMessage(tr("Autocalibrazione: foto fatta, ora puoi togliere il pezzo. Misuro lo "
                                           "scarto della camera…"), 10000)
        if th.is_alive():
            return
        timer.stop()
        timer.deleteLater()
        es = risultato.get("esito")
        if es is None:
            return
        _salva_ultima(win, stato, es)
        if entra_da_sola(es, grossolana):
            try:
                _usa(win, es, spessore, "da sola")
                es.da_sola = True
            except (OSError, ValueError):
                pass
        mostra(win, es, stato, spessore)

    timer.timeout.connect(guarda)
    timer.start(200)


def entra_da_sola(es, grossolana=False):
    """La correzione misurata entra senza «Usa questa»? Prima solo dopo la calibrazione grossolana (19/12), dal 20/12
    sempre con fiducia media o alta, perché cambia solo la zona del lavoro e non tocca quella già precisa (reticolato).
    Non entra da sola quando una zona già precisa risulta spostata di molto (telecamera o pezzo mossi): lì decide la
    persona, con l'avviso. Per la stessa ragione non entra da sola uno scarto grande (oltre AL.GRANDE_MM): un pezzo
    spostato dopo il lavoro sembra una telecamera urtata. Fa eccezione (21/12) la zona di un reticolato mai misurata
    da vicino: dopo il giro è solo stimata e può sbagliare di centimetri senza che nulla si sia mosso."""
    if es is None or not es.ok or es.proposta is None or es.fiducia not in ("alta", "media"):
        return False
    if grossolana:
        return True
    dati = es.dati or {}
    if dati.get("reticolo") == "conflitto":
        return False
    if (getattr(es, "scarto_max", None) or 0.0) > AL.GRANDE_MM:
        from ..core import autocal_reticolo as AR

        return dati.get("reticolo") == "aggiornato" and (dati.get("zona_q_prima") or 0.0) > AR.SICURO
    return True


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
            tr("la telecamera dall'alto non è ancora calibrata"),
            # prima fase («Calibra adesso», core/autocal_testa.py)
            tr("foto insufficienti"), tr("i punti in cui si vede la testa non tornano fra loro"),
            tr("i punti in cui si vede la testa non tornano fra loro: la luce è cambiata o qualcosa si è mosso davanti "
               "alla telecamera. Riprova senza passare davanti"),
            tr("la telecamera vede la testa in {0} punti su {1}: fuori da quella zona la foto non è affidabile"),
            tr("la testa si distingue male dallo sfondo in alcune foto: questa calibrazione è più approssimata del "
               "solito. La sistema il primo lavoro; se non ci riesce, riprova con un fondo uniforme sul piano (un "
               "foglio o un pannello chiaro)"),
            tr("servono almeno {0} punti in cui si vede la testa: ne hai indicati {1}"),
            tr("i clic non descrivono un piano visto dall'alto: rifalli"),
            tr("i clic non tornano bene fra loro: rifalli, sulla testa e sempre nello stesso punto (per esempio il "
               "centro della ventola)"),
            tr("la testa si vedeva solo in {0} punti su 5: la calibrazione è più approssimata del solito, la sistema "
               "il primo lavoro"),
            tr("non ritrovo il disegno nella foto: la calibrazione approssimata di partenza è troppo lontana dal "
               "vero. Rifai «Calibra adesso» (meglio con un fondo uniforme sul piano e buona luce) oppure usa uno "
               "degli altri modi di calibrare"),
            tr("la testa si vede solo in {0} punti su {1}: la telecamera inquadra troppo poco piano, oppure la testa "
               "non si distingue dallo sfondo (prova con più luce o con un foglio chiaro sul piano)"),
            tr("la testa si vede solo lungo una riga: la telecamera inquadra troppo poco piano"),
            tr("muovendo la testa cambia tutta la foto: questa telecamera sembra montata sulla testa, oppure è il "
               "piano a muoversi. Serve una telecamera fissa che guarda il piano dall'alto"),
            tr("muovendo la testa nella foto non cambia niente: la telecamera scelta non guarda il piano (è quella "
               "giusta?) oppure la testa non si distingue dallo sfondo"),
            tr("in questa zona la calibrazione era già precisa e ora risulta spostata di {0:.1f} mm: la telecamera o il "
               "pezzo si sono mossi? Se è stata la telecamera, usa questa calibrazione: vale per tutto il piano"),
            tr("durante il giro la macchina ha perso la posizione: tornata nello stesso punto, la testa è circa {0} mm "
               "più in là. Qualcosa la trattiene (un cavo che si tende, un oggetto) oppure l'area della macchina è "
               "più piccola di quella del profilo. Rifai l'homing prima di lavorare, poi riprova"))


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


def grossolana_di(cam):
    """{"nadir": …, "scala_max": …} se la calibrazione di adesso è quella grossolana fatta guardando la testa."""
    g = (getattr(cam, "saved", None) or {}).get("grossolana")
    return g if isinstance(g, dict) and getattr(cam, "model", None) is not None else None


def _usa(win, es, spessore, come):
    """La proposta diventa la calibrazione di adesso; quella di prima va da parte (si riprende)."""
    from ..camera import camera_file

    cam = win.camera
    extra = {k: v for k, v in (cam.saved or {}).items() if k in ("camera_index", "park")}
    extra["method"] = "dai lavori"
    extra["dai_lavori"] = {"spessore_mm": float(spessore or 0.0), "fiducia": es.fiducia, "come": come,
                           "zona": None if es.zona is None else [round(float(v), 1) for v in es.zona],
                           "modo": es.modo, "data": time.strftime("%Y-%m-%d %H:%M")}
    AL.sostituisci(camera_file(), es.proposta, extra)
    ricarica(win)


def mostra(win, es=None, stato=None, spessore=None):
    """La finestra dell'ultima misura (anche dal menu: senza misura dice come si usa)."""
    if es is None:
        es, stato = getattr(win, "_autocal_ultima", (None, None))
    else:
        win._autocal_ultima = (es, stato)
    vecchia = getattr(win, "_autocal_dlg", None)
    if vecchia is not None:
        try:
            if getattr(vecchia, "_giro", None) is not None:
                # un giro in corso resta nella sua finestra (con il suo «Ferma»): non se ne apre un'altra sopra
                vecchia.show()
                vecchia.raise_()
                vecchia.activateWindow()
                return vecchia
            vecchia.close()
            butta_dopo(vecchia)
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
        self.chk.setStyleSheet(fontscale.css("QCheckBox { font-size: 15px; font-weight: 600; padding: 6px 2px; }"
                                             "QCheckBox::indicator { width: 22px; height: 22px; }"))
        self.chk.setChecked(accesa(win))
        self.chk.setToolTip(tr("Foto prima e dopo ogni lavoro, nessun movimento in più"))
        self.chk.toggled.connect(self._attiva)
        lay.addWidget(self.chk)
        # 2) come funziona, in breve
        spiega = QLabel("<br>".join([
            tr("A fine lavoro FreeLaserCut confronta l'incisione vista dalla telecamera con il disegno e, se non "
               "coincidono, corregge la calibrazione nella zona del lavoro, senza toccare il resto del piano. Non "
               "muove la testa e non cambia il lavoro; «Torna alla calibrazione precedente» rimette quella di prima."),
            "• " + tr("Serve una telecamera dall'alto, fissa, che guarda il piano, già calibrata una volta."),
            "• " + tr("Buona luce, uguale prima e dopo; a fine lavoro la testa non deve coprire il disegno."),
            "• " + tr("Nei primi lavori usa materiale chiaro (legno chiaro, cartone): le incisioni si vedono meglio."),
        ]))
        spiega.setWordWrap(True)
        spiega.setTextFormat(Qt.RichText)
        spiega.setStyleSheet("color: %s;" % C["muted"])
        lay.addWidget(spiega)
        riga_cal = QHBoxLayout()
        self.b_adesso = QPushButton(tr("Calibra adesso"))
        self.b_adesso.setObjectName("primary")
        self.b_adesso.setToolTip(tr("La testa si muove su tutto il piano a laser spento e la telecamera la segue "
                                    "(circa un minuto)"))
        self.b_adesso.clicked.connect(lambda: self.calibra_adesso("testa"))
        # 0.23.19 (Ale, 21/12): la persona indica la testa nelle foto; più affidabile del giro automatico quando lo
        # sfondo cambia sotto la testa
        self.b_clic = QPushButton(tr("Calibra con i clic…"))
        self.b_clic.setToolTip(tr("La testa va in cinque punti del piano a laser spento e tu la indichi con un clic "
                                  "nella foto (circa un minuto)"))
        self.b_clic.clicked.connect(lambda: self.calibra_adesso("clic"))
        self.b_ferma = QPushButton(tr("Ferma"))
        self.b_ferma.clicked.connect(self._ferma)
        self.b_ferma.hide()
        self.b_calibra = QPushButton(tr("Altri modi di calibrare…"))
        self.b_calibra.setToolTip(tr("Calibrazione delle telecamere: con il puntino laser o con i dischi incisi, "
                                     "più precise fin da subito"))
        self.b_calibra.clicked.connect(lambda: self.win.camera_calibration())
        riga_cal.addWidget(self.b_adesso)
        riga_cal.addWidget(self.b_clic)
        riga_cal.addWidget(self.b_ferma)
        riga_cal.addWidget(self.b_calibra)
        riga_cal.addStretch(1)
        lay.addLayout(riga_cal)
        self.giro = QLabel()
        self.giro.setWordWrap(True)
        self.giro.setTextFormat(Qt.RichText)
        self.giro.hide()
        lay.addWidget(self.giro)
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
        self.b_scegli = QPushButton(tr("Scegli una calibrazione…"))
        self.b_scegli.setToolTip(tr("Le ultime calibrazioni usate su questo PC: puoi rimetterne una qualsiasi"))
        self.b_scegli.clicked.connect(self.scegli)
        chiudi = QPushButton(tr("Chiudi"))
        chiudi.clicked.connect(self.close)
        bot.addWidget(self.b_usa)
        bot.addWidget(self.b_prima)
        bot.addWidget(self.b_scegli)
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
        in_corso = getattr(self, "_giro", None) is not None
        adesso = calibra_adesso_ok(self.win)
        self.b_adesso.setText(tr("Rifai da capo") if calibrata else tr("Calibra adesso"))
        self.b_adesso.setObjectName("" if calibrata else "primary")
        self.b_adesso.setEnabled(not in_corso)
        self.b_adesso.setVisible(adesso)
        self.b_clic.setEnabled(not in_corso)
        self.b_clic.setVisible(adesso)
        self.b_calibra.setText(tr("Altri modi di calibrare…") if adesso else tr("Calibrazione delle telecamere…"))
        self.b_calibra.setVisible(not calibrata and not in_corso)
        righe = []
        if not calibrata and not adesso:
            righe.append("<b>" + tr("Prima calibra la telecamera dall'alto una volta") + "</b>: " + tr(
                "l'autocalibrazione corregge una calibrazione che c'è già."))
        elif not calibrata:
            righe.append("<b>" + tr("La telecamera dall'alto non è ancora calibrata.") + "</b> " + tr(
                "Premi «Calibra adesso»: la testa si muove su tutto il piano a laser spento (circa un minuto) e "
                "ne esce una prima calibrazione approssimata, che si sistema da sola già dal primo lavoro. Prima "
                "togli dal piano gli oggetti alti."))
        elif grossolana_di(cam):
            righe.append("<b>" + tr("Calibrazione approssimata") + "</b>: " + tr(
                "può sbagliare di qualche centimetro. Si sistema da sola con il primo lavoro misurato: usa un "
                "materiale chiaro."))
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
            if getattr(es, "da_sola", False):
                if es.dati.get("reticolo") == "aggiornato":
                    spiega = tr("corretta la zona di questo lavoro; il resto del piano non è stato toccato. Se "
                                "qualcosa non torna, «Torna alla calibrazione precedente».")
                else:
                    spiega = tr("la prima calibrazione era approssimata: l'ho corretta da sola. Se qualcosa non torna, "
                                "«Torna alla calibrazione precedente».")
                righe.append("<b>" + tr("Calibrazione affinata con questo lavoro") + "</b> — " + spiega + " " + tr(
                    "Errore che resta sul lavoro: {0:.2f} mm.", es.dopo_mm or 0.0))
            elif es.ok:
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
        indietro = AL.da_parte_e_successiva(camera_file())
        if indietro:
            righe.append("<span style='color:%s'>%s</span>" % (C["muted"], tr(
                "Stai usando una calibrazione precedente: «Recupera la calibrazione successiva» rimette l'ultima.")))
        elif AL.c_e_prima(camera_file()):
            righe.append("<span style='color:%s'>%s</span>" % (C["muted"], tr(
                "La calibrazione precedente è da parte: «Torna alla calibrazione precedente» la rimette.")))
        self.testo.setText("<br><br>".join(righe))
        self.testo.setVisible(bool(righe))
        self.b_usa.setEnabled(bool(es is not None and es.ok and es.proposta is not None
                                   and not getattr(self, "usata", False) and not getattr(es, "da_sola", False)))
        self.b_prima.setEnabled(AL.c_e_prima(camera_file()))
        # dopo essere tornati indietro lo stesso pulsante riporta avanti: lo dice il suo nome (Ale, 20/12: premuto per
        # errore, non era chiaro che un altro clic rimetteva la calibrazione più recente)
        self.b_prima.setText(tr("Recupera la calibrazione successiva") if indietro else tr(
            "Torna alla calibrazione precedente"))
        self.b_prima.setToolTip(tr("Rimette la calibrazione più recente, quella che c'era prima di tornare indietro")
                                if indietro else tr("Se l'ultima non è andata bene: rimette quella di prima (un "
                                                    "altro clic torna a questa)"))
        self.b_scegli.setEnabled(len(AL.storia(camera_file())) >= 2)
        self._disegna()

    # ------------------------------------------------------------------ «Calibra adesso»
    def calibra_adesso(self, metodo="testa"):
        """Controlli, poi il giro della testa a laser spento (AutoCam, metodo «testa»; con «clic» la persona indica
        la testa in cinque foto)."""
        from .. import camera as camera_mod
        from . import area_gate

        win, ctl, prof = self.win, self.win.ctl, self.win.profile
        if metodo not in METODI_GIRO or not calibra_adesso_ok(win) or getattr(self, "_giro", None) is not None:
            return
        cam = win.camera
        if cam is None or cam.src is None or cam.is_phone():
            QMessageBox.information(self, tr("Autocalibrazione"), tr(
                "Scegli prima la telecamera che guarda il piano dall'alto, nel pannello Camera."))
            return
        if not ctl.connected:
            QMessageBox.information(self, tr("Autocalibrazione"), tr("Collega prima la macchina."))
            return
        if ctl.job_active:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("C'è un lavoro in corso."))
            return
        if getattr(cam, "autocam", None) is not None:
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
        if QMessageBox.question(self, tr("Autocalibrazione"), testo) != QMessageBox.Yes:
            return
        ac = camera_mod.AutoCam(ctl, cam.src, prof, method=metodo)
        ac.feed = feed
        ac.progress.connect(self._avanza)
        ac.finished.connect(self._finito)
        ac.clic_needed.connect(self._chiedi_clic)
        ac.need_user.connect(self._domanda_imprevista)
        self._giro = ac
        cam.autocam = ac  # una sola procedura per volta in tutto il programma: il pannello Camera lo sa da qui
        cam.update_state()
        self._rif_clic = None
        self.giro.setText(tr("Porto la testa al primo punto…") if metodo == "clic" else tr("Guardo la testa…"))
        self.giro.show()
        self.b_ferma.show()
        self.aggiorna()
        ac.start()

    def _chiedi_clic(self, rich):
        """Il giro con i clic chiede dove sta la testa in una foto: si apre la finestra del clic."""
        ac = getattr(self, "_giro", None)
        if ac is None:
            return
        dlg = ClicDialog(self, rich, getattr(self, "_rif_clic", None))
        risposta = dlg.chiedi()
        butta(dlg)
        if risposta is None:
            ac.cancel()
            return
        if risposta != ac.NON_SI_VEDE and getattr(self, "_rif_clic", None) is None:
            self._rif_clic = ritaglio(rich["foto"], risposta)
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
            return
        ricarica(self.win)
        self.win.qs.setValue(CHIAVE_ACCESA, True)
        self.chk.blockSignals(True)
        self.chk.setChecked(True)
        self.chk.blockSignals(False)
        avvisi = "".join("<br>⚠ " + tr(t[0], *t[1:]) for t in es.avvisi)
        self.giro.setText("<b>" + tr("Prima calibrazione fatta.") + "</b> " + tr(
            "È approssimata: può sbagliare di qualche centimetro. Si sistema da sola già dal primo lavoro: usa un "
            "materiale chiaro, su cui le incisioni si vedono bene.") + " " + tr(
            "Per il primo lavoro meglio un disegno grande, che copra buona parte del piano: così la correzione vale "
            "per tutto il piano.") + avvisi + coda)
        self.aggiorna()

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
        es = self.es
        if es is None or not es.ok or es.proposta is None:
            return
        try:
            _usa(self.win, es, self.spessore.value(), "usa questa")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("Non riesco a salvare: {0}", exc))
            return
        self.win.statusBar().showMessage(tr("Autocalibrazione in uso. Quella precedente è da parte."), 8000)
        self.usata = True
        self.aggiorna()

    def riprendi(self):
        from ..camera import camera_file

        avanti = AL.da_parte_e_successiva(camera_file())
        try:
            fatto = AL.riprendi(camera_file())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("Non riesco: {0}", exc))
            return
        if fatto:
            ricarica(self.win)
            self.win.statusBar().showMessage(tr("Rimessa la calibrazione successiva.") if avanti else tr(
                "Rimessa la calibrazione precedente (un altro clic torna indietro)."), 8000)
        self.aggiorna()

    def scegli(self):
        from ..camera import camera_file

        dlg = StoriaDialog(self, AL.storia(camera_file()))
        ok, scelta = dlg.exec() == QDialog.Accepted, dlg.scelta
        butta(dlg)
        if not ok or not scelta:
            return
        try:
            fatto = AL.scegli(camera_file(), scelta)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("Autocalibrazione"), tr("Non riesco: {0}", exc))
            return
        if fatto:
            ricarica(self.win)
            self.win.statusBar().showMessage(tr("Rimessa la calibrazione scelta. Quella di prima è da parte."), 8000)
        self.aggiorna()


def testo_voce(v):
    """Una riga dell'elenco delle calibrazioni: quando, come è nata, quanto sbagliava."""
    q = v["quando"]
    if len(q) >= 16 and q[4] == "-" and q[7] == "-":
        q = "%s/%s/%s %s" % (q[8:10], q[5:7], q[0:4], q[11:16])
    if v["metodo"] == "clic sulla testa":
        tipo = tr("prima calibrazione con i clic (approssimata)")
    elif v["grossolana"] or v["metodo"] == "testa":
        tipo = tr("prima calibrazione automatica (approssimata)")
    elif v["metodo"] == "dai lavori":
        tipo = tr("affinata con i lavori")
    else:
        tipo = tr(v["metodo"]) if v["metodo"] else tr("calibrazione")
    t = "%s — %s" % (q, tipo)
    if v["errore_mm"] is not None and not (v["grossolana"] or v["metodo"] in ("testa", "clic sulla testa")):
        t += " — " + tr("errore {0:.2f} mm", v["errore_mm"])
    if v["in_uso"]:
        t += "   ✔ " + tr("in uso")
    return t


def butta(dlg):
    """Una finestra a domanda già chiusa: via subito, dal filo della finestra. Lasciata al riordino automatico
    della memoria verrebbe distrutta quando capita e dal filo che capita, anche uno secondario: con Qt non si può
    (programma chiuso di colpo tre volte il 22/12, sempre con finestre del clic già chiuse in attesa)."""
    try:
        foto = getattr(dlg, "foto", None)
        if foto is not None and hasattr(foto, "_al_cambio"):
            foto._al_cambio = None  # scioglie l'anello finestra ↔ foto
            foto._img = QPixmap()
        dlg.hide()
        from shiboken6 import delete, isValid

        if isValid(dlg):
            delete(dlg)  # subito e qui: exec() è già tornata, come una finestra a domanda del C++
    except (RuntimeError, ImportError):  # già distrutta da Qt
        pass


_IN_USCITA = {}  # finestre chiuse in attesa che Qt le distrugga: tenute qui non finiscono al riordino della memoria


def butta_dopo(dlg):
    """Come butta(), per una finestra che può essere quella da cui parte la chiamata: la distrugge Qt al prossimo
    giro degli eventi (sempre nel filo della finestra); fino ad allora resta tenuta qui."""
    try:
        k = id(dlg)
        _IN_USCITA[k] = dlg
        dlg.destroyed.connect(lambda *_a, k=k: _IN_USCITA.pop(k, None))
        dlg.deleteLater()
    except RuntimeError:
        _IN_USCITA.pop(id(dlg), None)


def ritaglio(foto, punto, lato=120):
    """Il pezzo di foto attorno a un punto (px): l'esempio del primo clic, mostrato per i clic dopo."""
    img = np.asarray(foto)
    h, w = img.shape[:2]
    u, v = int(round(punto[0])), int(round(punto[1]))
    x0, y0 = max(0, u - lato // 2), max(0, v - lato // 2)
    x1, y1 = min(w, x0 + lato), min(h, y0 + lato)
    pezzo = np.ascontiguousarray(img[y0:y1, x0:x1]).copy()
    if pezzo.size == 0:
        return None
    cv2.drawMarker(pezzo, (u - x0, v - y0), (60, 220, 255), cv2.MARKER_CROSS, 24, 2, cv2.LINE_AA)
    return pezzo


def _pixmap(img):
    img = np.ascontiguousarray(np.clip(np.asarray(img), 0, 255).astype(np.uint8))
    if img.ndim == 2:
        q = QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_Grayscale8).copy()
    else:
        q = QImage(img.data, img.shape[1], img.shape[0], img.strides[0], QImage.Format_BGR888).copy()
    return QPixmap.fromImage(q)


class FotoClic(QWidget):
    """La foto della testa, rimpicciolita per stare nella finestra: un clic mette il segno (si può rifare o
    trascinare); accanto al puntatore una lente ingrandisce 3 volte, per cliccare preciso."""

    LENTE = 150  # lato della lente sullo schermo
    INGRANDISCI = 3.0

    def __init__(self, foto, segno=None, larga=1080, alta=600, al_cambio=None):
        super().__init__()
        self._img = _pixmap(foto)
        w, h = self._img.width(), self._img.height()
        self.scala = min(larga / max(w, 1), alta / max(h, 1), 1.0)
        self.setFixedSize(int(round(w * self.scala)), int(round(h * self.scala)))
        self.segno = None if segno is None else (float(segno[0]), float(segno[1]))  # pixel della foto
        self._mouse = None
        self._al_cambio = al_cambio
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def _foto(self, p):
        return (min(max(p.x() / self.scala, 0.0), self._img.width() - 1.0),
                min(max(p.y() / self.scala, 0.0), self._img.height() - 1.0))

    def metti(self, u, v):
        self.segno = (float(u), float(v))
        self.update()
        if self._al_cambio is not None:
            self._al_cambio()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.metti(*self._foto(ev.position()))

    def mouseMoveEvent(self, ev):
        self._mouse = ev.position()
        if ev.buttons() & Qt.LeftButton:
            self.metti(*self._foto(ev.position()))
        self.update()

    def leaveEvent(self, _ev):
        self._mouse = None
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self._img)
        accento = QColor(C.get("accent", "#3C8CFF"))
        if self.segno is not None:
            x, y = self.segno[0] * self.scala, self.segno[1] * self.scala
            for col, larg in ((QColor(0, 0, 0, 200), 5), (QColor(255, 220, 60), 2)):
                p.setPen(QPen(col, larg))
                p.drawEllipse(QPointF(x, y), 11, 11)
                p.drawLine(QPointF(x - 18, y), QPointF(x - 5, y))
                p.drawLine(QPointF(x + 5, y), QPointF(x + 18, y))
                p.drawLine(QPointF(x, y - 18), QPointF(x, y - 5))
                p.drawLine(QPointF(x, y + 5), QPointF(x, y + 18))
        if self._mouse is not None:
            u, v = self._foto(self._mouse)
            lato = self.LENTE / self.INGRANDISCI
            sorg = QRectF(u - lato / 2, v - lato / 2, lato, lato)
            mx, my = self._mouse.x(), self._mouse.y()
            lx = mx + 24 if mx + 24 + self.LENTE < self.width() else mx - 24 - self.LENTE
            ly = my + 24 if my + 24 + self.LENTE < self.height() else my - 24 - self.LENTE
            dest = QRectF(lx, ly, self.LENTE, self.LENTE)
            p.drawPixmap(dest, self._img, sorg)
            p.setPen(QPen(accento, 2))
            p.drawRect(dest)
            c = dest.center()
            p.setPen(QPen(QColor(255, 220, 60), 1))
            p.drawLine(QPointF(c.x() - 8, c.y()), QPointF(c.x() + 8, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 8), QPointF(c.x(), c.y() + 8))
        p.end()


class ClicDialog(QDialog):
    """Una foto del giro con i clic: la persona indica la testa. chiedi() -> (u, v) px, «non si vede» o None (Ferma)."""

    def __init__(self, parent, rich, esempio=None):
        super().__init__(parent)
        from ..camera import AutoCam

        self.NON_SI_VEDE = AutoCam.NON_SI_VEDE
        self.setWindowTitle(tr("Calibra con i clic"))
        self.rich = rich
        self.risposta = None
        i, n = int(rich.get("indice", 0)), int(rich.get("totale", 5))
        lay = QVBoxLayout(self)
        if rich.get("rifai"):
            testa = tr("I clic non tornavano bene fra loro: rifalli. Punto {0} di {1}.", i + 1, n)
        else:
            testa = tr("Punto {0} di {1}: clicca sulla testa nella foto.", i + 1, n)
        cosa = tr("Sempre nello stesso punto della testa, per esempio il centro della ventola. Puoi rifare il clic o "
                  "trascinare il segno; la lente accanto al puntatore ingrandisce.")
        if rich.get("tentativo"):
            cosa = tr("Ho spostato la testa un po' più verso il centro.") + " " + cosa
        t = QLabel("<b>" + testa + "</b><br>" + cosa)
        t.setWordWrap(True)
        t.setTextFormat(Qt.RichText)
        lay.addWidget(t)
        riga = QHBoxLayout()
        self.foto = FotoClic(rich["foto"], rich.get("clic"), al_cambio=self._stato)
        riga.addWidget(self.foto, 0, Qt.AlignTop)
        if esempio is not None:
            col = QVBoxLayout()
            et = QLabel(tr("Il tuo primo clic:"))
            et.setStyleSheet("color: %s;" % C["muted"])
            col.addWidget(et)
            ex = QLabel()
            ex.setPixmap(_pixmap(esempio).scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            col.addWidget(ex)
            col.addStretch(1)
            riga.addLayout(col)
        lay.addLayout(riga)
        bot = QHBoxLayout()
        self.b_nonvedo = QPushButton(tr("Qui non si vede"))
        self.b_nonvedo.setToolTip(tr("La testa è fuori dalla foto o coperta: la sposto un po' verso il centro"))
        self.b_nonvedo.clicked.connect(self._nonvedo)
        self.b_ferma = QPushButton(tr("Ferma"))
        self.b_ferma.clicked.connect(self.reject)
        self.b_avanti = QPushButton(tr("Avanti"))
        self.b_avanti.setObjectName("primary")
        self.b_avanti.setDefault(True)
        self.b_avanti.clicked.connect(self._avanti)
        bot.addWidget(self.b_nonvedo)
        bot.addStretch(1)
        bot.addWidget(self.b_ferma)
        bot.addWidget(self.b_avanti)
        lay.addLayout(bot)
        self._stato()

    def _stato(self):
        self.b_avanti.setEnabled(self.foto.segno is not None)

    def _avanti(self):
        if self.foto.segno is None:
            return
        self.risposta = self.foto.segno
        self.accept()

    def _nonvedo(self):
        self.risposta = self.NON_SI_VEDE
        self.accept()

    def chiedi(self):
        return self.risposta if self.exec() == QDialog.Accepted else None


class StoriaDialog(QDialog):
    """Le ultime calibrazioni usate su questo PC, la più recente in cima: se ne sceglie una da rimettere."""

    def __init__(self, parent, voci):
        super().__init__(parent)
        self.setWindowTitle(tr("Calibrazioni salvate"))
        self.setMinimumWidth(560)
        self.scelta = None
        lay = QVBoxLayout(self)
        nota = QLabel(tr("Le ultime calibrazioni usate con questa telecamera, la più recente in cima. Scegline una e "
                         "premi «Usa quella scelta»: quella di adesso resta da parte."))
        nota.setWordWrap(True)
        lay.addWidget(nota)
        self.elenco = QListWidget()
        for v in reversed(voci):
            it = QListWidgetItem(testo_voce(v))
            it.setData(Qt.UserRole, v["nome"])
            it.setData(Qt.UserRole + 1, bool(v["in_uso"]))
            self.elenco.addItem(it)
        self.elenco.currentItemChanged.connect(lambda *_: self._stato())
        self.elenco.itemDoubleClicked.connect(lambda *_: self.b_ok.isEnabled() and self._ok())
        lay.addWidget(self.elenco)
        bot = QHBoxLayout()
        self.b_ok = QPushButton(tr("Usa quella scelta"))
        self.b_ok.setObjectName("primary")
        self.b_ok.clicked.connect(self._ok)
        annulla = QPushButton(tr("Annulla"))
        annulla.clicked.connect(self.reject)
        bot.addStretch(1)
        bot.addWidget(self.b_ok)
        bot.addWidget(annulla)
        lay.addLayout(bot)
        self._stato()

    def _stato(self):
        it = self.elenco.currentItem()
        self.b_ok.setEnabled(it is not None and not it.data(Qt.UserRole + 1))

    def _ok(self):
        it = self.elenco.currentItem()
        if it is None or it.data(Qt.UserRole + 1):
            return
        self.scelta = it.data(Qt.UserRole)
        self.accept()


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
        if cam.model is not None and cam.is_raw():
            # prova sul B1 del 20/12: con «Mostra senza calibrazione» scelto, a calibrazione fatta la foto sotto il
            # piano restava com'era (anche capovolta) e sembrava che non fosse cambiato niente. Una calibrazione
            # appena messa si deve vedere
            cam.method.setCurrentIndex(cam.method.findData("auto"))
        cam.update_state()
        if cam.chk_live.isChecked():
            cam.snapshot()
    except Exception:  # noqa: BLE001
        pass
