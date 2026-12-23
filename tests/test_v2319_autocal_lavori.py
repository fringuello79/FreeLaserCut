# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: calibrazione della camera del piano dai lavori fatti (core/autocal_lavori.py), funzione in prova.

Il dato: foto prima e dopo della camera del piano, tratti accesi del lavoro in mm del piano, calibrazione di adesso.
Le foto si fanno con una camera «vera» nota (prospettiva e lente, come la camera virtuale): così si misura quanto
sbaglia la calibrazione proposta, punto per punto, contro la verità.
Invarianti: senza segni veri non esce mai una proposta; foto non confrontabili (luce, camera o pezzo mossi) fermano
la misura; un disegno che non è quello inciso non dà una proposta; un disegno simmetrico da zero non dà una proposta;
la calibrazione salvata cambia solo con «Usa questa» e si riprende quella di prima; le foto in ingresso non cambiano.
Uso: python tests/test_v2319_autocal_lavori.py
"""
import json
import math
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.core import autocal_lavori as AL  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED = (400.0, 400.0)
W, H = 1280, 720
TOP = 4.0  # pixel per mm del piano disegnato


def camera_vera(k=0.08, sposta=(0.0, 0.0), gira_gradi=0.0):
    """Camera nota: angoli del piano su punti della foto (come la camera virtuale) e lente k1. sposta e gira_gradi
    muovono la camera dopo la calibrazione (prospettiva in più sui pixel senza lente)."""
    src = np.float32([[0, 0], [BED[0], 0], [BED[0], BED[1]], [0, BED[1]]])
    dst = np.float32([[250, 690], [1040, 676], [935, 88], [322, 104]])
    Hb = cv2.getPerspectiveTransform(src, dst).astype(float)
    if sposta != (0.0, 0.0) or gira_gradi:
        a = math.radians(gira_gradi)
        c = np.array([W / 2, H / 2])
        R = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        T1 = np.array([[1, 0, -c[0]], [0, 1, -c[1]], [0, 0, 1]])
        T2 = np.array([[1, 0, c[0] + sposta[0]], [0, 1, c[1] + sposta[1]], [0, 0, 1]])
        Hb = T2 @ R @ T1 @ Hb
    return CC.CameraModel(Hb, None, 0, (200, 200), (100, 100), BED, (W, H), k=(k, 0.0))


_mappa = {}


def foto(vera, tratti, teste=(), luce=1.0, rumore=2.0, seed=0, larghezza=0.25, travi=()):
    """Foto della camera vera: cartone con venature, segni bruciati, testa scura dove si trova.
    travi: [(y, colore BGR)] braccio dell'asse X che attraversa tutto il piano all'altezza y (largo 24 mm, visto
    spostato di 10 mm perché sta più in alto del piano), con la sua ombra accanto."""
    key = id(vera)
    if key not in _mappa:
        jj, ii = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
        b = vera.img_to_bed(np.stack([jj.ravel(), ii.ravel()], axis=1))
        _mappa[key] = ((b[:, 0] * TOP).reshape(H, W).astype(np.float32),
                       (b[:, 1] * TOP).reshape(H, W).astype(np.float32))
    mx, my = _mappa[key]
    tw, th = int(BED[0] * TOP), int(BED[1] * TOP)
    top = np.full((th, tw, 3), (176, 196, 214), np.uint8)
    for y in range(0, th, 22):
        cv2.line(top, (0, y), (tw, y + 7), (166, 186, 204), 2)
    sp = max(1, int(round(larghezza * TOP)))
    for x0, y0, x1, y1 in np.asarray(tratti, float).reshape(-1, 4):
        cv2.line(top, (int(round(x0 * TOP * 16)), int(round(y0 * TOP * 16))),
                 (int(round(x1 * TOP * 16)), int(round(y1 * TOP * 16))), (40, 60, 85), sp, cv2.LINE_AA, 4)
    img = cv2.remap(top, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(30, 30, 30))
    for ty, col in travi:
        y0, y1 = ty + 10 - 12, ty + 10 + 12
        ombra = np.array([[-30, y0 - 9], [BED[0] + 30, y0 - 9], [BED[0] + 30, y0], [-30, y0]], float)
        strato = img.copy()
        cv2.fillConvexPoly(strato, np.round(vera.bed_to_img(ombra)).astype(np.int32), (0, 0, 0), cv2.LINE_AA)
        img = cv2.addWeighted(img, 0.7, strato, 0.3, 0)
        quad = np.array([[-30, y0], [BED[0] + 30, y0], [BED[0] + 30, y1], [-30, y1]], float)
        cv2.fillConvexPoly(img, np.round(vera.bed_to_img(quad)).astype(np.int32), col, cv2.LINE_AA)
    for (hx, hy) in teste:  # la testa vista dall'alto: un blocco scuro di 40 × 50 mm
        quad = np.array([[hx - 20, hy - 15], [hx + 20, hy - 15], [hx + 20, hy + 35], [hx - 20, hy + 35]], float)
        cv2.fillConvexPoly(img, np.round(vera.bed_to_img(quad)).astype(np.int32), (25, 25, 28), cv2.LINE_AA)
    rng = np.random.default_rng(seed)
    out = img.astype(np.float32) * luce + rng.normal(0, rumore, img.shape)
    return np.clip(out, 0, 255).astype(np.uint8)


_fondo = {}


def foto_banco(vera, tratti, legno, teste=(), travi=(), luce=(1.0, 0.0), seed=0, visibile=1.0, chiaro_legno=330.0,
               segno=195.0, rumore=1.5, buco=None, riflessi=0):
    """Foto come quelle di un banco vero: piano scuro a nido d'ape (grigi diversi a quadretti), una tavola di legno
    legno = (x0, y0, x1, y1) mm, più chiara di quanto la camera regge (chiaro_legno oltre 255 = bianco pieno), righe
    incise sottili e deboli (segno) di cui si vede solo una parte (visibile, a tratti), braccio e testa scuri,
    esposizione della camera che cambia: valore = pendenza × scena + quota (luce), poi il taglio a 0…255."""
    key = id(vera)
    if key not in _mappa:
        jj, ii = np.meshgrid(np.arange(W, dtype=float), np.arange(H, dtype=float))
        b = vera.img_to_bed(np.stack([jj.ravel(), ii.ravel()], axis=1))
        _mappa[key] = ((b[:, 0] * TOP).reshape(H, W).astype(np.float32),
                       (b[:, 1] * TOP).reshape(H, W).astype(np.float32))
    mx, my = _mappa[key]
    tw, th = int(BED[0] * TOP), int(BED[1] * TOP)
    if "nido" not in _fondo:
        # nido d'ape come quello vero: fori scuri di passo 5 mm, ognuno di un grigio suo, e pareti chiare fra i fori
        rn = np.random.default_rng(77)
        passo = int(5 * TOP)
        fori = rn.uniform(5, 60, (th // passo + 1, tw // passo + 1)).astype(np.float32)
        pareti = rn.uniform(110, 210, fori.shape).astype(np.float32)
        nido = cv2.resize(fori, None, fx=passo, fy=passo, interpolation=cv2.INTER_NEAREST)[:th, :tw]
        chiare = cv2.resize(pareti, None, fx=passo, fy=passo, interpolation=cv2.INTER_NEAREST)[:th, :tw]
        jj, ii = np.meshgrid(np.arange(tw), np.arange(th))
        parete = (jj % passo < 1.2 * TOP) | (ii % passo < 1.2 * TOP)
        nido = np.where(parete, chiare, nido)
        _fondo["nido"] = nido
    top = _fondo["nido"].copy()
    x0, y0, x1, y1 = (int(round(v * TOP)) for v in legno)
    top[y0:y1, x0:x1] = chiaro_legno
    if buco is not None:  # tavola a cornice: dentro si vede il nido d'ape
        bx0, by0, bx1, by1 = (int(round(v * TOP)) for v in buco)
        top[by0:by1, bx0:bx1] = _fondo["nido"][by0:by1, bx0:bx1]
    if riflessi:  # il nido d'ape luccica: macchioline di 1–3 mm, diverse a ogni foto, solo fuori dal legno
        rr = np.random.default_rng(seed + 5000)
        fuori = top < 200
        macchie = top.copy()
        for _ in range(int(riflessi)):
            cx, cy = int(rr.uniform(0, tw)), int(rr.uniform(0, th))
            cv2.circle(macchie, (cx, cy), int(rr.uniform(0.5, 1.5) * TOP),
                       float(np.clip(top[min(cy, th - 1), min(cx, tw - 1)] + rr.choice([-1, 1]) * rr.uniform(20, 70),
                                     10, 240)), -1, cv2.LINE_AA)
        top = np.where(fuori, macchie, top)
    rng = np.random.default_rng(seed + 1000)
    tt = np.asarray(tratti, float).reshape(-1, 4)
    for i in range(0, len(tt), 6):  # a tratti: gruppi di 6 pezzetti si vedono oppure no
        if rng.random() > visibile:
            continue
        for xa, ya, xb, yb in tt[i:i + 6]:
            cv2.line(top, (int(round(xa * TOP * 16)), int(round(ya * TOP * 16))),
                     (int(round(xb * TOP * 16)), int(round(yb * TOP * 16))), float(segno), 1, cv2.LINE_AA, 4)
    img = cv2.remap(top, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=60.0)
    for ty in travi:
        ya, yb = ty + 10 - 12, ty + 10 + 12
        ombra = np.zeros(img.shape, np.uint8)
        cv2.fillConvexPoly(ombra, np.round(vera.bed_to_img(np.array(
            [[-30, ya - 9], [BED[0] + 30, ya - 9], [BED[0] + 30, ya], [-30, ya]], float))).astype(np.int32), 1)
        img = np.where(ombra > 0, img * 0.75, img)
        cv2.fillConvexPoly(img, np.round(vera.bed_to_img(np.array(
            [[-30, ya], [BED[0] + 30, ya], [BED[0] + 30, yb], [-30, yb]], float))).astype(np.int32), 48.0, cv2.LINE_AA)
    for hx, hy in teste:
        cv2.fillConvexPoly(img, np.round(vera.bed_to_img(np.array(
            [[hx - 20, hy - 15], [hx + 20, hy - 15], [hx + 20, hy + 35], [hx - 20, hy + 35]], float))).astype(np.int32),
            35.0, cv2.LINE_AA)
    out = luce[0] * img + luce[1] + np.random.default_rng(seed).normal(0, rumore, img.shape)
    g = np.clip(out, 0, 255).astype(np.uint8)
    return cv2.merge([g, g, g])


def ellisse(cx, cy, rx, ry, n=120):
    a = np.linspace(0, 2 * math.pi, n + 1)
    p = np.stack([cx + rx * np.cos(a), cy + ry * np.sin(a)], axis=1)
    return [(p[i, 0], p[i, 1], p[i + 1, 0], p[i + 1, 1]) for i in range(n)]


def spezza(tratti, passo=3.0):
    """Gli stessi tratti a pezzetti di circa «passo» mm (una riga lunga si vede a tratti, non tutta o niente)."""
    out = []
    for xa, ya, xb, yb in tratti:
        n = max(1, int(math.ceil(math.hypot(xb - xa, yb - ya) / passo)))
        out += [(xa + (xb - xa) * i / n, ya + (yb - ya) * i / n, xa + (xb - xa) * (i + 1) / n,
                 ya + (yb - ya) * (i + 1) / n) for i in range(n)]
    return out


def rett(x, y, w, h):
    return [(x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)]


def cerchio(cx, cy, r, n=90):
    a = np.linspace(0, 2 * math.pi, n + 1)
    p = np.stack([cx + r * np.cos(a), cy + r * np.sin(a)], axis=1)
    return [(p[i, 0], p[i, 1], p[i + 1, 0], p[i + 1, 1]) for i in range(n)]


def riempi(x, y, w, h, passo=0.1):
    return [(x, yy, x + w, yy) for yy in np.arange(y, y + h, passo)]


def effe(x, y, s=1.0):
    """Una «F» con una pancia: niente simmetrie."""
    t = [(x, y, x, y + 80 * s), (x, y + 80 * s, x + 55 * s, y + 80 * s), (x, y + 45 * s, x + 35 * s, y + 45 * s)]
    return t + cerchio(x + 70 * s, y + 15 * s, 12 * s, 40)


def errore_vero(proposta, vera, pts):
    """Errore della proposta in mm: dove la proposta mette sul piano ciò che la camera vera vede nel punto giusto."""
    p = proposta.img_to_bed(vera.bed_to_img(pts))
    return np.hypot(*(p - pts).T)


def griglia(x0, y0, x1, y1, n=9):
    xs, ys = np.linspace(x0, x1, n), np.linspace(y0, y1, n)
    return np.array([(a, b) for a in xs for b in ys])


# ------------------------------------------------------------------ 0. pezzi
t = AL.tratti_accesi(np.array([[0, 0, 10, 0, 0, 0, 3000], [10, 0, 10, 10, 800, 1, 1000]]), 5.0, 7.0)
check("U1 tratti accesi: solo quelli che bruciano, spostati sul piano", t.tolist() == [[15.0, 7.0, 15.0, 17.0]], t)
m, g = AL.maschera_attesa(riempi(10, 10, 20, 10))
check("U2 riempimento a righe da 0,1 mm: diventa una zona piena (come la vede la camera)",
      m is not None and m[int((15 - g.y0) * g.ppm), int((13 - g.x0) * g.ppm)] == 255
      and m[int((10.5 - g.y0) * g.ppm), int((13 - g.x0) * g.ppm)] == 255)
m, g = AL.maschera_attesa(rett(50, 60, 40, 20))
E = AL._bordo_bed(m, g)
check("U3 bordo del disegno: punti a 1 mm circa, tutti entro 0,3 mm dal rettangolo comandato",
      150 < len(E) < 500 and float(np.max(np.minimum.reduce([np.abs(E[:, 0] - 50), np.abs(E[:, 0] - 90),
                                                               np.abs(E[:, 1] - 60), np.abs(E[:, 1] - 80)]))) < 0.3,
      len(E))
check("U4 correzione per misura del lavoro: 15 mm → spostamento, striscia → simile, 120 × 50 → affine, "
      "120 × 100 → prospettiva",
      [AL._tipo_per(*AL.maschera_attesa(r)) for r in
       (rett(100, 100, 15, 15), rett(100, 100, 120, 4), rett(100, 100, 120, 50), rett(100, 100, 120, 100))]
      == ["sposta", "simile", "affine", "prospettiva"])

gg = AL.Griglia(100.0, 120.0, 8.0, 403, 297)
mc = camera_vera(k=0.08)
X = (np.arange(1280 * 720, dtype=np.float32) % 997).reshape(720, 1280)  # immagine dove il valore dice il pixel
P_ = mc.bed_to_img(gg.punti())
esatta = cv2.remap(X, P_[:, 0].reshape(gg.h, gg.w).astype(np.float32), P_[:, 1].reshape(gg.h, gg.w).astype(np.float32),
                   cv2.INTER_NEAREST)
rapida = AL._rettifica(X, mc.bed_to_img, gg, cv2.INTER_NEAREST)
check("U5 foto raddrizzata con la mappa rada: uguale a quella calcolata punto per punto in oltre il 99 % dei pixel",
      float((esatta == rapida).mean()) > 0.99, float((esatta == rapida).mean()))

# ------------------------------------------------------------------ 1. camera urtata, calibrazione di prima buona
vecchia = camera_vera()
urtata = camera_vera(sposta=(14.0, -9.0), gira_gradi=0.6)
lav = rett(110, 120, 150, 110) + effe(140, 140) + cerchio(230, 170, 18)
teste = [(30.0, 30.0), (260.0, 230.0)]  # dove era la testa prima e dopo
prima = foto(urtata, [], teste[:1], seed=1)
dopo = foto(urtata, lav, teste[1:], seed=2)
copia_prima, copia_dopo, H_prima = prima.copy(), dopo.copy(), vecchia.H.copy()
es = AL.misura(prima, dopo, lav, BED, vecchia, teste=teste, spessore_mm=3.0)
zona = griglia(110, 120, 260, 230)
ev = errore_vero(es.proposta, urtata, zona) if es.proposta is not None else np.array([99.0])
ev_vecchia = errore_vero(vecchia, urtata, zona)
check("P1 camera urtata (14 px, 0,6°), testa nelle due foto: proposta, modo «posizione», fiducia alta",
      es.ok and es.modo == "posizione" and es.fiducia == "alta", (es.ok, es.motivo, es.fiducia, es.agganciati,
                                                                   es.spiegati, es.dopo_mm))
check("P2 nella zona del lavoro la proposta sbaglia al massimo 0,25 mm (la vecchia ne sbagliava più di 3)",
      float(ev.max()) <= 0.25 and float(ev_vecchia.min()) > 3.0, (float(ev.max()), float(ev_vecchia.min())))
tutto = griglia(20, 20, 380, 380)
ev_tutto = errore_vero(es.proposta, urtata, tutto) if es.proposta is not None else np.array([99.0])
check("P3 la lente resta quella della camera: anche nel resto del piano (20…380 mm) errore ≤ 1 mm",
      float(ev_tutto.max()) <= 1.0 and es.proposta is not None and es.proposta.k == vecchia.k,
      float(ev_tutto.max()))
vero = (vecchia.img_to_bed(urtata.bed_to_img(zona)) - zona).mean(axis=0)
check("P4 lo scarto mostrato è quello vero (direzione e misura entro 0,2 mm)",
      es.scarto is not None and math.dist(es.scarto, vero) <= 0.2, (es.scarto, vero.tolist()))
zz = [math.dist(c[2:], (vecchia.img_to_bed(urtata.bed_to_img([c[:2]])) - [c[:2]])[0]) for c in es.zone]
check("P5 scarto per zona: celle da 25 mm, ognuna con lo scarto vero entro 0,35 mm; prima e dopo in mm",
      len(es.zone) >= 4 and max(zz) <= 0.35 and es.prima_mm is not None and es.prima_mm > 2.0 and es.dopo_mm < 0.5,
      (len(es.zone), max(zz) if zz else None, es.prima_mm, es.dopo_mm))
check("P6 le foto e la calibrazione di adesso non vengono toccate",
      np.array_equal(prima, copia_prima) and np.array_equal(dopo, copia_dopo) and np.array_equal(vecchia.H, H_prima))
reg = es.per_registro()
check("P7 registro: solo numeri (niente foto, disegni o percorsi)", "spessore_mm" in reg and reg["spessore_mm"] == 3.0
      and not any(isinstance(v, (np.ndarray, bytes)) for v in reg.values())
      and len(json.dumps(reg)) < 2000 and os.sep not in json.dumps(reg).replace("\\/", ""), reg)

# camera non mossa: niente da cambiare
es2 = AL.misura(foto(vecchia, [], teste[:1], seed=3), foto(vecchia, lav, teste[1:], seed=4), lav, BED, vecchia,
                teste=teste)
check("P8 calibrazione già giusta: nessuna proposta, e lo dice", not es2.ok and "già bene" in es2.motivo and
      es2.scarto_max is not None and es2.scarto_max < 0.3, (es2.ok, es2.motivo, es2.scarto_max))

# lavoro piccolo: solo spostamento, buono dove si è lavorato
pic = rett(200, 200, 14, 14) + cerchio(207, 207, 4, 30)
urt2 = camera_vera(sposta=(6.0, 4.0))
es3 = AL.misura(foto(urt2, [], seed=5), foto(urt2, pic, seed=6), pic, BED, vecchia)
ev3 = errore_vero(es3.proposta, urt2, griglia(200, 200, 214, 214, 5)) if es3.proposta is not None else [99]
check("P9 lavoro di 14 mm: solo spostamento; lì l'errore scende sotto 0,3 mm",
      es3.ok and es3.dati.get("correzione") == "sposta" and float(np.max(ev3)) <= 0.3,
      (es3.ok, es3.motivo, es3.dati.get("correzione"), float(np.max(ev3))))

# incisione piena (righe fitte) e cerchio: si misura il bordo della zona
inc = riempi(150, 150, 60, 35) + cerchio(260, 260, 25)
es4 = AL.misura(foto(urtata, [], seed=7), foto(urtata, inc, seed=8), inc, BED, vecchia)
ev4 = np.concatenate([errore_vero(es4.proposta, urtata, griglia(150, 150, 210, 185, 5)),
                      errore_vero(es4.proposta, urtata, griglia(235, 235, 285, 285, 5))]) \
    if es4.proposta is not None else [99]
ev4b = errore_vero(es4.proposta, urtata, griglia(150, 150, 285, 285, 7)) if es4.proposta is not None else [99]
check("P10 riempimento e cerchio: errore ≤ 0,35 mm sui segni, ≤ 0,8 mm nel riquadro vuoto fra i due",
      es4.ok and float(np.max(ev4)) <= 0.35 and float(np.max(ev4b)) <= 0.8,
      (es4.ok, es4.motivo, float(np.max(ev4)), float(np.max(ev4b))))

# in posizione un cerchio solo va bene (la camera c'è già, non c'è da capire come è girata)
cir = cerchio(200, 200, 40)
es5 = AL.misura(foto(urtata, [], seed=9), foto(urtata, cir, seed=10), cir, BED, vecchia)
check("P11 cerchio solo con la calibrazione di partenza: proposta", es5.ok, (es5.motivo, es5.agganciati))

# camera urtata di molto (60 px): il primo aggancio per correlazione la ritrova
urt3 = camera_vera(sposta=(-60.0, 35.0), gira_gradi=1.2)
es6 = AL.misura(foto(urt3, [], seed=11), foto(urt3, lav, seed=12), lav, BED, vecchia)
ev6 = errore_vero(es6.proposta, urt3, zona) if es6.proposta is not None else [99]
check("P12 camera spostata di 60 px e 1,2°: ritrovata, errore medio ≤ 0,2 mm e massimo ≤ 0,5 mm (un pixel della "
      "foto è 0,5 mm)", es6.ok and float(np.mean(ev6)) <= 0.2 and float(np.max(ev6)) <= 0.5,
      (es6.ok, es6.motivo, float(np.mean(ev6)), float(np.max(ev6))))

# ------------------------------------------------------------------ 2. da zero (nessuna calibrazione)
F = effe(130, 120, 1.6) + rett(110, 100, 170, 160)
vera = camera_vera(k=0.0)
es7 = AL.misura(foto(vera, [], [(30, 30)], seed=13), foto(vera, F, [(300, 300)], seed=14), F, BED, None,
                teste=[(30, 30), (300, 300)])
ev7 = errore_vero(es7.proposta, vera, griglia(110, 100, 280, 260)) if es7.proposta is not None else [99]
check("Z1 da zero, disegno non simmetrico, testa nelle foto: proposta con errore ≤ 0,5 mm nella zona",
      es7.ok and es7.modo == "da zero" and float(np.max(ev7)) <= 0.5,
      (es7.ok, es7.motivo, es7.fiducia, float(np.max(ev7))))
check("Z2 da zero: dice che fuori dalla zona del lavoro è solo stimata e indica la zona",
      es7.ok and any("solo stimata" in a for a in es7.frasi()) and es7.zona is not None
      and abs(es7.zona[0] - 110) < 2 and abs(es7.zona[2] - 170) < 4, (es7.avvisi, es7.zona))
vera_l = camera_vera(k=0.08)
es7b = AL.misura(foto(vera_l, [], seed=15), foto(vera_l, F, seed=16), F, BED, None)
ev7b = errore_vero(es7b.proposta, vera_l, griglia(110, 100, 280, 260)) if es7b.proposta is not None else [99]
check("Z3 da zero con la lente (k = 0,08): proposta, errore ≤ 1 mm nella zona (la lente da un lavoro solo non si "
      "impara: si dice «solo stimata»)", es7b.ok and float(np.max(ev7b)) <= 1.0,
      (es7b.ok, es7b.motivo, float(np.max(ev7b))))
quad = rett(150, 150, 80, 80)
es8 = AL.misura(foto(vera, [], seed=17), foto(vera, quad, seed=18), quad, BED, None)
check("Z4 da zero, quadrato (simmetrico): nessuna proposta, e dice perché", not es8.ok and "simmetrico" in es8.motivo,
      (es8.ok, es8.motivo))
es9 = AL.misura(foto(vera, [], seed=19), foto(vera, cir, seed=20), cir, BED, None)
check("Z5 da zero, cerchio: nessuna proposta", not es9.ok, (es9.ok, es9.motivo))
riga = [(100, 200, 300, 200)]
es10 = AL.misura(foto(vera, [], seed=21), foto(vera, riga, seed=22), riga, BED, None)
check("Z6 da zero, una riga sola: nessuna proposta", not es10.ok, es10.motivo)

# ------------------------------------------------------------------ 2b. braccio e testa davanti al disegno
NERO, ARGENTO = (38, 36, 34), (236, 236, 238)


def braccio(col, y_prima, y_dopo, testa_dopo, seme, disegno=None, cam=None):
    d = lav if disegno is None else disegno
    c = urtata if cam is None else cam
    a = foto(c, [], [(30.0, y_prima)], seed=seme, travi=[(y_prima, col)])
    b = foto(c, d, [testa_dopo], seed=seme + 1, travi=[(y_dopo, col)])
    return AL.misura(a, b, d, BED, vecchia if cam is None else None, teste=[(30.0, y_prima), testa_dopo]), (a, b)


esb, (ab_a, ab_b) = braccio(NERO, 40.0, 180.0, (200.0, 180.0), 31)
evb = errore_vero(esb.proposta, urtata, zona) if esb.proposta is not None else [99]
check("B1 braccio nero e testa sopra il disegno nella foto di dopo (prima erano fuori): proposta, errore ≤ 0,3 mm, "
      "e dice quanta parte era coperta", esb.ok and float(np.max(evb)) <= 0.3 and 0.05 < esb.dati["coperto"] < 0.6
      and any("coprono" in a for a in esb.frasi()),
      (esb.ok, esb.motivo, float(np.max(evb)), esb.dati.get("coperto"), esb.frasi()))
check("B1b …e la parte coperta non viene contata come «disegno che non si vede»",
      not any("non si vede" in a for a in esb.frasi()), esb.frasi())
esb2, _ = braccio(ARGENTO, 170.0, 20.0, (20.0, 20.0), 33)
evb2 = errore_vero(esb2.proposta, urtata, zona) if esb2.proposta is not None else [99]
check("B2 braccio chiaro (argento) sopra il disegno nella foto di prima, tornato all'origine in quella di dopo: "
      "proposta, errore ≤ 0,3 mm, parte coperta detta", esb2.ok and float(np.max(evb2)) <= 0.3
      and 0.05 < esb2.dati["coperto"] < 0.6,
      (esb2.ok, esb2.motivo, float(np.max(evb2)), esb2.dati.get("coperto"), esb2.frasi()))
esb2b, _ = braccio(ARGENTO, 150.0, 200.0, (240.0, 200.0), 43)
evb2b = errore_vero(esb2b.proposta, urtata, zona) if esb2b.proposta is not None else [0.0]
check("B2b braccio chiaro sopra il disegno sia prima sia dopo, in due punti (due terzi coperti): o nessuna "
      "proposta con il motivo, o una proposta giusta", ((not esb2b.ok) and "coprono" in esb2b.motivo)
      or float(np.max(evb2b)) <= 0.3, (esb2b.ok, esb2b.motivo, float(np.max(evb2b)), esb2b.dati.get("coperto")))
esb3, _ = braccio(NERO, 40.0, 222.0, (150.0, 222.0), 35)
evb3 = errore_vero(esb3.proposta, urtata, zona) if esb3.proposta is not None else [99]
check("B3 braccio proprio sopra il lato lungo del rettangolo (bordo parallelo al disegno): proposta, errore ≤ 0,3 mm",
      esb3.ok and float(np.max(evb3)) <= 0.3, (esb3.ok, esb3.motivo, float(np.max(evb3)), esb3.dati.get("coperto")))
esb4, _ = braccio(NERO, 40.0, 197.0, (207.0, 197.0), 37, disegno=pic)
check("B4 lavoro piccolo tutto sotto il braccio: nessuna proposta, e dice di mandare la testa fuori",
      not esb4.ok and ("coprono" in esb4.motivo or "non si vedono" in esb4.motivo), (esb4.ok, esb4.motivo))
esb5, _ = braccio(NERO, 40.0, 200.0, (150.0, 200.0), 39, disegno=F, cam=vera)
evb5 = errore_vero(esb5.proposta, vera, griglia(110, 100, 280, 260)) if esb5.proposta is not None else [0.0]
check("B5 da zero con il braccio sopra il disegno: o nessuna proposta, o una proposta giusta (≤ 0,6 mm)",
      (not esb5.ok) or float(np.max(evb5)) <= 0.6, (esb5.ok, esb5.motivo, float(np.max(evb5))))
esb6, _ = braccio(NERO, 300.0, 300.0, (200.0, 300.0), 41)
check("B6 braccio fermo fuori dal disegno (stesso posto prima e dopo): niente coperto, proposta come senza braccio",
      esb6.ok and esb6.dati["coperto"] <= 0.05 and float(np.max(errore_vero(esb6.proposta, urtata, zona))) <= 0.3,
      (esb6.ok, esb6.motivo, esb6.dati.get("coperto")))

# ------------------------------------------------------------------ 2c. come sul banco vero (prova del 19/12)
# legno chiarissimo (bianco pieno per la camera), due ellissi incise sottili che si vedono a tratti, braccio sopra
# il legno nella foto di prima e all'origine in quella di dopo, esposizione della camera che cambia fra le due
LEGNO = (45.0, 205.0, 110.0, 395.0)
ell = ellisse(70, 250, 20, 38) + ellisse(72, 340, 22, 40)
mossa = camera_vera(sposta=(3.0, 18.5))
zona_e = griglia(50, 212, 94, 380, 6)
vero_e = (vecchia.img_to_bed(mossa.bed_to_img(zona_e)) - zona_e).mean(axis=0)


def banco(visibile=0.55, luce_dopo=(0.93, -12.0), chiaro=330.0, segno=195.0, seme=51):
    a = foto_banco(mossa, [], LEGNO, [(42.0, 128.0)], [128.0], seed=seme, chiaro_legno=chiaro, segno=segno)
    b = foto_banco(mossa, ell, LEGNO, [(10.0, 10.0)], [10.0], luce=luce_dopo, seed=seme + 1, visibile=visibile,
                   chiaro_legno=chiaro, segno=segno)
    return a, b


ra, rb = banco()
esr = AL.misura(ra, rb, ell, BED, vecchia, teste=[(42.0, 128.0), (10.0, 10.0)])
evr = errore_vero(esr.proposta, mossa, zona_e) if esr.proposta is not None else [99]
check("R1 banco vero: righe deboli viste per metà su legno bianco pieno, braccio che si sposta, esposizione che "
      "cambia → proposta, errore ≤ 0,4 mm, scarto giusto (circa 14 mm) entro 0,3 mm",
      esr.ok and float(np.max(evr)) <= 0.4 and esr.scarto is not None and math.dist(esr.scarto, vero_e) <= 0.3
      and abs(vero_e[1]) > 10, (esr.ok, esr.motivo, esr.fiducia, float(np.max(evr)), esr.scarto, vero_e.tolist(),
                                esr.agganciati, esr.spiegati, esr.dati))
check("R2 …fiducia «media» (non «alta») e dice che una parte del disegno non si vede",
      esr.fiducia == "media" and any("non si vede" in a for a in esr.frasi()), (esr.fiducia, esr.frasi()))
check("R3 …il cambio di esposizione è misurato (grigio medio a 0,84 ± 0,04) e la soglia non sale per il braccio",
      abs(esr.dati["foto"]["luce"] - (0.93 * 128 - 12) / 128) <= 0.04 and esr.dati["foto"]["soglia"] <= 15.0,
      esr.dati["foto"])
ra2, rb2 = banco(visibile=1.0, chiaro=185.0, segno=120.0, seme=53)
esr2 = AL.misura(ra2, rb2, ell, BED, vecchia, teste=[(42.0, 128.0), (10.0, 10.0)])
evr2 = errore_vero(esr2.proposta, mossa, zona_e) if esr2.proposta is not None else [99]
check("R4 stesso banco con legno non bianco pieno (qui l'esposizione sposta tutti i grigi di 25 livelli): proposta, "
      "errore ≤ 0,4 mm", esr2.ok and float(np.max(evr2)) <= 0.4,
      (esr2.ok, esr2.motivo, float(np.max(evr2)), esr2.dati))
ra3, rb3 = banco(visibile=0.2, seme=55)
esr3 = AL.misura(ra3, rb3, ell, BED, vecchia, teste=[(42.0, 128.0), (10.0, 10.0)])
evr3 = errore_vero(esr3.proposta, mossa, zona_e) if esr3.proposta is not None else [0.0]
check("R5 si vede solo un quinto delle righe: o nessuna proposta, o una proposta giusta (≤ 0,4 mm), mai «alta»",
      ((not esr3.ok) or float(np.max(evr3)) <= 0.4) and esr3.fiducia != "alta",
      (esr3.ok, esr3.motivo, esr3.fiducia, float(np.max(evr3)), esr3.agganciati))

# ------------------------------------------------------------------ 3. foto che non vanno
es = AL.misura(prima, prima.copy(), lav, BED, vecchia)
check("X1 nessun segno (dopo = prima): nessuna proposta, nessuno scarto inventato",
      not es.ok and es.proposta is None and es.scarto is None, (es.motivo, es.scarto))
rum = np.clip(prima.astype(np.float32) + np.random.default_rng(5).normal(0, 3, prima.shape), 0, 255).astype(np.uint8)
es = AL.misura(prima, rum, lav, BED, vecchia)
check("X2 solo rumore: nessuna proposta", not es.ok and es.proposta is None, es.motivo)
es = AL.misura(prima, np.roll(dopo, 6, axis=1), lav, BED, vecchia)
check("X3 tutta la foto spostata di 6 px (camera o pezzo mossi): si ferma e dice perché",
      not es.ok and "mossi" in es.motivo, es.motivo)
es = AL.misura(prima, np.clip(dopo.astype(np.float32) * 1.45, 0, 255).astype(np.uint8), lav, BED, vecchia)
ex4 = errore_vero(es.proposta, urtata, zona) if es.ok else [0.0]
check("X4 luce cambiata del 45 %: o si ferma, o la proposta è giusta (≤ 0,5 mm)", float(np.max(ex4)) <= 0.5
      and (es.ok or "luce" in es.motivo), (es.motivo, float(np.max(ex4))))
es = AL.misura(prima, dopo[:, :-2], lav, BED, vecchia)
check("X5 foto di misure diverse: si ferma", not es.ok and "misure" in es.motivo, es.motivo)
es = AL.misura(None, dopo, lav, BED, vecchia)
check("X6 manca la foto di prima: si ferma", not es.ok and "manca" in es.motivo, es.motivo)
altro = cerchio(180, 170, 30) + rett(300, 300, 40, 40)
es = AL.misura(prima, dopo, altro, BED, vecchia, teste=teste)
check("X7 disegno diverso da quello inciso: nessuna proposta", not es.ok and es.proposta is None,
      (es.motivo, es.fiducia, es.agganciati, es.spiegati))
piu = lav + cerchio(320, 320, 25)  # il lavoro inciso più un cerchio mai inciso
es = AL.misura(prima, dopo, piu, BED, vecchia, teste=teste)
ev7b_ = errore_vero(es.proposta, urtata, zona) if es.proposta is not None else [99]
check("X7b disegno con un pezzo in più mai inciso: la sovrapposizione resta giusta (≤ 0,3 mm), ma fiducia non "
      "alta e lo dice", es.fiducia != "alta" and float(np.max(ev7b_)) <= 0.3
      and any("non si vede" in a for a in es.frasi()), (es.ok, es.fiducia, float(np.max(ev7b_)), es.avvisi))
tanto = lav + rett(280, 250, 90, 90) + riempi(300, 270, 40, 30)  # un pezzo grande mai inciso
es = AL.misura(prima, dopo, tanto, BED, vecchia, teste=teste)
ev7c = errore_vero(es.proposta, urtata, zona) if es.proposta is not None else [0.0]
check("X7c pezzo grande mai inciso: o nessuna proposta, o una proposta giusta (≤ 0,3 mm) con fiducia non alta",
      (not es.ok) or (es.fiducia != "alta" and float(np.max(ev7c)) <= 0.3), (es.ok, es.fiducia, float(np.max(ev7c))))
es = AL.misura(foto(vera, [], seed=23), foto(vera, F, seed=24), altro + effe(40, 250), BED, None)
check("X8 da zero con il disegno sbagliato: nessuna proposta", not es.ok, (es.motivo, es.agganciati, es.spiegati))
macchie = prima.copy()
rng = np.random.default_rng(9)
for _ in range(60):
    cv2.circle(macchie, (int(rng.integers(0, W)), int(rng.integers(0, H))), int(rng.integers(2, 9)), (40, 50, 60), -1)
es = AL.misura(prima, macchie, lav, BED, vecchia)
check("X9 foto guasta (60 macchie a caso): nessuna proposta con fiducia", not es.ok, (es.motivo, es.fiducia))
es = AL.misura(prima, dopo, [], BED, vecchia)
check("X10 lavoro senza tratti accesi: si ferma", not es.ok and "tratti" in es.motivo, es.motivo)
piccola = CC.CameraModel(vecchia.H, None, 0, (200, 200), (100, 100), BED, (640, 480))
es = AL.misura(foto(vera, [], seed=25), foto(vera, F, seed=26), F, BED, piccola)
check("X11 calibrazione di un'altra risoluzione: non si usa, si rifà da zero e lo dice",
      es.modo == "da zero" and any("risoluzione" in a for a in es.frasi()), (es.modo, es.avvisi))

# ------------------------------------------------------------------ 4. file: «Usa questa» e «Riprendi»
tmp = tempfile.mkdtemp()
cam = os.path.join(tmp, "camera.json")
vecchia.save(cam, {"camera_index": 1, "method": "punti a mano"})
originale = open(cam, "rb").read()
es = AL.misura(prima, dopo, lav, BED, vecchia, teste=teste)
AL.sostituisci(cam, es.proposta, {"camera_index": 1, "method": "dai lavori"})
nuova, extra = CC.CameraModel.load(cam)
check("F1 «Usa questa»: la proposta prende il posto, quella di prima resta da parte intatta",
      extra["method"] == "dai lavori" and np.allclose(nuova.H, es.proposta.H)
      and open(AL.file_prima(cam), "rb").read() == originale)
check("F2 «Riprendi quella di prima»: torna identica; di nuovo «Riprendi» rimette la nuova",
      AL.riprendi(cam) and open(cam, "rb").read() == originale and AL.riprendi(cam)
      and np.allclose(CC.CameraModel.load(cam)[0].H, es.proposta.H))
cam2 = os.path.join(tmp, "nuova.json")
AL.sostituisci(cam2, es.proposta, {})
check("F3 senza calibrazione di prima: «Riprendi» toglie la proposta (e si può rimettere)",
      os.path.exists(cam2) and AL.riprendi(cam2) and not os.path.exists(cam2) and AL.riprendi(cam2)
      and os.path.exists(cam2))
check("F4 «Riprendi» senza niente da parte: non fa niente", not AL.riprendi(os.path.join(tmp, "x.json")))
rotto = os.path.join(tmp, "rotto.json")
open(rotto, "w").write("{non json")
AL.sostituisci(rotto, es.proposta, {})
f5 = (np.allclose(CC.CameraModel.load(rotto)[0].H, es.proposta.H) and open(rotto + ".rovinato").read() == "{non json"
      and not os.path.exists(AL.file_prima(rotto)))
check("F5 calibrazione di adesso illeggibile: quella nuova si salva, il file rovinato resta da parte e non passa per "
      "«quella di prima»", f5)
regf = os.path.join(tmp, "registro.jsonl")
AL.registra(regf, es, "Longer B1 40W", AL.impronta(cam))
AL.registra(regf, AL.misura(prima, prima, lav, BED, vecchia), "Longer B1 40W", "")
righe = [json.loads(r) for r in open(regf, encoding="utf-8")]
check("F6 registro locale: una riga per misura, con esito e motivo", len(righe) == 2 and righe[0]["ok"]
      and not righe[1]["ok"] and righe[1]["motivo"])

# seconda prova vera (19/12 sera): tavola a cornice attorno al nido d'ape, disegno sparso su due lati (figure a
# sinistra, rettangolo lungo sul lato vicino); il nido d'ape, che sta in mezzo al disegno, luccica in modo diverso nelle due foto
CORNICE = (30.0, 60.0, 392.0, 330.0)
BUCO = (118.0, 105.0, 382.0, 320.0)
sparso = ellisse(74, 270, 24, 24) + spezza(ellisse(74, 180, 25, 28, n=6) + rett(190, 68, 180, 22))
zona_s = np.vstack([griglia(50, 155, 98, 292, 5), griglia(193, 70, 368, 88, 5)])


def cornice(seme=61, riflessi=800, visibile=0.85):
    a = foto_banco(mossa, [], CORNICE, [(0.0, 0.0)], [0.0], seed=seme, buco=BUCO, riflessi=riflessi)
    b = foto_banco(mossa, sparso, CORNICE, [(10.0, 10.0)], [10.0], luce=(0.99, -1.0), seed=seme + 1, buco=BUCO,
                   riflessi=riflessi, visibile=visibile, segno=150.0)
    return a, b


ca, cb = cornice()
esc = AL.misura(ca, cb, sparso, BED, vecchia, teste=[(0.0, 0.0), (10.0, 10.0)])
evc = errore_vero(esc.proposta, mossa, zona_s) if esc.proposta is not None else [99]
check("R6 disegno sparso attorno al nido d'ape che luccica (seconda prova vera): proposta, errore ≤ 0,4 mm, non "
      "«alta» perché le righe si vedono a tratti",
      esc.ok and float(np.max(evc)) <= 0.4 and esc.fiducia == "media",
      (esc.ok, esc.motivo, esc.fiducia, float(np.max(evc)), esc.agganciati, esc.spiegati, esc.dati))
ca0, cb0 = cornice(seme=63, riflessi=0)
esc0 = AL.misura(ca0, cb0, sparso, BED, vecchia, teste=[(0.0, 0.0), (10.0, 10.0)])
check("R7 …e ciò che cambia lontano dal disegno non sposta la misura: con e senza riflessi lo scarto è lo stesso "
      "entro 0,2 mm", esc.ok and esc0.ok and math.dist(esc.scarto, esc0.scarto) <= 0.2,
      (esc.scarto, esc0.scarto, esc0.motivo))

# Disegno più piccolo dello spostamento cercato: una scritta alta 2 mm (sul B1 vero dava «errore nella misura»)
minuta = [s_ for k_ in range(14) for s_ in rett(210.0 + 2.8 * k_, 200.0, 1.9, 2.1)]
es_m = AL.misura(foto(vera, [], seed=71), foto(vera, minuta, seed=72), minuta, BED, vecchia)
check("R8 scritta alta 2 mm con la calibrazione giusta: misurata, scarto entro 0,3 mm",
      es_m.prima_mm is not None and es_m.prima_mm <= 0.3, (es_m.ok, es_m.prima_mm, es_m.motivo))
piccola_urt = camera_vera(sposta=(5.0, 3.0))
es_m2 = AL.misura(foto(piccola_urt, [], seed=73), foto(piccola_urt, minuta, seed=74), minuta, BED, vecchia)
ev_m2 = errore_vero(es_m2.proposta, piccola_urt, griglia(210, 200, 249, 202)) if es_m2.proposta is not None else [0.0]
check("R9 …e con la camera spostata: proposta giusta entro 0,5 mm lì, oppure nessuna proposta",
      es_m2.prima_mm is not None and float(np.max(ev_m2)) <= 0.5, (es_m2.ok, float(np.max(ev_m2)), es_m2.motivo))

# ------------------------------------------------------------------ 5. guasti messi apposta (le prove li vedono?)
ver = AL._sposta_grossa
AL._sposta_grossa = lambda *a, **k: (0.0, 0.0)  # primo aggancio rotto
righe_vere, AL._con_le_righe = AL._con_le_righe, lambda *a, **k: AL.Esito()  # in tutti i guasti: senza la seconda strada, che li ripesca
es_g1 = AL.misura(foto(urt3, [], seed=11), foto(urt3, lav, seed=12), lav, BED, vecchia)
AL._sposta_grossa = ver
ev_g1 = errore_vero(es_g1.proposta, urt3, zona) if es_g1.proposta is not None else [99.0]
check("G1 guasto: primo aggancio rotto → P12 lo prende (niente proposta o errore oltre 0,5 mm)",
      not es_g1.ok or float(np.max(ev_g1)) > 0.5, (es_g1.ok, float(np.max(ev_g1))))
AL.PARI = 2.0  # il controllo della simmetria non scatta mai
es = AL.misura(foto(vera, [], seed=17), foto(vera, quad, seed=18), quad, BED, None)
AL.PARI = 0.9
check("G2 guasto: senza il controllo della simmetria il quadrato darebbe una proposta (Z4 lo vede)", es.ok,
      es.motivo)
vecchio_chiudi = AL._chiudi
AL._chiudi = lambda es_, prop, cc, agg, spi, celle, largo, n, *_a: vecchio_chiudi(es_, prop, 1.0, 1.0, 1.0, celle, largo, n)
es_g = AL.misura(prima, dopo, piu, BED, vecchia, teste=teste)
AL._chiudi = vecchio_chiudi
check("G3 guasto: fiducia che non guarda la sovrapposizione → la prova X7b lo prende (direbbe «alta»)",
      es_g.fiducia == "alta", es_g.fiducia)

vero_coperto = AL._coperto
AL._coperto = lambda libera0, scuro_r, chiaro_r, g, att_largo=None: libera0  # non riconosce testa e braccio
es_g4 = AL.misura(ab_a, ab_b, lav, BED, vecchia, teste=[(30.0, 40.0), (200.0, 180.0)])
AL._coperto = vero_coperto
ev_g4 = errore_vero(es_g4.proposta, urtata, zona) if es_g4.proposta is not None else [99.0]
check("G4 guasto: braccio e testa non riconosciuti → B1 lo prende (niente proposta, errore oltre 0,3 mm o parte "
      "coperta non detta)", (not es_g4.ok) or float(np.max(ev_g4)) > 0.3
      or not any("coprono" in a for a in es_g4.frasi()), (es_g4.ok, float(np.max(ev_g4)), es_g4.frasi()))

vera_luce = AL._luce
AL._luce = lambda a, b: (1.0, 0.0, 0)  # l'esposizione che cambia non viene compensata
es_g5 = AL.misura(ra2, rb2, ell, BED, vecchia, teste=[(42.0, 128.0), (10.0, 10.0)])
AL._luce = vera_luce
check("G5 guasto: esposizione non compensata → R4 lo prende (nessuna proposta)", not es_g5.ok,
      (es_g5.ok, es_g5.fiducia, es_g5.dati.get("coperto")))
vero_rumore = AL._rumore_a_blocchi
AL._luce = lambda a, b: (float(np.median(b)) / float(np.median(a)), 0.0, 0)  # luce pareggiata con le mediane…
AL._rumore_a_blocchi = lambda x, lato=32: np.full((4, 4), 1.4826 * float(np.median(np.abs(x - np.median(x)))),
                                                  np.float32)  # …e rumore preso da tutta la foto
es_g6 = AL.misura(ra, rb, ell, BED, vecchia, teste=[(42.0, 128.0), (10.0, 10.0)])
AL._rumore_a_blocchi = vero_rumore
AL._luce = vera_luce
check("G6 guasto: luce e rumore misurati su tutta la foto (com'era nella prova vera del 19/12) → R1 lo prende "
      "(nessuna proposta)", not es_g6.ok, (es_g6.ok, es_g6.fiducia, es_g6.dati.get("foto")))

AL.TRAMA = 1e6  # nessuno sfondo è «mosso»: i riflessi del nido d'ape contano contro, com'era nella seconda prova vera
es_g7 = AL.misura(ca, cb, sparso, BED, vecchia, teste=[(0.0, 0.0), (10.0, 10.0)])
AL.TRAMA = 15.0
check("G7 guasto: i riflessi del nido d'ape contati come segni non spiegati → R6 lo prende (nessuna proposta)",
      not es_g7.ok,
      (es_g7.ok, es_g7.fiducia, es_g7.spiegati))

AL._con_le_righe = righe_vere
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
sys.exit(0 if all(results) else 1)
