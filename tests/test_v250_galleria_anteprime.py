# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.25.0 (Ale): le anteprime della Galleria già viste restano sul computer.
A riaprendo la Galleria si scaricano solo le anteprime nuove; B quelle tenute sono piccole e la cartella ha un tetto;
C un file rovinato, vecchio o messo lì da altri non si usa; D «I miei lavori» non passa di qui; X guasti voluti.
Uso: python tests/test_v250_galleria_anteprime.py [classica|banco]
"""
import io
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="flc_test_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ["FLC_NO_MODULI"] = "1"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
UI = os.environ["FLC_UI"]

from galleria_finta import Finta  # noqa: E402

finta = Finta()
os.environ["FLC_GALLERIA_URL"] = finta.url

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


app = QApplication([])
from freelasercut import galleria as G  # noqa: E402
from freelasercut.ui import dialogs_galleria as DG  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(cond=None, secondi=15.0):
    fine = time.time() + secondi
    while time.time() < fine:
        app.processEvents()
        if cond is not None and cond():
            return True
        time.sleep(0.01)
    return cond() if cond is not None else True


def png(w, h, colore="black", rumore=False):
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((w // 4, h // 4, 3 * w // 4, 3 * h // 4), fill=colore)
    if rumore:  # un'anteprima che pesa: il PNG del rumore non si comprime
        im = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def metti(ident, dati, stato="pubblico", chiave="k"):
    finta.lavori[ident] = {
        "id": ident, "n": len(finta.lavori) + 1, "titolo": "Lavoro " + ident, "descrizione": "", "categoria": "altro",
        "materiale": "Compensato", "spessore_mm": 3, "laser_famiglia": "", "potenza_w": 10, "tipo": "incisione",
        "larghezza_mm": 120, "altezza_mm": 30, "tempo_s": 60, "licenza": "cc-by", "autore_nome": "",
        "versione_flc": "0.25.0", "foto_n": 0, "stato": stato, "motivo": "",
        "parti": {"anteprima": dati}, "voti": {}, "fatti": set(), "segnalazioni": {}, "scaricati": 0, "inst": "x",
        "chiave": chiave, "impronta": "0" * 64}


def scaricate():
    """Gli id delle anteprime chieste al servizio da quando l'elenco delle richieste è stato svuotato."""
    return sorted(p.split("?")[0].rsplit("/", 1)[1] for m, p, _i, _c in finta.richieste if "/anteprima/" in p)


def apri(quante):
    finta.richieste.clear()
    d = DG.GalleryDialog(w)
    d.show()
    spin(lambda: len(d._img) >= quante and not d.in_corso, 20)
    spin(secondi=0.2)
    return d


CARTELLA = G._cartella_tenute()
PRIME = {"aaaaaaaaaa": png(400, 300), "bbbbbbbbbb": png(300, 400, "red"), "cccccccccc": png(500, 500, "blue")}
for ident, dati in PRIME.items():
    metti(ident, dati)
w = MainWindow()
w.show()
spin(secondi=0.3)

# ---------------------------------------------------------------- A
d1 = apri(3)
check("A prima apertura: le tre anteprime si scaricano", scaricate() == sorted(PRIME) and len(d1._img) == 3, scaricate())
check("A …e restano sul computer, nella cartella delle impostazioni", sorted(os.listdir(CARTELLA)) == [k + ".png" for k in sorted(PRIME)],
      os.listdir(CARTELLA) if os.path.isdir(CARTELLA) else "manca")
d1.close()
metti("dddddddddd", png(320, 320, "green"))
d2 = apri(4)
check("A seconda apertura con un lavoro nuovo: si scarica solo la sua anteprima", scaricate() == ["dddddddddd"], scaricate())
check("A le quattro caselle hanno tutte la loro immagine", len(d2._img) == 4 and all(not d2._img[k].isNull() for k in d2._img))
uguale = d2._img["aaaaaaaaaa"].size() == d1._img["aaaaaaaaaa"].size() and d2._img["aaaaaaaaaa"].pixel(200, 150) == d1._img[
    "aaaaaaaaaa"].pixel(200, 150)
check("A l'immagine tenuta è quella di prima", uguale)
d2.close()
d3 = apri(4)
check("A terza apertura, niente di nuovo: nessuna anteprima scaricata e tutte le caselle piene",
      scaricate() == [] and len(d3._img) == 4, (scaricate(), len(d3._img)))
d3.close()

# ---------------------------------------------------------------- B
grossa = png(900, 900, rumore=True)
check("B (premessa) l'anteprima di prova pesa più del tetto di una tenuta", len(grossa) > G.TENUTE_MAX_FILE, len(grossa))
check("B un'anteprima pesante si tiene rimpicciolita, sotto il tetto", G.tieni_anteprima("eeeeeeeeee", grossa)
      and 0 < os.path.getsize(os.path.join(CARTELLA, "eeeeeeeeee.png")) <= G.TENUTE_MAX_FILE)
check("B …e si rilegge come PNG", (G.anteprima_tenuta("eeeeeeeeee") or b"").startswith(b"\x89PNG"))
veri = G.TENUTE_MAX_N, G.TENUTE_MAX_BYTE
G.TENUTE_MAX_N = 3
adesso = time.time()
for i, k in enumerate(("aaaaaaaaaa", "bbbbbbbbbb", "cccccccccc", "dddddddddd", "eeeeeeeeee")):
    os.utime(os.path.join(CARTELLA, k + ".png"), (adesso - 1000 + i * 100, adesso - 1000 + i * 100))
G.tieni_anteprima("ffffffffff", png(100, 100))
check("B oltre il numero massimo spariscono le più vecchie, le più recenti restano",
      sorted(os.listdir(CARTELLA)) == ["dddddddddd.png", "eeeeeeeeee.png", "ffffffffff.png"], sorted(os.listdir(CARTELLA)))
G.TENUTE_MAX_N, G.TENUTE_MAX_BYTE = 100, os.path.getsize(os.path.join(CARTELLA, "ffffffffff.png")) + 10
G.tieni_anteprima("gggggggggg", png(100, 100))
check("B oltre il peso massimo lo stesso", os.listdir(CARTELLA) == ["gggggggggg.png"], os.listdir(CARTELLA))
G.TENUTE_MAX_N, G.TENUTE_MAX_BYTE = veri
estraneo = os.path.join(CARTELLA, "appunti.txt")
open(estraneo, "w").write("non è nostro")
G.TENUTE_MAX_N = 0
G.tieni_anteprima("hhhhhhhhhh", png(50, 50))
check("B lo sfoltimento tocca solo le anteprime: un file d'altri resta", os.listdir(CARTELLA) == ["appunti.txt"], os.listdir(CARTELLA))
G.TENUTE_MAX_N = veri[0]
os.remove(estraneo)

# ---------------------------------------------------------------- C
G.tieni_anteprima("aaaaaaaaaa", PRIME["aaaaaaaaaa"])
p = os.path.join(CARTELLA, "aaaaaaaaaa.png")
check("C appena tenuta: si usa", G.anteprima_tenuta("aaaaaaaaaa") is not None)
check("C dopo più di 30 giorni non si usa più (si richiede di nuovo)",
      G.anteprima_tenuta("aaaaaaaaaa", adesso=time.time() + 31 * 86400) is None
      and G.anteprima_tenuta("aaaaaaaaaa", adesso=time.time() + 29 * 86400) is not None)
open(p, "wb").write(b"<html>non sono un PNG</html>")
check("C file che non è un PNG: non si usa", G.anteprima_tenuta("aaaaaaaaaa") is None)
open(p, "wb").write(b"\x89PNG\r\n\x1a\n" + b"\0" * (G.TENUTE_MAX_FILE + 5))
check("C file più grande del tetto: non si usa", G.anteprima_tenuta("aaaaaaaaaa") is None)
open(p, "wb").write(b"")
check("C file vuoto: non si usa", G.anteprima_tenuta("aaaaaaaaaa") is None)
for brutto in ("../../etc/passwd", "AAAAAAAAAA", "aaaa", "", None, "aaaaaaaaaa/../b"):
    check(f"C nome non valido {brutto!r}: niente letto e niente scritto fuori dalla cartella",
          G.anteprima_tenuta(brutto) is None and G.tieni_anteprima(brutto, PRIME["aaaaaaaaaa"]) is False)
open(p, "wb").write(b"\x89PNG\r\n\x1a\n" + b"\0" * 60)  # comincia come un PNG ma è rovinato
d4 = apri(3)
check("C anteprima tenuta rovinata: la finestra si apre lo stesso e le altre caselle ci sono",
      d4.lista.count() == 4 and len(d4._img) == 3 and "aaaaaaaaaa" not in d4._img, (d4.lista.count(), sorted(d4._img)))
d4.close()
os.remove(p)
vera_cartella = G._cartella_tenute
G._cartella_tenute = lambda: os.path.join(TMP, "prova.ini", "non-si-puo")  # dentro un file: non si può creare
check("C cartella che non si può scrivere: nessun errore, semplicemente non si tiene",
      G.tieni_anteprima("aaaaaaaaaa", PRIME["aaaaaaaaaa"]) is False and G.anteprima_tenuta("aaaaaaaaaa") is None)
d5 = apri(4)
check("C …e la Galleria funziona scaricando", len(d5._img) == 4 and len(scaricate()) >= 1, (len(d5._img), scaricate()))
d5.close()
G._cartella_tenute = vera_cartella

# ---------------------------------------------------------------- D
metti("mmmmmmmmmm", png(200, 200, "purple"), stato="attesa", chiave="segreta")
G.ricorda_mio("mmmmmmmmmm", "segreta", "Il mio", "2026-12-25")
d6 = apri(4)
d6.schede.setCurrentIndex(1)
spin(lambda: "mmmmmmmmmm" in d6._img and not d6.in_corso, 20)
check("D «I miei lavori»: l'anteprima di un lavoro in attesa arriva con la chiave…", "mmmmmmmmmm" in d6._img)
check("D …e non viene tenuta sul computer", not os.path.exists(os.path.join(CARTELLA, "mmmmmmmmmm.png")))
d6.close()

# ---------------------------------------------------------------- X
for k in list(PRIME) + ["dddddddddd"]:
    G.tieni_anteprima(k, finta.lavori[k]["parti"]["anteprima"])
vera = G.anteprima_tenuta
G.anteprima_tenuta = lambda ident, adesso=None: None  # guasto: non si guarda mai quello che c'è già
d7 = apri(4)
check("X guasto voluto «non guarda le tenute»: A se ne accorge (si riscarica tutto)", len(scaricate()) == 4, scaricate())
d7.close()
G.anteprima_tenuta = vera
d8 = apri(4)
check("X tolto il guasto non si scarica niente", scaricate() == [], scaricate())
d8.close()

finta.chiudi()
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
