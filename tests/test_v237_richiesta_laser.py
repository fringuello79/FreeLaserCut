# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.7 (chiesto da Michele V., Ale 29/11/2026): «Il tuo laser non c'è? Chiedi di aggiungerlo…».

Prove: (A) la logica senza finestre: testo ripulito, «forse c'è già», che cosa si prende dalle risposte della scheda
(mai nomi di rete, indirizzi, password), il pacco che parte e il suo testo, che cosa manca per mandarlo;
(B) l'invio con il ricevitore dei rapporti (finto): dentro lo zip solo richiesta.json e richiesta.txt, codice LASER-…,
errori e mail già scritta; (C) la finestra: Manda spento finché mancano marca e modello, anteprima che segue quello
che si scrive, scheda collegata sì e no, simulatore, email, clic vero su Manda, invio fallito; (D) i punti da cui si
apre: voce in Aiuto, collegamento sotto l'elenco dei modelli nelle quattro finestre in cui si sceglie il laser, scheda
della guida, catalogo di Lucio; (E) testi nuovi tradotti in tutte le lingue; (F) difetti rimessi apposta.
Uso: python tests/test_v237_richiesta_laser.py [classica|banco]
"""
import ast
import json
import os
import sys
import tempfile
import time
import types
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


from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
boxes = []
for _n in ("question", "information", "warning"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: (boxes.append(a[1:3]), QMessageBox.Yes)[1]))
opened = []
QDesktopServices.openUrl = staticmethod(lambda url: (opened.append(url.toString()), True)[1])

import freelasercut  # noqa: E402
from freelasercut import laser_request as lr  # noqa: E402
from freelasercut import machines, support  # noqa: E402
from freelasercut.grbl import SIM_PORT  # noqa: E402
from freelasercut.ui import dialogs_laser_request as dl  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402


def spin(t=0.05):
    e = time.time() + t
    while time.time() < e:
        app.processEvents()
        time.sleep(0.005)


def wait(cond, t=5.0):
    e = time.time() + t
    while time.time() < e and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


# ====================================================================== A. logica
print("--- A. logica")
check("A1 il testo scritto perde spazi doppi, a capo e caratteri di controllo, e si ferma al limite",
      lr.clean("  Sculp\tfun \n  S30\x00 ", 60) == "Sculp fun S30" and len(lr.clean("x" * 500, 60)) == 60
      and lr.clean("riga 1  \n\n\n\n riga 2", 100, lines=True) == "riga 1\n\nriga 2")
check("A2 «forse c'è già»: marca e modello di un laser del catalogo lo trovano",
      lr.known("Sculpfun", "S30 Ultra 22W") == ["Sculpfun S30 Ultra 22W"]
      and set(lr.known("sculpfun", "s30 ultra")) == set(machines.S30U)
      and lr.known("Longer", "B1 40W") == ["Longer B1 40W"], (lr.known("Sculpfun", "S30 Ultra 22W"), lr.known("sculpfun", "s30 ultra")))
check("A2 …un laser che non c'è non trova niente, e nemmeno una parola qualunque come «Pro» o «20W»",
      lr.known("Pinco", "Laser 3000") == [] and lr.known("xTool", "S1") == [] and lr.known("Sculpfun", "Pro 20W") == []
      and lr.known("", "") == [] and lr.known("Sculpfun", "") == [])
SETT = {"0": "10", 130: "600.000", "131": "600", 110: "6000.000", "$32": "1", 73: "1", "74": "CasaMia", "75": "segreta99",
        "76": "LaserDiCasa", 302: "192.168.1.5", "300": "laser-di-mario", "x": "1", 14: "abc"}
INFO = ["[VER:1.1h.20230313:]", "[OPT:V,15,128]", "[MSG:Using machine:SculpFun S30]", "[BOARD:A1 Pro Laser Master]",
        "[MSG:Mode=STA:SSID=CasaMia:Status=Connected:IP=192.168.1.50:MAC=AA-BB-CC-DD-EE-FF]", "[WIFI MAC:AA:BB:CC:DD:EE:FF]",
        "[IP:192.168.1.7]", "[MSG:FW:LONGER|MB:B1]", "ok", "[VER:1.1h:192.168.1.9]", "[HOSTNAME:laser-di-mario]"]
bt = lr.board_text(SETT, INFO)
check("A3 dalle risposte della scheda passano versione, opzioni, scheda e impostazioni numeriche, in ordine",
      bt.split("\n")[:5] == ["[VER:1.1h.20230313:]", "[OPT:V,15,128]", "[MSG:Using machine:SculpFun S30]",
                             "[BOARD:A1 Pro Laser Master]", "[MSG:FW:LONGER|MB:B1]"]
      and bt.split("\n")[5:] == ["$0=10", "$32=1", "$110=6000.000", "$130=600.000", "$131=600"], bt)
check("A3 …mai nomi di rete, password, indirizzi, MAC o nomi del computer, nemmeno fra le impostazioni numerate",
      not any(w in bt for w in ("CasaMia", "segreta99", "LaserDiCasa", "192.168", "AA-BB", "AA:BB", "laser-di-mario",
                                "$73", "$74", "$75", "$76", "$300", "$302", "abc")), bt)
check("A3 …niente scheda, niente testo", lr.board_text({}, []) == "" and lr.board_text(None, None) == "")
p = lr.package("  Sculpfun ", "S30   Ultra 22W", "22 W", (600, 600), "https://www.sculpfun.com/x", "ha la pompa\n\n\n\ndell'aria",
               bt, UI, "it")
check("A4 il pacco ha solo le voci previste, con versione, lingua e interfaccia",
      set(p) == {"tipo", "marca", "modello", "potenza", "area", "link", "note", "scheda", "versione", "lingua", "interfaccia"}
      and p["marca"] == "Sculpfun" and p["modello"] == "S30 Ultra 22W" and p["area"] == [600.0, 600.0]
      and p["versione"] == freelasercut.__version__ and p["lingua"] == "it" and p["interfaccia"] == UI, p)
txt = lr.text(p)
check("A4 …il testo che parte dice marca, modello, potenza, area, pagina, note e, in fondo, quello che dice la scheda",
      txt.startswith("Laser nuovo: Sculpfun S30 Ultra 22W\nMarca: Sculpfun\nModello: S30 Ultra 22W\nPotenza: 22 W\n"
                     "Area di lavoro: 600 × 600 mm\nPagina del produttore: https://www.sculpfun.com/x\n")
      and "ha la pompa\n\ndell'aria" in txt and txt.endswith(bt) and "— Quello che dice la scheda —" in txt, txt)
check("A4 …senza scheda quella parte non c'è; un lato solo dell'area non basta per scriverla",
      "scheda" not in lr.text(lr.package("A", "B")) and "Area" not in lr.text(lr.package("Aa", "Bb", area=(600, 0)))
      and "scheda" not in lr.text(p, board=False).lower().replace("la scheda", "x") + "")
check("A5 che cosa manca: marca, poi modello, poi una pagina che non è un indirizzo; completo = niente",
      lr.problem(lr.package("", "S30")) == "marca" and lr.problem(lr.package("Sculpfun", "")) == "modello"
      and lr.problem(lr.package("Sculpfun", "S30", link="sculpfun punto com")) == "link"
      and lr.problem(lr.package("Sculpfun", "S30", link="http://sculpfun.com/a")) is None and lr.problem(p) is None)
check("A5 …testi lunghissimi tagliati ai limiti, area fuori misura riportata dentro",
      len(lr.package("m" * 999, "x" * 999)["marca"]) == lr.LIMITS["marca"]
      and len(lr.package("mm", "x" * 999, note="n" * 9999)["note"]) == lr.LIMITS["note"]
      and lr.package("mm", "xx", area=(-5, 1e9))["area"] == [0.0, 9999.0] and lr.package("mm", "xx", area=("a", None))["area"] == [0.0, 0.0])

# ====================================================================== B. invio
print("--- B. invio")
sent = []


def fake_send(zip_path, code, user=None, contact="", summary="", **kw):
    with zipfile.ZipFile(zip_path) as z:
        sent.append(dict(code=code, user=dict(user or {}), contact=contact, summary=summary,
                         files={n: z.read(n).decode("utf-8") for n in z.namelist()}, path=zip_path))
    return True, code


ok, code = lr.send(p, "  mario@example.com ", fake_send)
s0 = sent[-1]
check("B1 la richiesta parte con il ricevitore dei rapporti e torna il codice, che comincia con LASER-",
      ok is True and code.startswith("LASER-") and s0["code"] == code and len(code) > 12, (ok, code))
check("B1 …nello zip ci sono solo richiesta.json e richiesta.txt, uguali al pacco e al testo mostrato",
      sorted(s0["files"]) == ["richiesta.json", "richiesta.txt"] and json.loads(s0["files"]["richiesta.json"]) == p
      and s0["files"]["richiesta.txt"] == txt, sorted(s0["files"]))
check("B1 …oggetto con marca e modello, descrizione senza la parte della scheda, riassunto con tutto, email ripulita",
      s0["user"]["oggetto"] == "Laser nuovo: Sculpfun S30 Ultra 22W" and "$130" not in s0["user"]["facevi"]
      and "Marca: Sculpfun" in s0["user"]["facevi"] and s0["summary"] == txt and s0["contact"] == "mario@example.com", s0["user"])
check("B1 …il file temporaneo viene tolto dopo l'invio", not os.path.exists(s0["path"]))
check("B2 se il ricevitore dice di no o va in errore, torna (False, motivo) senza eccezioni",
      lr.send(p, "", lambda *a, **k: (False, "rete assente")) == (False, "rete assente")
      and lr.send(p, "", lambda *a, **k: 1 / 0)[0] is False)
m = lr.mailto(p)
check("B3 la mail già scritta va all'indirizzo del progetto, con oggetto e testo della richiesta",
      m.startswith("mailto:" + support.SUPPORT_EMAIL + "?subject=") and "Sculpfun%20S30%20Ultra%2022W" in m
      and "Marca%3A%20Sculpfun" in m, m[:120])
real = []
keep_send = support.send
support.send = lambda *a, **k: (real.append((a, k)), (True, "X"))[1]
lr.send(p, "")
support.send = keep_send
check("B4 senza un invio finto usa proprio quello dei rapporti", len(real) == 1 and real[0][0][1].startswith("LASER-"))

# ====================================================================== C. finestra
print("--- C. finestra")
w = MainWindow()
w.show()
spin(0.3)
d = dl.LaserRequestDialog(w)
check("C1 finestra aperta: Manda e la mail spenti finché non c'è niente, nessun rimprovero a finestra vuota",
      not d.b_send.isEnabled() and not d.b_mail.isEnabled() and d.status.text() == "" and d.hint.isHidden())
check("C1 …senza laser collegato la spunta della scheda non c'è e una riga spiega come averla",
      d.board == "" and d.with_board.isHidden() and not d.with_board.isChecked() and not d.no_board.isHidden())
d.marca.setText("Sculpfun")
check("C2 con la sola marca: Manda ancora spento e la finestra dice che cosa manca",
      not d.b_send.isEnabled() and "modello" in d.status.text().lower(), d.status.text())
d.modello.setText("S30 Ultra 22W")
check("C2 con marca e modello: Manda acceso, anteprima con quello che parte, interfaccia e versione",
      d.b_send.isEnabled() and d.b_mail.isEnabled() and d.status.text() == ""
      and d.preview.toPlainText().startswith("Laser nuovo: Sculpfun S30 Ultra 22W\nMarca: Sculpfun\nModello: S30 Ultra 22W")
      and ("interfaccia " + UI) in d.preview.toPlainText() and freelasercut.__version__ in d.preview.toPlainText(),
      d.preview.toPlainText())
check("C2 …e avvisa che forse c'è già", not d.hint.isHidden() and "Sculpfun S30 Ultra 22W" in d.hint.text(), d.hint.text())
d.modello.setText("Fantasia 9000")
check("C2 …con un modello che non c'è l'avviso sparisce", d.hint.isHidden())
d.potenza.setText("20 W")
d.area_x.setValue(400)
check("C3 l'anteprima segue quello che si scrive; l'area entra solo con tutti e due i lati",
      "Potenza: 20 W" in d.preview.toPlainText() and "Area di lavoro" not in d.preview.toPlainText())
d.area_y.setValue(380)
d.note.setPlainText("ha i finecorsa")
check("C3 …area e note", "Area di lavoro: 400 × 380 mm" in d.preview.toPlainText() and "Note: ha i finecorsa" in d.preview.toPlainText())
d.link.setText("non è un indirizzo")
check("C3 una pagina che non è un indirizzo spegne Manda e lo dice", not d.b_send.isEnabled() and "https://" in d.status.text())
d.link.setText("https://example.com/fantasia")
d.contact.setText(" mario@example.com ")
check("C3 …con un indirizzo vero si riaccende; l'email scritta si vede fra le cose che partono",
      d.b_send.isEnabled() and "Pagina del produttore: https://example.com/fantasia" in d.preview.toPlainText()
      and d.preview.toPlainText().rstrip().endswith("mario@example.com"), d.preview.toPlainText())
check("C3 …nell'anteprima non ci sono porte, nome del computer o cartelle",
      not any(x in d.preview.toPlainText() for x in ("COM", "/dev/", os.path.expanduser("~"))), d.preview.toPlainText())

# invio vero (con il ricevitore finto): clic sul pulsante
sent.clear()
boxes.clear()
dl.LaserRequestDialog.sender = staticmethod(fake_send)
QTest.mouseClick(d.b_send, Qt.LeftButton)
check("C4 un clic vero su Manda fa partire la richiesta", wait(lambda: len(sent) == 1 and d.result_code is not None), (len(sent), d.result_code))
s1 = sent[-1] if sent else dict(user={}, files={}, contact="", code="")
check("C4 …con quello che l'anteprima mostrava, l'email come contatto e nient'altro",
      s1["user"].get("oggetto") == "Laser nuovo: Sculpfun Fantasia 9000" and s1["contact"] == "mario@example.com"
      and "Area di lavoro: 400 × 380 mm" in s1["files"].get("richiesta.txt", "")
      and json.loads(s1["files"].get("richiesta.json", "{}")).get("scheda") == "", s1["user"])
check("C4 …la finestra ringrazia con il codice e si chiude", d.result_code == s1["code"] and d.result() == 1
      and any(s1["code"] in str(b) for b in boxes), (d.result_code, boxes))

# invio fallito: la finestra resta aperta e propone la mail
d = dl.LaserRequestDialog(w)
d.marca.setText("Pinco")
d.modello.setText("Pallino 5")
dl.LaserRequestDialog.sender = staticmethod(lambda *a, **k: (False, "rete assente"))
d.show()
QTest.mouseClick(d.b_send, Qt.LeftButton)
check("C5 se l'invio non riesce la finestra resta aperta, lo dice e riaccende i pulsanti",
      wait(lambda: "rete assente" in d.status.text()) and d.isVisible() and d.result_code is None and d.b_send.isEnabled()
      and d.b_mail.isEnabled(), d.status.text())
opened.clear()
QTest.mouseClick(d.b_mail, Qt.LeftButton)
spin(0.05)
check("C5 …«Invia per email…» apre la mail già scritta per il progetto", len(opened) == 1
      and opened[0].startswith("mailto:" + support.SUPPORT_EMAIL) and "Pinco" in opened[0], opened)
d.close()

# con una scheda collegata (finta: la porta e i dati di rete non devono uscire)
ctl = types.SimpleNamespace(connected=True, port="COM7", board_settings=dict(SETT), board_info=list(INFO))
fake = types.SimpleNamespace(ctl=ctl, ui_mode=UI)
d = dl.LaserRequestDialog(fake, w)
check("C6 con il laser collegato la spunta della scheda c'è ed è accesa, e l'area parte da quella della scheda",
      not d.with_board.isHidden() and d.with_board.isChecked() and d.no_board.isHidden() and d.board == bt
      and (d.area_x.value(), d.area_y.value()) == (600.0, 600.0), (d.board[:40], d.area_x.value()))
d.marca.setText("Pinco")
d.modello.setText("Pallino 5")
check("C6 …l'anteprima mostra anche quello che dice la scheda, senza porta, rete, indirizzi o password",
      "$130=600.000" in d.preview.toPlainText() and "[VER:1.1h.20230313:]" in d.preview.toPlainText()
      and not any(x in d.preview.toPlainText() for x in ("COM7", "CasaMia", "segreta99", "192.168", "AA-BB", "laser-di-mario")),
      d.preview.toPlainText())
sent.clear()
dl.LaserRequestDialog.sender = staticmethod(fake_send)
d.send()
wait(lambda: len(sent) == 1)
alltext = json.dumps(sent[-1], ensure_ascii=False) if sent else "COM7"
check("C6 …e in quello che parte davvero non c'è nessuna di quelle cose",
      "$130=600.000" in alltext and not any(x in alltext for x in ("COM7", "CasaMia", "segreta99", "192.168", "AA-BB",
                                                                    "laser-di-mario")), alltext[:200])
d = dl.LaserRequestDialog(fake, w)
d.marca.setText("Pinco")
d.modello.setText("Pallino 5")
d.with_board.setChecked(False)
sent.clear()
d.send()
wait(lambda: len(sent) == 1)
check("C7 tolta la spunta, della scheda non parte niente", sent and "$130" not in json.dumps(sent[-1])
      and "scheda —" not in d.preview.toPlainText() and json.loads(sent[-1]["files"]["richiesta.json"])["scheda"] == "",
      d.preview.toPlainText())
ctl.port = SIM_PORT
d = dl.LaserRequestDialog(fake, w)
check("C8 con il simulatore niente dati della scheda: non è un laser da aggiungere", d.board == "" and d.with_board.isHidden())
ctl.port, ctl.connected = "COM7", False
d = dl.LaserRequestDialog(fake, w)
check("C8 …e nemmeno con il laser scollegato", d.board == "" and d.with_board.isHidden())
d.close()

# ====================================================================== D. da dove si apre
print("--- D. da dove si apre")
act = w.acts.get("request_laser")
help_keys = [k for k, a in w.acts.items() if a in w.m_help.actions()]
check("D1 Aiuto → «Chiedi di aggiungere il tuo laser…», subito dopo i rapporti per l'assistenza",
      act is not None and act.text().replace("&", "") == "Chiedi di aggiungere il tuo laser…" and act in w.m_help.actions()
      and w.m_help.actions().index(act) == w.m_help.actions().index(w.acts["report"]) + 1 and bool(act.statusTip()),
      help_keys)
check("D1 …la prima voce del menu Aiuto è rimasta quella di prima", w.m_help.actions()[0] is not act)
calls = []
keep_open = dl.open_request
dl.open_request = lambda win=None, parent=None: calls.append((win, parent))
act.trigger()
dl.open_request = keep_open
calls2 = []
dl.open_request = lambda win=None, parent=None: calls2.append((win, parent))
from freelasercut.ui import dialogs_machine, dialogs_setup, laser_picker  # noqa: E402
from freelasercut.ui.banco import ChoiceDialog  # noqa: E402

wiz = dialogs_setup.SetupWizard(w)
mw = dialogs_machine.MachineWizard(w)
add = laser_picker.AddLaserDialog(w)
first = ChoiceDialog()
links = [("configurazione guidata", wiz), ("Riconosci la macchina", mw), ("Aggiungi un laser", add), ("primo avvio", first)]
check("D2 il collegamento «Il tuo laser non c'è?» sta nelle quattro finestre in cui si sceglie il laser",
      all(getattr(x, "request_link", None) is not None for _n, x in links), [n for n, x in links if not hasattr(x, "request_link")])
for name, x in links:
    b = x.request_link
    n0 = len(calls2)
    b.click()
    check(f"D2 …{name}: discreto (piatto, sottolineato), con la sua scheda della guida, e un clic apre la richiesta",
          b.isFlat() and b.font().underline() and b.property("help_key") == "request_laser" and "laser" in b.text().lower()
          and len(calls2) == n0 + 1 and calls2[-1][1] is x, (b.text(), len(calls2)))
check("D2 …dalle finestre del programma passa la finestra principale (per i dati della scheda), dal primo avvio niente",
      [c[0] for c in calls2] == [w, w, w, None], [type(c[0]).__name__ for c in calls2])
dl.open_request = keep_open
for x in (wiz, mw, add, first):
    x.close()
check("D3 la voce del menu apre la richiesta sopra la finestra principale", calls == [(w, w)], calls)
from freelasercut.ui.help_texts import HELP  # noqa: E402

h = HELP.get("request_laser")
check("D4 scheda della guida: titolo, che cosa parte e che cosa no, e come usare intanto il laser",
      isinstance(h, tuple) and len(h[1]) > 200 and bool(h[0]), h)
from freelasercut import i18n  # noqa: E402
from freelasercut.lucio import schede_it  # noqa: E402
from freelasercut.ui import lucio_ui  # noqa: E402

voce = next((v for v in lucio_ui.catalogo(w) if v["chiave"] == "request_laser"), None)
check("D5 Lucio conosce il comando, con il posto dove sta e le domande di chi comincia",
      voce is not None and bool(voce["testo"]) and "request_laser" in json.dumps(
          {k: v for k, v in vars(schede_it).items() if isinstance(v, dict)}, default=str, ensure_ascii=False), voce)

# ====================================================================== E. traduzioni
print("--- E. traduzioni")
keys = set()
for rel in ("freelasercut/ui/dialogs_laser_request.py",):
    tree = ast.parse(open(os.path.join(ROOT, rel), encoding="utf-8").read())
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args and isinstance(n.args[0], ast.Constant):
            keys.add(n.args[0].value)
keys |= {act.text(), act.statusTip()} if i18n.language() == "it" else set()
keys |= {"Chiedi di aggiungere il tuo laser", "Chiedi di aggiungere il tuo laser…"}
check("E0 testi della finestra trovati nel sorgente", len(keys) >= 30, len(keys))
import re  # noqa: E402

ph = re.compile(r"\{\d[^}]*\}")
for lang in ("en", "es", "fr", "pt", "de"):
    with open(os.path.join(ROOT, "freelasercut", "locale", f"{lang}.json"), encoding="utf-8") as fh:
        loc = json.load(fh)
    miss = [k for k in keys if not loc.get(k)]
    bad = [k for k in keys if loc.get(k) and sorted(ph.findall(k)) != sorted(ph.findall(loc[k]))]
    check(f"E1 {lang}: tutti i testi tradotti, con gli stessi segnaposto", not miss and not bad, (miss[:3], bad[:3]))
    hk = next((k for k in loc if k.startswith("Il tuo laser non è nell'elenco dei modelli? Scrivi marca e modello e, se li sai")), "")
    check(f"E1 {lang}: scheda della guida tradotta", bool(hk) and loc[hk] != hk and len(loc[hk]) > 200)
    same = [k for k in keys if loc.get(k) == k and len(k) > 12 and "https://" not in k]
    check(f"E1 {lang}: nessun testo lungo rimasto in italiano", not same, same[:3])

# ====================================================================== F. difetti rimessi apposta
print("--- F. difetti rimessi apposta")
keep_net, keep_num = lr._NET_SETTINGS, lr._NUMBER
lr._NET_SETTINGS, lr._NUMBER = set(), re.compile(r".*")
leak = lr.board_text(SETT, INFO)
lr._NET_SETTINGS, lr._NUMBER = keep_net, keep_num
check("F1 difetto: senza il filtro sulle impostazioni escono nome di rete e password (la prova A3 lo vede)",
      "CasaMia" in leak and "segreta99" in leak and "192.168.1.5" in leak, leak[-200:])
keep_no = lr._INFO_NO
lr._INFO_NO = re.compile(r"$^")
leak = lr.board_text({}, INFO)
lr._INFO_NO = keep_no
check("F2 difetto: senza il filtro sulle righe di $I esce un indirizzo scritto dentro una riga di versione",
      "192.168.1.9" in leak, leak)
keep_ok = lr._INFO_OK
lr._INFO_OK = re.compile(r"^\[")
leak = lr.board_text({}, INFO)
lr._INFO_OK = keep_ok
check("F3 difetto: lasciando passare tutte le righe di $I, senza l'altro filtro resta comunque fuori la rete",
      "CasaMia" not in leak and "AA:BB" not in leak and "192.168" not in leak, leak)
keep_problem = lr.problem
lr.problem = lambda p: None
d = dl.LaserRequestDialog(w)
on = d.b_send.isEnabled()
lr.problem = keep_problem
check("F4 difetto: senza il controllo di marca e modello Manda sarebbe acceso a finestra vuota (la prova C1 lo vede)", on)
d = dl.LaserRequestDialog(w)
check("F5 rimesso tutto a posto: finestra vuota, Manda spento; filtro di nuovo attivo",
      not d.b_send.isEnabled() and lr.board_text(SETT, INFO) == bt)
d.close()
dl.LaserRequestDialog.sender = None

w.editor.dirty = False
w.close()
n_ok = sum(results)
print(f"\n{n_ok}/{len(results)} superati")
sys.exit(0 if n_ok == len(results) else 1)
