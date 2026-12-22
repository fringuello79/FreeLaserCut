# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.19 (Ale, 21–22/12): telecamera del piano calibrata a mano con le maniglie, e spessore del pezzo. I conti.

Verità nota: una telecamera in 3D (altezza, punto sotto di lei, inclinazione, lente) che vede punti a qualunque quota.
M maniglie: niente spostato = calibrazione uguale; il pezzo di foto sotto la maniglia la segue; quattro maniglie giuste
= tutto il piano giusto; sposta, ingrandisci, ruota, specchia; lente tenuta; limiti (inclinazione, incrocio, grandezza).
S spessore: raggiera, altezza ricavata, calibrazione portata a un altro spessore e ritorno, reticolato compreso; uno
spostamento d'insieme (telecamera urtata) non sembra uno spessore. L luce: disegno su bianco pieno. X guasti voluti.
Uso: python tests/test_v2319_autocal_mano.py
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np  # noqa: E402

from freelasercut import camera_calib as CC  # noqa: E402
from freelasercut.core import autocal_lavori as AL  # noqa: E402
from freelasercut.core import autocal_mano as AM  # noqa: E402
from freelasercut.core import autocal_reticolo as AR  # noqa: E402
from freelasercut.core import autocal_spessore as AS  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


BED, FOTO = (450.0, 440.0), (1920, 1080)
ALT, SOTTO = 620.0, (200.0, 230.0)


def camera(quota=0.0, ax=4.0, ay=-3.0, f=900.0, alt=ALT, sotto=SOTTO):
    ax, ay = math.radians(ax), math.radians(ay)
    Rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    Ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    R = Rx @ Ry @ np.diag([1.0, -1.0, -1.0])
    centro = np.array([*sotto, alt])

    def vede(p):
        q = (np.c_[np.asarray(p, float), np.full(len(p), quota)] - centro) @ R.T
        return np.c_[960 + f * q[:, 0] / q[:, 2], 540 + f * q[:, 1] / q[:, 2]]
    return vede


G = np.array([(x, y) for x in np.linspace(10, 440, 9) for y in np.linspace(10, 430, 9)])


def err(mod, vede, pts=G):
    return float(np.hypot(*(mod.img_to_bed(vede(pts)) - pts).T).max())


vero = CC.fit(G, camera()(G), BED, FOTO)
# ------------------------------------------------------------------ M: maniglie
m = AM.Mano(BED, FOTO, vero)
check("M1 niente spostato: la calibrazione resta uguale", np.abs(m.modello().bed_to_img(G) - vero.bed_to_img(G)).max() < 0.02,
      np.abs(m.modello().bed_to_img(G) - vero.bed_to_img(G)).max())
sotto_dito = m.p[2].copy()
perche = m.maniglia(2, m.c[2, 0] - 18, m.c[2, 1] + 9)
check("M2 trascinata una maniglia, il pezzo di foto che aveva sotto la segue; le altre tre restano ferme", perche == ""
      and np.abs(m.modello().bed_to_img(m.c) - m.p).max() < 0.05 and np.allclose(m.p[2], sotto_dito)
      and np.allclose(np.delete(m.c, 2, 0), np.delete(m.c0, 2, 0)), perche)
z = AM.Mano(BED, FOTO, None)
prima = err(z.modello(), camera())
giuste = vero.img_to_bed(z.p)
passi = [z.maniglia(i, *(z.c[i] + (giuste[i] - z.c[i]) * t)) for t in (0.5, 1.0) for i in range(4)]
check("M3 senza calibrazione di partenza: portate le quattro maniglie sui punti giusti, tutto il piano è giusto "
      "(≤ 0,5 mm; prima decine di mm)", prima > 20 and not any(passi) and err(z.modello(), camera()) <= 0.5,
      (prima, passi, err(z.modello(), camera())))
z = AM.Mano(BED, FOTO, None)
q = z.modello().bed_to_img([[0, 0], [BED[0], BED[1]], [225, 220]])
check("M4 senza calibrazione: la foto parte dritta, centrata, con tutto il piano dentro", q[:, 0].min() >= -1 and q[:, 1].min() >= -1
      and q[:, 0].max() <= 1921 and q[:, 1].max() <= 1081 and q[0, 1] > q[1, 1] and np.allclose(q[2], (960, 540), atol=0.5), q)
z.sposta(12, -7)
c = z.modello().img_to_bed(np.array([[960.0, 540.0]]))[0]
check("M5 sposta tutto: la foto si muove con il dito", np.allclose(c, (225 + 12, 220 - 7), atol=0.05), c)
H0 = z.H()
z.riavvicina()
check("M6 le maniglie tornano ai loro posti senza muovere la foto", np.allclose(z.c, z.c0)
      and np.abs(z.modello().bed_to_img(G) - AM._modello(H0, BED, FOTO, (0, 0)).bed_to_img(G)).max() < 0.02)
a = z.modello().img_to_bed(np.array([[300.0, 300.0], [1500.0, 900.0]]))
z.scala(1.1, 100, 100)
b = z.modello().img_to_bed(np.array([[300.0, 300.0], [1500.0, 900.0]]))
check("M7 ingrandisci attorno al puntatore", np.allclose(b - 100, (a - 100) * 1.1, atol=0.05), (a, b))
r = AM.Mano(BED, FOTO, None)
r.ruota(90)
c = r.modello().img_to_bed(np.array([[960.0, 200.0]]))[0]  # sopra il centro nella foto
check("M8 ruota di 90°: ciò che stava sopra il centro va a sinistra", c[0] < 224 and abs(c[1] - 220) < 0.5, c)
for _ in range(3):
    r.ruota(90)
check("M8b …quattro volte: come prima", np.abs(r.modello().bed_to_img(G) - AM.Mano(BED, FOTO, None).modello().bed_to_img(G)).max() < 0.05)
r.specchia()
c = r.modello().img_to_bed(np.array([[1200.0, 540.0]]))[0]
check("M9 specchia: destra e sinistra scambiate", c[0] < 224, c)
lente = CC.CameraModel(vero.H, None, 0, (225, 220), (225, 220), BED, FOTO, k=(-0.12, 0.02))
ml = AM.Mano(BED, FOTO, lente)
check("M10 la lente della calibrazione di partenza resta", ml.modello().k == lente.k
      and np.abs(ml.modello().bed_to_img(G) - lente.bed_to_img(G)).max() < 0.1,
      np.abs(ml.modello().bed_to_img(G) - lente.bed_to_img(G)).max())
m = AM.Mano(BED, FOTO, vero)
prima_c = m.c.copy()
no = [m.prova(m.c + d) for d in (np.array([[90, 0], [-90, 0], [0, 0], [0, 0]]),)]
check("M11 limite: oltre un'inclinazione credibile la maniglia non va, e si dice perché", no[0] == "oltre questa inclinazione la "
      "foto non è credibile" and np.allclose(m.c, prima_c), no)
inc = m.maniglia(0, 430, 430)
check("M12 limite: le maniglie non si incrociano", inc == "le maniglie non possono incrociarsi" and np.allclose(m.c, prima_c), inc)
sc = [m.scala(1.3, 225, 220) for _ in range(20)]
check("M13 limite: grandezza", "troppo grande" in sc[-1] and AM._px_mm(m.H(), BED) >= AM.PX_MM_MIN, sc[-1])
ex = AM.Mano(BED, FOTO, vero).extra()
check("M14 si salva come approssimata, e il primo lavoro cerca la scala nei due versi", ex["method"] == "a mano"
      and ex["grossolana"]["scala_min"] < 0 < ex["grossolana"]["scala_max"]
      and AM.Mano(BED, FOTO, vero).extra(True)["grossolana"]["scala_max"] > ex["grossolana"]["scala_max"], ex)
storta = CC.CameraModel(np.array([[4, 0, 0], [0, -4, 1080], [0.004, 0.0, 1.0]]), None, 0, (225, 220), (225, 220), BED, FOTO)
check("M15 calibrazione di partenza inservibile: si comincia da capo", AM.Mano(BED, FOTO, storta).da_zero)
lim = AM.LATI_MAX
AM.LATI_MAX = 99.0
m = AM.Mano(BED, FOTO, vero)
check("X1 guasto: senza il limite dell'inclinazione la maniglia passerebbe (M11 se ne accorge)",
      m.prova(m.c + np.array([[90, 0], [-90, 0], [0, 0], [0, 0]])) == "")
AM.LATI_MAX = lim

# ------------------------------------------------------------------ S: spessore
T0 = 3.0
cal = CC.fit(G, camera(T0)(G), BED, FOTO)  # calibrata su un pezzo da 3 mm


def zone(quota, pts=G, rumore=0.0, rng=np.random.default_rng(3)):
    d = cal.img_to_bed(camera(quota)(pts)) - pts + rng.normal(0, rumore, (len(pts), 2))
    return np.c_[pts, d]


for quota, tol in ((12.0, 6.0), (0.0, 10.0), (30.0, 3.0)):
    z = zone(quota, rumore=0.05)
    n = AS.nadir_misurato(z, AS.nadir_di(cal))
    h = AS.altezza_da(AS.raggiera(z, n)["s"], T0, quota)
    check(f"S1 pezzo da {quota:g} mm, calibrazione su 3: sembra spessore, altezza ricavata entro {tol:g} mm, punto sotto la "
          "telecamera entro 6 mm", AS.sembra_spessore(z, n) and h and abs(h - ALT) <= tol
          and math.hypot(n[0] - 200, n[1] - 230) <= 6, (h, n, AS.raggiera(z, n)))
z = zone(12.0, rumore=0.05)
n = AS.nadir_misurato(z, AS.nadir_di(cal))
h = AS.altezza_da(AS.raggiera(z, n)["s"], T0, 12.0)
for quota in (0.0, 6.0, 18.0, 40.0):
    senza, con = err(cal, camera(quota)), err(AS.alza(cal, n, h, T0, quota), camera(quota))
    check(f"S2 …e la foto si adatta a un pezzo da {quota:g} mm: errore da {senza:.1f} a {con:.2f} mm", con <= 0.35
          and con < senza / 4, (senza, con))
spinta = np.c_[G, np.full(len(G), 2.0), np.full(len(G), -1.5)]
giro = np.radians(0.5)
rot = np.c_[G, (G - [200, 230]) @ np.array([[0, giro], [-giro, 0]])]
check("S3 telecamera urtata (spostata o ruotata): non sembra uno spessore", not AS.sembra_spessore(spinta, AS.nadir_di(cal))
      and not AS.sembra_spessore(rot, AS.nadir_di(cal)), (AS.raggiera(spinta, AS.nadir_di(cal)), AS.raggiera(rot, AS.nadir_di(cal))))
check("S4 numeri impossibili: niente altezza (spessori uguali, verso sbagliato, fuori misura)",
      AS.altezza_da(0.01, 3, 3) is None and AS.altezza_da(-0.01, 3, 10) is None and AS.altezza_da(0.5, 3, 10) is None
      and AS.altezza_da(0.0001, 3, 10) is None and not AS.altezza_valida("x") and not AS.altezza_valida(None))
check("S5 spessori vicini o altezza che non torna con l'inquadratura: niente altezza", AS.altezza_da(0.003, 3, 3.5) is None
      and AS.altezza_da(0.04, 3, 10, larga=900.0) is None and AS.altezza_da(0.01, 3, 10, larga=900.0) is not None)
# tanti lavori con un pezzo da 18 mm su una calibrazione a 3 mm, tutti al centro e senza che si muova niente: le altre
# zone, già precise, devono restare com'erano. La telecamera ha una curvatura che la calibrazione non conosce
_s = 2.4
piatta = CC.CameraModel(np.array([[_s, 0, 960 - _s * 200], [0, -_s, 540 + _s * 200], [0, 0, 1.0]]), None, 0, (200, 200),
                        (100, 100), (400, 400), (1920, 1080))


def curva(P):
    r = (P - [200, 200]) / 200
    return piatta.bed_to_img(P + r * (r ** 2).sum(axis=1, keepdims=True) * 4.0)


def quadro(cx, cy, r=30):
    a = np.linspace(-r, r, 9)
    X, Y = np.meshgrid(a + cx, a + cy)
    return np.stack([X.ravel(), Y.ravel()], axis=1)


def lavoro_s(m, cx, cy, k=1.0):
    Z = quadro(cx, cy)
    app_ = m.img_to_bed(curva(np.array(n6) + (Z - n6) * k))
    S = np.linalg.lstsq(np.c_[Z, np.ones(len(Z))], app_, rcond=None)[0]
    return AR.proposta(m, np.vstack([S.T, [0, 0, 1]]), Z, 0.15, n_celle=9)[0]


n6 = AS.nadir_di(piatta)
ZONE6 = [(60, 60), (340, 60), (60, 340), (340, 340), (200, 60), (60, 200), (340, 200), (200, 340)]
err6 = lambda m: max(float(np.hypot(*(m.img_to_bed(curva(quadro(*z_, 25))) - quadro(*z_, 25)).T).max()) for z_ in ZONE6)  # noqa: E731
m6 = piatta
for z_ in (ZONE6 + [(200, 200)]) * 2:
    m6 = lavoro_s(m6, *z_)
prima6, vecchio6 = err6(m6), m6
nuovo6 = m6
for _g in range(20):
    su = AS.alza(nuovo6, n6, 800.0, 3.0, 18.0)
    nuovo6 = AS.riporta(nuovo6, su, lavoro_s(su, 200, 200, AS.fattore(800.0, 3.0, 18.0)), n6, 800.0, 3.0, 18.0)
    su = AS.alza(vecchio6, n6, 800.0, 3.0, 18.0)
    vecchio6 = AS.alza(lavoro_s(su, 200, 200, AS.fattore(800.0, 3.0, 18.0)), n6, 800.0, 18.0, 3.0)
su = AS.alza(nuovo6, n6, 800.0, 3.0, 18.0)
Z6 = quadro(200, 200, 25)
centro6 = float(np.hypot(*(su.img_to_bed(curva(np.array(n6) + (Z6 - n6) * AS.fattore(800.0, 3.0, 18.0))) - Z6).T).max())
check("S6 venti lavori con un pezzo più alto al centro: le altre zone restano precise come prima (≤ 0,1 mm in più) e il "
      "centro resta giusto", err6(nuovo6) <= prima6 + 0.1 and centro6 <= 0.3, (prima6, err6(nuovo6), centro6))
check("X6 guasto: riportando avanti e indietro tutto il reticolato le altre zone si rovinano (S6 se ne accorge)",
      err6(vecchio6) > prima6 + 0.4, (prima6, err6(vecchio6)))
ret, _i = AR.proposta(cal, np.array([[1, 0.002, 0.6], [-0.002, 1, -0.4], [0, 0, 1.0]]), G[20:40], 0.2, n_celle=12)
ret.coef = np.random.default_rng(1).normal(0, 0.8, (len(CC._basis(np.zeros(1), np.zeros(1), 2)[0]), 2))
ret.order = 2
su = AS.alza(ret, (200, 230), ALT, 3.0, 15.0)
k = AS.fattore(ALT, 3.0, 15.0)
atteso = ret.bed_to_img(np.array([200, 230]) + (G - [200, 230]) * k)
giu = AS.alza(su, (200, 230), ALT, 15.0, 3.0)
check("S5 con lente, curve e reticolato: portata in alto vede il punto giusto (≤ 0,3 px) e il ritorno ridà quella di prima",
      np.abs(su.bed_to_img(G) - atteso).max() <= 0.3 and np.abs(giu.bed_to_img(G) - ret.bed_to_img(G)).max() <= 0.3
      and np.allclose(su.campo["q"], ret.campo["q"]),
      (np.abs(su.bed_to_img(G) - atteso).max(), np.abs(giu.bed_to_img(G) - ret.bed_to_img(G)).max()))
check("S6 stesso spessore: la stessa identica calibrazione", AS.alza(ret, (200, 230), ALT, 3.0, 3.0) is ret)
fv = AS.fattore
AS.fattore = lambda a, t0, t: 1.0 / fv(a, t0, t)
con = err(AS.alza(cal, n, h, T0, 18.0), camera(18.0))
AS.fattore = fv
check("X2 guasto: verso dello spessore scambiato (S2 se ne accorge)", con > 1.0, con)

# ------------------------------------------------------------------ L: luce
tratti = np.array([[100, 100, 200, 100], [200, 100, 200, 180.0]])
foto = np.full((1080, 1920, 3), 120, np.uint8)
check("L1 luce giusta: niente bruciato", AL.bruciata(foto, tratti, vero) == 0.0)
piena = np.full((1080, 1920, 3), 254, np.uint8)
es = AL.misura(piena, piena.copy(), tratti, BED, vero)
check("L2 legno bianco pieno e incisione che non si vede: il motivo è la luce, detto chiaro", AL.bruciata(piena, tratti, vero) == 1.0
      and not es.ok and es.motivo == AL.MOTIVO_LUCE, es.motivo)
es = AL.misura(foto, foto.copy(), tratti, BED, vero)
check("L3 stessa misura non riuscita ma con luce giusta: il motivo resta quello vero", not es.ok and es.motivo != AL.MOTIVO_LUCE, es.motivo)

print(f"\n{sum(results)}/{len(results)} prove passate")
sys.exit(0 if all(results) else 1)
