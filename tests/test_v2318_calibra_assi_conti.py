# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.18: «Calibra gli assi», i conti (core/calibra_assi.py). Nessuna finestra, nessuna scheda.

Il dato: passi per mm ($100/$101), distanza chiesta e distanza misurata in mm. Invarianti: il valore nuovo è quello
che riporta la misura alla distanza chiesta (controllato con una macchina finta, passo per passo); sotto l'incertezza
dello strumento non si propone mai di cambiare; oltre il 2 % serve una seconda misura concorde; dati senza senso non
danno mai un valore da scrivere.
Matrice del riesame (pareri/2026-12-12-riesame-calibra-assi.md): scala giusta, +0,3 %, −2 %, ×2, ×0,5; righello e
calibro; correzione sotto l'incertezza; seconda misura discordante; CoreXY concorde e discorde; dati rovinati.
Uso: python tests/test_v2318_calibra_assi_conti.py
"""
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from freelasercut.core import calibra_assi as CA  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


def macchina(passi_scheda, passi_veri, chiesta):
    """Macchina finta: la scheda conta chiesta × passi_scheda passi; la meccanica fa 1 mm ogni passi_veri passi."""
    return chiesta * passi_scheda / passi_veri


# ------------------------------------------------------------------ distanza di prova
check("D1 distanza di prova: Longer B1 (450) → 300, piano da 400 → 300, Falcon A1 Pro (358 × 268) → 250 e 150, "
      "Ray5 Mini (130) → 80, piano da 60 → 30, piano da 40 → niente",
      [CA.distanza_prova(v) for v in (450, 400, 358, 268, 130, 60, 40)] == [300.0, 300.0, 250.0, 150.0, 80.0, 30.0, None],
      [CA.distanza_prova(v) for v in (450, 400, 358, 268, 130, 60, 40)])
check("D2 dati senza senso: niente distanza", all(CA.distanza_prova(v) is None for v in (None, "x", float("nan"), -5, 0)))
check("D3 la distanza più i margini sta sempre nella corsa (corse da 45 a 1500 mm)",
      all(CA.distanza_prova(c) is None or CA.distanza_prova(c) + 20.0 <= c for c in range(45, 1500, 7)))

# ------------------------------------------------------------------ una misura
ok = CA.valuta(300, 300.0, 80.0, "righello")
check("V1 scala giusta: niente da cambiare", ok["esito"] == "giusta" and ok["passi_nuovi"] == 80.0)
# la Mecpow di Stefano: geometria 80, valori veri 80,159 (+0,20 %) e 80,308 (+0,39 %)
m_x = macchina(80.0, 80.159, 300.0)
vx = CA.valuta(300, m_x, 80.0, "calibro")
limite = [(d, m) for d in (20, 50, 75, 100, 150, 200, 250, 300, 400) for m in (round(d - 0.1, 2), round(d + 0.1, 2))
          if CA.valuta(d, m, 80.107, "calibro")["esito"] != "giusta"]
check("V1b (Longer, 29/12) scarto uguale all'incertezza dello strumento (149,90 su 150 col calibro): non si cambia niente",
      not limite, limite)
check("V1c …appena oltre (149,88) si applica", CA.valuta(150, 149.88, 80.107, "calibro")["esito"] == "applica")
check("V2 +0,2 % misurato con il calibro su 300 mm: si applica, e il valore nuovo è quello vero (80,159)",
      vx["esito"] == "applica" and abs(vx["passi_nuovi"] - 80.159) < 0.0011 and abs(vx["correzione"] - 0.0019875) < 1e-6
      and vx["macchina"] < 0, vx)
check("V2b dopo la correzione la macchina fa la distanza chiesta entro 0,005 mm",
      abs(macchina(vx["passi_nuovi"], 80.159, 300.0) - 300.0) < 0.005)
corto = CA.valuta(100, macchina(80.0, 80.159, 100.0), 80.0, "righello")
check("V3 lo stesso errore misurato con il righello su 100 mm (± 0,5 %): sotto l'incertezza, NON si cambia",
      corto["esito"] == "giusta" and corto["passi_nuovi"] == 80.0 and abs(corto["incertezza"] - 0.005) < 1e-4, corto)
v2 = CA.valuta(300, 294.0, 80.0, "righello")
check("V4 la macchina fa il 2 % in meno: correzione +2,04 % → oltre il 2 %, serve una seconda misura",
      v2["esito"] == "conferma" and abs(v2["passi_nuovi"] - 81.633) < 0.001 and abs(v2["macchina"] + 0.02) < 1e-9, v2)
v15 = CA.valuta(300, 295.8, 80.0, "righello")
check("V4b 1,4 % in meno: si applica dopo una misura", v15["esito"] == "applica" and abs(v15["passi_nuovi"] - 81.136)
      < 0.001, v15)
doppio = CA.valuta(300, 150.0, 80.0, "righello")
meta = CA.valuta(300, 600.0, 160.0, "righello")
check("V5 la macchina fa la metà (o il doppio): errore grande, seconda misura, causa probabile micropassi o puleggia",
      doppio["esito"] == "grande" and doppio["passi_nuovi"] == 160.0 and doppio["causa"] == "micropassi_o_puleggia"
      and meta["esito"] == "grande" and meta["passi_nuovi"] == 80.0 and meta["causa"] == "micropassi_o_puleggia",
      (doppio, meta))
g = CA.valuta(300, 255.0, 80.0, "righello")
check("V5b 15 % in meno: grande ma senza una causa precisa", g["esito"] == "grande" and g["causa"] == "")
rotti = [CA.valuta(300, 0, 80), CA.valuta(300, -5, 80), CA.valuta(0, 300, 80), CA.valuta(300, 300, 0),
         CA.valuta(300, 300, 50000), CA.valuta(300, float("nan"), 80), CA.valuta("x", 300, 80),
         CA.valuta(300, 300, None), CA.valuta(300, 300, 80, "metro da sarta"), CA.valuta(300, 30.0, 80),
         CA.valuta(300, 900.0, 80)]
check("V6 dati senza senso (zero, negativi, non numeri, strumento sconosciuto, misura 10 volte più corta o 3 volte "
      "più lunga): mai un valore da scrivere", all(r["esito"] == "non_valida" and r["passi_nuovi"] is None
                                                 for r in rotti), [r["esito"] for r in rotti])
rnd = random.Random(2318)
male = []
for _ in range(2000):
    veri = rnd.uniform(40.0, 400.0)
    scheda = veri * rnd.uniform(0.93, 1.07)
    d = rnd.choice([50.0, 100.0, 200.0, 300.0, 400.0])
    strum = rnd.choice(["righello", "calibro"])
    errore = rnd.uniform(-1.0, 1.0) * CA.STRUMENTI[strum]  # la lettura sbaglia al massimo dell'incertezza dichiarata
    r = CA.valuta(d, macchina(scheda, veri, d) + errore, scheda, strum)
    if r["esito"] == "non_valida":
        male.append(("non valida", scheda, veri, d))
        continue
    dopo = abs(r["passi_nuovi"] / veri - 1.0)
    prima = abs(scheda / veri - 1.0)
    # con una lettura dentro l'incertezza, dopo la calibrazione l'errore non supera mai due volte l'incertezza, e
    # una macchina che era già dentro l'incertezza non viene toccata
    if dopo > 2.0 * r["incertezza"] + 2e-5 or (r["esito"] == "giusta" and r["passi_nuovi"] != round(scheda, 3)):
        male.append((strum, d, round(prima, 5), round(dopo, 5), r["incertezza"], r["esito"]))
check("V7 2000 macchine a caso con letture sbagliate entro l'incertezza: dopo la calibrazione l'errore resta entro due "
      "volte l'incertezza, e sotto l'incertezza non si tocca niente", not male, male[:3])

# ------------------------------------------------------------------ due misure
a = CA.valuta(300, 294.0, 80.0, "righello")
b = CA.valuta(300, 294.3, 80.0, "righello")
c = CA.conferma(a, b)
atteso = 80.0 * (1.0 + (300 / 294.0 - 1 + 300 / 294.3 - 1) / 2.0)
check("C1 due misure concordi (294,0 e 294,3 su 300): si applica la media", c["esito"] == "applica"
      and abs(c["passi_nuovi"] - atteso) < 0.001 and c["incertezza"] < a["incertezza"] + 1e-12, c)
d2 = CA.conferma(a, CA.valuta(300, 297.5, 80.0, "righello"))
check("C2 due misure discordi (294,0 e 297,5): niente da scrivere, controllare cinghie e pulegge",
      d2["esito"] == "discordi" and d2["passi_nuovi"] is None, d2)
e2 = CA.conferma(doppio, CA.valuta(300, 150.4, 80.0, "righello"))
check("C3 errore grande confermato da due misure: si può applicare, con la causa probabile",
      e2["esito"] == "applica" and abs(e2["passi_nuovi"] - 159.787) < 0.01 and e2["causa"] == "micropassi_o_puleggia", e2)
check("C4 misure con passi di partenza diversi, o non valide: niente", CA.conferma(a, CA.valuta(300, 294.0, 81.0))
      ["esito"] == "non_valida" and CA.conferma(a, rotti[0])["esito"] == "non_valida"
      and CA.conferma(None, a)["esito"] == "non_valida")
check("C5 due misure che insieme stanno dentro l'incertezza: la macchina è giusta",
      CA.conferma(CA.valuta(300, 299.8, 80.0), CA.valuta(300, 300.2, 80.0))["esito"] == "giusta")

# ------------------------------------------------------------------ CoreXY
x = CA.valuta(300, 298.2, 80.0, "calibro")
y = CA.valuta(300, 298.3, 80.0, "calibro")
k = CA.corexy(x, y)
check("K1 CoreXY, X e Y concordi: una sola correzione uguale per $100 e $101", k["esito"] == "applica"
      and k["passi_nuovi"][0] == k["passi_nuovi"][1] and abs(k["passi_nuovi"][0] - 80.0 * (1 + k["correzione"])) < 0.001, k)
k2 = CA.corexy(x, CA.valuta(300, 299.9, 80.0, "calibro"))
check("K2 CoreXY, X e Y discordi: è meccanica, niente da scrivere", k2["esito"] == "meccanica"
      and k2["passi_nuovi"] is None, k2)
check("K3 CoreXY con una misura da confermare o non valida: niente", CA.corexy(v2, y)["esito"] == "non_valida"
      and CA.corexy(x, rotti[0])["esito"] == "non_valida")
check("K4 CoreXY giusta su tutti e due gli assi: giusta, valori di prima",
      CA.corexy(ok, CA.valuta(300, 300.05, 80.0))["esito"] == "giusta")

# ------------------------------------------------------------------ comando, rilettura, segni
check("S1 riga per la scheda: tre decimali, solo X e Y, mai con valori non credibili",
      CA.comando("X", 80.159) == "$100=80.159" and CA.comando("y", 81.6327) == "$101=81.633"
      and CA.comando("Z", 80) is None and CA.comando("X", 0) is None and CA.comando("X", float("nan")) is None
      and CA.comando("X", 1e9) is None)
check("S2 rilettura di «$$»: preso (80.159 ↔ 80.159), non preso (80.159 ↔ 80.000), risposta rovinata",
      CA.scritto(80.159, "80.159") and not CA.scritto(80.159, "80.000") and not CA.scritto(80.159, None)
      and not CA.scritto(80.159, "x"))
sx = CA.segni("X", (20.0, 30.0), 300.0)
sy = CA.segni("Y", (20.0, 30.0), 200.0, 15.0)
check("S3 segni: due righe perpendicolari all'asse, alla distanza chiesta",
      sx == [((20.0, 30.0), (20.0, 50.0)), ((320.0, 30.0), (320.0, 50.0))]
      and sy == [((20.0, 30.0), (35.0, 30.0)), ((20.0, 230.0), (35.0, 230.0))]
      and CA.segni("Z", (0, 0), 100) is None and CA.segni("X", (0, 0), -1) is None and CA.segni("X", None, 100) is None)

# ------------------------------------------------------------------ guasti messi apposta
vera = CA.valuta


def al_contrario(chiesta, misurata, passi, strumento="righello"):
    r = vera(chiesta, misurata, passi, strumento)
    if r["passi_nuovi"] is not None and r["esito"] != "giusta":
        r["passi_nuovi"] = round(passi * misurata / chiesta, 3)
    return r


g1 = al_contrario(300, m_x, 80.0, "calibro")
check("X1 guasto «correzione al contrario» (misurata / chiesta): V2b se ne accorge",
      abs(macchina(g1["passi_nuovi"], 80.159, 300.0) - 300.0) > 0.5)
u0 = dict(CA.STRUMENTI)
CA.STRUMENTI["righello"] = 0.0
g2 = CA.valuta(100, macchina(80.0, 80.159, 100.0), 80.0, "righello")
CA.STRUMENTI.update(u0)
check("X2 guasto «incertezza zero»: la calibrazione con il righello su 100 mm verrebbe proposta, V3 se ne accorge",
      g2["esito"] == "applica")
s0 = CA.SOGLIA_NORMALE
CA.SOGLIA_NORMALE = 0.5
g3 = CA.valuta(300, 294.0, 80.0, "righello")
CA.SOGLIA_NORMALE = s0
check("X3 guasto «niente seconda misura sopra il 2 %»: V4 se ne accorge", g3["esito"] == "applica")

print(f"\n{sum(results)}/{len(results)} superati", flush=True)
sys.exit(0 if all(results) else 1)
