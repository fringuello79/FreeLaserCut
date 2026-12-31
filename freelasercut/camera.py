# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Telecamera del piano: ricerca automatica, acquisizione e calibrazione "AutoCam".

AutoCam, in due varianti, scelte in automatico:
  A) Puntino laser: la testa visita una griglia di punti e in ognuno accende il
     laser all'1–3% per un istante; la camera misura il puntino (differenza
     acceso/spento). Non incide nulla.
  B) Bersaglio inciso (ripiego se il puntino non si vede): la macchina incide
     piccoli cerchi su un cartone; la camera li trova confrontando la foto
     prima/dopo. La testa viene "cancellata" dalle foto facendo la mediana di
     più scatti con la testa in punti diversi, e la stessa tecnica dà la stima
     iniziale di dove guardare.
"""
import math
import os
import sys
import threading
import time
from freelasercut.i18n import tr  # noqa: E402

os.environ.setdefault("OPENCV_LOG_LEVEL", "OFF")  # niente messaggi mentre si sondano le porte camera
os.environ.setdefault("OPENCV_VIDEOIO_PRIORITY_OBSENSOR", "0")
# 0.25.1 (B02E): su Linux OpenCV aspetta 10 s un fotogramma che non arriva prima di dirlo; con 4 ce ne accorgiamo prima
os.environ.setdefault("OPENCV_VIDEOIO_V4L_SELECT_TIMEOUT", "4")
# Media Foundation apre molto più in fretta alcune telecamere senza le trasformazioni hardware
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")


def mac_app_bundle(executable=None):
    """0.20.8: True se FreeLaserCut gira dal pacchetto FreeLaserCut.app con la frase della camera nell'Info.plist
    (NSCameraUsageDescription). Solo così macOS sa a chi chiedere il permesso della camera: dai sorgenti o nelle
    prove il permesso è del Terminale e Qt non può chiederlo (si prova come sempre, come su Windows e Linux)."""
    exe = os.path.realpath(executable or sys.executable)
    marker = ".app" + os.sep + "Contents" + os.sep + "MacOS" + os.sep
    if marker not in exe:
        return False
    plist = os.path.join(exe.split(marker)[0] + ".app", "Contents", "Info.plist")
    try:
        import plistlib

        with open(plist, "rb") as fh:
            return bool(plistlib.load(fh).get("NSCameraUsageDescription"))
    except Exception:  # noqa: BLE001
        return False


if sys.platform == "darwin":
    # 0.20.8: su macOS il permesso della camera lo chiede FreeLaserCut dal filo della finestra (mac_camera_permission,
    # solo dal pacchetto .app): OpenCV, che cerca le camere da un altro filo, non può chiederlo (ci prova, non riesce
    # e la camera non parte); dai sorgenti il permesso è quello già dato al Terminale
    os.environ.setdefault("OPENCV_AVFOUNDATION_SKIP_AUTH", "1")
import cv2  # noqa: E402
import numpy as np
from PySide6.QtCore import QObject, Signal

from . import camera_calib as cc
from . import camera_misure
from . import giri
from .profile import config_dir

SIM_CAMERA = -1
PHONE_CAMERA = "telefono"  # 0.19.0: non una telecamera ma la foto del piano mandata dal telefono
CAMERA_FILE = "camera.json"


def camera_file():
    return os.path.join(config_dir(), CAMERA_FILE)


def _backend():
    return cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY


# ----------------------------------------------------------------------- 0.18.1: modi di lettura
# Una stessa telecamera USB si può leggere in più modi. Su Windows DirectShow (il modo di sempre) dà un'immagine
# nera con alcune telecamere che mandano solo il formato NV12 ad alta risoluzione, per esempio la «Creality Falcon
# Camera» nel coperchio del Falcon A1 (2592 × 1944). Media Foundation (MSMF) invece le legge. FreeLaserCut prova i
# modi uno dopo l'altro e tiene il primo che dà un'immagine non nera; il modo buono si ricorda per la volta dopo.
_MODES_WIN = (
    ("dshow", "CAP_DSHOW", (1920, 1080), None),
    ("msmf", "CAP_MSMF", None, None),
    ("msmf-1080", "CAP_MSMF", (1920, 1080), None),
    ("dshow-mjpg", "CAP_DSHOW", (1920, 1080), "MJPG"),
    ("dshow-nativa", "CAP_DSHOW", None, None),
)
_MODES_OTHER = (
    ("any", "CAP_ANY", (1920, 1080), None),
    ("any-nativa", "CAP_ANY", None, None),
)
MODES_FILE = "camera_modi.json"
MIN_USABLE = (320, 240)  # 0.23.18: sotto, l'immagine di una telecamera non serve (vedi too_small)
CAMERA_LOG = []  # ultime righe sulle telecamere: entrano nel rapporto per l'assistenza
LAST_PROBE = {}  # {indice: {"mode", "black", "size", "mean"}} dell'ultima ricerca
NAMES = {}  # {indice: nome} delle telecamere USB, quando il sistema lo dice


def cam_log(text):
    CAMERA_LOG.append(time.strftime("%H:%M:%S ") + str(text))
    del CAMERA_LOG[:-120]


def modes():
    return _MODES_WIN if sys.platform == "win32" else _MODES_OTHER


def frame_stats(frame):
    """(media, chiaro) della luminosità, 0–255: «chiaro» è il valore sotto cui sta il 99% dei punti."""
    if frame is None or frame.size == 0:
        return 0.0, 0.0
    g = frame[::8, ::8]
    if g.ndim == 3:
        g = g.mean(axis=2)
    return float(g.mean()), float(np.percentile(g, 99))


def is_black(frame):
    """Immagine nera (o quasi), oppure tutta di un colore (formato letto male: verde o grigio uniforme): niente di
    utile, di solito perché la telecamera non è letta nel modo giusto."""
    mean, bright = frame_stats(frame)
    if bright < 24 or mean < 5:
        return True
    g = frame[::8, ::8].reshape(-1, frame.shape[2] if frame.ndim == 3 else 1)
    return float(g.std(axis=0).max()) < 2.0


def _modes_path():
    return os.path.join(config_dir(), MODES_FILE)


_modes_lock = threading.Lock()


def name_valid(index, mode):
    """I nomi vengono da Media Foundation: valgono per quell'indice solo se la telecamera è letta con MSMF
    (DirectShow può numerare le telecamere in un altro ordine, per esempio con una telecamera virtuale)."""
    return bool(NAMES.get(index)) and (sys.platform != "win32" or str(mode or "").startswith("msmf"))


def _mode_key(index, mode=None):
    return f"nome:{NAMES[index]}" if name_valid(index, mode or "msmf") else f"#{index}"


def _read_modes():
    import json

    try:
        with open(_modes_path(), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def remembered_mode(index):
    data = _read_modes()
    if NAMES.get(index) and data.get(f"nome:{NAMES[index]}"):
        return data[f"nome:{NAMES[index]}"]
    return data.get(f"#{index}")


def _write_modes(data):
    import json

    try:
        tmp = _modes_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, ensure_ascii=False)
        os.replace(tmp, _modes_path())
    except OSError:
        pass


def remember_mode(index, mode):
    with _modes_lock:
        data = _read_modes()
        key = _mode_key(index, mode)
        if data.get(key) != mode:
            data[key] = mode
            _write_modes(data)


def _ordered_modes(index, first=None):
    all_ = list(modes())
    pref = first or remembered_mode(index)
    name = (NAMES.get(index) or "").lower()
    if pref is None and ("falcon" in name or "creality" in name) and sys.platform == "win32":
        pref = "msmf"  # la telecamera del Falcon A1: con DirectShow arriva nera
    if pref:
        all_.sort(key=lambda m: m[0] != pref)
    return all_


def too_small(frame):
    """0.23.18 (rapporto BCCA): immagine più piccola di MIN_USABLE. Una camera letta così (160 × 120 al posto di
    1920 × 1080) non è nera ma non serve: il puntino della calibrazione non si vede."""
    return frame is not None and (frame.shape[1] < MIN_USABLE[0] or frame.shape[0] < MIN_USABLE[1])


# 0.25.1 (rapporti EF96, EF6B, 0649): la ricerca si fermava al primo modo non nero. La Sculpfun iCAM letta con «msmf» e
# la telecamera dei Falcon con «dshow-nativa» danno 640 × 480, ma le stesse camere con «msmf-1080» danno 1920 × 1080:
# quasi sette volte i punti. Sotto POCHI_PUNTI si provano tutti i modi, una volta sola, e si tiene il migliore.
POCHI_PUNTI = 1280 * 720
TANTI_PUNTI = 1920 * 1080
TIENI = set()  # misure (w, h) da non cambiare: quella con cui è fatta la calibrazione del piano


def tieni_misura(saved):
    """La misura della calibrazione salvata (o niente) non si tocca: con un'altra la calibrazione non varrebbe più."""
    TIENI.clear()
    try:
        w, h = (saved or {}).get("frame_size") or ()
        TIENI.add((int(w), int(h)))
    except (TypeError, ValueError):
        pass
    _ripensamento()


def ricorda_prima(index, size):
    """Si cerca un'immagine più nitida per rifare la calibrazione: quello che si sapeva di questa camera si tiene da
    parte, perché se la calibrazione nuova non si finisce si torna qui (tieni_misura, al prossimo avvio o con ⟳).
    Si tengono le voci così come sono scritte: all'avvio i nomi delle telecamere non si conoscono ancora."""
    with _modes_lock:
        data = _read_modes()
        chiavi = {f"#{index}", _mode_key(index), _chiave_cercata(index), _chiave_scelta(index)}
        data[f"prima:#{index}"] = {"misura": [int(size[0]), int(size[1])], "voci": {k: data.get(k) for k in chiavi}}
        _write_modes(data)


def dimentica_prima(index):
    """La ricerca non ha trovato di meglio: niente a cui tornare (e resta scritto che è già stata fatta)."""
    with _modes_lock:
        data = _read_modes()
        if data.pop(f"prima:#{index}", None) is not None:
            _write_modes(data)


def _ripensamento():
    """La calibrazione salvata è ancora quella fatta con il modo messo da parte: si torna a quel modo. Se invece è
    stata rifatta (altra misura) o non c'è più, il modo messo da parte non serve."""
    with _modes_lock:
        data = _read_modes()
        prima = [k for k in data if k.startswith("prima:")]
        for k in prima:
            v = data.pop(k)
            try:
                if tuple(v["misura"]) not in TIENI:
                    continue
                for chiave, valore in v["voci"].items():
                    data.pop(chiave, None)
                    if valore:
                        data[chiave] = valore
                cam_log(f"camera {k[7:]}: la calibrazione è ancora quella di prima, torno alla sua misura")
            except (TypeError, KeyError, AttributeError):
                continue  # file rovinato: si riparte come se non ci fosse niente da parte
        if prima:
            _write_modes(data)


def _punti(frame):
    return frame.shape[0] * frame.shape[1]


def poca_risoluzione(size):
    return bool(size) and 0 < size[0] * size[1] < POCHI_PUNTI


def _chiave_cercata(index):
    return f"cercata:{_mode_key(index)}"


def gia_cercata(index):
    """Per questa camera sono già stati provati tutti i modi in cerca di un'immagine più grande?"""
    return bool(_read_modes().get(_chiave_cercata(index)))


def segna_cercata(index, misura):
    """misura «1920×1080» = trovata la migliore; None = da rifare (la persona ha premuto ⟳)."""
    with _modes_lock:
        data = _read_modes()
        if data.get(_chiave_cercata(index)) == misura:
            return
        data.pop(_chiave_cercata(index), None)
        if misura:
            data[_chiave_cercata(index)] = misura
        _write_modes(data)


# ---- 1.0: la misura scelta guardando le foto (ui/risoluzione_ui.py) o trovata dalla ricerca
def _chiave_scelta(index):
    return f"scelta:{_mode_key(index)}"


def misura_scelta(index):
    """{"modo", "chiedi", "misura"} della risoluzione da usare con questa camera, o None."""
    data = _read_modes()
    v = data.get(_chiave_scelta(index))
    try:
        chiedi = v["chiedi"] and (int(v["chiedi"][0]), int(v["chiedi"][1]))
        misura = (int(v["misura"][0]), int(v["misura"][1]))
        if v["modo"] not in [m[0] for m in modes()] or min(misura) <= 0:
            return None
        return {"modo": v["modo"], "chiedi": chiedi, "misura": misura}
    except (TypeError, KeyError, ValueError, IndexError):
        return None


def scegli_misura(index, modo, chiedi, misura):
    """Da adesso questa camera si apre così. `chiedi`: la misura da chiederle (None = quella che dà da sola)."""
    with _modes_lock:
        data = _read_modes()
        data[_chiave_scelta(index)] = {"modo": modo, "chiedi": list(chiedi) if chiedi else None,
                                       "misura": [int(misura[0]), int(misura[1])]}
        _write_modes(data)
    cam_log(f"camera {index}: misura scelta {misura[0]}×{misura[1]} ({modo})")


def _apri_scelta(index, warm, scelta):
    """-> (cap, modo, fotogramma, nera) alla misura scelta, o None se la camera adesso ne dà un'altra."""
    modo = next(m for m in modes() if m[0] == scelta["modo"])
    cap, frame = _prova_modo(index, modo, warm, scelta["chiedi"])
    if cap is None:
        return None
    if frame is None or (frame.shape[1], frame.shape[0]) != scelta["misura"]:
        cap.release()
        cam_log(f"camera {index}: non dà la misura scelta, cerco come sempre")
        return None
    return cap, modo[0], frame, is_black(frame)


def misure_possibili(index, warm=1.0, basta=None, testa=False):
    """Prova le misure una alla volta (la camera dev'essere chiusa) e dà {"modo", "chiedi", "misura", "foto"} per ogni
    misura nuova. Conta quella che arriva davvero, non quella chiesta: molte camere rispondono con la più vicina.
    `basta`: funzione che dice di smettere. testa: prima il formato compresso, che occupa meno l'USB."""
    win = sys.platform == "win32"
    nomi = ("dshow-mjpg", "msmf-1080", "dshow") if testa else ("msmf-1080", "dshow-mjpg", "dshow")
    prove = [("msmf", None), ("dshow-nativa", None)] if win else [("any-nativa", None)]
    prove += [(n, w) for w in camera_misure.MISURE for n in (nomi if win else ("any",))]
    per_nome = {m[0]: m for m in modes()}
    viste, rotti = set(), {}
    for nome, chiedi in prove:
        if basta is not None and basta():
            return
        if chiedi in viste or rotti.get(nome, 0) >= 2:
            continue  # misura già avuta, o un modo che con questa camera non va (nero o non si apre)
        cap, frame = _prova_modo(index, per_nome[nome], warm, chiedi)
        if cap is not None:
            cap.release()
        if frame is None or is_black(frame) or too_small(frame):
            rotti[nome] = rotti.get(nome, 0) + 1
            continue
        rotti[nome] = 0
        misura = (frame.shape[1], frame.shape[0])
        if misura not in viste:
            viste.add(misura)
            yield {"modo": nome, "chiedi": chiedi, "misura": misura, "foto": frame}


def _senza_tagli(index, modo, warm):
    """La camera, chiusa, in una misura 4:3 con molti punti: inquadra tutto quello che vede il sensore.
    -> (cap, modo, fotogramma, nera) o None."""
    if modo[2] is None:
        return None
    for want in camera_misure.QUATTRO_TERZI:
        cap, frame = _prova_modo(index, modo, warm, want)
        if cap is None:
            return None
        m = None if frame is None or is_black(frame) else (frame.shape[1], frame.shape[0])
        if m and m[0] * m[1] >= POCHI_PUNTI and camera_misure.piu_alta(m, (16, 9)):
            scegli_misura(index, modo[0], want, m)
            return cap, modo[0], frame, False
        cap.release()
    return None


def _prova_modo(index, modo, warm, want=None):
    """Apre la camera in un modo e ne legge un'immagine. -> (cap, fotogramma) oppure (None, None) se non si apre."""
    name, api_name, size, fourcc = modo
    if want is not None and size is not None:
        size = tuple(want)
    t0 = time.time()
    try:
        cap = cv2.VideoCapture(index, getattr(cv2, api_name, cv2.CAP_ANY))
    except Exception as exc:  # noqa: BLE001
        cam_log(f"camera {index} · {name}: errore all'apertura {exc}")
        return None, None
    if not cap.isOpened():
        cap.release()
        cam_log(f"camera {index} · {name}: non si apre")
        return None, None
    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    if size:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, size[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, size[1])
    frame, reads, end = None, 0, time.time() + warm
    while True:  # l'esposizione automatica può dare i primi fotogrammi scuri: aspetto un poco
        ok, f = cap.read()
        reads += 1
        if ok and f is not None:
            frame = f
            if not is_black(f) and reads >= 3:
                break
        if time.time() > end and reads >= 3:
            break
    mean, bright = frame_stats(frame)
    shape = "nessun fotogramma" if frame is None else f"{frame.shape[1]}×{frame.shape[0]}"
    black = frame is None or is_black(frame)
    tiny = not black and too_small(frame)
    cam_log(f"camera {index} · {name}: {shape}, luminosità media {mean:.0f}, chiaro {bright:.0f}"
            f"{' (NERA)' if black else ''}{' (TROPPO PICCOLA)' if tiny else ''}, {reads} letture in "
            f"{time.time() - t0:.1f} s")
    return cap, frame


def _confronto(viste, frame):
    """La foto nuova inquadra tutto quello che si vedeva nelle precedenti di forma più alta? True, False, None = boh."""
    esito = True
    qui = (frame.shape[1], frame.shape[0])
    for _p, _m, prima in viste:
        if not camera_misure.piu_alta((prima.shape[1], prima.shape[0]), qui):
            continue
        v = camera_misure.quanto_vede(prima, frame)
        if v is not None and v < camera_misure.TUTTO:
            return False
        if v is None:
            esito = None
    return esito


def open_capture(index, warm=2.5, first=None, only_first=False, size=None):
    """Apre la telecamera nel primo modo che dà un'immagine non nera e abbastanza grande.
    Restituisce (cap, modo, fotogramma, nera) oppure (None, None, None, True) se non si apre in nessun modo.
    Se tutti i modi danno nero, tiene quello con l'immagine più chiara (può essere davvero buio).
    0.23.18: un'immagine sotto MIN_USABLE non ferma la ricerca e non si ricorda; se nessun modo dà di meglio si tiene
    la più grande. 0.25.1: sotto POCHI_PUNTI si provano, una volta sola, tutti i modi e si tiene il più grande; non se
    è la misura della calibrazione (TIENI). Con only_first gli altri modi si provano solo in questi due casi.
    Mai due aperture insieme: la iCAM, tenuta aperta in un modo, negli altri «non si apre» (EF96).
    1.0: se c'è una misura scelta si apre quella; e la ricerca non passa a un'immagine più grande che inquadra meno
    piano (Falcon A1, 2CDA): prova prima una misura 4:3 grande, e se non c'è resta com'era.
    size (0.20.0, camera della testa): risoluzione chiesta al posto di quella dei modi."""
    nere, viste = [], []  # (luminosità, modo) e (punti, modo, fotogramma) delle prove scartate
    scelta = misura_scelta(index) if size is None else None
    if scelta is not None:
        r = _apri_scelta(index, warm, scelta)
        if r is not None:
            return r
    fatta = None  # l'ultima prova, ancora aperta: (cap, modo, fotogramma, nera)
    tried = _ordered_modes(index, first)
    cerca = size is None and not gia_cercata(index)
    for n, modo in enumerate(tried):
        if only_first and n >= 1 and not viste:
            break
        if fatta is not None:
            fatta[0].release()
            fatta = None
        cap, frame = _prova_modo(index, modo, warm, size)
        if cap is None:
            continue
        if frame is None:
            nere.append((-1.0, modo[0]))
            fatta = (cap, modo[0], None, True)
            continue
        if is_black(frame):
            nere.append((frame_stats(frame)[1], modo[0]))
            fatta = (cap, modo[0], frame, True)
            continue
        punti, misura = _punti(frame), (frame.shape[1], frame.shape[0])
        fatta = (cap, modo[0], frame, False)
        if not too_small(frame) and (misura in TIENI or not cerca
                                     or punti >= (TANTI_PUNTI if viste else POCHI_PUNTI)):
            if cerca and misura not in TIENI:
                vede = _confronto(viste, frame)
                if vede is not True:
                    cap.release()
                    fatta = None
                    larga = _senza_tagli(index, modo, warm)
                    if larga is not None:
                        m = larga[2].shape
                        segna_cercata(index, f"{m[1]}×{m[0]}")
                        cam_log(f"camera {index}: {misura[0]}×{misura[1]} può tagliare il piano, uso {m[1]}×{m[0]}")
                        return larga
                    if vede is False:
                        cam_log(f"camera {index}: {misura[0]}×{misura[1]} inquadra meno piano, non la uso")
                        continue
                    cap, frame = _prova_modo(index, modo, warm, size)  # non si sa: vale quella con più punti
                    if cap is None:
                        continue
                    if frame is None or is_black(frame):
                        cap.release()
                        continue
                    fatta = (cap, modo[0], frame, False)
            remember_mode(index, modo[0])
            if viste and cerca:
                segna_cercata(index, f"{misura[0]}×{misura[1]}")
                cam_log(f"camera {index}: uso {modo[0]}, {misura[0]}×{misura[1]}")
            return fatta
        if cerca and _confronto(viste, frame) is False:
            continue
        viste.append((punti, modo[0], frame))
    if not viste and not any(b >= 0 for b, _m in nere):
        if fatta is not None:
            fatta[0].release()
        return None, None, None, True
    # la più grande fra le immagini viste; se sono tutte nere, la più chiara. A parità vince la prima provata
    scelto = max(viste or nere, key=lambda v: v[0])[1]
    if fatta is None or fatta[1] != scelto:
        if fatta is not None:
            fatta[0].release()
        cap, frame = _prova_modo(index, next(m for m in tried if m[0] == scelto), warm, size)
        if cap is None or frame is None:
            if cap is not None:
                cap.release()
            return None, None, None, True
        fatta = (cap, scelto, frame, is_black(frame))
    if viste:
        f = fatta[2]
        cam_log(f"camera {index}: nessun modo dà più di {f.shape[1]}×{f.shape[0]}")
        if not fatta[3] and not too_small(f):
            remember_mode(index, scelto)
            if cerca:
                segna_cercata(index, f"{f.shape[1]}×{f.shape[0]}")
    return fatta


def mac_camera_permission(then=None):
    """0.20.8, solo macOS: il permesso di usare le camere, chiesto con Qt dal filo della finestra.
    -> "granted", "denied", "asked" (macOS mostra la domanda; alla risposta chiama then(concesso)) o "n/a" (non è un
    Mac, o Qt non lo sa dire: si prova come sempre)."""
    if sys.platform != "darwin" or not mac_app_bundle():
        return "n/a"
    try:
        from PySide6.QtCore import QCameraPermission, QCoreApplication, Qt
    except ImportError:
        return "n/a"
    app = QCoreApplication.instance()
    if app is None:
        return "n/a"
    perm = QCameraPermission()
    st = app.checkPermission(perm)
    if st == Qt.PermissionStatus.Granted:
        return "granted"
    if st == Qt.PermissionStatus.Denied:
        return "denied"

    def done(*_):
        if then is not None:
            then(app.checkPermission(perm) == Qt.PermissionStatus.Granted)

    app.requestPermission(perm, app, done)
    return "asked"


OPENING = set()  # 0.23.13: indici delle camere che si stanno aprendo adesso (open_patient): nessun altro le apre
OPEN_QUICK = 0.25  # s: un'apertura più corta di così non ha bisogno di tenere viva la finestra


def open_patient(index, **kw):
    """0.23.13 (rapporto 52F9): open_capture senza fermare la finestra. Alcune camere impiegano 10–15 s ad aprirsi e
    l'apertura si faceva nel filo della finestra, che restava ferma («non risponde»). Qui, se a chiamare è il filo
    della finestra, l'apertura va in un filo a parte e intanto la finestra continua a disegnarsi; clic e tasti
    restano in attesa (così nessuno cambia camera a metà) e chi chiama riceve il risultato come prima.
    Su macOS le camere si aprono dal filo che le chiede, come prima."""
    if index in OPENING:
        raise RuntimeError(tr("la camera {0} si sta già aprendo", index))
    app = thread_app = None
    try:
        from PySide6.QtCore import QCoreApplication, QEventLoop, QThread

        app = QCoreApplication.instance()
        thread_app = app is not None and QThread.currentThread() is app.thread()
    except Exception:  # noqa: BLE001
        app = None
    OPENING.add(index)
    try:
        if not thread_app or sys.platform == "darwin" or os.environ.get("FLC_CAMERA_OPEN_INLINE"):
            return open_capture(index, **kw)
        box = {}

        def work():
            try:
                box["r"] = open_capture(index, **kw)
            except BaseException as exc:  # noqa: BLE001 — l'errore torna a chi ha chiesto la camera
                box["e"] = exc

        t = threading.Thread(target=work, daemon=True, name="flc-apre-camera")
        t.start()
        t.join(OPEN_QUICK)
        while t.is_alive():
            app.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
            t.join(0.02)
        if "e" in box:
            raise box["e"]
        return box["r"]
    finally:
        OPENING.discard(index)


def list_cameras(max_index=6, skip=()):
    """[(indice, etichetta, (w, h), miniatura_bgr)] delle camere che danno immagini.
    `skip`: indici già aperti da FreeLaserCut (non vanno riaperti)."""
    found = []
    misses = 0
    for i in range(max_index):
        if i in skip or i in OPENING:  # 0.23.13: quella che la finestra sta aprendo adesso non si tocca
            misses = 0
            continue
        if misses >= 2 and i >= len(NAMES):
            break  # 0.20.0: due numeri vuoti di fila oltre le telecamere del sistema: non ce ne sono altre
        cap, mode, frame, black = open_capture(i, warm=1.5)
        if cap is None:
            misses += 1
            continue
        misses = 0
        cap.release()
        if frame is None:
            continue
        h, w = frame.shape[:2]
        LAST_PROBE[i] = {"mode": mode, "black": black, "size": (w, h), "mean": frame_stats(frame)[0]}
        found.append((i, camera_label(i, w, h, black, mode), (w, h), cv2.resize(frame, (160, 90))))
    return found


def camera_label(index, w, h, black=False, mode=None):
    name = NAMES.get(index) if name_valid(index, mode or (LAST_PROBE.get(index) or {}).get("mode")) else None
    text = (f"{name}  ·  {w}×{h}" if name else tr("Camera {0}  ·  {1}×{2}", index, w, h))
    return text + (tr("  ·  immagine nera") if black else "")


_MF_TIPI = None
_MF_LOCK = threading.Lock()


def _mf_tipi():
    """I tipi di ctypes che servono a _mf_names, costruiti una volta sola. Prima nascevano a ogni chiamata (una
    struttura, due puntatori e due prototipi di funzione nuovi ogni 4 secondi, mai più liberati): memoria che cresceva
    e, in un filo secondario, il lavoro che più spesso faceva partire il riordino della memoria di Python."""
    global _MF_TIPI
    with _MF_LOCK:
        if _MF_TIPI is not None:
            return _MF_TIPI
        import ctypes
        import uuid
        from ctypes import POINTER, c_uint32, c_void_p, c_wchar_p

        class GUID(ctypes.Structure):
            _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16), ("d3", ctypes.c_uint16),
                        ("d4", ctypes.c_ubyte * 8)]

        def guid(text):
            u = uuid.UUID(text)
            g = GUID(u.fields[0], u.fields[1], u.fields[2])
            g.d4[:] = list(u.bytes[8:])
            return g

        fabbrica = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)  # fuori da Windows solo per le prove
        esito = getattr(ctypes, "HRESULT", ctypes.c_long)
        _MF_TIPI = {
            "tabella": POINTER(POINTER(c_void_p)),
            # IMFAttributes::SetGUID = 24, GetAllocatedString = 13, IUnknown::Release = 2
            24: fabbrica(esito, c_void_p, POINTER(GUID), POINTER(GUID)),
            13: fabbrica(esito, c_void_p, POINTER(GUID), POINTER(c_wchar_p), POINTER(c_uint32)),
            2: fabbrica(esito, c_void_p),
            "SOURCE_TYPE": guid("c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3"),  # MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE
            "VIDCAP": guid("8ac3587a-4ae7-42d8-99e0-0a6013eef90f"),  # ..._SOURCE_TYPE_VIDCAP_GUID
            "FRIENDLY": guid("60d0e559-52f8-4fa2-bbce-acdb34a8ec01"),  # MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME
        }
    return _MF_TIPI


def _mf_names():
    """Windows: nomi delle telecamere da Media Foundation (MFEnumDeviceSources), nello stesso ordine degli indici
    di OpenCV con CAP_MSMF. Solo ctypes: niente librerie in più nell'installatore."""
    import ctypes
    from ctypes import POINTER, byref, c_uint32, c_void_p, c_wchar_p

    T = _mf_tipi()

    def method(obj, idx, *args):
        vtbl = ctypes.cast(obj, T["tabella"]).contents
        return T[idx](vtbl[idx])(obj, *args)

    ole32 = ctypes.windll.ole32
    mfplat = ctypes.windll.mfplat
    mf = ctypes.windll.mf
    ole32.CoInitializeEx(None, 0)
    mfplat.MFStartup(0x20070, 1)  # MF_VERSION, MFSTARTUP_LITE
    attrs = c_void_p()
    if mfplat.MFCreateAttributes(byref(attrs), 1) != 0:
        raise OSError("MFCreateAttributes")
    names = {}
    try:
        method(attrs, 24, byref(T["SOURCE_TYPE"]), byref(T["VIDCAP"]))
        arr, count = POINTER(c_void_p)(), c_uint32(0)
        if mf.MFEnumDeviceSources(attrs, byref(arr), byref(count)) != 0:
            raise OSError("MFEnumDeviceSources")
        for i in range(count.value):
            act = c_void_p(arr[i])
            s, n = c_wchar_p(), c_uint32(0)
            try:
                method(act, 13, byref(T["FRIENDLY"]), byref(s), byref(n))
                names[i] = s.value or ""
                ole32.CoTaskMemFree(s)
            except OSError:
                names[i] = ""
            method(act, 2)
        ole32.CoTaskMemFree(arr)
    finally:
        method(attrs, 2)
    return {i: n for i, n in names.items() if n}


def usb_camera_names():
    """{indice: nome} delle telecamere USB secondo il sistema (su Windows Media Foundation, lo stesso ordine di
    OpenCV con MSMF). Serve per le etichette e per riconoscere la telecamera del Falcon A1; se non si può: {}."""
    try:
        if sys.platform == "win32":
            names = _mf_names()
        elif sys.platform == "darwin" and threading.current_thread() is not threading.main_thread():
            # 0.20.8: su macOS QMediaDevices fuori dal filo della finestra fa chiudere il programma (errore di
            # memoria, visto sul Mac di GitHub): i nomi si leggono prima, dalla finestra (CameraPanel.search)
            cam_log("nomi delle telecamere: su macOS si leggono solo dal filo della finestra")
            return {}
        else:
            from PySide6.QtMultimedia import QMediaDevices

            names = {i: d.description() for i, d in enumerate(QMediaDevices.videoInputs())}
    except Exception as exc:  # noqa: BLE001
        cam_log(f"nomi delle telecamere non disponibili: {exc}")
        return {}
    if names:
        cam_log("telecamere del sistema: " + "; ".join(f"{i}={n}" for i, n in names.items()))
    return names


def device_count():
    """0.20.0: quante telecamere vede il sistema adesso (per accorgersi di una telecamera collegata o tolta).
    Windows: Media Foundation; altrove i dispositivi /dev/video*. None se non si sa."""
    if sys.platform == "win32":
        try:
            return len(_mf_names())
        except Exception:  # noqa: BLE001
            return None
    import glob

    return len(glob.glob("/dev/video*"))


# 0.23.19 (rapporto FLC-20261217-1526-EF6B): la webcam del computer portatile (guarda chi sta davanti allo schermo, non il
# piano) scelta per la calibrazione del piano. Nomi che i sistemi danno a queste webcam, in varie lingue
_INTEGRATA = ("integrated", "integrata", "integriert", "intégrée", "integrada", "facetime", "built-in", "builtin",
              "user facing", "front camera", "ir camera", "встроенн")


def sembra_integrata(nome):
    """Il nome è quello di una webcam integrata nel computer? (solo dal nome: nel dubbio no)"""
    n = (nome or "").lower()
    return any(k in n for k in _INTEGRATA)


def altra_camera_esterna(indice):
    """Se la camera «indice» sembra la webcam del computer e il sistema ne vede un'altra che non lo sembra: (indice,
    nome) di quella; altrimenti None."""
    if not isinstance(indice, int) or not sembra_integrata(NAMES.get(indice)):
        return None
    for i, n in sorted(NAMES.items()):
        if i != indice and n and not sembra_integrata(n):
            return i, n
    return None


def preferred_camera(indices):
    """Fra le telecamere trovate, quella del laser: per nome (letta con MSMF) oppure, se il sistema dice che c'è
    una telecamera del Falcon, quella con la sua risoluzione (2592 × 1944)."""
    def is_laser(n):
        n = (n or "").lower()
        return "falcon" in n or "laser" in n or "creality" in n

    for i in indices:
        if is_laser(NAMES.get(i)) and name_valid(i, (LAST_PROBE.get(i) or {}).get("mode") or remembered_mode(i)):
            return i
    if any(is_laser(n) for n in NAMES.values()):
        for i in indices:
            if tuple((LAST_PROBE.get(i) or {}).get("size") or ()) == (2592, 1944):
                return i
    return None


# ----------------------------------------------------------------------- 0.18.1: telecamere di rete
NET_PATH = "/media/getCapturePhoto"  # Creality Falcon A1 Pro, A1C, T1 (server della macchina sulla porta 8080)
NET_PORT = 8080
USB_NET_HOST = "192.168.10.1"  # i Falcon A1 Pro/A1C con il cavo USB: rete «RNDIS», il laser è 192.168.10.1


# 0.19.1: l'indirizzo e la porta a cui FreeLaserCut è collegato al laser via rete. Sulle schede Makerbase, Longer e
# Mecpow la porta dei comandi è la 8080, la stessa della telecamera dei Creality Falcon, e accetta un collegamento
# solo: se da qui ne parte un secondo (per cercare una telecamera) la scheda chiude quello buono e il laser «cade»
# dopo pochi secondi (visto su un Mecpow vero, rapporto FLC-20261112-2235). Quindi a quell'indirizzo e a quella porta
# da questo modulo non parte MAI niente.
_LASER_LINK = None  # (indirizzo, porta) oppure None


def endpoint(text, default_port=None):
    """(indirizzo, porta) di «tcp://1.2.3.4:8080», «http://1.2.3.4:8080/foto», «1.2.3.4:8080» o «1.2.3.4»; None se
    non si capisce. Senza porta scritta: default_port, oppure quella del protocollo (80, 443), oppure NET_PORT."""
    import urllib.parse

    t = str(text or "").strip()
    if not t:
        return None
    bare = "://" not in t
    if bare:
        t = "tcp://" + t
    try:
        u = urllib.parse.urlsplit(t)
        host, port = (u.hostname or "").lower(), u.port
    except ValueError:
        return None
    if not host:
        return None
    if port is None:  # un indirizzo «http://…» senza porta va alla 80 qualunque sia default_port
        known = {"http": 80, "https": 443, "rtsp": 554}.get(u.scheme.lower())
        port = known if known and not bare else (default_port or NET_PORT)
    return host, int(port)


def set_laser_link(port_name):
    """Il collegamento attivo con il laser: «tcp://indirizzo:porta», oppure None (cavo USB, simulatore, scollegato)."""
    global _LASER_LINK
    name = str(port_name or "")
    _LASER_LINK = endpoint(name) if name.lower().startswith("tcp://") else None
    return _LASER_LINK


def laser_link():
    return _LASER_LINK


def is_laser_link(text, port=None):
    """Quell'indirizzo è proprio l'indirizzo e la porta dei comandi del laser collegato? (allora non si tocca)"""
    if _LASER_LINK is None:
        return False
    ep = (str(text or "").strip().lower(), int(port)) if port is not None else endpoint(text, NET_PORT)
    return ep is not None and ep == _LASER_LINK


def laser_link_text():
    return tr("è l'indirizzo dei comandi del laser, non una telecamera: non lo interrogo, altrimenti il collegamento "
              "con il laser cadrebbe")


def net_url(text):
    """Indirizzo scritto dalla persona → URL dell'immagine: «192.168.1.50» diventa
    «http://192.168.1.50:8080/media/getCapturePhoto»; gli URL completi (http, https, rtsp) restano come sono."""
    t = (text or "").strip()
    if not t:
        return ""
    if t.startswith("tcp://"):
        t = t[6:].split(":")[0]
    low = t.lower()
    if low.startswith(("http://", "https://", "rtsp://")):
        rest = t.split("://", 1)[1]
        return t if "/" in rest or low.startswith("rtsp://") else t.rstrip("/") + NET_PATH
    host = t.split("/")[0]
    path = t[len(host):] or NET_PATH
    if ":" not in host:
        host = f"{host}:{NET_PORT}"
    return f"http://{host}{path}"


def is_net(index):
    return isinstance(index, str) and index.lower().startswith(("http://", "https://", "rtsp://"))


def _opener():
    import urllib.request

    return urllib.request.build_opener(urllib.request.ProxyHandler({}))  # macchina in casa: mai il proxy


_host_locks = {}
_host_locks_guard = threading.Lock()


def _host_lock(url):
    """Una richiesta alla volta per ogni macchina, da qualsiasi parte del programma (telecamera aperta, prova
    nella finestra, ricerca): il server del Falcon si blocca per secondi con due richieste insieme."""
    import urllib.parse

    key = (urllib.parse.urlsplit(url).hostname or url).lower()
    with _host_locks_guard:
        return _host_locks.setdefault(key, threading.Lock())


def safe_url(url):
    """L'indirizzo senza nome utente e password (per il registro e il rapporto)."""
    import re

    return re.sub(r"//[^/@\s]*@", "//", str(url))


def _decode(body, ctype=""):
    if not body:
        return None
    if not (body[:2] == b"\xff\xd8" or body[:4] == b"\x89PNG" or (ctype or "").lower().startswith("image/")):
        return None
    img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
    return img


def fetch_snapshot(url, timeout=12.0, method=None):
    """Una foto dalla telecamera di rete. Prima GET (il modo più comune); se il server non
    risponde con un'immagine, POST con le dimensioni in JSON (come il programma di Creality).
    Restituisce (immagine | None, metodo usato | None, spiegazione)."""
    import json
    import urllib.error
    import urllib.request

    if is_laser_link(url):  # 0.19.1: mai una richiesta sulla porta dei comandi del laser collegato
        return None, None, laser_link_text()
    with _host_lock(url):
        return _fetch(url, timeout, method)


def _fetch(url, timeout, method):
    import json
    import urllib.error
    import urllib.request

    op = _opener()
    tries = [method] if method else ["GET", "POST"]
    whys = []
    for m in tries:
        try:
            if m == "POST":
                body = json.dumps({"width": 1600, "height": 1200, "exposureValue": -1}).encode()
                req = urllib.request.Request(url, data=body, method="POST",
                                             headers={"Content-Type": "application/json",
                                                      "User-Agent": "FreeLaserCut"})
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "FreeLaserCut"})
            t0 = time.time()
            with op.open(req, timeout=timeout) as r:
                data = r.read(40_000_000)
                ctype = r.headers.get("Content-Type", "")
            img = _decode(data, ctype)
            if img is not None:
                return img, m, f"{m} {img.shape[1]}×{img.shape[0]} in {time.time() - t0:.1f} s"
            whys.append(tr("{0}: risponde ma non con un'immagine ({1}, {2} byte)", m, ctype or "?", len(data)))
        except urllib.error.HTTPError as exc:
            whys.append(tr("{0}: errore {1} del server", m, exc.code))
        except Exception as exc:  # noqa: BLE001  (tempo scaduto, rete irraggiungibile, indirizzo sbagliato)
            whys.append(tr("{0}: {1}", m, getattr(exc, "reason", exc)))
            break  # macchina irraggiungibile o tempo scaduto: inutile chiedere di nuovo subito
    return None, None, " · ".join(whys)


def port_open(host, port=NET_PORT, timeout=0.8):
    import socket

    if is_laser_link(host, port):  # 0.19.1: anche solo aprire e chiudere fa cadere il collegamento con il laser
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def device_info(host, timeout=3.0):
    """Nome del modello dalla macchina (Falcon A1 Pro e simili: /system/basicInfo), oppure ""."""
    import json

    try:
        hp = host if ":" in host else f"{host}:{NET_PORT}"
        if is_laser_link(hp):
            return ""
        with _host_lock(f"http://{hp}/"), _opener().open(f"http://{hp}/system/basicInfo", timeout=timeout) as r:
            d = json.loads(r.read(200_000).decode("utf-8", "replace"))
        p = d.get("payload") or {}
        return str(p.get("model") or "")
    except Exception:  # noqa: BLE001
        return ""


def discover_udp(seconds=4.0, port=12345):
    """I Falcon in Wi-Fi annunciano il loro indirizzo sulla rete di casa (UDP 12345, JSON con «ip» e «port»).
    Restituisce gli indirizzi «ip:porta» sentiti. Windows può chiedere il permesso del firewall."""
    import json
    import socket

    found = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", port))
        s.settimeout(0.3)
        end = time.time() + seconds
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                continue
            try:
                d = json.loads(data.decode("utf-8", "replace"))
                ip, pt = d.get("ip") or addr[0], d.get("port") or NET_PORT
            except (ValueError, AttributeError):
                continue
            item = f"{ip}:{pt}"
            if item not in found:
                found.append(item)
                cam_log(f"annuncio in rete: {item} ({d.get('devName', '')})")
    except OSError as exc:
        cam_log(f"ricerca in rete non possibile: {exc}")
    finally:
        s.close()
    return found


# ======================================================================= sorgenti
# 0.20.1: una telecamera USB aperta che nessuno guarda (pannello chiuso, niente immagine sul piano, nessuna
# calibrazione né guardia fiamme) non si legge più a 25–30 fotogrammi al secondo: dopo IDLE_AFTER secondi senza
# richieste la lettura si ferma e riparte alla prima richiesta (rapporto del 15/11/2026: «va tutto a rilento», PC
# con 4 processori e una telecamera USB sempre aperta). Al risveglio si buttano i fotogrammi rimasti in coda nel
# driver (quelli che arrivano subito, senza aspettare la camera): il primo tenuto è stato ripreso dopo la richiesta.
IDLE_AFTER = 3.0
STALE_S = 0.3  # a riposo, un fotogramma più vecchio di così non è «l'ultimo»: chi chiede after=0 ne aspetta uno nuovo
FLUSH_FAST = 0.012  # una lettura più veloce di così viene dalla coda del driver, non dalla camera
FLUSH_MAX = 10
# 0.25.1 (rapporto B02E): una telecamera USB che non manda più fotogrammi si riapre da sola, poche volte e sempre più di
# rado; se non basta resta l'avviso, e ⟳ la riapre a mano
REOPEN_AFTER = 5.0  # secondi di letture fallite di fila, mentre qualcuno chiede fotogrammi, prima di riaprirla
REOPEN_WAITS = (0.0, 5.0, 15.0)  # attesa prima di ogni tentativo; finiti questi non si riprova più da soli
REOPEN_AGAIN = 120.0  # secondi dopo i quali i tentativi finiti si possono rifare
REOPEN_GOOD = 60  # fotogrammi buoni di fila dopo i quali i tentativi si contano di nuovo da zero
STALL_S = 4.0  # 0.23.14: nessun fotogramma nuovo da così tanto, mentre qualcuno li chiede: la telecamera si è fermata


class _FrameSource:
    """Base: un thread legge di continuo e tiene l'ultimo fotogramma con il suo orario."""

    IDLE = False  # 0.20.1: vale solo per le telecamere USB (CameraSource)

    def __init__(self):
        self._lock = threading.Condition()
        self._frame = None
        self._t = 0.0
        self._running = True
        self._wanted = time.time()  # ultima richiesta di un fotogramma
        self._woke = time.time()  # ultimo risveglio dal riposo (o apertura): da lì si conta se si è fermata
        self.idle = False
        self.n_read = 0  # fotogrammi letti (per il rapporto: quanti al secondo)
        self.t_open = time.time()
        self.n_fail = 0  # 0.25.1: letture fallite dall'apertura
        self.n_idle = 0  # riposi dall'apertura
        self._fail_since = 0.0  # da quando le letture falliscono di fila (0 = l'ultima è riuscita)
        self._fail_after_idle = False  # la prima lettura fallita è stata subito dopo un riposo
        self.size = (0, 0)
        threading.Thread(target=self._loop, daemon=True).start()

    def _grab(self):  # pragma: no cover - implementato dalle sottoclassi
        raise NotImplementedError

    def _flush(self):
        """Al risveglio: legge e butta i fotogrammi già in coda; ritorna il primo arrivato davvero dalla camera."""
        f = None
        for _ in range(FLUSH_MAX):
            t0 = time.time()
            f = self._grab()
            if f is None or time.time() - t0 >= FLUSH_FAST or not self._running:
                break
            f = None  # dalla coda: troppo vecchio
        return f

    def _recover(self):
        """0.25.1: chiamata dal filo di lettura dopo ogni lettura fallita. Le telecamere USB si riaprono (CameraSource)."""

    def _loop(self):
        while self._running:
            svegliata = False
            t0 = time.time()
            if self.IDLE and time.time() - self._wanted > IDLE_AFTER:
                with self._lock:
                    self.idle = True
                    self.n_idle += 1
                    while self._running and time.time() - self._wanted > IDLE_AFTER:
                        self._lock.wait(1.0)
                if not self._running:
                    break
                svegliata, t0 = True, time.time()
                self._fail_since = 0.0  # il tempo passato a riposo non è tempo di letture fallite
                f = self._flush()
                with self._lock:
                    self.idle = False
            else:
                f = self._grab()
            if f is None:
                self.n_fail += 1
                if not self._fail_since:
                    self._fail_since, self._fail_after_idle = t0, svegliata
                if self._running:
                    self._recover()
                time.sleep(0.05)
                continue
            self._fail_since = 0.0
            with self._lock:
                self._frame = f
                self._t = time.time()
                self.n_read += 1
                self.size = (f.shape[1], f.shape[0])
                self._lock.notify_all()

    def get(self, after=0.0, timeout=4.0):
        end = time.time() + timeout
        with self._lock:
            now = time.time()
            woke = self.idle or (self.IDLE and now - self._wanted > IDLE_AFTER)
            self._wanted = now
            if woke:
                self._woke = now
                self._lock.notify_all()  # sveglia la lettura
            old = None
            if after <= 0 and self.IDLE and self._frame is not None and now - self._t > STALE_S:
                # a riposo l'«ultimo» fotogramma può essere vecchio di secondi: se c'è tempo ne aspetto uno nuovo,
                # altrimenti rendo quello che c'è (come prima)
                old, after = self._frame, now
            while self._running and (self._frame is None or self._t <= after):
                left = end - time.time()
                if left <= 0:
                    return None if old is None else old.copy()
                self._lock.wait(left)
            return None if self._frame is None else self._frame.copy()

    def stalled(self, s=None):
        """0.23.14 (domanda a Lucio del 7/12/2026: «la foto del piano si aggiorna solo riavviando il programma, "Scatta
        ora" non fa niente»): la lettura si è fermata? Vero se qualcuno sta chiedendo fotogrammi (non è a riposo) e
        da più di s secondi non ne arriva uno nuovo. -> secondi dall'ultimo fotogramma, oppure 0.0 se va tutto bene.
        Succede quando la telecamera USB perde il collegamento per un attimo: la lettura fallisce per sempre e sotto
        il piano resta l'ultima foto."""
        s = STALL_S if s is None else s
        with self._lock:
            now = time.time()
            # a riposo = nessuno chiede fotogrammi da IDLE_AFTER (self.idle resta vero anche mentre si sta svegliando,
            # e una lettura che non torna più non lo spegnerebbe mai: qui non si guarda)
            if (not self._running or self._frame is None or now - self._wanted > IDLE_AFTER
                    or now - self._woke <= s or now - self._t <= s):
                return 0.0
            return now - self._t

    def frame_time(self):
        """Orario dell'ultimo fotogramma letto (0 = ancora nessuno)."""
        return self._t

    def fps(self):
        """Fotogrammi letti al secondo dall'apertura (per il rapporto)."""
        return self.n_read / max(time.time() - self.t_open, 1e-6)

    def health(self):
        """0.25.1: una riga per il rapporto e per il registro: quanti fotogrammi, quanti falliti, da quando."""
        eta = time.time() - self._t if self._t else None
        txt = f"{self.n_read} fotogrammi letti, ultimo " + ("mai" if eta is None else f"{eta:.1f} s fa")
        txt += f", {self.n_fail} letture fallite, {self.n_idle} riposi"
        if self._fail_since:
            txt += f", ferma da {time.time() - self._fail_since:.1f} s"
            txt += " (dalla prima lettura dopo un riposo)" if self._fail_after_idle else " (durante la lettura)"
        return txt

    def frames(self, n=3, after=0.0):
        out, t = [], after
        while len(out) < n:
            f = self.get(after=t)
            if f is None:
                break
            out.append(f)
            with self._lock:
                t = self._t
        return out

    def close(self):
        self._running = False
        with self._lock:
            self._lock.notify_all()


class PhonePhoto:
    """La «telecamera» che è una foto mandata dal telefono (0.19.0): un'immagine ferma, finché non ne arriva
    un'altra. Ha la stessa faccia delle altre sorgenti (index, size, get, close) ma nessun thread."""

    index = PHONE_CAMERA
    black = False
    mode = "foto"

    def __init__(self):
        self._frame = None
        self.size = (0, 0)
        self.time = 0.0

    def set(self, frame):
        self._frame = frame
        self.size = (frame.shape[1], frame.shape[0])
        self.time = time.time()

    def get(self, after=0.0, timeout=0.0):
        return None if self._frame is None else self._frame.copy()

    def close(self):
        pass


class CameraSource(_FrameSource):
    """Telecamera USB, letta nel primo modo che non dà un'immagine nera (vedi open_capture)."""

    IDLE = True  # 0.20.1: a riposo quando nessuno chiede fotogrammi
    # 0.25.1: riapertura da sola
    n_reopen = _tries = _good = 0  # riaperture riuscite, tentativi da quando è ferma, fotogrammi buoni di fila
    _try_at = 0.0
    _cap_lock = None  # c'è solo dopo un'apertura vera
    _ident = ""

    def __init__(self, index, width=1920, height=1080, size=None, prefer=None, tieni=None):
        """tieni (1.0, testa): (modo, misura) della sua calibrazione, da ritrovare se si può."""
        self.index = index
        self.black = False
        probe = LAST_PROBE.get(index)
        if size is not None:  # 0.20.0, camera della testa: 1280 × 720, di preferenza MJPG (meno banda USB)
            self.cap, self.mode, frame, self.black = self._apri_testa(index, size, prefer, tieni)
        elif probe and probe.get("mode"):  # la ricerca (in un thread a parte) ha già provato i modi: niente attese qui
            warm = 0.5 if probe.get("black") else 1.0  # già vista nera: inutile aspettare l'esposizione
            self.cap, self.mode, frame, self.black = open_patient(index, warm=warm, first=probe["mode"],
                                                                  only_first=True)
        else:
            self.cap, self.mode, frame, self.black = open_patient(index, warm=1.0, only_first=True)
        if self.cap is None:
            raise RuntimeError(tr("camera {0} non disponibile", index))
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        # 0.20.2, camera della testa: la messa a fuoco automatica cambia la scala e la calibrazione salterebbe
        self.lock_focus = size is not None
        self.autofocus = self._lock_focus() if self.lock_focus else ""
        self._dark_since = time.time() - 2.0 if self.black else None  # aperta nera: resta «nera» da subito
        self._checked = 0.0
        self._cap_lock = threading.Lock()  # 0.25.1: chiusura e riapertura non si incrociano
        self._ident = NAMES.get(index, "") if sys.platform == "win32" else device_identity(index)
        super().__init__()
        if frame is not None:
            with self._lock:
                self._frame, self._t = frame, time.time()
                self.size = (frame.shape[1], frame.shape[0])

    @staticmethod
    def _apri_testa(index, size, prefer, tieni):
        """1.0: la misura scelta con le foto; se no come sempre. Un modo «nativo» non ascolta la misura chiesta (la
        U20CAM restava a 640 × 480): senza una calibrazione da rispettare si parte da uno che la ascolta."""
        noti = {m[0]: m for m in modes()}
        scelta = misura_scelta(index)
        if scelta is not None:
            r = open_patient(index, warm=1.0, first=scelta["modo"], only_first=True,
                             size=scelta["chiedi"] or scelta["misura"])
            if r[0] is not None and r[2] is not None and (r[2].shape[1], r[2].shape[0]) == scelta["misura"]:
                return r
            if r[0] is not None:
                r[0].release()
        first = remembered_mode(index)
        if first not in noti or (tieni is None and noti[first][2] is None and prefer in noti):
            first = prefer
        r = open_patient(index, warm=1.0, first=first, size=size)
        if tieni is None or r[0] is None or r[2] is None or tieni[0] not in noti:
            return r
        vuole = (tieni[0], tuple(tieni[1]))
        if (r[1], (r[2].shape[1], r[2].shape[0])) == vuole:
            return r
        r[0].release()
        t = open_patient(index, warm=1.0, first=tieni[0], only_first=True, size=vuole[1])
        if t[0] is not None and t[2] is not None and (t[1], (t[2].shape[1], t[2].shape[0])) == vuole:
            return t
        if t[0] is not None:
            t[0].release()
        return open_patient(index, warm=1.0, first=first, size=size)

    def _lock_focus(self):
        """Spegne la messa a fuoco automatica, se la camera lo permette (prima che parta la lettura).
        -> "off" spenta da FreeLaserCut, "on" c'è ma non si spegne, "" la camera non la dichiara."""
        try:
            before = float(self.cap.get(cv2.CAP_PROP_AUTOFOCUS))
            done = bool(self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0))
            after = float(self.cap.get(cv2.CAP_PROP_AUTOFOCUS))
        except Exception:  # noqa: BLE001
            from . import diag as _diag

            _diag.ignored("telecamera: messa a fuoco automatica")
            return ""
        if done and after == 0:
            state = "off" if before != 0 else ""
        elif before > 0:
            state = "on"
        else:
            state = ""
        cam_log(f"camera {self.index}: messa a fuoco automatica prima {before:g}, dopo {after:g} → {state or '—'}")
        return state

    def _recover(self):
        """0.25.1 (rapporto B02E: vista della testa ferma sulla prima immagine). Quando la lettura fallisce di fila la
        telecamera si chiude e si riapre nello stesso modo e alla stessa risoluzione: con un'altra inquadratura la
        calibrazione non varrebbe più. Se al suo posto ora c'è un'altra telecamera non si tocca niente."""
        if self._cap_lock is None or sys.platform == "darwin":
            return  # sul Mac una telecamera si apre solo dal filo della finestra: lì restano l'avviso e ⟳
        now = time.time()
        if self._tries and now - self._try_at > REOPEN_AGAIN:
            self._tries = 0  # è passato del tempo e qualcuno la chiede di nuovo: vale la pena riprovare
        if now - self._fail_since < REOPEN_AFTER or self._tries >= len(REOPEN_WAITS):
            return
        if not self._tries:
            cam_log(f"camera {self.index} ({self.mode}): {self.health()}")
            self._try_at = now + REOPEN_WAITS[0]
        if now < self._try_at or self.index in OPENING:
            return
        self._tries += 1
        self._try_at = now
        n, tot = self._tries, len(REOPEN_WAITS)
        why = self._reopen()
        if why:
            cam_log(f"camera {self.index}: riapertura {n} di {tot} non riuscita ({why})")
            if n < tot:
                self._try_at = time.time() + REOPEN_WAITS[n]
        else:
            self.n_reopen += 1
            cam_log(f"camera {self.index}: riaperta da sola (tentativo {n} di {tot})")

    def _reopen(self):
        """Chiude e riapre la telecamera, nel filo di lettura. -> "" se è andata, altrimenti perché no."""
        want = tuple(self.size)
        with self._cap_lock:
            if not self._running:
                return "chiusa"
            old, self.cap = self.cap, None
        OPENING.add(self.index)  # già da qui: chiudere una telecamera bloccata può durare secondi, e nessuno la apra intanto
        try:
            if old is not None:
                old.release()
            ident = device_identity(self.index)
            if self._ident and ident != self._ident:
                return "la telecamera non c'è più" if not ident else "al suo posto c'è un'altra telecamera"
            cap, mode, frame, black = open_capture(self.index, warm=1.0, first=self.mode, only_first=True, size=want)
        finally:
            OPENING.discard(self.index)
        if cap is None:
            return "non si apre"
        size = None if frame is None else (frame.shape[1], frame.shape[0])
        with self._cap_lock:
            ok = self._running and mode == self.mode and size == want
            if ok:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if self.lock_focus:
                    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
                self.cap = cap
        if not ok:
            cap.release()
            return "chiusa" if not self._running else f"altra inquadratura: {mode} {size}, prima {self.mode} {want}"
        self._fail_since = 0.0
        self._good = 0
        return ""

    def _grab(self):
        cap = self.cap
        if cap is None:
            return None
        ok, f = cap.read()
        if not ok or f is None:
            self._good = 0
            return None
        self._good += 1
        if self._tries and self._good >= REOPEN_GOOD:
            self._tries = 0
        now = time.time()
        if now - self._checked > 1.0:  # ogni secondo: l'immagine è diventata nera (o è tornata)?
            self._checked = now
            dark = is_black(f)
            if dark and self._dark_since is None:
                self._dark_since = now
            elif not dark:
                self._dark_since = None
            self.black = dark and now - self._dark_since >= 2.0
        return f

    def close(self):
        super().close()
        time.sleep(0.1)
        with self._cap_lock:
            cap, self.cap = self.cap, None
        if cap is not None:
            cap.release()


def device_identity(index):
    """0.25.1: a quale porta USB è attaccata la telecamera con questo numero ("" = non si sa). Staccando e riattaccando
    una telecamera il sistema può dare il suo numero a un'altra: prima di riaprirla si controlla che sia ancora lei.
    Linux: percorso della porta e nome, dal sistema. Windows: il nome (due telecamere uguali non si distinguono)."""
    if not isinstance(index, int) or index < 0:
        return ""
    try:
        if sys.platform.startswith("linux"):
            base = f"/sys/class/video4linux/video{index}"
            if not os.path.isdir(base):
                return ""
            with open(os.path.join(base, "name"), encoding="utf-8", errors="replace") as fh:
                return os.path.realpath(os.path.join(base, "device")) + "|" + fh.read().strip()
        if sys.platform == "win32":
            return str(usb_camera_names().get(index, "") or "")
    except Exception:  # noqa: BLE001 — senza identità si riapre come farebbe ⟳
        pass
    return ""


class NetCamera(_FrameSource):
    """Telecamera di rete: una foto alla volta da un indirizzo http (Falcon A1 Pro, A1C, T1: porta 8080,
    /media/getCapturePhoto) o un flusso rtsp. Il server della macchina è lento (circa 1 s a foto) e si blocca se
    riceve due richieste insieme o una richiesta interrotta: una sola richiesta alla volta, attesa lunga, e durante
    il lavoro (quando la macchina non manda foto) resta l'ultima immagine buona."""

    def __init__(self, url, interval=1.0, timeout=12.0):
        self.index = url
        self.url = url
        self.interval = interval
        self.timeout = timeout
        self.method = None
        self.black = False
        self.error = ""
        self.fails = 0
        self._last = 0.0
        self._cap = None
        self._rtsp = url.lower().startswith("rtsp://")
        super().__init__()

    def _grab(self):
        if self._rtsp:
            if self._cap is None:  # aperto qui, nel thread di lettura: un indirizzo sbagliato non blocca la finestra
                self._cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
                if not self._cap.isOpened():
                    self.error = tr("flusso video non disponibile: {0}", safe_url(self.url))
                    self._cap.release()
                    self._cap = None
                    time.sleep(3.0)
                    return None
            ok, f = self._cap.read()
            return f if ok else None
        wait = self.interval - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        if not self._running:
            return None
        self._last = time.time()
        img, m, why = fetch_snapshot(self.url, self.timeout, self.method)
        if img is None:
            self.fails += 1
            self.error = why
            if self.fails in (1, 5) or self.fails % 30 == 0:
                cam_log(f"rete {safe_url(self.url)}: nessuna foto ({why}), tentativo {self.fails}")
            if self.method and self.fails >= 3:
                self.method = None  # riprovo anche l'altro modo di chiedere la foto
            time.sleep(min(5.0, 0.5 * self.fails))
            return None
        if self.method != m or self.fails:
            cam_log(f"rete {safe_url(self.url)}: {why}")
        self.method, self.fails, self.error = m, 0, ""
        self.black = is_black(img)
        return img

    def get(self, after=0.0, timeout=4.0):
        # una foto dalla rete arriva in 1–3 secondi: chi aspetta una foto nuova (calibrazione) aspetta di più
        return super().get(after, timeout if after <= 0 else max(timeout, self.timeout + self.interval + 2))

    def close(self):
        super().close()
        if self._cap is not None:
            time.sleep(0.1)
            self._cap.release()


def probe_net(text, timeout=12.0):
    """Prova un indirizzo: (url, immagine | None, spiegazione). Prima controlla che la porta risponda, per non
    aspettare 12 secondi un indirizzo sbagliato."""
    url = net_url(text)
    if not url:
        return "", None, tr("Indirizzo vuoto")
    if url.lower().startswith("rtsp://"):
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        ok, f = cap.read() if cap.isOpened() else (False, None)
        cap.release()
        return url, (f if ok else None), ("rtsp" if ok else tr("Il flusso video non risponde"))
    import urllib.parse

    u = urllib.parse.urlsplit(url)
    host, port = u.hostname or "", u.port or (443 if u.scheme == "https" else 80)
    if is_laser_link(host, port):
        cam_log(f"rete {safe_url(url)}: è il collegamento del laser, non lo interrogo")
        return url, None, tr("{0}, porta {1}: {2}.", host, port, laser_link_text())
    if not port_open(host, port, 2.0):
        cam_log(f"rete {safe_url(url)}: porta {port} chiusa o macchina irraggiungibile")
        return url, None, tr("Nessuna risposta da {0} sulla porta {1}: controlla l'indirizzo e che la macchina sia "
                             "accesa e collegata.", host, port)
    img, m, why = fetch_snapshot(url, timeout)
    cam_log(f"prova rete {safe_url(url)}: {why}")
    return url, img, why


def auto_net_candidates(laser_port=None):
    """Indirizzi da provare da soli: il Falcon col cavo USB (192.168.10.1) e la macchina collegata in Wi-Fi."""
    out = [USB_NET_HOST]
    if isinstance(laser_port, str) and laser_port.startswith("tcp://"):
        ep = endpoint(laser_port)
        h = laser_port[6:].split(":")[0]
        # 0.19.1: se i comandi del laser passano proprio dalla 8080, lì non c'è una telecamera: non si prova
        if h and h not in out and not (ep and ep[1] == NET_PORT):
            out.append(h)
    return out


class SimCamera(_FrameSource):
    """Camera virtuale che inquadra il simulatore con prospettiva e lente "fish-eye" note.
    Serve a provare (e collaudare) AutoCam senza hardware."""

    PPM = 2.0
    W, H = 1280, 720

    def __init__(self, sim, occlude=False, k=0.10, seed=1, view=1.0, gantry=False):
        """view > 1: camera montata bassa, vede solo la parte centrale del piano."""
        self.index = SIM_CAMERA
        self.gantry = gantry
        self.sim = sim
        self.occlude = occlude
        self.k = k
        self.rng = np.random.default_rng(seed)
        bx, by = float(sim.settings[130]), float(sim.settings[131])
        self.bed = (bx, by)
        self.tw, self.th = int(bx * self.PPM), int(by * self.PPM)
        src = np.float32([[0, self.th], [self.tw, self.th], [self.tw, 0], [0, 0]])  # (0,0) (X,0) (X,Y) (0,Y)
        dst = np.float32([[250, 690], [1040, 676], [935, 88], [322, 104]])
        dst = (dst - np.float32([640, 390])) * view + np.float32([640, 390])
        self.Hpx = cv2.getPerspectiveTransform(src, dst)
        self.c = np.array([self.W / 2, self.H / 2])
        self.f = math.hypot(self.W / 2, self.H / 2)
        jj, ii = np.meshgrid(np.arange(self.W, dtype=np.float32), np.arange(self.H, dtype=np.float32))
        xd, yd = (jj - self.c[0]) / self.f, (ii - self.c[1]) / self.f
        g = 1 + self.k * (xd * xd + yd * yd)
        ux, uy = self.c[0] + xd * g * self.f, self.c[1] + yd * g * self.f
        # da pixel camera "senza lente" a pixel della vista dall'alto
        pts = np.stack([ux.ravel(), uy.ravel()], axis=1).reshape(-1, 1, 2).astype(np.float64)
        top = cv2.perspectiveTransform(pts, np.linalg.inv(self.Hpx)).reshape(self.H, self.W, 2)
        self.mx = top[..., 0].astype(np.float32)
        self.my = top[..., 1].astype(np.float32)
        base = np.full((self.th, self.tw, 3), (176, 196, 214), np.uint8)  # cartone chiaro (BGR)
        for y in range(0, self.th, 18):
            cv2.line(base, (0, y), (self.tw, y + 6), (168, 188, 206), 1)
        self.material = base
        self._marks_done = 0
        super().__init__()

    def _top(self, x, y):
        return int(round(x * self.PPM)), int(round(self.th - y * self.PPM))

    def true_img(self, bed_pts):
        """Posizione vera in pixel di punti del piano (per misurare l'errore nei test)."""
        bed_pts = np.atleast_2d(np.asarray(bed_pts, float))
        top = np.stack([bed_pts[:, 0] * self.PPM, self.th - bed_pts[:, 1] * self.PPM], axis=1)
        u = cv2.perspectiveTransform(top.reshape(-1, 1, 2), self.Hpx).reshape(-1, 2)
        xu = (u - self.c) / self.f
        xd = xu.copy()
        for _ in range(30):
            xd = xu / (1 + self.k * (xd ** 2).sum(axis=1, keepdims=True))
        return self.c + xd * self.f

    def _grab(self):
        time.sleep(1 / 15)
        sim = self.sim
        if not sim.is_open:
            return None
        marks = sim.burn_marks
        while self._marks_done < len(marks):
            x, y = sim.to_bed(*marks[self._marks_done])
            cv2.circle(self.material, self._top(x, y), int(0.45 * self.PPM) + 1, (52, 58, 66), -1, cv2.LINE_AA)
            self._marks_done += 1
        img = self.material.copy()
        x, y = sim.to_bed(sim.pos[0], sim.pos[1])
        firing = sim.state == "Run" and sim.power > 0
        # testa: il corpo sta più in alto del piano, quindi dalla camera appare spostato
        off = 0 if self.occlude else 38
        hx0, hy0 = self._top(x - 22, y + off + 30)
        hx1, hy1 = self._top(x + 22, y + off - 18)
        if firing:
            cx, cy = self._top(x, y)
            glow = np.zeros_like(img)
            cv2.circle(glow, (cx, cy), 9, (255, 190, 90), -1, cv2.LINE_AA)
            glow = cv2.GaussianBlur(glow, (0, 0), 3)
            img = cv2.add(img, glow)
            cv2.circle(img, (cx, cy), 2, (255, 240, 220), -1, cv2.LINE_AA)
        if self.gantry:  # trave dell'asse X: attraversa tutto il piano e si muove con la testa
            gx0, gy0 = self._top(-20, y + off + 14)
            gx1, gy1 = self._top(self.bed[0] + 20, y + off - 10)
            cv2.rectangle(img, (gx0, gy0), (gx1, gy1), (70, 66, 60), -1)
        cv2.rectangle(img, (hx0, hy0), (hx1, hy1), (40, 38, 36), -1)
        cam = cv2.remap(img, self.mx, self.my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(30, 30, 30))
        gain = self.rng.uniform(0.97, 1.03)
        noise = self.rng.normal(0, 2.0, cam.shape)
        return np.clip(cam.astype(np.float32) * gain + noise, 0, 255).astype(np.uint8)


# ======================================================================= AutoCam
PERSO_STOP = 1.0  # mm: oltre, la macchina ha perso passi e la calibrazione non vale (0.23.11)
PERSO_AVVISO = 0.5
# 1.0: lo stesso controllo già dopo 2, 6 e 18 dischi, quando la camera non è ancora calibrata e la misura è più
# grossolana. Serve a fermarsi prima che la testa arrivi a un finecorsa, non a dare un voto. I dischi stanno a 12 mm dal
# bordo: chi perde più di 1,2 mm a disco si ferma al primo, più di 0,4 al secondo, più di 0,1 al terzo, e fra un
# controllo e l'altro nessuno di questi arriva a 12 mm
PERSO_PRESTO = {2: 2.5, 6: 2.5, 18: 2.0}  # {dischi incisi: mm oltre cui ci si ferma}


def causa_motori(ctl):
    """0.23.12 (Jens, Ortur R2, 3-4/12/2026): seconda causa possibile di un disco di controllo fuori posto. Da ferma,
    in attesa della foto, la scheda toglie corrente ai motori dopo il ritardo $1 e cavi o tubo dell'aria spostano la
    testa (Grbl v1.1, «$1 – Step idle delay»: 255 = motori sempre alimentati). -> la frase da aggiungere al
    messaggio; "" se $1 non si conosce o è già 255 (anche il 255 messo dalla casella «Tieni alimentati i motori
    durante la calibrazione», 0.23.12: con la casella spuntata questa causa non c'è)."""
    letti = getattr(ctl, "board_settings", None) or {}
    try:
        v = float(letti.get(1, letti.get("1")))
    except (TypeError, ValueError):
        return ""
    if not 0 <= v < 255:
        return ""
    return " " + tr("Altra causa possibile: da ferma, mentre aspetta la foto, la scheda toglie corrente ai motori "
                    "(impostazione $1, adesso {0:g}) e cavi o tubo dell'aria possono spostare la testa. Rifai la "
                    "calibrazione con la casella «Tieni alimentati i motori durante la calibrazione» spuntata.", v)


def posizione_persa(model, controllo):
    """0.23.11: di quanti mm il disco di controllo non è dove dovrebbe rispetto al primo disco, o None.
    controllo = (primo sul piano, primo nella foto, controllo sul piano, controllo nella foto). Si confronta lo scarto
    nella foto con quello atteso dal modello vicino al primo disco (la prospettiva locale si conosce bene anche se il
    modello, adattato a dischi spostati, è un po' storto): (scarto misurato − atteso), riportato in mm."""
    if model is None or not controllo:
        return None
    (b0, i0, b1, i1) = controllo
    p = model.bed_to_img(np.array([b0, b1, (b0[0] + 1.0, b0[1]), (b0[0], b0[1] + 1.0)], float))
    atteso = p[1] - p[0]
    misurato = np.array(i1, float) - np.array(i0, float)
    J = np.stack([p[2] - p[0], p[3] - p[0]], axis=1)  # pixel per mm in X e in Y
    try:
        err = np.linalg.solve(J, misurato - atteso)
    except np.linalg.LinAlgError:
        return None
    return float(np.hypot(*err))


class CalibrationCancelled(Exception):
    pass


def puntino_vietato(profile):
    """1.0: il puntino a bassa potenza non si usa con un raggio che non si vede (infrarosso, CO2: nessuno si accorge che
    è acceso, e la camera non lo vede) né con la potenza regolata dalla manopola (K40: l'«1–3 %» sarebbe la potenza
    piena della manopola, e il cartone si incide). Stessa regola di Puntino e Lucciola (occhiali.invisibile)."""
    from . import occhiali

    return bool(getattr(profile, "power_knob", False)) or bool(occhiali.invisibile(profile))


def perche_niente_puntino():
    return tr("Con questo laser il puntino non si usa: il raggio è invisibile, oppure la potenza si regola con la "
              "manopola e il laser inciderebbe. Scegli il metodo con il bersaglio inciso.")


class DiscoVietato(RuntimeError):
    """1.0: il disco cadrebbe in una zona vietata alla testa. Il programma del disco non è partito e la testa non si è
    mossa: quel disco si salta, la calibrazione va avanti con gli altri."""


class PosizionePersa(RuntimeError):
    """1.0: un disco di controllo inciso a metà dice che la testa non è più dove la scheda crede."""

    def __init__(self, mm):
        super().__init__(f"{mm:.1f} mm")
        self.mm = float(mm)


def perso_in_riga(p0, i0, p1, i1, pc, ic):
    """Come posizione_persa quando c'è solo la prima fila: due dischi della fila (p0 → p1, stessa Y) e un disco di
    controllo sulla stessa fila. La scala è quella fra i due dischi, uguale nei due versi. -> mm o None."""
    a = (np.array(i1, float) - np.array(i0, float)) / (p1[0] - p0[0]) if p1[0] != p0[0] else np.zeros(2)
    scala = float(np.hypot(*a))
    if scala < 1e-6:
        return None
    return float(np.hypot(*(np.array(ic, float) - np.array(i0, float) - a * (pc[0] - p0[0])))) / scala


DISCO_LIBERO = 6.0  # mm fra i centri di due dischi (Ø 4) perché nella foto restino due macchie separate


def perso_in_curva(p0, i0, i1, i2, passo, pc, ic):
    """Come perso_in_riga con tre dischi di fila alla stessa distanza `passo` (p0 il primo): la curva che passa per i
    tre segue anche una lente molto curva, dove la retta fra due dischi sbaglia di oltre 1 mm. -> mm o None."""
    a, b, c = (np.array(v, float) for v in (i0, i1, i2))
    scala = float(np.hypot(*(b - a))) / abs(passo) if passo else 0.0
    if scala < 1e-6:
        return None
    t = (pc[0] - p0[0]) / passo
    atteso = a * (t - 1.0) * (t - 2.0) / 2.0 - b * t * (t - 2.0) + c * t * (t - 1.0) / 2.0
    return float(np.hypot(*(np.array(ic, float) - atteso))) / scala


def perso_vicino(p0, i0, px, ix, py, iy, pc, ic):
    """Scarto (mm) del disco di controllo pc/ic rispetto al disco p0/i0, con la scala e il verso presi dai due dischi
    vicini: px sulla stessa fila, py sulla stessa colonna. Vale qualunque lente abbia la camera. -> mm o None."""
    dx, dy = px[0] - p0[0], py[1] - p0[1]
    if abs(dx) < 1e-6 or abs(dy) < 1e-6:
        return None
    J = np.stack([(np.array(ix, float) - np.array(i0, float)) / dx, (np.array(iy, float) - np.array(i0, float)) / dy],
                 axis=1)
    atteso = J @ np.array([pc[0] - p0[0], pc[1] - p0[1]], float)
    try:
        err = np.linalg.solve(J, np.array(ic, float) - np.array(i0, float) - atteso)
    except np.linalg.LinAlgError:
        return None
    return float(np.hypot(*err))


def coppia_vista(visti, fatti, n):
    """I primi due dischi vicini della prima fila, già incisi e visti tutti e due. -> (a, a + 1) o None."""
    for a in range(min(fatti, n) - 1):
        if a in visti and a + 1 in visti:
            return a, a + 1
    return None


def sopra(k, n):
    """Il disco della fila dopo sulla stessa colonna del disco k (la griglia è a serpentina)."""
    return (k // n + 1) * n + (n - 1 - k % n)


def posto_finale(grid, n, k):
    """Dove incidere il disco di controllo finale: a 8 mm dal disco k, sulla sua fila, verso il centro. None se lì
    toccherebbe il disco vicino (piani molto piccoli, o margini scelti grandi): un disco che ne tocca un altro nella
    foto è una macchia sola, e la misura direbbe «posizione persa» a una macchina che non ha perso niente."""
    if len(grid) < 2 or n < 2:
        return None
    passo = abs(grid[1][0] - grid[0][0])
    if passo - 8.0 < DISCO_LIBERO:
        return None
    fila = [g[0] for g in grid[(k // n) * n:(k // n + 1) * n]]
    x, y = grid[k]
    return (x + (8.0 if x <= (min(fila) + max(fila)) / 2.0 else -8.0), y)


class _Prospettiva:
    """La sola prospettiva dei dischi visti finora, al posto della calibrazione che ancora non c'è."""

    def __init__(self, pairs):
        self.H, _ = cv2.findHomography(np.float32([p[0] for p in pairs]), np.float32([p[1] for p in pairs]), cv2.LMEDS)

    def bed_to_img(self, pts):
        return cv2.perspectiveTransform(np.float64(pts).reshape(-1, 1, 2), self.H).reshape(-1, 2)


class BoardRebooted(RuntimeError):
    """0.21.2: la scheda si è riavviata da sola mentre la calibrazione muoveva la testa (rapporti E933 e 44A1)."""

    def __init__(self, profile=None, board=None):
        tx, ty = profile.travel() if profile is not None and hasattr(profile, "travel") else (0.0, 0.0)
        if board and (tx > board[0] + 1.0 or ty > board[1] + 1.0):
            # 0.25.0 (Roberto C., Falcon A1): quattro riavvii di fila, tutti con la testa contro il fondo. Non era il cavo
            super().__init__(tr("la scheda del laser si è riavviata durante il movimento: probabilmente la testa ha battuto "
                                "contro il bordo. Il profilo dice {0:g} × {1:g} mm, la scheda {2:g} × {3:g} mm. Correggi "
                                "l'area nella scheda Macchina, poi rifai l'homing e riprova", tx, ty, *board))
            return
        super().__init__(tr("la scheda del laser si è riavviata da sola durante il movimento e la posizione della testa "
                            "è persa. Controlla il cavo USB (meglio senza hub, collegato direttamente al computer) e "
                            "l'alimentazione del laser, poi rifai l'homing e riprova"))


def disc_lines(ux, uy, s, feed, vel=giri.VEL_MAX):
    """Un disco pieno Ø 4 mm (quattro cerchi) centrato in (ux, uy), in coordinate di lavoro assolute. 1.0: ci si va a
    laser spento con la velocità `vel` scritta, non più in G0 (che va alla velocità massima della scheda)."""
    out = []
    for r in (2.0, 1.5, 1.0, 0.5):
        out += [giri.vai(ux + r, uy, vel), f"G1 F{feed:.0f} S{s:.0f}", f"G2 X{ux + r:.3f} Y{uy:.3f} I{-r:.3f} J0",
                "S0"]
    return out


def test_disc_lines(s, feed, vel=giri.VEL_MAX):
    """0.23.10: un disco di prova dove sta la testa adesso (in relativo, la testa torna al punto di partenza)."""
    out = ["G91 G21", "M4 S0"]
    for r in (2.0, 1.5, 1.0, 0.5):
        out += [f"G1 X{r:.3f} S0 F{vel:.0f}", f"G1 F{feed:.0f} S{s:.0f}", f"G2 X0 Y0 I{-r:.3f} J0", "S0",
                f"G1 X{-r:.3f} S0 F{vel:.0f}"]
    return out + ["M5 S0", "G90"]


def griglia_incisa(profile):
    """I dischi dell'ultimo bersaglio inciso con questa macchina, [(x, y, riga, colonna)]: quelli segnati nel profilo, o
    (cartoni incisi fino alla 0.25.1) la griglia di sempre a 14 mm dai bordi."""
    q = giri.riquadro_valido(getattr(profile, "dischi_incisi", None), profile.bed_x, profile.bed_y)
    return cc.seq_grid(profile.bed_x, profile.bed_y) if q is None else cc.seq_grid_in(q)


SPOT_MAX_MM = 5.0  # 0.23.13: oltre, una calibrazione del piano non si tiene (e una già salvata si segnala)


def spot_usable(model):
    """La calibrazione ha un errore sensato? (numeri finiti, errore medio entro SPOT_MAX_MM)"""
    try:
        r = float(model.rms_mm)
    except (TypeError, ValueError, AttributeError):
        return False
    return math.isfinite(r) and 0.0 <= r <= SPOT_MAX_MM


def shown_error_mm(model):
    """L'errore da scrivere in un messaggio: un numero finito, al più 9999."""
    try:
        r = float(model.rms_mm)
    except (TypeError, ValueError, AttributeError):
        return 9999.0
    return min(r, 9999.0) if math.isfinite(r) and r >= 0 else 9999.0


class AutoCam(QObject):
    progress = Signal(int, int, str)  # passo, totale, testo
    detected = Signal(object)  # lista di (u, v) trovati finora, per disegnarli sull'anteprima
    need_user = Signal(str)  # serve un'azione dell'utente (poi continue_() o cancel())
    finished = Signal(object, str)  # CameraModel | None, messaggio
    photo_ready = Signal(object)  # 0.17.5, metodo "photo": foto dei dischi incisi per metterli a mano
    clic_needed = Signal(object)  # 0.23.19, metodo "clic": una foto della testa ferma, serve il clic della persona

    # 0.23.18: False nelle procedure che muovono la testa senza incidere dischi («Controlla», allineamento, foto a
    # mosaico): il messaggio dell'allarme 1 non parla di dischi da rifare
    incide = True

    def __init__(self, ctl, cam, profile, grid_n=5, method="auto"):
        super().__init__()
        self.ctl = ctl
        self.cam = cam
        self.profile = profile
        self.grid_n = grid_n
        self.method = method
        self._cancel = threading.Event()
        self._go = threading.Event()
        self._ok_user = False
        self.used_method = None
        self.visible = None
        self.target_grid = None
        # 0.17.5: per la correzione a mano dei dischi incisi
        self.last_photo = None  # foto finale (testa parcheggiata) del bersaglio inciso
        self.park = None  # dove è stata parcheggiata la testa
        self.park_hint = None  # parcheggio già noto (dalla calibrazione salvata): niente giro per cercarlo
        self.guess = {}  # {indice del disco: (u, v)} trovati da soli, anche quelli scartati
        self._reboots0 = getattr(ctl, "reboots", 0)  # 0.21.2: riavvii della scheda già visti prima di cominciare
        self._spot_failed = False  # 0.21.2: il puntino non è bastato e si passa al bersaglio inciso
        # 0.23.10 (Mauro): potenza e velocità dei dischi incisi, scelte nel pannello (prima: 40% e 1000 fissi)
        tp, tf = getattr(profile, "target_power", None), getattr(profile, "target_speed", None)
        self.target_pct = float(tp()) if callable(tp) else 40.0
        self.target_feed = float(tf()) if callable(tf) else 1000.0

    # ---- controllo dall'interfaccia
    # 0.25.0 (#47): macchina senza homing, 0 confermato a mano. Tutto più piano e, prima, un giro di prova a passi crescenti
    zero_a_mano = False
    FEED_A_MANO = 2500
    FEED_PROVA = 1500
    PASSI_PROVA = (0.1, 0.25, 0.5, 1.0)
    keep_motors = False  # 0.23.12: tenere alimentati i motori da fermi ($1=255) per la durata della procedura
    _motori = None
    _finita = False
    _occupata = False
    motori_avviso = ""

    def start(self):
        self._reboots0 = getattr(self.ctl, "reboots", 0)
        self._t_start = time.time()  # 0.23.17: un allarme 1 di prima della calibrazione non è colpa sua
        self._homed0 = bool(getattr(self.ctl, "homed", False))  # 0.23.19: bordi imparati solo con lo zero vero
        self._passata = giri.Passata()  # 1.0: dove la testa è già stata senza toccare niente
        from . import motori_fermi

        # 0.23.12 (Jens, Ortur R2): un solo meccanismo per tutte le procedure che parcheggiano e fotografano.
        # Qui, nel filo della finestra, si scrive su disco il valore di prima; la scheda si tocca nel filo di lavoro
        self._motori = None
        self.motori_avviso = ""
        if self.keep_motors:
            g = motori_fermi.Guardia(self.ctl)
            if g.prenota():
                self._motori = g
        motori_fermi.occupa()
        self._occupata = True
        self._finita = self._detto = False
        threading.Thread(target=self._run_motori, daemon=True).start()

    def _run_motori(self):
        g = self._motori
        try:
            if g is not None and not g.accendi(self._cancel.is_set):
                self.motori_avviso = g.avviso
                if g.avviso:
                    self._note("motori alimentati da fermi: non riuscito")
                    try:
                        self.ctl.message.emit(g.avviso)
                    except (RuntimeError, AttributeError):
                        pass
            elif g is not None:
                self._note(f"motori alimentati da fermi: $1=255 (prima {g.prima})")
            self._run()
        except Exception as exc:  # noqa: BLE001 — l'esito si dice sempre: senza, la calibrazione resterebbe «in corso»
            self._note(f"calibrazione della camera: interrotta · {exc}")
            if not self._detto:
                self._fine(None, tr("Calibrazione interrotta: {0}", exc))
        finally:
            if not self._finita:  # una procedura finita senza dire niente (non dovrebbe succedere): si rimette lo stesso
                self._motori_fine()

    def _motori_fine(self):
        """Rimette $1 com'era (se era stato cambiato) e libera la finestra. -> testo da aggiungere all'esito."""
        from . import motori_fermi

        if self._finita:
            return ""
        self._finita = True
        g, testo = getattr(self, "_motori", None), getattr(self, "motori_avviso", "")
        try:
            if g is not None:
                if g.ripristina():
                    if g.scritto:
                        self._note(f"motori alimentati da fermi: rimesso $1={g.prima}")
                else:
                    self._note(f"motori alimentati da fermi: $1={g.prima} NON rimesso")
                    testo = g.avviso
        finally:
            if self._occupata:
                self._occupata = False
                motori_fermi.libera()
        return testo

    def _fine(self, result, msg):
        """0.23.12: la fine di ogni procedura passa da qui: prima la scheda torna com'era, poi si dice l'esito."""
        extra = self._motori_fine()
        if extra:
            msg = (str(msg) + "\n\n" if msg else "") + extra
        self._detto = True
        self.finished.emit(result, msg)

    def _note(self, text):
        """0.21.2: una riga «#» nel registro della comunicazione (finisce nei rapporti)."""
        note = getattr(self.ctl, "note", None)
        if note is not None:
            try:
                note.emit(text)
            except RuntimeError:
                pass

    def cancel(self):
        self._cancel.set()
        self._go.set()

    def continue_(self):
        self._ok_user = True
        self._go.set()

    # ---- utilità
    def _check(self):
        if self._cancel.is_set():
            raise CalibrationCancelled()
        code, when = getattr(self.ctl, "_last_alarm", (0, 0.0)) or (0, 0.0)
        if self.ctl.last_status.get("state") == "Alarm" and when < getattr(self, "_t_start", 0.0):
            # 0.23.19 (prova sul B1): lo stato «Alarm» può arrivare un attimo prima della riga «ALARM:1». Si aspetta
            # un momento la riga, così il messaggio dice la causa vera
            fine = time.time() + 1.0
            while time.time() < fine:
                code, when = getattr(self.ctl, "_last_alarm", (0, 0.0)) or (0, 0.0)
                if when >= getattr(self, "_t_start", 0.0):
                    break
                time.sleep(0.05)
        finecorsa = code == 1 and when >= getattr(self, "_t_start", 0.0)  # allarme 1 nato in questa procedura
        riavviata = getattr(self.ctl, "reboots", 0) != self._reboots0
        # 0.23.18 (riesame della F, problema 7): alcune schede dopo l'allarme 1 ripartono da sole. Prima usciva
        # «controlla il cavo USB»; la causa è il finecorsa, e si dice quella
        if riavviata and not finecorsa:  # 0.21.2: mai continuare in una posizione sbagliata
            get = getattr(self.ctl, "board_travel", None)
            raise BoardRebooted(self.profile, get() if callable(get) else None)
        if not self.ctl.connected:
            raise RuntimeError(tr("macchina disconnessa"))
        if finecorsa:  # 1.0: anche se lo stato «Alarm» non è ancora arrivato (il messaggio usciva generico)
            # 0.23.17 (Stefano Modena, Falcon A1 Pro, rapporto 9317): finecorsa toccato durante la calibrazione
            tx, ty = self.profile.travel()
            tocco, lato_vero = self._spiega_tocco()
            if tocco == "persa":  # 1.0 (evoluzione2, E18 PRO, 30/12): l'area non c'entra, e non c'è nessun bordo nuovo
                self._note("finecorsa toccato dove la testa era già passata, o dal lato dell'homing: posizione persa")
                raise RuntimeError(tr(
                    "la testa ha toccato un finecorsa (allarme 1) in un punto dove non dovrebbe essercene uno: la "
                    "macchina ha perso la posizione, cioè la testa non era più dove la scheda credeva (oppure il "
                    "finecorsa è scattato per un disturbo). L'area di lavoro del profilo non c'entra. Controlla che "
                    "cinghie e pulegge siano ben strette e che cavi e tubo dell'aria non tirino la testa; se succede "
                    "ancora, abbassa la velocità dei movimenti nella scheda Camera. Poi sblocca, fai "
                    "l'homing e ricomincia da capo.") + causa_motori(self.ctl))
            lato = self._impara_bordo(lato_vero)
            # 0.23.19 (prova sul B1): il bordo toccato resta annotato nel profilo e i giri automatici successivi ne
            # stanno lontani; lo si dice in coda alla spiegazione di sempre
            nota = (" " + tr("Ho preso nota del bordo toccato ({0}): da ora i movimenti automatici ne restano più "
                             "lontani.", tr({"x0": "sinistro", "x1": "destro", "y0": "davanti",
                                             "y1": "dietro"}.get(lato, lato)))) if lato else ""
            if not self.incide or getattr(self, "method", "") == "photo":
                # 0.23.18 (problema 11): «Controlla», allineamento e foto a mosaico non incidono dischi
                raise RuntimeError(tr(
                    "la testa ha toccato un finecorsa (allarme 1). Di solito vuol dire che l'area di lavoro del profilo "
                    "({0:g} × {1:g} mm) è più grande della corsa vera della macchina. Controlla l'area nella scheda "
                    "Macchina, poi sblocca, fai l'homing e riprova", tx, ty) + nota)
            raise RuntimeError(tr(
                "la testa ha toccato un finecorsa (allarme 1). Di solito vuol dire che l'area di lavoro del profilo "
                "({0:g} × {1:g} mm) è più grande della corsa vera della macchina. Controlla l'area nella scheda "
                "Macchina, poi sblocca, fai l'homing e rifai la calibrazione da capo: i dischi incisi finora non "
                "valgono", tx, ty) + nota)
        if self.ctl.last_status.get("state") == "Alarm":
            raise RuntimeError(tr("la macchina è in allarme: sblocca o fai l'homing e riprova"))

    def _vel(self):
        """1.0: la velocità di ogni spostamento di questa procedura (vedi giri.py)."""
        return giri.velocita(self.profile, getattr(self, "feed", None))

    def _manda(self, righe):
        """1.0: un programma di servizio (dischi, puntino, griglia): fermato a metà non si riprende e non conta come
        lavoro della persona."""
        self.ctl.prossimo_di_servizio = True
        self.ctl.stream_job(righe)

    def _segna_passata(self, r=0.0):
        mp = (getattr(self.ctl, "last_status", None) or {}).get("MPos")
        if mp and getattr(self, "_passata", None) is not None:
            try:
                self._passata.segna(*self.profile.to_bed(float(mp[0]), float(mp[1])), r)
            except (TypeError, ValueError, IndexError):
                pass

    def _wait_idle(self, timeout=None):
        if timeout is None:
            timeout = giri.attesa(self.profile, self._vel())
        time.sleep(0.3)
        end = time.time() + timeout
        seen, stable = 0.0, 0
        while time.time() < end:
            self._check()
            st = self.ctl.last_status.get("state")
            if not self.ctl.busy and st == "Idle" and self.ctl.status_time > seen:
                seen = self.ctl.status_time
                stable += 1
                if stable >= 2:
                    self._segna_passata()
                    return
            elif st != "Idle":
                stable = 0
            time.sleep(0.05)
        raise RuntimeError(tr("la macchina non ha finito il movimento in tempo"))

    def _wait_state(self, states, timeout=4):
        end = time.time() + timeout
        while time.time() < end:
            self._check()
            if self.ctl.last_status.get("state") in states:
                return True
            time.sleep(0.02)
        return False

    def _ask(self, text):
        self._go.clear()
        self._ok_user = False
        self.need_user.emit(text)
        self._go.wait()
        if self._cancel.is_set() or not self._ok_user:
            raise CalibrationCancelled()

    def _s(self, pct):
        return pct / 100.0 * self.profile.s_max

    # ---- procedura
    METODI = ("auto", "spot", "target", "photo", "testa", "clic")
    SENZA_LASER = ("testa", "clic")  # solo spostamenti a vuoto ($J): «Ferma» frena subito la testa

    def _run(self):
        if self.method not in self.METODI:
            # 0.23.19 (B1 del 22/12): un valore sbagliato faceva partire il metodo con il bersaglio inciso
            self._note(f"calibrazione della camera: metodo non valido ({self.method!r}), non parte")
            self._fine(None, tr("Calibrazione interrotta: {0}", f"metodo {self.method!r}"))
            return
        if self.zero_a_mano:
            try:
                self._giro_di_prova()
            except CalibrationCancelled:
                self._frena()
                self._safe_off()
                self._fine(None, tr("Calibrazione annullata"))
                return
            except Exception as exc:  # noqa: BLE001
                self._frena()
                self._safe_off()
                self._fine(None, tr("Calibrazione interrotta: {0}", exc))
                return
        if self.method == "photo":  # 0.17.5: solo la foto dei dischi già incisi, per metterli a mano
            try:
                self._check()
                # 0.23.18 (riesame della F, problema 9): il parcheggio salvato può venire da un'altra area (o da un
                # altro profilo): ci si va solo dentro la zona sicura di adesso
                park = self._sicuro(*self.park_hint) if self.park_hint else self._park()[0]
                self.progress.emit(0, 1, tr("Sposto la testa fuori dall'inquadratura e faccio la foto…"))
                self._goto_bed(*park)
                self._wait_idle()
                self.park = park
                self.last_photo = cc._avg(self.cam.frames(3, after=time.time() + 0.3))
                self.target_grid = [g[:2] for g in griglia_incisa(self.profile)]
                self.photo_ready.emit(self)
                self._fine(None, "")
            except CalibrationCancelled:
                self._fine(None, tr("Annullato"))
            except Exception as exc:  # noqa: BLE001
                self._fine(None, tr("Foto non riuscita: {0}", exc))
            return
        self._note(f"calibrazione della camera: inizio (metodo {self.method}, griglia {self.grid_n})")
        try:
            model, msg = self._calibrate()
            self._note("calibrazione della camera: " + ("riuscita" if model is not None else "non riuscita") +
                       (f" ({self.used_method})" if self.used_method else "") +
                       (" · " + str(msg).splitlines()[0] if msg else ""))
            self._fine(model, msg)
        except CalibrationCancelled:
            if self.method in self.SENZA_LASER or self.zero_a_mano:
                self._frena()
            self._safe_off()
            self._note("calibrazione della camera: annullata")
            self._fine(None, tr("Calibrazione annullata"))
        except Exception as exc:  # noqa: BLE001
            self._safe_off()
            self._note(f"calibrazione della camera: interrotta · {exc}")
            self._fine(None, tr("Calibrazione interrotta: {0}", exc))

    def _frena(self):
        try:
            self.ctl.jog_cancel()  # la testa frena subito, non finisce lo spostamento in corso
        except Exception:  # noqa: BLE001
            pass

    def _giro_di_prova(self):
        """0.25.0 (#47): dallo 0 verso l'angolo opposto, a passi sempre più lunghi, piano e a laser spento. Se lo 0 o
        l'area sono sbagliati si vede al primo passo corto, e la persona ferma prima che la testa arrivi a un bordo."""
        from . import head_camera as hc

        self._safe_off()
        self.feed = min(self.FEED_PROVA, self._vel())
        x0, y0, x1, y1 = hc.safe_box(self.profile, self.ctl)
        cu, cv = self.profile.home_corner()
        a = (x0 if cu <= 0.0 else x1, y0 if cv <= 0.0 else y1)
        b = (x1 if cu <= 0.0 else x0, y1 if cv <= 0.0 else y0)
        n = len(self.PASSI_PROVA)
        for i, f in enumerate(self.PASSI_PROVA):
            self._check()
            self.progress.emit(i, n, tr("Giro di prova a laser spento, passo {0} di {1}: se la testa va verso un bordo, "
                                        "ferma subito.", i + 1, n))
            self._goto_bed(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            self._wait_idle()
        self._check()
        self.feed = giri.velocita(self.profile, self.FEED_A_MANO)

    def _safe_off(self):
        try:
            if self.ctl.connected:
                self.ctl.send_line("M5 S0")
        except Exception:  # noqa: BLE001
            from . import diag as _diag

            _diag.ignored("telecamera: laser spento")

    def _calibrate(self):
        bx, by = self.profile.bed_x, self.profile.bed_y
        if self.method == "testa":
            return self._testa_method()
        if self.method == "clic":
            return self._clic_method()
        # 1.0: anche i punti del puntino stanno nella zona sicura (margine scelto, bordi toccati)
        q = giri.riquadro_dischi(self.profile, self.ctl, 15.0)
        grid = cc.calibration_grid_in(q, self.grid_n)
        size = self.cam.size
        if self.method in ("auto", "spot"):
            vietato = puntino_vietato(self.profile)
            if vietato and self.method == "spot":
                return None, perche_niente_puntino()
            if vietato:
                self._note("calibrazione della camera: puntino saltato (raggio invisibile o potenza dalla manopola)")
            pairs = None if vietato else self._spot_method(grid)
            if pairs is not None and len(pairs) >= 9:
                model = cc.fit_with_validation([p[0] for p in pairs], [p[1] for p in pairs], (bx, by), self.cam.size)
                # 0.23.13 (rapporto 4B3A): scelto a mano, il puntino laser passava con qualunque errore; è stata
                # salvata una calibrazione che sbagliava di 1,6 metri. Oltre SPOT_MAX_MM non si tiene.
                if model.rms_mm <= 1.5 or (self.method == "spot" and spot_usable(model)):
                    self.used_method = "puntino laser"
                    return model, self._result_text(model, len(pairs), len(grid))
                if self.method == "spot":
                    self._note(f"calibrazione della camera: puntino laser scartato, errore {model.rms_mm:.1f} mm")
                    return None, tr("Calibrazione non riuscita: con il puntino laser l'errore è di circa {0:.0f} mm, "
                                    "troppo per usarla. Prova il metodo con il bersaglio inciso.", shown_error_mm(model))
            if self.method == "spot":
                return None, tr("Il puntino laser non è stato visto abbastanza: prova il metodo con bersaglio inciso")
            self._spot_failed = not vietato  # 0.21.2: nel messaggio del cartone si spiega che i lampi erano il primo metodo
        try:
            pairs = self._sequential_method()
        except PosizionePersa as exc:
            return None, self._perso(exc.mm, a_meta=True)
        tot = len(self.target_grid or grid)
        if len(pairs) < 9:
            return None, (tr("Trovati solo {0} cerchi su {1}: controlla che il cartone sia nella zona inquadrata e ben illuminato", len(pairs), tot))
        model = cc.fit_with_validation([p[0] for p in pairs], [p[1] for p in pairs], (bx, by), self.cam.size or size)
        perso = posizione_persa(model, getattr(self, "controllo", None))
        self.perso_mm = perso
        if perso is not None and perso > PERSO_STOP:
            return None, self._perso(perso)
        if self.visible is not None:
            # oltre l'ultimo cerchio la correzione vale ancora per poco
            vis = cc.limit_to_points(model, [p[0] for p in pairs], bx, by)
            if vis is not None:
                self.visible = vis
        self.used_method = "bersaglio inciso"
        txt = self._result_text(model, len(pairs), tot)
        if perso is not None and perso > PERSO_AVVISO:
            txt += tr("\nAttenzione: durante l'incisione la macchina si è spostata di {0:.1f} mm da sola (disco di "
                      "controllo). Se la precisione non basta, controlla le cinghie.", perso) + causa_motori(self.ctl)
        return model, txt

    def _perso(self, mm, a_meta=False):
        """La macchina ha perso la posizione di mm: si annota, si toglie la fiducia nello zero (la prossima volta si
        rifà l'homing) e si spiega. -> testo."""
        self._note(f"calibrazione della camera: disco di controllo spostato di {mm:.2f} mm"
                   + (", mi fermo qui" if a_meta else ""))
        self.perso_mm = mm
        self.last_photo = None  # i dischi sono fuori posto: metterli a mano darebbe una calibrazione sbagliata
        if getattr(self.ctl, "homed", False) and getattr(self.profile, "homing", False):
            self.ctl.homed = False
            try:
                self.ctl.homed_changed.emit(False, getattr(self.ctl, "negative_space", False))
            except (AttributeError, RuntimeError):
                pass
        return (tr("Durante l'incisione la macchina ha perso la posizione di circa {0:.1f} mm: il disco di "
                   "controllo, inciso vicino al primo, non è dove dovrebbe. La camera non c'entra: controlla "
                   "le cinghie (soprattutto quella dell'asse avanti-indietro), che le pulegge non slittino e "
                   "la corrente dei motori, poi rifai la calibrazione. Prova semplice: incidi un rettangolo "
                   "grande e guarda se l'ultimo lato si chiude sul primo punto.", mm)
                + (" " + tr("Mi sono fermato prima della fine perché la testa, continuando, sarebbe potuta arrivare "
                            "contro un finecorsa.") if a_meta else "") + causa_motori(self.ctl))

    def _result_text(self, model, found, total):
        txt = (f"Calibrazione riuscita ({self.used_method}): {found}/{total} punti, "
               f"precisione ±{model.rms_mm:.2f} mm (peggiore {model.max_mm:.2f} mm)")
        vis = getattr(self, "visible", None)
        if vis is not None:
            bx, by = self.profile.bed_x, self.profile.bed_y
            x, y, w, h = vis
            cover = min(1.0, (w * h) / (bx * by))
            if cover < 0.93:
                k = max(bx / max(w, 1), by / max(h, 1))
                txt += (tr("\nLa camera vede circa {0:.0f} × {1:.0f} mm (da X{2:.0f} Y{3:.0f}), il {4:.0f}% del piano: fuori da questa zona la foto non c'è. Per vederlo tutto, alzala di circa ×{5:.1f} (altezza attuale × ", w, h, x, y, cover * 100, k) + f"{k:.1f}" + tr(") oppure usa un obiettivo più grandangolare."))
        return txt

    # ---- A) puntino laser
    def _fire_spot(self, pct):
        s = self._s(pct)
        for line in (f"M3 S{s:.0f}", "G91 G1 X0.3 F30", "G1 Y0.3", "G1 X-0.3", "G1 Y-0.3", "G90 M5 S0"):
            self.ctl.send_line(line)

    def _dove_tocco(self):
        """Il punto del piano dove la scheda credeva di essere all'allarme, o None."""
        mp = (self.ctl.last_status or {}).get("MPos")
        try:
            return self.profile.to_bed(float(mp[0]), float(mp[1])) if mp else None
        except (TypeError, ValueError, IndexError):
            return None

    def _spiega_tocco(self):
        """1.0: un finecorsa toccato adesso è un bordo vero o una posizione persa? -> vedi giri.spiega_tocco."""
        if getattr(self, "_meta", None) is None:
            return "", ""
        # la posizione vale solo se la scheda l'ha detta dopo l'allarme: quella di prima può essere indietro di molti mm
        quando = (getattr(self.ctl, "_last_alarm", (0, 0.0)) or (0, 0.0))[1]
        fine = time.time() + 0.5
        while getattr(self.ctl, "status_time", 0.0) <= quando and time.time() < fine:
            time.sleep(0.05)
        dove = self._dove_tocco() if getattr(self.ctl, "status_time", 0.0) > quando else None
        meta, verso = self._meta
        return giri.spiega_tocco(self.profile, getattr(self, "_passata", None) or giri.Passata(), meta, verso, dove,
                                 bool(getattr(self, "_homed0", False)))

    def _impara_bordo(self, lato_vero=""):
        """0.23.19: dopo un finecorsa in un movimento automatico annota nel profilo il bordo toccato (una volta sola
        per procedura). Ritorna il lato o ""."""
        if getattr(self, "_bordo_fatto", False):
            return ""
        self._bordo_fatto = True
        if not getattr(self, "_homed0", False) or getattr(self, "_meta", None) is None:
            return ""
        from . import head_camera as hc

        _da, verso = self._meta
        dove = self._dove_tocco()
        if dove is None:
            return ""
        if lato_vero:  # 1.0: in diagonale, il lato che spiega il tocco (non quello verso cui ci si muoveva di più)
            verso = (verso[0], 0.0) if lato_vero[0] == "x" else (0.0, verso[1])
        lato = hc.impara_bordo(self.profile, dove, verso)
        if lato:
            try:
                self.profile.save()
            except OSError:
                pass
        return lato

    def _da_dove(self):
        """Il punto da cui parte il prossimo spostamento: la meta di quello prima o, al primo, dove la scheda dice di
        essere (dopo l'homing la testa è nell'angolo di casa: senza questo il primo spostamento non aveva un verso, e
        un finecorsa toccato lì veniva annotato sul lato sbagliato)."""
        da = getattr(self, "_meta", None)
        return da[0] if da else self._dove_tocco()

    def _goto_bed(self, x, y):
        prima = self._da_dove()
        self._meta = ((x, y), (x - prima[0], y - prima[1]) if prima else (0.0, 0.0))  # 0.23.19: dove e in che verso
        mx, my = self.profile.to_machine(x, y)
        self.ctl.goto_machine(mx, my, self._vel())

    # ---- 0.23.19: Autocalibrazione, prima fase — la camera guarda la testa che si muove, a laser spento
    esito_testa = None  # core.autocal_testa.Esito dell'ultimo giro

    def _testa_method(self):
        """Giro della testa su una griglia dentro la zona sicura; in ogni punto, a macchina ferma, una foto. Nessuna
        accensione del laser: solo spostamenti a vuoto ($J). Ritorna (CameraModel grossolano | None, testo)."""
        from . import head_camera as hc
        from .core import autocal_testa as AT

        self.incide = False  # un finecorsa toccato qui non riguarda dischi incisi
        self._safe_off()
        x0, y0, x1, y1 = hc.safe_box(self.profile, self.ctl)
        # dentro la zona sicura, ancora più lontano dai bordi: molte macchine hanno una corsa vera un po' più corta
        # del piano del profilo, e qui la testa va dappertutto (prova sul B1 del 19/12: finecorsa toccato vicino al
        # bordo con il solo margine della zona sicura)
        m = min(AT.MARGINE_BORDI, (x1 - x0) / 4.0, (y1 - y0) / 4.0)
        punti, n_col = AT.griglia((x0 + m, y0 + m, x1 - m, y1 - m))
        # Prima e dopo il giro la testa va nel punto di mezzo e si fotografa: se alla fine non è dove era all'inizio,
        # durante il giro la macchina ha perso la posizione (B1 del 20/12: 15 mm in X a ogni giro, senza allarmi) e
        # i punti non valgono
        k = AT.centrale(punti)
        n_passi = len(punti) + 3

        def scatta(x, y):
            self._goto_bed(x, y)
            self._wait_idle()
            return cc._avg(self.cam.frames(3, after=time.time() + 0.3))

        self._check()
        self.progress.emit(0, n_passi, tr("Guardo la testa: punto di partenza"))
        ancora0 = scatta(*punti[k])
        foto = []
        for i, (x, y) in enumerate(punti):
            self._check()
            self.progress.emit(i + 1, n_passi, tr("Guardo la testa: punto {0} di {1}", i + 1, len(punti)))
            foto.append(scatta(x, y))
        self._check()
        self.progress.emit(len(punti) + 1, n_passi, tr("Controllo che la testa sia tornata dov'era…"))
        ancora1 = scatta(*punti[k])
        self._check()
        self._goto_bed(*punti[0])  # la testa torna dove ha cominciato (vicino allo 0)
        self._wait_idle()
        self.progress.emit(len(punti) + 2, n_passi, tr("Calcolo la calibrazione…"))
        size = tuple(foto[0].shape[1::-1])
        es = AT.calibra(punti, foto, n_col, (float(self.profile.bed_x), float(self.profile.bed_y)), size)
        AT.controlla_ritorno(es, foto, n_col, k, ancora0, ancora1)
        self.esito_testa = es
        self.used_method = "testa"
        self._salva_giro(punti, foto, {"ancora_prima.jpg": ancora0, "ancora_dopo.jpg": ancora1}, n_col, es, k)
        if es.cambia is not None:  # solo numeri, nel registro della comunicazione (per i rapporti)
            self._note(f"autocalibrazione, giro della testa: cambia il {es.cambia * 100:.1f} % della foto, testa vista "
                       f"in {es.viste} punti su {es.totale}"
                       + ("" if es.persa_mm is None else f", ritorno a {es.persa_mm:.1f} mm")
                       + ("" if es.ok else " — non riuscita"))
        if not es.ok:
            return None, tr(es.motivo, *es.valori)
        return es.modello, ""

    # ---- 0.23.19: calibrazione approssimata con i clic della persona sulla testa (core.autocal_clic)
    esito_clic = None
    risposta = None  # dall'interfaccia: (u, v) px nella foto, NON_SI_VEDE, oppure None con cancel()
    NON_SI_VEDE = "non si vede"

    def _chiedi_clic(self, **richiesta):
        """Mostra una foto e aspetta il clic (dall'interfaccia: self.risposta, poi continue_() o cancel())."""
        self.risposta = None
        self._ok_user = False
        self._go.clear()
        self.clic_needed.emit(dict(richiesta))
        self._go.wait()
        if self._cancel.is_set() or not self._ok_user:
            raise CalibrationCancelled()
        return self.risposta

    def _clic_method(self):
        """La testa va al centro e ai quattro angoli della zona sicura, a laser spento ($J); a testa ferma una foto e il
        clic della persona sulla testa. Ritorna (CameraModel approssimato | None, testo)."""
        from . import head_camera as hc
        from .core import autocal_clic as AK
        from .core import autocal_testa as AT

        self.incide = False
        self._safe_off()
        x0, y0, x1, y1 = hc.safe_box(self.profile, self.ctl)
        m = min(AT.MARGINE_BORDI, (x1 - x0) / 4.0, (y1 - y0) / 4.0)
        box = (x0 + m, y0 + m, x1 - m, y1 - m)
        bed = (float(self.profile.bed_x), float(self.profile.bed_y))
        punti = AK.punti_da_visitare(box)
        centro = punti[0]
        n = len(punti)
        foto, clic = [None] * n, [None] * n
        for i in range(n):
            for tentativo in range(4):
                self._check()
                self.progress.emit(i + 1, n + 1, tr("Punto {0} di {1}: clicca sulla testa nella foto", i + 1, n))
                self._goto_bed(*punti[i])
                self._wait_idle()
                f = cc._avg(self.cam.frames(3, after=time.time() + 0.3))
                r = self._chiedi_clic(indice=i, totale=n, foto=f, punto=punti[i], tentativo=tentativo, rifai=False,
                                      clic=None)
                if r != self.NON_SI_VEDE:
                    foto[i], clic[i] = f, (float(r[0]), float(r[1]))
                    break
                if i == 0 or tentativo == 3:
                    break  # il centro non si sposta; dopo tre tentativi il punto si salta
                p = AK.rientra(punti[i], centro, 0.1, bed)
                punti[i] = (min(max(p[0], box[0]), box[2]), min(max(p[1], box[1]), box[3]))
        self._check()
        self._goto_bed(box[0], box[1])  # la testa torna vicino allo zero
        self._wait_idle()
        size = next((tuple(f.shape[1::-1]) for f in foto if f is not None), tuple(self.cam.size or (1920, 1080)))
        es = AK.calibra(punti, clic, bed, size)
        for _giro in range(2):  # clic che non tornano fra loro: si rifanno sulle stesse foto, la testa non si muove
            if es.ok or not es.rifare:
                break
            for i in range(n):
                if foto[i] is None:
                    continue
                self.progress.emit(i + 1, n + 1, tr("Rifai i clic: punto {0} di {1}", i + 1, n))
                r = self._chiedi_clic(indice=i, totale=n, foto=foto[i], punto=punti[i], tentativo=0, rifai=True,
                                      clic=clic[i])
                if r != self.NON_SI_VEDE:
                    clic[i] = (float(r[0]), float(r[1]))
                else:
                    clic[i] = None
            es = AK.calibra(punti, clic, bed, size)
        self.esito_clic = es
        self.used_method = AK.METODO
        self._salva_clic(punti, foto, clic, es)
        self._note(f"autocalibrazione con i clic: testa indicata in {es.n} punti su {n}"
                   + ("" if es.scarti_px is None else f", scarto massimo {max(es.scarti_px):.1f} px")
                   + ("" if es.ok else " — non riuscita"))
        if not es.ok:
            return None, tr(es.motivo, *es.valori)
        return es.modello, ""

    def _salva_clic(self, punti, foto, clic, es):
        """Foto e clic dell'ultima calibrazione con i clic, solo su questo PC (cartella «autocal_clic_ultimo»)."""
        try:
            import json

            cart = os.path.join(config_dir(), "autocal_clic_ultimo")
            os.makedirs(cart, exist_ok=True)
            nomi = []
            for i, f in enumerate(foto):
                nome = None
                if f is not None:
                    nome = f"foto_{i}.jpg"
                    cv2.imwrite(os.path.join(cart, nome), np.clip(np.asarray(f), 0, 255).astype(np.uint8),
                                [cv2.IMWRITE_JPEG_QUALITY, 95])
                nomi.append(nome)
            dati = {"quando": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "piano": [float(self.profile.bed_x), float(self.profile.bed_y)],
                    "punti": [[round(float(x), 2), round(float(y), 2)] for x, y in punti],
                    "clic": [None if c is None else [round(float(c[0]), 1), round(float(c[1]), 1)] for c in clic],
                    "foto": nomi, "riuscito": bool(es.ok),
                    "scarti_px": None if es.scarti_px is None else [round(float(v), 1) for v in es.scarti_px]}
            with open(os.path.join(cart, "clic.json"), "w", encoding="utf-8") as fh:
                json.dump(dati, fh, ensure_ascii=False, indent=1)
        except Exception:  # noqa: BLE001
            pass

    def _salva_giro(self, punti, foto, altre, n_col, es, k=None):
        """Le foto dell'ultimo giro della testa e i suoi numeri, solo su questo PC (cartella «autocal_testa_ultimo»
        accanto alle impostazioni): servono a capire un giro non riuscito. Un errore qui non ferma niente."""
        try:
            import json

            cart = os.path.join(config_dir(), "autocal_testa_ultimo")
            os.makedirs(cart, exist_ok=True)
            nomi = []
            da_salvare = [(f"foto_{i:02d}.jpg", f) for i, f in enumerate(foto)]
            da_salvare += [(n, f) for n, f in (altre or {}).items() if f is not None]
            for nome, f in da_salvare:
                cv2.imwrite(os.path.join(cart, nome), np.clip(np.asarray(f), 0, 255).astype(np.uint8),
                            [cv2.IMWRITE_JPEG_QUALITY, 95])
                nomi.append(nome)
            dati = {
                "quando": time.strftime("%Y-%m-%d %H:%M:%S"),
                "piano": [float(self.profile.bed_x), float(self.profile.bed_y)],
                "colonne": int(n_col),
                "punti": [[round(float(x), 2), round(float(y), 2)] for x, y in punti],
                "foto": nomi,
                "riuscito": bool(es.ok),
                "viste": int(es.viste),
                "totale": int(es.totale),
                "cambia": None if es.cambia is None else round(float(es.cambia), 4),
                "punto_di_controllo": None if k is None else int(k),
                "ritorno_mm": None if es.persa_mm is None else round(float(es.persa_mm), 1),
                "teste": [None if t is None else [round(float(t[0]), 1), round(float(t[1]), 1)] for t in es.teste],
                "gradi": round(float(es.gradi), 1),
                "specchiata": bool(es.specchiata),
            }
            with open(os.path.join(cart, "giro.json"), "w", encoding="utf-8") as fh:
                json.dump(dati, fh, ensure_ascii=False, indent=1)
        except Exception:  # noqa: BLE001
            pass

    def _sicuro(self, x, y):
        """Il punto più vicino a (x, y) dentro la zona sicura delle calibrazioni (head_camera.safe_box: margine dai
        bordi, corsa che la scheda accetta, area di targa del modello). Per i parcheggi: lì la posizione esatta non
        entra in nessuna misura."""
        from . import head_camera as hc

        return hc.clamp_safe(self.profile, float(x), float(y), self.ctl)

    def _spot_at(self, x, y, pct):
        self._goto_bed(x, y)
        self._wait_idle()
        off = self.cam.frames(3, after=time.time() + 0.15)
        self._fire_spot(pct)
        if not self._wait_state(("Run",), timeout=4):
            self._wait_idle()
            return None
        on = self.cam.frames(3, after=time.time() + 0.3)
        self._wait_idle()
        if len(off) < 2 or len(on) < 2:
            raise RuntimeError(tr("la camera non sta inviando immagini"))
        pt, _peak = cc.detect_spot(off, on)
        return pt

    def _spot_method(self, grid):
        total = len(grid)
        found = []
        pct = 1.0
        self.progress.emit(0, total, tr("Cerco il puntino laser all'1%…"))
        first = self._spot_at(*grid[0], pct)
        if first is None:
            pct = 3.0
            self.progress.emit(0, total, tr("Non lo vedo: riprovo al 3%…"))
            first = self._spot_at(*grid[0], pct)
        if first is None:
            self.progress.emit(0, total, tr("Il puntino non è visibile: passo al bersaglio inciso"))
            self._note("calibrazione della camera: puntino non visto, passo al bersaglio inciso")
            return None
        found.append((grid[0], first))
        self.detected.emit([p[1] for p in found])
        misses = 0
        for i, (x, y) in enumerate(grid[1:], start=1):
            self._check()
            self.progress.emit(i, total, tr("Punto {0} di {1}  ·  X{2:.0f} Y{3:.0f}", i + 1, total, x, y))
            pt = self._spot_at(x, y, pct)
            if pt is None:
                misses += 1
                if misses > total * 0.3:
                    self.progress.emit(i, total, tr("Troppi punti non visti: passo al bersaglio inciso"))
                    self._note(f"calibrazione della camera: puntino visto {len(found)} volte su {i + 1}, passo al "
                               "bersaglio inciso")
                    return None
                continue
            found.append(((x, y), pt))
            self.detected.emit([p[1] for p in found])
        self.progress.emit(total, total, "Calcolo lente e prospettiva…")
        return found

    # ---- B) bersaglio inciso
    def _head_views(self, corners):
        """Scatti con la testa in punti diversi: mediana = piano senza testa; differenze = dove sta la testa."""
        shots = []
        for x, y in corners:
            self._check()
            self._goto_bed(x, y)
            self._wait_idle()
            shots.append(cc._avg(self.cam.frames(3, after=time.time() + 0.15)))
        stack = np.stack(shots)
        background = np.median(stack, axis=0)
        heads = []
        for s in shots:
            d = cv2.cvtColor(np.abs(s - background).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
            d = cv2.GaussianBlur(d, (0, 0), 3)
            peak = float(d.max())
            mask = (d >= peak * 0.5).astype(np.uint8)
            n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
            k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) if n > 1 else None
            heads.append(tuple(cents[k]) if k else None)
        return background, heads

    # ---- B) bersaglio inciso, un disco alla volta
    def _park(self):
        """Posizione di parcheggio: quella in cui testa e trave coprono meno l'inquadratura.
        Si sceglie fra angoli e metà dei lati confrontando le foto con la mediana."""
        bx, by = self.profile.bed_x, self.profile.bed_y
        m = 15.0  # non troppo vicino ai bordi: alcune schede hanno una corsa reale un po' più corta del piano
        cands = [(m, m), (bx - m, m), (bx / 2, m), (m, by - m), (bx - m, by - m), (bx / 2, by - m),
                 (m, by / 2), (bx - m, by / 2)]
        cands = [self._sicuro(x, y) for x, y in cands]  # 0.23.18: mai fuori dalla zona sicura (di solito non cambia)
        shots = []
        for i, (x, y) in enumerate(cands):
            self._check()
            self.progress.emit(i, len(cands), tr("Cerco dove parcheggiare la testa fuori dall'inquadratura…"))
            self._goto_bed(x, y)
            self._wait_idle()
            shots.append(cc._avg(self.cam.frames(3, after=time.time() + 0.2)))
        bg = np.median(np.stack(shots), axis=0)
        cover = [float((cv2.cvtColor(np.clip(np.abs(sh - bg), 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY) > 25).mean())
                 for sh in shots]
        k = int(np.argmin(cover))
        # 0.23.11: i parcheggi dal più libero al meno libero, per la foto finale senza testa (vedi _foto_senza_testa)
        self._parks = [cands[i] for i in np.argsort(cover)]
        return cands[k], cover[k]

    def _foto_senza_testa(self, park, n=3):
        """0.23.11 (Jens, Ortur R2: nella foto finale la testa parcheggiata copriva l'ultimo disco inciso): la foto
        finale è la mediana di tre foto con la testa in tre parcheggi diversi, quelli che coprono meno; in ogni punto
        del piano almeno due foto su tre la vedono senza testa. Con meno di tre parcheggi noti: la foto al parcheggio."""
        parks = [pk for pk in (getattr(self, "_parks", None) or []) if pk is not None][:n]
        if len(parks) < 3:
            self._goto_bed(*park)
            self._wait_idle()
            return cc._avg(self.cam.frames(3, after=time.time() + 0.25))
        shots = []
        for pk in parks:
            self._check()
            self._goto_bed(*pk)
            self._wait_idle()
            shots.append(cc._avg(self.cam.frames(3, after=time.time() + 0.25)))
        self._goto_bed(*park)
        self._wait_idle()
        return np.median(np.stack(shots), axis=0)

    def _burn_disc(self, x, y):
        wx, wy = self.ctl.wco
        mx, my = self.profile.to_machine(x, y)
        ux, uy = mx - wx, my - wy
        prima, meta_prima = self._da_dove(), getattr(self, "_meta", None)
        self._meta = ((x, y), (x - prima[0], y - prima[1]) if prima else (0.0, 0.0))
        job = ["G90 G21", "M4 S0"] + disc_lines(ux, uy, self._s(self.target_pct), self.target_feed, self._vel())
        job += ["M5 S0"]
        done = threading.Event()
        result = {}
        vietato = []

        def on_done(ok, msg):
            result.update(ok=ok, msg=msg)
            done.set()

        def on_no(rif):
            vietato.append(rif)

        rifiuti = getattr(self.ctl, "zone_refused", None)
        self.ctl.job_finished.connect(on_done)
        if rifiuti is not None:
            rifiuti.connect(on_no)
        try:
            self._manda(job)
            while not done.wait(0.1):
                self._check()
        finally:
            for segnale, fn in ((self.ctl.job_finished, on_done), (rifiuti, on_no)):
                try:
                    if segnale is not None:
                        segnale.disconnect(fn)
                except (RuntimeError, TypeError):
                    pass
        if not result.get("ok") and vietato:
            self._meta = meta_prima  # la testa non è partita
            raise DiscoVietato(result.get("msg", ""))
        if not result.get("ok"):
            # 0.23.18 (riesame della F, problema 6): se il disco si è fermato per un finecorsa toccato adesso, la
            # spiegazione giusta è quella dell'area (la dà _check), non «lavoro interrotto dall'allarme 1»
            self._check()
            raise RuntimeError(result.get("msg", "incisione interrotta"))
        self._wait_idle()
        self._segna_passata(giri.RAGGIO_DISCO)

    def _disco_di_controllo(self, x, y, prev, park, testo):
        """Incide un disco in più vicino al primo e lo cerca nella foto. -> ((u, v) o None, foto nuova)."""
        self._check()
        self.progress.emit(len(self.target_grid), len(self.target_grid), testo)
        try:
            self._burn_disc(x, y)
        except DiscoVietato:
            return None, prev
        self._goto_bed(*park)
        self._wait_idle()
        cur = cc._avg(self.cam.frames(3, after=time.time() + 0.25))
        blobs = cc.find_dark_blobs([prev], [cur], min_area=6)
        if blobs:
            blobs.sort(key=lambda b: -b[2])
            if len(blobs) == 1 or blobs[1][2] <= 0.5 * blobs[0][2]:
                return (blobs[0][0], blobs[0][1]), cur
        return None, cur

    def _controllo_presto(self, fatti, grid, n, pairs, prev, park):
        """1.0 (evoluzione2, E18 PRO, 30/12: 36 dischi incisi, poi contro il finecorsa): lo stesso controllo della fine
        già dopo 2, 6 e 18 dischi. I dischi in più stanno vicino al primo disco visto (di solito il primo inciso; non
        lui se la testa parcheggiata lo copre), lontani da tutti almeno 8 mm; se non ci stanno, o se mancano i dischi
        per misurare, si salta e lo si scrive nel registro. Ferma con PosizionePersa. -> foto nuova."""
        limite = PERSO_PRESTO.get(fatti)
        if limite is None:
            return prev
        g, mm, perche = self.guess, None, ""
        testo = tr("Controllo che la testa sia ancora al suo posto…")
        if fatti <= n:
            dx = 16.0 if fatti < n else 24.0
            due = coppia_vista(g, fatti, n)
            if due is None:
                perche = "due dischi vicini della prima fila non si vedono"
            elif abs(grid[due[1]][0] - grid[due[0]][0]) < dx + 8.0:
                perche = "dischi troppo vicini fra loro"
            else:
                a, b = due
                passo = grid[b][0] - grid[a][0]
                c = (grid[a][0] + math.copysign(dx, passo), grid[a][1])
                uv, prev = self._disco_di_controllo(*c, prev, park, testo)
                if uv is None:
                    perche = "il disco di controllo non si vede"
                elif b + 1 < min(fatti, n) and b + 1 in g:
                    mm = perso_in_curva(grid[a], g[a], g[b], g[b + 1], passo, c, uv)
                else:
                    mm = perso_in_riga(grid[a], g[a], grid[b], g[b], c, uv)
        else:
            k = min((i for i in g if i < fatti), default=None)
            if k is None or len(pairs) < 9:
                perche = "troppo pochi dischi visti"
            elif abs(grid[n][1] - grid[0][1]) < 18.0:
                perche = "dischi troppo vicini fra loro"
            else:
                c = (grid[k][0], grid[k][1] + math.copysign(8.0, grid[n][1] - grid[0][1]))
                uv, prev = self._disco_di_controllo(*c, prev, park, testo)
                # i due vicini del disco k: stessa fila (prima o dopo di lui) e stessa colonna (fila dopo)
                lato = next((j for j in (k + 1, k - 1) if j in g and 0 <= j < fatti and j // n == k // n), None)
                su = sopra(k, n)
                if uv is None:
                    perche = "il disco di controllo non si vede"
                elif lato is not None and su in g and su < fatti:
                    mm = perso_vicino(grid[k], g[k], grid[lato], g[lato], grid[su], g[su], c, uv)
                else:
                    m = _Prospettiva(pairs)
                    mm = None if m.H is None else posizione_persa(m, (grid[k], g[k], c, uv))
        if mm is None:
            self._note(f"calibrazione della camera: controllo dopo {fatti} dischi saltato"
                       + (f" ({perche})" if perche else ""))
        else:
            self._note(f"calibrazione della camera: controllo dopo {fatti} dischi, scarto {mm:.1f} mm")
            if mm > limite:
                raise PosizionePersa(mm)
        return prev

    def _sequential_method(self, n=6):
        """Incide un disco alla volta su una griglia n×n di tutto il piano e dopo ognuno fotografa con la testa
        parcheggiata sempre nello stesso punto: la sola differenza fra due foto è il disco nuovo, quindi ogni
        disco si riconosce senza ambiguità. Funziona anche se la camera vede solo una parte del piano o se
        trave e testa coprono l'inquadratura."""
        bx, by = self.profile.bed_x, self.profile.bed_y
        ask = tr("Metti sul piano un cartone o un compensato chiaro, ben piatto e a fuoco, il più grande possibile, e sotto qualcosa che si può segnare.\nFreeLaserCut inciderà fino a {0} dischi (Ø 4 mm, {1:g}%) uno alla volta e dopo ognuno farà una foto con la testa parcheggiata: i dischi fuori dall'inquadratura vengono semplicemente ignorati.\n\nOcchiali protettivi indossati e aspirazione accesa?", n * n, self.target_pct)
        if self._spot_failed:  # 0.21.2 (rapporto 44A1): i lampi senza cartone erano il primo tentativo, non un errore
            ask = tr("La camera non ha visto bene il puntino: i lampi appena fatti erano il primo metodo, senza "
                     "cartone. Ora passo al secondo metodo, il bersaglio inciso.") + "\n\n" + ask
        self._ask(ask)
        park, cover = self._park()
        self.park = park
        # 1.0: tutti i dischi nella zona sicura; dove sono stati incisi si ricorda, per metterli a mano anche dopo
        q = giri.riquadro_dischi(self.profile, self.ctl, cc.SEQ_MARGIN)
        grid = [g[:2] for g in cc.seq_grid_in(q, n)]  # stesso ordine di prima (serpentina dallo zero)
        v = self._vel()
        self._note(f"calibrazione della camera: spostamenti a {v:.0f} mm/min, dischi da X{q[0]:.0f} Y{q[1]:.0f} a "
                   f"X{q[2]:.0f} Y{q[3]:.0f}, $1={(getattr(self.ctl, 'board_settings', None) or {}).get(1, '?')}, "
                   f"motori tenuti alimentati: {'sì' if self.keep_motors else 'no'}")
        self.target_grid = grid
        self.guess = {}
        self._goto_bed(*park)
        self._wait_idle()
        prev = cc._avg(self.cam.frames(3, after=time.time() + 0.25))
        H_img, W_img = prev.shape[:2]
        pairs = []
        vietati, ricordato = 0, False
        for i, (x, y) in enumerate(grid):
            self._check()
            if i:
                prev = self._controllo_presto(i, grid, n, pairs, prev, park)
            self.progress.emit(i, len(grid), tr("Disco {0} di {1}  ·  X{2:.0f} Y{3:.0f}  ·  visti finora {4}", i + 1, len(grid), x, y, len(pairs)))
            try:
                self._burn_disc(x, y)
            except DiscoVietato:
                # il disco cadrebbe in una zona vietata alla testa (un morsetto, un perno): prima la calibrazione si
                # fermava lì, con i dischi già incisi buttati. Si salta: ne bastano nove
                vietati += 1
                continue
            if not ricordato:
                # il riquadro si ricorda solo quando il primo disco è inciso davvero: fino a lì sul piano può esserci
                # ancora il cartone di prima, e i suoi dischi vanno cercati dov'erano
                ricordato = True
                self.profile.dischi_incisi = [round(float(v), 3) for v in q]
                try:
                    self.profile.save()
                except (OSError, AttributeError):
                    pass
            self._goto_bed(*park)
            self._wait_idle()
            cur = cc._avg(self.cam.frames(3, after=time.time() + 0.25))
            blobs = cc.find_dark_blobs([prev], [cur], min_area=6)
            prev = cur
            if not blobs:
                continue
            blobs.sort(key=lambda b: -b[2])
            u, v, strength = blobs[0]
            # un solo disco nuovo: la macchia più forte deve staccarsi bene dalle altre (luce che cambia, polvere)
            if len(blobs) > 1 and blobs[1][2] > 0.5 * strength:
                continue
            if not (3 < u < W_img - 3 and 3 < v < H_img - 3):
                continue
            self.guess[i] = (u, v)
            pairs.append(((x, y), (u, v)))
            self.detected.emit([p[1] for p in pairs])
        # 0.23.11 (Jens, Ortur R2, calibrazione ferma a «±3,94 mm»: le file di dischi storte a serpentina dicevano che
        # la macchina perdeva passi a ogni disco): un disco di controllo inciso a 8 mm dal primo, alla fine. Se nella
        # foto non sta a 8 mm dal primo, la macchina ha perso la posizione durante l'incisione: lo si dice chiaro invece
        # di dare la colpa a «un disco sbagliato» (vedi _calibrate)
        if vietati:
            self._note(f"calibrazione della camera: {vietati} dischi saltati perché in una zona vietata alla testa")
        # 1.0: vicino al primo disco VISTO (il primo inciso può restare sotto la testa parcheggiata: prima, in quel caso,
        # il controllo non si faceva e nessuno lo sapeva), e solo se il disco in più non tocca il vicino
        self.controllo = None
        k = min(self.guess, default=None)
        c = None if k is None else posto_finale(grid, n, k)
        if c is None:
            self._note("calibrazione della camera: disco di controllo finale saltato ("
                       + ("nessun disco visto" if k is None else "dischi troppo vicini fra loro") + ")")
        else:
            uv, prev = self._disco_di_controllo(*c, prev, park, tr("Disco di controllo vicino al primo…"))
            if uv is not None:
                self.controllo = (grid[k], self.guess[k], c, uv)
        if len(pairs) >= 6:  # scarto le associazioni sbagliate (riflessi, polvere): devono stare su una prospettiva
            bp = np.float32([p[0] for p in pairs])
            ip = np.float32([p[1] for p in pairs])
            _H, inl = cv2.findHomography(bp, ip, cv2.RANSAC, 0.025 * math.hypot(W_img, H_img))
            if inl is not None:
                pairs = [p for p, k in zip(pairs, inl.ravel()) if k]
                keep = {p[0] for p in pairs}
                self.guess = {i: uv for i, uv in self.guess.items() if grid[i] in keep}
        # foto finale senza testa (0.23.11): serve per correggere i punti a mano
        self.last_photo = self._foto_senza_testa(park)
        self.visible = (0.0, 0.0, bx, by)  # attiva il calcolo della zona vista in _calibrate
        self.progress.emit(len(grid), len(grid), "Calcolo lente e prospettiva…")
        return pairs

    def _scan_view(self, n=5):
        """La testa visita una griglia n×n: dove la camera la vede si stima l'inquadratura
        (omografia grezza) e si scopre quale parte del piano è davvero visibile."""
        bx, by = self.profile.bed_x, self.profile.bed_y
        m = 15.0
        xs = np.linspace(m, bx - m, n)
        ys = np.linspace(m, by - m, n)
        pts = []
        for j, y in enumerate(ys):
            pts += [(float(x), float(y)) for x in (xs if j % 2 == 0 else xs[::-1])]
        shots = []
        for i, (x, y) in enumerate(pts):
            self._check()
            self.progress.emit(i, len(pts) + 4, tr("Guardo dove la camera vede la testa: {0} di {1}", i + 1, len(pts)))
            self._goto_bed(x, y)
            self._wait_idle()
            shots.append(cc._avg(self.cam.frames(3, after=time.time() + 0.15)))
        stack = np.stack(shots)
        bg = np.median(stack, axis=0)
        H_img, W_img = bg.shape[:2]
        heads = []
        for s in shots:
            d = cv2.cvtColor(np.clip(np.abs(s - bg), 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
            d = cv2.GaussianBlur(d, (0, 0), 3)
            peak = float(d.max())
            if peak < 18:  # niente di diverso: la testa è fuori inquadratura
                heads.append(None)
                continue
            mask = (d >= peak * 0.5).astype(np.uint8)
            k, labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
            if k <= 1:
                heads.append(None)
                continue
            j = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            x0, y0, w0, h0, area = stats[j]
            edge = x0 <= 2 or y0 <= 2 or x0 + w0 >= W_img - 3 or y0 + h0 >= H_img - 3
            heads.append(None if edge or area < 0.0004 * W_img * H_img else tuple(cents[j]))
        return pts, shots, bg, heads

    def _visible_grid(self, H, frame_size, n):
        """Griglia di bersagli dentro la parte di piano che la camera vede (stima dall'omografia grezza)."""
        bx, by = self.profile.bed_x, self.profile.bed_y
        W_img, H_img = frame_size
        ins = 0.06
        img_poly = np.float32([[W_img * ins, H_img * ins], [W_img * (1 - ins), H_img * ins],
                               [W_img * (1 - ins), H_img * (1 - ins)], [W_img * ins, H_img * (1 - ins)]])
        bed_poly = cv2.perspectiveTransform(img_poly.reshape(-1, 1, 2), np.linalg.inv(H)).reshape(-1, 2)
        m = 12.0
        x0, x1 = max(m, bed_poly[:, 0].min()), min(bx - m, bed_poly[:, 0].max())
        y0, y1 = max(m, bed_poly[:, 1].min()), min(by - m, bed_poly[:, 1].max())
        poly = bed_poly.astype(np.float32).reshape(-1, 1, 2)
        for nn in (n, n + 1, n + 2):
            xs = np.linspace(x0, x1, nn)
            ys = np.linspace(y0, y1, nn)
            grid = []
            for j, y in enumerate(ys):
                for x in (xs if j % 2 == 0 else xs[::-1]):
                    if cv2.pointPolygonTest(poly, (float(x), float(y)), True) >= 3.0:
                        grid.append((float(x), float(y)))
            if len(grid) >= 16:
                break
        vis_w, vis_h = max(0.0, x1 - x0 + 2 * m), max(0.0, y1 - y0 + 2 * m)
        return grid, (x0 - m, y0 - m, vis_w, vis_h)

    def _target_method(self, grid):
        n = self.grid_n
        self._ask(tr("Metti sul piano un foglio di cartone o compensato chiaro, ben piatto e a fuoco, nella zona "
                  "inquadrata dalla camera, e sotto qualcosa che si può segnare.\nPrima la testa farà un giro del "
                  "piano a laser spento per capire cosa vede la camera, poi inciderà piccoli dischi (Ø 4 mm) al "
                  "{0:g}% di potenza e a {1:g} mm/min solo dove la camera arriva.\n\nOcchiali protettivi indossati e "
                  "aspirazione accesa?", self.target_pct, self.target_feed))
        pts, shots, bg, heads = self._scan_view(5)
        seen = [(p, h) for p, h in zip(pts, heads) if h is not None]
        if len(seen) < 4:
            raise RuntimeError(tr("la camera vede la testa solo in {0} punti su {1}: alzala o orientala verso il centro del piano e riprova", len(seen), len(pts)))
        Hc, inl = cv2.findHomography(np.float32([p for p, _ in seen]), np.float32([h for _, h in seen]), cv2.RANSAC,
                                     0.05 * math.hypot(*bg.shape[1::-1]))
        if Hc is None:
            raise RuntimeError(tr("non riesco a capire l'inquadratura: la camera vede il piano?"))
        size = (bg.shape[1], bg.shape[0])
        grid, vis = self._visible_grid(Hc, size, n)
        self.visible = vis
        if len(grid) < 9:
            raise RuntimeError(tr("la parte di piano vista dalla camera è troppo piccola: alzala o allarga l'inquadratura"))
        total = len(grid) + 3
        # piano "senza testa": mediana degli scatti agli angoli e al centro del giro
        idx = sorted({0, 4, len(pts) - 1, len(pts) - 5, len(pts) // 2})
        before = np.median(np.stack([shots[i] for i in idx]), axis=0)
        bed_corners = [pts[i] for i in idx]
        coarse = Hc
        self.progress.emit(len(pts), len(pts) + total, tr("Incido {0} cerchi nella zona vista dalla camera…", len(grid)))
        wx, wy = self.ctl.wco
        job = ["G90 G21", "M4 S0"]
        s = self._s(self.target_pct)
        for (x, y) in grid:
            mx, my = self.profile.to_machine(x, y)
            ux, uy = mx - wx, my - wy  # coordinate di lavoro del G-code
            # disco pieno Ø 4 mm: ben visibile anche su cartone scuro o con la camera lontana
            job += disc_lines(ux, uy, s, self.target_feed, self._vel())
        job += ["M5 S0"]
        done = threading.Event()
        result = {}

        def on_done(ok, msg):
            result["ok"] = ok
            result["msg"] = msg
            done.set()

        self.ctl.job_finished.connect(on_done)
        try:
            self._manda(job)
            while not done.wait(0.2):
                self._check()
        finally:
            try:
                self.ctl.job_finished.disconnect(on_done)
            except (RuntimeError, TypeError):
                pass
        if not result.get("ok"):
            raise RuntimeError(result.get("msg", "incisione interrotta"))
        self._wait_idle()
        self.progress.emit(len(grid) + 2, total, tr("Foto del bersaglio inciso…"))
        after, _ = self._head_views(bed_corners)
        expected = cv2.perspectiveTransform(np.float32(grid).reshape(-1, 1, 2), coarse).reshape(-1, 2)
        sp = float(np.median(np.linalg.norm(np.diff(expected, axis=0), axis=1)))
        blobs = cc.find_dark_blobs([before], [after])
        found_img = cc.match_grid(blobs, expected, grid, max(sp, 20))
        pairs = [(g, p) for g, p in zip(grid, found_img) if p is not None]
        self.target_grid = grid
        self.detected.emit([p[1] for p in pairs])
        self.progress.emit(total, total, "Calcolo lente e prospettiva…")
        return pairs
