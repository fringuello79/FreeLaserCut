# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.11 (funzione in prova): «Taratura in un colpo», il calcolo (core/taratura.py).

Progetto: freeburn/proposta-taratura-in-un-colpo.md (v3). Le foto sono sintetiche (tests/sintetica_taratura.py): il
materiale ha una risposta NOTA alla potenza, quindi il punto giusto si sa senza passare dall'analisi.
A. tessera: misura delle celle dai pixel per mm della camera, posti e ordine mescolati, cella zero e ripetuta;
B. G-code: lo stesso generatore dei lavori veri, con le impostazioni del livello: cambia solo la potenza;
C. precisione (H1 della proposta): ginocchio entro ±10 % su sette materiali (legno, MDF senza trama, ardesia che
   schiarisce, materiale che scava, laser debole, laser forte, alone) e tre semi;
D. robustezza: esposizione diversa, rumore doppio, camera a 2 e 8 pixel per mm, piccolo spostamento corretto;
   camera spostata di 5 mm o ruotata di 0,6°: la misura si ferma con il motivo;
E. mai «alta» con una foto guasta (testa che copre la tessera, cella sporca);
F. sicurezza: materiali vietati, macchine e livelli esclusi; G. archivio e dominio di validità;
X. guasti voluti: le prove li vedono.
Uso: python tests/test_v2311_taratura.py
"""
import math
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import sintetica_taratura as S  # noqa: E402

from freelasercut.core import gcode, taratura as T  # noqa: E402
from freelasercut.core import taratura_limiti as L  # noqa: E402

# 0.23.12: la scala non ha più un tetto in % ma in energia. Per queste prove (che guardano la LETTURA della tessera,
# con materiali sintetici definiti in % di potenza) si usa un laser da 5 W a 3000 mm/min e 0,1 mm, dove il 100 % è
# 1 J/mm², con un limite largo: la scala torna 3,3–100 % come quando le prove sono nate. I limiti veri, materiale per
# materiale, si provano in test_v2312_taratura_energia.py.
COND = T.Condizioni(watt=5.0)
LIM = L.Limiti("prova", 1.0, 1.0, 4.0, None, None)
from freelasercut.core.document import CutSettings  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def prova(mat, ppm=4.0, seme=0, sposta=(0.0, 0.0), ruota=0.0, guadagno=1.0, rumore=2.0, lim=LIM, guasta=None):
    """Una taratura completa (fino a 3 giri) su una tessera sintetica. -> (analisi, misure)."""
    rng = np.random.default_rng(seme)
    cond = COND
    h = T.misura_cella(ppm)
    t = T.tessera(20, 20, h)
    zona = T.zona_foto(t)
    W, H = int(round(zona[2] * ppm)), int(round(zona[3] * ppm))
    cur = S.fondo((H, W), mat, ppm, rng)
    piano, mis, giro, an = T.giro1(cond, lim), [], 0, None
    while piano is not None and giro < T.MAX_GIRI:
        T.assegna(t, giro, piano.potenze, piano.passate, piano.ripeti)
        prima = S.foto(cur, rng, rumore)
        cur = S.incidi(cur, mat, t, zona, ppm, t.blocco(giro))
        dopo = S.foto(cur, rng, rumore, guadagno=guadagno, sposta=sposta, ruota=ruota)
        if guasta is not None:
            dopo = guasta(dopo, t, zona, ppm, giro)
        mis.append(T.misura(prima, dopo, t, giro, zona, ppm))
        an = T.analizza(mis)
        giro += 1
        piano = T.prossimo(an, piano, giro, lim, cond)
    return an, mis


# ------------------------------------------------------------------ A. tessera
print("A. Tessera")
check("A1 celle dai pixel della camera: 4 px/mm → 5 mm, 2 px/mm → 10 mm, 1 px/mm → niente (troppo poco)",
      T.misura_cella(4.0) == 5.0 and T.misura_cella(2.0) == 10.0 and T.misura_cella(1.0) is None)
check("A2 almeno 10 righe di incisione nella cella (interlinea 0,6 mm → 6 mm)", T.misura_cella(8.0, 0.6) == 6.0)
t = T.tessera(30, 40, 5.0)
check("A3 tre blocchi da 10 celle, larghe almeno 8 mm (0.23.12: non più il doppio dell'altezza), a 3 mm fra loro, "
      "dentro la tessera", len(t.celle) == 30 and all(c.w == 8.0 and c.h == 5.0 for c in t.celle)
      and all(c.w == c.h == 10.0 for c in T.tessera(0, 0, 10.0).celle)
      and all(t.x0 < c.x and c.x + c.w < t.x0 + t.larghezza and t.y0 < c.y and c.y + c.h < t.y0 + t.altezza
              for c in t.celle))
pot = T.potenze_log(3, 100, 8)
check("A4 scala logaritmica da 3 a 100 in 8 passi", abs(pot[0] - 3) < 1e-9 and abs(pot[-1] - 100) < 1e-6
      and all(abs(pot[i + 1] / pot[i] - pot[1] / pot[0]) < 1e-3 for i in range(7)))
ordine = T.assegna(t, 0, pot, 1, pot[4])
tipi = [c.tipo for c in t.blocco(0)]
check("A5 una cella zero, una ripetuta, otto della scala", tipi.count("zero") == 1 and tipi.count("ripetuta") == 1
      and tipi.count("scala") == 8)
seq = [c.potenza for c in ordine]
check("A6 ordine d'incisione mescolato (né crescente né decrescente) e mai la stessa potenza due volte di fila",
      seq != sorted(seq) and seq != sorted(seq, reverse=True) and all(seq[i] != seq[i + 1] for i in range(len(seq) - 1)))
posti = [c.potenza for c in sorted(t.blocco(0), key=lambda c: (c.y, c.x)) if c.tipo == "scala"]
check("A7 posti mescolati (la potenza non cresce lungo la tessera)", posti != sorted(posti))

# ------------------------------------------------------------------ B. G-code con il generatore vero
print("B. G-code")
prof = MachineProfile()
cs = CutSettings(index=3, mode="fill", speed=3000, power_max=40, interval=0.1, overscan=2.5, air=True,
                 constant_power=False, bidirectional=True)
t = T.tessera(50, 50, 5.0)
ordine = T.assegna(t, 0, pot, 1, pot[4])
job = T.lavoro(prof, cs, ordine, gcode.JobOptions())
righe = [r.split(";")[0].strip() for r in job.lines]
smax = prof.s_max


def leggi(righe):
    """Il G-code letto con i modi che restano (G0/G1, X, Y, S, F): [(moto, x0, y0, x1, y1, S, F)]."""
    out, m, x, y, S, F = [], 0, 0.0, 0.0, 0.0, 0.0
    for r in righe:
        if not r or r[0] not in "GXYSF":
            continue
        nx, ny = x, y
        for tok in r.split():
            k, v = tok[0], tok[1:]
            if k == "G" and v in ("0", "1"):
                m = int(v)
            elif k == "X":
                nx = float(v)
            elif k == "Y":
                ny = float(v)
            elif k == "S":
                S = float(v)
            elif k == "F":
                F = float(v)
        if (nx, ny) != (x, y):
            out.append((m, x, y, nx, ny, S, F))
        x, y = nx, ny
    return out


def potenze_viste(righe):
    out = []
    for m, _x0, _y0, _x1, _y1, S, _F in leggi(righe):
        if m == 1 and S > 0 and (not out or abs(out[-1] - S) > 1e-6):
            out.append(S)
    return out


viste = potenze_viste(righe)
attese = [round(c.potenza * smax / 100.0, 3) for c in ordine]
check("B1 le celle si incidono nell'ordine mescolato, ognuna alla sua potenza (S = potenza × $30)",
      [round(v, 1) for v in viste] == [round(v, 1) for v in attese], (viste[:5], attese[:5]))
check("B2 M4 come il livello (potenza che segue la velocità)", any(r.startswith("M4") for r in righe)
      and not any(r.startswith("M3") for r in righe))
cs3 = CutSettings(index=3, mode="fill", speed=3000, power_max=40, interval=0.1, constant_power=True)
righe3 = [r.split(";")[0].strip() for r in T.lavoro(prof, cs3, ordine, gcode.JobOptions()).lines]
check("B3 M3 se il livello ha la potenza costante", any(r.startswith("M3") for r in righe3))
mov = leggi(righe)
_i0 = next(k for k, r in enumerate(job.lines) if r.startswith("; livello T1 "))
_i1 = next(k for k, r in enumerate(job.lines) if r.startswith("; livello T2 "))
primo = leggi([r.split(";")[0].strip() for r in job.lines[_i0:_i1]])
accesi = [s for s in mov if s[0] == 1 and s[5] > 0]
check("B4 velocità del livello (3000 mm/min) in tutte le celle", {s[6] for s in accesi} == {3000.0},
      {s[6] for s in accesi})
c1 = ordine[0]
ys = sorted({round(s[2], 4) for s in accesi if c1.x - 0.01 <= min(s[1], s[3]) and max(s[1], s[3]) <= c1.x + c1.w + 0.01
             and c1.y <= s[2] <= c1.y + c1.h})
passi = np.diff(ys)
check("B5 interlinea del livello (0,1 mm)", len(passi) > 10 and abs(float(np.median(passi)) - 0.1) < 1e-6,
      passi[:5])
xs = [min(s[1], s[3]) for s in primo if s[0] == 1]
check("B6 overscan del livello: la testa esce dalla cella di 2,5 mm (stesse rincorse dei lavori veri)",
      abs((c1.x - min(xs)) - 2.5) < 0.05, c1.x - min(xs))
check("B6b nessun tratto acceso fuori dalle celle", all(any(c.x - 1e-6 <= min(s[1], s[3]) and max(s[1], s[3]) <=
      c.x + c.w + 1e-6 and c.y - 1e-6 <= s[2] <= c.y + c.h + 1e-6 for c in ordine) for s in accesi))
check("B7 aria accesa come nel livello", prof.air_on in righe)
img = CutSettings(index=3, mode="image", speed=4000, power_max=60, power_min=5, dpi=254, interval=0.3)
cond = T.Condizioni.dal_livello(img)
check("B8 livello Immagine: interlinea dalla risoluzione (254 dpi → 0,1 mm), velocità della foto",
      abs(cond.interlinea - 0.1) < 1e-6 and cond.velocita == 4000)

# ------------------------------------------------------------------ C. precisione
print("C. Precisione sul ginocchio (±10 %)")
MAT = {"legno": S.Materiale(), "mdf_senza_trama": S.Materiale(trama=0.8),
       "ardesia_schiarisce": S.Materiale(colore=(60, 62, 66), schiarisce=True, f_max=0.5, trama=3),
       "scava": S.Materiale(scava=40), "laser_forte": S.Materiale(p0=0.2, tau=1.0),
       "alone": S.Materiale(alone=0.4)}
errori = []
for nome, mat in MAT.items():
    for seme in (0, 1, 2):
        an, _m = prova(mat, seme=seme)
        vero = mat.ginocchio_vero(0.5, mat.scava or 100)
        err = (an.ginocchio / vero - 1) if an.ginocchio else 9.9
        errori.append((nome, seme, round(err * 100, 1), an.esito))
peggio = max(abs(e[2]) for e in errori)
check(f"C1 {len(errori)} tarature: ginocchio sempre entro ±10 % (peggiore {peggio:.1f} %)",
      peggio <= 10.0 and all(e[3] == "ok" for e in errori), [e for e in errori if abs(e[2]) > 10 or e[3] != "ok"])
an, _m = prova(MAT["ardesia_schiarisce"])
check("C2 ardesia: il programma capisce che il materiale schiarisce", an.segno == 1)
an, _m = prova(MAT["legno"])
check("C3 legno: scurisce, fiducia alta, due giri (scala larga e fine)", an.segno == -1 and an.fiducia == "alta"
      and len(_m) == 2, (an.segno, an.fiducia, len(_m)))
an, _m = prova(MAT["scava"])
check("C4 materiale che scava: lo dice, e il pieno resta sotto il punto in cui scava",
      an.scava is not None and an.ginocchio <= an.scava and an.fiducia != "alta")
an, _m = prova(MAT["alone"])
check("C5 alone intorno alle celle: misurato (> 25 %) e detto nel risultato",
      an.alone > 0.25 and "alone" in T.risultato(an, T.Condizioni()).testo)
an, mis = prova(S.Materiale(tau=120, p0=10))
check("C6 laser debole: «non arriva al pieno», passate raddoppiate nei giri dopo, fiducia mai alta",
      an.esito == "non_arriva" and an.fiducia == "bassa" and max(p[2] for p in an.punti) >= 2)
an, _m = prova(MAT["mdf_senza_trama"])
check("C7 MDF senza trama: lo spostamento non si misura e la fiducia resta «media» con il motivo",
      an.residuo is None and an.fiducia == "media" and any("trama" in m for m in an.motivi))

# ------------------------------------------------------------------ D. robustezza
print("D. Robustezza")
for kw, desc in ((dict(guadagno=0.92), "esposizione −8 % nella foto di dopo"), (dict(rumore=4.0), "rumore doppio"),
                 (dict(ppm=2.0), "camera a 2 px/mm"), (dict(ppm=8.0), "camera a 8 px/mm"),
                 (dict(sposta=(3.0, -2.0)), "camera spostata di qualche decimo")):
    an, _m = prova(MAT["legno"], **kw)
    err = abs(an.ginocchio / 28.37 - 1) * 100
    check(f"D {desc}: ginocchio entro ±10 % ({err:.1f} %)", err <= 10 and an.esito == "ok")
for kw, parola in ((dict(sposta=(20.0, 0.0)), "spostati"), (dict(ruota=0.6), "non coincidono")):
    try:
        prova(MAT["legno"], **kw)
        ok, msg = False, "nessun errore"
    except T.ErroreMisura as e:
        ok, msg = parola in str(e), str(e)
    check(f"D camera mossa {kw}: la misura si ferma e dice perché", ok, msg)

# ------------------------------------------------------------------ E. foto guaste
print("E. Mai «alta» con una foto guasta")


def testa_sopra(img, t, zona, ppm, giro):
    """La testa (scura) copre un angolo della tessera nella foto di dopo del giro 1."""
    if giro:
        return img
    out = img.copy()
    out[: img.shape[0] // 3, : img.shape[1] // 3] = (35, 35, 38)
    return out


def cella_sporca(img, t, zona, ppm, giro):
    """Una macchia scura sulla cella zero (fumo, polvere): la cella che misura il rumore cambia."""
    out = img.copy()
    z = next(c for c in t.blocco(giro) if c.tipo == "zero")
    a0, a1, b0, b1 = T._box(zona, ppm, z.rect, 0.0, img.shape[:2])
    out[a0:a1, b0:b1] = (out[a0:a1, b0:b1] * 0.75).astype(np.uint8)
    return out


for f, desc in ((testa_sopra, "testa sopra un angolo della tessera"), (cella_sporca, "cella zero sporca")):
    try:
        an, _m = prova(MAT["legno"], guasta=f)
        ok, info = an.fiducia != "alta", (an.fiducia, an.motivi)
    except T.ErroreMisura as e:
        ok, info = True, str(e)
    check(f"E {desc}: niente fiducia alta", ok, info)

# ------------------------------------------------------------------ F. sicurezza
print("F. Sicurezza e casi esclusi")
check("F1 PVC, similpelle, forex, policarbonato, vinile: rifiutati", all(T.materiale_vietato(n) for n in
      ("PVC espanso", "similpelle nera", "Forex 3 mm", "policarbonato", "vinile adesivo", "faux leather")))
check("F2 legno, compensato, cartone, pelle vera, ardesia: ammessi", not any(T.materiale_vietato(n) for n in
      ("tiglio 3 mm", "compensato di betulla", "cartone", "pelle vera", "ardesia")))
check("F3 galvo e K40 con la manopola: «In un colpo» non parte e dice che cosa usare",
      T.macchina_adatta(MachineProfile(galvo=True)) and T.macchina_adatta(MachineProfile(power_knob=True))
      and T.macchina_adatta(MachineProfile()) is None)
check("F4 rotativo acceso: non parte", T.macchina_adatta(MachineProfile(), rotativo=True))
check("F5 livello in Linea: rimanda alla taratura del taglio; Riempimento e Immagine sì",
      T.livello_adatto(CutSettings(mode="line")) and T.livello_adatto(CutSettings(mode="fill")) is None
      and T.livello_adatto(CutSettings(mode="image")) is None)
lim_carta = L.limiti("carta", 0.2, 0.1)
scala_carta = T.giro1(COND, lim_carta).potenze
check("F6 materiali delicati (carta 0,2 mm): la scala non supera il loro tetto in energia, molto sotto quello del legno",
      max(COND.energia(q) for q in scala_carta) <= lim_carta.giro1 * 1.0001
      and lim_carta.giro1 < 0.2 * L.limiti("legno", 3, 0.1).giro1, (scala_carta, lim_carta))

# ------------------------------------------------------------------ G. archivio e dominio
print("G. Archivio e dominio di validità")
an, _m = prova(MAT["legno"])
cond = T.Condizioni(velocita=3000, interlinea=0.1)
ris = T.risultato(an, cond)
v = T.salva(T.voce(prof, "tiglio", "legno", 3.0, cond, an, ris))
letta = T.carica()
check("G1 la taratura si salva e si rilegge (materiale, condizioni, potenza, fiducia, punti misurati)",
      letta and letta[0]["uid"] == v["uid"] and letta[0]["condizioni"]["velocita"] == 3000
      and letta[0]["potenza"] == ris.potenza and len(letta[0]["punti"]) >= 8)
check("G2 stesso livello: dentro il dominio", T.fuori_dominio(letta[0], CutSettings(mode="fill", speed=3000)) == [])
fuori = T.fuori_dominio(letta[0], CutSettings(mode="fill", speed=6000, air=False))
check("G3 velocità doppia e aria spenta: fuori dal dominio, con i motivi", len(fuori) == 2, fuori)
ri = T.risultato(an, T.Condizioni(modo="image"))
check("G4 livello Immagine: potenza del nero e del bianco (dove il segno comincia)",
      ri.potenza_min is not None and 0 < ri.potenza_min < ri.potenza)

# ------------------------------------------------------------------ X. guasti voluti
print("X. Guasti voluti")
an, _m = prova(MAT["ardesia_schiarisce"])
rotto = T.analizza(_m, segno=-1)  # guasto: come se ogni materiale scurisse (la v2 della proposta)
check("X1 se il materiale si desse sempre per «scurisce», l'ardesia non avrebbe un ginocchio giusto (C2 lo vede)",
      rotto.ginocchio is None or abs(rotto.ginocchio - an.ginocchio) / an.ginocchio > 0.1 or rotto.esito != "ok",
      (rotto.esito, rotto.ginocchio, an.ginocchio))
vera_al = T.allinea
T.allinea = lambda prima, dopo, nudo, ppm: (dopo.astype(np.float32), (0.0, 0.0), 0.0, 1.0)
try:
    an, _m = prova(MAT["legno"], sposta=(0.0, 11.0))
    err = abs(an.ginocchio / 28.37 - 1) * 100 if an.ginocchio else 99
except T.ErroreMisura:
    err = 99
T.allinea = vera_al
an, _m = prova(MAT["legno"], sposta=(0.0, 11.0))
err_ok = abs(an.ginocchio / 28.37 - 1) * 100
check("X2 senza allineamento, con la camera spostata di 2,75 mm, la misura peggiora (l'allineamento serve davvero)",
      err > err_ok + 2, (round(err, 1), round(err_ok, 1)))
vera_pl = T.PLATEAU_REL
T.PLATEAU_REL = 10.0  # guasto: tutto sembra «piatto»
an, _m = prova(S.Materiale(tau=120, p0=10))
T.PLATEAU_REL = vera_pl
check("X3 se il plateau si vedesse sempre, il laser debole risulterebbe «ok» (C6 lo vede)", an.esito != "non_arriva")

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.exit(0 if ok == len(results) else 1)
