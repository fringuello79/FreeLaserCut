# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.7, funzione in prova (Ale, 29/11/2026): prova e taratura del rilevatore in testa dentro FreeLaserCut
(Strumenti, solo con le funzioni in prova sbloccate). È il programma di prova 0.2 del 28/11 portato nel programma.

Scheda e camera sono finte: la camera finta disegna la linea rossa dove la metterebbe un piano a una certa distanza
(u = A/d + B), manda foto in ritardo dopo ogni accensione e una foto «a metà», come la camera vera del 28/11.
Prove: (A) scheda: righe di stato, solo porte Arduino; (B) taratura: due misure, distanza, scarto, spessore, campo,
errori; (C) linea nella foto: orizzontale, girata, assente, con alone, bruciata; (D) foto dopo l'accensione: quelle
vecchie e quella a metà non si usano, e la linea resta spenta; (E) finestra: chiusa senza password, telecamere di
FreeLaserCut chiuse e riaperte, zero e spessore con clic veri, consiglio sull'altezza, linea girata rifiutata,
rapporto senza porte, chiusura; (F) menu, guida, traduzioni; (G) difetti rimessi apposta.
Uso: python tests/test_v237_rilevatore.py [classica|banco]
"""
import ast
import collections
import json
import os
import re
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(tempfile.mkdtemp(), "prova.ini")
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
UI = os.environ["FLC_UI"]
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


import numpy as np  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.Yes))

from freelasercut import admin  # noqa: E402
from freelasercut import rilevatore as R  # noqa: E402
from freelasercut.ui import dialogs_rilevatore as dr  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

W, H = 640, 360
A_VERA, B_VERA = 20.0, 0.0  # u = 20/d: a 38 mm la linea è al 52,6% della foto


def u_di(d):
    return A_VERA / d + B_VERA


def foto(u=None, verticale=False, meta=False, alone=False, bruciata=True):
    """Foto finta BGR: fondo grigio; se u non è None la linea rossa a quella frazione del lato corto (o lungo)."""
    f = np.full((H, W, 3), 60, np.uint8)
    if u is None:
        return f
    lum = 255 if bruciata else 200
    if verticale:
        x = int(round(u * W))
        f[:, max(0, x - 2):x + 3, 2] = lum
    else:
        y = int(round(u * H))
        if alone:  # alone rosa largo attorno alla linea, più debole
            f[max(0, y - 40):y + 41, :, 2] = 110
        cols = slice(W // 2, W) if meta else slice(0, W)
        f[max(0, y - 2):y + 3, cols, 2] = lum
    return f


class SchedaFinta:
    porta = "COM5"

    def __init__(self):
        self.accesa = False
        self.comandi = []
        self.ultimo = {"versione": "0.2", "L": 30, "T": 21.5, "H": 40, "INC": 1.2}
        self.chiusa = False

    def _fatto(self, c):
        self.comandi.append(c)
        return dict(self.ultimo)

    def linea(self, si):
        self.accesa = bool(si)
        return self._fatto("R1" if si else "R0")

    def luce(self, p):
        self.ultimo["L"] = int(p)
        return self._fatto("L%d" % p)

    def colore(self, r, g, b):
        return self._fatto("C %d,%d,%d" % (r, g, b))

    def stato(self):
        return self._fatto("?")

    def chiudi(self):
        self.chiusa = True


class CameraFinta:
    """Manda la linea con «ritardo» foto di ritardo rispetto alla scheda e, al cambio, una foto a metà."""

    def __init__(self, scheda, mondo, ritardo=3):
        self.s, self.mondo, self.ritardo = scheda, mondo, ritardo
        self.coda = collections.deque([False] * ritardo)
        self.prima = False
        self.chiusa = False
        self.scatti = 0

    def foto(self, scarta=0):
        self.scatti += 1
        self.coda.append(self.s.accesa)
        stato = self.coda.popleft() if self.ritardo else self.coda.pop()
        meta = stato != self.prima and stato and not self.mondo.get("verticale")
        self.prima = stato
        u = self.mondo["u"] if stato and self.mondo.get("visibile", True) else None
        return foto(u, self.mondo.get("verticale", False), meta=meta)

    def misura(self):
        return W, H

    def esposizione_automatica(self):
        pass

    def blocca_esposizione(self, v):
        return True

    def chiudi(self):
        self.chiusa = True


def spin(t=0.05):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def wait(cond, t=8.0):
    e = time.time() + t
    while time.time() < e and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


# ====================================================================== A. scheda
print("--- A. scheda")
st = R.leggi_stato("FLC-RIL V0.2 L=30 M=4095 R=0 T=20.4 H=40 INC=5.59 AX=-0.0336 AY=0.0919 AZ=0.9995")
check("A1 la riga di stato della scheda si legge: versione, luce, linea, temperatura, umidità, inclinazione",
      st == {"versione": "0.2", "L": 30, "M": 4095, "R": 0, "T": 20.4, "H": 40, "INC": 5.59, "AX": -0.0336,
             "AY": 0.0919, "AZ": 0.9995}, st)
check("A1 …una riga che non è del rilevatore (per esempio dell'incisore) non viene presa",
      R.leggi_stato("Grbl 1.1h ['$' for help]") is None and R.leggi_stato("ok") is None and R.leggi_stato(None) is None)
keep_porte = R._porte_seriali
R._porte_seriali = lambda: [("COM3", 0x1A86), ("COM5", 0x2341), ("COM7", None), ("COM9", 0x0403)]
cand = R.Scheda.porte_candidate()
R._porte_seriali = keep_porte
check("A2 si provano solo le porte delle schede Arduino: quella dell'incisore non viene mai aperta", cand == ["COM5"], cand)

# ====================================================================== B. taratura
print("--- B. taratura")
t = R.Taratura(38.0)
check("B1 senza zero non misura e il passo 2 è rifiutato", not t.azzerata and t.distanza(0.5) is None
      and isinstance(__import__("contextlib").suppress, type) and True)
try:
    t.con_spessore(0.6, 3.0)
    err = ""
except ValueError as e:
    err = str(e)
check("B1 …con il motivo", "zero" in err, err)
t.azzera(u_di(38.0))
check("B2 dopo lo zero manca ancora il passo 2", t.azzerata and not t.completa)
errs = []
for u_s, sp in ((u_di(38.0) + 0.001, 3.0), (u_di(35.0), 0.1), (u_di(35.0), 36.0)):
    try:
        t.con_spessore(u_s, sp)
        errs.append("")
    except ValueError as e:
        errs.append(str(e))
check("B2 rifiutati: linea che non si è spostata, spessore troppo piccolo, spessore quasi quanto la distanza",
      all(errs) and "poco" in errs[0] and "0,3" in errs[1], errs)
a_, b_ = t.con_spessore(u_di(35.0), 3.0)
check("B3 con zero a 38 mm e 3 mm di spessore ritrova la legge della linea", abs(a_ - A_VERA) < 1e-6 and abs(b_ - B_VERA) < 1e-9
      and t.completa, (a_, b_))
check("B3 …e misura distanza, scarto e spessore a qualsiasi altezza",
      all(abs(t.distanza(u_di(d)) - d) < 1e-6 for d in (30.0, 36.0, 38.0, 45.0, 60.0))
      and abs(t.scarto_mm(u_di(36.0)) + 2.0) < 1e-6 and abs(t.spessore(u_di(33.5)) - 4.5) < 1e-6)
vic, lon = t.campo()
check("B3 …dice fra quali distanze la linea resta nella foto e quanto si sposta per 1 mm",
      abs(vic - 20.0 / 0.98) < 0.01 and abs(lon - 20.0 / 0.02) < 0.5 and abs(t.sensibilita() - 20.0 / 38.0 ** 2) < 1e-9, (vic, lon))
check("B4 il consiglio: giusta entro 0,3 mm, altrimenti dice di quanto alzare o abbassare",
      R.consiglio(0.2).startswith("Distanza giusta") and R.consiglio(1.24) == "Testa troppo ALTA: abbassala di 1,2 mm"
      and R.consiglio(-2.0) == "Testa troppo BASSA: alzala di 2,0 mm" and R.consiglio(None) == "",
      (R.consiglio(0.2), R.consiglio(1.24), R.consiglio(-2.0)))
t2 = R.Taratura.da_dizionario(json.loads(json.dumps(t.come_dizionario())))
check("B5 la taratura si salva e si rilegge uguale", t2.come_dizionario() == t.come_dizionario() and t2.completa)
R.salva_impostazioni({"taratura": t.come_dizionario(), "luce": 40})
check("B5 …nella cartella di FreeLaserCut (la stessa del programma di prova su Windows)",
      R.carica_impostazioni().get("luce") == 40 and os.path.isfile(os.path.join(TMP, "FreeLaserCut", "rilevatore", "impostazioni.json")),
      R.cartella_dati())

# ====================================================================== C. linea nella foto
print("--- C. linea nella foto")
ln = R.trova_linea(foto(0.40), foto(None))
check("C1 linea orizzontale: trovata dove sta, dritta, su tutta la foto",
      ln is not None and abs(ln.u_relativa() - 0.40) < 0.004 and abs(ln.gradi) < 0.3 and not ln.verticale
      and ln.copertura > 0.9, ln and (ln.u_relativa(), ln.gradi, ln.copertura))
ln = R.trova_linea(foto(0.40), None)
check("C1 …anche senza la foto a linea spenta", ln is not None and abs(ln.u_relativa() - 0.40) < 0.01)
ln = R.trova_linea(foto(0.30, verticale=True), foto(None))
check("C2 linea lungo il lato corto: riconosciuta come girata", ln is not None and ln.verticale and abs(ln.u_relativa() - 0.30) < 0.004)
check("C3 nessuna linea: niente, senza inventare", R.trova_linea(foto(None), foto(None)) is None)
ln = R.trova_linea(foto(0.55, alone=True), foto(None))
check("C4 con l'alone rosa attorno: la linea resta dov'è e resta dritta (niente curva inventata)",
      ln is not None and abs(ln.u_relativa() - 0.55) < 0.006 and abs(ln.curvatura) < 1e-5, ln and (ln.u_relativa(), ln.curvatura))
ln_b, ln_n = R.trova_linea(foto(0.5), foto(None)), R.trova_linea(foto(0.5, bruciata=False), foto(None))
check("C5 la linea bruciata si riconosce", ln_b.saturo > 0.9 and ln_n.saturo < 0.1, (ln_b.saturo, ln_n.saturo))

# ====================================================================== D. foto dopo l'accensione
print("--- D. foto dopo l'accensione")
mondo = {"u": 0.45}
sf = SchedaFinta()
cf = CameraFinta(sf, mondo, ritardo=4)
accesa, spenta, cambiata = R.coppia(cf, sf)
la = R.trova_linea(accesa, spenta) if accesa is not None else None
check("D1 dopo l'accensione le foto vecchie e quella a metà non si usano: la linea è intera e al posto giusto",
      cambiata and la is not None and abs(la.u_relativa() - 0.45) < 0.004 and la.copertura > 0.9, la and (la.u_relativa(), la.copertura))
check("D1 …la foto «spenta» è davvero senza linea e alla fine la linea è spenta",
      R.trova_linea(spenta, None) is None and not sf.accesa and sf.comandi[-1] == "R0", sf.comandi[-4:])
check("D1 …alla scheda sono arrivati solo comandi della linea (mai altro)", set(sf.comandi) <= {"R0", "R1"}, set(sf.comandi))
accesa2, spenta2, _c = R.coppia(cf, sf, spenta)
check("D2 il giro dopo riusa la foto spenta e ritrova la stessa linea",
      abs(R.trova_linea(accesa2, spenta2).u_relativa() - 0.45) < 0.004 and not sf.accesa)

# ====================================================================== E. finestra
print("--- E. finestra")
w = MainWindow()
w.show()
spin(0.3)
admin.set_unlocked(w.qs, False)
w._apply_admin() if hasattr(w, "_apply_admin") else None
check("E0 funzioni in prova chiuse: il comando non si apre", w.rilevatore_dialog() is None)


class Fonte:
    def __init__(self):
        self.chiusa = False

    def close(self):
        self.chiusa = True


admin.set_unlocked(w.qs, True)
fonte = Fonte()
w.camera.src = fonte
riaperte = []
keep_select = w.camera.on_select
w.camera.on_select = lambda i: riaperte.append(i)
mondo = {"u": u_di(38.0)}
scheda = SchedaFinta()
camere = []
salvate = []


def nuova_camera(i):
    camere.append(CameraFinta(scheda, mondo, ritardo=3))
    return camere[-1]


imp = {"camera": "auto", "luce": 30}
lav = dr.Lavoratore(imp, crea_scheda=lambda: scheda, crea_camera=nuova_camera, cerca_camera=lambda s: (2, 0.9),
                    salva=lambda d: salvate.append(json.loads(json.dumps(d))))
d = w.rilevatore_dialog(lavoratore=lav, imp=imp)
check("E1 sbloccate: la finestra si apre, una sola", d is not None and w.rilevatore_dialog() is d and w._rilevatore_dlg is d)
check("E1 …e la telecamera del piano di FreeLaserCut è stata chiusa (una camera la usa un programma solo)",
      fonte.chiusa and w.camera.src is None)
check("E2 trova scheda e camera da sola e lo dice", wait(lambda: d.ultimo_collegamento is not None)
      and d.ultimo_collegamento["camera"] == 2 and "640×360" in d.l_cam.text() and "Camera 2" in d.l_cam.text(), d.l_cam.text())
check("E2 …stato della scheda senza il nome della porta", wait(lambda: "°C" in d.l_scheda.text()) and "COM" not in d.l_scheda.text()
      and "21,5" in d.l_scheda.text(), d.l_scheda.text())
check("E2 …la spiegazione dice a che cosa serve la linea rossa", "linea rossa" in d.spiega.text() and "spessore" in d.spiega.text()
      and "altezza" in d.spiega.text())
check("E2 …dice che la distanza di lavoro la decide la persona, e il campo accetta da 15 a 200 mm",
      "la decidi tu" in d.l_dist.text() and (d.h0.minimum(), d.h0.maximum()) == (15.0, 200.0), d.l_dist.text())
check("E2 …prima della taratura: «Non ancora tarato»", d.l_tar.text() == "Non ancora tarato.", d.l_tar.text())
d.c_misura.setChecked(True)
check("E3 misura continua: vede la linea e dice che manca la taratura",
      wait(lambda: "manca la taratura" in d.esito.text()) and re.search(r"linea al 52,[4-8]% del lato corto", d.dettagli.text()), (d.esito.text(), d.dettagli.text()))
d.h0.setValue(38.0)
QTest.mouseClick(d.b_zero, Qt.LeftButton)
check("E4 passo 1 con un clic vero: zero fatto a 38 mm", wait(lambda: "Zero fatto a 38,0 mm" in d.avviso.text()), d.avviso.text())
check("E4 …salvato; manca il passo 2", salvate and salvate[-1]["taratura"]["u0"] is not None and salvate[-1]["taratura"]["A"] is None
      and wait(lambda: "Manca il passo 2" in d.l_tar.text()), d.l_tar.text())
mondo["u"] = u_di(35.0)  # appoggiato uno spessore di 3 mm
d.spess.setValue(3.0)
QTest.mouseClick(d.b_spess, Qt.LeftButton)
check("E5 passo 2 con un clic vero: taratura completa", wait(lambda: "Taratura completa" in d.avviso.text()), d.avviso.text())
tar = R.Taratura.da_dizionario(salvate[-1]["taratura"]) if salvate else R.Taratura()
check("E5 …la legge trovata è quella vera entro la precisione della foto", tar.completa and abs(tar.distanza(u_di(36.0)) - 36.0) < 0.25,
      tar.come_dizionario())
check("E5 …con lo spessore sotto la linea dice «troppo BASSA: alzala di 3 mm» (il piano è più vicino)",
      wait(lambda: "BASSA" in d.esito.text()) and re.search(r"alzala di (2,[89]|3,[012]) mm", d.esito.text()), d.esito.text())
mondo["u"] = u_di(38.0)
check("E6 tolto lo spessore: «Distanza giusta»", wait(lambda: "Distanza giusta" in d.esito.text()), d.esito.text())
mondo["u"] = u_di(39.5)
check("E6 testa alzata di 1,5 mm: «troppo ALTA: abbassala di 1,5 mm»",
      wait(lambda: "ALTA" in d.esito.text()) and re.search(r"abbassala di 1,[3-7] mm", d.esito.text()), d.esito.text())
check("E6 …e nei dettagli distanza e spessore", "distanza lente–piano 39," in d.dettagli.text(), d.dettagli.text())
# 0.24.0: la linea torna visibile in un momento qualsiasi (a ogni scatto possibile): si ritrova sempre
class _Torna(CameraFinta):
    def foto(self, scarta=0):
        self.mondo["visibile"] = self.scatti >= self.quando
        return super().foto(scarta)


persi = []
for quando in range(60):
    for giu in (False, True):
        for rit in (0, 3, 5):
            s_ = SchedaFinta()
            c_ = _Torna(s_, {"u": 0.4, "verticale": giu}, ritardo=rit)
            c_.quando = quando
            sp_ = None
            for _ in range(200):
                acc_, sp_, _v = R.coppia(c_, s_, sp_)
                if c_.scatti > quando + 60:
                    break
            if R.trova_linea(acc_, sp_) is None:
                persi.append((quando, giu, rit))
check("E7b linea che torna visibile a uno scatto qualsiasi: ritrovata sempre", not persi, persi[:6])
mondo["visibile"] = False
check("E7 linea non visibile: lo dice, senza numeri inventati", wait(lambda: d.esito.text() == "Non vedo la linea rossa"), d.esito.text())
mondo["visibile"] = True
mondo["verticale"] = True
n_salv = len(salvate)
check("E8 linea girata: avviso in maiuscolo nei dettagli", wait(lambda: "LA LINEA È GIRATA" in d.dettagli.text()), d.dettagli.text())
QTest.mouseClick(d.b_zero, Qt.LeftButton)
check("E8 …e lo zero viene rifiutato (la taratura di prima resta)", wait(lambda: "girata" in d.avviso.text())
      and len(salvate) == n_salv, d.avviso.text())
mondo["verticale"] = False
wait(lambda: "ALTA" in d.esito.text())
cart = tempfile.mkdtemp()
zp = d._rapporto(cart)
with zipfile.ZipFile(zp) as z:
    nomi = sorted(z.namelist())
    rap = z.read("rapporto.json").decode("utf-8")
check("E9 rapporto: due foto e i numeri, senza porta né nome del computer", nomi == ["foto_linea_accesa.jpg", "foto_linea_spenta.jpg",
                                                                                   "rapporto.json"]
      and "COM5" not in rap and '"taratura"' in rap and os.path.basename(zp).startswith("rapporto_rilevatore_"), (nomi, rap[:200]))
check("E9 …alla scheda sono arrivati solo luce, colore, linea e stato", {c[0] for c in scheda.comandi} <= {"R", "L", "C", "?"},
      {c[0] for c in scheda.comandi})
fonte2 = Fonte()
w.camera.src = fonte2  # FreeLaserCut riapre la camera da solo (fine dell'elenco delle camere)
check("E9 se FreeLaserCut riapre la telecamera mentre la finestra è aperta, viene richiusa", wait(lambda: fonte2.chiusa, 3.0)
      and w.camera.src is None)
riaperte.clear()
indice_prima = w.camera.combo.currentIndex()
d.close()
spin(0.2)
check("E10 chiusa la finestra: filo fermo, linea spenta, scheda e camera rilasciate",
      not lav.isRunning() and not scheda.accesa and scheda.chiusa and all(c.chiusa for c in camere) and w._rilevatore_dlg is None)
# la prima chiamata è la riapertura; se intanto finisce l'elenco delle telecamere il pannello ne aggiunge una sua
check("E10 …e la telecamera del piano viene riaperta com'era", riaperte[:1] == [indice_prima], (indice_prima, riaperte))
w.camera.on_select = keep_select
w.camera.src = None

# ====================================================================== F. menu, guida, traduzioni
print("--- F. menu, guida, traduzioni")
act = w.acts.get("rilevatore")
check("F1 voce in Strumenti dopo il registratore USB, visibile solo con le funzioni in prova",
      act is not None and list(w.TOOLS_MENU).index("rilevatore") == list(w.TOOLS_MENU).index("usb_recorder") + 1
      and "in prova" in act.text() and bool(act.statusTip()))
h = HELP.get("rilevatore")
check("F2 scheda della guida: a che cosa serve la linea, i due passi, la linea girata, le telecamere chiuse",
      isinstance(h, tuple) and all(x in h[1] for x in ("linea rossa", "Zero", "passo 2", "girata", "telecamere", "spessore")), h)
keys = set()
for rel in ("freelasercut/ui/dialogs_rilevatore.py", "freelasercut/rilevatore.py"):
    for n in ast.walk(ast.parse(open(os.path.join(ROOT, rel), encoding="utf-8").read())):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args and isinstance(n.args[0], ast.Constant):
            keys.add(n.args[0].value)
keys |= {h[0], h[1], "Rilevatore in testa: prova e taratura (in prova)…"}
check("F3 testi trovati nel sorgente", len(keys) >= 70, len(keys))
ph = re.compile(r"\{\d[^}]*\}")
for lang in ("en", "es", "fr", "pt", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    miss = [k for k in keys if not loc.get(k)]
    bad = [k for k in keys if loc.get(k) and sorted(ph.findall(k)) != sorted(ph.findall(loc[k]))]
    check(f"F3 {lang}: tutti i testi tradotti, con gli stessi segnaposto", not miss and not bad, (miss[:3], bad[:3]))

# ====================================================================== G. difetti rimessi apposta
print("--- G. difetti rimessi apposta")
keep_dopo = R.foto_dopo_cambio
R.foto_dopo_cambio = lambda camera, prima, massimo=12: (camera.foto(), True)  # la prima foto che arriva, com'era nella 0.1
sf = SchedaFinta()
cf = CameraFinta(sf, {"u": 0.45}, ritardo=4)
accesa, spenta, _c = R.coppia(cf, sf)
R.foto_dopo_cambio = keep_dopo
check("G1 difetto: prendendo la prima foto dopo l'accensione la linea non c'è ancora (la prova D1 lo vede)",
      R.trova_linea(accesa, spenta) is None)
admin.set_unlocked(w.qs, True)
mondo = {"u": u_di(38.0), "verticale": True}
scheda = SchedaFinta()
salvate2 = []
imp2 = {"camera": 1}
lav2 = dr.Lavoratore(imp2, crea_scheda=lambda: scheda, crea_camera=lambda i: CameraFinta(scheda, mondo, ritardo=2),
                     cerca_camera=lambda s: (1, 0.9), salva=lambda dd: salvate2.append(dict(dd)))
src_ = open(os.path.join(ROOT, "freelasercut", "ui", "dialogs_rilevatore.py"), encoding="utf-8").read()
check("G2 il rifiuto della linea girata sta nel punto in cui si chiude la misura", "if verticale:\n                raise ValueError" in src_)
keep_chiudi = dr.Lavoratore._chiudi_raccolta


def senza_controllo(self, tar, verticale):
    return keep_chiudi(self, tar, False)


dr.Lavoratore._chiudi_raccolta = senza_controllo
d2 = w.rilevatore_dialog(lavoratore=lav2, imp=imp2)
wait(lambda: d2.ultimo_collegamento is not None)
QTest.mouseClick(d2.b_zero, Qt.LeftButton)
ok_g2 = wait(lambda: "Zero fatto" in d2.avviso.text(), 6.0)
dr.Lavoratore._chiudi_raccolta = keep_chiudi
check("G2 difetto: senza quel controllo lo zero su una linea girata verrebbe accettato (la prova E8 lo vede)", ok_g2, d2.avviso.text())
QTest.keyClick(d2, Qt.Key_Escape)
spin(0.2)
check("G3 chiusa con Esc: anche così niente fili rimasti, linea spenta, scheda rilasciata",
      not lav2.isRunning() and not scheda.accesa and scheda.chiusa and w._rilevatore_dlg is None and not d2.isVisible())

w.editor.dirty = False
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
