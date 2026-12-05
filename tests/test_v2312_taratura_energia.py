# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — Taratura in un colpo: tetto in energia, non in percentuale (Ale, 5/12/2026; sicurezza).

Che cosa era successo (Longer B1 40W, compensato 3 mm): la scala del primo giro arrivava al 100 % qualunque fossero
laser e velocità. A 1500 mm/min sono 18 J/mm², venti volte un'incisione normale: pezzo bucato, macchina in protezione.
E la finestra diceva «2–6 minuti» quando un giro solo ne durava 17.

A. i numeri delle tabelle ufficiali: energia, riferimento per materiale, terzo dell'energia di taglio, il caso di Ale;
B. matrice watt × materiale × spessore × velocità × interlinea × passate: l'energia di OGNI cella del primo giro sta
   sotto il tetto; senza watt non c'è nessun piano;
C. si sale solo se la misura lo chiede, al massimo al doppio, mai oltre il massimo del materiale; scala fine e
   «troppo scuro» non salgono mai;
D. dopo una fermata la potenza massima è la metà, mai le stesse potenze;
E. ultima difesa: il lavoro di un giro con una cella oltre il limite non si genera; nel G-code vero la S più alta è
   quella del tetto;
F. velocità di prova proposta; G. la finestra: watt chiesti se non noti, proposta della velocità, tempo calcolato,
   avviso per le prove lunghe, fermata, «Applica» scrive anche la velocità; T. traduzioni; X. guasti voluti.
Uso: python tests/test_v2312_taratura_energia.py [classica|banco]
"""
import itertools
import json
import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
DOMANDE = []
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
RISPOSTA = [QMessageBox.Yes]
QMessageBox.question = staticmethod(lambda *a, **k: (DOMANDE.append(a[2] if len(a) > 2 else ""), RISPOSTA[0])[1])

from freelasercut.core import taratura as T  # noqa: E402
from freelasercut.core import taratura_limiti as L  # noqa: E402
from freelasercut.core.document import CutSettings, RectShape  # noqa: E402
from freelasercut.core.gcode import JobOptions  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402

MATERIALI = list(T.MATERIALI)

# ------------------------------------------------------------------ A: i numeri
print("A. I numeri delle tabelle ufficiali")
check("A1 energia: 46 W al 100 % a 1500 mm/min con interlinea 0,1 mm = 18,4 J/mm²; al 37 % = 6,8",
      abs(L.energia(46, 100, 1500, 0.1) - 18.4) < 1e-9 and abs(L.energia(46, 37, 1500, 0.1) - 6.808) < 1e-9)
check("A2 andata e ritorno: la potenza che dà un'energia, con 1, 2 e 4 passate", all(
    abs(L.energia(w, L.potenza_per(e, w, v, d, n), v, d, n) - e) < 1e-9
    for w, e, v, d, n in ((5, 0.3, 800, 0.1, 1), (20, 2.9, 3000, 0.08, 2), (46, 6.0, 6000, 0.1, 4))))
uff = L.energie_ufficiali("legno")
check("A3 incisioni ufficiali del legno: 21 righe fra 0,41 e 1,32 J/mm² (Acmer P2 10 W tiglio = 0,83; AlgoLaser 40 W "
      "tiglio = 0,80; Genmitsu 40 W = 0,69)", len(uff) == 21 and abs(min(uff) - 0.411) < 0.005
      and abs(max(uff) - 1.32) < 0.005 and abs(uff[0] - 0.8333) < 1e-3 and any(abs(x - 0.8) < 1e-9 for x in uff)
      and any(abs(x - 0.6857) < 1e-3 for x in uff), (len(uff), min(uff), max(uff)))
check("A4 riferimento del legno = 75° percentile = 0,96 J/mm²; primo giro fino a 3 volte (2,9), mai oltre 6 volte (5,8)",
      abs(L.riferimento("legno") - 0.96) < 1e-9 and L.TETTO_VOLTE == 3 and L.MASSIMO_VOLTE == 6)
dentro = all(min(L.energie_ufficiali(m)) <= L.riferimento(m) <= max(L.energie_ufficiali(m)) for m in L.INCISIONE)
check("A5 ogni materiale con tabella: riferimento dentro le sue righe ufficiali; tutti più bassi del legno, tranne "
      "l'alluminio anodizzato", dentro and all(L.riferimento(m) < L.riferimento("legno")
                                               for m in L.INCISIONE if m not in ("legno", "anodizzato")),
      {m: round(L.riferimento(m), 2) for m in L.INCISIONE})
piu_basso = min(L.riferimento(m) for m in L.INCISIONE)
check("A6 senza tabella (sughero, ardesia, altro): il riferimento più basso fra quelli noti",
      all(L.riferimento(m) == piu_basso for m in L.SENZA_TABELLA) and set(L.SENZA_TABELLA) == set(MATERIALI) - set(L.INCISIONE))
ale = L.limiti("legno", 3.0, 0.1)
pct = L.potenza_per(ale.giro1, 46, 1500, 0.1)
check("A7 il caso di Ale (compensato 3 mm, 46 W, 1500 mm/min, 0,1 mm): tetto del primo giro 2,88 J/mm² = 15,7 % "
      "(era 100 %); in tutto mai oltre 3,33 J/mm² (il terzo dell'energia di taglio)",
      abs(ale.giro1 - 2.88) < 1e-6 and abs(pct - 15.65) < 0.01 and abs(ale.massimo - 3.3333) < 1e-3
      and abs(ale.taglio - 3.3333) < 1e-3, (ale, pct))
check("A8 taglio: l'energia più bassa che taglia il legno è 0,33 J per mm² di parete (5 W, 3 mm, 240 mm/min all'80 %)",
      abs(L.parete_min("legno") - 1.0 / 3.0) < 1e-9)
check("A9 il terzo dell'energia di taglio cresce con lo spessore e cala con il solco più largo",
      L.tetto_taglio("legno", 1, 0.1)[0] < L.tetto_taglio("legno", 3, 0.1)[0] < L.tetto_taglio("legno", 6, 0.1)[0]
      and L.tetto_taglio("legno", 3, 0.2)[0] < L.tetto_taglio("legno", 3, 0.1)[0])
check("A10 spessore non scritto: si usa il più sottile delle tabelle (legno 2 mm, carta 0,1 mm)",
      L.tetto_taglio("legno", 0, 0.1) == L.tetto_taglio("legno", 2, 0.1) and L.limiti("carta", 0, 0.1).spessore == 0.1)
check("A11 pietra e alluminio anodizzato non si tagliano: valgono solo i primi due limiti",
      L.limiti("ardesia", 8, 0.1).taglio is None and L.limiti("anodizzato", 1, 0.1).taglio is None
      and L.limiti("anodizzato", 1, 0.1).massimo == 6 * L.riferimento("anodizzato"))
piu_stretto = min(L.tetto_taglio(m, 3, 0.1)[0] for m in L.TAGLIO)
check("A12 «altro»: per il taglio il limite più stretto fra tutti i materiali a quello spessore",
      L.tetto_taglio("altro", 3, 0.1)[0] == piu_stretto)


class Punto:
    def __init__(self, x, y):
        self.spot_x_mm, self.spot_y_mm = x, y


check("A13 solco: il lato più largo del punto del laser (B1: 0,08 × 0,1 → 0,1), fra 0,08 e 0,2; 0,15 se non si sa",
      [L.solco(Punto(0.08, 0.1)), L.solco(Punto(0.03, 0.03)), L.solco(Punto(0.5, 0.1)), L.solco(Punto(0, 0)),
       L.solco(object())] == [0.1, 0.08, 0.2, 0.15, 0.15])
check("A14 il primo giro e il massimo non superano mai il terzo dell'energia di taglio, per nessun materiale e "
      "spessore", all(lim.taglio is None or (lim.giro1 <= lim.taglio and lim.massimo <= lim.taglio)
                      for lim in (L.limiti(m, s, k) for m in MATERIALI for s in (0, 0.2, 1, 3, 6, 12)
                                  for k in (0.08, 0.1, 0.15, 0.2))))

# ------------------------------------------------------------------ B: la matrice
print("B. Matrice: energia di ogni cella del primo giro")
fuori, senza_piano, casi, pieni = [], 0, 0, 0
for w, m, s, v, d, n in itertools.product((5, 10, 20, 40), MATERIALI, (0, 0.2, 1, 3, 6), (1000, 1500, 3000, 6000, 10000),
                                          (0.05, 0.1, 0.2), (1, 2)):
    casi += 1
    lim = L.limiti(m, s, 0.1)
    cond = T.Condizioni(velocita=v, interlinea=d, passate=n, watt=w)
    piano = T.giro1(cond, lim)
    if piano is None:
        senza_piano += 1
        if L.potenza_per(lim.giro1, w, v, d, n) >= 2 * T.P_MIN:  # si poteva fare e non si è fatto
            fuori.append(("niente piano", w, m, s, v, d, n))
        continue
    en = [cond.energia(p, piano.passate) for p in piano.potenze]
    if (len(piano.potenze) != T.CELLE_SCALA or max(en) > lim.giro1 * 1.0001 or min(piano.potenze) < T.P_MIN
            or max(piano.potenze) > 100.0 or piano.potenze != sorted(piano.potenze) or piano.passate != n
            or piano.ripeti not in piano.potenze):
        fuori.append((w, m, s, v, d, n, max(en), lim.giro1))
    # la scala arriva davvero al tetto (non resta molto sotto), salvo quando il laser al 100 % non ci arriva
    if max(piano.potenze) < 100.0 and max(en) < 0.97 * lim.giro1:
        fuori.append(("resta sotto", w, m, s, v, d, n, max(en), lim.giro1))
    pieni += max(piano.potenze) >= 100.0
check(f"B1 {casi} combinazioni (watt 5–40 × 10 materiali × 5 spessori × 5 velocità × 3 interlinee × 1–2 passate): "
      f"nessuna cella oltre il tetto del materiale, scala di 8 potenze crescenti da almeno {T.P_MIN:g} %",
      casi == 6000 and not fuori, fuori[:4])
check("B2 dove nemmeno la potenza più bassa sta sotto il tetto non c'è nessun piano (serve più velocità), e sono una "
      "minoranza", 0 < senza_piano < casi * 0.35, (senza_piano, casi))
check("B3 solo i laser deboli a velocità alte arrivano al 100 %", 0 < pieni < casi * 0.5, pieni)
senza_watt = [T.giro1(T.Condizioni(velocita=v, watt=0), L.limiti(m, 3, 0.1)) for m in MATERIALI for v in (1500, 6000)]
check("B4 watt non noti: nessun piano, per nessun materiale; e l'energia di una cella risulta infinita (nessun "
      "controllo può passare per caso)", all(p is None for p in senza_watt)
      and T.Condizioni(watt=0).energia(1.0) == float("inf"))
c_ale = T.Condizioni(velocita=1500, interlinea=0.1, watt=46)
p_ale = T.giro1(c_ale, ale)
check("B5 il caso di Ale: potenze da 0,52 a 15,65 % (erano 3–100 %), cioè da 0,1 a 2,88 J/mm²",
      p_ale.potenze[0] == 0.52 and p_ale.potenze[-1] == 15.65 and abs(c_ale.energia(15.65) - 2.88) < 0.01, p_ale.potenze)

# ------------------------------------------------------------------ C: si sale solo se la misura lo chiede
print("C. I giri dopo")


class An:
    def __init__(self, esito, ginocchio=None):
        self.esito, self.ginocchio = esito, ginocchio


salti, oltre, finiti = [], [], 0
for w, m, s, v in itertools.product((5, 20, 46), MATERIALI, (1, 3, 6), (1500, 6000)):
    lim = L.limiti(m, s, 0.1)
    cond = T.Condizioni(velocita=v, interlinea=0.1, watt=w)
    piano = T.giro1(cond, lim)
    if piano is None:
        continue
    giro = 1
    while piano is not None:
        prima = T.energia_piu_alta(piano, cond)
        dopo = T.prossimo(An("non_arriva"), piano, giro, lim, cond)
        if dopo is None:
            finiti += 1
            break
        e = T.energia_piu_alta(dopo, cond)
        if e > 2.0 * prima * 1.0001 or e <= prima:
            salti.append((w, m, s, v, prima, e))
        if e > lim.massimo * 1.0001 or max(dopo.potenze) > 100.0:
            oltre.append((w, m, s, v, e, lim.massimo))
        piano, giro = dopo, giro + 1
check("C1 «non arriva al pieno»: ogni giro sale al massimo al doppio dell'energia più alta già provata (potenza × "
      "passate), in 180 casi", not salti, salti[:3])
check("C2 …e non supera mai il massimo del materiale; arrivati lì (o al terzo giro) la taratura si ferma",
      not oltre and finiti > 100, (oltre[:3], finiti))
lim5 = L.limiti("legno", 6, 0.1)
c5 = T.Condizioni(velocita=3000, interlinea=0.1, watt=5)  # al 100 % dà 1 J/mm²: sotto il tetto di 2,88
p1 = T.giro1(c5, lim5)
p2 = T.prossimo(An("non_arriva"), p1, 1, lim5, c5)
check("C3 le passate si raddoppiano solo quando in una passata il laser non arriva a quell'energia (5 W a 3000: il "
      "100 % è 1 J/mm², il giro dopo fa 2 passate fino a 2 J/mm²)", max(p1.potenze) == 100.0 and p1.passate == 1
      and p2.passate == 2 and abs(T.energia_piu_alta(p2, c5) - 2.0) < 0.01, (p1.potenze, p2 and (p2.potenze, p2.passate)))
p2a = T.prossimo(An("non_arriva"), p_ale, 1, ale, c_ale)
check("C4 nel caso di Ale la salita è con una passata sola e si ferma a 3,33 J/mm² (18,1 %), non al 100 %",
      p2a.passate == 1 and abs(max(p2a.potenze) - 18.11) < 0.02 and T.prossimo(An("non_arriva"), p2a, 2, ale, c_ale) is None,
      (p2a.potenze, p2a.passate))
fine = T.prossimo(An("ok", ginocchio=6.0), p_ale, 1, ale, c_ale)
check("C5 punto trovato: la scala fine resta dentro le potenze già provate (non sale)",
      fine is not None and max(fine.potenze) <= max(p_ale.potenze) and fine.passate == 1, fine and fine.potenze)
nero = T.prossimo(An("nero"), T.Piano([5, 6, 7, 8, 9, 10, 11, 12], 1, 9), 1, ale, c_ale)
check("C6 «già la potenza più bassa dà il pieno»: la scala dopo è più bassa di quella di prima",
      nero is not None and max(nero.potenze) <= 12 and min(nero.potenze) < 5, nero and nero.potenze)
check("C7 senza watt il giro dopo non esiste", T.prossimo(An("non_arriva"), p_ale, 1, ale, T.Condizioni(velocita=1500)) is None)

# ------------------------------------------------------------------ D: dopo una fermata
print("D. Dopo una fermata")
d1 = T.dopo_fermata(p_ale)
check("D1 la potenza più alta è la metà di prima (7,82 % invece di 15,65), stesse passate, otto celle",
      d1.potenze[-1] == 7.82 and d1.passate == p_ale.passate and len(d1.potenze) == 8 and d1.potenze != p_ale.potenze
      and max(d1.potenze) <= max(p_ale.potenze) / 2, d1.potenze)
giri, p = 0, p_ale
while p is not None and giri < 20:
    p, giri = T.dopo_fermata(p), giri + 1
check("D2 fermata dopo fermata si scende sempre, finché più in basso non si può (poi niente piano)", 3 <= giri < 10, giri)
check("D3 i limiti dimezzati valgono anche per i giri dopo", abs(ale.scalati(0.5).massimo - ale.massimo / 2) < 1e-12
      and abs(ale.scalati(0.5).giro1 - ale.giro1 / 2) < 1e-12)

# ------------------------------------------------------------------ E: ultima difesa, il generatore
print("E. Il lavoro del giro")
prof = MachineProfile()
cs = CutSettings(mode="fill")
cs.speed, cs.interval, cs.passes = 1500.0, 0.1, 1
t = T.tessera(50, 50, 5.0)
ordine = T.assegna(t, 0, p_ale.potenze, 1, p_ale.ripeti)
job = T.lavoro(prof, cs, ordine, JobOptions(), 46.0, ale.massimo)
esse = [float(x) for r in job.lines for x in re.findall(r"S(\d+(?:\.\d+)?)", r)]
check("E1 nel G-code vero del giro la S più alta è quella del tetto (15,65 % di S1000 = 156,5), non 1000",
      esse and abs(max(esse) - 15.65 / 100 * prof.s_max) <= 1.0, max(esse) if esse else None)
vecchia = T.assegna(T.tessera(50, 50, 5.0), 0, T.potenze_log(3, 100, 8), 1, 22.25)
try:
    T.lavoro(prof, cs, vecchia, JobOptions(), 46.0, ale.massimo)
    rifiutato = ""
except ValueError as ex:
    rifiutato = str(ex)
check("E2 la scala di prima (3–100 %) su questa macchina: il lavoro NON si genera, e l'errore dice l'energia",
      "oltre il limite" in rifiutato and "J/mm²" in rifiutato, rifiutato)
try:
    T.lavoro(prof, cs, ordine, JobOptions(), 0.0, ale.massimo)
    rifiutato = ""
except ValueError as ex:
    rifiutato = str(ex)
check("E3 con un limite ma senza watt il lavoro non si genera", bool(rifiutato))
doppie = T.assegna(T.tessera(50, 50, 5.0), 0, p2a.potenze, 2, p2a.ripeti)  # le passate raddoppiate «come prima»
try:
    T.lavoro(prof, cs, doppie, JobOptions(), 46.0, ale.massimo)
    rifiutato = ""
except ValueError as ex:
    rifiutato = str(ex)
check("E4 stesse potenze con le passate raddoppiate oltre il massimo: rifiutato", bool(rifiutato))
t5, t10 = T.tessera(0, 0, 5.0), T.tessera(0, 0, 10.0)
check("E5 celle quadrate da 8 mm in su (prima larghe il doppio): 10 × 10 invece di 20 × 10; mai più strette di 8 mm",
      (t10.w, t10.h) == (10.0, 10.0) and (t5.w, t5.h) == (8.0, 5.0))
s_q = T.tempo_giro(prof, cs, T.tessera(50, 50, 10.0), p_ale, JobOptions(), 46.0, ale.massimo)
larga = T.tessera(50, 50, 10.0)
for c in larga.celle:
    c.x, c.w = larga.x0 + T.BORDO + (c.posto % T.COLONNE) * (20.0 + T.GAP), 20.0
s_l = T.tempo_giro(prof, cs, larga, p_ale, JobOptions(), 46.0, ale.massimo)
check(f"E6 il tempo di un giro viene dal generatore vero; con le celle quadrate è almeno il 30 % in meno "
      f"({s_q / 60:.1f} contro {s_l / 60:.1f} minuti)", 0 < s_q < 0.7 * s_l, (s_q, s_l))

# ------------------------------------------------------------------ F: velocità di prova
print("F. Velocità di prova")
V = L.velocita_di_prova
check("F1 a 1500 mm/min e 0,1 mm: 46 W → 6000 mm/min, 40 W → 5000; 20, 10 e 5 W nessuna proposta",
      [V(w, "legno", 0.1, 1500) for w in (46, 40, 20, 10, 5)] == [6000.0, 5000.0, None, None, None])
check("F2 alla velocità proposta il riferimento cade intorno al 20 % di potenza (fra 15 e 25)",
      all(15 <= L.potenza_per(L.riferimento("legno"), w, V(w, "legno", 0.1, 1500), 0.1) <= 25 for w in (40, 46, 60)))
check("F3 se la velocità del livello va già bene (46 W a 3000: 10,4 %) niente proposta; nemmeno senza watt",
      V(46, "legno", 0.1, 3000) is None and V(0, "legno", 0.1, 1500) is None and V(None, "legno", 0.1, 1500) is None)
check("F4 mai oltre la velocità massima data, e niente proposta se il guadagno è meno del 20 %",
      V(46, "legno", 0.1, 1500, massima=4000) == 4000 and V(46, "legno", 0.1, 1500, massima=1700) is None)

# ------------------------------------------------------------------ G: la finestra
print("G. La finestra")
from freelasercut.ui import main_window as mw  # noqa: E402
from freelasercut.ui.dialogs_taratura import TaraturaDialog  # noqa: E402

w = mw.MainWindow()
mw.apply_look(app) if hasattr(mw, "apply_look") else None
w.show()
app.processEvents()
forma = RectShape(40, 30)
forma.tf.translate(200, 200)
w.editor.add([forma])
liv = w.editor.doc.layer(forma.layer)
liv.mode, liv.speed, liv.power_max, liv.interval, liv.passes = "fill", 1500.0, 40.0, 0.1, 1
T.ppm_camera = lambda model, x, y: 6.0  # la camera finta vede 6 pixel per mm, ovunque
T.dentro_camera = lambda model, zona: True


def finestra():
    d = TaraturaDialog(w)
    d.camera = lambda: (object(), object())
    d.show()
    d.riempi_livelli()
    d.tipo.setCurrentIndex(d.tipo.findData("legno"))
    d.spessore.setValue(3.0)
    d.x0.setValue(60.0)
    d.y0.setValue(60.0)
    d.aggiorna()
    app.processEvents()
    return d


dlg = finestra()
watt = dlg._watt()
check("G1 il B1 del profilo dichiara 44–48 W: si usa il valore più alto (48, percentuali più basse) e il campo dei "
      "watt non si vede", watt == 48.0 and dlg.watt.isHidden() and dlg.watt_lbl.isHidden(), watt)
proposta = L.velocita_di_prova(48, "legno", 0.1, 1500, 0.8 * min(w.profile.max_rate_x, w.profile.max_rate_y))
check("G2 a 1500 mm/min con 48 W la finestra propone la velocità di prova, senza accettarla da sola",
      proposta and not dlg.vel_riga.isHidden() and not dlg.vel_box.isChecked() and dlg.vel_prova is None
      and f"{proposta:.0f}"[:1] in dlg.vel_box.text() and "troppo forte" in dlg.vel_nota.text(),
      (proposta, dlg.vel_box.text()))
testo = dlg.stato.text()
piano = T.giro1(dlg._cond(), dlg._limiti())
lim_w = L.limiti("legno", 3.0, L.solco(w.profile))
atteso = int(L.potenza_per(lim_w.giro1, 48, 1500, 0.1) * 100) / 100.0
check(f"G3 la riga di stato dice che cosa farà il primo giro: potenze (fino a {atteso:g} %, non 100: il tetto in "
      "energia con il punto del laser di questo profilo), energia più alta, quante volte un'incisione normale, e la "
      "durata", max(piano.potenze) == atteso and atteso <= 15.0 and f"a {atteso:g} %" in testo
      and "J/mm²" in testo and "volte un'incisione normale" in testo and "Durata: circa" in testo, testo)
st = dlg._stima()
minuti = max(1, int(round(st[0] * st[1] / 60.0)))
check("G4 il tempo è calcolato dal lavoro vero (giri previsti 2), ed è quello scritto sul pulsante «In un colpo»",
      st[1] == 2 and st[0] > 30 and f"circa {minuti} min" in dlg.b_colpo.text() and f"circa {minuti} minuti" in testo,
      (st, dlg.b_colpo.text()))
sorg = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_taratura.py"), encoding="utf-8").read()
cataloghi = "".join(open(os.path.join(ROOT, "freelasercut", "locale", x + ".json"), encoding="utf-8").read()
                    for x in ("en", "es", "fr", "pt", "de"))
check("G5 la scritta fissa «2–6 minuti» non c'è più, né nel programma né nelle traduzioni",
      "2–6" not in sorg and "2–6 minuti" not in cataloghi and "2-6" not in sorg)
dlg.vel_box.setChecked(True)
app.processEvents()
cond = dlg._cond()
job = dlg._prepara_giro()
check("G6 accettata con un clic: la prova si fa alla velocità proposta (condizioni, scala più alta in %, stesso tetto "
      "in energia, righe del lavoro)", dlg.vel_prova == proposta and cond.velocita == proposta
      and abs(T.energia_piu_alta(dlg.piano, cond) - T.energia_piu_alta(piano, T.Condizioni(velocita=1500, watt=48))) < 0.05
      and any(f"F{proposta:.0f}" in r for r in job.lines) and not any("F1500" in r for r in job.lines),
      (dlg.vel_prova, cond.velocita, dlg.piano.potenze))
check("G7 il livello non è stato toccato dalla prova (resta a 1500 mm/min)", liv.speed == 1500.0)


class Ris:
    potenza, potenza_min, passate, fiducia, testo = 12.5, None, 1, "alta", ""


class AnOk:
    fiducia, motivi = "alta", []


vero_ris = T.risultato
T.risultato = lambda an, cond_: Ris
dlg.analisi = AnOk
applicato = dlg.applica()
check("G8 «Applica al livello» scrive la potenza trovata INSIEME alla velocità della prova, e lo dice",
      applicato and liv.power_max == 12.5 and liv.speed == proposta and "velocità" in w.statusBar().currentMessage(),
      (liv.power_max, liv.speed, w.statusBar().currentMessage()))
w.editor.undo()
liv = w.editor.doc.layer(forma.layer)
check("G9 Annulla rimette potenza e velocità di prima", liv.power_max == 40.0 and liv.speed == 1500.0, (liv.power_max, liv.speed))
T.risultato = vero_ris
dlg.analisi = None
dlg.vel_box.setChecked(False)
dlg.close()

# fermata
dlg = finestra()
dlg._prepara_giro()
prima = list(dlg.piano.potenze)
mass = dlg._limiti().massimo
dlg._aspetta = 0
dlg._fine_lavoro(False, "Stop")
check("G10 giro fermato (Stop, allarme, protezione): il giro dopo ha la potenza massima dimezzata, mai le stesse "
      "potenze, i limiti restano dimezzati e la finestra lo dice", dlg.piano and max(dlg.piano.potenze) <= max(prima) / 2
      and dlg.piano.potenze != prima and abs(dlg._limiti().massimo - mass / 2) < 1e-9 and "metà della potenza" in dlg.stato.text()
      and dlg.giro == 1, (prima, dlg.piano and dlg.piano.potenze, dlg.stato.text()[-140:]))
job2 = dlg._prepara_giro()
esse = [float(x) for r in job2.lines for x in re.findall(r"S(\d+(?:\.\d+)?)", r)]
check("G11 …e nel lavoro del giro dopo la S più alta è la metà", abs(max(esse) - max(prima) / 2 / 100 * w.profile.s_max) <= 1.0,
      max(esse))
dlg.close()

# watt non noti
ottica = w.profile.optical_power
w.profile.optical_power = ""
w.set_material_watts(0)
dlg = finestra()
check("G12 profilo senza watt: compare il campo «Potenza del laser», la taratura non parte e dice che cosa scrivere",
      dlg._watt() == 0 and not dlg.watt.isHidden() and not dlg.b_giro.isEnabled()
      and "potenza ottica del laser" in dlg.stato.text() and dlg.mostra_sul_piano() is None, dlg.stato.text())
dlg.watt.setValue(20.0)
app.processEvents()
atteso20 = int(L.potenza_per(lim_w.giro1, 20, 1500, 0.1) * 100) / 100.0
check("G13 scritti 20 W: la taratura è pronta, la scala è quella di un 20 W (stesso tetto in energia, percentuale più "
      "alta di quella del 48 W), e i watt restano ricordati per questa macchina", dlg._watt() == 20.0
      and dlg.b_giro.isEnabled() and max(T.giro1(dlg._cond(), dlg._limiti()).potenze) == atteso20 > atteso * 2.3
      and w.material_watts() == 20.0
      and dlg.vel_riga.isHidden(), (dlg._watt(), dlg.stato.text()))
dlg.close()
w.set_material_watts(0)
w.profile.optical_power = ottica

# prova lunga
w.set_material_watts(5.0)
liv.speed = 400.0
dlg = finestra()
st = dlg._stima()
DOMANDE.clear()
RISPOSTA[0] = QMessageBox.No
dlg._problemi = lambda per_partire=True: None  # qui non c'è una macchina collegata: si guarda solo la domanda
partito = dlg.avvia_giro()
check("G14 prova lunga (5 W a 400 mm/min: più di 8 minuti): lo scrive, e prima di partire lo chiede; con «No» non parte",
      st and st[0] * st[1] > T.TEMPO_LUNGO and "prova lunga" in dlg.stato.text() and len(DOMANDE) == 1
      and "durerà circa" in DOMANDE[0] and partito is False and dlg.giro == 0, (st, DOMANDE[:1], dlg.stato.text()[-120:]))
RISPOSTA[0] = QMessageBox.Yes
dlg.close()
w.set_material_watts(0)
liv.speed = 1500.0

# carta sottile a bassa velocità: nemmeno la potenza minima sta sotto il tetto
dlg = finestra()
dlg.tipo.setCurrentIndex(dlg.tipo.findData("carta"))
dlg.spessore.setValue(0.2)
app.processEvents()
check("G15 carta da 0,2 mm con 48 W a 1500 mm/min: non parte e dice di alzare la velocità", not dlg.b_giro.isEnabled()
      and "troppa energia" in dlg.stato.text() and dlg.mostra_sul_piano() is None, dlg.stato.text())
dlg.close()

# ------------------------------------------------------------------ T: traduzioni
print("T. Traduzioni")
CHIAVI = [k for k in re.findall(r'tr\(\s*((?:"[^"]*"\s*)+)', sorg)]
CHIAVI = ["".join(re.findall(r'"([^"]*)"', k)).replace("\\n", "\n") for k in CHIAVI]
nuove = [k for k in CHIAVI if any(x in k for x in ("J/mm²", "troppa energia", "potenza ottica", "Potenza ottica",
                                                   "Fai la prova a", "troppo forte", "circa {0} min", "prova lunga",
                                                   "durerà circa", "metà della potenza", "con la camera",
                                                   "Potenza del laser", "Velocità della prova", "velocità {0}",
                                                   "Il giro non parte"))]
mancano = []
for lingua in ("en", "es", "fr", "pt", "de"):
    cat = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    for k in nuove:
        if not cat.get(k) or cat[k] == k:
            mancano.append((lingua, k[:36]))
check(f"T1 i {len(nuove)} testi nuovi della finestra sono tradotti nelle cinque lingue", len(nuove) >= 14 and not mancano,
      (len(nuove), mancano[:5]))

# ------------------------------------------------------------------ X: guasti voluti
print("X. Guasti voluti")
vero = T.giro1
T.giro1 = lambda cond_, lim_, watt=None: T.Piano(T.potenze_log(3, 100, 8), cond_.passate, 22.25, "tetto in %")
guasto = T.giro1(c_ale, ale)
sopra = max(c_ale.energia(p) for p in guasto.potenze) > ale.giro1 * 5
try:
    T.lavoro(prof, cs, T.assegna(T.tessera(50, 50, 5.0), 0, guasto.potenze, 1, 22.25), JobOptions(), 46.0, ale.massimo)
    passa = True
except ValueError:
    passa = False
T.giro1 = vero
check("X1 guasto «tetto in % come prima»: le celle superano di molte volte il tetto in energia (B1 lo vede) e il "
      "generatore rifiuta il lavoro (E2)", sopra and not passa)
largo = L.Limiti("legno", ale.riferimento, ale.giro1, 1e9, None, None)
p, e0, giro = p_ale, T.energia_piu_alta(p_ale, c_ale), 1
while True:
    q = T.prossimo(An("non_arriva"), p, giro, largo, c_ale)
    if q is None:
        break
    p, giro = q, giro + 1
check("X2 guasto «nessun massimo»: salendo di giro in giro si va oltre il massimo del materiale (C2 lo vede)",
      T.energia_piu_alta(p, c_ale) > ale.massimo * 1.5, T.energia_piu_alta(p, c_ale))
doppio = T.Piano(list(p_ale.potenze), p_ale.passate * 2, p_ale.ripeti, "passate raddoppiate come prima")
check("X3 guasto «passate raddoppiate senza guardare l'energia»: 5,8 J/mm² contro un massimo di 3,3 (C2 ed E4 lo "
      "vedono)", T.energia_piu_alta(doppio, c_ale) > ale.massimo * 1.5)
vero = T.dopo_fermata
T.dopo_fermata = lambda piano_: piano_
dlg = finestra()
dlg._prepara_giro()
prima = list(dlg.piano.potenze)
dlg._aspetta = 0
dlg._fine_lavoro(False, "allarme")
T.dopo_fermata = vero
check("X4 guasto «stesso piano dopo l'allarme»: il giro dopo rifarebbe le stesse potenze (G10 lo vede)",
      dlg.piano and dlg.piano.potenze == prima)
dlg.close()
vero = L.TETTO_VOLTE
L.TETTO_VOLTE = 30.0
check("X5 guasto «tetto a 30 volte l'incisione ufficiale»: il caso di Ale tornerebbe sopra il 15,7 % (A7 lo vede; il "
      "terzo dell'energia di taglio lo tiene comunque a 18 %)", L.potenza_per(L.limiti("legno", 3, 0.1).giro1, 46, 1500, 0.1) > 18)
L.TETTO_VOLTE = vero

ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
w._dirty = False
w.close()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
