# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.6 (idea di Ale, 28/11/2026): Lucio, l'assistente che risponde alle domande dentro il programma.
In prova, con l'interfaccia in italiano (dalla 0.23.8 anche in inglese: test_v238_lucio_inglese); si spegne da Impostazioni → Assistente Lucio.

Prove: (A) l'archivio delle risposte parla del programma com'è adesso: ogni comando, scheda della guida e scritta
citata esiste davvero; chiesto per nome, ogni comando viene trovato; (B) domande scritte come le scriverebbe una
persona, domande che non c'entrano, tono, pulizia dei dati personali; (C) «guardo io» sullo stato vero della finestra;
(D) pulsante, fumetto, «Mostrami» (menu aperto e comando evidenziato, oppure la ricerca nel Banco), niente menu e
niente voli mentre il laser lavora, Senza voli, Spento; (E) una domanda parte solo se la persona dice di sì, e parte
solo quello che ha visto; (F) in un'altra lingua Lucio non c'è; (G) traduzioni e guida; (H) guasti messi apposta.
Le domande di questa prova sono scritte per la prova: quelle vere degli utenti non stanno nel programma.
Uso: python tests/test_v236_lucio.py [classica|banco]
"""
import glob
import json
import os
import sys
import tempfile
import time
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
UI = "banco" if "banco" in sys.argv else "classica"
os.environ["FLC_UI"] = UI
for _k in ("FLC_NO_DIALOGS", "FLC_NO_FIRST_RUN", "FLC_NO_UPDATE"):
    os.environ[_k] = "1"
os.environ["FLC_LANG"] = "it"
_T = tempfile.mkdtemp()
os.environ["APPDATA"] = _T
os.environ["XDG_CONFIG_HOME"] = _T
os.environ["FLC_SETTINGS_INI"] = os.path.join(_T, "prova.ini")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("  OK  " if cond else "  KO  ") + f"[{UI}] " + name, info if not cond else "", flush=True)


from PySide6.QtWidgets import QApplication, QDialog, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])
from freelasercut import i18n, support  # noqa: E402

i18n.set_language("it")
from freelasercut.core.document import RectShape  # noqa: E402
from freelasercut.lucio import motore, schede_it  # noqa: E402
from freelasercut.ui import lucio_ui, main_window as mw  # noqa: E402
from freelasercut.ui.help_texts import HELP  # noqa: E402


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def avvia():
    w = mw.MainWindow()
    w.resize(1400, 900)
    w.show()
    spin(0.5)
    return w


def chiudi(w):
    if getattr(w, "lucio", None) is not None:
        w.lucio.chiudi()
    w.editor.dirty = False
    w.close()
    spin(0.2)


def tasti(L):
    return [b for b in L.pannello.findChildren(QPushButton) if b.isVisible()]


def premi(L, inizio):
    for b in tasti(L):
        if b.text().startswith(inizio):
            b.click()
            spin(0.05)
            return True
    return False


w = avvia()
L = w.lucio
banco = getattr(w, "banco", None) is not None

# ------------------------------------------------------------------ A. l'archivio e il programma vero
print("A. L'archivio parla del programma com'è adesso")
check("A1 Lucio c'è, con il comando «Chiedi a Lucio» (Ctrl+F1) e il motore non ancora caricato",
      L is not None and "lucio" in w.acts and w.acts["lucio"].shortcut().toString() == "Ctrl+F1" and L.motore is None)
doppi = [k for k, a in w.acts.items() if k != "lucio" and a.shortcut().toString() == "Ctrl+F1"]
check("A2 Ctrl+F1 non era di un altro comando", not doppi, doppi)
sorgenti = "\n".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(ROOT, "freelasercut", "**", "*.py"),
                                                                          recursive=True) if "lucio" not in p)


def rif_rotti(schede):
    """I riferimenti di una scheda che nel programma non esistono più: H: guida, A: comando, T: scritta."""
    out = []
    for s in schede:
        for r in s.get("refs", ()):
            tipo, k = r[:2], r[2:]
            ok = (k in HELP) if tipo == "H:" else (k in w.acts or k[5:] in w.tool_actions) if tipo == "A:" else \
                ('"' + k in sorgenti or "«" + k in sorgenti or k in sorgenti) if tipo == "T:" else False
            if not ok:
                out.append((s["id"], r))
    return out


rotti = rif_rotti(schede_it.SCHEDE)
n_rif = sum(len(s["refs"]) for s in schede_it.SCHEDE)
check(f"A3 tutti i {n_rif} riferimenti delle {len(schede_it.SCHEDE)} schede esistono nel programma", not rotti and n_rif > 150,
      rotti[:5])
cat = lucio_ui.catalogo(w)
chiavi = {v["chiave"] for v in cat}
orfane = [k for k in schede_it.DOMANDE_COMANDI if k not in chiavi]
check("A4 le domande da principiante puntano tutte a un comando o a una scheda che esiste", not orfane, orfane[:6])
# le voci in prova che questa persona non vede non si propongono (0.23.19)
nascoste = {k for k in lucio_ui.IN_PROVA if not w.acts[k].isVisible()}
check("A5 il catalogo prende tutti i comandi e le schede della guida, con il posto dove stanno",
      len(cat) > 230 and all((k in chiavi) != (k in nascoste) for k in w.acts) and all(k in chiavi or k in nascoste for k in HELP)
      and sum(1 for v in cat if v["dove"]) > 150, (len(cat), sum(1 for v in cat if v["dove"])))
t0 = time.time()
m = L._pronto()
check("A6 il motore è pronto in meno di 3 secondi", time.time() - t0 < 3.0 and len(m.a.schede) == len(schede_it.SCHEDE),
      round(time.time() - t0, 2))

trovati = proposti = 0
persi = []
nomi = [(k, a.text().replace("&", "").split("\t")[0].rstrip("…")) for k, a in w.acts.items()
        if k != "lucio" and a.isVisible() and len(a.text()) > 3 and lucio_ui.percorsi_menu(w).get(id(a))]
t0 = time.time()
for k, nome in nomi:
    m.prima = None
    esito, ss = m.rispondi("dove trovo il comando " + nome)
    dentro = any(s["id"] == "cmd:" + k or s.get("mostra") == k or ("A:" + k) in s.get("refs", ())
                 or ("H:" + k) in s.get("refs", ()) or s["titolo"] == nome for s in ss)
    if dentro and esito == "risposta":
        trovati += 1
    elif dentro:
        proposti += 1
    else:
        persi.append(nome)
ms = (time.time() - t0) * 1000 / max(1, len(nomi))
check(f"A7 chiesto per nome, ogni comando dei menu viene trovato o proposto (almeno 95% su {len(nomi)})",
      len(nomi) > 150 and (trovati + proposti) >= 0.95 * len(nomi), (trovati, proposti, persi[:8]))
check("A8 almeno l'85% lo trova da solo, senza chiedere", trovati >= 0.85 * len(nomi), (trovati, len(nomi)))
check("A9 una risposta arriva in meno di 60 ms", ms < 60, round(ms, 1))

# ------------------------------------------------------------------ B. domande, tono, pulizia
print("B. Domande scritte da una persona, tono, pulizia")
DOMANDE = [
    ("come faccio a tagliare per ultimo il contorno?", {"ordine_livelli", "cmd:layers:sort"}),
    ("dove sta separa?", {"separa", "cmd:ungroup"}),
    ("premo avvia ma il laser non incide niente", {"non_incide"}),
    ("come cambio la lingua del programma", {"lingua"}),
    ("voglio che il laser faccia tutte le passate su un pezzo prima di passare all'altro", {"passate_forma"}),
    ("mi si accende la webcam del computer quando apro il programma", {"webcam_pc"}),
    ("come allineo due forme tenendone ferma una", {"allinea"}),
    ("si può fare una linea tratteggiata?", {"tratteggio"}),
    ("come faccio due pezzi larghi uguali", {"stessa_misura"}),
    ("come annullo l'ultima cosa che ho fatto", {"cmd:undo", "annulla"}),
]
giuste, male = 0, []
for q, attese in DOMANDE:
    m.prima = None
    esito, ss = m.rispondi(q)
    ids = {s["id"] for s in ss}
    if esito != "non_so" and ids & attese:
        giuste += 1
    else:
        male.append((q, esito, sorted(ids)))
check(f"B1 dieci domande scritte con parole proprie: la risposta giusta c'è almeno in 9 ({giuste}/10)", giuste >= 9, male)
m.prima = None
check("B2 parole senza senso: «non lo so», senza inventare", m.rispondi("xyzzy plugh frobnicate")[0] == "non_so")
fuori = [m.rispondi(q)[0] for q in ("come si fa a incidere sulla luna", "posso incidere il cioccolato",
                                    "quanto costa un biglietto del treno")]
check("B3 una domanda che parla d'altro non riceve mai una risposta sicura", "risposta" not in fuori, fuori)
check("B4 domanda vuota: «non lo so»", m.rispondi("   ")[0] == "non_so" and m.rispondi(None)[0] == "non_so")
arr = "ma come cavolo si fa a spegnere un livello?!?"
ap1, ap2 = motore.apertura(arr, "risposta"), motore.apertura(arr, "risposta")
check("B5 a una domanda arrabbiata risponde con una battuta garbata, sempre la stessa per la stessa domanda",
      motore.sfogo(arr) and ap1 and ap1 == ap2 and not motore.sfogo("come si spegne un livello?"), (ap1,))
brutte = ("stupid", "idiot", "scem", "cretin", "imbecill", "colpa tua")
tutte = [a for gruppo in (motore.APERTURE_SFOGO, motore.APERTURE_NON_SO, motore.APERTURE_FORSE) for a in gruppo]
check("B6 nessuna battuta offende chi scrive", tutte and not [a for a in tutte if any(b in a.lower() for b in brutte)])
sporca = ("scrivimi a mario.rossi@example.com o al 333 1234567, il file è C:\\Users\\Mario\\Desktop\\targa.svg "
          "e /home/mario/lavori/x.dxf, il laser è su 192.168.1.50")
pulita = motore.pulisci(sporca)
check("B7 la pulizia toglie email, telefono, percorsi e indirizzi di rete",
      not any(x in pulita for x in ("mario.rossi", "example.com", "1234567", "Users", "Desktop", "targa.svg",
                                    "/home/mario", "192.168")), pulita)
pk = motore.pacchetto(sporca, "0.23.6", "Classica", ["Uno", "Due"], "Uno", False)
check("B8 nel pacchetto ci sono solo le otto voci dichiarate, e la domanda è quella pulita",
      set(pk) == {"tipo", "domanda", "lingua", "versione", "interfaccia", "proposte", "scelta", "utile"}
      and pk["domanda"] == pulita and pk["tipo"] == "domanda-assistente", sorted(pk))
check("B9 una domanda lunghissima viene accorciata", len(motore.pulisci("parola " * 500)) <= motore.MAX_DOMANDA)

# ------------------------------------------------------------------ C. «guardo io»
print("C. Lucio guarda lo stato del programma")
st = lucio_ui.stato(w)
check("C1 piano vuoto, laser scollegato: lo stato lo dice", st["collegato"] is False and st["lavoro"] is False
      and st["livelli"] == [] and st["fuori_piano"] is False, st)
check("C2 «non incide» con il laser scollegato: la prima cosa che dice è di collegarlo",
      "colleg" in (motore.controlla(st) or "").lower(), motore.controlla(st))
from PySide6.QtGui import QTransform  # noqa: E402

r = RectShape(40, 30, layer=2)
r.apply(QTransform.fromTranslate(10, 10))
w.editor.doc.shapes.append(r)
w.editor.doc.layer(2).output = False
st = lucio_ui.stato(w)
check("C3 una forma su un livello con «Incidi» spento: lo stato lo riporta, senza niente del disegno",
      len(st["livelli"]) == 1 and st["livelli"][0]["incidi"] is False and set(st["livelli"][0]) == {"nome", "forme", "incidi",
                                                                                                 "potenza"}, st)
st2 = dict(st, collegato=True)
check("C4 collegato ma con «Incidi» spento: Lucio indica il livello spento", "incidi" in (motore.controlla(st2) or "").lower(),
      motore.controlla(st2))
w.editor.doc.layer(2).output = True
r.apply(QTransform.fromTranslate(w.profile.bed_x + 50, 0))
check("C5 una forma fuori dal piano viene vista", lucio_ui.stato(w)["fuori_piano"] is True)
r.apply(QTransform.fromTranslate(-(w.profile.bed_x + 50), 0))
t = RectShape(10, 10, layer=lucio_ui.TOOL_LAYER)
t.apply(QTransform.fromTranslate(5, 5))
w.editor.doc.shapes.append(t)
check("C6 il livello degli attrezzi non conta fra quelli da incidere", len(lucio_ui.stato(w)["livelli"]) == 1)
from freelasercut.ui.editor import TOOL_LAYER  # noqa: E402

check("C7 il numero del livello degli attrezzi è quello del programma", lucio_ui.TOOL_LAYER == TOOL_LAYER)
w.editor.doc.shapes.clear()

# ------------------------------------------------------------------ D. pulsante, fumetto, Mostrami
print("D. Pulsante, fumetto, Mostrami")
b = L.bottone
check("D1 il pulsante di Lucio c'è, si vede, ha la sua icona e la scheda della guida",
      b is not None and b.isVisible() and not b.icon().isNull() and b.property("help_key") == "lucio" and "lucio" in HELP)
check("D1b si riconosce (Ale: «non si vede quasi per niente»): la faccia alta quasi quanto il pulsante e il nome accanto",
      b.text() == "Lucio" and b.iconSize().height() >= (24 if banco else b.height() - 8) and b.iconSize().height() >= 17
      and b.width() >= b.iconSize().width() + 30, (b.size(), b.iconSize()))
im_f = lucio_ui.faccia(22).pixmap(22, 22).toImage()
pieni = sum(1 for x in range(22) for y in range(22) if im_f.pixelColor(x, y).alpha() > 128)
check("D1c la faccia riempie il quadrato dell'icona (più di metà dei pixel: prima era una figurina in mezzo al vuoto)",
      pieni > 0.5 * 22 * 22, pieni)
if banco:
    lay = w.banco.search.parentWidget().layout()
    check("D2 nel Banco sta subito dopo «Cosa vuoi fare?»", lay.indexOf(b) == lay.indexOf(w.banco.search) + 1)
else:
    check("D2 nella barra in basso, accanto a «Cerca un comando», che resta dov'era",
          b.parentWidget() is w.statusBar() and w.cmd_palette.holder.parentWidget() is w.statusBar()
          and 0 < b.x() - (w.cmd_palette.holder.x() + w.cmd_palette.holder.width()) < 40,
          (b.x(), w.cmd_palette.holder.x() + w.cmd_palette.holder.width()))
    con = w.statusBar().sizeHint().height()
    b.hide()
    spin(0.05)
    senza = w.statusBar().sizeHint().height()
    b.show()
    spin(0.05)
    check("D2b il pulsante non fa crescere la barra di stato nemmeno di un pixel (il piano resta alto uguale)",
          con == senza and 19 <= b.height() <= w.cmd_palette.holder.height(), (con, senza, b.height()))
aiuto = [a for a in w.m_help.actions() if not a.isSeparator()]
check("D3 nel menu Aiuto è la seconda voce: la prima resta «Cerca un comando…»", aiuto[1] is w.acts["lucio"], aiuto[1].text())
pose = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(lucio_ui.POSE_DIR, "*.png")))
servono = {"fermo", "saluta", "evviva", "non_so", "indica_dx", "indica_sx", "volo_dx", "volo_sx", "volo_su"}
peso = sum(os.path.getsize(p) for p in glob.glob(os.path.join(lucio_ui.POSE_DIR, "*.png")))
check("D4 le figure di Lucio ci sono tutte e pesano meno di 1 MB", servono <= set(pose) and peso < 1_000_000
      and lucio_ui.posa("fermo", 84) is not None, (pose, peso))
w.acts["lucio"].trigger()
spin(0.2)
P = L.pannello
check("D5 il comando apre il fumetto dentro la finestra, con il saluto e il campo pronto",
      P is not None and P.isVisible() and "Lucio" in P.fumetto.text() and P.parentWidget() is w
      and w.rect().contains(P.geometry()), P.geometry() if P else None)
P.campo.setText("dove sta separa?")
P.b_chiedi.click()
spin(0.2)
check("D6 scrivo, premo Chiedi: nel fumetto c'è la risposta con il posto del comando, e il tasto «Mostrami»",
      "Separa" in P.fumetto.text() and any("Mostrami" in x.text() for x in tasti(L)) and P.campo.text() == "",
      P.fumetto.text()[:200])
check("D7 il fumetto sta tutto nella finestra e i tasti non coprono il testo",
      w.rect().contains(P.geometry()) and P.area.geometry().bottom() <= min(x.geometry().top() for x in tasti(L)
                                                                             if "Mostrami" in x.text()))
premi(L, "👉")
spin(0.8)
if banco:
    pal = w.banco.palette
    check("D8 Mostrami nel Banco: si apre la ricerca dei comandi con «Separa» già scritto e trovato",
          pal.isVisible() and pal.edit.text() == "Separa" and pal.list.count() >= 1
          and pal.list.item(0).data(0x0100) is w.acts["ungroup"], pal.edit.text())
    pal.hide()
else:
    aperti = L._menu_aperti
    check("D8 Mostrami: si apre il menu Disponi con «Separa» evidenziato e l'anello arancione attorno",
          aperti and aperti[-1].isVisible() and aperti[-1].activeAction() is w.acts["ungroup"]
          and L.anello is not None and L.anello.isVisible()
          and L.anello.geometry().contains(aperti[-1].mapToGlobal(aperti[-1].actionGeometry(w.acts["ungroup"]).center())))
    check("D9 Lucio vola fin lì (voli accesi) senza prendersi il mouse né la tastiera",
          L.volo is not None and L.volo.isVisible())
    from PySide6.QtCore import Qt  # noqa: E402

    check("D10 anello e volo lasciano passare i clic e non rubano il fuoco",
          all(x.testAttribute(Qt.WA_TransparentForMouseEvents) and x.testAttribute(Qt.WA_ShowWithoutActivating)
              and x.focusPolicy() == Qt.NoFocus for x in (L.anello, L.volo)))
    spin(1.6)
    for mnu in aperti:
        mnu.hide()
    spin(0.3)
    check("D11 chiuso il menu, l'anello sparisce", not L.anello.isVisible())
    L._atterra(subito=True)
    # un comando in un sottomenu: si aprono tutti e due
    sotto = [(k, v) for k, v in ((k, lucio_ui.percorsi_menu(w).get(id(a))) for k, a in w.acts.items()) if v and len(v[0]) >= 3]
    k3, via3 = sotto[0]
    L.apri()
    check("D12 un comando dentro un sottomenu: Mostrami apre menu e sottomenu fino al comando", L.mostra(k3) == "menu")
    spin(0.8)
    check("D13 …e l'ultimo menu aperto ha proprio quel comando evidenziato",
          len(L._menu_aperti) == len(via3[0]) - 1 and L._menu_aperti[-1].activeAction() is w.acts[k3],
          (k3, [x.title() for x in L._menu_aperti]))
    for mnu in reversed(L._menu_aperti):
        mnu.hide()
    spin(0.2)
    L._atterra(subito=True)

# mentre il laser lavora
L.apri()
L.chiedi("dove sta separa?")
w.ctl._job_active = True
prima_menu = list(L._menu_aperti)
esito_lavoro = L.mostra("ungroup")
spin(0.5)
check("D14 mentre il laser lavora «Mostrami» non apre menu, non fa volare niente e lo dice",
      esito_lavoro == "lavoro" and not any(x.isVisible() for x in w.findChildren(type(w.m_help)))
      and not (L.volo is not None and L.volo.isVisible()) and not (L.anello is not None and L.anello.isVisible())
      and "lavora" in P.fumetto.text() and (banco is False or not w.banco.palette.isVisible()), esito_lavoro)
check("D15 mentre lavora Lucio risponde lo stesso a parole", L.chiedi("come cambio la lingua")[0] in ("risposta", "chiedi"))
w.ctl._job_active = False

# Senza voli e Spento
L.imposta_modo("noflight")
check("D16 «Senza voli»: la scelta si ricorda e il pulsante resta", w.qs.value("lucio_mode") == "noflight" and b.isVisible()
      and L.a_modo["noflight"].isChecked())
if not banco:
    L.chiedi("dove sta separa?")
    L.mostra("ungroup")
    spin(0.6)
    check("D17 «Senza voli»: il menu si apre e l'anello c'è, ma Lucio non vola",
          L.anello.isVisible() and not (L.volo is not None and L.volo.isVisible()))
    for mnu in L._menu_aperti:
        mnu.hide()
    spin(0.2)
L.imposta_modo("off")
spin(0.1)
check("D18 «Spento»: via il pulsante, via il fumetto, il comando non si vede e non si può usare",
      not b.isVisible() and not P.isVisible() and not w.acts["lucio"].isVisible() and not w.acts["lucio"].isEnabled())
L.apri()
check("D19 «Spento»: anche chiamato, il fumetto non si apre", not P.isVisible())
check("D20 la voce per riaccenderlo resta in Impostazioni → Assistente Lucio",
      L.m_modo.menuAction() in w.m_settings.actions() and all(L.a_modo[k].isVisible() and L.a_modo[k].isEnabled()
                                                              for k in lucio_ui.MODI))
chiudi(w)
w = avvia()
L = w.lucio
check("D21 riaperto il programma resta spento: niente pulsante in vista e il motore non viene caricato",
      L is not None and L.motore is None and (L.bottone is None or not L.bottone.isVisible()) and L.pannello is None)
L.imposta_modo("on")
spin(0.1)
check("D22 riacceso da Impostazioni: il pulsante torna", L.bottone is not None and L.bottone.isVisible()
      and w.acts["lucio"].isEnabled())

# ------------------------------------------------------------------ E. la domanda anonima
print("E. Una domanda parte solo se la persona dice di sì")
partiti = []
vero_send = support.send


def finto_send(zip_path, code, user=None, contact="", summary="", **kw):
    with zipfile.ZipFile(zip_path) as z:
        nomi_zip = z.namelist()
        dentro = json.loads(z.read("domanda.json").decode("utf-8"))
    partiti.append(dict(code=code, user=user, contact=contact, summary=summary, nomi=nomi_zip, dentro=dentro, kw=kw))
    return True, code


support.send = finto_send
risposta_dialogo = {"ok": False, "testo": None, "mai": False, "visto": []}
vero_exec = lucio_ui.InvioDialog.exec


def finto_exec(self):
    risposta_dialogo["visto"].append(self.testo.toPlainText())
    if risposta_dialogo["testo"] is not None:
        self.testo.setPlainText(risposta_dialogo["testo"])
    self.mai.setChecked(risposta_dialogo["mai"])
    return QDialog.Accepted if risposta_dialogo["ok"] else QDialog.Rejected


lucio_ui.InvioDialog.exec = finto_exec
L.apri()
P = L.pannello
Q = "frobnicate xyzzy, scrivimi a mario.rossi@example.com"
check("E1 Lucio non sa rispondere: lo dice e offre di mandare la domanda", L.chiedi(Q)[0] == "non_so"
      and any(x.text().startswith("✉") for x in tasti(L)))
spin(0.3)
check("E2 finché nessuno preme, non parte niente", partiti == [])
premi(L, "✉")
spin(0.5)
check("E3 la finestra mostra il testo già ripulito; premuto «Non mandare» non parte niente",
      partiti == [] and risposta_dialogo["visto"] and "mario.rossi" not in risposta_dialogo["visto"][-1]
      and "frobnicate" in risposta_dialogo["visto"][-1], risposta_dialogo["visto"])
risposta_dialogo.update(ok=True, testo="frobnicate xyzzy, sono luigi@example.org, C:\\Users\\Luigi\\a.svg")
L.chiedi(Q)
premi(L, "✉")
t0 = time.time()
while not partiti and time.time() - t0 < 5:
    spin(0.05)
spin(0.2)
check("E4 premuto «Manda» parte una volta sola", len(partiti) == 1, len(partiti))
if partiti:
    x = partiti[0]
    check("E5 quello che la persona ha aggiunto nella finestra viene ripulito di nuovo prima di partire",
          "luigi" not in json.dumps(x, ensure_ascii=False).lower() and "Users" not in json.dumps(x, ensure_ascii=False)
          and "frobnicate" in x["dentro"]["domanda"], x["dentro"])
    check("E6 nello zip c'è solo domanda.json, con le otto voci dichiarate",
          x["nomi"] == ["domanda.json"] and set(x["dentro"]) == {"tipo", "domanda", "lingua", "versione", "interfaccia",
                                                                "proposte", "scelta", "utile"}, x["nomi"])
    check("E7 nessun contatto, nessun nome per i ringraziamenti; codice LUCIO-…, oggetto «Domanda a Lucio»",
          x["contact"] == "" and "grazie" not in (x["user"] or {}) and x["code"].startswith("LUCIO-")
          and x["user"]["oggetto"] == "Domanda a Lucio", (x["code"], x["user"]))
    tutto = json.dumps(x, ensure_ascii=False)
    import getpass
    import socket

    check("E8 dentro non ci sono il nome del PC, l'utente, la cartella di casa o il laser scelto",
          socket.gethostname() not in tutto and os.path.expanduser("~") not in tutto
          and (len(getpass.getuser()) < 4 or getpass.getuser() not in tutto) and w.profile.name not in tutto)
    check("E9 Lucio ringrazia", "grazie" in P.fumetto.text().lower(), P.fumetto.text())
partiti.clear()
support.send = lambda *a, **k: (False, "rete assente")
L.chiedi(Q)
premi(L, "✉")
spin(0.8)
check("E10 se l'invio non riesce lo dice, senza far finta", "Non sono riuscito" in P.fumetto.text(), P.fumetto.text())
support.send = finto_send
risposta_dialogo.update(ok=False, testo=None, mai=True)
L.chiedi(Q)
premi(L, "✉")
spin(0.3)
L.chiedi(Q)
check("E11 «Non propormelo più»: non parte niente e il tasto non compare più",
      partiti == [] and not any(x.text().startswith("✉") for x in tasti(L)) and w.qs.value("lucio_send_off") in (True, "true"))
w.qs.remove("lucio_send_off")
risposta_dialogo.update(ok=False, mai=False)
L.chiedi("dove sta separa?")
premi(L, "No")
spin(0.1)
check("E12 «Ti è stata utile? No»: si scusa e offre di mandare la domanda, niente parte da solo",
      any(x.text().startswith("✉") for x in tasti(L)) and partiti == [])
L.chiedi("dove sta separa?")
premi(L, "Sì")
spin(0.1)
check("E13 «Sì»: ringrazia e non manda niente", "utile" in P.fumetto.text() and partiti == []
      and not any(x.text().startswith("✉") for x in tasti(L)))
m = L._pronto()
m.prima = None
L.chiedi("come si esposrta un file in svg?")
prop = [x for x in tasti(L) if x.objectName() == "lucioScelta"]
check("E14 quando non è sicuro propone fino a tre risposte più «Nessuna di queste»",
      1 <= len(prop) <= 3 and any(x.text() == "Nessuna di queste" for x in tasti(L)), [x.text() for x in tasti(L)])
if prop:
    prop[0].click()
    spin(0.1)
    check("E15 scelta una proposta, la mostra come risposta", prop[0].text() in P.fumetto.text() or "<b>" in P.fumetto.text())
codice_vero = []
ok, info = lucio_ui.spedisci(motore.pacchetto("prova", "0.23.6", "Classica"),
                             send=lambda zp, code, **k: (codice_vero.append((zp, os.path.exists(zp), k)), (True, code))[1])
check("E16 lo zip provvisorio c'è durante l'invio e viene cancellato dopo; il contatto resta vuoto",
      ok and codice_vero and codice_vero[0][1] and codice_vero[0][2].get("contact") == ""
      and not os.path.exists(codice_vero[0][0]), info)
check("E17 se l'invio va in errore non esce un'eccezione", lucio_ui.spedisci(
    motore.pacchetto("prova", "0.23.6", "Classica"), send=lambda *a, **k: 1 / 0)[0] is False)
lucio_ui.InvioDialog.exec = vero_exec
dlg = lucio_ui.InvioDialog(w, motore.pacchetto(sporca, "0.23.6", "Classica", ["Uno"], "Uno", False))
scritte = " ".join(x.text() for x in dlg.findChildren(lucio_ui.QLabel))
check("E18 la finestra dice che cosa parte (versione, interfaccia, proposte), che è anonima, e porta all'informativa",
      "anonima" in scritte and "0.23.6" in scritte and "Classica" in scritte and "Uno" in scritte and "privacy" in scritte
      and dlg.testo.toPlainText() == pulita, scritte[:300])
dlg.deleteLater()
priv = open(os.path.join(ROOT, "docs", "privacy.html"), encoding="utf-8").read()
check("E19 l'informativa sulla privacy ha la parte su Lucio", 'id="lucio"' in priv and "ogni volta" in priv)
support.send = vero_send
chiudi(w)

# ------------------------------------------------------------------ F. in un'altra lingua non c'è
print("F. In un'altra lingua Lucio non c'è")
for lingua in ("es", "fr"):  # 0.23.8: in inglese Lucio c'è; 0.23.9: anche in tedesco
    i18n.set_language(lingua)
    w = avvia()
    voci_menu = [a.text() for mnu in (w.m_help, w.m_settings) for a in mnu.actions()]
    check(f"F1 [{lingua}] niente Lucio: nessun pulsante, nessun comando, nessuna voce nei menu, Ctrl+F1 libero",
          w.lucio is None and "lucio" not in w.acts and not any("Lucio" in t for t in voci_menu)
          and not [x for x in w.findChildren(lucio_ui.QToolButton) if x.property("help_key") == "lucio"])
    chiudi(w)
i18n.set_language("it")

# ------------------------------------------------------------------ G. traduzioni e guida
print("G. Traduzioni e guida")
TESTI = ["Chiedi a Lucio…",  # 0.23.12 (Ale, 5/12): Lucio non è più «in prova»
          "Scrivi una domanda con parole tue: Lucio cerca la risposta e ti mostra il comando",
         "Assistente Lucio", "Acceso", "Senza voli", "Spento", "Chiedi a Lucio", HELP["lucio"][1]]
for lingua in ("en", "es", "fr", "pt", "de"):
    d = json.load(open(os.path.join(ROOT, "freelasercut", "locale", lingua + ".json"), encoding="utf-8"))
    # «Assistente Lucio» in portoghese si scrive come in italiano
    manca = [t[:30] for t in TESTI if not d.get(t) or (d[t] == t and (lingua, t) != ("pt", "Assistente Lucio"))]
    check(f"G1 [{lingua}] voci di menu e scheda della guida tradotte", not manca, manca)
check("G2 la scheda della guida dice che non inventa, che si spegne e che l'invio è una scelta (0.23.12: non più «in prova»)",
      all(x in HELP["lucio"][1] for x in ("senza inventare", "Si spegne", "solo se vuoi"))
      and "in prova" not in HELP["lucio"][1])
log = open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8").read()
check("G3 le novità lo raccontano", "Lucio" in log.split("## 0.23.5")[0])
private = [p for p in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True)
           if os.path.basename(p).startswith(("prova_vere", "prova_cieca"))]
check("G4 le domande vere degli utenti non stanno nel programma", not private, private)

# ------------------------------------------------------------------ H. guasti messi apposta
print("H. Guasti messi apposta")
finta = dict(id="finta", titolo="Finta", risposta="x", refs=["A:comando_che_non_esiste", "H:scheda_che_non_esiste",
                                                             "T:Scritta che nel programma non c'è proprio 12345"],
             domande=["finta"])
w = avvia()
check("H1 una scheda che cita un comando, una guida e una scritta che non esistono: la prova A3 le vede tutte e tre",
      len(rif_rotti([finta])) == 3)
vera = motore.pulisci
motore.pulisci = lambda t: t
check("H2 senza la pulizia l'email resterebbe nel pacchetto: la prova B8 lo vedrebbe",
      "mario.rossi" in motore.pacchetto(sporca, "0.23.6", "Classica")["domanda"])
motore.pulisci = vera
check("H3 rimessa a posto, l'email non c'è più", "mario.rossi" not in motore.pacchetto(sporca, "0.23.6", "Classica")["domanda"])
chiudi(w)
vero_disp = lucio_ui.disponibile
lucio_ui.disponibile = lambda: True
i18n.set_language("fr")
w = avvia()
check("H4 senza il controllo della lingua Lucio comparirebbe in francese: la prova F1 lo vedrebbe", w.lucio is not None)
chiudi(w)
lucio_ui.disponibile = vero_disp
i18n.set_language("it")
w = avvia()
L = w.lucio
vero_modo = lucio_ui.LucioUI.applica_modo
lucio_ui.LucioUI.applica_modo = lambda self: None
L.imposta_modo("off")
check("H5 se «Spento» non venisse applicato il pulsante resterebbe in vista: la prova D18 lo vedrebbe",
      L.bottone is not None and L.bottone.isVisible())
lucio_ui.LucioUI.applica_modo = vero_modo
L.imposta_modo("off")
check("H6 rimesso a posto: spento davvero", not L.bottone.isVisible())
L.imposta_modo("on")
if not banco:
    L.apri()
    L.chiedi("dove sta separa?")
    classe = type(w.ctl)
    vera_prop = classe.job_active
    w.ctl._job_active = True
    classe.job_active = property(lambda self: False)  # il guasto: Lucio non si accorge che il laser lavora
    esito = L.mostra("ungroup")
    spin(0.5)
    check("H7 se Lucio non guardasse il lavoro in corso aprirebbe il menu: la prova D14 lo vedrebbe",
          esito == "menu" and any(x.isVisible() for x in L._menu_aperti))
    for mnu in L._menu_aperti:
        mnu.hide()
    classe.job_active = vera_prop
    spin(0.2)
    check("H8 rimesso a posto: con il laser al lavoro non apre niente", L.mostra("ungroup") == "lavoro")
    w.ctl._job_active = False
chiudi(w)

n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
