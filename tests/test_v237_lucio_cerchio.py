# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.7 (Ale, 29/11/2026): «se chiedo a Lucio qualcosa del cerchio mi rimanda sempre alla Serie circolare e
non mi nomina mai il cerchio di "Ellisse e cerchio"; se cerco ellisse invece me lo dà».

Riprodotto sulla 0.23.6 con l'elenco vero dei comandi: «cerchio», «come faccio un cerchio», «fare un cerchio» davano
«forse cerchi…» con in testa la Serie circolare. Causa: la parola stava solo nelle domande sulle copie in cerchio e
sul testo in cerchio; lo strumento aveva una sola domanda con «cerchio».
Rimedio: una scheda sua («Disegnare un cerchio o un'ellisse») e qualche domanda in più per ovale e linea.
Prove: le domande sul cerchio portano allo strumento; quelle sulle copie, sul testo e sul centrare restano dov'erano;
gli altri strumenti di disegno rispondono con il loro nome; difetto rimesso apposta.
Uso: python tests/test_v237_lucio_cerchio.py [classica|banco]
"""
import os
import sys
import tempfile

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


from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from freelasercut.lucio import motore, schede_it  # noqa: E402
from freelasercut.ui import lucio_ui  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

w = MainWindow()
cat = lucio_ui.catalogo(w)


def ask(q, m=None):
    esito, ss = (m or motore.Lucio(cat)).rispondi(q)
    return esito, [s["id"] for s in ss], [s["titolo"] for s in ss]


CERCHIO = ("cerchio", "come faccio un cerchio", "come si fa un cerchio", "fare un cerchio", "disegnare un cerchio",
           "mi serve un cerchio", "dove trovo il cerchio", "cerchio perfetto", "cerchi", "ellisse", "tondo", "ovale",
           "disegnare un ovale", "ma come cavolo si fa un cerchio?")
STRUMENTO = {"cerchio", "cmd:tool:ellipse"}
print("--- A. il cerchio")
for q in CERCHIO:
    esito, ids, titoli = ask(q)
    check(f"A «{q}»: risposta sicura, lo strumento del cerchio", esito == "risposta" and ids and ids[0] in STRUMENTO,
          (esito, titoli))
esito, ids, titoli = ask("voglio fare un cerchio di 50 mm")
check("A «un cerchio di 50 mm»: lo strumento oppure la forma con misure esatte",
      esito == "risposta" and ids[0] in STRUMENTO | {"cmd:exact_shape", "misure", "fallo_tu"}, (esito, titoli))
card = next((s for s in schede_it.SCHEDE if s["id"] == "cerchio"), None)
check("A la scheda nomina «Ellisse e cerchio», il tasto E, Maiusc per il cerchio perfetto e la strada per il diametro",
      card is not None and all(x in card["risposta"] for x in ("«Ellisse e cerchio»", "tasto E", "Maiusc", "Ctrl",
                                                              "«Crea forma con misure esatte…»")), card)
check("A …e i suoi rimandi esistono: la scheda della guida dello strumento e il comando delle misure esatte",
      card is not None and card["refs"] == ["H:tool:ellipse", "A:exact_shape"] and "tool:ellipse" in HELP
      and "exact_shape" in w.acts and any(c["chiave"] == "tool:ellipse" for c in cat))
check("A …la guida dello strumento dice le stesse cose della scheda (Maiusc = cerchio, Ctrl = dal centro)",
      "Maiusc" in HELP["tool:ellipse"][1] and "Ctrl" in HELP["tool:ellipse"][1], HELP["tool:ellipse"])

print("--- B. quello che c'era resta dov'era")
SAME = {"copie in cerchio": {"cmd:circ_array", "serie"}, "petali in cerchio": {"cmd:circ_array", "serie"},
        "disporre in cerchio": {"cmd:circ_array", "serie"}, "serie circolare": {"cmd:circ_array"},
        "scritta in cerchio": {"cmd:text_path", "testo_curvo"}, "testo attorno a un cerchio": {"cmd:text_path", "testo_curvo"},
        "centrare la scritta nel cerchio": {"cmd:align_center", "allinea"},
        "tenere solo la parte dentro il cerchio": {"cmd:crop_shape"},
        "rettangolo": {"cmd:tool:rect"}, "quadrato": {"cmd:tool:rect"}, "come faccio un rettangolo": {"cmd:tool:rect"},
        "poligono": {"cmd:tool:polygon"}, "triangolo": {"cmd:tool:polygon"}, "esagono": {"cmd:tool:polygon"},
        "stella": {"cmd:tool:star"}, "scrivere un testo": {"cmd:tool:text"},
        "tagliare lungo la linea": {"linea_taglio", "livello_linea", "modo_linea"} | {
            s["id"] for s in schede_it.SCHEDE if "lungo la linea" in s["titolo"]}}
for q, ok_ids in SAME.items():
    esito, ids, titoli = ask(q)
    check(f"B «{q}»: come prima", esito == "risposta" and ids and ids[0] in ok_ids, (esito, ids, titoli))
for q in ("come faccio una linea", "disegnare una linea", "tirare una riga"):
    esito, ids, titoli = ask(q)
    check(f"B «{q}»: lo strumento Linee e curve", esito == "risposta" and ids[0] == "cmd:tool:line", (esito, titoli))
check("B parole senza senso e domande fuori tema: ancora «non lo so», senza inventare",
      ask("xyzzy plugh frobnicate")[0] == "non_so" and ask("come si fa a incidere sulla luna")[0] != "risposta")
check("B nessuna scheda doppia e nessuna domanda ripetuta dentro la scheda nuova",
      len({s["id"] for s in schede_it.SCHEDE}) == len(schede_it.SCHEDE)
      and card is not None and len(set(card["domande"])) == len(card["domande"]))

print("--- C. difetto rimesso apposta")
keep = list(schede_it.SCHEDE)
schede_it.SCHEDE[:] = [s for s in keep if s["id"] != "cerchio"]
old = [ask(q) for q in ("cerchio", "come faccio un cerchio", "fare un cerchio")]
schede_it.SCHEDE[:] = keep
check("C senza la scheda nuova torna il difetto: «cerchio» non dà più una risposta sicura sullo strumento",
      all(not (e == "risposta" and ids and ids[0] in STRUMENTO) for e, ids, _t in old), old)
check("C …e in testa alle proposte c'erano le copie in cerchio (quello che vedeva Ale)",
      all(ids and ids[0] in {"cmd:circ_array", "serie"} for _e, ids, _t in old), old)
esito, ids, titoli = ask("cerchio")
check("C rimessa la scheda, la risposta torna giusta", esito == "risposta" and ids[0] in STRUMENTO, (esito, titoli))

# ====================================================================== D. il volo parte dal riquadro di Lucio
# Ale, 29/11: «quando si preme Mostrami lui parte dalla barra in basso e ritorna lì: sarebbe più figo partisse dalla sua
# immagine nella finestra (lasciando momentaneamente lo spazio vuoto) e ritornasse lì (riempiendolo in maniera statica)»
print("--- D. il volo parte dal riquadro di Lucio")
import time  # noqa: E402

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtCore import QVariantAnimation  # noqa: E402


def wait(cond, t=6.0):
    e = time.time() + t
    while time.time() < e and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


w.show()
wait(lambda: False, 0.3)
L = w.lucio
L.apri()
L.chiedi("come faccio un cerchio")
P = L.pannello
piena = P.faccia.pixmap() is not None and not P.faccia.pixmap().isNull()
casa = QPointF(P.faccia.mapToGlobal(P.faccia.rect().center()))
check("D0 nel pannello aperto il riquadro di Lucio è pieno, 84 × 84", piena and P.isVisible() and P.faccia.width() == 84 == P.faccia.height())
esito = L.mostra("tool:ellipse")
in_volo = L.volo is not None and L.volo.isVisible()
check("D1 Mostrami sullo strumento del cerchio: Lucio vola verso il pulsante della barra", esito == "barra" and in_volo, esito)
if in_volo:
    check("D2 parte dal suo riquadro nel pannello, non dal pulsante in basso",
          abs(L.volo._da.x() - casa.x()) < 1.5 and abs(L.volo._da.y() - casa.y()) < 1.5, (L.volo._da, casa))
    check("D2 …e il riquadro resta vuoto, della stessa grandezza (il testo non si sposta)",
          P.faccia.pixmap().isNull() and P.faccia.width() == 84 == P.faccia.height())
    P.di("Una risposta nuova mentre Lucio è in giro.", "fermo")
    check("D3 una risposta che arriva mentre vola non lo fa ricomparire nel riquadro", P.faccia.pixmap().isNull())
    check("D4 arrivato al comando resta lì a indicarlo, e il riquadro è ancora vuoto",
          wait(lambda: L.volo.anim.state() != QVariantAnimation.Running) and L.volo.isVisible() and P.faccia.pixmap().isNull())
    casa = QPointF(P.faccia.mapToGlobal(P.faccia.rect().center()))  # la risposta nuova può aver spostato il pannello
    L._atterra()
    check("D5 il ritorno punta al riquadro, dov'è adesso", abs(L.volo._a.x() - casa.x()) < 1.5 and abs(L.volo._a.y() - casa.y()) < 1.5,
          (L.volo._a, casa))
    check("D5 …e all'arrivo Lucio sparisce dall'aria e il riquadro torna pieno, fermo",
          wait(lambda: not L.volo.isVisible()) and not P.faccia.pixmap().isNull() and not L.volo._bob.isActive())
    casa = QPointF(P.faccia.mapToGlobal(P.faccia.rect().center()))
    L.mostra("tool:ellipse")
    vuoto = P.faccia.pixmap().isNull()
    L._atterra(subito=True)
    check("D6 fermato di colpo (un'altra domanda, un altro Mostrami): il riquadro torna pieno subito",
          vuoto and not L.volo.isVisible() and not P.faccia.pixmap().isNull())
    from freelasercut.ui import lucio_ui as _lu  # noqa: E402

    keep_dal = _lu.LucioUI._dal_pannello
    _lu.LucioUI._dal_pannello = lambda self: False
    L.mostra("tool:ellipse")
    da_bottone = abs(L.volo._da.x() - casa.x()) > 3 or abs(L.volo._da.y() - casa.y()) > 3
    pieno = not P.faccia.pixmap().isNull()
    L._atterra(subito=True)
    _lu.LucioUI._dal_pannello = keep_dal
    check("D7 difetto rimesso apposta: senza la partenza dal pannello Lucio parte da un'altra parte e il riquadro resta "
          "pieno (le prove D2 lo vedono)", da_bottone and pieno)
    P.hide()
    wait(lambda: False, 0.1)
    if L.bottone is not None and L.bottone.isVisible():
        L.mostra("tool:ellipse")
        bc = QPointF(L.bottone.mapToGlobal(L.bottone.rect().center()))
        check("D8 a pannello chiuso parte dal pulsante, come prima", L.volo.isVisible()
              and abs(L.volo._da.x() - bc.x()) < 1.5 and abs(L.volo._da.y() - bc.y()) < 1.5, (L.volo._da, bc))
        L._atterra(subito=True)

w.editor.dirty = False
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
