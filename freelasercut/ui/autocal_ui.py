# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione: la telecamera dall'alto si ricalibra dai lavori fatti (0.23.19, per tutti, spenta di serie;
si accende dalla finestra Laser → Telecamere → Autocalibrazione…). I conti stanno in core/autocal_lavori.py.
Corregge una calibrazione che c'è già: come se ne fa una prima è in ui/calibra_piano.py (le calibrazioni approssimate
sono segnate «grossolana» nel file).

Avvio del lavoro: una foto della camera del piano («prima») e i tratti accesi del lavoro, in mm del piano.
Fine del lavoro (solo se finito bene): dopo un attimo una seconda foto («dopo») e la misura in sottofondo. Poi
cosa_fare() sceglie: la correzione entra da sola, oppure va già bene, oppure non si è potuto misurare (in questi casi
una riga in basso), oppure serve la persona (finestra: «Usa questa», o la domanda sullo spessore del pezzo). La
calibrazione di prima resta sempre da parte.

Spessore: la calibrazione salvata vale per uno spessore («spessore_ref»); saputa l'altezza della telecamera
(«altezza_mm»), modello_ora() la porta allo spessore del pezzo di adesso (core/autocal_spessore.py).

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
from ..core import autocal_spessore as AS
from .. import fontscale
from ..theme import C
from freelasercut.i18n import tr  # noqa: E402

ATTESA_MS = 1500  # a macchina ferma, prima della foto «dopo» (il fumo si dirada, la camera si aggiorna)
FERMA_MS = 1000  # la testa deve restare nello stesso punto per questo tempo, con la scheda a riposo
FERMA_MAX_S = 180.0  # oltre, niente misura (la testa non è mai tornata ferma)
CHIAVE_ACCESA = "autocal_lavori_on"
CHIAVE_SPESSORE = "autocal_spessore"
CHIAVE_SPENTA_APPOSTA = "autocal_spenta_apposta"  # la persona ha tolto la spunta: non si riaccende da sola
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


def accendi(win, solo_se_mai_tolta=False):
    """Accende l'Autocalibrazione dopo una calibrazione riuscita. Se la persona ha tolto apposta la spunta, dopo una
    calibrazione di precisione resta com'è (solo_se_mai_tolta). -> True se l'ha accesa adesso."""
    if accesa(win):
        return False
    if solo_se_mai_tolta and (win.qs.value(CHIAVE_SPENTA_APPOSTA, False) in (True, "true")
                              or win.qs.value(CHIAVE_ACCESA, None) in (False, "false")):  # tolta con una versione prima
        return False
    win.qs.setValue(CHIAVE_ACCESA, True)
    win.qs.setValue(CHIAVE_SPENTA_APPOSTA, False)
    dlg = getattr(win, "_autocal_dlg", None)
    try:
        if dlg is not None and dlg.isVisible():
            dlg.chk.blockSignals(True)
            dlg.chk.setChecked(True)
            dlg.chk.blockSignals(False)
            dlg.aggiorna()
    except RuntimeError:
        pass
    return True


# ---------------------------------------------------------------------- spessore del pezzo
def spessore_ora(win):
    try:
        return max(0.0, float(win.qs.value(CHIAVE_SPESSORE, 3.0) or 0.0))
    except (TypeError, ValueError):
        return 3.0


def spessore_ref(cam):
    """Lo spessore per cui vale la calibrazione salvata, o None se non si sa."""
    d = getattr(cam, "saved", None) or {}
    v = d.get("spessore_ref", (d.get("dai_lavori") or {}).get("spessore_mm"))
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def altezza(cam):
    """Altezza della telecamera sul piano (mm), se è già stata ricavata; se no None."""
    d = getattr(cam, "saved", None) or {}
    h = d.get("altezza_mm")
    return float(h) if AS.altezza_valida(h) and spessore_ref(cam) is not None else None


def nadir(cam, modello=None):
    d = getattr(cam, "saved", None) or {}
    n = d.get("nadir_mm")
    try:
        return float(n[0]), float(n[1])
    except (TypeError, ValueError, IndexError):
        return AS.nadir_di(modello if modello is not None else cam.model)


def a_spessore(cam, modello, da, a):
    """modello portato dallo spessore «da» allo spessore «a»; uguale a prima se l'altezza non si sa."""
    h = altezza(cam)
    if modello is None or h is None or abs(da - a) < 1e-6 or not AS.altezza_valida(h, max(da, a)):
        return modello
    return AS.alza(modello, nadir(cam), h, da, a)


def cambia_spessore(win, mm):
    """Il pezzo di adesso è alto mm: la foto sotto il piano si adatta, se l'altezza della telecamera è nota."""
    win.qs.setValue(CHIAVE_SPESSORE, float(mm))
    cam = getattr(win, "camera", None)
    try:
        if cam is not None and altezza(cam) is not None:
            cam.mostra_spessore()
            if cam.align is not None:  # misurata sul pezzo di prima: su questo sposterebbe la foto
                cam.set_align(None)
            if cam.chk_live.isChecked():
                cam.snapshot()
    except Exception:  # noqa: BLE001
        pass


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
    if tuple(cam.model.frame_size) != (frame.shape[1], frame.shape[0]):  # 1.0: calibrata a un'altra risoluzione
        return "la telecamera dall'alto non è ancora calibrata"
    ox, oy = win._preview_offset(job)
    tratti = AL.tratti_accesi(pv.segs, ox, oy)
    if not len(tratti):
        return "nel lavoro non ci sono tratti col laser acceso"
    # lo spessore è quello di quando il lavoro parte: durante il lavoro si può già preparare un altro materiale
    win._autocal = {"prima": frame.copy(), "tratti": tratti, "teste": [_testa(win)], "t": time.time(),
                    "spessore": spessore_ora(win), "impronta": _impronta_ora()}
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
        if getattr(win.ctl, "job_active", False):  # la foto «dopo» mostrerebbe anche l'altro lavoro
            timer.stop()
            timer.deleteLater()
            _lascia_perdere(win, "è partito un altro lavoro")
            return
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
    if getattr(win.ctl, "job_active", False):
        _lascia_perdere(win, "è partito un altro lavoro")
        return
    try:
        cam, src = _sorgente(win)
        if src is None:
            _avviso_foto(win, False)
            return
        stato["teste"].append(_testa(win))
        if _impronta_ora() != stato["impronta"]:
            _lascia_perdere(win)
            return
        spessore = stato["spessore"]
        # allo spessore di questo pezzo, se l'altezza della telecamera è nota
        modello = cam.model if altezza(cam) is None else a_spessore(cam, cam.model, spessore_ref(cam), spessore)
        grossolana = grossolana_di(cam)
        bed = (float(win.profile.bed_x), float(win.profile.bed_y))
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
    detto = {"foto": False, "altro": False}

    def guarda():
        if not detto["foto"] and getattr(win.ctl, "job_active", False):
            detto["altro"] = True  # partito mentre si aspettava la foto: la testa può esserci davanti
        if not detto["foto"] and ("dopo" in stato or not th.is_alive()):
            # foto fatta: da qui il pezzo si può togliere, la misura continua da sola
            detto["foto"] = True
            _avviso_foto(win, False)
            win.statusBar().showMessage(_testo_misuro(), 10000)
            if not win.banner.isVisible():
                win.show_banner(_testo_misuro(), "info")
        if th.is_alive():
            return
        timer.stop()
        timer.deleteLater()
        if win.banner.isVisible() and win.banner_text.text() == _testo_misuro():
            win.banner.hide()
        es = risultato.get("esito")
        if es is None:
            return
        if detto["altro"]:
            _lascia_perdere(win, "è partito un altro lavoro")
            return
        es.spessore, es.base, es.partenza = spessore, cam.model, modello
        if _impronta_ora() != stato["impronta"]:
            _lascia_perdere(win)
            return
        concludi(win, es, stato, grossolana)

    timer.timeout.connect(guarda)
    timer.start(200)


def _lascia_perdere(win, perche="la calibrazione o la telecamera è cambiata nel frattempo"):
    """Dopo la partenza del lavoro qualcosa è cambiato (telecamera, calibrazione, un altro lavoro partito): la misura
    parlerebbe di una cosa che non c'è più, e non deve toccare la calibrazione di adesso."""
    _avviso_foto(win, False)
    win._autocal_nota = tr("Autocalibrazione: questo lavoro non viene misurato ({0})", tr(perche))
    win.statusBar().showMessage(win._autocal_nota, 10000)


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
    if dati.get("reticolo") == "nuovo":
        # calibrazione di precisione senza ancora un reticolato: vale dappertutto, e la correzione sposterebbe tutto il
        # piano. Oltre il limite di una zona già precisa decide la persona, come lì
        from ..core import autocal_reticolo as AR

        if (getattr(es, "scarto_max", None) or 0.0) > AR.CONFLITTO_MM:
            return False
    if (getattr(es, "scarto_max", None) or 0.0) > AL.GRANDE_MM:
        from ..core import autocal_reticolo as AR

        return dati.get("reticolo") == "aggiornato" and (dati.get("zona_q_prima") or 0.0) > AR.SICURO
    return True


def zero_sicuro(win):
    """La macchina sa davvero dov'è lo zero? Senza finecorsa lo zero è dove stava la testa all'accensione: un errore
    di qualche millimetro lì sembra un errore della telecamera."""
    return bool(getattr(win.profile, "homing", False) and getattr(win.ctl, "homed", False))


def cosa_fare(win, es, grossolana=False):
    """Dopo una misura: "entra" (la correzione entra da sola) | "bene" (niente da cambiare) | "niente" (non si è
    potuto misurare) | "zero" (corretta sarebbe, ma lo zero della macchina non è certo) | "spessore" (chiedere quanto
    è alto il pezzo) | "decidi" (finestra con la proposta)."""
    medio = None if es.scarto is None else math.hypot(*es.scarto)
    if not es.ok or es.proposta is None:
        if (es.scarto_max is not None and es.scarto_max < AL.SCARTO_MIN_MM) or (medio is not None and medio < GIA_BENE_MM):
            return "bene"
        return "decidi" if grossolana else "niente"
    if grossolana:
        return "entra"
    if not zero_sicuro(win):
        return "bene" if (es.scarto_max or 0.0) < 2 * GIA_BENE_MM else "zero"
    cam = win.camera
    ref, t = spessore_ref(cam), getattr(es, "spessore", spessore_ora(win))
    if altezza(cam) is None and ref is not None and abs(t - ref) >= AS.DIFF_ALTEZZA_MM and (es.scarto_max or 0.0) >= 0.5:
        return "spessore"  # spessore dichiarato diverso: non si corregge la zona, si ricava l'altezza
    da_vicino = _zona_gia_precisa(es)
    confermato = getattr(win, "_spessore_confermato", None)  # già chiesto: «è lo stesso spessore»
    if da_vicino and (confermato is None or abs(confermato - t) >= AS.DIVERSO_MM) and AS.sembra_spessore(es.zone, AS.nadir_misurato(es.zone, nadir(cam))):
        return "spessore"
    return "entra" if entra_da_sola(es, grossolana) else "decidi"


def _zona_gia_precisa(es):
    """La zona di questo lavoro era già stata misurata bene (o la calibrazione è di quelle precise dappertutto)."""
    from ..core import autocal_reticolo as AR

    d = es.dati or {}
    return d.get("reticolo") in ("nuovo", "conflitto") or (d.get("zona_q_prima") or 0.0) <= AR.SICURO


def concludi(win, es, stato, grossolana=False):
    """Mette in pratica cosa_fare(): registro, correzione, e una riga in basso oppure una finestra."""
    fare = cosa_fare(win, es, grossolana)
    if fare == "entra":
        prima = _impronta_ora()
        try:
            _usa(win, es, es.spessore, "da sola")
            es.da_sola = True
        except (OSError, ValueError):
            fare = "decidi"
    else:
        prima = _impronta_ora()
    es.dati["azione"] = fare
    _salva_ultima(win, stato, es, prima)
    win._autocal_ultima = (es, stato)
    mm = 0.0 if es.scarto is None else math.hypot(*es.scarto)
    if fare == "decidi":
        mostra(win, es, stato)
        return
    if fare == "spessore":
        from . import autocal_precisione

        autocal_precisione.chiedi_spessore(win, es, stato)
        return
    if fare == "entra":
        testo = tr("Autocalibrazione: corretta la zona di questo lavoro (era {0:.1f} mm fuori)", mm)
    elif fare == "bene":
        testo = tr("Autocalibrazione: scarto {0:.1f} mm, la calibrazione va bene", mm)
    elif fare == "zero":
        testo = tr("Autocalibrazione: scarto {0:.1f} mm, non corretto da solo perché lo zero della macchina non è certo "
                   "(per correggere: Laser → Telecamere → Autocalibrazione…)", mm)
    else:
        testo = tr("Autocalibrazione: questo lavoro non è servito a misurare ({0})", tr(es.motivo))
    win._autocal_nota = testo
    win.statusBar().showMessage(testo, 12000)
    if fare != "bene":  # corretta o non misurata: la persona deve saperlo, la riga in basso può sfuggire
        _dillo(win, testo, "info" if fare == "entra" else "warn")
    aperta = getattr(win, "_autocal_dlg", None)
    try:
        if aperta is not None and aperta.isVisible():  # era già aperta: si aggiorna, non se ne apre un'altra
            aperta.es, aperta.stato, aperta.usata = es, stato, False
            aperta.aggiorna()
    except RuntimeError:
        pass


def _dillo(win, testo, tono):
    """L'esito nella barra in alto; da lì si apre la finestra con la foto. Un avviso più importante non si copre."""
    try:
        if win.banner.isVisible() and win.banner_text.text() != _testo_misuro():
            return
        win.show_banner(testo, tono, [(tr("Vedi"), lambda: (win.banner.hide(), mostra(win)))])
        if tono == "info":
            QTimer.singleShot(20000, lambda: win.banner.hide() if win.banner_text.text() == testo else None)
    except Exception:  # noqa: BLE001
        pass


def _testo_misuro():
    return tr("Autocalibrazione: foto fatta, ora puoi togliere il pezzo. Misuro la telecamera, può volerci un minuto…")


def _impronta_ora():
    from ..camera import camera_file

    return AL.impronta(camera_file())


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
            tr("la calibrazione o la telecamera è cambiata nel frattempo"), tr("è partito un altro lavoro"),
            tr("lo spessore del pezzo era un altro"),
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
               "vero. Rifai la calibrazione (meglio con un fondo uniforme sul piano e buona luce) oppure usa uno "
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


def _salva_ultima(win, stato, es, impronta=None):
    """Registro (solo numeri) e, solo su questo PC, le due foto dell'ultima misura (per i rapporti dei tester)."""
    try:
        from ..camera import camera_file

        AL.registra(os.path.join(_config(), "autocal_lavori.jsonl"), es, getattr(win.profile, "name", ""),
                    AL.impronta(camera_file()) if impronta is None else impronta)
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
    ref = spessore_ref(cam)
    if altezza(cam) is None or (es.dati or {}).get("reticolo") == "conflitto":
        ref = float(spessore or 0.0)  # la calibrazione nuova vale per questo pezzo
        # telecamera mossa: l'altezza ricavata prima non vale più, si riparte
    else:
        extra.update({k: cam.saved[k] for k in ("altezza_mm", "nadir_mm") if k in cam.saved})
    extra["spessore_ref"] = float(ref)
    proposta, h, t = es.proposta, altezza(cam), float(spessore or 0.0)
    if h is not None and abs(t - ref) >= 1e-6:
        base, partenza = getattr(es, "base", None), getattr(es, "partenza", None)
        if base is cam.model and partenza is not None and partenza is not base:
            proposta = AS.riporta(base, partenza, proposta, nadir(cam), h, ref, t)
        else:
            proposta = a_spessore(cam, proposta, t, ref)
    extra["method"] = "dai lavori"
    extra["dai_lavori"] = {"spessore_mm": float(spessore or 0.0), "fiducia": es.fiducia, "come": come,
                           "zona": None if es.zona is None else [round(float(v), 1) for v in es.zona],
                           "modo": es.modo, "data": time.strftime("%Y-%m-%d %H:%M")}
    AL.sostituisci(camera_file(), proposta, extra)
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
        # 0) l'esito dell'ultimo lavoro, la prima cosa che si legge (Ale, 22/12: era una riga in fondo al testo)
        self.esito = QLabel()
        self.esito.setWordWrap(True)
        self.esito.setTextFormat(Qt.RichText)
        self.esito.hide()
        lay.addWidget(self.esito)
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
            "• " + tr("Puoi lasciarla sempre accesa: se è tutto a posto dice solo una riga in basso, e questa finestra si "
                      "apre quando c'è da decidere."),
            "• " + tr("Serve una telecamera dall'alto, fissa, che guarda il piano, già calibrata una volta."),
            "• " + tr("Buona luce, uguale prima e dopo; a fine lavoro la testa non deve coprire il disegno."),
            "• " + tr("Nei primi lavori usa materiale chiaro (legno chiaro, cartone): le incisioni si vedono meglio."),
        ]))
        spiega.setWordWrap(True)
        spiega.setTextFormat(Qt.RichText)
        spiega.setStyleSheet("color: %s;" % C["muted"])
        lay.addWidget(spiega)
        self.spiega = spiega
        self.b_come = QPushButton(tr("Come funziona"))
        self.b_come.setCheckable(True)
        self.b_come.setChecked(es is None)
        self.b_come.toggled.connect(self._come)
        spiega.setVisible(es is None)
        riga_cal = QHBoxLayout()
        self.b_calibra = QPushButton(tr("Calibra la telecamera…"))
        self.b_calibra.setToolTip(tr("Tutti i modi di calibrare la telecamera che guarda il piano dall'alto"))
        self.b_calibra.clicked.connect(self._calibra)
        self.b_precisione = QPushButton(tr("Precisione e ultime misure…"))
        self.b_precisione.setToolTip(tr("Quanto è precisa la calibrazione, zona per zona, e le ultime misure fatte"))
        self.b_precisione.clicked.connect(self._precisione)
        riga_cal.addWidget(self.b_calibra)
        riga_cal.addWidget(self.b_precisione)
        riga_cal.addWidget(self.b_come)
        riga_cal.addStretch(1)
        lay.addLayout(riga_cal)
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
        self.spessore.setValue(spessore_ora(win))
        self.spessore.setToolTip(tr("Quanto è alto il pezzo che stai lavorando: un pezzo più alto si vede spostato "
                                    "nella foto"))
        self.spessore.valueChanged.connect(lambda v: cambia_spessore(win, v))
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
        self.win.qs.setValue(CHIAVE_SPENTA_APPOSTA, not on)
        self.aggiorna()

    def _calibra(self):
        if calibra_adesso_ok(self.win):
            self.win.calibra_piano_dialog()
        else:
            self.win.camera_calibration("alto")

    def _precisione(self):
        from . import autocal_precisione

        dlg = autocal_precisione.PrecisioneDialog(self.win, self)
        dlg.exec()
        butta(dlg)

    def _come(self, on):
        self.spiega.setVisible(on)
        self.adjustSize()

    # ------------------------------------------------------------------ contenuto
    def _mostra_esito(self):
        """In alto e in grande: corretta, pronta da confermare, a posto, oppure non misurata (e la foto resta com'era)."""
        es = self.es
        if es is None:
            self.esito.hide()
            return
        mm = 0.0 if es.scarto is None else math.hypot(*es.scarto)
        if getattr(es, "da_sola", False) or getattr(self, "usata", False):
            col, t, sotto = "#2FA36B", "✔ " + tr("Telecamera corretta con questo lavoro"), tr(
                "Prima era fuori di {0:.1f} mm: ora la foto combacia con l'incisione.", mm)
        elif es.ok and es.proposta is not None:
            col, t, sotto = "#E0A030", tr("Correzione pronta: decidi tu"), tr(
                "Il verde mostra dove cade il disegno con la correzione. Se combacia con l'incisione, premi «Usa questa».")
        elif (es.scarto_max is not None and es.scarto_max < AL.SCARTO_MIN_MM) or (es.scarto is not None and mm < GIA_BENE_MM):
            col, t, sotto = "#2FA36B", "✔ " + tr("La telecamera è già precisa"), ""
        else:
            col, t, sotto = "#E5484D", "✖ " + tr("Questo lavoro non sono riuscito a misurarlo"), tr(
                "La calibrazione è rimasta com'era: la foto può essere ancora fuori posto.") + " " + tr("Motivo: {0}.", tr(es.motivo).rstrip("."))
        self.esito.setText(fontscale.css("<div style='font-size:19px; font-weight:600; color:%s'>" % col) + t + "</div>"
                           + ("<div>%s</div>" % sotto if sotto else ""))
        self.esito.show()

    def aggiorna(self):
        from ..camera import camera_file

        es = self.es
        cam = getattr(self.win, "camera", None)
        calibrata = getattr(cam, "model", None) is not None
        adesso = calibra_adesso_ok(self.win)
        self.b_calibra.setObjectName("" if calibrata else "primary")
        self.b_calibra.style().unpolish(self.b_calibra)
        self.b_calibra.style().polish(self.b_calibra)
        righe = []
        if not calibrata and not adesso:
            righe.append("<b>" + tr("Prima calibra la telecamera dall'alto una volta") + "</b>: " + tr(
                "l'autocalibrazione corregge una calibrazione che c'è già."))
        elif not calibrata:
            righe.append("<b>" + tr("La telecamera dall'alto non è ancora calibrata.") + "</b> " + tr(
                "Premi «Calibra la telecamera…» e scegli come: basta una calibrazione approssimata, si sistema da sola "
                "già dal primo lavoro."))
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
        self._mostra_esito()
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
    def _disegna(self):
        """La foto di dopo con il disegno sopra: arancio con la calibrazione di adesso, verde con la proposta."""
        es, st = self.es, self.stato or {}
        dopo = st.get("dopo")
        if es is None or dopo is None or es.punti is None or not len(es.punti):
            self.foto.hide()
            return
        img = dopo.copy()
        modelli = []
        vecchio = self.win.camera.modello_ora() if getattr(self.win.camera, "model", None) is not None else None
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
            _usa(self.win, es, getattr(es, "spessore", self.spessore.value()), "usa questa")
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
    elif v["metodo"] == "a mano":
        tipo = tr("prima calibrazione a mano (approssimata)")
    elif v["grossolana"] or v["metodo"] == "testa":
        tipo = tr("prima calibrazione automatica (approssimata)")
    elif v["metodo"] == "dai lavori":
        tipo = tr("affinata con i lavori")
    else:
        tipo = tr(v["metodo"]) if v["metodo"] else tr("calibrazione")
    t = "%s — %s" % (q, tipo)
    if v["errore_mm"] is not None and not (v["grossolana"] or v["metodo"] in ("testa", "clic sulla testa", "a mano")):
        t += " — " + tr("errore {0:.2f} mm", v["errore_mm"])
    if v["in_uso"]:
        t += "   ✔ " + tr("in uso")
    return t


def butta(dlg):
    """Una finestra a domanda già chiusa: via subito, dal filo della finestra. Lasciata al riordino automatico
    della memoria verrebbe distrutta quando capita e dal filo che capita, anche uno secondario: con Qt non si può
    (programma chiuso di colpo tre volte il 22/12, sempre con finestre del clic già chiuse in attesa)."""
    try:
        for tm in dlg.findChildren(QTimer):
            tm.stop()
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
