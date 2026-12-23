# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Rilevatore in testa — parte senza finestra (0.23.7, funzione in prova sotto password).

Portato dentro FreeLaserCut dal programma di prova e taratura 0.2 del 28/11/2026 (vedi il progetto:
rilevatore-prova-taratura-0.2.md). La logica è quella provata da Ale sulla macchina; qui cambiano solo i testi per
la persona (traducibili) e la cartella dei dati, che è quella di FreeLaserCut.

Tre cose, indipendenti fra loro:
  1. Scheda      la scheda Arduino del rilevatore (luce, linea rossa, sensori) sulla porta seriale USB;
  2. trova_linea dove passa la linea rossa in una foto (con o senza la foto «a linea spenta»);
  3. Taratura    da «dove passa la linea» a «quanto dista il piano», per qualsiasi altezza di montaggio.

Servono numpy, OpenCV e pyserial (o QtSerialPort), gli stessi che FreeLaserCut porta con sé. Non accende mai il
laser dell'incisore: comanda solo la luce e la linea rossa del rilevatore, e apre solo le porte delle schede Arduino.
"""
import json
import math
import os
import re
import sys
import time

import numpy as np

from .i18n import tr

try:
    import cv2
except Exception:                                    # pragma: no cover - senza OpenCV restano scheda e taratura
    cv2 = None

VERSIONE = "0.2"
ARDUINO_VID = 0x2341                                 # le schede Arduino originali; il Nano 33 BLE in funzione e' 2341:805A
BIANCO_CALDO = (255, 170, 90)                        # con questo la camera vede grigio neutro (prova del 28/11/2026)


# ============================================================================ scheda
_RE_CAMPO = re.compile(r"([A-Z]+)=(-?[0-9.]+)")


def leggi_stato(riga):
    """«FLC-RIL V0.2 L=30 M=4095 R=0 T=20.4 H=40 INC=5.59 AX=-0.0336 AY=0.0919 AZ=0.9995» -> dizionario; None se
    la riga non e' del rilevatore."""
    riga = (riga or "").strip()
    if not riga.startswith("FLC-RIL"):
        return None
    pezzi = riga.split()
    st = {"versione": pezzi[1].lstrip("Vv") if len(pezzi) > 1 else ""}
    for nome, val in _RE_CAMPO.findall(riga):
        try:
            st[nome] = float(val) if "." in val else int(val)
        except ValueError:
            pass
    return st


class ErroreScheda(RuntimeError):
    pass


class _PortaQt:
    """Le poche funzioni di pyserial che servono, fatte con QtSerialPort (per i computer senza pyserial).
    Va usata dallo stesso filo che l'ha aperta."""

    def __init__(self, porta):
        from PySide6.QtSerialPort import QSerialPort
        self.p = QSerialPort()
        self.p.setPortName(porta)
        self.p.setBaudRate(115200)
        if not self.p.open(QSerialPort.OpenModeFlag.ReadWrite):
            raise OSError(tr("la porta {0} non si apre: {1}", porta, self.p.errorString()))
        self.p.setDataTerminalReady(True)

    def write(self, dati):
        self.p.write(dati)

    def flush(self):
        self.p.waitForBytesWritten(300)

    def read(self, n):
        if self.p.bytesAvailable() == 0:
            self.p.waitForReadyRead(200)
        return bytes(self.p.read(n).data())

    def reset_input_buffer(self):
        self.p.waitForReadyRead(20)
        self.p.readAll()

    def close(self):
        self.p.close()


def _porte_seriali():
    """[(nome, vid)] con pyserial o, se manca, con Qt."""
    try:
        from serial.tools import list_ports
        return [(p.device, p.vid) for p in list_ports.comports()]
    except ImportError:
        from PySide6.QtSerialPort import QSerialPortInfo
        return [(i.portName(), i.vendorIdentifier() if i.hasVendorIdentifier() else None) for i in QSerialPortInfo.availablePorts()]


def _apri_seriale(porta):
    try:
        import serial
    except ImportError:
        return _PortaQt(porta)
    return serial.Serial(porta, 115200, timeout=0.2, write_timeout=1.0)


class Scheda:
    """Una riga per comando, una riga di risposta. Comandi: ?  L0..100  M0..4095  C r,g,b  R0/R1."""

    def __init__(self, ser, porta=""):
        self.ser = ser
        self.porta = porta
        self.ultimo = {}

    # ---- ricerca
    @staticmethod
    def porte_candidate():
        """Solo le porte di schede Arduino: le altre (per esempio la scheda del laser) non si toccano, perche' aprire
        la loro porta puo' farle riavviare."""
        return [nome for nome, vid in _porte_seriali() if vid == ARDUINO_VID]

    @staticmethod
    def apri(porta, attesa=1.5):
        ser = _apri_seriale(porta)
        s = Scheda(ser, porta)
        try:
            time.sleep(0.15)
            ser.reset_input_buffer()
            s.comando("?", attesa=attesa)
        except Exception:
            ser.close()
            raise
        return s

    @staticmethod
    def cerca(porte=None, log=None):
        """Prova le porte candidate; restituisce la prima che risponde «FLC-RIL», o None."""
        for porta in (porte if porte is not None else Scheda.porte_candidate()):
            try:
                s = Scheda.apri(porta)
                if log:
                    log("rilevatore trovato (programma %s)" % s.ultimo.get("versione", "?"))
                return s
            except Exception as e:
                if log:
                    log("una porta Arduino non è il rilevatore (%s)" % e)
        return None

    # ---- comandi
    def comando(self, testo, attesa=1.0):
        self.ser.write((testo.strip() + "\n").encode("ascii"))
        self.ser.flush()
        fine = time.monotonic() + attesa
        resto = b""
        while time.monotonic() < fine:
            resto += self.ser.read(256)
            while b"\n" in resto:
                riga, resto = resto.split(b"\n", 1)
                riga = riga.decode("ascii", "replace").strip()
                if riga.startswith("ERR"):
                    raise ErroreScheda(tr("la scheda del rilevatore non ha capito «{0}»", testo))
                st = leggi_stato(riga)
                if st is not None:
                    self.ultimo = st
                    return st
        raise ErroreScheda(tr("nessuna risposta dalla scheda del rilevatore a «{0}»", testo))

    def stato(self):
        return self.comando("?")

    def luce(self, percento):
        return self.comando("L%d" % max(0, min(100, int(round(percento)))))

    def colore(self, r, g, b):
        return self.comando("C %d,%d,%d" % (r, g, b))

    def linea(self, accesa):
        return self.comando("R1" if accesa else "R0")

    def chiudi(self):
        try:
            self.ser.close()
        except Exception:
            pass


# ============================================================================ linea rossa
class Linea:
    """Risultato di trova_linea. Tutte le misure in pixel della foto analizzata."""

    def __init__(self, u, pendenza, curvatura, larghezza, copertura, scarto, verticale, punti, misura, saturo):
        self.u = u                      # posizione della linea sulla colonna (o riga) centrale: e' il numero che misura
        self.pendenza = pendenza        # px per px: 0 = parallela al lato lungo
        self.curvatura = curvatura      # px per px^2 (la lente la incurva lontano dal centro)
        self.larghezza = larghezza      # larghezza tipica della linea
        self.copertura = copertura      # 0..1: su quanta parte della foto si vede
        self.scarto = scarto            # scarto tipico dei punti dalla curva (px)
        self.verticale = verticale      # True se la linea corre lungo il lato corto
        self.punti = punti              # (n, 2) punti trovati, in (x, y)
        self.misura = misura            # (larghezza, altezza) della foto
        self.saturo = saturo            # 0..1: parte dei punti della linea «bruciati» (255)

    @property
    def gradi(self):
        return math.degrees(math.atan(self.pendenza))

    def u_relativa(self):
        """Posizione 0..1 lungo il lato attraversato (indipendente dalla risoluzione della foto)."""
        lato = self.misura[0] if self.verticale else self.misura[1]
        return self.u / float(lato)

    def curva(self, n=60):
        """Punti (x, y) della curva adattata, per disegnarla sopra la foto."""
        w, h = self.misura
        lungo = h if self.verticale else w
        t = np.linspace(0, lungo - 1, n)
        c = t - (lungo - 1) / 2.0
        v = self.u + self.pendenza * c + self.curvatura * c * c
        return np.column_stack([v, t]) if self.verticale else np.column_stack([t, v])


def mappa_linea(accesa, spenta=None):
    """Foto BGR (uint8) -> mappa float32 «quanto rosso del laser c'e' qui».
    Con la foto a linea spenta: aumento del canale rosso (regge anche il centro bruciato, che e' bianco).
    Senza: rosso in piu' rispetto a verde e blu (il centro bruciato viene escluso, restano i due bordi)."""
    a = accesa.astype(np.int16)
    if spenta is not None and spenta.shape == accesa.shape:
        d = a[:, :, 2] - spenta[:, :, 2].astype(np.int16)
    else:
        d = a[:, :, 2] - np.maximum(a[:, :, 1], a[:, :, 0])
    d = np.clip(d, 0, 255).astype(np.float32)
    if cv2 is not None:
        d = cv2.GaussianBlur(d, (0, 0), 1.2)
    return d


def _centri(m, soglia, passo):
    """Per ogni colonna (una ogni «passo»): baricentro del tratto continuo sopra soglia attorno al massimo."""
    h, w = m.shape
    xs, ys, ls = [], [], []
    for x in range(passo // 2, w, passo):
        col = m[:, x]
        p = int(np.argmax(col))
        if col[p] < soglia:
            continue
        a = p
        while a > 0 and col[a - 1] >= soglia:
            a -= 1
        b = p
        while b < h - 1 and col[b + 1] >= soglia:
            b += 1
        if b - a < 2:
            continue
        tratto = col[a:b + 1]
        s = float(tratto.sum())
        xs.append(x)
        ys.append(float((tratto * np.arange(a, b + 1)).sum() / s))
        ls.append(s / float(tratto.max()))
    return np.array(xs, float), np.array(ys, float), np.array(ls, float)


def trova_linea(accesa, spenta=None, passo=None):
    """Cerca la linea rossa. Restituisce Linea oppure None se non c'e' (o non e' una linea)."""
    m = mappa_linea(accesa, spenta)
    h, w = m.shape
    alto = float(np.percentile(m, 99.7))
    if alto < 14.0:
        return None
    soglia = max(10.0, 0.45 * alto)                  # 0.2: sopra l'alone rosa che il laser lascia attorno alla linea
    forte = m >= soglia
    if forte.sum() < 0.0008 * h * w:
        return None
    # verso: la linea corre lungo le colonne (verticale) o lungo le righe?
    yy, xx = np.nonzero(forte[::4, ::4])
    verticale = False
    if len(xx) > 20:
        cxx, cyy, cxy = np.var(xx), np.var(yy), np.mean((xx - xx.mean()) * (yy - yy.mean()))
        ang = 0.5 * math.atan2(2 * cxy, cxx - cyy)          # asse principale rispetto all'asse x
        verticale = abs(math.degrees(ang)) > 45
    mm = m.T if verticale else m
    lungo, corto = mm.shape[1], mm.shape[0]
    passo = passo or max(2, lungo // 320)
    xs, ys, ls = _centri(mm, soglia, passo)
    if len(xs) < 12:
        return None
    c = xs - (lungo - 1) / 2.0
    buoni = np.ones(len(xs), bool)
    coef = None
    for _ in range(4):                                   # curva di secondo grado, togliendo i punti fuori posto
        if buoni.sum() < 8:
            return None
        grado = 2 if (c[buoni].max() - c[buoni].min()) > 0.35 * lungo else 1
        coef = np.polyfit(c[buoni], ys[buoni], grado)
        if grado == 1:
            coef = np.array([0.0, coef[0], coef[1]])
        res = ys - np.polyval(coef, c)
        mad = float(np.median(np.abs(res[buoni]))) + 0.3
        nuovi = np.abs(res) < max(2.5, 4.5 * mad)
        if (nuovi == buoni).all():
            break
        buoni = nuovi
    res = ys - np.polyval(coef, c)
    scarto = float(np.sqrt(np.mean(res[buoni] ** 2)))
    copertura = float(buoni.sum()) / float(len(range(passo // 2, lungo, passo)))
    larg = float(np.median(ls[buoni]))
    freccia = abs(float(coef[0])) * (lungo / 2.0) ** 2                   # quanto si incurva da centro a bordo
    if copertura < 0.12 or scarto > 0.04 * corto or larg > 0.45 * corto or freccia > 0.30 * corto:
        return None
    pts = np.column_stack([ys[buoni], xs[buoni]]) if verticale else np.column_stack([xs[buoni], ys[buoni]])
    rosso = accesa[:, :, 2]
    px = np.clip(pts[:, 0].round().astype(int), 0, w - 1)
    py = np.clip(pts[:, 1].round().astype(int), 0, h - 1)
    saturo = float((rosso[py, px] >= 250).mean())
    return Linea(float(coef[2]), float(coef[1]), float(coef[0]), larg, copertura, scarto, verticale, pts, (w, h), saturo)


def punteggio_linea(linea):
    """0 = niente, 1 = linea netta su tutta la foto. Serve a scegliere la camera giusta fra piu' camere."""
    if linea is None:
        return 0.0
    lato = linea.misura[0] if linea.verticale else linea.misura[1]
    return float(max(0.0, min(1.0, linea.copertura)) * max(0.0, 1.0 - 12.0 * linea.scarto / lato))


# ============================================================================ taratura
class Taratura:
    """Dalla posizione della linea alla distanza lente-piano.

    Il laser a linea e' inclinato rispetto alla camera: quando il piano si avvicina la linea si sposta nella foto.
    Per una camera ideale la posizione e'   u = A / d + B   (d = distanza lente-piano). Bastano due misure:
      - «zero»: la linea con la testa alla distanza di lavoro h0 (quella che l'utente imposta, qualsiasi sia);
      - «spessore»: la linea dopo aver appoggiato sul piano un oggetto di spessore noto.
    u e' sempre la posizione RELATIVA (0..1 del lato della foto), cosi' non dipende dalla risoluzione.
    """

    def __init__(self, h0=38.0, u0=None, A=None, B=None, verticale=False, quando=""):
        self.h0 = float(h0)
        self.u0 = u0
        self.A = A
        self.B = B
        self.verticale = bool(verticale)
        self.quando = quando

    # ---- stato
    @property
    def azzerata(self):
        return self.u0 is not None

    @property
    def completa(self):
        return self.u0 is not None and self.A is not None and self.B is not None

    # ---- passi
    def azzera(self, u, verticale=False):
        """Primo passo: questa e' la posizione della linea alla distanza di lavoro."""
        self.u0 = float(u)
        self.verticale = bool(verticale)
        self.A = self.B = None
        self.quando = time.strftime("%Y-%m-%d %H:%M")

    def con_spessore(self, u_s, spessore):
        """Secondo passo: linea misurata con uno spessore noto (mm) appoggiato sul piano."""
        if self.u0 is None:
            raise ValueError(tr("prima va fatto lo zero"))
        t = float(spessore)
        if not (0.3 <= t < self.h0 - 3.0):
            raise ValueError(tr("lo spessore deve stare fra 0,3 mm e {0:.0f} mm", self.h0 - 3.0))
        du = float(u_s) - self.u0
        if abs(du) < 0.004:
            raise ValueError(tr("la linea si è spostata troppo poco: lo spessore è sotto la linea?"))
        d1 = self.h0 - t
        self.A = du / (1.0 / d1 - 1.0 / self.h0)
        self.B = self.u0 - self.A / self.h0
        return self.A, self.B

    # ---- misura
    def distanza(self, u):
        """Distanza lente-piano in mm per una posizione della linea; None se fuori dal modello."""
        if not self.completa:
            return None
        den = float(u) - self.B
        if abs(den) < 1e-9 or self.A / den <= 0:
            return None
        return self.A / den

    def scarto_mm(self, u):
        """Di quanto il piano e' piu' LONTANO (+) o piu' VICINO (-) della distanza di lavoro."""
        d = self.distanza(u)
        return None if d is None else d - self.h0

    def spessore(self, u):
        """Spessore di cio' che sta sul piano, se lo zero e' stato fatto sul piano nudo."""
        s = self.scarto_mm(u)
        return None if s is None else -s

    def sensibilita(self):
        """Quanto si sposta la linea (frazione del lato della foto) per 1 mm, alla distanza di lavoro."""
        return None if not self.completa else abs(self.A) / (self.h0 * self.h0)

    def campo(self):
        """(piu' vicino, piu' lontano) in mm: fra quali distanze la linea resta dentro la foto (2%..98%)."""
        if not self.completa:
            return None
        ds = [self.distanza(u) for u in (0.02, 0.98)]
        ds = [d for d in ds if d is not None]
        if len(ds) == 1:                       # da un lato la linea non esce mai: arriva «all'infinito»
            return (ds[0], float("inf")) if ds[0] < self.h0 else (0.0, ds[0])
        return (min(ds), max(ds)) if ds else None

    # ---- su disco
    def come_dizionario(self):
        return dict(h0=self.h0, u0=self.u0, A=self.A, B=self.B, verticale=self.verticale, quando=self.quando)

    @staticmethod
    def da_dizionario(d):
        d = d or {}
        return Taratura(d.get("h0", 38.0), d.get("u0"), d.get("A"), d.get("B"), d.get("verticale", False), d.get("quando", ""))


def consiglio(scarto_mm, tolleranza=0.3):
    """Frase per l'utente a partire dallo scarto (+ = piano piu' lontano = testa troppo alta)."""
    if scarto_mm is None:
        return ""
    if abs(scarto_mm) <= tolleranza:
        return tr("Distanza giusta (entro {0} mm)", ("%.1f" % tolleranza).replace(".", ","))
    quanto = ("%.1f" % abs(scarto_mm)).replace(".", ",")
    if scarto_mm > 0:
        return tr("Testa troppo ALTA: abbassala di {0} mm", quanto)
    return tr("Testa troppo BASSA: alzala di {0} mm", quanto)


# ============================================================================ impostazioni
def cartella_dati():
    """La stessa cartella del programma di prova su Windows (%APPDATA%\\FreeLaserCut\\rilevatore): la taratura già
    fatta resta valida."""
    from .profile import config_dir

    d = os.path.join(config_dir(), "rilevatore")
    os.makedirs(d, exist_ok=True)
    return d


def carica_impostazioni(percorso=None):
    percorso = percorso or os.path.join(cartella_dati(), "impostazioni.json")
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salva_impostazioni(imp, percorso=None):
    percorso = percorso or os.path.join(cartella_dati(), "impostazioni.json")
    tmp = percorso + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(imp, f, indent=1, ensure_ascii=False)
    os.replace(tmp, percorso)


# ============================================================================ camera
class Camera:
    """Camera USB con OpenCV. Su Windows usa DirectShow, che permette di bloccare l'esposizione."""

    def __init__(self, indice, larghezza=1280, altezza=720):
        if cv2 is None:
            raise RuntimeError(tr("manca OpenCV"))
        self.indice = indice
        api = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(indice, api)
        if not self.cap.isOpened():
            raise RuntimeError(tr("la camera {0} non si apre", indice))
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, larghezza)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, altezza)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.esposizione_bloccata = False

    def misura(self):
        return int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def blocca_esposizione(self, valore):
        """valore: esponente di DirectShow (-4 = chiaro ... -11 = scuro). Restituisce True se la camera ha obbedito."""
        ok = False
        for manuale in (0.25, 1.0, 0.0):                 # i driver non sono d'accordo su quale numero vuol dire «manuale»
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, manuale)
            if self.cap.set(cv2.CAP_PROP_EXPOSURE, float(valore)):
                letto = self.cap.get(cv2.CAP_PROP_EXPOSURE)
                if abs(letto - float(valore)) < 0.51:
                    ok = True
                    break
        self.cap.set(cv2.CAP_PROP_AUTO_WB, 0)
        self.esposizione_bloccata = ok
        return ok

    def esposizione_automatica(self):
        self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        self.cap.set(cv2.CAP_PROP_AUTO_WB, 1)
        self.esposizione_bloccata = False

    def foto(self, scarta=0):
        """Una foto BGR; «scarta» fotogrammi vecchi prima (dopo aver acceso o spento la linea)."""
        for _ in range(max(0, scarta)):
            self.cap.grab()
        ok, f = self.cap.read()
        return f if ok else None

    def chiudi(self):
        try:
            self.cap.release()
        except Exception:
            pass


def _impronta(foto):
    return cv2.resize(foto[:, :, 2], (96, 54), interpolation=cv2.INTER_AREA).astype(np.int16)


def _diversi(a, b, salto=25):
    """Parte dell'immagine (0..1) cambiata di piu' di «salto» livelli nel canale rosso."""
    return float((np.abs(a - b) > salto).mean())


def foto_dopo_cambio(camera, prima, massimo=12):
    """Dopo aver acceso o spento la linea le camere mandano ancora qualche foto vecchia (prova del 28/11: circa
    mezzo secondo) e a volte una foto «a meta'» (linea solo nelle righe basse). Questa funzione le scarta:
    aspetta una foto DIVERSA da «prima» e UGUALE a quella dopo. Restituisce (foto, cambiata)."""
    ip = _impronta(prima) if prima is not None else None
    ipr, ultima = None, None
    for _ in range(massimo):
        f = camera.foto()
        if f is None:
            return None, False
        i = _impronta(f)
        cambiata = ip is None or _diversi(i, ip) > 0.004
        ferma = ipr is not None and _diversi(i, ipr) < 0.002
        if cambiata and ferma:
            return f, True
        ipr, ultima = i, f
    return ultima, False


def coppia(camera, scheda, spenta=None, massimo=12):
    """Foto a linea accesa e a linea spenta. «spenta» e' l'ultima foto a linea spenta del giro prima (None al
    primo giro). Alla fine la linea e' SPENTA. Restituisce (accesa, spenta nuova, vista_cambiare)."""
    if spenta is None:
        scheda.linea(False)
        for _ in range(8):
            spenta = camera.foto()
        if spenta is None:
            return None, None, False
    scheda.linea(True)
    try:
        accesa, cambiata = foto_dopo_cambio(camera, spenta, massimo)
    finally:
        scheda.linea(False)
    if accesa is None:
        return None, None, False
    if cambiata:
        nuova, _ = foto_dopo_cambio(camera, accesa, massimo)
    else:
        # 0.24.0: linea non vista: non si sa quando arriva la prima foto a linea spenta, quindi si buttano tutte quelle che
        # possono essere vecchie. Prima ne bastavano tre: se la linea tornava visibile proprio allora si teneva per «spenta»
        # una foto accesa, i due ruoli restavano scambiati e la finestra diceva «Non vedo la linea rossa» per sempre
        nuova = None
        for _ in range(massimo):
            nuova = camera.foto()
    return accesa, (nuova if nuova is not None else spenta), cambiata


def trova_camera(scheda, indici=range(0, 6), log=None):
    """Accende e spegne la linea rossa e guarda in quale camera compare: quella e' la camera del rilevatore.
    Restituisce (indice, punteggio) oppure (None, 0)."""
    meglio, quale = 0.0, None
    for i in indici:
        try:
            cam = Camera(i, 640, 480)
        except Exception:
            continue
        try:
            accesa, spenta, _ = coppia(cam, scheda)
            if accesa is None or spenta is None:
                continue
            p = punteggio_linea(trova_linea(accesa, spenta))
            if log:
                log("camera %d: linea rossa %s (punteggio %.2f)" % (i, "vista" if p > 0.2 else "non vista", p))
            if p > meglio:
                meglio, quale = p, i
        finally:
            cam.chiudi()
    return (quale, meglio) if meglio > 0.2 else (None, 0.0)
