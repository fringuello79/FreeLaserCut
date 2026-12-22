# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Luce troppo forte sul piano (0.23.19, in prova): l'esposizione della telecamera si abbassa da sola finché la foto non è
più bianco pieno, dove un'incisione non si vedrebbe con nessun conto.

Anello chiuso: ogni telecamera intende i comandi a modo suo (o non li ascolta), quindi dopo ogni comando si guarda la
foto. Se non è cambiata come doveva, si rimette tutto com'era e con quella telecamera non si riprova. Un solo passo per
volta, con il tempo alla telecamera di rispondere. Chi usa la classe non la chiama durante lavori, misure e calibrazioni:
fra due foto da confrontare l'esposizione non deve cambiare. I comandi li esegue il filo che legge la telecamera.
"""
import sys

import cv2
import numpy as np

BIANCO = 250  # livello di grigio oltre cui un punto è bruciato
TROPPA = 0.06  # parte del piano bruciata: da qui si interviene
BASTA = 0.02  # …e fin qui si scende
SCURA = 45.0  # luminosità media: sotto, la luce è calata e si torna indietro
SPAZIO = 110.0  # anche i punti più chiari sotto questo livello: un passo in più di luce (il doppio) non brucia niente
CONFERME = 3  # osservazioni di fila prima di cominciare (un riflesso che passa non conta)
ATTESA_S = 1.6  # fra un comando e l'osservazione dopo
PASSI_MAX = 7
VAEVIENI_S = 30.0  # abbassata e rimessa in meno di così…
VAEVIENI_MAX = 2  # …per tante volte: questa telecamera dà valori falsi, con lei non si riprova
# (manuale, automatica): i valori che i vari sistemi danno a CAP_PROP_AUTO_EXPOSURE
MODI = ((0.0, 1.0), (0.25, 0.75)) if sys.platform == "win32" else ((1.0, 3.0), (0.25, 0.75))


def osserva(foto, maschera=None):
    """(parte bruciata 0…1, luminosità media, punti più chiari: 98 su 100 stanno sotto) sul piano (maschera != 0) o su tutta la foto."""
    g = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY) if foto.ndim == 3 else foto
    if maschera is not None and maschera.shape == g.shape and int(np.count_nonzero(maschera)) > 1000:
        g = g[maschera > 0]
    return float((g >= BIANCO).mean()), float(g.mean()), float(np.percentile(g, 98))


def maschera_piano(modello, foto):
    """Dove sta il piano nella foto, secondo la calibrazione (None se non si sa)."""
    h, w = foto.shape[:2]
    if modello is None or tuple(modello.frame_size) != (w, h):
        return None
    bx, by = modello.bed
    q = modello.bed_to_img(np.array([[0, 0], [bx, 0], [bx, by], [0, by]], float))
    if not np.isfinite(q).all() or np.abs(q).max() > 1e5:
        return None
    m = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(m, np.round(q).astype(np.int32), 255)
    return m


class Esposizione:
    """Un'istanza per telecamera aperta. comando(fn): fa eseguire fn(cap) al filo che legge la telecamera."""

    def __init__(self, comando):
        self._comando = comando
        self.stato = "auto"  # "auto" | "prova" | "manuale" | "sorda" (non obbedisce)
        self.passi = 0
        self._di_fila = 0
        self._ultimo = 0.0  # quando si è mandato l'ultimo comando
        self._prima = None  # osservazione prima dell'ultimo comando
        self._base = None
        self._modo = 0
        self._giu_t = 0.0  # quando è stata abbassata l'ultima volta
        self._vaevieni = 0

    @property
    def nostra(self):
        """L'esposizione è tenuta da FreeLaserCut (da rimettere automatica prima di lasciare la telecamera)."""
        return self.stato in ("prova", "manuale")

    def _metti(self, giu):
        manuale = MODI[self._modo][0]

        def fai(cap):
            if self._base is None:
                self._base = float(cap.get(cv2.CAP_PROP_EXPOSURE))
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, manuale)
            b = self._base
            # sulle webcam di Windows l'esposizione è in potenze di 2 (−5 = 1/32 s); altrove in decimi di millisecondo
            cap.set(cv2.CAP_PROP_EXPOSURE, b - giu if b <= 0 else max(1.0, b * 0.5 ** giu))
        self._comando(fai)

    def rimetti(self):
        """Di nuovo automatica, come l'abbiamo trovata."""
        if self.stato in ("prova", "manuale"):
            self._comando(automatica)
        self.stato, self.passi, self._di_fila, self._prima = "auto", 0, 0, None

    def passo(self, foto, ora, maschera=None):
        """Da chiamare ogni tanto con l'ultima foto. -> "abbassata" | "rimessa" | "sorda" quando succede qualcosa, "" se no."""
        if self.stato == "sorda" or ora - self._ultimo < ATTESA_S:
            return ""
        br, media, chiari = osserva(foto, maschera)
        if self.stato == "auto":
            self._di_fila = self._di_fila + 1 if br > TROPPA else 0
            if self._di_fila < CONFERME:
                return ""
            self.stato, self.passi, self._prima, self._ultimo, self._base = "prova", 1, (br, media), ora, None
            self._metti(1)
            return ""
        if self.stato == "prova":
            br0, m0 = self._prima
            if media < m0 * 0.96 or br < br0 * 0.75:
                self.stato = "manuale"
                self._giu_t = ora
                return "abbassata"
            if self._modo + 1 < len(MODI):  # l'altro modo di chiedere la stessa cosa
                self._modo += 1
                self._ultimo = ora
                self._metti(1)
                return ""
            self._comando(automatica)
            self.stato = "sorda"
            return "sorda"
        if br > BASTA and self.passi < PASSI_MAX and media > SCURA:
            self.passi += 1
            self._ultimo = ora
            self._metti(self.passi)
        elif (media < SCURA or chiari < SPAZIO) and br < BASTA:
            if self.passi > 1:
                self.passi -= 1
                self._ultimo = ora
                self._metti(self.passi)
            else:
                self.rimetti()
                self._ultimo = ora
                if ora - self._giu_t < VAEVIENI_S:
                    self._vaevieni += 1
                    if self._vaevieni >= VAEVIENI_MAX:
                        self.stato = "sorda"
                else:
                    self._vaevieni = 0
                return "rimessa"
        return ""


def automatica(cap):
    """Esposizione automatica, con tutti i valori che la chiedono (quello giusto resta, gli altri sono rifiutati)."""
    for _manuale, auto in MODI[::-1]:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, auto)
