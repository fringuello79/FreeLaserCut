# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.18 — Riuso del lavoro già preparato (Contorno → Avvio, Anteprima, Verifica, Salva G-code).

Preparare il lavoro (gcode.generate) può costare secondi. Contorno, Anteprima e Avvio lo preparavano ogni volta da
capo, anche quando niente era cambiato. Qui si tiene UN lavoro, insieme all'impronta di TUTTO quello da cui dipende;
alla richiesta dopo si ricalcola l'impronta: identica = si riusa, altrimenti si prepara da capo come sempre.

Regole (proposta-riuso-lavoro-preparato.md, approvata il 16/12/2026):
  1. Mai un lavoro vecchio. Non ci si affida ad avvisi di modifica («qualcuno mi dice quando cambia qualcosa»): si
     confrontano i dati. Qualunque dubbio nel calcolo dell'impronta (un tipo di dato che non si conosce, un errore)
     = niente riuso.
  2. I campi si prendono in automatico (tutti gli attributi degli oggetti): un campo aggiunto domani a una forma, a
     un livello, al profilo o alle opzioni entra nell'impronta senza che nessuno se ne ricordi.
  3. Il lavoro tenuto da parte non esce mai: a chi lo chiede va una copia, e una copia si prende quando lo si mette
     via. Chi poi modifica il suo lavoro (righe, avvisi, anteprima spostata) non sporca la memoria.
  4. {DATA}, {ORA}, {ANNO} nel disegno: il lavoro dipende dall'orologio, non si riusa mai.

Senza interfaccia: lo usa ui/main_window.build_job. Con FLC_PROVA_RIUSO=1 (le prove automatiche) ogni riuso prepara
anche il lavoro da zero e li confronta riga per riga: tutte le suite diventano una prova del riuso.
"""
import copy
import enum
import hashlib
import math
import os
import re
import struct
import sys
import time
import types

import numpy as np
from PySide6.QtCore import QByteArray, QDataStream, QIODevice, QLineF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from PySide6.QtGui import QColor, QPainterPath, QTransform

# Attributi che sono solo calcoli ricordati (si rifanno dagli altri campi): non entrano nell'impronta.
#   _cache      Shape: tracciato già trasformato (tf × local_path)
#   _fit_memo   testo su tracciato: ultimo adattamento alla curva, ricalcolato dai suoi stessi ingressi
#   fit_info    testo su tracciato: che cosa è successo nell'adattamento (lettere avvicinate, testo che non ci sta):
#               lo scrive local_path() a ogni calcolo, per la finestra del testo; non è un ingresso
#   _doc_image  ImageShape: l'immagine di doc.images messa lì da gcode.generate (i pixel entrano per conto loro)
# Un calcolo ricordato dimenticato qui non fa danni: l'impronta dopo la preparazione risulta diversa da quella di prima
# e il lavoro semplicemente non si tiene (tests/test_v2318_riuso.py, A17, controlla ogni tipo di forma).
SALTA = frozenset({"_cache", "_fit_memo", "fit_info", "_doc_image"})

# come core/variables.expand: graffe, spazi intorno, maiuscole o minuscole
OROLOGIO = re.compile(r"\{\s*(?:DATA|ANNO|ORA)\s*\}", re.IGNORECASE)

PROFONDITA_MAX = 60  # oltre: struttura che non ci si aspetta (o un giro): niente riuso

# Un oggetto entra nell'impronta attributo per attributo solo se la sua classe (e tutte quelle da cui deriva) è scritta
# in Python dentro il programma: lì tutto lo stato sta negli attributi. Un oggetto di Qt o di un'altra libreria può
# tenere lo stato dove non si vede: non si indovina, niente riuso. (Le prove usano classi finte scritte nei loro file.)
PACCHETTI_NOTI = ("freelasercut", "__main__")


_NOTE = {}


def _classe_nota(cls):
    esito = _NOTE.get(cls)
    if esito is None:
        esito = True
        if cls is not types.SimpleNamespace:
            for k in cls.__mro__:
                if k is object:
                    continue
                top = (k.__module__ or "").split(".")[0]
                if top not in PACCHETTI_NOTI and not top.startswith("test_"):
                    esito = False
                    break
        _NOTE[cls] = esito
    return esito


class NonRiusabile(Exception):
    """L'impronta non si può calcolare con certezza (o il lavoro dipende dall'orologio): si prepara da capo."""


# ======================================================================= impronta
class _Impronta:
    """Mette nell'hash un valore qualsiasi, con il suo tipo e la sua lunghezza (due valori diversi non danno mai gli
    stessi byte). Un tipo sconosciuto ferma tutto con NonRiusabile."""

    def __init__(self):
        self.h = hashlib.blake2b(digest_size=20)
        self.orologio = False  # trovato un segnaposto di data o ora
        self.testi = False  # trovata una forma di testo (conta anche l'elenco dei caratteri installati)
        self._via = []  # id degli oggetti aperti in questo momento (giri)

    def _n(self, tag, n):
        self.h.update(tag + _Q(n))

    def metti(self, v, guarda_orologio=False):
        h = self.h
        if v is None:
            h.update(b"N")
        elif v is True:
            h.update(b"T")
        elif v is False:
            h.update(b"F")
        elif type(v) is int:
            s = str(v).encode()
            self._n(b"i", len(s))
            h.update(s)
        elif type(v) is float:
            h.update(b"f" + _D(v))
        elif type(v) is str:
            if guarda_orologio and "{" in v and OROLOGIO.search(v):
                self.orologio = True
            b = v.encode("utf-8", "surrogatepass")
            self._n(b"s", len(b))
            h.update(b)
        elif isinstance(v, QTransform):
            h.update(b"M" + _D9(v.m11(), v.m12(), v.m13(), v.m21(), v.m22(), v.m23(), v.m31(), v.m32(), v.m33()))
        elif isinstance(v, (bytes, bytearray)):
            self._n(b"b", len(v))
            h.update(v)
        elif type(v) in (list, tuple):
            self._n(b"l" if type(v) is list else b"t", len(v))
            self._dentro(v, lambda: [self.metti(x, guarda_orologio) for x in v])
        elif type(v) is dict:
            self._n(b"d", len(v))

            def voci():
                for k, x in v.items():  # nell'ordine in cui stanno: un ordine diverso = impronta diversa (prudente)
                    self.metti(k, guarda_orologio)
                    self.metti(x, guarda_orologio)
            self._dentro(v, voci)
        elif type(v) in (set, frozenset):
            parti = []
            for x in v:
                sub = _Impronta()
                sub.metti(x, guarda_orologio)
                self.orologio |= sub.orologio
                self.testi |= sub.testi
                parti.append(sub.h.digest())
            self._n(b"S", len(parti))
            for p in sorted(parti):
                h.update(p)
        elif isinstance(v, np.ndarray):
            self._array(v, guarda_orologio)
        elif isinstance(v, np.generic):
            h.update(b"g")
            self.metti(v.item(), guarda_orologio)
        elif isinstance(v, QPainterPath):
            ba = QByteArray()
            st = QDataStream(ba, QIODevice.WriteOnly)
            st.setVersion(QDataStream.Qt_6_0)
            st << v
            self._n(b"P", ba.size())
            h.update(bytes(ba.data()))
        elif isinstance(v, (QPointF, QPoint)):
            h.update(b"p" + struct.pack("<2d", v.x(), v.y()))
        elif isinstance(v, (QRectF, QRect)):
            h.update(b"r" + struct.pack("<4d", v.x(), v.y(), v.width(), v.height()))
        elif isinstance(v, (QSizeF, QSize)):
            h.update(b"z" + struct.pack("<2d", v.width(), v.height()))
        elif isinstance(v, QLineF):
            h.update(b"L" + struct.pack("<4d", v.x1(), v.y1(), v.x2(), v.y2()))
        elif isinstance(v, QColor):
            h.update(b"C" + struct.pack("<4d", v.redF(), v.greenF(), v.blueF(), v.alphaF()))
        elif type(v) is complex or type(v) is range:
            self.metti(repr(v))
        elif isinstance(v, enum.Enum):
            h.update(b"E")
            self.metti(type(v).__module__ + "." + type(v).__qualname__ + "." + v.name)
        elif _e_immagine(v):
            self._immagine(v)
        else:
            self._oggetto(v, guarda_orologio)

    def _dentro(self, v, fai):
        if len(self._via) > PROFONDITA_MAX or id(v) in self._via:
            raise NonRiusabile("struttura che torna su se stessa o troppo profonda")
        self._via.append(id(v))
        try:
            fai()
        finally:
            self._via.pop()

    def _array(self, a, guarda_orologio):
        self.h.update(b"a")
        self.metti(a.dtype.str)
        self.metti(tuple(int(n) for n in a.shape))
        if a.dtype.hasobject:
            self._dentro(a, lambda: [self.metti(x, guarda_orologio) for x in a.ravel().tolist()])
        else:
            self.h.update(np.ascontiguousarray(a).data)

    def _immagine(self, im):
        """I pixel di una foto (PIL), letti per intero ogni volta: nessun ricordo che una modifica sul posto
        potrebbe rendere falso."""
        self.h.update(b"I")
        self.metti(str(im.mode))
        self.metti((int(im.size[0]), int(im.size[1])))
        if im.mode == "P":
            self.metti(bytes(im.getpalette() or b""))
            self.metti(repr(im.info.get("transparency")))
        b = im.tobytes()
        self._n(b"x", len(b))
        self.h.update(b)

    def _oggetto(self, v, guarda_orologio):
        cls = type(v)
        if isinstance(v, type) or callable(v) or not _classe_nota(cls):
            raise NonRiusabile(f"tipo non previsto: {cls.__module__}.{cls.__name__}")
        campi = getattr(v, "__dict__", None)
        if campi is None:
            nomi = []
            for k in cls.__mro__:
                s = k.__dict__.get("__slots__", ())
                nomi += [s] if isinstance(s, str) else list(s)
            if not nomi:
                raise NonRiusabile(f"tipo non previsto: {cls.__module__}.{cls.__name__}")
            campi = {n: getattr(v, n) for n in nomi if hasattr(v, n)}
        if "family" in campi and "text" in campi:
            self.testi = True
        h, salta, metti = self.h, SALTA, self.metti
        h.update(_testa_di(cls))
        via = self._via
        if len(via) > PROFONDITA_MAX or id(v) in via:
            raise NonRiusabile("struttura che torna su se stessa o troppo profonda")
        via.append(id(v))
        try:
            n = 0
            for k, x in campi.items():
                if k in salta:
                    continue
                n += 1
                h.update(_NOMI.get(k) or _nome(k))
                t = type(x)  # i casi più comuni senza un'altra chiamata (stessi byte di metti)
                if t is float:
                    h.update(b"f" + _D(x))
                elif x is None:
                    h.update(b"N")
                elif x is True:
                    h.update(b"T")
                elif x is False:
                    h.update(b"F")
                else:
                    metti(x, guarda_orologio)
            self._n(b"n", n)  # quanti attributi (in fondo: così si contano mentre si leggono)
        finally:
            via.pop()


_D = struct.Struct("<d").pack
_D9 = struct.Struct("<9d").pack
_Q = struct.Struct("<q").pack
_NOMI = {}  # nome di un attributo -> i suoi byte (come metti(nome)), calcolati una volta
_TESTE = {}  # classe -> byte d'inizio di un oggetto di quella classe


def _nome(k):
    b = str(k).encode("utf-8", "surrogatepass")
    out = _NOMI[k] = b"s" + struct.pack("<q", len(b)) + b
    return out


def _testa_di(cls):
    out = _TESTE.get(cls)
    if out is None:
        b = (cls.__module__ + "." + cls.__qualname__).encode("utf-8", "surrogatepass")
        out = _TESTE[cls] = b"O" + b"s" + struct.pack("<q", len(b)) + b
    return out


def _e_immagine(v):
    mod = sys.modules.get("PIL.Image")
    return mod is not None and isinstance(v, mod.Image)


def _caratteri():
    """Elenco dei caratteri installati: un carattere installato a programma aperto cambia la forma dei testi."""
    from PySide6.QtGui import QFontDatabase

    return tuple(QFontDatabase.families())


def opzioni_lette(opts):
    """Le opzioni come le legge gcode._generate. Tre campi contano solo in un modo di partenza:
      current_pos (dov'è la testa)        solo con «dalla posizione attuale»;
      work_origin (origine utente)        solo con «dall'origine utente»;
      g54_offset  (spostamento G54)       solo in coordinate assolute su una scheda senza G55.
    Negli altri modi il lavoro non li guarda (tests/test_v2318_riuso.py, A16, lo prova sulle righe): senza questo, in
    coordinate assolute ogni movimento della testa (anche il Contorno) farebbe preparare il lavoro da capo.
    Chi cambia gcode._generate in modo che li legga anche altrove deve cambiare qui."""
    o = copy.copy(opts)
    modo = getattr(o, "start_from", None)
    if modo != "current" and hasattr(o, "current_pos"):
        o.current_pos = (0.0, 0.0)
    if modo != "origin" and hasattr(o, "work_origin"):
        o.work_origin = (0.0, 0.0)
    if not (modo == "absolute" and getattr(o, "no_g55", False)) and hasattr(o, "g54_offset"):
        o.g54_offset = (0.0, 0.0)
    return o


def impronta(doc, profile, opts):
    """Impronta (20 byte) di tutto quello da cui dipende gcode.generate(doc, profile, opts), oppure solleva
    NonRiusabile. Non cambia niente di quello che legge, tranne creare i livelli che mancano (lo fa anche la
    preparazione, con doc.used_layers(): così l'impronta di prima e quella di dopo sono la stessa)."""
    from .. import __version__, i18n
    from . import burn_curve, variables

    try:
        doc.used_layers()
        im = _Impronta()
        im.metti(("flc-riuso", 1, str(__version__), str(i18n.language())))
        # --- disegno: ogni attributo del documento; dei piani di lavoro solo quello attivo (gli altri non entrano nel
        # lavoro: gcode._collect legge doc.shapes), delle foto solo quelle usate dalle forme del piano attivo
        campi = dict(vars(doc))
        piani = campi.pop("plates")
        immagini = campi.pop("images")
        im.metti((len(piani), int(doc.current)))
        im.metti(piani[doc.current], guarda_orologio=True)
        if getattr(opts, "anchor_all", False):
            # 0.23.19: con «Il punto vale per tutto il disegno» il riferimento comprende anche gli altri piani
            # (gcode.riferimento_tutto): spostare la dima su un altro piano cambia dove va il lavoro
            for i, p in enumerate(piani):
                if i != doc.current:
                    im.metti(p, guarda_orologio=True)
        im.metti(campi, guarda_orologio=True)
        usate = set()
        for s in doc.shapes:
            for leaf, _ in s.leaves():
                iid = getattr(leaf, "image_id", None)
                if iid is not None:
                    usate.add(iid)
        for iid in sorted(usate, key=repr):
            im.metti(iid)
            im.metti(immagini.get(iid))
        if im.orologio:
            raise NonRiusabile("il disegno usa la data o l'ora")
        # --- macchina e opzioni del lavoro
        im.metti(profile)
        im.metti(opzioni_lette(opts))
        # --- testo variabile: numero di serie, passo, righe del CSV
        im.metti(variables.STATE)
        # --- curve dei materiali imparati usate dai livelli (stanno in un file a parte)
        for idx, cs in doc.layers.items():
            nome = getattr(cs, "burn_curve", "")
            if nome:
                im.metti((idx, nome))
                im.metti(burn_curve.get(nome))
        if im.testi:
            im.metti(_caratteri())
        return im.h.digest()
    except NonRiusabile:
        raise
    except RecursionError as exc:
        raise NonRiusabile("struttura troppo profonda") from exc
    except Exception as exc:  # noqa: BLE001 — qualunque errore: niente riuso, si prepara da capo come sempre
        # nel motivo solo il tipo dell'errore: il testo potrebbe contenere nomi di file o scritte del disegno, e il
        # motivo finisce nel rapporto per l'assistenza
        raise NonRiusabile(f"errore {type(exc).__name__}") from exc


# ======================================================================= copie
def copia_lavoro(job, righe=list):
    """Copia indipendente di un lavoro (righe, avvisi, statistiche, anteprima): chi tocca l'una non tocca l'altra.
    Le righe sono testo (non si modifica sul posto): basta un elenco nuovo (righe=tuple: non modificabile)."""
    memo = {}
    v = getattr(job, "lines", None)
    if isinstance(v, (list, tuple)):
        nuove = righe(v)
        if nuove is v:  # tuple(tupla) è la stessa: va bene, non si può modificare
            nuove = v
        memo[id(v)] = nuove
    return copy.deepcopy(job, memo)


def _uguali(a, b, dove="", trovati=None, limite=6):
    """Confronto profondo di due valori (per la prova del riuso). -> elenco dei punti diversi."""
    trovati = [] if trovati is None else trovati
    if len(trovati) >= limite:
        return trovati
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.shape == b.shape
                and a.dtype == b.dtype and np.array_equal(a, b, equal_nan=a.dtype.kind in "fc")):
            trovati.append(dove or "array")
        return trovati
    if type(a) is not type(b):
        trovati.append(f"{dove}: {type(a).__name__} / {type(b).__name__}")
        return trovati
    if isinstance(a, float):
        if not (a == b or (math.isnan(a) and math.isnan(b))):
            trovati.append(f"{dove}: {a!r} / {b!r}")
    elif isinstance(a, (list, tuple)):
        if len(a) != len(b):
            trovati.append(f"{dove}: {len(a)} / {len(b)} voci")
        else:
            for i, (x, y) in enumerate(zip(a, b)):
                if x is y:
                    continue
                if isinstance(x, str) and isinstance(y, str):
                    if x != y:
                        trovati.append(f"{dove}[{i}]: {x[:80]!r} / {y[:80]!r}")
                else:
                    _uguali(x, y, f"{dove}[{i}]", trovati, limite)
                if len(trovati) >= limite:
                    break
    elif isinstance(a, dict):
        if list(a) != list(b):
            trovati.append(f"{dove}: chiavi diverse")
        else:
            for k in a:
                _uguali(a[k], b[k], f"{dove}.{k}", trovati, limite)
    elif isinstance(a, (str, bytes, int, bool, type(None), QRectF, QPointF, QTransform)):
        if a != b:
            trovati.append(f"{dove}: {str(a)[:80]!r} / {str(b)[:80]!r}")
    elif hasattr(a, "__dict__"):
        _uguali(vars(a), vars(b), dove, trovati, limite)
    elif a != b:
        trovati.append(f"{dove}: {a!r} / {b!r}")
    return trovati


SENZA_CONFRONTO = frozenset({"gen_ms"})  # il tempo impiegato a preparare cambia ogni volta


def differenze(a, b):
    """Dove due lavori (o due anteprime) non sono identici. Vuoto = identici in tutto (tranne il tempo di calcolo)."""
    if a is None or b is None:
        return [] if a is b else ["uno dei due manca"]
    da = {k: v for k, v in vars(a).items() if k not in SENZA_CONFRONTO}
    db = {k: v for k, v in vars(b).items() if k not in SENZA_CONFRONTO}
    return _uguali(da, db, type(a).__name__)


# ======================================================================= memoria
class Memoria:
    """Un solo lavoro preparato, con la sua impronta. Chi mette e chi prende ha sempre una copia sua."""

    def __init__(self):
        self.chiave = None
        self._lavoro = self._anteprima = None
        self._scarto = (0.0, 0.0)
        self.riusi = 0  # quante volte un lavoro è stato riusato (in questa sessione)
        self.preparati = 0  # quante volte è stato preparato davvero
        self.rinunce = 0  # impronta non calcolabile (o orologio): preparato da capo senza tenere niente
        self.ultimo_motivo = ""
        self.ms_impronta = 0.0  # quanto è costata l'ultima impronta
        self.sospeso = False  # l'impronta costa troppo per questo disegno: niente riuso finché il disegno non cambia

    def butta(self):
        self.chiave = None
        self._lavoro = self._anteprima = None

    def disegno_cambiato(self):
        """Il disegno è cambiato: si libera la memoria (la garanzia resta l'impronta) e si riprova a misurare."""
        self.butta()
        self.sospeso = False

    def calcola(self, doc, profile, opts):
        """Impronta di adesso, o None se non si può riusare (motivo in ultimo_motivo)."""
        if self.sospeso:
            return None
        t0 = time.perf_counter()
        try:
            return impronta(doc, profile, opts)
        except NonRiusabile as exc:
            self.rinunce += 1
            self.ultimo_motivo = str(exc)
            return None
        finally:
            self.ms_impronta = (time.perf_counter() - t0) * 1000.0

    def prendi(self, chiave):
        """(lavoro, anteprima, scarto dell'anteprima) in copia se l'impronta è quella del lavoro tenuto; None se no."""
        if chiave is None or self.chiave is None or chiave != self.chiave or self._lavoro is None:
            return None
        try:
            job = copia_lavoro(self._lavoro)
            pv = job.preview if self._anteprima is self._lavoro.preview else copy.deepcopy(self._anteprima)
        except MemoryError:
            self.butta()
            return None
        self.riusi += 1
        return job, pv, tuple(self._scarto)

    def tieni(self, chiave, job, pv, scarto, ms_preparazione=None):
        """Mette via una copia del lavoro appena preparato. Se l'impronta è costata troppo rispetto alla
        preparazione, per questo disegno non conviene: si sospende."""
        self.preparati += 1
        if chiave is None:
            self.butta()
            return False
        if ms_preparazione is not None and self.ms_impronta > max(60.0, 0.5 * float(ms_preparazione)):
            self.sospeso = True
            self.ultimo_motivo = "impronta più lenta della preparazione"
            self.butta()
            return False
        try:
            mio = copia_lavoro(job, tuple)  # righe non modificabili
            self._anteprima = mio.preview if pv is job.preview else copy.deepcopy(pv)
            self._lavoro, self._scarto, self.chiave = mio, (float(scarto[0]), float(scarto[1])), chiave
        except MemoryError:
            self.butta()
            return False
        return True


def in_prova():
    """Le prove automatiche accendono il confronto: ogni riuso si controlla contro un lavoro preparato da zero."""
    return os.environ.get("FLC_PROVA_RIUSO") == "1"


CONFRONTI = [0]  # quanti riusi sono stati confrontati con un lavoro preparato da zero (solo nelle prove)


def conta_confronto():
    CONFRONTI[0] += 1
    reg = os.environ.get("FLC_RIUSO_REGISTRO")  # le prove: una riga per confronto, per sapere quanto si è provato
    if reg:
        try:
            with open(reg, "a", encoding="utf-8") as fh:
                fh.write(os.path.basename(sys.argv[0]) + "\n")
        except OSError:
            pass


DIVERSI = []  # (dove, differenze) trovate dal confronto delle prove: una voce qui = la suite deve fallire


class RiusoDiverso(AssertionError):
    pass


def segnala_diverso(dove, diff):
    DIVERSI.append((dove, list(diff)))
    msg = f"RIUSO DIVERSO in {dove}: " + "; ".join(str(d) for d in diff[:6])
    print(msg, file=sys.stderr, flush=True)
    print(msg, flush=True)
    raise RiusoDiverso(msg)
