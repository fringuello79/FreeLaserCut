# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: reticolato della calibrazione (core/autocal_reticolo.py, CameraModel.campo).

Il dato: su una griglia di nodi del piano (uno ogni 25 mm) uno spostamento in mm e la sua precisione in mm. Il punto
b del piano si vede dove il resto della calibrazione mette b + campo(b); fra i nodi si passa in modo graduale.
Strade che lo cambiano: la misura di un lavoro (proposta), il caricamento da file.
Invarianti: andata e ritorno piano → foto → piano entro 0,001 mm; senza reticolato i file e i conti restano quelli di
prima; una zona già precisa non si sposta per una misura fatta altrove; nella sua zona la misura vale tutta; da una
zona piccola lontano arriva solo lo spostamento; una zona precisa spostata di molto = telecamera mossa, detto.
Caso vero da cui nasce (20/12/2026): lavoro di 10 × 4 cm in basso, correzione giusta lì (1 mm) ma applicata a tutto
il piano → in alto a destra la vista si spostava di 5–6 mm.
Uso: python tests/test_v2319_autocal_reticolo.py
"""
import json
import math
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.core import autocal_reticolo as AR  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED = (450.0, 440.0)
RNG = np.random.default_rng(5)


def base():
    """Calibrazione di partenza con prospettiva (camera inclinata), senza reticolato."""
    g = np.array([(x, y) for x in (20.0, 225.0, 430.0) for y in (20.0, 220.0, 420.0)])
    img = np.stack([200 + 3.2 * g[:, 0] + 0.15 * g[:, 1] + 0.0004 * g[:, 0] * g[:, 1],
                    950 - 2.1 * g[:, 1] + 0.1 * g[:, 0] - 0.0003 * g[:, 0] * g[:, 1]], axis=1)
    return CC.fit(g, img, BED, (1920, 1080), order=0)


def rot(gradi, cx, cy, dx=0.0, dy=0.0, scala=1.0):
    a = math.radians(gradi)
    c, s = scala * math.cos(a), scala * math.sin(a)
    return np.array([[c, -s, cx - c * cx + s * cy + dx], [s, c, cy - s * cx - c * cy + dy], [0, 0, 1.0]])


def griglia(x0, y0, w, h, passo=25.0):
    return np.array([(x, y) for x in np.arange(x0, x0 + w + 1e-6, passo) for y in np.arange(y0, y0 + h + 1e-6, passo)])


def vista(a, b, P):
    """Di quanto (mm) cambia il punto del piano mostrato sotto i punti P passando dalla calibrazione a alla b."""
    P = np.asarray(P, float)
    return np.hypot(*(b.img_to_bed(a.bed_to_img(P)) - P).T)


def atteso(m, W, P):
    """Scarto (mm) fra dove la proposta m mette i punti P e dove li mette la calibrazione di partenza vista in W·P."""
    return P


M0 = base()
TUTTI = RNG.uniform([5, 5], [445, 435], (500, 2))
ALTO_DX = griglia(300, 330, 125, 100)
BASSO = griglia(175, 55, 100, 25)

# ------------------------------------------------------------------ M: il modello con il reticolato
m = CC.CameraModel.from_dict(M0.to_dict())
N = AR.nodi(BED)
m.campo = {"passo": AR.PASSO, "d": RNG.normal(0, 1.5, N.shape), "q": np.full(N.shape[:2], 0.3)}
giro = np.abs(m.img_to_bed(m.bed_to_img(TUTTI)) - TUTTI).max()
check("M1 andata e ritorno piano → foto → piano con un reticolato di spostamenti fino a qualche mm: entro 0,001 mm",
      giro <= 1e-3, giro)
z = CC.CameraModel.from_dict(M0.to_dict())
z.campo = {"passo": AR.PASSO, "d": np.zeros(N.shape), "q": np.full(N.shape[:2], AR.NON_MISURATO)}
check("M2 reticolato tutto a zero: stessa foto di prima, punto per punto",
      np.abs(z.bed_to_img(TUTTI) - M0.bed_to_img(TUTTI)).max() <= 1e-9)
check("M3 senza reticolato il file della calibrazione non ha la voce nuova (i file di prima restano uguali)",
      "campo" not in M0.to_dict() and M0.campo is None)
f = os.path.join(tempfile.mkdtemp(prefix="flc_ret_"), "camera.json")
m.save(f, {"method": "dai lavori"})
m2, _extra = CC.CameraModel.load(f)
check("M4 salvata e ricaricata: stessa foto entro 0,01 px, stesse precisioni",
      m2.campo is not None and np.abs(m2.bed_to_img(TUTTI) - m.bed_to_img(TUTTI)).max() <= 0.01
      and np.abs(m2.campo["q"] - m.campo["q"]).max() <= 1e-3)
d = json.load(open(f, encoding="utf-8"))
d["campo"]["d"] = d["campo"]["d"][:3]
json.dump(d, open(f, "w", encoding="utf-8"))
m3, _extra = CC.CameraModel.load(f)
check("M5 guasto: reticolato rovinato nel file (righe mancanti): la calibrazione si carica lo stesso, senza",
      m3.campo is None and np.abs(m3.bed_to_img(TUTTI) - M0.bed_to_img(TUTTI)).max() <= 1e-6)
fuori = np.array([[-30.0, -20.0], [480.0, 470.0]])
check("M6 punti fuori dal piano: vale il nodo più vicino, nessun errore", np.isfinite(m.bed_to_img(fuori)).all())

# ------------------------------------------------------------------ N: prima misura (nessun reticolato ancora)
W_grande = rot(0.4, 225, 220, 1.5, -0.8)
zona_grande = griglia(140, 50, 300, 360)
p1, i1 = AR.proposta(M0, W_grande, zona_grande, 0.3, n_celle=22)
esatta = CC.CameraModel(M0.H @ W_grande, None, 0, M0.center, M0.scale, BED, M0.frame_size, k=M0.k)
check("N1 lavoro grande senza reticolato prima: la misura vale per tutto il piano, uguale al metodo di prima "
      "(entro 0,01 mm), niente freno", i1["reticolo"] == "nuovo" and not i1["freno"]
      and vista(esatta, p1, TUTTI).max() <= 0.01, (i1, vista(esatta, p1, TUTTI).max()))
q1 = p1.campo["q"]
dentro1 = AR._distanza(N, zona_grande) <= 0
check("N2 …e i nodi ricordano dove è stata fatta: precisi nella zona (0,3 mm), sempre meno allontanandosi",
      abs(float(q1[dentro1].max()) - 0.3) <= 1e-6 and float(q1[~dentro1].min()) > 0.3
      and float(q1[0, 0]) > 2 * 0.3, (q1[dentro1].max(), q1[0, 0]))
W_piccola = rot(1.2, 225, 73, -0.5, -0.8)  # caso del 20/12: zona 10 × 4 cm, una cella, rotazione mal determinata
p2, i2 = AR.proposta(M0, W_piccola, BASSO, 0.01, n_celle=1)
vecchio = CC.CameraModel(M0.H @ W_piccola, None, 0, M0.center, M0.scale, BED, M0.frame_size, k=M0.k)
check("N3 lavoro piccolo senza reticolato prima: lontano arriva solo lo spostamento (freno): in alto a destra la "
      "vista cambia di circa 1 mm, non di 5–8 come con il metodo di prima", i2["freno"]
      and vista(M0, p2, ALTO_DX).max() <= 1.3 and vista(M0, vecchio, ALTO_DX).max() >= 5.0,
      (vista(M0, p2, ALTO_DX).max(), vista(M0, vecchio, ALTO_DX).max()))
check("N4 …ma nella zona del lavoro vale tutta la misura, rotazione compresa (entro 0,05 mm)",
      vista(vecchio, p2, BASSO).max() <= 0.05, vista(vecchio, p2, BASSO).max())
check("N5 …e la precisione dichiarata con una cella sola è peggiore dell'errore che resta (0,01): almeno 0,4 mm",
      float(p2.campo["q"].min()) >= 0.4, p2.campo["q"].min())
p2f, i2f = AR.proposta(M0, W_piccola, BASSO, 0.01, n_celle=1, fresca=True)
check("N6 primo lavoro dopo la calibrazione grossolana del giro: niente freno anche da una zona piccola (la misura "
      "è comunque la stima migliore), uguale al metodo di prima", not i2f["freno"]
      and vista(vecchio, p2f, TUTTI).max() <= 0.01, (i2f, vista(vecchio, p2f, TUTTI).max()))

# ------------------------------------------------------------------ A: aggiornamenti (il caso del 20/12)
p3, i3 = AR.proposta(p1, W_piccola, BASSO, 0.01, n_celle=1)
fuori_dalla_piccola = zona_grande[AR._distanza(zona_grande[None], BASSO)[0] > 60.0]
check("A1 lavoro grande, poi lavoro piccolo in basso: tutta la zona del lavoro grande lontana più di 6 cm dal "
      "piccolo resta dov'era (entro 0,05 mm); alto a destra compreso", i3["reticolo"] == "aggiornato"
      and vista(p1, p3, fuori_dalla_piccola).max() <= 0.05 and vista(p1, p3, ALTO_DX).max() <= 0.05,
      (vista(p1, p3, fuori_dalla_piccola).max(), vista(p1, p3, ALTO_DX).max()))
vecchio3 = CC.CameraModel(p1.H @ W_piccola, None, 0, M0.center, M0.scale, BED, M0.frame_size, k=M0.k)
vecchio3.campo = p1.campo
check("A1b guasto: con il metodo di prima (una trasformazione sola per tutto il piano) lo stesso lavoro piccolo "
      "sposta l'alto a destra di millimetri", vista(p1, vecchio3, ALTO_DX).max() >= 5.0,
      vista(p1, vecchio3, ALTO_DX).max())
mai = griglia(20, 150, 50, 200)  # a sinistra: nessun lavoro è mai passato di lì
check("A2 a sinistra, dove nessun lavoro è passato, c'è già la stima del lavoro grande (1–2 mm di precisione): quella "
      "del lavoro piccolo, più lontano e meno sicura, la sposta poco (meno di 0,3 mm)",
      float(np.median(vista(p1, p3, mai))) <= 0.3, np.median(vista(p1, p3, mai)))
solo_alto = CC.CameraModel.from_dict(M0.to_dict())
qa = np.full(N.shape[:2], AR.NON_MISURATO)
qa[AR._distanza(N, ALTO_DX) <= 0] = 0.3
solo_alto.campo = {"passo": AR.PASSO, "d": np.zeros(N.shape), "q": qa}
p3b, i3b = AR.proposta(solo_alto, W_piccola, BASSO, 0.01, n_celle=1)
sp_b = vista(solo_alto, p3b, mai)
check("A2b dove non c'è mai stata nessuna misura arriva la stima del lavoro nuovo (qui solo lo spostamento, circa "
      "1 mm), e l'alto a destra già preciso resta fermo", 0.7 <= float(np.median(sp_b)) <= 1.3
      and vista(solo_alto, p3b, ALTO_DX).max() <= 0.05, (np.median(sp_b), vista(solo_alto, p3b, ALTO_DX).max()))
# misura più precisa nella stessa zona: vince
W_fine = rot(0.0, 0, 0, 0.6, 0.4)
p4, i4 = AR.proposta(p1, W_fine, zona_grande, 0.1, n_celle=30)
centro_zona = griglia(200, 150, 150, 150)
check("A3 stessa zona misurata di nuovo e meglio (0,1 contro 0,3 mm): il valore nuovo pesa per la gran parte (la "
      "vista si sposta di almeno il 75 % di quanto dice la misura)", float(np.median(vista(p1, p4, centro_zona)))
      >= 0.75 * math.hypot(0.6, 0.4), np.median(vista(p1, p4, centro_zona)))
p5, i5 = AR.proposta(p1, W_fine, zona_grande, 0.9, n_celle=30)
check("A4 stessa zona misurata di nuovo ma peggio (0,9 contro 0,3 mm): il valore vecchio resta quasi com'è (meno del "
      "15 % dello spostamento)", float(np.median(vista(p1, p5, centro_zona))) <= 0.15 * math.hypot(0.6, 0.4),
      np.median(vista(p1, p5, centro_zona)))
check("A5 la precisione di un nodo migliora con le misure ma non scende mai sotto 0,1 mm",
      float(p4.campo["q"].min()) >= AR.Q_MIN - 1e-9 and float(p4.campo["q"][dentro1].max()) < 0.3)
# misura diretta che contraddice il valore vecchio (2 mm, sotto la soglia del conflitto): lì vale la nuova
W_contro = rot(0.0, 0, 0, 2.0, 0.0)
p6, i6 = AR.proposta(p1, W_contro, BASSO, 0.3, n_celle=10)
check("A6 misura diretta che contraddice il valore vecchio di 2 mm (oltre le due precisioni insieme): nella sua zona "
      "vale la nuova per intero; lontano niente cambia", i6["reticolo"] == "aggiornato"
      and abs(float(np.median(vista(p1, p6, BASSO))) - 2.0) <= 0.1 and vista(p1, p6, ALTO_DX).max() <= 0.05,
      (np.median(vista(p1, p6, BASSO)), vista(p1, p6, ALTO_DX).max()))

# ------------------------------------------------------------------ C: telecamera o pezzo mossi
W_urto = rot(0.3, 225, 220, 6.0, -2.0)
p7, i7 = AR.proposta(p1, W_urto, griglia(200, 100, 150, 150), 0.3, n_celle=30)
check("C1 una zona già precisa risulta spostata di 6 mm: «conflitto» con i millimetri, e la misura nuova vale per "
      "tutto il piano (anche dove prima era preciso)", i7["reticolo"] == "conflitto"
      and abs(i7["conflitto_mm"] - 6.3) <= 0.6 and float(np.median(vista(p1, p7, ALTO_DX))) >= 5.0,
      (i7, np.median(vista(p1, p7, ALTO_DX))))
p8, i8 = AR.proposta(p1, rot(0.0, 0, 0, 1.0, 0.5), griglia(200, 100, 150, 150), 0.3, n_celle=30)
check("C2 uno spostamento di 1 mm non è un conflitto", i8["reticolo"] == "aggiornato" and i8["conflitto_mm"] is None)

# ------------------------------------------------------------------ X: casi al limite
piano2 = CC.CameraModel.from_dict(p1.to_dict())
piano2.bed = (300.0, 300.0)
p9, i9 = AR.proposta(piano2, W_fine, griglia(50, 50, 150, 150), 0.3, n_celle=20)
check("X1 reticolato nato per un piano di altre misure: si riparte da capo, senza errori",
      i9["reticolo"] == "nuovo" and p9.campo["d"].shape[:2] == AR.nodi((300.0, 300.0)).shape[:2])
p10, i10 = AR.proposta(p1, W_fine, np.array([[225.0, 220.0]]), None, n_celle=1)
check("X2 zona di un punto solo e nessun errore dichiarato: nessun errore, andata e ritorno entro 0,001 mm",
      np.abs(p10.img_to_bed(p10.bed_to_img(TUTTI)) - TUTTI).max() <= 1e-3)
catena = M0
for i in range(12):
    catena, _i = AR.proposta(catena, rot(0.05 * (i % 3 - 1), 225, 220, 0.3 * math.sin(i), 0.2 * math.cos(i)),
                             griglia(40 + 30 * (i % 5), 40 + 60 * (i % 4), 120, 100), 0.25, n_celle=12)
check("X3 dodici lavori di fila in zone diverse: modello sempre invertibile (andata e ritorno entro 0,001 mm) e "
      "spostamenti dei nodi contenuti (sotto 5 mm)", np.abs(catena.img_to_bed(catena.bed_to_img(TUTTI))
                                                            - TUTTI).max() <= 1e-3
      and float(np.abs(catena.campo["d"]).max()) < 5.0, np.abs(catena.campo["d"]).max())

# ------------------------------------------------------------------ E: quando la correzione entra da sola
from types import SimpleNamespace  # noqa: E402

from freelasercut.ui.autocal_ui import entra_da_sola  # noqa: E402


def esito(ok=True, fiducia="media", reticolo="aggiornato", proposta=True, scarto_max=1.0, zona_q=None):
    dati = {"reticolo": reticolo}
    if zona_q is not None:
        dati["zona_q_prima"] = zona_q
    return SimpleNamespace(ok=ok, fiducia=fiducia, proposta=object() if proposta else None, dati=dati,
                           scarto_max=scarto_max)


check("E1 fiducia media o alta, zona aggiornata: entra da sola (Ale, 20/12: «devono entrare e definire di volta in "
      "volta l'immagine»)", entra_da_sola(esito()) and entra_da_sola(esito(fiducia="alta"))
      and entra_da_sola(esito(reticolo="nuovo")))
check("E2 fiducia bassa, misura non riuscita o nessuna proposta: non entra",
      not entra_da_sola(esito(fiducia="bassa")) and not entra_da_sola(esito(ok=False))
      and not entra_da_sola(esito(proposta=False)) and not entra_da_sola(None))
check("E3 zona già precisa spostata di molto (telecamera o pezzo mossi): non entra da sola, decide la persona; dopo "
      "la calibrazione grossolana del giro invece sì", not entra_da_sola(esito(reticolo="conflitto"))
      and entra_da_sola(esito(reticolo="conflitto"), grossolana=True))

check("E4 scarto grande (oltre 5 mm, pezzo forse spostato dopo il lavoro): non entra da sola; dopo il giro sì",
      not entra_da_sola(esito(scarto_max=9.5)) and entra_da_sola(esito(scarto_max=9.5), grossolana=True))
check("E5 scarto grande in una zona del reticolato mai misurata da vicino (precisione di prima peggio di 1 mm): entra "
      "da sola; in una zona già precisa o senza reticolato no; il conflitto vince sempre",
      entra_da_sola(esito(scarto_max=7.0, zona_q=1.76)) and not entra_da_sola(esito(scarto_max=7.0, zona_q=0.4))
      and not entra_da_sola(esito(scarto_max=7.0, zona_q=1.76, reticolo="nuovo"))
      and not entra_da_sola(esito(scarto_max=7.0, zona_q=5.0, reticolo="conflitto")))

print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
sys.exit(0 if all(results) else 1)
