# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Prove della scatola nera da sola (senza Qt, senza scheda): orologio finto, casi con il risultato noto."""
import os
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# il modulo si carica da solo, senza il resto del programma (non ha bisogno di Qt)
sys.path.insert(0, os.path.join(ROOT, "freelasercut"))
import blackbox as bb  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + name, info if not cond else "", flush=True)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def flusso(box, ck, n, window_lines, rt, stall_at=None, stall=0.0):
    """Scheda finta: risponde a ogni riga dopo rt secondi; il programma tiene window_lines righe in viaggio.
    stall_at: indice della riga prima della quale il programma resta fermo `stall` secondi."""
    box.start(n, window_lines * 13, porta="finta")
    sent = acked = 0
    while acked < n:
        while sent < n and sent - acked < window_lines:
            if stall_at is not None and sent == stall_at:
                ck.t += stall
            box.sent(sent, 13, sent - acked + 1, (sent - acked + 1) * 13)
            sent += 1
        ck.t += rt
        box.acked(acked, True, sent - acked - 1)
        acked += 1
    box.end(True)


# ------------------------------------------------------------------ A. flusso regolare
ck = Clock()
box = bb.BlackBox(clock=ck)
check("A0 appena creata: niente dati, niente testo", not box.has_data() and box.text() == "" and not box.active)
box.sent(0, 13, 1)
box.acked(0)
box.status("Run")
box.mark("pausa")
check("A1 fuori da un lavoro non registra niente", not box.has_data())
flusso(box, ck, 1000, 9, 0.004)
s = box.summary()
check("A2 1000 righe: mandate, confermate, byte e righe totali giusti", (s["mandate"], s["confermate"], s["errori"],
      s["byte"], s["righe_totali"]) == (1000, 1000, 0, 13000, 1000), s)
check("A3 righe in viaggio: massimo 9, finestra 117 byte", s["in_viaggio_max"] == 9 and s["in_viaggio_byte_max"] == 117
      and s["finestra_byte"] == 117, (s["in_viaggio_max"], s["in_viaggio_byte_max"]))
check("A4 durata 4,0 s, 250 righe/s", abs(s["durata_s"] - 4.0) < 1e-6 and abs(s["righe_al_secondo"] - 250) < 0.5,
      (s["durata_s"], s["righe_al_secondo"]))
check("A5 nessun buco: tempo massimo fra due invii 4 ms, reazione del programma 0", s["fra_invii_max_s"] < 0.0041
      and s["reazione_max_s"] == 0.0 and s["fra_invii"][0] == 999, (s["fra_invii_max_s"], s["fra_invii"]))
check("A6 risposta: con 9 righe in viaggio ogni riga aspetta fino a 36 ms", abs(s["risposta_max_s"] - 0.036) < 1e-6,
      s["risposta_max_s"])
check("A7 finito: sì; non più attiva", s["finito"] is True and not box.active)

# ------------------------------------------------------------------ B. il programma si ferma 0,8 s a metà
ck = Clock()
box = bb.BlackBox(clock=ck)
flusso(box, ck, 600, 9, 0.004, stall_at=300, stall=0.8)
s = box.summary()
check("B0 un solo buco fra due invii, da 0,8 s, nella fascia 0,5–1 s", abs(s["fra_invii_max_s"] - 0.804) < 1e-6
      and s["fra_invii"][4] == 1 and sum(s["fra_invii"][3:]) == 1, (s["fra_invii_max_s"], s["fra_invii"]))
check("B1 …ed è contato come reazione lenta del programma (dalla risposta alla riga dopo)",
      abs(s["reazione_max_s"] - 0.8) < 1e-6 and s["reazione"][4] == 1, (s["reazione_max_s"], s["reazione"]))
txt = box.text()
check("B2 il riassunto lo dice in chiaro", "Reazione del programma" in txt and "massimo 0.80 s" in txt
      and "600 mandate" in txt, txt)

# ------------------------------------------------------------------ C. scheda lenta, programma pronto
ck = Clock()
box = bb.BlackBox(clock=ck)
box.start(3, 127)
box.sent(0, 13, 1, 13)
ck.t += 1.5  # la scheda ci mette 1,5 s a rispondere (movimento lungo): non è colpa del programma
box.acked(0, True, 0)
box.sent(1, 13, 1, 13)
ck.t += 0.01
box.acked(1, False, 0)
box.sent(2, 13, 1, 13)
ck.t += 0.01
box.acked(2, True, 0)
box.end(False)
s = box.summary()
check("C0 scheda lenta: risposta massima 1,5 s ma reazione del programma 0", abs(s["risposta_max_s"] - 1.5) < 1e-6
      and s["reazione_max_s"] == 0.0, (s["risposta_max_s"], s["reazione_max_s"]))
check("C1 una riga rifiutata: 2 confermate, 1 errore; lavoro non finito bene", (s["confermate"], s["errori"],
      s["finito"]) == (2, 1, False), s)

# ------------------------------------------------------------------ D. stati, buffer, note
ck = Clock()
box = bb.BlackBox(clock=ck)
box.start(100, 1022, scheda="LGT")
box.status("Idle", [35, 1020])  # prima della prima risposta: non conta come «ferma in lavoro»
box.sent(0, 13, 1, 13)
ck.t += 0.01
box.acked(0, True, 0)
for blocks in (10, 2, 0, 5):
    ck.t += 0.2
    box.status("Run", [blocks, 500])
ck.t += 0.2
box.status("Run", [35, 1020])  # tutti i blocchi liberi a lavoro in corso: a secco
ck.t += 0.2
box.status("Idle", [35, 1020])  # ferma con righe da fare
box.status("Hold:0", [35, 1020])
box.mark("finestra_ferma_ms", 1800)
box.mark("finestra_ferma_ms", 700)
box.mark("k40_raster_esce")
box.mark("una_nota_nuova", 7, 3)
box.status("Idle", None, pending=False)  # a lavoro mandato tutto: non conta
box.end(True)
s = box.summary()
check("D0 buffer dichiarato: massimo 35 blocchi liberi, 1020 byte", s["buffer_dichiarato"]
      and s["blocchi_liberi_max"] == 35 and s["rx_liberi_max"] == 1020)
check("D1 scheda a secco: 2 letture con il buffer vuoto a lavoro in corso (Run e Idle), 1 «ferma in lavoro»",
      s["buffer_vuoto"] == 2 and s["ferma_in_lavoro"] == 1, (s["buffer_vuoto"], s["ferma_in_lavoro"]))
check("D2 finestra ferma: 2 volte, 2,5 s; note contate, anche una nuova", s["finestra_ferma_n"] == 2
      and abs(s["finestra_ferma_s"] - 2.5) < 1e-9 and s["note"] == {"finestra_ferma_ms": 2, "k40_raster_esce": 1,
                                                                   "una_nota_nuova": 1}, s["note"])
check("D3 il contesto dato all'inizio è nel riassunto", "scheda = LGT" in box.text())
c = box.csv().splitlines()
rows = [r for r in c if not r.startswith("#")]
check("D4 linea del tempo: una riga per evento, in ordine di tempo, con i tipi in chiaro", len(rows) == s["eventi"]
      and rows[0].startswith("0;inizio;100;1022") and rows[-1].split(";")[1] == "fine"
      and [int(r.split(";")[0]) for r in rows] == sorted(int(r.split(";")[0]) for r in rows), rows[:3])
check("D5 …e l'elenco delle note e degli stati in testa", any("una_nota_nuova" in r for r in c[:5])
      and any("1=Idle" in r for r in c[:5]))
stato = [r for r in rows if ";stato;" in r]
check("D6 stato scritto con il suo numero e il buffer; senza buffer −1", stato[1].endswith(";2;10;500")
      and stato[-1].endswith(";1;-1;-1"), (stato[1], stato[-1]))
check("D7 niente testo di G-code da nessuna parte (solo numeri e parole fisse)", all(
    part.lstrip("-").isdigit() or part in bb.KINDS.values() for r in rows for part in r.split(";")))

# ------------------------------------------------------------------ E. lavoro lungo: il tetto degli eventi
ck = Clock()
box = bb.BlackBox(clock=ck, max_events=1000)
flusso(box, ck, 5000, 9, 0.001)
s = box.summary()
check("E0 5000 righe con tetto a 1000 eventi: i conteggi sono di tutto il lavoro", s["mandate"] == 5000
      and s["confermate"] == 5000 and s["eventi"] <= 1000 and s["eventi_buttati"] > 8000, (s["eventi"], s["eventi_buttati"]))
check("E1 …e il file lo dice", "mancano i primi" in box.csv() and "non tenuti" in box.text())
check("E2 nel rapporto al massimo gli ultimi N eventi", len([r for r in box.csv(limit=50).splitlines()
                                                              if not r.startswith("#")]) == 50)

# ------------------------------------------------------------------ F. un lavoro dopo l'altro, più fili
flusso(box, ck, 10, 3, 0.01)
check("F0 un lavoro nuovo riparte da zero", box.summary()["mandate"] == 10 and box.summary()["eventi_buttati"] == 0)
box = bb.BlackBox()
box.start(40000, 127)


def manda():
    for i in range(20000):
        box.sent(i, 13, 5, 65)


def conferma():
    for i in range(20000):
        box.acked(i, True, 4)


def stati():
    for _ in range(2000):
        box.status("Run", [3, 100])
        box.mark("finestra_ferma_ms", 1)


fili = [threading.Thread(target=f) for f in (manda, conferma, stati, manda)]
for f in fili:
    f.start()
for f in fili:
    f.join()
box.end(True)
s = box.summary()
check("F1 quattro fili insieme: nessun evento perso, vettori allineati", s["mandate"] == 40000 and s["confermate"] == 20000
      and s["stati"] == 2000 and s["eventi"] == 40000 + 20000 + 4000 + 2
      and len({len(x) for x in (box._t, box._k, box._a, box._b, box._c)}) == 1, s["eventi"])

# ------------------------------------------------------------------ G. scatola spenta
nb = bb.NoBox()
nb.start(10, 5)
nb.sent(0, 1, 1)
nb.acked(0)
nb.status("Run")
nb.mark("x")
nb.end()
check("G0 scatola spenta: stessi metodi, niente dati", not nb.has_data() and nb.text() == "" and nb.csv() == "")
box = bb.BlackBox()
box.on = False
box.start(10, 5)
box.sent(0, 1, 1)
check("G1 interruttore spento: start non parte", not box.active and not box.has_data())

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
