# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.7, funzione in prova (Ale, 29/11/2026): prova e taratura del rilevatore in testa, dentro FreeLaserCut.

È la finestra del programma di prova 0.2 del 28/11/2026 portata qui: stessa logica (`freelasercut/rilevatore.py`),
testi traducibili. Si apre solo con le funzioni in prova sbloccate. Che cosa fa: trova da sola la scheda e la camera
del rilevatore, accende la linea rossa e misura dove cade nella foto; con due misure (testa alla distanza di lavoro,
poi uno spessore noto appoggiato) impara a dire quanto dista il piano, cioè se la testa è troppo alta o troppo bassa
e quanto è spesso il materiale. Non comanda mai l'incisore.

Una camera la può usare un programma solo: mentre questa finestra è aperta le telecamere di FreeLaserCut (piano e
testa) restano chiuse, e alla chiusura quella del piano viene riaperta com'era."""
import json
import os
import queue
import sys
import time
import traceback
import zipfile

import numpy as np
from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from .. import rilevatore as R
from freelasercut.i18n import tr  # noqa: E402

MEDIA = 4  # misure mediate per lo zero e per lo spessore


def numero(v, cifre=1):
    return ("%.*f" % (cifre, v)).replace(".", ",")


class Lavoratore(QThread):
    """Tutto ciò che tocca scheda e camera sta in questo filo: la finestra resta sempre pronta."""
    foto = Signal(QImage)
    misura = Signal(dict)
    scheda = Signal(dict)
    avviso = Signal(str)
    collegato = Signal(dict)

    def __init__(self, imp, crea_scheda=None, crea_camera=None, cerca_camera=None, salva=None):
        super().__init__()
        self.imp = imp
        self.coda = queue.Queue()
        self.vivo = True
        self.crea_scheda = crea_scheda or (lambda: R.Scheda.cerca())
        self.crea_camera = crea_camera or (lambda i: R.Camera(i))
        self.cerca_camera = cerca_camera or R.trova_camera
        self.salva = salva or R.salva_impostazioni
        self.s = None
        self.cam = None
        self.misurando = False
        self.raccolta = None  # ("zero" | "spessore", valore, [u...])
        self.spenta = None  # ultima foto a linea spenta
        self.ultima = {}

    def chiedi(self, *cosa):
        self.coda.put(cosa)

    # ---------------------------------------------------------------- collegamento
    def _collega(self):
        self._stacca()
        self.avviso.emit(tr("Cerco la scheda del rilevatore…"))
        self.s = self.crea_scheda()
        if self.s is None:
            self.avviso.emit(tr("Non trovo la scheda del rilevatore. Controlla il cavo USB (deve portare i dati) e che "
                                "Arduino IDE sia chiuso. Riprovo fra poco."))
            return False
        self.s.linea(False)
        self.s.colore(*self.imp.get("colore", R.BIANCO_CALDO))
        st = self.s.luce(self.imp.get("luce", 30))
        self.scheda.emit(st)
        quale = self.imp.get("camera")
        if quale is None or quale == "auto":
            self.avviso.emit(tr("Cerco la camera del rilevatore: accendo e spengo la linea rossa…"))
            self.s.luce(0)
            quale, _punti = self.cerca_camera(self.s)
            self.s.luce(self.imp.get("luce", 30))
            if quale is None:
                self.avviso.emit(tr("Non vedo la linea rossa in nessuna camera. Scegli la camera a mano qui a destra "
                                    "(e controlla che la lente guardi un piano a pochi centimetri)."))
                quale = 0
        try:
            self.cam = self.crea_camera(int(quale))
        except Exception as e:  # noqa: BLE001  camera occupata o staccata
            self.avviso.emit(tr("La camera {0} non si apre ({1}). È usata da un altro programma?", quale, e))
            self._stacca()
            return False
        bloccata = True
        if self.imp.get("esposizione_auto", True):
            self.cam.esposizione_automatica()
        else:
            bloccata = self.cam.blocca_esposizione(self.imp.get("esposizione", -7))
        w, h = self.cam.misura()
        self.collegato.emit(dict(camera=int(quale), misura=(w, h), bloccata=bloccata,
                                 versione=self.s.ultimo.get("versione", "?")))
        self.avviso.emit(tr("Collegato.") if bloccata else tr(
            "Collegato. Questa camera non permette di bloccare l'esposizione: la misura funziona lo stesso, ma tieni "
            "la luce costante."))
        return True

    def _stacca(self):
        if self.s is not None:
            try:
                self.s.linea(False)
            except Exception:  # noqa: BLE001  scheda staccata: non c'è più niente da spegnere
                pass
            self.s.chiudi()
        if self.cam is not None:
            self.cam.chiudi()
        self.s = self.cam = self.spenta = None

    # ---------------------------------------------------------------- ciclo
    def run(self):
        prossimo_stato = 0.0
        while self.vivo:
            try:
                if self.s is None or self.cam is None:
                    if not self._collega():
                        self._dormi(2.0)
                        continue
                self._comandi()
                if self.s is None:
                    continue
                if self.misurando:
                    self._una_misura()
                else:
                    f = self.cam.foto()
                    if f is None:
                        raise RuntimeError(tr("la camera non manda più immagini"))
                    self._mostra(f, None)
                    self.msleep(60)
                if time.monotonic() > prossimo_stato:
                    self.scheda.emit(self.s.stato())
                    prossimo_stato = time.monotonic() + 2.0
            except Exception as e:  # noqa: BLE001  cavo staccato, camera persa: si riprova
                self.avviso.emit(tr("Collegamento perso: {0}. Riprovo…", e))
                self.ultima["errore"] = traceback.format_exc()
                self._stacca()
                self._dormi(1.5)
        self._stacca()

    def _dormi(self, secondi):
        fine = time.monotonic() + secondi
        while self.vivo and time.monotonic() < fine:
            self.msleep(50)
            try:
                c = self.coda.get_nowait()
                if c[0] == "camera":
                    self.imp["camera"] = c[1]
            except queue.Empty:
                pass

    def _comandi(self):
        while True:
            try:
                c = self.coda.get_nowait()
            except queue.Empty:
                return
            nome = c[0]
            if nome == "luce":
                self.imp["luce"] = c[1]
                self.scheda.emit(self.s.luce(c[1]))
            elif nome == "misura":
                self.misurando = bool(c[1])
                self.spenta = None
                if not self.misurando:
                    self.s.linea(False)
                    self.raccolta = None
            elif nome == "esposizione":
                self.imp["esposizione"], self.imp["esposizione_auto"] = c[1], c[2]
                if c[2]:
                    self.cam.esposizione_automatica()
                else:
                    self.cam.blocca_esposizione(c[1])
            elif nome in ("zero", "spessore"):
                self.misurando = True
                self.raccolta = (nome, c[1], [])
            elif nome == "camera":
                self.imp["camera"] = c[1]
                self._stacca()
                return
            elif nome == "ricollega":
                self._stacca()
                return

    def _una_misura(self):
        accesa, spenta, _cambiata = R.coppia(self.cam, self.s, self.spenta)
        self.spenta = spenta
        if accesa is None or spenta is None:
            raise RuntimeError(tr("la camera non manda più immagini"))
        linea = R.trova_linea(accesa, spenta)
        self.ultima.update(accesa=accesa, spenta=spenta, linea=linea)
        self._mostra(accesa, linea)
        tar = R.Taratura.da_dizionario(self.imp.get("taratura"))
        m = dict(visto=linea is not None)
        if linea is not None:
            u = linea.u_relativa()
            m.update(u=u, gradi=linea.gradi,
                     larghezza=linea.larghezza / (linea.misura[0] if linea.verticale else linea.misura[1]),
                     copertura=linea.copertura, saturo=linea.saturo, verticale=linea.verticale,
                     distanza=tar.distanza(u), scarto=tar.scarto_mm(u))
            if self.raccolta is not None:
                self.raccolta[2].append(u)
                m["raccolta"] = (len(self.raccolta[2]), MEDIA)
                if len(self.raccolta[2]) >= MEDIA:
                    self._chiudi_raccolta(tar, linea.verticale)
        elif self.raccolta is not None:
            m["raccolta"] = (len(self.raccolta[2]), MEDIA)
        self.misura.emit(m)

    def _chiudi_raccolta(self, tar, verticale):
        cosa, valore, us = self.raccolta
        self.raccolta = None
        u = float(np.median(us))
        sparsi = float(np.max(us) - np.min(us))
        try:
            if sparsi > 0.01:
                raise ValueError(tr("la linea si muove troppo fra una foto e l'altra (testa ferma? luce costante?)"))
            if verticale:
                raise ValueError(tr("la linea rossa è girata: deve attraversare la foto da sinistra a destra"))
            if cosa == "zero":
                tar.h0 = float(valore)
                tar.azzera(u, verticale)
                self.avviso.emit(tr("Zero fatto a {0} mm. Ora appoggia sotto la linea uno spessore noto e premi il "
                                    "passo 2.", numero(tar.h0)))
            else:
                tar.con_spessore(u, valore)
                vic, lon = tar.campo()
                self.avviso.emit(tr("Taratura completa: 1 mm sposta la linea del {0}% della foto; misura da {1} a {2} "
                                    "mm dalla lente.", numero(100 * tar.sensibilita(), 2), numero(vic),
                                    tr("oltre 200") if lon > 200 else numero(lon)))
            self.imp["taratura"] = tar.come_dizionario()
            self.salva(self.imp)
        except ValueError as e:
            self.avviso.emit(tr("Non riuscito: {0}.", e))

    def _mostra(self, bgr, linea):
        import cv2

        h, w = bgr.shape[:2]
        k = 960.0 / w
        img = cv2.resize(bgr, (960, int(round(h * k))), interpolation=cv2.INTER_AREA)
        cv2.line(img, (480, 0), (480, img.shape[0]), (90, 90, 90), 1)
        if linea is not None:
            cv2.polylines(img, [(linea.curva() * k).round().astype(np.int32)], False, (0, 255, 0), 2)
            c = linea.curva(3)[1] * k
            cv2.circle(img, (int(c[0]), int(c[1])), 7, (0, 255, 255), 2)
        rgb = np.ascontiguousarray(img[:, :, ::-1])
        self.foto.emit(QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.shape[1] * 3,
                              QImage.Format.Format_RGB888).copy())

    def ferma(self):
        self.vivo = False
        self.wait(4000)


def _chiudi_camere(win):
    """Chiude le telecamere di FreeLaserCut (una camera la usa un programma solo). -> che cosa era aperto."""
    pannello = getattr(win, "camera", None)
    era = {"piano": False, "testa": False}
    if pannello is None:
        return era
    try:
        if getattr(pannello, "src", None) is not None:
            era["piano"] = True
            pannello._close_src()
        testa = getattr(pannello, "head", None)
        if testa is not None and getattr(testa, "src", None) is not None:
            era["testa"] = True
            testa.close_src()
    except Exception:  # noqa: BLE001  una camera che non si chiude non deve impedire la prova
        pass
    return era


def _riapri_camere(win, era):
    pannello = getattr(win, "camera", None)
    if pannello is None or not era.get("piano"):
        return
    try:
        pannello.on_select(pannello.combo.currentIndex())
    except Exception:  # noqa: BLE001  la persona la risceglie dal pannello Camera
        pass


class RilevatoreDialog(QDialog):
    def __init__(self, win=None, lavoratore=None, imp=None):
        super().__init__(win)
        self.win = win
        self.imp = imp if imp is not None else R.carica_impostazioni()
        self.setWindowTitle(tr("Rilevatore in testa: prova e taratura (in prova)"))
        self.ultima_misura = {}
        self.ultimo_stato = {}
        self.ultimo_collegamento = None
        self.storia = []
        self._camere = _chiudi_camere(win)
        self._finito = False
        # FreeLaserCut riapre da solo la telecamera scelta quando finisce di elencare le camere (all'avvio o con ⟳):
        # finché questa finestra è aperta la si richiude, altrimenti la toglierebbe al rilevatore
        self._guardia = QTimer(self)
        self._guardia.setInterval(700)
        self._guardia.timeout.connect(self._tieni_chiuse)
        self._guardia.start()

        self.spiega = QLabel(tr(
            "La linea rossa misura la distanza fra la lente del rilevatore e quello che c'è sotto: serve a mettere la "
            "testa all'altezza giusta (fuoco) e a leggere lo spessore del materiale. Si tara una volta per ogni altezza "
            "di montaggio, in due passi. Mentre questa finestra è aperta le telecamere di FreeLaserCut restano chiuse. "
            "Non guardare dentro il laser a linea."))
        self.spiega.setWordWrap(True)
        self.spiega.setObjectName("muted")
        self.vista = QLabel(tr("In attesa della camera…"))
        self.vista.setMinimumSize(560, 315)
        self.vista.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.vista.setStyleSheet("background: #111111; color: #aaaaaa;")
        self.esito = QLabel("—")
        f = self.esito.font()
        f.setPointSizeF(f.pointSizeF() * 1.6)
        f.setBold(True)
        self.esito.setFont(f)
        self.esito.setWordWrap(True)
        self.dettagli = QLabel("")
        self.dettagli.setWordWrap(True)
        self.avviso = QLabel("")
        self.avviso.setWordWrap(True)
        self.avviso.setObjectName("notice")

        # --- collegamento
        g1 = QGroupBox(tr("Collegamento"))
        self.l_scheda = QLabel(tr("Scheda: —"))
        self.l_scheda.setWordWrap(True)
        self.l_cam = QLabel(tr("Camera: —"))
        self.scelta_cam = QComboBox()
        self.scelta_cam.addItem(tr("Camera: trovala da sola"), "auto")
        for i in range(6):
            self.scelta_cam.addItem(tr("Camera {0}", i), i)
        self.b_ric = QPushButton(tr("Cerca di nuovo"))
        v = QVBoxLayout(g1)
        for wdg in (self.l_scheda, self.l_cam, self.scelta_cam, self.b_ric):
            v.addWidget(wdg)

        # --- luce e linea
        g2 = QGroupBox(tr("Luce, linea rossa, esposizione"))
        self.luce = QSlider(Qt.Orientation.Horizontal)
        self.luce.setRange(0, 100)
        self.luce.setValue(int(self.imp.get("luce", 30)))
        self.l_luce = QLabel()
        self.c_misura = QCheckBox(tr("Linea rossa accesa: misura continua"))
        self.espo = QSlider(Qt.Orientation.Horizontal)
        self.espo.setRange(-12, -2)
        self.espo.setValue(int(self.imp.get("esposizione", -7)))
        self.c_auto = QCheckBox(tr("Esposizione automatica"))
        self.c_auto.setChecked(bool(self.imp.get("esposizione_auto", True)))
        self.l_espo = QLabel()
        gl = QGridLayout(g2)
        gl.addWidget(self.l_luce, 0, 0)
        gl.addWidget(self.luce, 0, 1)
        gl.addWidget(self.l_espo, 1, 0)
        gl.addWidget(self.espo, 1, 1)
        gl.addWidget(self.c_auto, 2, 0, 1, 2)
        gl.addWidget(self.c_misura, 3, 0, 1, 2)

        # --- taratura
        g3 = QGroupBox(tr("Taratura (una volta per ogni altezza di montaggio)"))
        tar = R.Taratura.da_dizionario(self.imp.get("taratura"))
        self.h0 = QDoubleSpinBox()
        self.h0.setRange(15.0, 200.0)
        self.h0.setDecimals(1)
        self.h0.setSuffix(" mm")
        self.h0.setValue(tar.h0)
        self.b_zero = QPushButton(tr("1 · Zero: la testa è alla distanza giusta"))
        self.spess = QDoubleSpinBox()
        self.spess.setRange(0.3, 50.0)
        self.spess.setDecimals(2)
        self.spess.setSuffix(" mm")
        self.spess.setValue(float(self.imp.get("spessore_prova", 3.0)))
        self.b_spess = QPushButton(tr("2 · Ho appoggiato lo spessore: misura"))
        self.l_tar = QLabel()
        self.l_tar.setWordWrap(True)
        # Ale, 29/11: «non c'è modo di definire la distanza obiettivo?» C'era, ma non si capiva: lo dice questa riga
        self.l_dist = QLabel(tr("La distanza la decidi tu: scrivi quella fra la lente e il piano sulla tua macchina "
                                "(c'è chi lavora a 30 mm e chi a 90). Se alzi o abbassi il rilevatore, cambia il numero "
                                "e rifai i due passi."))
        self.l_dist.setWordWrap(True)
        self.l_dist.setObjectName("muted")
        gt = QGridLayout(g3)
        gt.addWidget(self.l_dist, 0, 0, 1, 2)
        gt.addWidget(QLabel(tr("Distanza lente–piano")), 1, 0)
        gt.addWidget(self.h0, 1, 1)
        gt.addWidget(self.b_zero, 2, 0, 1, 2)
        gt.addWidget(QLabel(tr("Spessore di prova")), 3, 0)
        gt.addWidget(self.spess, 3, 1)
        gt.addWidget(self.b_spess, 4, 0, 1, 2)
        gt.addWidget(self.l_tar, 5, 0, 1, 2)

        self.b_rapporto = QPushButton(tr("Salva un rapporto sul Desktop"))
        destra = QVBoxLayout()
        for wdg in (g1, g2, g3, self.b_rapporto):
            destra.addWidget(wdg)
        destra.addStretch(1)
        colonna = QWidget()
        colonna.setLayout(destra)
        colonna.setFixedWidth(360)
        sinistra = QVBoxLayout()
        sinistra.addWidget(self.spiega)
        sinistra.addWidget(self.vista, 1)
        sinistra.addWidget(self.esito)
        sinistra.addWidget(self.dettagli)
        sinistra.addWidget(self.avviso)
        tutto = QHBoxLayout(self)
        tutto.addLayout(sinistra, 1)
        tutto.addWidget(colonna)

        self.lav = lavoratore or Lavoratore(self.imp)
        self.lav.foto.connect(self._foto)
        self.lav.misura.connect(self._misura)
        self.lav.scheda.connect(self._stato)
        self.lav.avviso.connect(self.avviso.setText)
        self.lav.collegato.connect(self._collegato)
        self.luce.valueChanged.connect(self._luce)
        self.espo.valueChanged.connect(self._espo)
        self.c_auto.toggled.connect(self._espo)
        self.c_misura.toggled.connect(lambda si: self.lav.chiedi("misura", si))
        self.b_zero.clicked.connect(lambda *_: self._zero())
        self.b_spess.clicked.connect(lambda *_: self._spessore())
        self.scelta_cam.activated.connect(lambda _i: self.lav.chiedi("camera", self.scelta_cam.currentData()))
        self.b_ric.clicked.connect(lambda *_: self.lav.chiedi("ricollega"))
        self.b_rapporto.clicked.connect(lambda *_: self._rapporto())
        self._luce(manda=False)
        self._espo(manda=False)
        self._taratura()
        self.resize(1120, 680)
        self.lav.start()

    # ---------------------------------------------------------------- dal lavoratore
    def _foto(self, img):
        self.vista.setPixmap(QPixmap.fromImage(img).scaled(self.vista.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                           Qt.TransformationMode.SmoothTransformation))

    def _collegato(self, d):
        testo = tr("Camera {0} · {1}×{2}", d["camera"], d["misura"][0], d["misura"][1])
        if not d["bloccata"]:
            testo += " · " + tr("esposizione non bloccabile")
        self.l_cam.setText(testo)
        self.imp["camera"] = d["camera"]
        self.ultimo_collegamento = d
        self.lav.salva(self.imp)

    def _stato(self, st):
        self.ultimo_stato = st
        pezzi = [tr("Scheda collegata")]
        if "T" in st:
            pezzi.append("%s °C" % numero(st["T"]))
        if "H" in st:
            pezzi.append(tr("umidità {0}%", int(st["H"])))
        if "INC" in st:
            pezzi.append(tr("inclinazione {0}°", numero(st["INC"])))
        self.l_scheda.setText(" · ".join(pezzi))

    def _colore(self, colore):
        self.esito.setStyleSheet("color: %s;" % colore if colore else "")

    def _misura(self, m):
        self.ultima_misura = m
        self.storia = (self.storia + [dict(m, t=time.time())])[-200:]
        if "raccolta" in m:
            self.esito.setText(tr("Sto misurando… {0} di {1}", m["raccolta"][0], m["raccolta"][1]))
            self._colore("")
        elif not m.get("visto"):
            self.esito.setText(tr("Non vedo la linea rossa"))
            self._colore("#c62828")
            self.dettagli.setText(tr("La lente deve guardare un piano a pochi centimetri. Se la linea c'è ma è debole, "
                                     "abbassa la luce o l'esposizione."))
            return
        elif m.get("scarto") is not None:
            self.esito.setText(R.consiglio(m["scarto"]))
            self._colore("#2e7d32" if abs(m["scarto"]) <= 0.3 else "#ef6c00")
        else:
            self.esito.setText(tr("Linea vista: manca la taratura (passi 1 e 2)"))
            self._colore("")
        if m.get("visto"):
            r = [tr("linea al {0}% del lato {1}", numero(100 * m["u"]), tr("lungo") if m["verticale"] else tr("corto")),
                 tr("larga {0}%", numero(100 * m["larghezza"])), tr("inclinata {0}°", numero(m["gradi"]))]
            if m.get("distanza") is not None:
                r.insert(0, tr("distanza lente–piano {0} mm (scarto {1} mm, spessore sul piano {2} mm)",
                               numero(m["distanza"], 2), numero(m["scarto"], 2), numero(-m["scarto"], 2)))
            if m["verticale"]:
                r.insert(0, tr("LA LINEA È GIRATA: così non misura. Ruota il laser a linea (o la sua ghiera) finché "
                               "nella foto la linea diventa orizzontale, da sinistra a destra"))
            if m["saturo"] > 0.5:
                r.append(tr("linea BRUCIATA: abbassa l'esposizione"))
            if m["larghezza"] > 0.04:
                r.append(tr("linea LARGA: metti a fuoco il laser a linea con la ghiera"))
            if not 0.12 <= m["u"] <= 0.88:
                r.append(tr("linea vicina al BORDO della foto: poco margine di misura"))
            self.dettagli.setText(" · ".join(r))
        self._taratura()

    # ---------------------------------------------------------------- comandi
    def _luce(self, *_a, manda=True):
        v = self.luce.value()
        self.l_luce.setText(tr("Luce {0}%", v))
        if manda:
            self.lav.chiedi("luce", v)

    def _espo(self, *_a, manda=True):
        auto = self.c_auto.isChecked()
        self.espo.setEnabled(not auto)
        self.l_espo.setText(tr("Esposizione {0}", tr("auto") if auto else self.espo.value()))
        if manda:
            self.lav.chiedi("esposizione", self.espo.value(), auto)

    def _zero(self):
        self.c_misura.setChecked(True)
        self.lav.chiedi("zero", self.h0.value())

    def _spessore(self):
        self.imp["spessore_prova"] = self.spess.value()
        self.c_misura.setChecked(True)
        self.lav.chiedi("spessore", self.spess.value())

    def _taratura(self):
        tar = R.Taratura.da_dizionario(self.imp.get("taratura"))
        if tar.completa:
            vic, lon = tar.campo()
            self.l_tar.setText(tr("Taratura del {0} a {1} mm: 1 mm = {2}% della foto; misura da {3} a {4} mm.",
                                  tar.quando, numero(tar.h0), numero(100 * tar.sensibilita(), 2), numero(vic),
                                  tr("oltre 200") if lon > 200 else numero(lon)))
        elif tar.azzerata:
            self.l_tar.setText(tr("Zero fatto ({0}). Manca il passo 2 con lo spessore di prova.", tar.quando))
        else:
            self.l_tar.setText(tr("Non ancora tarato."))

    def _rapporto(self, cartella=None):
        """Due foto (linea accesa e spenta) e i numeri della misura in uno zip sul Desktop: resta sul computer, lo
        manda la persona se vuole. Dentro non ci sono porte né nomi."""
        try:
            import cv2

            dove = cartella or os.path.join(os.path.expanduser("~"), "Desktop")
            if not os.path.isdir(dove):
                dove = R.cartella_dati()
            nome = os.path.join(dove, "rapporto_rilevatore_%s.zip" % time.strftime("%Y%m%d_%H%M%S"))
            u = dict(self.lav.ultima)
            with zipfile.ZipFile(nome, "w", zipfile.ZIP_DEFLATED) as z:
                for k in ("accesa", "spenta"):
                    if u.get(k) is not None:
                        ok, buf = cv2.imencode(".jpg", u[k], [cv2.IMWRITE_JPEG_QUALITY, 92])
                        if ok:
                            z.writestr("foto_linea_%s.jpg" % k, buf.tobytes())
                from .. import __version__

                dati = dict(programma=R.VERSIONE, freelasercut=__version__, quando=time.strftime("%Y-%m-%d %H:%M:%S"),
                            impostazioni=self.imp, scheda=self.ultimo_stato, collegamento=self.ultimo_collegamento,
                            ultima_misura=self.ultima_misura, storia=self.storia[-60:], errore=u.get("errore"),
                            avviso=self.avviso.text(), opencv=cv2.__version__, python=sys.version.split()[0])
                z.writestr("rapporto.json", json.dumps(dati, indent=1, ensure_ascii=False, default=str))
            self.avviso.setText(tr("Rapporto salvato: {0}", nome))
            return nome
        except Exception as e:  # noqa: BLE001  disco pieno, cartella protetta
            QMessageBox.warning(self, tr("Rapporto"), tr("Non sono riuscito a salvare il rapporto: {0}", e))
            return None

    def _tieni_chiuse(self):
        era = _chiudi_camere(self.win)
        self._camere = {k: self._camere.get(k) or era.get(k) for k in ("piano", "testa")}

    def _fine(self):
        """Una volta sola, comunque si chiuda la finestra (X, Esc): ferma il filo, spegne la linea, riapre la camera."""
        if self._finito:
            return
        self._finito = True
        self._guardia.stop()
        self.imp["luce"] = self.luce.value()
        try:
            self.lav.salva(self.imp)
        except Exception:  # noqa: BLE001  le impostazioni si rifanno
            pass
        self.lav.ferma()
        _riapri_camere(self.win, self._camere)
        if self.win is not None and getattr(self.win, "_rilevatore_dlg", None) is self:
            self.win._rilevatore_dlg = None

    def done(self, r):
        self._fine()
        super().done(r)

    def closeEvent(self, ev):
        self._fine()
        super().closeEvent(ev)
