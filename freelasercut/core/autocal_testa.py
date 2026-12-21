# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Autocalibrazione, prima fase: calibrazione grossolana della telecamera dall'alto guardando la testa che si muove,
a laser spento. Solo i conti: niente finestre, niente macchina (i movimenti li fa camera.AutoCam, metodo «testa»).

Dato: la testa va in punti noti del piano (mm, coordinate del piano); in ogni punto, a macchina ferma, una foto.
Si ricava dove sta la testa in ogni foto e, dalle coppie (punto del piano ↔ pixel), una prospettiva: un CameraModel
come quello delle altre calibrazioni, senza lente, segnato «grossolano».

Come si trova la testa: i punti sono a righe (stessa Y, X che cambia). Dentro una riga si muove solo la testa lungo
il braccio, che resta fermo: lo sfondo della riga è la mediana delle foto della riga, la testa è ciò che differisce.
Per questo ogni riga deve avere almeno tre punti, distanti più della larghezza della testa.

Perché è grossolana (e che cosa la corregge): la camera vede il CORPO della testa, non il punto del laser. Il corpo
sta più in alto del piano, quindi appare spostato verso l'esterno rispetto al punto sotto la camera (una scala
attorno a quel punto: H / (H − h), con H altezza della camera e h della testa), e il suo centro non è sopra il laser
(uno spostamento fisso). Sono errori regolari: li toglie il primo lavoro (autocal_lavori.misura con «grossolana»),
che cerca insieme spostamento e scala.

Invarianti: nessuna funzione qui solleva eccezioni per foto strane (ritorna un Esito con il motivo); il modello nasce
solo se la testa è stata vista in abbastanza punti, non allineati, e i punti tornano fra loro.
"""
import math

import cv2
import numpy as np

from .. import camera_calib as CC

MIN_PUNTI = 8  # coppie buone per fidarsi della prospettiva (ne bastano 4, ma una testa trovata male capita)
PICCO_MIN = 18.0  # livelli: differenza minima dallo sfondo della riga perché sia la testa
SOGLIA_REL = 0.5  # la testa è dove la differenza supera questa parte del picco
SOGLIA_TESTA = 30.0  # livelli: sopra questa differenza dallo sfondo della riga è testa (o un suo cavo) di sicuro
LATO_TESTA = 640  # px: la testa si cerca nelle foto rimpicciolite a questa larghezza
SOTTILE = 0.03  # della larghezza della foto: le parti più sottili di così (cavi) non fanno parte del corpo della testa
AREA_REL_MIN = 0.25  # una macchia più piccola di questa parte della macchia tipica del giro non è la testa
BORDO_MIN = 0.8  # una testa che tocca il bordo della foto si usa se il cerchio più grande che ci sta dentro è almeno
#                  così rispetto alle teste intere (cioè se ne manca poco)
AREA_MIN = 0.0004  # della foto: più piccola di così non è la testa
AREA_MAX = 0.25  # della foto: più grande di così è cambiato altro (luce, qualcuno davanti)
RANSAC_PX = 0.03  # della diagonale della foto: quanto un punto può stare lontano dalla prospettiva comune (la testa vista
#                   da sopra non è un punto del piano: qualche centimetro di scarto è normale)
RMS_MAX_MM = 25.0  # oltre, i punti non tornano fra loro: niente modello
# 0.23.19 (B1, 21/12): la testa vista dall'alto non è mai lo stesso punto da una foto all'altra (i cavi, lo sfondo che
# cambia sotto), e su punti così una prospettiva libera inventa inclinazioni che non esistono (piano proiettato fuori
# dalla foto). Il modello parte quindi da una similitudine (rotazione, scala, spostamento, specchio): ciò che una
# telecamera che guarda dall'alto dà di sicuro. La prospettiva si aggiunge solo quanto è verosimile e confermata.
PROSP_LATI_MAX = 1.30  # rapporto massimo verosimile fra due lati opposti del piano nella foto (B1 vero: 1,19)
PROSP_LATI_SFUMA = 0.15  # oltre PROSP_LATI_MAX la prospettiva conta sempre meno; a +0,15 non conta più
PROSP_GUADAGNO_0 = 0.10  # la prospettiva comincia a contare se abbassa lo scarto mediano dei punti di più del 10 %…
PROSP_GUADAGNO_1 = 0.40  # …e conta per intero se lo abbassa del 40 % o più
MAD_K = 2.5  # un punto è buono se sta entro MAD_K scarti tipici (mediana × 1,4826) dal modello comune
BUONI_MIN_PX = 0.02  # della diagonale: tolleranza minima per i punti buoni (teste trovate tutte bene)
RMS_SIMILE_MAX_MM = 45.0  # con la similitudine i punti buoni possono stare più larghi: il resto lo fa il primo lavoro
RMS_AVVISO_MM = 20.0  # oltre, si dice che la testa si distingue male (calibrazione più approssimata del solito)
MARGINE_BORDI = 40.0  # mm in più dentro la zona sicura: la testa non va mai vicino ai bordi del piano
PERSA_MM = 8.0  # se a fine giro la testa non ritorna dov'era all'inizio entro questa distanza, la macchina ha perso
#                 la posizione durante il giro (B1 del 20/12: 15 mm in X a ogni giro, lavoro dopo inciso fuori posto e
#                 testa contro il finecorsa): niente calibrazione. Due giri uguali danno la testa entro 6 mm
PERSA_GROSSA_MM = 30.0  # senza parti rigide ritrovate ci si fida della sagoma solo oltre questa distanza (i cavi, da
#                         soli, la spostano anche di 2 cm: B1 del 20/12, tre falsi allarmi di fila)
RIGIDO_LATO = 960  # px: larghezza a cui si confrontano le due foto del punto di controllo
RIGIDO_PEZZO = 24  # px: lato dei pezzetti della testa che si ricercano nell'altra foto
RIGIDO_CERCA = 0.06  # parte della larghezza entro cui si cerca ogni pezzetto
RIGIDO_MIN = 12  # pezzetti ritrovati che servono per fidarsi
CORPO_SIMILE = 0.6  # somiglianza minima del corpo intero ritrovato nell'altra foto (teste lisce)
RIGIDO_UGUALI = 0.3  # parte dei pezzetti ritrovati che deve dare lo stesso spostamento (entro 3 px)
SCALA_MAX = 0.30  # la scala in più che il primo lavoro cerca (testa alta fino a un quarto circa della camera)
CAMBIA_TUTTO = 0.05  # parte della foto che cambia dentro una riga (misura di quota_cambia) oltre la quale, SE la testa
# non dà una calibrazione, si dice che la camera non è fissa. Prima (0,06 su una misura più sensibile) il controllo veniva
# per primo e bloccava tutto: prova sul B1 del 19/12, camera fissa vicina, presa per una camera sulla testa. Ora una
# camera in cui la testa si ritrova bene e i punti tornano è fissa, comunque cambi il resto della foto
LATO_CONFRONTO = 480  # px: tutto_cambia() guarda le foto rimpicciolite (meno rumore, meno effetto della messa a fuoco)


class Esito:
    """ok=False: nessun modello, motivo dice perché (frase per la persona, da tradurre)."""

    def __init__(self):
        self.ok = False
        self.motivo = ""
        self.valori = ()  # numeri da mettere nel motivo ({0}, {1}…)
        self.modello = None  # CameraModel | None
        self.teste = []  # [(u, v) | None] per ogni punto
        self.viste = 0  # in quanti punti la testa è stata trovata e usata
        self.totale = 0
        self.rms_mm = None  # quanto i punti tornano fra loro (non è l'errore sul piano: quello è più grande)
        self.specchiata = False
        self.gradi = 0.0  # com'è girata la camera: direzione di X+ del piano nella foto
        self.zona = None  # (x, y, w, h) mm: parte del piano dove la testa è stata vista
        self.nadir = None  # (x, y) mm: punto del piano sotto la camera (stima)
        self.avvisi = []  # [(testo, *valori)]
        self.cambia = None  # parte della foto che cambia dentro le righe (0–1): per il registro
        self.persa_mm = None  # a fine giro, quanto la testa è lontana da dove era all'inizio nello stesso punto
        self.prospettiva = 0.0  # quanto pesa la prospettiva nel modello (0 = sola similitudine, 1 = piena)

    def extra(self):
        """Quello che si scrive nel file della calibrazione accanto al modello."""
        return {"method": "testa", "grossolana": {"nadir": [round(float(v), 1) for v in (self.nadir or (0.0, 0.0))],
                                                    "scala_max": SCALA_MAX, "viste": int(self.viste)}}


def griglia(box, n_col=5, n_righe=5):
    """Punti da visitare dentro box = (x0, y0, x1, y1) mm, a righe (Y costante), a serpentina.
    -> (punti [(x, y)], n_col). Meno colonne se il piano è stretto (minimo 3)."""
    x0, y0, x1, y1 = (float(v) for v in box)
    n_col = max(3, min(int(n_col), int((x1 - x0) // 40) + 1))
    n_righe = max(2, min(int(n_righe), int((y1 - y0) // 40) + 1))
    xs = np.linspace(x0, x1, n_col)
    ys = np.linspace(y0, y1, n_righe)
    pts = []
    for j, y in enumerate(ys):
        pts += [(float(x), float(y)) for x in (xs if j % 2 == 0 else xs[::-1])]
    return pts, n_col


def _grigio(f):
    f = np.asarray(f)
    g = cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
    return g.astype(np.float32)


def _pareggia(riga):
    """Stessa luminosità per tutte le foto di una riga: la camera regola da sola l'esposizione quando la testa scura
    entra o esce da una zona chiara. Ogni foto si moltiplica perché la sua mediana sia quella della riga (la testa è
    una parte piccola della foto e non sposta la mediana)."""
    med = [float(np.median(g[::4, ::4])) for g in riga]
    ref = float(np.median(med))
    if ref <= 1.0:
        return riga
    return [g * (ref / m) if m > 1.0 and 0.5 <= ref / m <= 2.0 else g for g, m in zip(riga, med)]


def _retta(g, sfondo):
    """g portata alla luminosità di sfondo con una retta (guadagno e scostamento) stimata sui punti che mostrano la
    stessa cosa: la camera cambia l'esposizione da sola e non in modo proporzionale (prova sul B1 del 20/12: con il solo
    rapporto delle mediane restava una differenza su tutta la scena). Tre giri: ogni volta senza i punti che cambiano."""
    p, m = g[::3, ::3].ravel(), sfondo[::3, ::3].ravel()
    ok = (p > 8.0) & (p < 245.0) & (m < 245.0)
    a, b = 1.0, 0.0
    for _ in range(3):
        if int(ok.sum()) < 50:
            return g
        a, b = np.polyfit(p[ok], m[ok], 1)
        if not (0.4 <= a <= 2.5):
            return g
        r = np.abs(a * p + b - m)
        ok = (p > 8.0) & (p < 245.0) & (m < 245.0) & (r < max(6.0, 2.5 * float(np.median(r[ok]))))
    return a * g + b


def _corpo(d, lato):
    """La macchia più grande di ciò che differisce dallo sfondo, senza le parti sottili (cavi, bordi). Ritorna
    (maschera, (x, y, w, h, area)) oppure None."""
    picco = float(d.max())
    if picco < PICCO_MIN:
        return None  # niente di diverso: la testa è fuori dall'inquadratura
    m = (d >= min(SOGLIA_TESTA, max(PICCO_MIN, SOGLIA_REL * picco))).astype(np.uint8)
    # i buchi dentro la macchia (una ventola che somiglia allo sfondo) si riempiono: cambiano da una foto all'altra
    bordi, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    m = np.zeros_like(m)
    cv2.drawContours(m, bordi, -1, 1, -1)
    k = max(3, int(round(SOTTILE * lato)) | 1)
    while k >= 3:
        aperta = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        if aperta.any():
            m = aperta
            break
        k = (k // 2) | 1 if k > 3 else 0  # testa più piccola dei cavi che si volevano togliere: si toglie di meno
    n, lab, st, _cen = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        return None
    j = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    return lab == j, tuple(int(v) for v in st[j]), (float(_cen[j][0]), float(_cen[j][1]))


def teste(foto, n_col):
    """Dove sta la testa in ogni foto: [(u, v) | None]. foto: nell'ordine di griglia(), n_col per riga.

    La testa è il corpo compatto che si sposta dentro la riga (lo sfondo è la mediana della riga: barra e piano non si
    vedono più). I cavi che le stanno attaccati cambiano forma da un punto all'altro: si tolgono come parti sottili, e
    il punto è il baricentro del corpo che resta, con i buchi riempiti. Così lo stesso giro rifatto dà gli stessi
    punti (B1 del 20/12, due giri di fila: calibrazioni diverse fra loro di 21 mm in media prima, di 5 mm così)."""
    trovate = []
    for r in range(0, len(foto), n_col):
        grigi = [_grigio(f) for f in foto[r:r + n_col]]
        if len(grigi) < 3:
            trovate += [None] * len(grigi)
            continue
        h, w = grigi[0].shape
        fatt = max(1.0, w / float(LATO_TESTA))
        if fatt > 1.0:
            grigi = [cv2.resize(g, (LATO_TESTA, max(1, round(h / fatt))), interpolation=cv2.INTER_AREA) for g in grigi]
        riga = [cv2.GaussianBlur(g, (0, 0), 1.0) for g in grigi]
        sfondo = np.median(np.stack(riga), axis=0)
        hp, wp = sfondo.shape
        for g in riga:
            c = _corpo(np.abs(_retta(g, sfondo) - sfondo), wp)
            if c is None:
                trovate.append(None)
                continue
            m, (x0, y0, w0, h0, area), centro = c
            if area < AREA_MIN * wp * hp or area > AREA_MAX * wp * hp:
                trovate.append(None)  # un riflesso, oppure è cambiata mezza immagine
                continue
            # distanza dal bordo della macchia; il bordo della foto conta come bordo (cornice di zeri)
            dt = cv2.distanceTransform(cv2.copyMakeBorder(m.astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT), cv2.DIST_L2,
                                       5)[1:-1, 1:-1]
            raggio = float(dt.max())
            tocca = x0 <= 1 or y0 <= 1 or x0 + w0 >= wp - 1 or y0 + h0 >= hp - 1
            trovate.append({"p": (centro[0] * fatt, centro[1] * fatt), "area": float(area), "raggio": raggio,
                            "tocca": bool(tocca)})
    # confronto fra le foto: una macchia molto più piccola delle altre è un pezzo di barra o un cavo; una testa che
    # tocca il bordo della foto si usa solo se ne manca poco
    buone = [t for t in trovate if t is not None]
    if not buone:
        return [None] * len(trovate)
    area_med = float(np.median([t["area"] for t in buone]))
    intere = [t["raggio"] for t in buone if not t["tocca"] and t["area"] >= AREA_REL_MIN * area_med]
    raggio_med = float(np.median(intere)) if intere else 0.0
    out = []
    for t in trovate:
        if t is None or t["area"] < AREA_REL_MIN * area_med:
            out.append(None)
        elif t["tocca"] and (raggio_med <= 0.0 or t["raggio"] < BORDO_MIN * raggio_med):
            out.append(None)  # a metà fuori dalla foto
        else:
            out.append(t["p"])
    return out


def centrale(punti):
    """Indice del punto della griglia più vicino al suo centro: lì la testa si guarda prima e dopo il giro."""
    P = np.asarray(punti, float)
    c = (P.min(axis=0) + P.max(axis=0)) / 2.0
    return int(np.argmin(np.hypot(*(P - c).T)))


def _corpo_intero(a8, b8, m, cerca):
    """Il corpo della testa ricercato tutto insieme nell'altra foto (per le teste lisce, senza particolari: lì i
    pezzetti non si ritrovano, ma la forma intera sì). (dx, dy) oppure None se la somiglianza è poca."""
    hp, wp = a8.shape
    ys, xs = np.nonzero(m)
    bordo = 6
    x0, x1 = max(0, int(xs.min()) - bordo), min(wp, int(xs.max()) + 1 + bordo)
    y0, y1 = max(0, int(ys.min()) - bordo), min(hp, int(ys.max()) + 1 + bordo)
    t = a8[y0:y1, x0:x1]
    if t.shape[0] < 8 or t.shape[1] < 8 or float(t.std()) < 5.0:
        return None
    ya, xa = max(0, y0 - cerca), max(0, x0 - cerca)
    z = b8[ya:min(hp, y1 + cerca), xa:min(wp, x1 + cerca)]
    if z.shape[0] <= t.shape[0] or z.shape[1] <= t.shape[1]:
        return None
    _a, v, _b, pos = cv2.minMaxLoc(cv2.matchTemplate(z, t, cv2.TM_CCOEFF_NORMED))
    if v < CORPO_SIMILE:
        return None
    return float(pos[0] + xa - x0), float(pos[1] + ya - y0)


def _rigido(foto, n_col, k, prima, dopo):
    """Di quanto si sono spostate le parti rigide della testa fra le due foto del punto di controllo: ((dx, dy),
    (u, v) della testa in «prima»), in pixel della foto intera. None se non si può dire.

    La sagoma della testa non basta: i cavi che le passano sopra si mettono in modo diverso a ogni arrivo e ne
    spostano il baricentro di centimetri. Qui si prendono tanti pezzetti del corpo della testa nella foto di prima e
    si ricercano uno a uno nella foto di dopo: quelli rigidi (viti, scritte, spigoli) si ritrovano tutti con lo stesso
    spostamento, i cavi no."""
    r0 = k - k % n_col
    riga = list(foto[r0:r0 + n_col])
    if len(riga) < 3:
        return None
    riga[k - r0] = prima
    grigi = [_grigio(f) for f in riga] + [_grigio(dopo)]
    h, w = grigi[0].shape
    fatt = max(1.0, w / float(RIGIDO_LATO))
    if fatt > 1.0:
        grigi = [cv2.resize(g, (RIGIDO_LATO, max(1, round(h / fatt))), interpolation=cv2.INTER_AREA) for g in grigi]
    grigi = [cv2.GaussianBlur(g, (0, 0), 1.0) for g in grigi]
    g1 = grigi.pop()
    sfondo = np.median(np.stack(grigi), axis=0)
    g0 = grigi[k - r0]
    hp, wp = g0.shape
    c = _corpo(np.abs(_retta(g0, sfondo) - sfondo), wp)
    if c is None:
        return None
    m, _st, centro = c
    a8, b8 = np.clip(g0, 0, 255).astype(np.uint8), np.clip(g1, 0, 255).astype(np.uint8)
    lato, cerca = RIGIDO_PEZZO, max(8, int(round(RIGIDO_CERCA * wp)))
    ys, xs = np.nonzero(m)
    trovati = []
    for y in range(int(ys.min()), int(ys.max()) - lato + 1, lato // 3):
        for x in range(int(xs.min()), int(xs.max()) - lato + 1, lato // 3):
            if not m[y + lato // 2, x + lato // 2]:
                continue
            t = a8[y:y + lato, x:x + lato]
            if float(t.std()) < 10.0:
                continue  # pezzetto liscio: si ritroverebbe dappertutto
            ya, xa = max(0, y - cerca), max(0, x - cerca)
            z = b8[ya:min(hp, y + lato + cerca), xa:min(wp, x + lato + cerca)]
            if z.shape[0] <= lato or z.shape[1] <= lato:
                continue
            _a, v, _b, pos = cv2.minMaxLoc(cv2.matchTemplate(z, t, cv2.TM_CCOEFF_NORMED))
            if v >= 0.8:
                trovati.append((pos[0] + xa - x, pos[1] + ya - y))
    intera = _corpo_intero(a8, b8, m, cerca)
    if len(trovati) < RIGIDO_MIN:
        return None if intera is None else ((intera[0] * fatt, intera[1] * fatt), (centro[0] * fatt, centro[1] * fatt))
    # il gruppo più numeroso di pezzetti con lo stesso spostamento (entro 3 px): quelli finiti sui cavi vanno ognuno
    # per conto suo e non fanno gruppo
    t = np.array(trovati, np.float64)
    dist = np.hypot(t[:, None, 0] - t[None, :, 0], t[:, None, 1] - t[None, :, 1]) <= 3.0
    quanti = dist.sum(axis=1)
    j = int(np.argmax(quanti))
    vicini = dist[j]
    if int(quanti[j]) < max(RIGIDO_MIN, RIGIDO_UGUALI * len(t)):
        return None if intera is None else ((intera[0] * fatt, intera[1] * fatt), (centro[0] * fatt, centro[1] * fatt))
    d = t[vicini].mean(axis=0)
    if intera is not None and math.hypot(d[0] - intera[0], d[1] - intera[1]) > 4.0:
        return None  # le due misure, fatte in modo diverso, non dicono la stessa cosa: non si decide
    return (float(d[0] * fatt), float(d[1] * fatt)), (float(centro[0] * fatt), float(centro[1] * fatt))


def persa(foto, n_col, k, prima, dopo, modello):
    """Di quanti mm la testa, rimandata nel punto k dopo il giro (foto «dopo»), sta lontana da dove era nello stesso
    punto prima del giro (foto «prima»). None se non si può dire (testa non vista, nessun modello).

    Si misura sulle parti rigide della testa (_rigido). Se non si ritrovano (testa liscia, spostamento più grande
    della zona di ricerca) resta la sagoma, ma creduta solo per le distanze grosse."""
    if prima is None or dopo is None or modello is None:
        return None

    def una(f):
        con = list(foto)
        con[k] = f
        return teste(con, n_col)[k]

    try:
        rig = _rigido(foto, n_col, k, prima, dopo)
        if rig is not None:
            (dx, dy), (u, v) = rig
            b = modello.img_to_bed(np.array([[u, v], [u + dx, v + dy]], np.float64))
            d = float(math.hypot(*(b[1] - b[0])))
            return d if math.isfinite(d) else None
        t0, t1 = una(prima), una(dopo)
        if t0 is None or t1 is None:
            return None
        b = modello.img_to_bed(np.array([t0, t1], np.float64))
        d = float(math.hypot(*(b[1] - b[0])))
        return d if math.isfinite(d) and d > PERSA_GROSSA_MM else None
    except Exception:  # noqa: BLE001
        return None


def controlla_ritorno(es, foto, n_col, k, prima, dopo):
    """Dopo calibra(): se la testa non è tornata dov'era, la posizione della macchina si è persa durante il giro e i
    punti non valgono. Toglie il modello e dice perché. Ritorna es."""
    es.persa_mm = persa(foto, n_col, k, prima, dopo, es.modello) if es.ok else None
    if es.persa_mm is not None and es.persa_mm > PERSA_MM:
        es.ok, es.modello = False, None
        es.motivo = ("durante il giro la macchina ha perso la posizione: tornata nello stesso punto, la testa è circa "
                     "{0} mm più in là. Qualcosa la trattiene (un cavo che si tende, un oggetto) oppure l'area della "
                     "macchina è più piccola di quella del profilo. Rifai l'homing prima di lavorare, poi riprova")
        es.valori = (int(round(es.persa_mm)),)
    return es


def _piccola(g):
    h, w = g.shape
    if w > LATO_CONFRONTO:
        g = cv2.resize(g, (LATO_CONFRONTO, max(1, round(h * LATO_CONFRONTO / w))), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(g, (0, 0), 1.0)


def quota_cambia(foto, n_col):
    """Parte della foto che cambia dentro le righe (mediana delle foto), da 0 a 1. Foto pareggiate nella luce; un
    pixel conta come cambiato solo se esce da quello che lo sfondo ha intorno (3×3): una camera che vibra di un
    pixel o la messa a fuoco che respira non fanno cambiare i bordi."""
    quote = []
    k = np.ones((3, 3), np.uint8)
    for r in range(0, len(foto), n_col):
        riga = _pareggia([_piccola(_grigio(f)) for f in foto[r:r + n_col]])
        if len(riga) < 3:
            continue
        sfondo = np.median(np.stack(riga), axis=0).astype(np.float32)
        alto, basso = cv2.dilate(sfondo, k), cv2.erode(sfondo, k)
        for g in riga:
            d = np.maximum(np.maximum(g - alto, basso - g), 0.0)
            quote.append(float((d > PICCO_MIN).mean()))
    return float(np.median(quote)) if quote else 0.0


def tutto_cambia(foto, n_col):
    """La camera è montata sulla testa (o il piano si muove al posto del braccio)? Vero se, dentro le righe, a
    cambiare è più di CAMBIA_TUTTO della foto. calibra() lo usa solo per spiegare un giro non riuscito."""
    return quota_cambia(foto, n_col) > CAMBIA_TUTTO


def nadir(modello):
    """Punto del piano che la camera vede al centro della foto: sta vicino al punto sotto la camera. Non serve di
    più: un errore qui diventa uno spostamento, che il primo lavoro cerca comunque."""
    w, h = modello.frame_size
    p = modello.img_to_bed([[w / 2.0, h / 2.0]])[0]
    return float(p[0]), float(p[1])


def _simile(B, I):
    """Similitudine ai minimi quadrati piano (mm) → foto (px), anche specchiata: la migliore delle due.
    -> (H 3 × 3, specchiata) oppure (None, False). Forma chiusa: i punti come numeri complessi."""
    B, I = np.asarray(B, np.float64), np.asarray(I, np.float64)
    if len(B) < 2:
        return None, False
    meglio = None
    for specchio in (False, True):
        z = (B[:, 0] * (-1.0 if specchio else 1.0)) + 1j * B[:, 1]
        w = I[:, 0] + 1j * I[:, 1]
        zm, wm = z.mean(), w.mean()
        den = float(np.sum(np.abs(z - zm) ** 2))
        if den < 1e-9:
            continue
        a = np.sum(np.conj(z - zm) * (w - wm)) / den
        b = wm - a * zm
        if abs(a) < 1e-9:
            continue
        sx = -1.0 if specchio else 1.0
        H = np.array([[a.real * sx, -a.imag, b.real], [a.imag * sx, a.real, b.imag], [0.0, 0.0, 1.0]])
        r = float(np.sum(np.abs(a * z + b - w) ** 2))
        if meglio is None or r < meglio[0]:
            meglio = (r, H, specchio)
    return (None, False) if meglio is None else (meglio[1], meglio[2])


def _scarti_px(H, B, I):
    return np.hypot(*(cv2.perspectiveTransform(np.asarray(B, np.float64).reshape(-1, 1, 2), H).reshape(-1, 2) - I).T)


def _simile_robusta(B, I, tol_min):
    """La similitudine su cui si trovano d'accordo più punti, senza sorteggi (due giri uguali = stesso risultato):
    ogni coppia di punti ne propone due (dritta e specchiata); vince quella con lo scarto mediano più piccolo, poi si
    rifà con tutti i punti buoni finché l'insieme non cambia. -> (H, buoni, specchiata) oppure (None, None, False)"""
    B, I = np.asarray(B, np.float64), np.asarray(I, np.float64)
    n = len(B)
    meglio = None
    for i in range(n):
        for j in range(i + 1, n):
            if np.hypot(*(B[i] - B[j])) < 1.0:
                continue
            for specchio in (False, True):
                z = (B[[i, j], 0] * (-1.0 if specchio else 1.0)) + 1j * B[[i, j], 1]
                w = I[[i, j], 0] + 1j * I[[i, j], 1]
                a = (w[1] - w[0]) / (z[1] - z[0])
                if abs(a) < 1e-9:
                    continue
                b = w[0] - a * z[0]
                sx = -1.0 if specchio else 1.0
                H = np.array([[a.real * sx, -a.imag, b.real], [a.imag * sx, a.real, b.imag], [0.0, 0.0, 1.0]])
                med = float(np.median(_scarti_px(H, B, I)))
                if meglio is None or med < meglio[0] - 1e-9:
                    meglio = (med, H)
    if meglio is None:
        return None, None, False
    H = meglio[1]
    buoni = None
    for _ in range(8):
        r = _scarti_px(H, B, I)
        tol = max(float(tol_min), MAD_K * 1.4826 * float(np.median(r)))
        nuovi = r <= tol
        if int(nuovi.sum()) < 3 or (buoni is not None and bool(np.all(nuovi == buoni))):
            break
        buoni = nuovi
        H2, _sp = _simile(B[buoni], I[buoni])
        if H2 is None:
            break
        H = H2
    if buoni is None:
        buoni = _scarti_px(H, B, I) <= max(float(tol_min), 1.0)
    return H, buoni, bool(np.linalg.det(H[:2, :2]) > 0)


def lati_opposti(H, bed):
    """Di quanto la prospettiva deforma il piano nella foto: i due rapporti fra lati opposti (1 = nessuna
    inclinazione). Infinito se un angolo del piano finisce dietro la camera."""
    bx, by = float(bed[0]), float(bed[1])
    ang = np.array([[0.0, 0.0], [bx, 0.0], [bx, by], [0.0, by]])
    w = (np.asarray(H, np.float64) @ np.c_[ang, np.ones(4)].T)[2]
    if np.any(w * w[0] <= 0):
        return float("inf"), float("inf")
    q = cv2.perspectiveTransform(ang.reshape(-1, 1, 2), np.asarray(H, np.float64)).reshape(-1, 2)
    lato = [float(np.hypot(*(q[(i + 1) % 4] - q[i]))) for i in range(4)]
    if min(lato) < 1e-6:
        return float("inf"), float("inf")
    return max(lato[0], lato[2]) / min(lato[0], lato[2]), max(lato[1], lato[3]) / min(lato[1], lato[3])


def calibra(punti, foto, n_col, bed, frame_size):
    """punti: [(x, y)] mm del piano (griglia()); foto: una per punto, BGR, testa ferma lì. -> Esito"""
    es = Esito()
    es.totale = len(punti)
    try:
        return _calibra(es, punti, foto, n_col, bed, frame_size)
    except Exception as exc:  # noqa: BLE001 — foto inattese: niente modello, mai un errore a chi guarda
        es.ok, es.modello = False, None
        es.motivo = "errore nella misura"
        es.avvisi.append((str(exc),))
        return es


def _calibra(es, punti, foto, n_col, bed, frame_size):
    if len(punti) != len(foto) or len(punti) < 2 * 3:
        es.motivo = "foto insufficienti"
        return es
    es.cambia = quota_cambia(foto, n_col)
    _dalla_testa(es, punti, foto, n_col, bed, frame_size)
    if not es.ok and es.cambia > CAMBIA_TUTTO:
        es.motivo = ("muovendo la testa cambia tutta la foto: questa telecamera sembra montata sulla testa, oppure è "
                     "il piano a muoversi. Serve una telecamera fissa che guarda il piano dall'alto")
        es.valori = ()
    return es


def _dalla_testa(es, punti, foto, n_col, bed, frame_size):
    es.teste = teste(foto, n_col)
    coppie = [(p, t) for p, t in zip(punti, es.teste) if t is not None]
    if not coppie:
        es.motivo = ("muovendo la testa nella foto non cambia niente: la telecamera scelta non guarda il piano (è "
                     "quella giusta?) oppure la testa non si distingue dallo sfondo")
        return es
    if len(coppie) < MIN_PUNTI:
        es.motivo = ("la testa si vede solo in {0} punti su {1}: la telecamera inquadra troppo poco piano, oppure la "
                     "testa non si distingue dallo sfondo (prova con più luce o con un foglio chiaro sul piano)")
        es.valori = (len(coppie), len(punti))
        return es
    B = np.array([c[0] for c in coppie], np.float64)
    I = np.array([c[1] for c in coppie], np.float64)
    if np.linalg.matrix_rank(B - B.mean(axis=0), tol=1.0) < 2:
        es.motivo = "la testa si vede solo lungo una riga: la telecamera inquadra troppo poco piano"
        return es
    w, h = frame_size
    diag = math.hypot(w, h)
    # 1) similitudine su cui concordano più punti (niente sorteggi)
    H, buoni, _specchio = _simile_robusta(B, I, BUONI_MIN_PX * diag)
    if H is None or int(buoni.sum()) < MIN_PUNTI:
        es.motivo = ("i punti in cui si vede la testa non tornano fra loro: la luce è cambiata o qualcosa si è mosso "
                     "davanti alla telecamera. Riprova senza passare davanti")
        return es
    # 2) prospettiva: pesata secondo quanto è verosimile e quanto i punti la confermano (da 0 = sola similitudine a
    #    1 = prospettiva piena), senza soglie a scatto: due giri uguali danno calibrazioni vicine. Sui giri veri del
    #    B1 (20–21/12, contro i lavori incisi) la prospettiva libera andava da 3 a 24 mm di errore medio secondo lo
    #    sfondo; la similitudine sempre 8.
    es.prospettiva = 0.0
    Hp, _ = cv2.findHomography(B[buoni].reshape(-1, 1, 2), I[buoni].reshape(-1, 1, 2), 0)
    if Hp is not None and abs(np.linalg.det(Hp)) > 1e-12:
        ms, mp = float(np.median(_scarti_px(H, B, I))), float(np.median(_scarti_px(Hp, B, I)))
        lati = max(lati_opposti(Hp, bed))
        conferma = (1.0 - mp / max(ms, 1e-6) - PROSP_GUADAGNO_0) / (PROSP_GUADAGNO_1 - PROSP_GUADAGNO_0)
        verosimile = (PROSP_LATI_MAX + PROSP_LATI_SFUMA - lati) / PROSP_LATI_SFUMA
        peso = float(np.clip(conferma, 0.0, 1.0) * np.clip(verosimile, 0.0, 1.0)) if np.isfinite(lati) else 0.0
        if peso > 0.0:
            bx, by = float(bed[0]), float(bed[1])
            ang = np.array([[0.0, 0.0], [bx, 0.0], [bx, by], [0.0, by]]).reshape(-1, 1, 2)
            qs = cv2.perspectiveTransform(ang, H).reshape(-1, 2)
            qp = cv2.perspectiveTransform(ang, Hp).reshape(-1, 2)
            H = cv2.getPerspectiveTransform(ang.reshape(-1, 2).astype(np.float32),
                                            ((1.0 - peso) * qs + peso * qp).astype(np.float32)).astype(np.float64)
            es.prospettiva = peso
    B, I = B[buoni], I[buoni]
    centro = (float(bed[0]) / 2.0, float(bed[1]) / 2.0)
    mod = CC.CameraModel(H, None, 0, centro, (50.0, 50.0), tuple(float(v) for v in bed), (int(w), int(h)))
    indietro = mod.img_to_bed(I)
    if not np.all(np.isfinite(indietro)):
        es.motivo = "i punti in cui si vede la testa non tornano fra loro"
        return es
    scarti = np.hypot(*(indietro - B).T)
    es.rms_mm = float(np.sqrt(np.mean(scarti ** 2)))
    if es.rms_mm > RMS_SIMILE_MAX_MM:
        es.motivo = "i punti in cui si vede la testa non tornano fra loro"
        return es
    if es.rms_mm > RMS_AVVISO_MM:
        es.avvisi.append(("la testa si distingue male dallo sfondo in alcune foto: questa calibrazione è più "
                          "approssimata del solito. La sistema il primo lavoro; se non ci riesce, riprova con un "
                          "fondo uniforme sul piano (un foglio o un pannello chiaro)",))
    # com'è messa la camera: verso di X+ nella foto, e se l'immagine è specchiata (X e Y scambiati di mano)
    c = np.array([centro])
    o, ex, ey = (mod.bed_to_img(c + d)[0] for d in ([0.0, 0.0], [10.0, 0.0], [0.0, 10.0]))
    vx, vy = ex - o, ey - o
    es.gradi = float(math.degrees(math.atan2(vx[1], vx[0])))
    # nella foto la Y cresce verso il basso: con una camera dritta sopra il piano X+ va a destra e Y+ in su,
    # cioè il prodotto vettoriale (in pixel) è negativo. Positivo = immagine specchiata (o camera sotto il piano)
    es.specchiata = bool(vx[0] * vy[1] - vx[1] * vy[0] > 0)
    x0, y0, x1, y1 = B[:, 0].min(), B[:, 1].min(), B[:, 0].max(), B[:, 1].max()
    es.zona = (float(x0), float(y0), float(x1 - x0), float(y1 - y0))
    mod.rms_mm, mod.max_mm, mod.n_points = es.rms_mm, float(scarti.max()), int(len(B))
    if len(B) < len(punti):  # fuori da dove la testa è stata vista la foto non c'è o non è affidabile
        # La foto sotto il piano NON si ritaglia a quella zona (mod.valid resta None): questa calibrazione è solo
        # prospettiva, fuori dai punti non impazzisce come una correzione a curve, e una foto tagliata a una striscia
        # sembra un guasto (prova sul B1 del 20/12: testa vista solo nella metà di dietro, si vedeva mezzo piano).
        # La zona resta in es.zona e nell'avviso
        es.avvisi.append(("la telecamera vede la testa in {0} punti su {1}: fuori da quella zona la foto non è "
                          "affidabile", int(len(B)), len(punti)))
    es.viste = int(len(B))
    es.nadir = nadir(mod)
    es.modello = mod
    es.ok = True
    return es


def scala_attorno(centro, k):
    """Matrice 3 × 3 (mm del piano → mm del piano) che toglie una scala (1 + k) attorno a `centro`: un punto visto a
    quota della testa torna dov'è sul piano."""
    cx, cy = float(centro[0]), float(centro[1])
    s = 1.0 / (1.0 + float(k))
    return np.array([[s, 0.0, cx * (1.0 - s)], [0.0, s, cy * (1.0 - s)], [0.0, 0.0, 1.0]], float)
