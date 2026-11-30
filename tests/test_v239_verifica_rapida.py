# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.9, Evoluzione2: «la verifica prima di partire è lenta». Verifica rapida (core/verifica.py): alla
scheda vanno solo le righe che servono perché il risultato sia quello della verifica completa.

Il confronto si fa con un modello della modalità di prova di GRBL scritto qui, a parte (dal sorgente di gnea/grbl
1.1h: read_float, parole ripetute, valori negativi, F non definita, archi e raggio, G80, G90/G91, G92, G93, M2, limiti
software asse per asse che chiudono la prova con l'allarme).
(A) righe semplici e stato; (B) lavori di FreeLaserCut veri (foto, tracciati): quante righe vanno alla scheda e quanto
ci vuole a sceglierle; (C) migliaia di lavori a caso, con e senza un guasto messo dentro: la verifica rapida trova un
errore se e solo se lo trova la completa, e per un guasto solo trova lo stesso codice; (D) il controllo della scheda
con il simulatore: righe mandate, errori riportati alla riga giusta del lavoro, limiti software, verifica completa a
richiesta; (E) guasti voluti nella verifica rapida: le prove li devono vedere.
Uso: python tests/test_v239_verifica_rapida.py
"""
import math
import os
import random
import re
import sys
import tempfile
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ.pop("FLC_SIM_NEGATIVE", None)
os.environ["FLC_LANG"] = "it"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut.core import verifica as V  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info and not cond else ""), flush=True)


# ------------------------------------------------------------------ modello della modalità di prova di GRBL
LIM = {"X": (0.0, 400.0), "Y": (0.0, 300.0)}


def _read_float(s, j):
    if j < len(s) and s[j] in "+-":
        j += 1
    nd, dot, k = 0, False, j
    while k < len(s) and (s[k].isdigit() or (s[k] == "." and not dot)):
        if s[k] == ".":
            dot = True
        else:
            nd += 1
        k += 1
    return (k if nd else None)


def grbl_prova(lines, start=None):
    """Errori della modalità di prova: [(indice, codice)]. «A2» = allarme dei limiti software (la prova finisce)."""
    st = {"dist": 90, "motion": 0, "feed": 94, "f": 0.0}
    st.update(start or {})
    pos = {"X": 0.0, "Y": 0.0}
    g92 = {"X": 0.0, "Y": 0.0}
    cs = {k: {"X": 0.0, "Y": 0.0} for k in range(1, 7)}
    act = 1
    errs = []
    for n, raw in enumerate(lines):
        s = raw.upper().replace(" ", "").replace("\t", "")
        words, i, err = [], 0, None
        while i < len(s):
            if not ("A" <= s[i] <= "Z"):
                err = 1
                break
            k = _read_float(s, i + 1)
            if k is None:
                err = 2
                break
            words.append((s[i], float(s[i + 1:k])))
            i = k
        if err:
            errs.append((n, err))
            continue
        val = [w[0] for w in words if w[0] not in "GM"]
        if len(set(val)) != len(val):
            errs.append((n, 25))
            continue
        d = {w[0]: w[1] for w in words if w[0] not in "GM"}
        if any(k in d and d[k] < 0 for k in "FS"):
            errs.append((n, 4))
            continue
        motion, dist, feed, f = st["motion"], st["dist"], st["feed"], st["f"]
        set92 = end = False
        g10 = None
        new_cs = act
        bad = None
        for g in (w[1] for w in words if w[0] == "G"):
            if g in (0, 1, 2, 3, 80):
                motion = int(g)
            elif g in (90, 91):
                dist = int(g)
            elif g in (93, 94):
                feed = int(g)
            elif g == 92:
                set92 = True
            elif g == 10:
                g10 = True
            elif g in (54, 55, 56, 57, 58, 59):
                new_cs = int(g) - 53
            elif g in (17, 21):
                pass
            else:
                bad = 20
        for m in (w[1] for w in words if w[0] == "M"):
            if m in (2, 30):
                end = True
            elif m not in (3, 4, 5, 7, 8, 9):
                bad = 20
        if bad:
            errs.append((n, bad))
            continue
        if "F" in d:
            f = d["F"]
        axes = [a for a in "XY" if a in d]
        if g10:
            pn = int(d.get("P", 0))
            if d.get("L") != 2 or not 1 <= pn <= 6:
                errs.append((n, 29))
                continue
            for a in axes:
                cs[pn][a] = d[a]
            continue
        act = new_cs
        if set92:
            if not axes:
                errs.append((n, 26))
                continue
            for a in axes:
                g92[a] = pos[a] - d[a]
            st.update(motion=motion, dist=dist, feed=feed, f=f)
            continue
        target = dict(pos)
        if axes:
            if motion == 80:
                errs.append((n, 31))
                continue
            if motion in (1, 2, 3):
                if (feed == 93 and "F" not in d) or (feed == 94 and f == 0.0):
                    errs.append((n, 22))
                    continue
            for a in axes:
                target[a] = d[a] + g92[a] + cs[act][a] if dist == 90 else pos[a] + d[a]
            pts = [target]
            if motion in (2, 3):
                if "I" not in d and "J" not in d:
                    errs.append((n, 26))
                    continue
                cx, cy = pos["X"] + d.get("I", 0.0), pos["Y"] + d.get("J", 0.0)
                r1 = math.hypot(pos["X"] - cx, pos["Y"] - cy)
                r2 = math.hypot(target["X"] - cx, target["Y"] - cy)
                dr = abs(r1 - r2)
                if dr > 0.5 or (dr > 0.005 and dr > 0.001 * r1):
                    errs.append((n, 33))
                    continue
                a0 = math.atan2(pos["Y"] - cy, pos["X"] - cx)
                a1 = math.atan2(target["Y"] - cy, target["X"] - cx)
                sweep = a1 - a0
                if motion == 2 and sweep >= 0:
                    sweep -= 2 * math.pi
                if motion == 3 and sweep <= 0:
                    sweep += 2 * math.pi
                pts = [{"X": cx + r1 * math.cos(a0 + sweep * t / 64), "Y": cy + r1 * math.sin(a0 + sweep * t / 64)}
                       for t in range(65)] + [target]
            if any(not (LIM[a][0] - 1e-9 <= p[a] <= LIM[a][1] + 1e-9) for p in pts for a in "XY"):
                errs.append((n, "A2"))
                return errs  # allarme: la scheda esce dalla prova
        pos = target
        st.update(motion=motion, dist=dist, feed=feed, f=f)
        if end:
            st.update(motion=1, dist=90, feed=94)
            act = 1
    return errs


def ridotte(lines, rid=None):
    keep = (rid or V.riduci)(lines)
    return [lines[i] for i in keep], keep


def prova_ridotta(lines, start=None, rid=None):
    sub, keep = ridotte(lines, rid)
    return [(keep[i], c) for i, c in grbl_prova(sub, start)]


# ------------------------------------------------------------------ (A) righe semplici
check("A1 riga semplice", V.semplice("X12.5S80") == {"X": 12.5, "S": 80.0})
check("A2 spazi e minuscole come le legge GRBL", V.semplice("x 1.5  y-2 s.5") == {"X": 1.5, "Y": -2.0, "S": 0.5})
for bad in ("X1X2", "S-5", "X1.2.3", "X-", "X+1", "G1X5", "X5F100", "X5Z1", "", "X1e3", "N10X5", "X5;"):
    check(f"A3 non semplice: {bad!r}", V.semplice(bad) is None)
check("A4 numeri come read_float", V.semplice("X1.") == {"X": 1.0} and V.semplice("X.5") == {"X": 0.5})
check("A5 G91.1 non è G91, G90.1 non è G90", V._stato("G91.1", 90, 1) == (90, 1) and V._stato("G90.1", 91, 1) == (91, 1))
check("A6 M2/M30 e righe che non si leggono: stato non noto",
      V._stato("M2", 90, 1) == (None, None) and V._stato("M30", 90, 1) == (None, None)
      and V._stato("$H", 90, 1) == (None, None) and V._stato("G0 X5 (a)", 90, 1) == (None, None))
check("A7 G00/G01 come G0/G1", V._stato("G00 X1", None, None) == (None, 0) and V._stato("G01G90", None, 0) == (90, 1))
rid = V.riduci(["X1S1", "X2S1"])
check("A8 senza G90 e G0/G1 scritti prima: tutte le righe", rid == [0, 1], rid)
rid = V.riduci(["G90", "G1F100", "X1S1", "X5S1", "X2S1", "X3S1", "G0X0Y0"])
check("A9 un gruppo: prima della forma, estremi, ultima X", rid == [0, 1, 2, 3, 5, 6], rid)

# ------------------------------------------------------------------ (B) lavori di FreeLaserCut veri
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402
from freelasercut.core import gcode  # noqa: E402
from freelasercut.core.document import Document, ImageShape, RectShape, EllipseShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402


def lavoro(dither, slow=False, w=60):
    p = MachineProfile()
    p.slow_travel = slow
    doc = Document()
    a = (np.add.outer(np.arange(300), np.arange(400)) % 255).astype(np.uint8)
    doc.images["i"] = Image.fromarray(a, "L")
    doc.add(ImageShape("i", w, w * 0.75, layer=5))
    cs = doc.layer(5)
    cs.mode = "image"
    cs.dither = dither
    doc.add(RectShape(30, 20))
    doc.add(EllipseShape(20, 20))
    job = gcode.generate(doc, p, gcode.JobOptions(start_from="absolute"))
    from freelasercut.grbl import _clean_lines
    return _clean_lines(job.lines)


for dith, slow in (("grayscale", False), ("stucki", False), ("stucki", True)):
    ls = lavoro(dith, slow)
    t0 = time.perf_counter()
    keep = V.riduci(ls)
    dt = time.perf_counter() - t0
    full = grbl_prova(ls)
    red = prova_ridotta(ls)
    check(f"B1 foto {dith}{' lenta' if slow else ''}: alla scheda {len(keep)} righe su {len(ls)}, scelte in {dt:.2f} s",
          len(keep) < len(ls) / 8 and dt < 2.0, f"{len(keep)} / {len(ls)}, {dt:.2f} s")
    check(f"B2 foto {dith}: nessun errore, né completa né rapida", not full and not red, (full[:3], red[:3]))
    # a 480 righe al secondo (GRBL vero, misura di Evo)
    print(f"    tempo della verifica a 480 righe/s: {len(ls) / 480:.0f} s → {len(keep) / 480:.0f} s", flush=True)

# ------------------------------------------------------------------ (C) lavori a caso
rnd = random.Random(239)


def num(v):
    return f"{v:.3f}".rstrip("0").rstrip(".") if rnd.random() < 0.8 else f"{v:.2f}"


def lavoro_caso(guasto=None):
    """Righe con dentro (forse) un guasto; e lo stato della scheda all'inizio."""
    ls = []
    pos = [round(rnd.uniform(15, 385), 2), round(rnd.uniform(15, 285), 2)]
    start = None
    if guasto == "inizio_g91":
        start = {"dist": 91}
    elif guasto == "inizio_g2":
        start = {"motion": 2, "f": 100.0}
    elif guasto == "inizio_g93":
        start = {"feed": 93, "f": 100.0}
    head = [] if guasto in ("inizio_g91", "inizio_g2", "inizio_g93") else ["G90 G21"]
    if guasto in ("inizio_g2", "inizio_g93"):
        head = ["G90 G21"]  # G90 scritto, il moto (o il modo della F) no
    if guasto == "inizio_g93":
        head = ["G90 G0"]
    ls += head
    if guasto != "inizio_g2":
        ls.append(f"G0 X{num(pos[0])} Y{num(pos[1])}")
    if guasto != "senza_f":
        ls.append(f"G1 F{rnd.choice([600, 1200, 3000])}" if guasto not in ("inizio_g2", "inizio_g93") else "S0")
    elif guasto == "senza_f":
        ls.append("G1")
    if guasto in ("inizio_g91",):
        pass
    gruppi = rnd.randint(1, 12)
    inizio_rel = guasto == "inizio_g91"
    if inizio_rel:
        gruppi = 12
    for _ in range(gruppi):
        for _ in range(rnd.randint(0, 40)):
            forma = rnd.choice(["X", "XS", "XS", "XS", "Y", "YS", "XY", "XYS", "S"])
            parts = []
            if "X" in forma:
                if inizio_rel:  # la scheda è in G91: piccoli passi che piano piano escono dalla corsa
                    v = round(rnd.uniform(0.5, 3), 2)
                    pos[0] += v
                else:
                    v = pos[0] = round(rnd.uniform(15, 385), 2)
                parts.append("X" + num(v))
            if "Y" in forma:
                if inizio_rel:
                    v = round(rnd.uniform(-0.2, 0.2), 2)
                    pos[1] += v
                else:
                    v = pos[1] = round(rnd.uniform(15, 285), 2)
                parts.append("Y" + num(v))
            if "S" in forma:
                parts.append("S" + str(rnd.randint(0, 1000)))
            if rnd.random() < 0.3:
                rnd.shuffle(parts)
            ls.append(("" if rnd.random() < 0.7 else " ").join(parts))
        if inizio_rel:
            continue  # resta in G91 fino alla fine
        k = rnd.random()
        if k < 0.3:
            pos = [round(rnd.uniform(15, 385), 2), round(rnd.uniform(15, 285), 2)]
            ls.append(f"G0 X{num(pos[0])} Y{num(pos[1])}")
            ls.append("G1")
        elif k < 0.55:  # arco giusto da dove si è davvero
            r = rnd.uniform(1, 4)
            ang = rnd.uniform(0, 2 * math.pi)
            cx, cy = pos[0] - r * math.cos(ang), pos[1] - r * math.sin(ang)
            a1 = ang + rnd.uniform(0.3, 2.5) * rnd.choice([1, -1])
            ex, ey = cx + r * math.cos(a1), cy + r * math.sin(a1)
            ls.append(f"G{rnd.choice([2, 3])} X{ex:.4f} Y{ey:.4f} I{cx - pos[0]:.4f} J{cy - pos[1]:.4f}")
            pos = [ex, ey]
            ls.append("G1")
        elif k < 0.7:  # un pezzo in G91
            ls.append("G91")
            for _ in range(rnd.randint(1, 6)):
                dx = round(rnd.uniform(-1, 1), 2)
                pos[0] += dx
                ls.append(f"X{dx:.3f}S10")
            ls.append("G90")
        elif k < 0.8:  # origine spostata con G92 e poi rimessa
            ls.append(f"G92 X{num(pos[0] - 3)}")
            for _ in range(rnd.randint(1, 5)):
                v = round(rnd.uniform(5, 380), 2)
                pos[0] = v + 3
                ls.append(f"X{num(v)}S5")
            ls.append(f"G92 X{num(pos[0])}")
        elif k < 0.85:
            ls.append("M2")
            ls.append("G1 F1000")
        else:
            ls.append(f"G1 X{num(pos[0])} F{rnd.choice([800, 1500])}")
    if inizio_rel:
        while pos[0] < 410:  # fino a uscire dalla corsa: in G91 solo la somma dei passi lo dice
            v = round(rnd.uniform(0.5, 3), 2)
            pos[0] += v
            ls.append(f"X{v:.3f}S{rnd.randint(0, 255)}")
        return ls, start
    plain = [i for i, l in enumerate(ls) if V.semplice(l) is not None and i > 2]
    if guasto in ("fuori_x", "fuori_y", "numero", "s_neg", "doppia", "lettera") and plain:
        i = rnd.choice(plain)
        p = V.semplice(ls[i])
        if guasto == "fuori_x":
            ls[i] = f"X{rnd.choice([-0.5, 400.7, 1200])}S1" if "Y" not in p else f"X{rnd.choice([-0.5, 400.7])}Y{p['Y']}"
        elif guasto == "fuori_y":
            ls[i] = f"Y{rnd.choice([-3, 300.2])}S1"
        elif guasto == "numero":
            ls[i] = rnd.choice(["X1.2.3S4", "X-S3", "X12..5", "XS5"])
        elif guasto == "s_neg":
            ls[i] = f"X{rnd.uniform(150, 250):.2f}S-5"
        elif guasto == "doppia":
            ls[i] = f"X{rnd.uniform(150, 250):.2f}X{rnd.uniform(150, 250):.2f}S5"
        elif guasto == "lettera":
            ls[i] = "X10 S5 Q"
    if guasto in ("arco_raggio", "arco_fuori"):
        # dopo un gruppo con righe solo X e solo Y: la posizione di partenza conta
        x0, y0 = rnd.uniform(50, 350), rnd.uniform(50, 250)
        ls += ["G0 X100 Y100", "G1 F1000", f"X{x0:.3f}S5", "Y120S5", "X130S5", f"Y{y0:.3f}S5", "X%.3f" % (x0 + 2)]
        sx, sy = x0 + 2, y0
        if guasto == "arco_raggio":
            ls.append(f"G2 X{sx + 20:.3f} Y{sy:.3f} I{10.3:.3f} J0")
        else:
            ls.append(f"G2 X{sx:.3f} Y{sy - 0.001:.3f} I0 J{-(sy + 0.6) / 2:.3f}")  # giro quasi intero sotto lo zero
    return ls, start


GUASTI = [None, None, "fuori_x", "fuori_y", "numero", "s_neg", "doppia", "lettera", "senza_f", "arco_raggio",
          "arco_fuori", "inizio_g91", "inizio_g2", "inizio_g93"]
diff, stessi, conta, tot, kept = [], 0, {g: [0, 0] for g in GUASTI}, 0, 0
for n in range(3000):
    g = GUASTI[n % len(GUASTI)]
    ls, start = lavoro_caso(g)
    full = grbl_prova(ls, start)
    red = prova_ridotta(ls, start)
    tot += len(ls)
    kept += len(V.riduci(ls))
    conta[g][0] += 1
    conta[g][1] += bool(full)
    if bool(full) != bool(red):
        diff.append((n, g, full[:2], red[:2]))
    elif full and full[0][1] == red[0][1]:
        stessi += 1
    elif full:
        diff.append((n, g, "codice", full[:2], red[:2]))
check("C1 3000 lavori a caso: errore nella rapida se e solo se nella completa, stesso primo codice",
      not diff, diff[:3])
for g, (n, e) in conta.items():
    if g is not None:
        check(f"C2 il guasto «{g}» dà davvero errore nella completa (il modello lo vede)", e >= n * 0.8, f"{e}/{n}")
check("C3 lavori senza guasti: nessun errore", conta[None][1] == 0, conta[None])
print(f"    righe alla scheda: {kept} su {tot} ({100 * kept / tot:.0f} %)", flush=True)

# ------------------------------------------------------------------ (D) controllo della scheda con il simulatore
from freelasercut.grbl import SIM_PORT, GrblController  # noqa: E402


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


c = GrblController()
c.connect_port(SIM_PORT)
check("D0 simulatore collegato", until(lambda: c.connected and c.last_status.get("state") == "Idle", 15))
sim = c.sim
inviate = []
orig_write = c._write_raw


def spia(b):
    for l in bytes(b).decode(errors="replace").splitlines():
        if l.strip():
            inviate.append(l.strip())
    return orig_write(b)


c._write_raw = spia
fine = []
c.check_finished.connect(lambda e: fine.append(e))
msgs = []
c.message.connect(lambda m: msgs.append(m))


def verifica(lines, t=60):
    fine.clear()
    inviate.clear()
    msgs.clear()
    # come la finestra: dopo una verifica si aspetta che la scheda sia ripartita, ferma e senza comandi in coda
    pronta = lambda: c.ready_after_check() and c.last_status.get("state") == "Idle" and not c.checking and not c.busy  # noqa: E731
    until(pronta, 30)
    ok = c.check_job(lines)
    if not ok:
        with c._lock:
            coda = [(x.tag, x.line) for x in list(c._pending) + list(c._inflight)][:5]
        print("    check_job rifiutata:", c.last_status.get("state"), c.job_active, c.checking, coda, msgs[-2:],
              flush=True)
        return None
    until(lambda: bool(fine), t)
    until(lambda: c.last_status.get("state") == "Idle", 10)
    return fine[0] if fine else "niente"


ls = lavoro("stucki", w=40)
r = verifica(ls)
n_check = sum(1 for l in inviate if l not in ("$C", "?") and not l.startswith("$"))
check("D1 foto: verifica superata", r == [], r)
check(f"D2 alla scheda {n_check} righe su {len(ls)}", n_check == len(V.riduci(ls)) and n_check < len(ls) / 8,
      (n_check, len(V.riduci(ls)), len(ls)))
check("D3 la persona lo sa: messaggio della verifica rapida", any("rapida" in m for m in msgs), msgs)
c.check_full = True
r = verifica(ls, 120)
n_full = sum(1 for l in inviate if l not in ("$C", "?") and not l.startswith("$"))
check("D4 verifica completa a richiesta: tutte le righe", r == [] and n_full == len(ls), (r, n_full, len(ls)))
c.check_full = False

# limiti software nel simulatore: una riga in mezzo a una foto esce dalla corsa
sim.settings[20] = 1
lim_x = sim._limits()[1][0]
bad = list(ls)
plain = [i for i, l in enumerate(bad) if V.semplice(l) is not None and "X" in V.semplice(l)]
k = plain[len(plain) // 2]
bad[k] = f"X{lim_x + 5:.1f}S10"
r = verifica(bad)
check("D5 riga fuori corsa a metà foto: la verifica rapida la trova (allarme dei limiti)",
      isinstance(r, list) and len(r) >= 1, r)
until(lambda: c.last_status.get("state") == "Alarm", 5)
for _ in range(4):  # allarme critico dei limiti: reset, poi sblocco (come farebbe la persona)
    if c.last_status.get("state") == "Idle":
        break
    c.soft_reset()
    until(lambda: c.last_status.get("state") in ("Alarm", "Idle") and time.time() - c._reset_asked_t > 0.8, 5)
    c.unlock()
    until(lambda: c.last_status.get("state") == "Idle", 4)
check("D5b dopo reset e sblocco la macchina è ferma", c.last_status.get("state") == "Idle", c.last_status.get("state"))
sim.settings[20] = 0
# errore di scrittura: riportato alla riga giusta del lavoro
bad = list(ls)
bad[k] = "X150S10Q1"  # lettera che GRBL non conosce (il simulatore non controlla la S negativa)
r = verifica(bad)
check("D6 riga sbagliata a metà foto: errore alla riga giusta del lavoro",
      isinstance(r, list) and any(e[0] == k for e in r), (k, r[:2] if isinstance(r, list) else r))
# senza G90 scritto all'inizio (file di altri programmi): tutte le righe
other = ["G1 F1000"] + [f"X{10 + i % 50}S{i % 255}" for i in range(400)]
r = verifica(other)
n_o = sum(1 for l in inviate if l not in ("$C", "?") and not l.startswith("$"))
check("D7 file senza G90 scritto: verifica completa", r == [] and n_o == len(other), (r, n_o))
check("D8 file senza G90: nessun messaggio di verifica rapida", not any("rapida" in m for m in msgs), msgs)

# la finestra: oltre 40 000 righe prima la verifica non si faceva; ora conta quante ne vanno alla scheda
check("D9 check_size: righe che andranno davvero alla scheda",
      c.check_size(ls) == len(V.riduci(ls)) and c.check_size(other) == len(other))
big = lavoro("stucki", w=60)
check(f"D10 foto da {len(big)} righe: con la verifica rapida sta sotto le 40 000", len(big) > 40000
      and c.check_size(big) <= 40000, c.check_size(big))
c.check_full = True
check("D11 con la verifica completa la stessa foto resta sopra", c.check_size(big) == len(big))
from freelasercut.ui.main_window import MainWindow  # noqa: E402

finta = types.SimpleNamespace(ctl=c, CHECK_MAX_LINES=MainWindow.CHECK_MAX_LINES)
check("D12 finestra: con la verifica completa la foto grande non si verifica (come prima)",
      not MainWindow._check_fits(finta, big))
c.check_full = False
check("D13 finestra: con la verifica rapida sì", MainWindow._check_fits(finta, big))
check("D14 finestra: un lavoro piccolo sì, senza contare", MainWindow._check_fits(types.SimpleNamespace(
    ctl=None, CHECK_MAX_LINES=40000), ls[:1000]))

# ------------------------------------------------------------------ (E) guasti voluti nella verifica rapida
SRC = open(V.__file__, encoding="utf-8").read()


def guasta(vecchio, nuovo):
    assert vecchio in SRC, vecchio
    m = types.ModuleType("verifica_guasta")
    exec(compile(SRC.replace(vecchio, nuovo, 1), "verifica_guasta", "exec"), m.__dict__)
    return m.riduci


def vede(rid, n=1500):
    for j in range(n):
        g = GUASTI[j % len(GUASTI)]
        ls, start = lavoro_caso(g)
        if bool(grbl_prova(ls, start)) != bool(prova_ridotta(ls, start, rid)):
            return True
        full, red = grbl_prova(ls, start), prova_ridotta(ls, start, rid)
        if full and full[0][1] != red[0][1]:
            return True
    return False


GUASTI_VOLUTI = {
    "senza estremi": ("scelte.update(i for _, i in estremi.values())", "pass"),
    "senza ultima X/Y prima delle righe non semplici": ("scelte.update(ultima.values())", "pass"),
    "inizio creduto in G90": ("dist = moto = None\n", "dist, moto = 90, 1\n"),
    "G91 ridotto come G90": ("if dist != 90 or moto not in (0, 1):", "if moto not in (0, 1):"),
    "parola ripetuta creduta semplice": ("if len(set(lettere)) != len(lettere):", "if False:"),
    "S negativa creduta semplice": (r"S(?:\d+\.?\d*|\.\d+))+", r"S-?(?:\d+\.?\d*|\.\d+))+"),
}
for nome, (a, b) in GUASTI_VOLUTI.items():
    check(f"E guasto voluto «{nome}»: le prove lo vedono", vede(guasta(a, b)))

c.disconnect_port()
ok = sum(results)
print(f"\n{ok}/{len(results)} controlli superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
