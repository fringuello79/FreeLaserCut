# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.15: ore di lavoro del laser e promemoria di manutenzione (richiesta di Costanzo, 9/12/2026).

Decisioni di Ale (9/12): incisione o taglio dal modo del livello; in evidenza il tempo a laser acceso; per tutti, senza
funzioni in prova. Modello del dato e regole: in testa a `freelasercut/contaore.py`.

A. La divisione di un lavoro: caso fatto a mano, lavoro vero confrontato con un conto indipendente, fermate a ogni
   decile, riprese, invarianti su 200 lavori a caso, G-code riaperto (righe «; livello»).
B. L'archivio: contatori, due macchine, ore scritte a mano, parziale, laser cambiato, file rovinato / vuoto / copia di
   riserva / cartella che non si può scrivere, valori senza senso, lavoro rimasto «in corso», due finestre insieme.
C. I promemoria: soglia, «Fatto», «Più tardi», cambio, limiti.
D. Lavori veri sul simulatore dalla finestra principale: finito, fermato, pausa (non conta), ripresa (niente doppio
   conto), file G-code, salvataggio durante il lavoro, simulatore che non conta, promemoria a fine lavoro e prima
   dell'avvio (che parte comunque), mai durante.
E. La finestra, il menu, l'aiuto, il rapporto, le cinque lingue.
F. Guasti messi apposta.
Uso: python tests/test_v2315_contaore.py [classica|banco]
"""
import json
import os
import random
import stat
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if ("banco" in sys.argv or os.environ.get("FLC_UI") == "banco") else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import numpy as np  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n  # noqa: E402

i18n.set_language("it")
from freelasercut import contaore, gcode_preview, job_clock  # noqa: E402
from freelasercut.core import resume  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from _uscita import esci  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def circa(a, b, tol=1e-6):
    return abs(a - b) <= tol


def invarianti(c):
    return (abs(c["incisione"] + c["taglio"] + c["altro"] - c["acceso"]) < 0.06 and c["acceso"] <= c["lavoro"] + 0.06
            and all(c[k] >= 0 for k in contaore.CAMPI))


# ------------------------------------------------------------------ A. la divisione di un lavoro
print("A. Divisione di un lavoro")


class Finta:
    """Un'anteprima fatta a mano: quattro movimenti."""
    seg_times = np.array([1.0, 2.0, 3.0, 4.0])
    seg_line = np.array([1, 1, 3, 5], np.int64)
    segs = np.array([[0, 0, 0, 0, 0, 0, 0], [0, 0, 0, 0, 500, 1, 0], [0, 0, 0, 0, 500, 1, 0], [0, 0, 0, 0, 900, 1, 0]], float)


piano = contaore.Piano.da_anteprima(Finta, 6, [(0, 4, "incisione"), (4, 6, "taglio")])
d = piano.dividi(20.0)
check("A1 caso a mano, lavoro finito in 20 s (stima 10): acceso 18, incisione 10, taglio 8",
      d == {"lavoro": 20.0, "acceso": 18.0, "incisione": 10.0, "taglio": 8.0, "altro": 0.0}, d)
d = piano.dividi(9.0, riga=3)
check("A2 fermato alla riga 3 dopo 9 s (stima fin lì 6): incisione 7,5, taglio 0",
      circa(d["incisione"], 7.5) and d["taglio"] == 0.0 and circa(d["acceso"], 7.5) and d["lavoro"] == 9.0, d)
d = piano.dividi(5.0, riga=None, da_riga=4)
check("A3 ripresa dalla riga 4 (resta solo il taglio, stima 4 s), fatta in 5 s: taglio 5, incisione 0",
      circa(d["taglio"], 5.0) and d["incisione"] == 0.0 and d["lavoro"] == 5.0, d)
d0 = piano.dividi(3.0, riga=0)
check("A4 fermato prima del primo movimento: conta il tempo, niente laser acceso",
      d0 == {"lavoro": 3.0, "acceso": 0.0, "incisione": 0.0, "taglio": 0.0, "altro": 0.0}, d0)
check("A5 tempo zero o negativo o senza senso: tutto a zero, nessun errore",
      all(piano.dividi(v)["acceso"] == 0.0 and piano.dividi(v)["lavoro"] == 0.0 for v in (0, -5, float("nan"), "x", None)))
altro = contaore.Piano.da_anteprima(Finta, 6, [])
check("A6 senza livelli (G-code da fuori): tutto il laser acceso è «altro»",
      altro.dividi(20.0) == {"lavoro": 20.0, "acceso": 18.0, "incisione": 0.0, "taglio": 0.0, "altro": 18.0})
check("A7 modi dei livelli: Linea = taglio; Riempimento, Riempimento offset e Immagine = incisione; il resto altro",
      [contaore.categoria(m) for m in ("line", "fill", "offset_fill", "image", "", "boh", None)]
      == ["taglio", "incisione", "incisione", "incisione", "altro", "altro", "altro"])
check("A8 anteprima vuota, rovinata o assente: nessun piano (e nessun errore)",
      contaore.Piano.da_anteprima(None, 5, []) is None and contaore.Piano.da_anteprima(object(), 5, []) is None
      and contaore.Piano.da_anteprima(gcode_preview.Preview(), 5, []) is None)
check("A9 senza piano si conta il tempo e non il laser acceso",
      contaore.senza_piano(12.5) == {"lavoro": 12.5, "acceso": 0.0, "incisione": 0.0, "taglio": 0.0, "altro": 0.0})

# un G-code vero, con un riempimento e un taglio, e un conto indipendente fatto qui
GC = ["; FreeLaserCut — prova", "G90 G21", "M4 S0", "; livello C01 · fill · 3000 mm/min · 30% · 1×"]
for k in range(40):
    y = 10 + k * 0.2
    xa, xb = (10, 40) if k % 2 == 0 else (40, 10)
    GC += [f"G0 X{xa} Y{y:.2f}", f"G1 X{xb} S300 F3000"]
GC += ["; livello C07 · line · 600 mm/min · 90% · 1×", "G0 X60 Y10", "G1 X80 S900 F600", "G1 Y30", "G1 X60", "G1 Y10",
       "M5 S0", "; fine"]
PROF = MachineProfile()
pv = gcode_preview.parse(GC, profile=PROF)
tratti = contaore.tratti_dai_commenti(GC)
check("A10 dalle righe «; livello» di un G-code scritto da FreeLaserCut: due tratti, incisione e poi taglio",
      [t[2] for t in tratti] == ["incisione", "taglio"] and tratti[0][0] == 3 and tratti[0][1] == tratti[1][0]
      and tratti[1][1] == len(GC), tratti)
pg = contaore.Piano.da_anteprima(pv, len(GC), tratti)
inizio_taglio = tratti[1][0]
att = {"incisione": 0.0, "taglio": 0.0, "tot": 0.0}
for t_, ln, sg in zip(pv.seg_times, pv.seg_line, pv.segs):  # conto indipendente, un movimento alla volta
    att["tot"] += float(t_)
    if sg[5] > 0:
        att["taglio" if ln >= inizio_taglio else "incisione"] += float(t_)
T = att["tot"] * 1.25  # la macchina vera ci mette il 25% in più della stima
d = pg.dividi(T)
check("A11 lavoro vero finito: la divisione è quella del conto indipendente, scalata sul tempo vero",
      circa(d["incisione"], att["incisione"] * 1.25, 1e-6) and circa(d["taglio"], att["taglio"] * 1.25, 1e-6)
      and d["altro"] == 0.0 and d["lavoro"] == T and att["incisione"] > 5 and att["taglio"] > 5, (d, att))
male, prima = [], None
for dec in range(1, 11):
    riga = int(len(GC) * dec / 10) - 1
    fatto = float(pg.tot[riga])
    dd = pg.dividi(fatto * 1.25, riga)
    if not invarianti(dd) or (prima and any(dd[k] < prima[k] - 1e-6 for k in contaore.CAMPI)):
        male.append((dec, dd))
    prima = dd
check("A12 fermato a ogni decile: invarianti rispettati e nessun contatore che torna indietro", not male, male[:2])
meta = int(len(GC) * 0.6)
uno = pg.dividi(float(pg.tot[meta]) * 1.25, meta)
due = pg.dividi((float(pg.tot[-1]) - float(pg.tot[meta])) * 1.25, None, meta + 1)
check("A13 fermato al 60% e poi ripreso: le due parti sommate danno il lavoro intero (niente doppio conto)",
      all(circa(uno[k] + due[k], d[k], 1e-6) for k in contaore.CAMPI), (uno, due, d))
rnd = random.Random(2315)
male = []
for caso in range(200):
    n = rnd.randint(5, 60)

    class A_caso:
        seg_times = np.array([rnd.uniform(0, 3) for _ in range(n)])
        seg_line = np.sort(np.array([rnd.randint(0, n) for _ in range(n)], np.int64))
        segs = np.array([[0, 0, 0, 0, 0, rnd.random() < 0.6, 0] for _ in range(n)], float)

    a_, b_ = sorted((rnd.randint(0, n), rnd.randint(0, n)))
    p_ = contaore.Piano.da_anteprima(A_caso, n + 1, [(0, a_, "incisione"), (a_, b_, "taglio")])
    if p_ is None:
        continue
    for _ in range(4):
        r_ = rnd.choice([None, rnd.randint(0, n)])
        da_ = rnd.choice([0, 0, rnd.randint(0, n)])
        dd = p_.dividi(rnd.uniform(0, 500), r_, da_)
        if not invarianti(dd):
            male.append((caso, r_, da_, dd))
check("A14 200 lavori a caso, fermati e ripresi a caso: incisione + taglio + altro = acceso ≤ lavoro, sempre",
      not male, male[:2])


class Strato:
    def __init__(self, mode, start, lines):
        self.mode, self.start, self.lines = mode, start, lines


tl = contaore.tratti_dai_livelli([Strato("fill", 9, 242), Strato("line", 251, 6), Strato("image", 300, 0)], shift=5)
check("A15 dai livelli del lavoro preparato, con lo spostamento di una ripresa; un livello senza righe non conta",
      tl == [(14, 256, "incisione"), (256, 262, "taglio")], tl)
check("A16 ore sullo schermo: 0 min, 59 min, 1 h 00 min, 123 h 40 min; valori senza senso = 0 min",
      [contaore.ore_testo(v) for v in (0, 59 * 60 + 59, 3600, 123 * 3600 + 40 * 60, -5, "x", float("inf"))]
      == ["0 min", "59 min", "1 h 00 min", "123 h 40 min", "0 min", "0 min", "0 min"])

# ------------------------------------------------------------------ B. l'archivio
print("B. Archivio")
PARTE = {"lavoro": 100.0, "acceso": 55.0, "incisione": 30.0, "taglio": 20.0, "altro": 5.0}
dirb = tempfile.mkdtemp()
st = contaore.Contaore(dirb)
st.fine_lavoro("uno", PARTE, True, "Laser Uno")
st.fine_lavoro("uno", {"lavoro": 50.0, "incisione": 10.0, "taglio": 0.0, "altro": 0.0}, False)
c = st.conti("uno", "laser")
check("B1 due lavori (uno finito, uno fermato): i contatori si sommano e il file c'è",
      (c["lavoro"], c["acceso"], c["incisione"], c["taglio"], c["altro"], c["lavori"], c["finiti"])
      == (150.0, 65.0, 40.0, 20.0, 5.0, 2, 1) and os.path.exists(os.path.join(dirb, contaore.FILE)), c)
st2 = contaore.Contaore(dirb)
check("B2 riaprendo il programma i numeri sono gli stessi", st2.conti("uno", "laser") == c and st2.nota == "")
st.fine_lavoro("due", {"lavoro": 10.0, "incisione": 0.0, "taglio": 8.0, "altro": 0.0}, True, "Laser Due")
check("B3 due macchine: ognuna ha le sue ore", st.conti("due", "tot")["taglio"] == 8.0
      and st.conti("uno", "tot")["taglio"] == 20.0 and st.chiavi() == ["due", "uno"], st.chiavi())
st.set_iniziali("uno", 200.0)
c = st.conti("uno", "laser")
check("B4 ore già fatte scritte a mano (200 h): si sommano al laser acceso di questo laser e della macchina; "
      "incisione e taglio restano quelli contati", circa(c["acceso"], 65.0 + 200 * 3600) and c["incisione"] == 40.0
      and c["iniziali"] == 200 * 3600 and circa(st.conti("uno", "tot")["acceso"], 65.0 + 200 * 3600), c)
st.azzera_parziale("uno")
st.fine_lavoro("uno", {"lavoro": 30.0, "incisione": 12.0, "taglio": 3.0, "altro": 0.0}, True)
p = st.conti("uno", "parziale")
check("B5 parziale azzerato e poi un lavoro: il parziale ha solo quel lavoro, il totale tutti",
      (p["lavoro"], p["incisione"], p["taglio"], p["lavori"]) == (30.0, 12.0, 3.0, 1)
      and st.conti("uno", "tot")["incisione"] == 52.0, p)
st.laser_cambiato("uno")
st.fine_lavoro("uno", {"lavoro": 7.0, "incisione": 0.0, "taglio": 6.0, "altro": 0.0}, True)
c = st.conti("uno", "laser")
t = st.conti("uno", "tot")
check("B6 «Ho cambiato il laser»: questo laser riparte da zero (anche le ore scritte a mano), la macchina no",
      (c["acceso"], c["taglio"], c["lavori"], c["iniziali"]) == (6.0, 6.0, 1, 0.0)
      and circa(t["acceso"], 65.0 + 15.0 + 6.0 + 200 * 3600) and t["lavori"] == 4, (c, t))
check("B7 limiti delle ore scritte a mano: negative o senza senso = 0, mai oltre il massimo",
      (st.set_iniziali("due", -3), st.conti("due", "tot")["iniziali"])[1] == 0.0
      and (st.set_iniziali("due", "abc"), st.conti("due", "tot")["iniziali"])[1] == 0.0
      and (st.set_iniziali("due", 1e12), st.conti("due", "tot")["iniziali"])[1] == contaore.MAX_ORE * 3600.0)
st.set_iniziali("due", 0)
check("B8 una macchina mai vista: tutto a zero, senza errori e senza crearla",
      st.conti("mai", "laser")["acceso"] == 0.0 and st.promemoria("mai") == [] and st.scaduti("mai") == []
      and "mai" not in st.macchine and st.riassunto("mai") == "")
csv = st.csv("uno").splitlines()
check("B9 CSV: intestazione e tre righe (questo laser, parziale, macchina), ore con due decimali",
      len(csv) == 4 and csv[0].startswith("voce;laser acceso (h)") and csv[1].split(";")[0] == "questo laser"
      and csv[3].split(";")[1] == f"{(65.0 + 15.0 + 6.0 + 200 * 3600) / 3600:.2f}", csv)
check("B10 riga per il rapporto dell'assistenza: solo i totali, senza il nome della macchina",
      "laser acceso" in st.riassunto("uno") and "Laser Uno" not in st.riassunto("uno"), st.riassunto("uno"))

# file rovinati
percorso = os.path.join(dirb, contaore.FILE)
buono = open(percorso, encoding="utf-8").read()
st.salva()  # ora la copia di riserva è uguale al file buono
open(percorso, "w", encoding="utf-8").write(buono[: len(buono) // 2])
st3 = contaore.Contaore(dirb)
rovinati = [n for n in os.listdir(dirb) if ".rovinato-" in n]
check("B11 file tagliato a metà (PC spento mentre scriveva un altro programma): si riparte dalla copia di riserva, "
      "con gli stessi numeri, e il file rovinato resta accanto", st3.nota == "riserva" and len(rovinati) == 1
      and st3.conti("uno", "tot") == st.conti("uno", "tot"), (st3.nota, rovinati))
dirc = tempfile.mkdtemp()
open(os.path.join(dirc, contaore.FILE), "w").write("")
st4 = contaore.Contaore(dirc)
check("B12 file vuoto e nessuna copia: si riparte da zero, senza errori, e poi si conta normalmente",
      st4.nota == "rovinato" and st4.macchine == {}
      and st4.fine_lavoro("x", PARTE, True) == [] and st4.conti("x", "tot")["lavoro"] == 100.0)
dird = tempfile.mkdtemp()
json.dump({"versione": 1, "macchine": {"m": {"nome": 5, "tot": {"lavoro": -9, "acceso": "x", "incisione": 50,
                                                                  "taglio": float("nan") if False else 20,
                                                                  "altro": None, "lavori": -1, "finiti": 99},
                                             "iniziali": -4, "parziale": {"da": {"incisione": 9999}},
                                             "laser": "boh", "promemoria": [1, {"nome": "", "conta": "incisione"},
                                                                            {"nome": "ok", "conta": "boh", "ogni": 900},
                                                                            {"nome": "Buono", "conta": "taglio",
                                                                             "ogni": 3600, "da": 1e9}]},
                                       "n": "niente"}}, open(os.path.join(dird, contaore.FILE), "w"))
st5 = contaore.Contaore(dird)
m5 = st5.conti("m", "tot")
check("B13 file con valori senza senso (negativi, testi, promemoria rotti): ripulito, invarianti rimessi a posto, "
      "resta solo il promemoria valido e il suo «fatto» non sta più avanti del contatore",
      invarianti(m5) and m5["acceso"] == 70.0 and m5["lavoro"] == 70.0 and m5["lavori"] == 0 and m5["finiti"] == 0
      and m5["iniziali"] == 0.0 and st5.conti("m", "parziale")["incisione"] == 0.0
      and [q["nome"] for q in st5.promemoria("m")] == ["Buono"] and st5.promemoria("m")[0]["passati"] == 0.0
      and st5.conti("n", "tot")["lavoro"] == 0.0, (m5, st5.promemoria("m")))
if os.name != "nt" and os.geteuid() != 0:
    dire = tempfile.mkdtemp()
    st6 = contaore.Contaore(dire)
    st6.fine_lavoro("x", PARTE, True)
    os.chmod(dire, stat.S_IRUSR | stat.S_IXUSR)
    os.chmod(os.path.join(dire, contaore.FILE), stat.S_IRUSR)
    esito = st6.fine_lavoro("x", PARTE, True)
    os.chmod(dire, stat.S_IRWXU)
    check("B14 cartella che non si può scrivere: nessun errore verso il lavoro, il conto resta in memoria e il "
          "motivo è segnato", esito == [] and st6.conti("x", "tot")["lavoro"] == 200.0 and bool(st6.errore), st6.errore)
else:
    check("B14 cartella che non si può scrivere (prova saltata: qui i permessi non si possono togliere)", True)

# lavoro rimasto «in corso» e più finestre
dirf = tempfile.mkdtemp()
a = contaore.Contaore(dirf, "")
a.in_corso("m", {"lavoro": 600.0, "acceso": 400.0, "incisione": 400.0, "taglio": 0.0, "altro": 0.0}, "M")
check("B15 durante il lavoro i contatori non cambiano (la parte in corso è solo segnata)",
      a.conti("m", "tot")["lavoro"] == 0.0 and "in_corso" in json.load(open(a.path))["macchine"]["m"])
a2 = contaore.Contaore(dirf, "")
c = a2.conti("m", "tot")
check("B16 programma chiuso male a metà lavoro: al riavvio quella parte è nei contatori, come lavoro non finito, "
      "e non resta segnata", (c["lavoro"], c["incisione"], c["lavori"], c["finiti"]) == (600.0, 400.0, 1, 0)
      and "in_corso" not in json.load(open(a2.path))["macchine"]["m"], c)
a2.in_corso("m", {"lavoro": 50.0, "incisione": 20.0, "taglio": 0.0, "altro": 0.0})
b_viva = contaore.Contaore(dirf, "fin2", viva=lambda tk: True)
check("B17 una seconda finestra che parte mentre la prima sta lavorando NON raccoglie il lavoro in corso dell'altra",
      b_viva.conti("m", "tot")["lavoro"] == 600.0 and "principale" in b_viva.macchine["m"].get("in_corso", {}))
b_viva.fine_lavoro("m", {"lavoro": 10.0, "incisione": 0.0, "taglio": 9.0, "altro": 0.0}, True)
a2.fine_lavoro("m", {"lavoro": 70.0, "incisione": 30.0, "taglio": 0.0, "altro": 0.0}, True)
c = contaore.Contaore(dirf, "fin3", viva=lambda tk: True).conti("m", "tot")
check("B18 due finestre che finiscono un lavoro ciascuna sullo stesso file: restano tutte e due le ore",
      (c["lavoro"], c["incisione"], c["taglio"], c["lavori"]) == (680.0, 430.0, 9.0, 3), c)
x = contaore.Contaore(dirf, "sparita", viva=lambda tk: True)
x.in_corso("m", {"lavoro": 5.0, "incisione": 5.0, "taglio": 0.0, "altro": 0.0})
y = contaore.Contaore(dirf, "altra", viva=lambda tk: tk != "sparita")
check("B19 il lavoro in corso di una finestra che non c'è più viene raccolto da chi parte dopo",
      y.conti("m", "tot")["lavoro"] == 685.0 and "in_corso" not in y.macchine["m"], y.conti("m", "tot"))
check("B20 chi mostra i numeri si accorge che un'altra finestra ha cambiato il file",
      (a2.aggiorna_da_file(), a2.conti("m", "tot")["lavoro"])[1] == 685.0 and a2.aggiorna_da_file() is False)

# ------------------------------------------------------------------ C. promemoria
print("C. Promemoria")
dirp = tempfile.mkdtemp()
s = contaore.Contaore(dirp)
s.fine_lavoro("m", {"lavoro": 7200.0, "incisione": 3600.0, "taglio": 1800.0, "altro": 0.0}, True)
check("C1 promemoria non validi rifiutati: nome vuoto, contatore che non esiste, meno di un minuto",
      s.aggiungi_promemoria("m", "  ", "incisione", 10) is None and s.aggiungi_promemoria("m", "x", "boh", 10) is None
      and s.aggiungi_promemoria("m", "x", "incisione", 0.001) is None and s.promemoria("m") == [])
pid = s.aggiungi_promemoria("m", "Pulizia della lente", "incisione", 2.0)
pt = s.aggiungi_promemoria("m", "Controllo cinghie", "taglio", 1.0)
r = s.promemoria("m")
check("C2 un promemoria nuovo parte da adesso: non conta le ore fatte prima",
      len(r) == 2 and r[0]["passati"] == 0.0 and r[0]["mancano"] == 7200.0 and not r[0]["scaduto"]
      and s.scaduti("m") == [], r)
sc = s.fine_lavoro("m", {"lavoro": 9000.0, "incisione": 7000.0, "taglio": 100.0, "altro": 0.0}, True)
check("C3 dopo 7000 s di incisione su 7200 non è ancora ora", sc == [] and s.promemoria("m")[0]["mancano"] == 200.0)
sc = s.fine_lavoro("m", {"lavoro": 400.0, "incisione": 250.0, "taglio": 0.0, "altro": 0.0}, True)
check("C4 passata la soglia delle ore di INCISIONE scatta quel promemoria e solo quello (il taglio è a 100 s su 3600)",
      [q["id"] for q in sc] == [pid] and sc[0]["passati"] == 7250.0 and sc[0]["scaduto"], sc)
s.piu_tardi("m", pid)
check("C5 «Più tardi»: resta scaduto ma non viene più detto…", s.scaduti("m") == [] and s.promemoria("m")[0]["scaduto"])
s.fine_lavoro("m", {"lavoro": 3000.0, "incisione": 3000.0, "taglio": 0.0, "altro": 0.0}, True)
check("C6 …finché non passa un'altra ora di quel contatore (dopo 3000 s ancora no)", s.scaduti("m") == [])
sc = s.fine_lavoro("m", {"lavoro": 700.0, "incisione": 700.0, "taglio": 0.0, "altro": 0.0}, True)
check("C7 …e dopo un'ora in tutto torna a dirlo", [q["id"] for q in sc] == [pid], sc)
s.fatto("m", pid)
r = s.promemoria("m")[0]
check("C8 «Fatto»: il conto riparte da adesso, con la data di oggi", r["passati"] == 0.0 and not r["scaduto"]
      and r["fatto"] == time.strftime("%Y-%m-%d") and s.scaduti("m") == [], r)
s.fine_lavoro("m", {"lavoro": 1000.0, "incisione": 900.0, "taglio": 0.0, "altro": 0.0}, True)
s.cambia_promemoria("m", pid, "Pulizia lente e ugello", "incisione", 5.0)
r = s.promemoria("m")[0]
check("C9 cambiando nome e ore il conto resta dov'era", (r["nome"], r["ogni"], r["passati"]) == ("Pulizia lente e ugello", 18000.0, 900.0), r)
s.cambia_promemoria("m", pid, "Pulizia lente e ugello", "lavoro", 5.0)
check("C10 cambiando il contatore guardato il conto riparte da adesso", s.promemoria("m")[0]["passati"] == 0.0
      and s.promemoria("m")[0]["conta"] == "lavoro")
check("C11 un cambio non valido non tocca il promemoria; un promemoria che non esiste non dà errori",
      s.cambia_promemoria("m", pid, "", "lavoro", 5.0) is False and s.promemoria("m")[0]["nome"] == "Pulizia lente e ugello"
      and s.fatto("m", "boh") is False and s.togli_promemoria("m", "boh") is False and s.piu_tardi("m", "boh") is False)
s.togli_promemoria("m", pt)
check("C12 tolto un promemoria resta l'altro", [q["id"] for q in s.promemoria("m")] == [pid])
aggiunti = [s.aggiungi_promemoria("m", f"P{k}", "acceso", 1.0) for k in range(contaore.MAX_PROMEMORIA + 3)]
check("C13 al massimo 12 promemoria per macchina, con identificativi diversi",
      len(s.promemoria("m")) == contaore.MAX_PROMEMORIA and aggiunti[-1] is None
      and len({q["id"] for q in s.promemoria("m")}) == contaore.MAX_PROMEMORIA)
s9 = contaore.Contaore(dirp)
check("C14 i promemoria restano riaprendo il programma", [q["id"] for q in s9.promemoria("m")] == [q["id"] for q in s.promemoria("m")])
s.laser_cambiato("m")
check("C15 «Ho cambiato il laser» non tocca i promemoria (guardano le ore della macchina)",
      len(s.promemoria("m")) == contaore.MAX_PROMEMORIA and s.promemoria("m")[0]["conta"] == "lavoro")

# ------------------------------------------------------------------ D. lavori veri sul simulatore
print("D. Lavori veri dalla finestra principale")
finestre = {"n": 0}
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)


def _exec(self):
    finestre["n"] += 1
    finestre["ultima"] = self.windowTitle()
    scelta = finestre.get("premi")
    bottoni = self.buttons()
    self._auto = next((b for b in bottoni if b.text() == scelta), bottoni[0] if bottoni else None)
    return 0


QMessageBox.exec = _exec
QMessageBox.clickedButton = lambda self: getattr(self, "_auto", None)
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import contaore_ui, help_texts, main_window  # noqa: E402


def spin(t=0.05):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def until(fn, t=20.0):
    end = time.time() + t
    while time.time() < end and not fn():
        app.processEvents()
        time.sleep(0.005)
    return fn()


w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.5)
ed, ctl = w.editor, w.ctl
ore = w.ore
KEY = ore.chiave()
w.port_combo.setCurrentIndex(w.port_combo.findData(SIM_PORT))
w.toggle_connection(quiet=True)
check("D0 connessione al simulatore e homing", until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
      and (setattr(ctl.sim, "speedup", 20), ctl.home(), until(lambda: ctl.homed
                                                               and ctl.last_status.get("state") == "Idle", 30))[-1])
ra = RectShape(12, 6)
ra.layer = 1
ra.tf = QTransform.fromTranslate(30, 60)
rb = RectShape(20, 20)
rb.layer = 7
rb.tf = QTransform.fromTranslate(80, 60)
ed.add([ra, rb])
c1 = ed.doc.layer(1)
c1.mode, c1.speed, c1.power_max, c1.passes = "fill", 3000, 30, 1
c7 = ed.doc.layer(7)
c7.mode, c7.speed, c7.power_max, c7.passes = "line", 1200, 80, 1
ed.changed.emit()
spin(0.3)
w.laser.verify_first.setChecked(False)
fin = []
ctl.job_finished.connect(lambda ok, msg: fin.append((ok, msg)))
VEL = 4
ctl.sim.speedup = VEL


def gira(avvia, fermati=None, durante=None):
    """Avvia un lavoro e lo segue fino alla fine misurando, dalla scheda simulata, quanto il laser è stato acceso
    nella zona del riempimento (x < 60) e in quella del taglio. -> (vero, secondi dell'orologio del lavoro)"""
    fin.clear()
    vero = {"incisione": 0.0, "taglio": 0.0}
    avvia()
    t0 = last = time.time()
    while not fin and time.time() - t0 < 120:
        app.processEvents()
        time.sleep(0.008)
        now = time.time()
        dt, last = now - last, now
        if ctl.job_active and ctl.sim.power > 0 and ctl.last_status.get("state") == "Run":
            vero["incisione" if abs(ctl.sim.pos[0]) < 60 else "taglio"] += dt
        if durante is not None:
            durante(time.time() - t0)
        if fermati is not None and ctl.job_active and fermati(time.time() - t0):
            ctl.stop_job()
            fermati = None
    if not fin:  # non deve succedere: il lavoro non è finito in tempo. Si ferma, così le prove dopo non ne risentono
        ctl.stop_job()
        until(lambda: bool(fin), 10)
        fin.clear()
    spin(0.5)
    return vero, (float(ctl.job_clock.active) if ctl.job_clock is not None else 0.0)


def casa():
    """Homing fra un lavoro e l'altro. Si aspetta che l'homing cominci davvero prima di aspettare che finisca: lo
    stato «Idle» letto subito dopo il comando è ancora quello di prima."""
    until(lambda: ctl.last_status.get("state") == "Idle" and not ctl.job_active, 20)
    spin(0.3)
    ctl.sim.speedup = 20
    ctl.home()
    until(lambda: ctl.last_status.get("state") not in ("Idle", None), 3)
    until(lambda: ctl.homed and ctl.last_status.get("state") == "Idle", 40)
    spin(0.3)
    ctl.sim.speedup = VEL


def conti():
    return ore.store.conti(KEY, "tot")


w.build_job()
spin(0.2)
vero, orologio = gira(w.start_job)
check("D1 il simulatore non conta: un lavoro finito sul simulatore non lascia ore né file",
      fin and fin[-1][0] and conti()["lavori"] == 0 and conti()["lavoro"] == 0.0
      and not os.path.exists(ore.store.path), (fin, conti()))
ore.conta_sim = True  # da qui il simulatore fa da macchina vera
casa()
w.build_job()
spin(0.2)
vero, orologio = gira(w.start_job)
c = conti()
check("D2 lavoro finito (riempimento + taglio): un lavoro, arrivato in fondo; il tempo contato è quello "
      "dell'orologio del lavoro", fin and fin[-1][0] and (c["lavori"], c["finiti"]) == (1, 1)
      and abs(c["lavoro"] - orologio) < 0.11 and orologio > 3, (c, orologio))
check("D3 il laser acceso contato è vicino a quello misurato sulla scheda simulata (entro il 20%), diviso fra "
      "incisione e taglio (ognuno entro il 25%)", invarianti(c) and c["altro"] == 0.0
      and abs(c["acceso"] - (vero["incisione"] + vero["taglio"])) < 0.20 * (vero["incisione"] + vero["taglio"])
      and abs(c["incisione"] - vero["incisione"]) < 0.25 * vero["incisione"]
      and abs(c["taglio"] - vero["taglio"]) < 0.25 * vero["taglio"] + 0.15, (c, vero))
intero = dict(c)
# Stop a metà del riempimento
casa()
w.build_job()
spin(0.2)
orologio_meta = intero["lavoro"] * 0.45
vero, orologio = gira(w.start_job, fermati=lambda t: t > orologio_meta)
c2 = conti()
parte = {k: c2[k] - intero[k] for k in contaore.CAMPI}
check("D4 Stop a metà del riempimento: conta come lavoro non finito, per il tempo fatto; incisione sì, taglio no",
      fin and not fin[-1][0] and (c2["lavori"], c2["finiti"]) == (2, 1) and abs(parte["lavoro"] - orologio) < 0.11
      and parte["incisione"] > 0.5 and parte["taglio"] < 0.05 and invarianti(c2)
      and abs(parte["incisione"] - vero["incisione"]) < 0.30 * vero["incisione"] + 0.3, (parte, vero, orologio))
# ripresa dalla riga dove si era arrivati: niente doppio conto
casa()
acked = w._interrupted[1] if getattr(w, "_interrupted", None) else int(len(w.job.lines) * 0.45)
prog = resume.resume_program(w.job.lines, acked, 0)
vero_r, orologio_r = gira(lambda: w._run(prog, ed.doc.plate.uid))
c3 = conti()
somma = {k: c3[k] - intero[k] for k in contaore.CAMPI}
check("D5 ripresa dello stesso lavoro fino in fondo: fermata + ripresa contano, insieme, come il lavoro intero "
      "(incisione e taglio entro il 20%), senza contare due volte la parte già fatta",
      fin and fin[-1][0] and (c3["lavori"], c3["finiti"]) == (3, 2) and invarianti(c3)
      and abs(somma["incisione"] - intero["incisione"]) < 0.20 * intero["incisione"] + 0.3
      and abs(somma["taglio"] - intero["taglio"]) < 0.20 * intero["taglio"] + 0.2
      and abs((c3["lavoro"] - c2["lavoro"]) - orologio_r) < 0.11, (somma, intero, orologio_r))
# pausa: non conta
casa()
w.build_job()
spin(0.2)
stato = {"fase": 0, "t": 0.0}


def con_pausa(t):
    if stato["fase"] == 0 and t > 1.5 and ctl.job_active:
        ctl.feed_hold()
        stato.update(fase=1, t=time.time())
    elif stato["fase"] == 1 and time.time() - stato["t"] > 4.0:
        ctl.resume()
        stato["fase"] = 2


muro0 = time.time()
vero, orologio = gira(w.start_job, durante=con_pausa)
muro = time.time() - muro0
c4 = conti()
check("D6 lavoro con 4 secondi di pausa: il tempo contato non comprende la pausa (è quello del lavoro senza pausa, "
      "entro il 20%) e il laser acceso è quello di un lavoro intero",
      fin and fin[-1][0] and stato["fase"] == 2 and abs((c4["lavoro"] - c3["lavoro"]) - intero["lavoro"]) < 0.2 * intero["lavoro"] + 0.6
      and (c4["lavoro"] - c3["lavoro"]) < muro - 3.0
      and abs((c4["acceso"] - c3["acceso"]) - intero["acceso"]) < 0.2 * intero["acceso"] + 0.3,
      (c4["lavoro"] - c3["lavoro"], intero["lavoro"], muro))
# salvataggio durante il lavoro e programma chiuso male
casa()
w.build_job()
spin(0.2)
visto = {}


def a_meta(t):
    if not visto and t > intero["lavoro"] * 0.5 and ctl.job_active:
        ore.tick()
        visto["file"] = json.load(open(ore.store.path, encoding="utf-8"))["macchine"][KEY].get("in_corso", {})
        visto["tot"] = ore.store.conti(KEY, "tot")["lavoro"]


gira(w.start_job, durante=a_meta)
c5 = conti()
corso = (visto.get("file") or {}).get("principale", {})
check("D7 a metà lavoro la parte fatta finora è sul disco, segnata «in corso» e non ancora nei contatori; a fine "
      "lavoro entra una volta sola e il segno sparisce", corso.get("lavoro", 0) > 1.0 and corso.get("incisione", 0) > 0.3
      and visto["tot"] == c4["lavoro"] and c5["lavori"] == c4["lavori"] + 1
      and abs((c5["lavoro"] - c4["lavoro"]) - intero["lavoro"]) < 0.2 * intero["lavoro"] + 0.6
      and "in_corso" not in json.load(open(ore.store.path, encoding="utf-8"))["macchine"][KEY], (corso, c5, c4))
# un file G-code scritto da FreeLaserCut e riaperto
casa()
percorso_gc = os.path.join(_T, "salvato.gcode")
open(percorso_gc, "w", encoding="utf-8").write("\n".join(w.job.lines) + "\n")
w.job = None
ore._sorgente = None
gira(lambda: w.run_gcode_file(percorso_gc))
c6 = conti()
d6 = {k: c6[k] - c5[k] for k in contaore.CAMPI}
check("D8 lo stesso lavoro salvato in un file ed eseguito con «Esegui un file G-code»: incisione e taglio si "
      "ritrovano dalle righe «; livello» del file (entro il 20% del lavoro fatto dal disegno)",
      fin and fin[-1][0] and abs(d6["incisione"] - intero["incisione"]) < 0.2 * intero["incisione"] + 0.3
      and abs(d6["taglio"] - intero["taglio"]) < 0.2 * intero["taglio"] + 0.2 and d6["altro"] < 0.05, (d6, intero))
casa()
percorso_ext = os.path.join(_T, "esterno.nc")
open(percorso_ext, "w").write("G90 G21\nM4 S0\nG0 X20 Y20\nG1 X60 S500 F1200\nG1 Y40\nG1 X20\nG1 Y20\nM5 S0\n")
gira(lambda: w.run_gcode_file(percorso_ext))
c7_ = conti()
d7 = {k: c7_[k] - c6[k] for k in contaore.CAMPI}
check("D9 un G-code fatto da un altro programma (senza livelli): il laser acceso va tutto in «altro»",
      fin and fin[-1][0] and d7["altro"] > 1.0 and d7["incisione"] == 0.0 and d7["taglio"] == 0.0 and invarianti(c7_), d7)
# un lavoro partito da un'altra strada (come i puntini delle calibrazioni): si conta lo stesso, come «altro»
casa()
fin.clear()
ctl.stream_job(["G90 G21", "M4 S0", "G0 X30 Y30", "G1 X50 S400 F600", "M5 S0"])
until(lambda: bool(fin), 60)
spin(0.5)
c8 = conti()
check("D10 un lavoro mandato senza passare dall'avvio normale (puntini e griglie delle calibrazioni): contato una "
      "volta, come «altro»", c8["lavori"] == c7_["lavori"] + 1 and c8["altro"] > c7_["altro"]
      and c8["incisione"] == c7_["incisione"], (c8, c7_))
w._job_finished(True, "di nuovo")
check("D11 lo stesso lavoro non si conta due volte se la fine arriva due volte", conti() == c8)

# promemoria: a fine lavoro e prima dell'avvio, mai durante; l'avvio non si ferma
del os.environ["FLC_NO_DIALOGS"]
pid = ore.store.aggiungi_promemoria(KEY, "Pulizia della lente", "incisione", 1.0)
ore.store.fine_lavoro(KEY, {"lavoro": 3700.0, "incisione": 3600.0 - 0.4 * intero["incisione"], "taglio": 0.0,
                            "altro": 0.0}, True)  # manca meno di mezzo lavoro alla soglia
casa()
w.build_job()
spin(0.2)
finestre.update(n=0, premi="Avvia")
durante_lavoro = []
gira(w.start_job, durante=lambda t: durante_lavoro.append(finestre["n"]) if ctl.job_active else None)
check("D12 con il promemoria non ancora scaduto il lavoro parte con la sola finestra di conferma di sempre",
      fin and fin[-1][0] and finestre["n"] == 1 and finestre["ultima"] == "Avvio del lavoro", finestre)
spin(0.6)
check("D13 il lavoro ha fatto passare la soglia: a fine lavoro il promemoria è scaduto e la barra di stato lo dice "
      "(nessuna finestra durante il lavoro)", [q["id"] for q in ore.store.scaduti(KEY)] == [pid]
      and (not durante_lavoro or max(durante_lavoro) == 1)
      and until(lambda: "Promemoria di manutenzione" in w.statusBar().currentMessage(), 12),
      (ore.store.scaduti(KEY), w.statusBar().currentMessage()))
casa()
w.build_job()
spin(0.2)
titoli = []
vero_exec = QMessageBox.exec


def spia_exec(self):
    titoli.append((self.windowTitle(), [b.text() for b in self.buttons()], ctl.job_active))
    return vero_exec(self)


QMessageBox.exec = spia_exec
finestre.update(n=0, premi="Più tardi")


def premi(self):  # «Più tardi» al promemoria, «Avvia» alla conferma
    finestre["premi"] = "Più tardi" if self.windowTitle() == "Promemoria di manutenzione" else "Avvia"
    return spia_exec(self)


QMessageBox.exec = premi
gira(w.start_job)
check("D14 al prossimo Avvia il promemoria si presenta UNA volta, prima del lavoro, con «Fatto» e «Più tardi»; "
      "con «Più tardi» il lavoro parte lo stesso e arriva in fondo",
      fin and fin[-1][0] and [t[0] for t in titoli] == ["Promemoria di manutenzione", "Avvio del lavoro"]
      and titoli[0][1] == ["Fatto", "Più tardi"] and not titoli[0][2], titoli)
check("D15 …e dopo «Più tardi» non viene ridetto subito, ma resta da fare nella finestra",
      ore.store.scaduti(KEY) == [] and ore.store.promemoria(KEY)[0]["scaduto"])
ore.store.fine_lavoro(KEY, {"lavoro": 3700.0, "incisione": 3650.0, "taglio": 0.0, "altro": 0.0}, True)
casa()
w.build_job()
spin(0.2)
titoli.clear()


def premi_fatto(self):
    finestre["premi"] = "Fatto" if self.windowTitle() == "Promemoria di manutenzione" else "Avvia"
    return spia_exec(self)


QMessageBox.exec = premi_fatto
gira(w.start_job)
r = ore.store.promemoria(KEY)[0]
check("D16 passata un'altra ora torna a dirlo; con «Fatto» il conto riparte e il lavoro parte comunque",
      fin and fin[-1][0] and titoli and titoli[0][0] == "Promemoria di manutenzione" and not r["scaduto"]
      and r["fatto"] == time.strftime("%Y-%m-%d") and r["passati"] < 60, (titoli, r))
ore.store.fine_lavoro(KEY, {"lavoro": 3700.0, "incisione": 3650.0, "taglio": 0.0, "altro": 0.0}, True)
titoli.clear()
ore.conta_sim = False
sim_zitto = ore.avvisa_prima()
ore.conta_sim = True
w.toggle_connection(quiet=True)
until(lambda: not ctl.connected, 5)
scollegato = ore.avvisa_prima()
w.toggle_connection(quiet=True)
until(lambda: ctl.connected and ctl.last_status.get("state") == "Idle", 8)
check("D17 senza macchina collegata, o sul simulatore che non conta, il promemoria non si presenta (resta per "
      "quando un lavoro può partire davvero)", sim_zitto == [] and scollegato == [] and titoli == []
      and len(ore.store.scaduti(KEY)) == 1, (sim_zitto, scollegato, titoli))
ore.store.fatto(KEY, pid)
QMessageBox.exec = _exec
finestre["premi"] = "Avvia"
os.environ["FLC_NO_DIALOGS"] = "1"

# ------------------------------------------------------------------ E. finestra, menu, aiuto, rapporto
print("E. Finestra e menu")
check("E1 la voce è nel menu Laser, con la sua icona e il suggerimento",
      w.acts["hours"] in w.laser_menu_actions() and w.acts["hours"].text() == "Ore di lavoro e manutenzione…"
      and not w.acts["hours"].icon().isNull() and w.acts["hours"].isVisible() and w.acts["hours"].isEnabled())
from freelasercut import admin  # noqa: E402

check("E2 è per tutti: si vede anche con le funzioni in prova spente", not admin.unlocked(w.qs)
      and w.acts["hours"].isVisible())
w.acts["hours"].trigger()
spin(0.3)
dlg = w._ore_dlg
c = conti()
check("E3 la finestra mostra in grande il laser acceso e sotto incisione, taglio, altro e il tempo dei lavori",
      dlg is not None and dlg.acceso.text() == "Laser acceso: " + contaore.ore_testo(c["acceso"])
      and contaore.ore_testo(c["incisione"]) in dlg.parti.text() and "Taglio" in dlg.parti.text()
      and f"{c['lavori']} lavori" in dlg.lavoro.text() and dlg.acceso.font().pointSizeF() > dlg.parti.font().pointSizeF() * 1.5,
      (dlg.acceso.text(), dlg.parti.text(), dlg.lavoro.text()))
ore.conta_sim = False
dlg.aggiorna()
nota_sim = dlg.nota.text()
ore.conta_sim = True
dlg.aggiorna()
check("E3b collegati al simulatore la finestra dice che i suoi lavori non contano", "simulatore" in nota_sim
      and dlg.nota.text() == "", (nota_sim, dlg.nota.text()))
check("E4 la parte avanzata è chiusa finché non la si chiede", not dlg.avanzate.isVisible()
      and (dlg.b_avanzate.setChecked(True), spin(0.1), dlg.avanzate.isVisible())[-1])
check("E5 il promemoria fatto prima si vede con la sua barra e i pulsanti", len(dlg.righe) == 1
      and dlg.righe[pid][0].text() == "Pulizia della lente" and "mancano" in dlg.righe[pid][2].text()
      and dlg.righe[pid][3].text() == "Fatto" and not dlg.vuoto.isVisible())
nuovo = dlg.nuovo(valori=("Controllo delle cinghie", "taglio", 20.0))
spin(0.1)
check("E6 «Aggiungi…» mette un secondo promemoria nella finestra e nell'archivio", nuovo in dlg.righe
      and len(ore.store.promemoria(KEY)) == 2 and "20 h 00 min" in dlg.righe[nuovo][2].text(), list(dlg.righe))
dlg.cambia(nuovo, valori=("Controllo delle cinghie", "taglio", 5.0))
spin(0.1)
check("E7 «Cambia…» aggiorna la riga", "5 h 00 min" in dlg.righe[nuovo][2].text(), dlg.righe[nuovo][2].text())
dlg.togli(nuovo)
spin(0.1)
check("E8 «Togli» la leva", nuovo not in dlg.righe and len(ore.store.promemoria(KEY)) == 1)
dlg.iniziali.setValue(150.0)
dlg._iniziali()
spin(0.1)
check("E9 ore già fatte prima di FreeLaserCut: entrano nel numero grande e la finestra lo dice",
      "scritte a mano 150 h 00 min" in dlg.parti.text()
      and dlg.acceso.text() == "Laser acceso: " + contaore.ore_testo(conti()["acceso"]), dlg.parti.text())
prima_parz, grande = dlg.parziale.text(), dlg.acceso.text()
dlg.azzera_parziale()
spin(0.1)
check("E10 «Azzera il parziale»: il parziale va a zero, il numero grande no",
      "laser acceso 0 min" in dlg.parziale.text() and dlg.parziale.text() != prima_parz
      and dlg.acceso.text() == grande and "15" in grande, (dlg.parziale.text(), grande))
dlg.laser_cambiato(chiedi=False)
spin(0.1)
check("E11 «Ho cambiato il laser»: questo laser riparte da zero, «tutta la macchina» resta",
      dlg.acceso.text() == "Laser acceso: 0 min"
      and contaore.ore_testo(ore.store.conti(KEY, "tot")["acceso"]) in dlg.totale.text()
      and ore.store.conti(KEY, "tot")["acceso"] > 150 * 3600, (dlg.acceso.text(), dlg.totale.text()))
percorso_csv = os.path.join(_T, "ore.csv")
check("E12 «Esporta in CSV…» scrive il file", dlg.esporta(path=percorso_csv)
      and open(percorso_csv, encoding="utf-8").read().startswith("voce;laser acceso (h)"))
ore.store.fine_lavoro("altra_macchina", {"lavoro": 7200.0, "incisione": 0.0, "taglio": 3600.0, "altro": 0.0}, True, "K40")
dlg.aggiorna()
dlg.macchine.setCurrentIndex(dlg.macchine.findData("altra_macchina"))
spin(0.1)
check("E13 con due macchine si può guardare l'altra; la finestra avvisa che i lavori di adesso vanno a questa",
      dlg.macchine.count() == 2 and dlg.acceso.text() == "Laser acceso: 1 h 00 min" and "K40" in dlg.titolo.text()
      and "i lavori di adesso vanno a" in dlg.nota.text(), (dlg.acceso.text(), dlg.nota.text()))
dlg.macchine.setCurrentIndex(dlg.macchine.findData(KEY))
spin(0.1)
check("E14 la voce ha la scheda d'aiuto e l'etichetta breve nelle sei lingue",
      "hours" in help_texts.HELP and all(x in help_texts.HELP["hours"][1] for x in ("laser acceso", "promemoria", "Avanzate"))
      and len(__import__("freelasercut.ui.cmd_labels", fromlist=["x"]).__dict__.get("LABELS", {}).get("hours", ())) in (0, 6))
from freelasercut import diag  # noqa: E402

riass = diag.summary_text(win=w)
check("E15 nel rapporto per l'assistenza c'è una riga con i totali delle ore", "Ore del laser: laser acceso" in riass,
      [ln for ln in riass.splitlines() if "Ore" in ln])
import ast  # noqa: E402

manca = {}
sorg = open(os.path.join(ROOT, "freelasercut", "ui", "contaore_ui.py"), encoding="utf-8").read()
frasi = [n.args[0].value for n in ast.walk(ast.parse(sorg)) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr"
         and n.args and isinstance(n.args[0], ast.Constant)]
for lg in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", f"{lg}.json"), encoding="utf-8"))
    m_ = [f for f in frasi + ["Ore di lavoro e manutenzione…", help_texts.HELP["hours"][1]] if not cat.get(f)]
    if m_:
        manca[lg] = m_[:3]
check(f"E16 le {len(frasi)} frasi della finestra, la voce di menu e la scheda d'aiuto sono tradotte nelle cinque lingue",
      len(frasi) > 40 and not manca, manca)
dlg.close()
spin(0.2)

# ------------------------------------------------------------------ F. guasti messi apposta
print("F. Guasti voluti")
vero_tick = job_clock.JobClock.tick


def tick_rotto(self, now=None, paused=None):  # le pause contate come lavoro
    return vero_tick(self, now, None)


job_clock.JobClock.tick = tick_rotto
casa()
w.build_job()
spin(0.2)
stato.update(fase=0, t=0.0)
prima_f = conti()
try:
    gira(w.start_job, durante=con_pausa)
finally:
    job_clock.JobClock.tick = vero_tick
dopo_f = conti()
check("F1 se le pause contassero come lavoro, il tempo contato salirebbe di oltre 3 secondi: la prova D6 lo vede",
      (dopo_f["lavoro"] - prima_f["lavoro"]) > intero["lavoro"] + 3.0, (dopo_f["lavoro"] - prima_f["lavoro"], intero["lavoro"]))
vera_dividi = contaore.Piano.dividi
contaore.Piano.dividi = lambda self, secondi, riga=None, da_riga=0: vera_dividi(self, secondi, riga, 0)
try:
    uno_r = pg.dividi(float(pg.tot[meta]) * 1.25, meta)
    due_r = pg.dividi((float(pg.tot[-1]) - float(pg.tot[meta])) * 1.25, None, meta + 1)
finally:
    contaore.Piano.dividi = vera_dividi
check("F2 se una ripresa contasse dall'inizio del lavoro, incisione e taglio non tornerebbero con il lavoro intero: "
      "la prova A13 lo vede", not all(circa(uno_r[k] + due_r[k], d[k], 1e-6) for k in contaore.CAMPI))
vera_fine = contaore_ui.OreLavoro._fine
vero_inizio = contaore_ui.OreLavoro._inizio
vero_avvisa = contaore.Contaore.scaduti


def scoppia(*a, **k):
    raise RuntimeError("guasto voluto")


contaore_ui.OreLavoro._fine = scoppia
contaore_ui.OreLavoro._inizio = scoppia
contaore.Contaore.scaduti = scoppia
casa()
w.build_job()
spin(0.2)
prima_g = dict(ore.store.macchine[KEY]["tot"])
try:
    gira(w.start_job)
finally:
    contaore_ui.OreLavoro._fine = vera_fine
    contaore_ui.OreLavoro._inizio = vero_inizio
    contaore.Contaore.scaduti = vero_avvisa
check("F3 se il contaore si rompe del tutto (inizio, fine e promemoria), il lavoro parte, arriva in fondo e la "
      "macchina resta a posto: le ore non contano quel lavoro, e basta",
      fin and fin[-1][0] and ctl.sim.power == 0 and ore.store.macchine[KEY]["tot"] == prima_g, fin)
check("F4 laser spento alla fine di tutto", ctl.sim.power == 0)

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
esci(0 if ok == len(results) else 1)
