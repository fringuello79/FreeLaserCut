# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19: Autocalibrazione, prima fase — calibrazione grossolana della telecamera dall'alto guardando la
testa che si muove a laser spento (core/autocal_testa.py), e primo lavoro che la affina (core/autocal_lavori.py con
«grossolana»). Solo i conti, senza finestre.

Camera finta vera in tre dimensioni: la testa e il braccio sono scatole alte sul piano, quindi dalla camera appaiono
spostate come succede davvero (parallasse). Per ogni caso si misura l'errore contro la camera vera.

T  la testa si trova in ogni foto; modello grossolano; quanto sbaglia (centimetri) e che l'errore è «regolare»
   (tolti uno spostamento e una scala attorno al punto sotto la camera resta poco).
O  camera girata di 90/180/270 gradi, specchiata, inclinata: verso degli assi riconosciuto da solo.
L  il primo lavoro affina: proposta con errore ≤ 0,5 mm nella zona del lavoro (≤ 1 mm con la lente).
X  casi in cui si ferma e dice perché: camera sbagliata, camera sulla testa, piano visto solo in parte, qualcuno
   davanti in una foto, testa che non si distingue.
G  guasti messi apposta.
Uso: python tests/test_v2319_autocal_testa.py
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from freelasercut.core import autocal_lavori as AL  # noqa: E402
from freelasercut.core import autocal_testa as AT  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED = (400.0, 400.0)
W, H = 1920, 1080  # come la camera vera della prova del 19/12 (circa 2 pixel per mm)
TOP = 3.0  # pixel per mm del piano disegnato


class Camera3D:
    """Camera a foro stenopeico sopra il piano Z = 0, con una lente radiale facoltativa."""

    def __init__(self, sopra=(200.0, 200.0), alta=520.0, gira=0.0, inclina=0.0, specchia=False, f=1000.0, k=0.0):
        self.C = np.array([sopra[0], sopra[1], alta], float)
        self.f, self.k, self.specchia = float(f), float(k), specchia
        a, t = math.radians(gira), math.radians(inclina)
        # guarda in giù: asse x della foto = X del piano, asse y della foto = −Y del piano (Y+ in su nella foto)
        giu = np.array([[1.0, 0, 0], [0, -1.0, 0], [0, 0, -1.0]])
        rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])
        rx = np.array([[1.0, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
        self.R = rx @ rz @ giu
        self.c = np.array([W / 2.0, H / 2.0])
        self.fl = math.hypot(W / 2.0, H / 2.0)
        jj, ii = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        xd, yd = (jj - self.c[0]) / self.fl, (ii - self.c[1]) / self.fl
        g = 1 + self.k * (xd * xd + yd * yd)
        self.mx = (self.c[0] + xd * g * self.fl).astype(np.float32)
        self.my = (self.c[1] + yd * g * self.fl).astype(np.float32)
        b = np.float32([[0, 0], [BED[0], 0], [BED[0], BED[1]], [0, BED[1]]])
        self.Hp = cv2.getPerspectiveTransform(b, self.senza_lente(np.c_[b, np.zeros(4)]).astype(np.float32))

    def senza_lente(self, P):
        p = (np.atleast_2d(np.asarray(P, float)) - self.C) @ self.R.T
        u = self.f * p[:, :2] / p[:, 2:3]
        if self.specchia:
            u[:, 0] = -u[:, 0]
        return u + self.c

    def vera(self, bed_pts):
        """Pixel veri (con la lente) di punti del piano."""
        b = np.atleast_2d(np.asarray(bed_pts, float))
        u = self.senza_lente(np.c_[b, np.zeros(len(b))])
        xu = (u - self.c) / self.fl
        xd = xu.copy()
        for _ in range(40):
            xd = xu / (1 + self.k * (xd ** 2).sum(axis=1, keepdims=True))
        return self.c + xd * self.fl

    def scatola(self, img, x0, x1, y0, y1, z0, z1, colore):
        angoli = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
        hull = cv2.convexHull(np.round(self.senza_lente(angoli)).astype(np.int32))
        cv2.fillConvexPoly(img, hull, colore, cv2.LINE_AA)

    def foto(self, testa, piano, seed=0, luce=1.0, braccio=True, alta=(15.0, 75.0), colore=38.0, intruso=None):
        """piano: immagine del piano visto da sopra (TOP px/mm, riga 0 = Y 0). testa: (x, y) del punto del laser."""
        S = np.array([[1 / TOP, 0, 0], [0, 1 / TOP, 0], [0, 0, 1.0]])
        img = cv2.warpPerspective(piano, self.Hp @ S, (W, H), flags=cv2.INTER_LINEAR, borderValue=55.0)
        x, y = testa
        if braccio:
            self.scatola(img, -30, BED[0] + 30, y + 22, y + 46, 40, 68, 150.0)
        self.scatola(img, x - 25, x + 25, y - 10, y + 45, alta[0], alta[1], colore)
        if intruso is not None:
            cv2.circle(img, intruso, 230, 90.0, -1, cv2.LINE_AA)
        img = cv2.remap(img, self.mx, self.my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=55.0)
        out = np.clip(img * luce + np.random.default_rng(seed).normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
        return cv2.merge([out, out, out])


def piano_vuoto(colore=205.0, nido=False):
    th, tw = int(BED[1] * TOP), int(BED[0] * TOP)
    if nido:
        q = np.random.default_rng(7).uniform(8, 70, (th // 15 + 1, tw // 15 + 1)).astype(np.float32)
        return cv2.resize(q, None, fx=15, fy=15, interpolation=cv2.INTER_NEAREST)[:th, :tw].copy()
    p = np.full((th, tw), colore, np.float32)
    for y in range(0, th, 40):  # venature leggere: un piano del tutto liscio non esiste
        cv2.line(p, (0, y), (tw, y + 9), colore - 9, 2)
    return p


def incidi(piano, tratti, segno=70.0):
    p = piano.copy()
    for xa, ya, xb, yb in tratti:
        cv2.line(p, (int(round(xa * TOP * 16)), int(round(ya * TOP * 16))),
                 (int(round(xb * TOP * 16)), int(round(yb * TOP * 16))), segno, 2, cv2.LINE_AA, 4)
    return p


def giro(cam, piano, box=(15.0, 15.0, 385.0, 385.0), seed=1, **kw):
    punti, n_col = AT.griglia(box)
    return punti, n_col, [cam.foto(p, piano, seed=seed + i, **kw) for i, p in enumerate(punti)]


def errore(mod, cam, pts):
    return np.hypot(*(mod.img_to_bed(cam.vera(pts)) - pts).T)


def rete(x0, y0, x1, y1, n=7):
    return np.array([(x, y) for x in np.linspace(x0, x1, n) for y in np.linspace(y0, y1, n)])


def rett(x, y, w, h):
    return [(x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)]


def cerchio(cx, cy, r, n=72):
    a = np.linspace(0, 2 * math.pi, n + 1)
    return [(cx + r * math.cos(a[i]), cy + r * math.sin(a[i]), cx + r * math.cos(a[i + 1]),
             cy + r * math.sin(a[i + 1])) for i in range(n)]


TUTTO = rete(30, 30, 370, 370)
VUOTO = piano_vuoto()

# ------------------------------------------------------------------ T: la testa, il modello grossolano
pt0, nc0 = AT.griglia((15.0, 15.0, 385.0, 385.0))
check("T0 griglia a righe: 25 punti, 5 per riga, Y costante dentro ogni riga, a serpentina, tutti nel riquadro",
      len(pt0) == 25 and nc0 == 5 and all(len({p[1] for p in pt0[r:r + 5]}) == 1 for r in range(0, 25, 5))
      and pt0[4][0] == pt0[5][0] and all(15 <= x <= 385 and 15 <= y <= 385 for x, y in pt0))
stretto, ncs = AT.griglia((10.0, 10.0, 125.0, 135.0))
check("T0b piano piccolo (115 × 125 mm): meno punti, mai meno di 3 per riga e di 2 righe", ncs == 3
      and len(stretto) >= 6 and len(stretto) % 3 == 0, (ncs, len(stretto)))

dritta = Camera3D()
punti, n_col, foto = giro(dritta, VUOTO)
trovate = AT.teste(foto, n_col)
# il centro vero del corpo della testa, a metà altezza, visto dalla camera
attese = [dritta.vera([[0, 0]]) * 0 + dritta.senza_lente([[x, y + 17.5, 45.0]]) for x, y in punti]
dist = [math.dist(t, a[0]) for t, a in zip(trovate, attese) if t is not None]
check("T1 la testa è trovata in tutte e 25 le foto, entro 60 pixel (3 cm) dal centro vero del suo corpo (con il "
      "braccio che attraversa la foto e si sposta a ogni riga)", all(t is not None for t in trovate)
      and max(dist) <= 60.0,
      (sum(t is not None for t in trovate), max(dist) if dist else None))
es = AT.calibra(punti, foto, n_col, BED, (W, H))
e0 = errore(es.modello, dritta, TUTTO) if es.ok else np.array([999.0])
check("T2 modello grossolano pronto: tutti i punti usati, tornano fra loro entro 6 mm", es.ok and es.viste == 25
      and es.rms_mm <= 6.0, (es.ok, es.motivo, es.viste, es.rms_mm))
check("T3 è davvero grossolano (sul piano sbaglia da 1 a 8 cm): non va usato da solo per posizionare",
      10.0 <= float(e0.max()) <= 80.0, (float(e0.mean()), float(e0.max())))
# l'errore è regolare: la calibrazione vera sta nella famiglia «scala attorno al nadir + spostamento»
meglio = 999.0
for k in np.arange(0.0, AT.SCALA_MAX + 1e-9, 0.01):
    Wk = AT.scala_attorno(es.nadir, k)
    q = cv2.perspectiveTransform(TUTTO.reshape(-1, 1, 2), np.linalg.inv(Wk)).reshape(-1, 2)  # dove li mette la scala
    d = es.modello.img_to_bed(dritta.vera(TUTTO))  # dove il modello grossolano vede i punti veri
    r = cv2.perspectiveTransform(d.reshape(-1, 1, 2), np.linalg.inv(Wk)).reshape(-1, 2) - TUTTO
    r = r - r.mean(axis=0)
    meglio = min(meglio, float(np.hypot(*r.T).max()))
check("T4 l'errore è regolare: tolti uno spostamento e una scala attorno al punto sotto la camera resta al più "
      "1 cm su tutto il piano", meglio <= 10.0, meglio)
check("T5 punto sotto la camera stimato entro 6 cm da quello vero (200, 200)", math.dist(es.nadir, (200, 200)) <= 60,
      es.nadir)
check("T6 camera dritta: X+ verso destra nella foto, non specchiata", abs(es.gradi) <= 8 and not es.specchiata,
      (es.gradi, es.specchiata))
x_ = es.extra()
check("T7 nel file della calibrazione: metodo «testa», segno «grossolana» con il nadir", x_["method"] == "testa"
      and len(x_["grossolana"]["nadir"]) == 2 and x_["grossolana"]["scala_max"] == AT.SCALA_MAX)

# ------------------------------------------------------------------ O: camera messa «senza badare»
for nome, cam, gradi, specchio in (("girata di 90°", Camera3D(gira=90), 90, False),
                                   ("girata di 180°", Camera3D(gira=180), 180, False),
                                   ("girata di 270°", Camera3D(gira=270), -90, False),
                                   ("specchiata", Camera3D(specchia=True), 180, True),
                                   ("inclinata di 18° e girata di 30°", Camera3D(gira=30, inclina=18, alta=560), 30,
                                    False)):
    p_, n_, f_ = giro(cam, VUOTO, seed=40)
    e_ = AT.calibra(p_, f_, n_, BED, (W, H))
    err = errore(e_.modello, cam, TUTTO) if e_.ok else np.array([999.0])
    ang = abs((e_.gradi - gradi + 180) % 360 - 180)
    check(f"O camera {nome}: modello pronto, verso degli assi riconosciuto, errore da grossolana (≤ 10 cm)",
          e_.ok and ang <= 14 and e_.specchiata == specchio and float(err.max()) <= 100.0,
          (e_.ok, e_.motivo, e_.gradi, e_.specchiata, float(err.max())))

# ------------------------------------------------------------------ L: il primo lavoro affina
lavoro = rett(150, 160, 110, 70) + rett(165, 175, 30, 30) + cerchio(225, 205, 14)
zona = rete(150, 160, 260, 230, 6)


def affina(cam, es_, seed=70, grossolana=True, luce_dopo=1.0, segno=70.0):
    a = cam.foto((12.0, 12.0), VUOTO, seed=seed)
    b = cam.foto((12.0, 12.0), incidi(VUOTO, lavoro, segno), seed=seed + 1, luce=luce_dopo)
    g = es_.extra()["grossolana"] if grossolana else None
    return AL.misura(a, b, lavoro, BED, es_.modello, teste=[(12.0, 12.0), (12.0, 12.0)], grossolana=g)


r1 = affina(dritta, es)
ev = errore(r1.proposta, dritta, zona) if r1.proposta is not None else np.array([99.0])
check("L1 camera dritta, primo lavoro dopo la calibrazione grossolana: proposta, errore ≤ 0,6 mm (un pixel e poco "
      "più) nella zona del lavoro (prima sbagliava di centimetri)", r1.ok and float(ev.max()) <= 0.6 and float(errore(
          es.modello, dritta, zona).max()) >= 8.0, (r1.ok, r1.motivo, r1.fiducia, float(ev.max()), r1.dati))
check("L2 …la scala trovata è scritta nei dati, e niente avviso «pezzo spostato» (lo scarto grande qui è atteso)",
      r1.dati.get("scala") is not None and not any("spostato" in a for a in r1.frasi()), (r1.dati, r1.frasi()))
inc = Camera3D(gira=30, inclina=18, alta=560)
p_, n_, f_ = giro(inc, VUOTO, seed=90)
es_i = AT.calibra(p_, f_, n_, BED, (W, H))
r2 = affina(inc, es_i, seed=75)
ev2 = errore(r2.proposta, inc, zona) if r2.proposta is not None else np.array([99.0])
check("L3 camera inclinata e girata: proposta, errore ≤ 0,6 mm nella zona del lavoro", r2.ok
      and float(ev2.max()) <= 0.6, (r2.ok, r2.motivo, r2.fiducia, float(ev2.max()), r2.dati))
lente = Camera3D(k=0.07)
p_, n_, f_ = giro(lente, VUOTO, seed=110)
es_l = AT.calibra(p_, f_, n_, BED, (W, H))
r3 = affina(lente, es_l, seed=80)
ev3 = errore(r3.proposta, lente, zona) if r3.proposta is not None else np.array([99.0])
check("L4 camera con la lente (non corretta dalla prima fase): proposta, errore ≤ 1 mm nella zona del lavoro",
      es_l.ok and r3.ok and float(ev3.max()) <= 1.0, (es_l.ok, es_l.motivo, r3.ok, r3.motivo, float(ev3.max())))
bassa = Camera3D(alta=430.0, f=760.0)  # testa alta rispetto alla camera: scala del 16 % circa
p_, n_, f_ = giro(bassa, VUOTO, seed=130, alta=(20.0, 90.0))
es_b = AT.calibra(p_, f_, n_, BED, (W, H))
r4 = affina(bassa, es_b, seed=85)
ev4 = errore(r4.proposta, bassa, zona) if r4.proposta is not None else np.array([99.0])
check("L5 camera bassa e testa alta (parallasse forte, solo 1,8 pixel per mm): proposta, errore ≤ 1 mm (2 pixel) "
      "nella zona del lavoro", es_b.ok and r4.ok and float(ev4.max()) <= 1.0,
      (es_b.ok, r4.ok, r4.motivo, float(ev4.max()), r4.dati.get("scala")))
grande = rett(60, 70, 290, 250) + rett(90, 100, 60, 40) + cerchio(270, 240, 35) + cerchio(140, 250, 18)
zona_g = rete(60, 70, 350, 320, 7)


def affina_grande(cam, es_, seed):
    a = cam.foto((12.0, 12.0), VUOTO, seed=seed)
    b = cam.foto((12.0, 12.0), incidi(VUOTO, grande), seed=seed + 1)
    return AL.misura(a, b, grande, BED, es_.modello, teste=[(12.0, 12.0), (12.0, 12.0)],
                     grossolana=es_.extra()["grossolana"])


r7 = affina_grande(bassa, es_b, 140)
ev7 = errore(r7.proposta, bassa, zona_g) if r7.proposta is not None else np.array([99.0])
check("L7 lavoro grande (290 × 250 mm) con parallasse forte: proposta, errore ≤ 0,6 mm su tutta la zona del lavoro",
      r7.ok and float(ev7.max()) <= 0.6, (r7.ok, r7.motivo, r7.fiducia, float(ev7.max()), r7.dati.get("scala")))
r5 = affina(dritta, es, seed=95, grossolana=False)
ev5 = errore(r5.proposta, dritta, zona) if r5.proposta is not None else np.array([99.0])
check("L6 la stessa misura senza dire che la partenza è grossolana: o nessuna proposta o una proposta giusta, mai "
      "una sbagliata con fiducia alta", (not r5.ok) or float(ev5.max()) <= 0.5 or r5.fiducia != "alta",
      (r5.ok, r5.fiducia, float(ev5.max())))

# ------------------------------------------------------------------ X: si ferma e dice perché
ferma = [dritta.foto((12.0, 12.0), VUOTO, seed=200 + i) for i in range(25)]
ex = AT.calibra(punti, ferma, n_col, BED, (W, H))
check("X1 camera sbagliata (la testa si muove ma la foto non cambia): niente modello, lo dice", not ex.ok
      and ex.modello is None and "non cambia niente" in ex.motivo, ex.motivo)
NIDO = piano_vuoto(nido=True)
sulla_testa = [Camera3D(sopra=p, alta=220.0, f=700.0).foto((-900.0, -900.0), NIDO, seed=300 + i, braccio=False)
               for i, p in enumerate(punti)]  # la camera viaggia con la testa sopra un piano non uniforme
ex = AT.calibra(punti, sulla_testa, n_col, BED, (W, H))
check("X2 camera montata sulla testa (cambia tutta la foto): niente modello, lo dice", not ex.ok
      and "cambia tutta la foto" in ex.motivo, ex.motivo)
vicina = Camera3D(alta=240.0, sopra=(120.0, 120.0))  # vede solo un angolo del piano
p_, n_, f_ = giro(vicina, VUOTO, seed=150)
ex = AT.calibra(p_, f_, n_, BED, (W, H))
check("X3 camera troppo vicina (vede solo un angolo del piano): o niente modello con il motivo, o un modello che "
      "dichiara la zona vista e avvisa, mai «tutto il piano»", (not ex.ok and ex.motivo) or (
          ex.ok and ex.viste < 25 and ex.zona is not None and ex.zona[2] * ex.zona[3] < 0.9 * BED[0] * BED[1]
          and any("fuori da quella zona" in a[0] for a in ex.avvisi)), (ex.ok, ex.motivo, ex.viste, ex.zona))
# prova sul B1 del 20/12: nelle prime due righe la testa è fuori dalla foto. Il modello c'è, dice la zona e avvisa, ma
# la foto sotto il piano non si taglia alla striscia dove la testa è stata vista
meta = [dritta.foto((-600.0, -600.0), VUOTO, seed=300 + i) if i < 2 * n_col else f for i, f in enumerate(foto)]
ex = AT.calibra(punti, meta, n_col, BED, (W, H))
if ex.ok:
    rad = ex.modello.rectify(np.clip(meta[0], 0, 255).astype(np.uint8), 1.0)
    zx, zy, zw, zh = ex.zona
    fuori = np.ones(rad.shape[:2], bool)
    fuori[int(BED[1] - zy - zh):int(BED[1] - zy), int(zx):int(zx + zw)] = False
    sfondo = np.all(rad == np.array([34, 26, 15], np.uint8), axis=-1) if rad.ndim == 3 else (rad == 34)
    vista_fuori = float((~sfondo & fuori).sum()) / max(1.0, float(fuori.sum()))
else:
    vista_fuori = -1.0
check("X3b testa vista solo in una parte del piano: modello con la zona e l'avviso, e la foto raddrizzata NON è "
      "ritagliata a quella zona (fuori si vede ancora ciò che la camera inquadra)", ex.ok and ex.viste <= 15
      and ex.modello.valid is None and ex.zona[3] < 0.75 * BED[1] and vista_fuori > 0.5
      and any("fuori da quella zona" in a_[0] for a_ in ex.avvisi), (ex.ok, ex.motivo, ex.viste, ex.zona, vista_fuori))
con_uno = [f.copy() for f in foto]
con_uno[7] = dritta.foto(punti[7], VUOTO, seed=8, intruso=(960, 540))
ex = AT.calibra(punti, con_uno, n_col, BED, (W, H))
e_x = errore(ex.modello, dritta, TUTTO) if ex.ok else np.array([999.0])
check("X4 in una foto passa qualcuno davanti alla camera: quel punto si scarta, il modello resta come senza",
      ex.ok and ex.viste >= es.viste - 2 and abs(float(e_x.max()) - float(e0.max())) <= 6.0,
      (ex.ok, ex.motivo, ex.viste, float(e_x.max()), float(e0.max())))
p_, n_, f_ = giro(dritta, NIDO, seed=170, colore=30.0, braccio=False)
ex = AT.calibra(p_, f_, n_, BED, (W, H))
e_n = errore(ex.modello, dritta, TUTTO) if ex.ok else np.array([0.0])
check("X5 testa nera su nido d'ape nero: o niente modello con il consiglio (più luce, foglio chiaro), o un modello "
      "ancora da grossolana (≤ 10 cm)", (not ex.ok and ("luce" in ex.motivo or "non cambia" in ex.motivo))
      or (ex.ok and float(e_n.max()) <= 100.0), (ex.ok, ex.motivo, ex.viste, float(e_n.max())))
ex = AT.calibra(punti[:4], foto[:4], n_col, BED, (W, H))
check("X6 poche foto: niente modello", not ex.ok and ex.modello is None, ex.motivo)
ex = AT.calibra(punti, [np.zeros((10, 10, 3), np.uint8)] * 3 + foto[3:], n_col, BED, (W, H))
check("X7 foto rovinate in mezzo: nessun errore al programma, niente modello o modello con i punti buoni",
      ex is not None and (not ex.ok or ex.viste >= AT.MIN_PUNTI), (ex.ok, ex.motivo))

# ------------------------------------------------------------------ G: guasti messi apposta
righe_vere, AL._con_le_righe = AL._con_le_righe, lambda *a, **k: AL.Esito()  # senza la seconda strada, che li ripesca
vere_teste = AT.teste


def teste_guaste(foto_, n_col_):  # lo sfondo preso da tutte le foto insieme: il braccio non si toglie più
    return vere_teste(foto_, len(foto_))


AT.teste = teste_guaste
eg = AT.calibra(punti, foto, n_col, BED, (W, H))
AT.teste = vere_teste
tg = teste_guaste(foto, n_col)
dg = [math.dist(t, a[0]) for t, a in zip(tg, attese) if t is not None]
check("G1 guasto: sfondo unico per tutte le foto (il braccio resta nella differenza) → T1 lo prende (teste perse o "
      "lontane più di 25 pixel)", sum(t is not None for t in tg) < 25 or max(dg) > 25.0,
      (sum(t is not None for t in tg), max(dg) if dg else None, eg.ok))
vecchio_passo = AL.PASSO_SCALA
AL.PASSO_SCALA = 9.0  # la scala non si cerca più (si prova solo zero)
rg = affina_grande(bassa, es_b, 140)
AL.PASSO_SCALA = vecchio_passo
evg = errore(rg.proposta, bassa, zona_g) if rg.proposta is not None else np.array([99.0])
check("G2 guasto: scala non cercata → L7 lo prende (nessuna proposta, o errore oltre 0,6 mm)",
      (not rg.ok) or float(evg.max()) > 0.6, (rg.ok, float(evg.max()), rg.dati.get("scala")))
vecchio_max = AL.SPOSTA_GROSSA_MM
rv = affina_grande(inc, es_i, 160)
evv = errore(rv.proposta, inc, zona_g) if rv.proposta is not None else np.array([99.0])
check("L8 camera inclinata e girata, lavoro grande: proposta, errore ≤ 0,6 mm", rv.ok and float(evv.max()) <= 0.6,
      (rv.ok, rv.motivo, float(evv.max()), rv.dati.get("scala")))
a_ = bassa.foto((12.0, 12.0), VUOTO, seed=140)
b_ = bassa.foto((12.0, 12.0), incidi(VUOTO, grande), seed=141)
rg = AL.misura(a_, b_, grande, BED, es_b.modello, teste=[(12.0, 12.0), (12.0, 12.0)])  # senza dire «grossolana»
evg = errore(rg.proposta, bassa, zona_g) if rg.proposta is not None else np.array([99.0])
check("G3 guasto: il primo lavoro dopo la calibrazione grossolana misurato come una camera urtata (senza cercare "
      "lontano né la scala) → L7 lo prende (nessuna proposta, o errore oltre 0,6 mm)",
      (not rg.ok) or float(evg.max()) > 0.6, (rg.ok, rg.fiducia, float(evg.max())))


# ------------------------------------------------------------------ B: bordi toccati (finecorsa nel giro)
from types import SimpleNamespace  # noqa: E402

from freelasercut import head_camera as hc  # noqa: E402

pb = SimpleNamespace(bed_x=400.0, bed_y=300.0, bordi_toccati={})
check("B1 testa che va a sinistra e tocca a x=14: lato sinistro", hc.impara_bordo(pb, (14.0, 150.0), (-80.0, 0.0)) == "x0"
      and pb.bordi_toccati == {"x0": 14.0}, pb.bordi_toccati)
check("B2 testa che va indietro (y cresce) e tocca a y=290: lato dietro",
      hc.impara_bordo(pb, (200.0, 290.0), (0.0, 50.0)) == "y1" and pb.bordi_toccati.get("y1") == 290.0, pb.bordi_toccati)
check("B3 un secondo tocco meno dentro non allarga il bordo già imparato",
      hc.impara_bordo(pb, (9.0, 150.0), (-30.0, 0.0)) == "x0" and pb.bordi_toccati["x0"] == 14.0, pb.bordi_toccati)
check("B4 tocco a metà piano (posizione persa, non corsa): niente annotato",
      hc.impara_bordo(pb, (200.0, 150.0), (-30.0, 0.0)) == "" and pb.bordi_toccati["x0"] == 14.0, pb.bordi_toccati)
check("B5 senza verso (primo spostamento): il bordo più vicino",
      hc.impara_bordo(SimpleNamespace(bed_x=400.0, bed_y=300.0, bordi_toccati={}), (395.0, 150.0), (0, 0)) == "x1")
check("B6 dati sbagliati: niente, senza errori", hc.impara_bordo(pb, ("a", None), (1, 0)) == ""
      and hc.impara_bordo(pb, (float("nan"), 3.0), (1, 0)) == "")
bx = hc.bordi_imparati(pb, (0.0, 0.0, 400.0, 300.0))
check("B7 la zona dei movimenti automatici esclude i bordi toccati (+3 mm)", bx == (17.0, 0.0, 400.0, 287.0), bx)
check("B8 bordi che lascerebbero zero spazio: si torna al piano intero",
      hc.bordi_imparati(SimpleNamespace(bordi_toccati={"x0": 300.0, "x1": 100.0}), (0.0, 0.0, 400.0, 300.0))
      == (0.0, 0.0, 400.0, 300.0))
# ------------------------------------------------------------------ E: camera fissa vicina, esposizione automatica (B1, 19/12)
# Sul B1 di Ale la camera fissa veniva presa per una camera sulla testa: la camera regola da sola la luce quando la
# testa scura si sposta, e il vecchio controllo (fatto per primo, 6 % di pixel cambiati) bloccava tutto.


def quota_vecchia(foto_, n_col_):  # il controllo della 0.23.19 prima della correzione, per mostrare il caso
    q = []
    for r in range(0, len(foto_), n_col_):
        rg = [AT._grigio(f) for f in foto_[r:r + n_col_]]
        sf = np.median(np.stack(rg), axis=0)
        q += [float((np.abs(g - sf) > AT.PICCO_MIN).mean()) for g in rg]
    return float(np.median(q))


def giro_b1(cam, piano, luce=0.0, vibra=0.0, seed=7, lampo=None):
    pts_, n_ = AT.griglia((15.0, 15.0, 385.0, 385.0))
    rng = np.random.default_rng(seed)
    out = []
    for k_, p_ in enumerate(pts_):
        f = cam.foto(p_, piano, seed=seed * 100 + k_, luce=float(rng.uniform(1 - luce, 1 + luce)))
        if vibra:
            M = np.float32([[1, 0, rng.uniform(-vibra, vibra)], [0, 1, rng.uniform(-vibra, vibra)]])
            f = cv2.warpAffine(f, M, (f.shape[1], f.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        if lampo is not None and k_ == lampo:
            f = np.clip(f.astype(np.float32) * 1.8, 0, 255).astype(np.uint8)
        out.append(f)
    return pts_, n_, out


b1 = Camera3D(alta=350.0)
pts_e, n_e, f_e = giro_b1(b1, VUOTO)
e_base = AT.calibra(pts_e, f_e, n_e, BED, (W, H))
err_base = errore(e_base.modello, b1, TUTTO) if e_base.ok else np.array([999.0])
pts_e, n_e, f_ev = giro_b1(b1, VUOTO, luce=0.2, vibra=1.0)
e_v = AT.calibra(pts_e, f_ev, n_e, BED, (W, H))
err_v = errore(e_v.modello, b1, TUTTO) if e_v.ok else np.array([999.0])
check("E1 il caso del B1 si riproduce: con luce ±20 % e un pixel di vibrazione il vecchio controllo superava il 6 %",
      quota_vecchia(f_ev, n_e) > 0.06, quota_vecchia(f_ev, n_e))
check("E2 stesso giro con la correzione: calibrazione fatta, non «cambia tutta la foto»",
      e_v.ok and "cambia tutta" not in e_v.motivo and e_v.viste >= AT.MIN_PUNTI, (e_v.ok, e_v.motivo, e_v.viste))
check("E3 la luce che cambia non peggiora il modello: scarto massimo entro 10 mm da quello senza",
      abs(float(err_v.max()) - float(err_base.max())) <= 10.0, (float(err_v.max()), float(err_base.max())))
check("E4 la parte di foto che cambia è misurata, sotto la soglia, e finisce nell'esito",
      e_v.cambia is not None and 0.0 < e_v.cambia < AT.CAMBIA_TUTTO, e_v.cambia)
pts_e, n_e, f_el = giro_b1(b1, VUOTO, luce=0.1, lampo=12)
e_l = AT.calibra(pts_e, f_el, n_e, BED, (W, H))
check("E5 guasto: una foto con un lampo (luce ×1,8): calibrazione fatta lo stesso", e_l.ok and e_l.viste >= AT.MIN_PUNTI,
      (e_l.ok, e_l.motivo, e_l.viste))
ferma_v = [np.clip(f.astype(np.float32) * (0.8 + 0.4 * ((i * 7) % 5) / 4), 0, 255).astype(np.uint8)
           for i, f in enumerate([dritta.foto((12.0, 12.0), VUOTO, seed=600 + i) for i in range(25)])]
ex = AT.calibra(punti, ferma_v, n_col, BED, (W, H))
check("E6 guasto: camera sbagliata con la luce che cambia: niente modello, e non dice «camera sulla testa»",
      not ex.ok and ex.modello is None and "cambia tutta" not in ex.motivo, ex.motivo)
check("E7 la camera sulla testa resta riconosciuta (X2) anche con la soglia nuova",
      AT.quota_cambia(sulla_testa, n_col) > AT.CAMBIA_TUTTO, AT.quota_cambia(sulla_testa, n_col))

# ------------------------------------------------------------------ V: cavi attaccati alla testa (B1 del 20/12)
# Sul B1 vero la macchia «testa» comprendeva la guaina nera e il cavo bianco, che cambiano forma a ogni punto: due giri
# di fila davano calibrazioni diverse di 21 mm in media (fino a 62). Qui: stessa camera, due giri con cavi diversi


def con_cavi(cam, p, piano, seme, luce=1.0):
    img = cam.foto(p, piano, seed=seme, luce=luce)[:, :, 0].copy()
    rng = np.random.default_rng(1000 + seme)
    u0 = cam.senza_lente([[p[0], p[1] + 18.0, 75.0]])[0]
    # cavo bianco dalla testa a un punto fisso del telaio, con la pancia che cambia
    fisso = np.array([W * 0.96, H * 0.55])
    mezzo = (u0 + fisso) / 2 + rng.uniform(-160, 160, 2)
    t = np.linspace(0, 1, 40)[:, None]
    curva = (1 - t) ** 2 * u0 + 2 * (1 - t) * t * mezzo + t ** 2 * fisso
    cv2.polylines(img, [np.round(curva).astype(np.int32)], False, 240, 12, cv2.LINE_AA)
    # guaina nera: un'ansa che esce dalla testa in una direzione a caso
    ang = rng.uniform(0, 2 * math.pi)
    lung = rng.uniform(120, 260)
    fuori = u0 + lung * np.array([math.cos(ang), math.sin(ang)])
    lato = u0 + 0.6 * lung * np.array([math.cos(ang + 0.9), math.sin(ang + 0.9)])
    ansa = (1 - t) ** 2 * u0 + 2 * (1 - t) * t * fuori + t ** 2 * lato
    cv2.polylines(img, [np.round(ansa).astype(np.int32)], False, 22, 26, cv2.LINE_AA)
    return cv2.merge([img, img, img])


def giro_cavi(seme):
    return [con_cavi(dritta, p_, VUOTO, seme + i) for i, p_ in enumerate(punti)]


def fra_due(m1, m2):
    px = dritta.vera(TUTTO)
    return np.hypot(*(m1.img_to_bed(px) - m2.img_to_bed(px)).T)


ca, cb = AT.calibra(punti, giro_cavi(2000), n_col, BED, (W, H)), AT.calibra(punti, giro_cavi(3000), n_col, BED, (W, H))
d_ab = fra_due(ca.modello, cb.modello) if ca.ok and cb.ok else np.array([999.0])
e_ca = errore(ca.modello, dritta, TUTTO) if ca.ok else np.array([999.0])
check("V1 testa con guaina e cavo che cambiano forma: due giri di fila danno la stessa calibrazione (media ≤ 4 mm, "
      "massimo ≤ 10 mm su tutto il piano) e la testa si vede in quasi tutti i punti", ca.ok and cb.ok
      and float(d_ab.mean()) <= 4.0 and float(d_ab.max()) <= 10.0 and min(ca.viste, cb.viste) >= 20,
      (ca.ok, cb.ok, float(d_ab.mean()), float(d_ab.max()), ca.viste, cb.viste))
check("V2 …e i cavi non la peggiorano rispetto alla testa nuda (errore massimo entro 15 mm da quello senza cavi)",
      abs(float(e_ca.max()) - float(e0.max())) <= 15.0, (float(e_ca.max()), float(e0.max())))
vero_sottile = AT.SOTTILE
AT.SOTTILE = 0.0  # guasto: i cavi restano nella macchia
ga, gb = AT.calibra(punti, giro_cavi(2000), n_col, BED, (W, H)), AT.calibra(punti, giro_cavi(3000), n_col, BED, (W, H))
AT.SOTTILE = vero_sottile
d_g = fra_due(ga.modello, gb.modello) if ga.ok and gb.ok else np.array([999.0])
check("V3 guasto: senza togliere le parti sottili i due giri non sono più d'accordo (almeno il doppio di V1)",
      float(d_g.max()) >= 2.0 * float(d_ab.max()) and float(d_g.max()) > 10.0,
      (float(d_g.mean()), float(d_g.max()), float(d_ab.mean()), float(d_ab.max())))

# ------------------------------------------------------------------ P: la testa è tornata dov'era? (B1 del 20/12)
# Sul B1 vero l'asse X perdeva 15 mm a ogni giro, senza allarmi: il lavoro dopo era inciso fuori posto e la testa
# finiva contro il finecorsa. Il giro fotografa la testa nel punto di mezzo prima e dopo
kc = AT.centrale(punti)
check("P0 il punto di controllo è quello di mezzo della griglia", punti[kc] == punti[len(punti) // 2]
      or math.dist(punti[kc], (200.0, 200.0)) <= 1.0, punti[kc])
f_cavi = giro_cavi(4000)
prima_c = con_cavi(dritta, punti[kc], VUOTO, 4500)
ep = AT.controlla_ritorno(AT.calibra(punti, f_cavi, n_col, BED, (W, H)), f_cavi, n_col, kc, prima_c,
                          con_cavi(dritta, punti[kc], VUOTO, 4600))
check("P1 testa tornata nello stesso punto (cavi messi diversamente nelle due foto): nessun allarme, la calibrazione "
      "resta (scarto sotto la soglia, oppure «non si può dire»)", ep.ok and ep.modello is not None
      and (ep.persa_mm is None or ep.persa_mm <= 0.6 * AT.PERSA_MM), (ep.ok, ep.persa_mm))
# giro in cui dalla seconda riga la testa vera è 15 mm più a sinistra di dove crede la scheda
f_persa = [con_cavi(dritta, (p_[0] - (15.0 if i >= n_col else 0.0), p_[1]), VUOTO, 5000 + i)
           for i, p_ in enumerate(punti)]
dopo_persa = con_cavi(dritta, (punti[kc][0] - 15.0, punti[kc][1]), VUOTO, 5600)
el = AT.controlla_ritorno(AT.calibra(punti, f_persa, n_col, BED, (W, H)), f_persa, n_col, kc, prima_c, dopo_persa)
check("P2 guasto: 15 mm persi in X durante il giro: misurati (15 ± 5 mm), niente modello, il motivo lo dice con i "
      "millimetri", not el.ok and el.modello is None and el.persa_mm is not None and abs(el.persa_mm - 15.0) <= 5.0
      and "perso la posizione" in el.motivo and el.valori == (int(round(el.persa_mm)),),
      (el.ok, el.persa_mm, el.motivo[:60], el.valori))
fuori_f = dritta.foto((-900.0, punti[kc][1]), VUOTO, seed=5700)  # stessa riga, testa fuori dalla foto
en = AT.controlla_ritorno(AT.calibra(punti, f_cavi, n_col, BED, (W, H)), f_cavi, n_col, kc, fuori_f, fuori_f)
check("P3 testa non vista nelle foto di controllo: non si può dire, la calibrazione resta e non esce un falso allarme",
      en.ok and en.persa_mm is None, (en.ok, en.persa_mm))
vera_soglia = AT.PERSA_MM
AT.PERSA_MM = 1e9  # guasto: controllo spento
eg = AT.controlla_ritorno(AT.calibra(punti, f_persa, n_col, BED, (W, H)), f_persa, n_col, kc, prima_c, dopo_persa)
AT.PERSA_MM = vera_soglia
check("P4 guasto: senza il controllo lo stesso giro darebbe una calibrazione «riuscita» con i punti spostati",
      eg.ok and eg.modello is not None, (eg.ok, eg.motivo))

# ------------------------------------------------------------------ Q: i cavi sopra la testa non sono uno spostamento
# B1 del 20/12 sera: tre giri di fila scartati con «la testa è circa 18 mm più in là», ma la testa era tornata
# dov'era (4 mm misurati sulle parti rigide): fra le due foto la guaina nera e un cavo si erano messi in modo diverso
# sopra la testa, e la sagoma cambiava baricentro. Foto finte fatte come quelle: testa con disegno (viti, scritte),
# cavi spessi che le passano sopra in modo diverso a ogni foto
_rq = np.random.default_rng(77)
_DISEGNO = cv2.GaussianBlur((_rq.random((150, 190)) * 255).astype(np.float32), (0, 0), 2.5)
_DISEGNO = np.clip(40 + (_DISEGNO - _DISEGNO.mean()) * 6.0 + 60, 0, 255).astype(np.uint8)


def foto_q(x, y, seme, cavi=True):
    """Foto 1280 × 720: cartone chiaro, testa con disegno con l'angolo in (x, y), cavi neri spessi messi a caso."""
    r = np.random.default_rng(seme)
    f = np.full((720, 1280), 185, np.uint8)
    f[y:y + 150, x:x + 190] = _DISEGNO
    if cavi:
        for _ in range(2):
            pts = np.array([[x + r.integers(-120, 60), y + r.integers(-40, 190)],
                            [x + r.integers(20, 170), y + r.integers(-60, 60)],
                            [x + r.integers(60, 260), y + r.integers(40, 210)],
                            [x + r.integers(150, 330), y + r.integers(120, 260)]], np.int32)
            cv2.polylines(f, [pts], False, 15, int(r.integers(14, 22)), cv2.LINE_AA)
    f = np.clip(f.astype(np.float32) + r.normal(0, 2.0, f.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)


riga_q = [foto_q(120 + 210 * i, 280, 900 + i) for i in range(5)]
prima_q = foto_q(540, 280, 950)


def rig_q(dx, dy, seme):
    r_ = AT._rigido(riga_q, 5, 2, prima_q, foto_q(540 + dx, 280 + dy, seme))
    return None if r_ is None else r_[0]


fermi = [rig_q(0, 0, 960 + i) for i in range(6)]
check("Q1 testa ferma, cavi messi in sei modi diversi sopra: le parti rigide dicono «ferma» (entro 1,5 px) tutte e "
      "sei le volte", all(v is not None and math.hypot(*v) <= 1.5 for v in fermi), fermi)
mossi = [(d_, rig_q(d_[0], d_[1], 970 + i)) for i, d_ in enumerate([(24, 0), (-30, 8), (0, -20), (40, 12)])]
check("Q2 testa spostata di quantità note (fino a 42 px), con i cavi sopra: spostamento misurato entro 1,5 px",
      all(v is not None and math.hypot(v[0] - d_[0], v[1] - d_[1]) <= 1.5 for d_, v in mossi), mossi)
lontano = rig_q(200, 0, 980)
check("Q3 testa finita molto più in là della zona di ricerca: «non si può dire» (decide la sagoma, che su distanze "
      "così non si confonde con i cavi)", lontano is None, lontano)
sagome = []
for i in range(6):
    con = list(riga_q)
    con[2] = prima_q
    t0 = AT.teste(con, 5)[2]
    con[2] = foto_q(540, 280, 960 + i)
    t1 = AT.teste(con, 5)[2]
    sagome.append(None if t0 is None or t1 is None else math.dist(t0, t1))
check("Q4 guasto: la stessa testa ferma misurata con la sola sagoma (come prima) si «sposta» di molti pixel per i "
      "cavi: è il falso allarme del B1", any(v is not None and v > 8.0 for v in sagome), sagome)

# ====================================================================== S (21/12) limiti alla prospettiva
print("--- S. prima calibrazione senza prospettive inventate (B1 del 21/12: testa su fondo a due colori)")
rng_s = np.random.default_rng(7)
ang_s = math.radians(176.0)
a_s = 2.3 * complex(math.cos(ang_s), math.sin(ang_s))
Bs = np.array(punti, float)


def foto_simile(B_, specchio=False):
    z = B_[:, 0] * (-1.0 if specchio else 1.0) + 1j * B_[:, 1]
    w_ = a_s * z + complex(1500.0, 40.0)
    return np.c_[w_.real, w_.imag]


Is = foto_simile(Bs) + rng_s.normal(0, 2.0, (len(Bs), 2))
Is_sporca = Is.copy()
fuori = [1, 6, 9, 13, 17, 20, 23]
Is_sporca[fuori] += rng_s.uniform(120, 300, (len(fuori), 2)) * rng_s.choice([-1, 1], (len(fuori), 2))
Hs_, buoni_s, _sp = AT._simile_robusta(Bs, Is_sporca, AT.BUONI_MIN_PX * math.hypot(W, H))
err_s = np.hypot(*(cv2.perspectiveTransform(Bs.reshape(-1, 1, 2), Hs_).reshape(-1, 2) - foto_simile(Bs)).T)
check("S1 similitudine robusta: con 7 punti su 25 sbagliati di 120–300 px ritrova quella vera entro 3 px e scarta "
      "proprio quei 7", float(err_s.max()) <= 3.0 and sorted(np.flatnonzero(~buoni_s).tolist()) == fuori,
      (float(err_s.max()), np.flatnonzero(~buoni_s).tolist()))
Hm_, _bm, _spm = AT._simile_robusta(Bs, foto_simile(Bs, specchio=True), 10.0)
check("S2 …anche con l'immagine specchiata (e la distingue da quella dritta)", Hm_ is not None and float(np.hypot(*(cv2.perspectiveTransform(
    Bs.reshape(-1, 1, 2), Hm_).reshape(-1, 2) - foto_simile(Bs, specchio=True)).T).max()) <= 1e-6
      and np.linalg.det(Hm_[:2, :2]) * np.linalg.det(Hs_[:2, :2]) < 0 and _spm != _sp, (_sp, _spm))
H2_, b2_, _ = AT._simile_robusta(Bs, Is_sporca, AT.BUONI_MIN_PX * math.hypot(W, H))
check("S3 stesso ingresso, stesso risultato (niente sorteggi)", np.array_equal(Hs_, H2_) and np.array_equal(buoni_s, b2_))
l_dritta = AT.lati_opposti(np.array([[2.0, 0, 100], [0, -2.0, 900], [0, 0, 1.0]]), BED)
l_incl = AT.lati_opposti(np.array([[2.0, 0, 100], [0, -2.0, 900], [0.0008, 0, 1.0]]), BED)
l_dietro = AT.lati_opposti(np.array([[2.0, 0, 100], [0, -2.0, 900], [-0.004, 0, 1.0]]), BED)
check("S4 misura dell'inclinazione: 1 e 1 senza prospettiva; oltre 1,3 con il piano molto inclinato; infinito se un "
      "angolo finisce dietro la telecamera", max(l_dritta) < 1.0001 and l_incl[1] > 1.3 and not np.isfinite(l_dietro[0]),
      (l_dritta, l_incl, l_dietro))
# i punti veri del giro del B1 del 21/12 08:28 (piano X, Y in mm → testa vista nella foto, px): fondo metà nido d'ape
# scuro e metà legno bianco, la sagoma della testa cambiava da un punto all'altro anche di 15 cm
VERI = [(44.0, 44, 1845.0, 185.6), (315.5, 132, 427.1, 123.2), (225.0, 132, 663.5, 136.8), (134.5, 132, 1131.8, 231.5), (44.0, 132, 1362.6, 163.5), (44.0, 220, 1332.4, 379.2), (134.5, 220, 1134.9, 380.2), (225.0, 220, 861.7, 449.8), (315.5, 220, 422.7, 365.5), (406.0, 220, 171.2, 409.7), (406.0, 308, 325.8, 603.7), (315.5, 308, 501.4, 572.9), (225.0, 308, 869.4, 649.4), (134.5, 308, 1121.1, 665.7), (44.0, 308, 1345.5, 642.9), (44.0, 396, 1396.5, 893.4), (134.5, 396, 1076.1, 879.5), (225.0, 396, 812.9, 875.0), (315.5, 396, 514.5, 848.8), (406.0, 396, 405.4, 847.5)]
Bv, Iv = np.array([v[:2] for v in VERI], float), np.array([v[2:] for v in VERI], float)


def dai_punti(B_, I_):
    es_v = AT.Esito()
    es_v.totale = 25
    vero_teste = AT.teste
    AT.teste = lambda foto, n_col_: [tuple(i) for i in I_]
    try:
        AT._dalla_testa(es_v, [tuple(b) for b in B_], [None] * len(B_), 5, (450.0, 440.0), (1920, 1080))
    finally:
        AT.teste = vero_teste
    return es_v


ev_ = dai_punti(Bv, Iv)
ang_v = np.array([[0.0, 0.0], [450.0, 0.0], [450.0, 440.0], [0.0, 440.0]])
q_v = ev_.modello.bed_to_img(ang_v) if ev_.ok else np.full((4, 2), 1e9)
scala_v = float(np.hypot(*(q_v[1] - q_v[0])) / 450.0)
check("S5 punti veri del B1 del 21/12: calibrazione fatta, senza inclinazione inventata (lati opposti ≤ 1,05), piano "
      "dentro o poco fuori dalla foto (prima un angolo finiva a −360, −561), scala verosimile (2,2–3,2 px/mm), X+ "
      "verso sinistra (camera capovolta)",
      ev_.ok and max(AT.lati_opposti(ev_.modello.H, (450.0, 440.0))) <= 1.05 and float(q_v[:, 0].min()) > -300
      and float(q_v[:, 1].min()) > -300 and 2.2 <= scala_v <= 3.2 and abs(abs(ev_.gradi) - 180.0) < 6.0
      and ev_.viste >= 15, (ev_.ok, ev_.motivo, AT.lati_opposti(ev_.modello.H, (450.0, 440.0)) if ev_.ok else None,
                             q_v.round().tolist(), scala_v, ev_.gradi, ev_.viste))
check("S6 …e avvisa che la testa si distingueva male (calibrazione più approssimata del solito)",
      any("si distingue male" in a[0] for a in ev_.avvisi), ev_.avvisi)
Hl_, _ = cv2.findHomography(Bv.reshape(-1, 1, 2), Iv.reshape(-1, 1, 2), cv2.RANSAC, AT.RANSAC_PX * math.hypot(1920, 1080))
ql_ = cv2.perspectiveTransform(ang_v.reshape(-1, 1, 2), Hl_).reshape(-1, 2)
check("S7 guasto: la prospettiva libera di prima sugli stessi punti inclina il piano (lati opposti oltre 1,25) — è "
      "la calibrazione inutilizzabile del 21/12", max(AT.lati_opposti(Hl_, (450.0, 440.0))) > 1.25,
      (AT.lati_opposti(Hl_, (450.0, 440.0)), ql_.round().tolist()))
check("S8 camera finta inclinata con la testa trovata bene: la prospettiva vera viene tenuta (peso ≥ 0,9)",
      es_i.ok and es_i.prospettiva >= 0.9, es_i.prospettiva)
# messaggio: partendo da una calibrazione approssimata troppo lontana non si dà la colpa alla testa
from freelasercut import camera_calib as CC  # noqa: E402

lontana = CC.CameraModel(np.asarray(es.modello.H, float) @ np.array([[1.0, 0, 190.0], [0, 1.0, -170.0], [0, 0, 1.0]]), None,
                         0, es.modello.center, es.modello.scale, es.modello.bed, es.modello.frame_size)
es_l = type("E", (), {"modello": lontana, "extra": lambda self: es.extra()})()
r_l = affina(dritta, es_l)
check("S9 calibrazione approssimata lontanissima dal vero (19 cm): nessuna proposta e mai «la testa copre il "
      "disegno»", r_l.proposta is None and r_l.motivo != AL.MOTIVO_COPERTO, (r_l.ok, r_l.motivo))
AL._con_le_righe = righe_vere
print(f"\n{sum(results)}/{len(results)} controlli OK", flush=True)
sys.exit(0 if all(results) else 1)
