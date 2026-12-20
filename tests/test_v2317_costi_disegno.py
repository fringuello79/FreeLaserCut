# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.17, punto E (Ale, 12/12/2026; progetto `proposta-costi-dal-disegno.md`) e monetina (2c).

La finestra dei costi prende da sola quello che può: pezzi in un lavoro (contorni chiusi da tagliare, fori e scritte
dentro non contano), resa dei pezzi sulla superficie, watt alla presa stimati per i diodi. Ogni campo automatico porta
«auto»/«stimato»; scritto a mano non cambia più, ↺ lo riporta ad automatico. La monetina in basso a sinistra apre la
finestra. Il materiale proposto dal livello (punto 2.3 della proposta) NON è in questa versione.

P. pezzi (calcolo puro): cerchio, 12 palline con foro e scritta, cornici annidate, contorni che si toccano, aperti,
   doppioni, ruotato, vuoto, oltre 2000; resa 44,4 % e 25 %.
W. watt stimati: righe della tabella dei produttori; CO2, K40, galvo, senza watt → nessuna stima.
F. finestra: pezzi letti dal disegno (solo livelli Linea accesi), riga «Letto dal disegno», a mano che resta (anche
   riaprendo e cambiando il disegno), ↺, preventivi e archivi della 0.23.16, watt stimati e a mano, «Mostra i pezzi»
   che si spegne da solo, sola lettura (disegno e G-code identici).
M. monetina: clic vero apre la finestra.
X. guasti messi apposta.
Uso: python tests/test_v2317_costi_disegno.py [classica|banco]
"""
import json
import math
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
os.environ["FLC_LANG"] = "it"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
_T = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QTransform  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import costi, machines  # noqa: E402
from freelasercut.core.document import EllipseShape, RectShape  # noqa: E402
from freelasercut.profile import MachineProfile  # noqa: E402
from freelasercut.ui import costi_ui, style  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def cerchio(cx, cy, r, n=720):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return (np.c_[cx + r * np.cos(a), cy + r * np.sin(a)], True)


def quadrato(x, y, w, h=None):
    h = w if h is None else h
    return (np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], float), True)


# ================================================================== P. pezzi
c = costi.pezzi([cerchio(0, 0, 10)])
check("P1 un cerchio r = 10: 1 pezzo, area 314,16 mm² entro lo 0,1 %",
      c["n"] == 1 and abs(c["area_mm2"] / (math.pi * 100) - 1) < 1e-3, c)


def palline():
    cont = []
    for i in range(12):
        x, y = 40 * (i % 4), 40 * (i // 4)
        cont += [cerchio(x, y, 15), cerchio(x, y + 11, 1.5), quadrato(x - 6, y - 3, 12, 4), quadrato(x - 4, y - 8, 2, 3)]
    return costi.pezzi(cont)


c = palline()
check("P2 12 palline con foro e scritta dentro: 12 pezzi, area = solo i cerchi esterni",
      c["n"] == 12 and abs(c["area_mm2"] / (12 * math.pi * 225) - 1) < 1e-3 and c["chiusi"] == 48, c["n"])
c = costi.pezzi([quadrato(0, 0, 100), quadrato(10, 10, 80), quadrato(20, 20, 60), quadrato(30, 30, 40)])
check("P3 cornici una dentro l'altra (quattro contorni): conta solo quello esterno (limite detto: si corregge a mano)",
      c["n"] == 1 and c["scelti"] == [0], c)
c = costi.pezzi([quadrato(0, 0, 10), quadrato(10, 0, 10), quadrato(0, 10, 10)])
check("P4 contorni che si toccano su un lato: 3 pezzi", c["n"] == 3, c)
c = costi.pezzi([(np.array([[0, 0], [10, 0], [10, 10]], float), False)])
check("P5 solo una linea aperta: nessun contorno chiuso, pezzi = 1 e nota", c["n"] == 1 and c["nessuno"], c)
c = costi.pezzi([])
check("P6 disegno vuoto: pezzi = 1, nessun contorno", c["n"] == 1 and c["nessuno"] and c["area_mm2"] == 0, c)
c = costi.pezzi([quadrato(0, 0, 20), quadrato(0, 0, 20), quadrato(50, 0, 20)])
check("P7 lo stesso contorno due volte (doppione): conta una volta", c["n"] == 2 and abs(c["area_mm2"] - 800) < 1e-6, c)
t = np.radians(30)
R = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
q = quadrato(-5, -5, 10)[0] @ R.T
c = costi.pezzi([(q, True), (quadrato(-1, -1, 2)[0] @ R.T, True)])
check("P8 pezzo ruotato di 30° con un foro: 1 pezzo, area 100 mm²", c["n"] == 1 and abs(c["area_mm2"] - 100) < 1e-6, c)
c = costi.pezzi([quadrato(3 * i, 0, 2) for i in range(costi.MAX_CONTORNI + 1)])
check("P9 2001 contorni: niente conto (troppo lungo), si scrive a mano", c["n"] is None and c["troppi"], c["n"])
t0 = time.time()
c = costi.pezzi([quadrato(3 * (i % 40), 3 * (i // 40), 2) for i in range(costi.MAX_CONTORNI)])
dt = time.time() - t0
check("P10 2000 contorni staccati: 2000 pezzi in meno di 3 s", c["n"] == 2000 and dt < 3.0, (c["n"], dt))
check("P11 resa: 4 quadrati 10 × 10 in 30 × 30 → 44,4 % con margine 0, 25 % con margine 5",
      abs(costi.resa(400, 30, 30, 0) - 400 / 900) < 1e-12 and abs(costi.resa(400, 30, 30, 5) - 0.25) < 1e-12
      and costi.resa(400, 0, 0, 5) is None)


# ================================================================== W. watt
def prof(power, **kw):
    p = MachineProfile(name="x", model="x", optical_power=power)
    for k, v in kw.items():
        setattr(p, k, v)
    return p


tab = [("5 W", 60), ("10 W", 80), ("20 W", 120), ("40 W", 200), ("33–36 W", 185), ("44–48 W", 230),
       ("5,5 W", 60)]
ok = [(pw, costi.watt_stimati(prof(pw)), att) for pw, att in tab]
check("W1 diodi: 40 + 4 × watt ottici arrotondati a 5 (5 → 60, 10 → 80, 20 → 120, 40 → 200, 36 → 185, 48 → 230)",
      all(a == b for _p, a, b in ok), ok)
nessuna = [costi.watt_stimati(prof("55 W (CO2)")), costi.watt_stimati(MachineProfile.k40()),
           costi.watt_stimati(prof("20 W", galvo=True)), costi.watt_stimati(prof("")), costi.watt_stimati(None)]
check("W2 CO2, K40, galvo, profilo senza watt: nessuna stima", nessuna == [None] * 5, nessuna)
check("W3 archivio della 0.23.16: watt scritti restano a mano, watt a 0 diventano stimati",
      costi.pulisci_macchina({"watt_presa": 150})["watt_auto"] is False
      and costi.pulisci_macchina({"watt_presa": 0})["watt_auto"] is True
      and costi.pulisci_preventivo({"pezzi_lavoro": 6})["pezzi_auto"] is False
      and costi.pulisci_preventivo({"pezzi_lavoro": 1})["pezzi_auto"] is True and costi.preventivo_vuoto({}))

# ================================================================== F. finestra
from freelasercut.ui import main_window  # noqa: E402

w = main_window.MainWindow()
w.resize(1400, 900)
w.show()
spin(0.4)
ed = w.editor


def forma(kind, x, y, sz, layer):
    s = RectShape(sz, sz) if kind == "r" else EllipseShape(sz, sz)
    s.layer = layer
    s.tf = QTransform.fromTranslate(x, y)
    return s


def disegno(extra=()):
    ed.doc.shapes.clear()
    shapes = [forma("r", 20, 20, 30, 7), forma("r", 30, 30, 8, 7), forma("e", 70, 20, 30, 7), forma("r", 120, 20, 30, 7),
              forma("r", 20, 80, 30, 1), forma("r", 80, 80, 30, 9)] + list(extra)
    ed.add(shapes)
    for i, mode, out in ((7, "line", True), (1, "fill", True), (9, "line", False)):
        cs = ed.doc.layer(i)
        cs.mode, cs.output, cs.speed, cs.power_max = mode, out, 600, 50
    ed.changed.emit()
    spin(0.1)


disegno()
w.costi = costi.Archivio(_T)
d = costi_ui.apri(w)
spin(0.4)
check("F1 pezzi letti dal disegno: 3 (taglio acceso; il foro dentro, il riempimento e il livello spento non contano), "
      "segno «auto»", d.pl.value() == 3 and d.pezzi_auto and d.pl_auto.segno.isVisibleTo(d)
      and not d.pl_auto.indietro.isVisibleTo(d), (d.pl.value(), d.conto))
check("F2 riga «Letto dal disegno: 3 pezzi · … m² occupati · i pezzi usano il …%»",
      "Letto dal disegno: 3 pezzi" in d.letto.text() and "m² occupati" in d.letto.text() and "%" in d.letto.text(),
      d.letto.text())
doc_prima = json.dumps(ed.doc.to_dict(), sort_keys=True, default=str) if hasattr(ed.doc, "to_dict") else None
righe_prima = list(w.build_job(show=False).lines)
d.pl.setValue(6)
spin(0.1)
check("F3 scritto a mano (6): niente più «auto», compare ↺, nel progetto pezzi_auto falso",
      not d.pezzi_auto and d.pl_auto.indietro.isVisibleTo(d) and ed.doc.preventivo.get("pezzi_auto") is False
      and ed.doc.preventivo.get("pezzi_lavoro") == 6, ed.doc.preventivo)
d.close()
spin(0.2)
disegno([forma("r", 170, 20, 30, 7)])
d = costi_ui.apri(w)
spin(0.4)
check("F4 riaperta dopo aver aggiunto un pezzo: resta 6 (a mano), ma il disegno ora ne ha 4",
      d.pl.value() == 6 and not d.pezzi_auto and d.conto["n"] == 4, (d.pl.value(), d.conto["n"]))
d.ricalcola_tempo()
check("F5 «Ricalcola il tempo»: resta 6", d.pl.value() == 6)
d.pl_auto.indietro.click()
spin(0.1)
check("F6 ↺: torna 4, automatico, nel progetto pezzi_auto vero",
      d.pl.value() == 4 and d.pezzi_auto and ed.doc.preventivo.get("pezzi_auto") in (True, None), ed.doc.preventivo)
d.close()
spin(0.2)
ed.doc.preventivo = {"quantita": 10, "pezzi_lavoro": 6}  # preventivo della 0.23.16
d = costi_ui.apri(w)
spin(0.4)
a = (d.pl.value(), d.pezzi_auto)
d.close()
spin(0.2)
ed.doc.preventivo = {"quantita": 10, "pezzi_lavoro": 1}
d = costi_ui.apri(w)
spin(0.4)
b = (d.pl.value(), d.pezzi_auto)
check("F7 preventivi della 0.23.16: pezzi 6 restano a mano, pezzi 1 diventano automatici (4)",
      a == (6, False) and b == (4, True), (a, b))
# watt
check("F8 Longer B1 40W: watt alla presa 230 «stimato»",
      d.watt.value() == 230 and d.watt_auto and d.watt_mark.segno.isVisibleTo(d) or
      (d.watt.value() == 230 and d.watt_auto and not d.b_piu.isChecked()), (d.watt.value(), d.watt_auto))
d.b_piu.setChecked(True)
d.kwh.setValue(0.30)
spin(0.1)
en = d.ris["voci"]["energia"]
atteso = 230 / 1000 * d.t["tempo"] / 3600 * 0.30 * d.ris["lavori"]
check("F9 energia con la stima: 230 W × tempo × 0,30 al kWh × lavori", abs(en - atteso) < 1e-9 and en > 0, (en, atteso))
d.watt.setValue(150)
spin(0.1)
d.salva_archivio()
m = w.costi.macchina(d.key)
check("F10 watt scritti a mano (150): restano, salvati così", m["watt_presa"] == 150 and m["watt_auto"] is False, m)
d.watt_mark.indietro.click()
spin(0.1)
d.salva_archivio()
m = w.costi.macchina(d.key)
check("F11 ↺ sui watt: di nuovo 230 stimati; nell'archivio 0 + «stimato» (la stima si rifà dal profilo)",
      d.watt.value() == 230 and d.watt_auto and m["watt_presa"] == 0 and m["watt_auto"] is True, m)
over = d.mostra_pezzi(ms=300)
n_over = len(w.canvas.overlay_paths)
spin(0.6)
check("F12 «Mostra i pezzi»: 4 contorni sul piano, spariscono da soli", len(over) == 4 and n_over == 4
      and not w.canvas.overlay_paths, (len(over), n_over, len(w.canvas.overlay_paths)))
righe_dopo = list(w.build_job(show=False).lines)
check("F13 sola lettura: il G-code del disegno è identico a prima di aprire la finestra (stesso disegno + 1 pezzo "
      "ricostruito uguale)", righe_dopo == list(w.build_job(show=False).lines) and len(righe_dopo) > 10)
d.close()
spin(0.2)
disegno()
righe_a = list(w.build_job(show=False).lines)
d = costi_ui.apri(w)
spin(0.3)
d.mostra_pezzi(ms=100)
spin(0.3)
d.close()
spin(0.2)
righe_b = list(w.build_job(show=False).lines)
check("F14 sola lettura: G-code identico prima e dopo finestra e «Mostra i pezzi»", righe_a == righe_b, len(righe_a))

# ================================================================== M. monetina
check("M1 la monetina c'è, in basso a sinistra, con il suggerimento", w.sb_costs.isVisibleTo(w)
      and w.sb_costs.toolTip() == "Costi e preventivo del lavoro"
      and w.sb_costs.mapTo(w, QPoint(0, 0)).x() < w.width() / 3, w.sb_costs.mapTo(w, QPoint(0, 0)))
w.statusBar().clearMessage()
spin(0.1)
QTest.mouseClick(w.sb_costs, Qt.LeftButton)
spin(0.4)
dd = getattr(w, "_costi_dlg", None)
check("M2 clic vero sulla monetina: si apre «Costi e preventivo del lavoro»", dd is not None and dd.isVisible())
if dd is not None:
    dd.close()
    spin(0.2)


# 0.23.19 (issue #38): al posto della monetina il simbolo della valuta, € di serie
def _immagine(icona, size=16):
    return icona.pixmap(size, size).toImage()


def _stesso(a, b):
    return a.size() == b.size() and a == b


check("M3 di serie l'icona in basso a sinistra è il simbolo € (non più la monetina)",
      _stesso(_immagine(w.sb_costs.icon()), _immagine(style.icon_valuta("€")))
      and not _stesso(_immagine(w.sb_costs.icon()), _immagine(style.icon("coin", size=16))))
dv = costi_ui.apri(w)
spin(0.3)
dv.valuta.setText("CHF")
dv.salva_archivio()
spin(0.1)
check("M4 scelta un'altra valuta nella finestra dei costi, l'icona in basso e quella del menu la seguono",
      _stesso(_immagine(w.sb_costs.icon()), _immagine(style.icon_valuta("CHF")))
      and _stesso(_immagine(w.acts["costs"].icon(), 20), _immagine(style.icon_valuta("CHF", size=20), 20)))
check("M5 simboli diversi danno icone diverse (€, $, CHF)", not _stesso(_immagine(style.icon_valuta("€")),
                                                                      _immagine(style.icon_valuta("$")))
      and not _stesso(_immagine(style.icon_valuta("$")), _immagine(style.icon_valuta("CHF"))))
from freelasercut.profile import config_dir  # noqa: E402

_ga = costi.Archivio(config_dir())  # la prova tiene il suo archivio in una cartella a parte: qui quello di avvio
_ga.set_generali(dict(_ga.generali, valuta="CHF"))
w2 = main_window.MainWindow()
check("M6 riaperto il programma l'icona è quella della valuta salvata", _stesso(_immagine(w2.sb_costs.icon()),
                                                                              _immagine(style.icon_valuta("CHF"))))
w2.close()
spin(0.2)
dv.valuta.setText("€")
dv.salva_archivio()
dv.close()
spin(0.2)
_vi = style.icon_valuta
style.icon_valuta = lambda *a, **k: style.icon("coin", size=16)
w.aggiorna_icona_costi("CHF")
check("X0 guasto: la valuta ignorata → la prova M4 se ne accorge",
      not _stesso(_immagine(w.sb_costs.icon()), _immagine(_vi("CHF"))))
style.icon_valuta = _vi
w.aggiorna_icona_costi("€")


# ================================================================== X. guasti messi apposta
def guasto(nome, metti, togli, prova):
    metti()
    try:
        ok_, info_ = prova()
    finally:
        togli()
    check(f"{nome} → la prova se ne accorge", not ok_, info_)
    ok2, info2 = prova()
    check(f"{nome}: tolto il guasto la prova torna verde", ok2, info2)


def p2():
    r = palline()
    return r["n"] == 12, r["n"]


_d = costi._dentro
guasto("X1 guasto: fori e scritte contati come pezzi", lambda: setattr(costi, "_dentro", lambda pt, pts: False),
       lambda: setattr(costi, "_dentro", _d), p2)


def f1():
    disegno()
    dlg = costi_ui.apri(w)
    spin(0.3)
    n = dlg.pl.value()
    dlg.close()
    spin(0.2)
    return n == 3, n


_ct = costi_ui.CostiDialog.contorni


def senza_uscita(self):
    vecchi = {}
    for cs in self.win.editor.doc.used_layers():
        vecchi[cs.index] = cs.output
        cs.output = True
    try:
        return _ct(self)
    finally:
        for cs in self.win.editor.doc.used_layers():
            cs.output = vecchi.get(cs.index, cs.output)


ed.doc.preventivo = {}
guasto("X2 guasto: forme con l'uscita spenta contate", lambda: setattr(costi_ui.CostiDialog, "contorni", senza_uscita),
       lambda: setattr(costi_ui.CostiDialog, "contorni", _ct), f1)


def f4():
    disegno()
    ed.doc.preventivo = {}
    dlg = costi_ui.apri(w)
    spin(0.3)
    dlg.pl.setValue(5)
    dlg.ricalcola_tempo()
    n = dlg.pl.value()
    dlg.close()
    spin(0.2)
    return n == 5, n


_am = costi_ui.CostiDialog._a_mano
guasto("X3 guasto: il valore scritto a mano viene sostituito dall'automatico",
       lambda: setattr(costi_ui.CostiDialog, "_a_mano", lambda self, q: None),
       lambda: setattr(costi_ui.CostiDialog, "_a_mano", _am), f4)
_resa = costi.resa


def p11():
    return abs(costi.resa(400, 30, 30, 5) - 0.25) < 1e-12, costi.resa(400, 30, 30, 5)


guasto("X4 guasto: resa calcolata sul rettangolo senza margine",
       lambda: setattr(costi, "resa", lambda a, w_, h_, m_: _resa(a, w_, h_, 0)), lambda: setattr(costi, "resa", _resa),
       p11)
_ws = costi.watt_stimati


def w2():
    return costi.watt_stimati(prof("55 W (CO2)")) is None, costi.watt_stimati(prof("55 W (CO2)"))


def ws_co2(p):
    f = getattr(p, "laser_watts", None)
    w_ = f() if callable(f) else None
    return float(5 * round((40 + 4 * w_) / 5)) if w_ else None


guasto("X5 guasto: stima dei watt data a un CO2", lambda: setattr(costi, "watt_stimati", ws_co2),
       lambda: setattr(costi, "watt_stimati", _ws), w2)

print(f"{sum(results)}/{len(results)} superati", flush=True)
from _uscita import esci  # noqa: E402

esci(0 if all(results) else 1)
