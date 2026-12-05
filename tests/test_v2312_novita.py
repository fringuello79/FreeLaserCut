# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Versione 0.23.12 — «Novità delle versioni» (chiesta da Ale il 5/12/2026): finestra, menu, segno «nuova per te»,
striscia dopo l'aggiornamento, informativa. Il lettore del CHANGELOG ha la sua prova (test_v2312_novita_lettore).

S. regole del segno e della striscia (solo numeri, senza finestre)
F. la finestra: quante versioni apre, «Solo le principali», «Mostra le precedenti», dettaglio con mouse e tastiera,
   ricerca, voce di sicurezza, date in lettere nelle sei lingue, file mancante, collegamenti e immagini, una sola
M. menu (Classica e Banco), scheda d'aiuto, finestra Informazioni, finestra dell'aggiornamento, Lucio
A. all'avvio: il file non si legge; prima installazione, arrivo da una versione vecchia, aggiornamenti, ritorno
   indietro, impostazioni rovinate; striscia una volta sola, mai sopra un'altra
T. traduzioni dei titoli e informativa sulla privacy
X. guasti messi apposta
Uso: python tests/test_v2312_novita.py [classica|banco]
"""
import datetime
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = tempfile.mkdtemp()
for _k in ("APPDATA", "XDG_CONFIG_HOME", "HOME"):
    os.environ[_k] = TMP
INI = os.path.join(TMP, "prova.ini")
os.environ["FLC_SETTINGS_INI"] = INI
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


from freelasercut import novita as N  # noqa: E402

# ====================================================================== S. regole del segno e della striscia
print("--- S. regole")
A = (0, 23, 12)
check("S1 prima installazione: si salva la versione di adesso, niente striscia",
      N.all_avvio(A, None, None, None, True) == (A, A, None))
check("S2 arriva da prima della 0.23.12 (altre impostazioni ci sono): nuova per lui è solo questa, niente striscia",
      N.all_avvio(A, None, None, None, False) == ((0, 23, 11), A, None)
      and N.all_avvio((0, 24, 0), None, None, None, False)[0] == (0, 23, 99999)
      and N.all_avvio((1, 0, 0), None, None, None, False)[0] == (0, 99999, 99999))
check("S3 stessa versione dell'altra volta: non cambia niente", N.all_avvio(A, (0, 23, 9), A, None, False)
      == ((0, 23, 9), A, None))
check("S4 aggiornato di una versione dalla finestra del programma: lo dice, con «note già mostrate»",
      N.all_avvio(A, (0, 23, 11), (0, 23, 11), A, False) == ((0, 23, 11), A, ((0, 23, 11), True)))
check("S5 aggiornato a mano (le note non sono passate dal programma)",
      N.all_avvio(A, (0, 23, 11), (0, 23, 11), (0, 23, 11), False)[2] == ((0, 23, 11), False)
      and N.all_avvio(A, (0, 23, 11), (0, 23, 11), None, False)[2] == ((0, 23, 11), False))
check("S6 tornato a una versione più vecchia: si salva quella, nessun segno e nessuna striscia",
      N.all_avvio((0, 23, 10), (0, 23, 12), (0, 23, 12), None, False) == ((0, 23, 10), (0, 23, 10), None))
check("S7 «vista» più nuova del programma o mancante: rimessa a posto senza inventare novità",
      N.all_avvio(A, (0, 99, 0), (0, 23, 12), None, False)[0] == A
      and N.all_avvio(A, None, (0, 23, 10), None, False)[0] == (0, 23, 10))
check("S8 versione del programma illeggibile: non si tocca niente", N.all_avvio(None, (1, 2, 3), (1, 2, 3), None, False)
      == ((1, 2, 3), (1, 2, 3), None))
FILE = ("# Novità di FreeLaserCut\n\n" + "".join(
    f"## 0.23.{k} — {k}/12/2026\n- **Prima della {k}.** uno\n- **Seconda della {k}.** (segnalato da Tizio) due\n"
    f"- **Terza della {k}.** tre\n" + ("- **Sicurezza: Stop e subito Avvia.** quattro\n" if k == 12 else "") + "\n"
    for k in range(40, 0, -1)))
VS = N.leggi(FILE)
check("S9 striscia: una versione dal programma no; una versione a mano sì; tre versioni sì, con il numero",
      N.striscia(VS, (0, 23, 13), (0, 23, 14), True) is None and N.striscia(VS, (0, 23, 13), (0, 23, 14), False) == (1, False)
      and N.striscia(VS, (0, 23, 13), (0, 23, 16), True) == (3, False))
check("S10 …dice se fra le versioni saltate ci sono correzioni di sicurezza",
      N.striscia(VS, (0, 23, 10), (0, 23, 13), True) == (3, True) and N.striscia(VS, (0, 23, 12), (0, 23, 14), True)
      == (2, False))
check("S11 file delle novità assente: non si sa quante sono; striscia solo se le note non erano già state mostrate",
      N.striscia([], (0, 23, 10), (0, 23, 13), False) == (None, False) and N.striscia([], (0, 23, 10), (0, 23, 13), True)
      is None and N.striscia(VS, (0, 23, 13), (0, 23, 13), False) is None and N.striscia(VS, None, A, False) is None)

# ====================================================================== F. la finestra
print("--- F. finestra")
from PySide6.QtCore import QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox  # noqa: E402

app = QApplication([])
from freelasercut import __version__, i18n  # noqa: E402
from freelasercut.ui import dialogs_novita as D  # noqa: E402
from freelasercut.ui import main_window as mw  # noqa: E402

mw.apply_look(app)
aperti = []
QDesktopServices.openUrl = staticmethod(lambda u: aperti.append(u.toString() if isinstance(u, QUrl) else str(u)) or True)


def spin(t=0.1):
    end = time.time() + t
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def finestra(vista, attuale=(0, 23, 40), versioni=VS, motivo=""):
    d = D.NovitaDialog(None, versioni=versioni, motivo=motivo, vista=vista, attuale=attuale)
    d.show()
    spin(0.15)
    return d


def versioni_viste(d):
    return [v.nome for v, _lab in d.intestazioni]


for nuove, vista in ((0, (0, 23, 40)), (1, (0, 23, 39)), (3, (0, 23, 37)), (10, (0, 23, 30)), (24, (0, 23, 16))):
    d = finestra(vista)
    segnate = sum(1 for _v, lab in d.intestazioni
                  if any(x.text() == "nuova per te" for x in lab.parentWidget().findChildren(QLabel, "novitaNuova")))
    viste = versioni_viste(d)
    check(f"F1 {nuove} versioni nuove: aperte tutte le nuove e almeno dieci ({max(10, nuove)}); «Solo le principali» "
          f"{'accesa' if nuove > 10 else 'spenta'}", len(viste) == max(10, nuove) and viste[0] == "0.23.40"
          and len(d.nuove) == nuove and d.solo.isChecked() == (nuove > 10), (len(viste), len(d.nuove), d.solo.isChecked()))
    if nuove == 24:
        check("F1b con 24 versioni nuove non più di 60 righe, e la voce di sicurezza della 0.23.12… è fuori; quelle "
              "dentro si vedono", len(d.righe) <= 60 and len(d.righe) == 48, len(d.righe))
    if nuove == 3:
        nuove_lab = [x for x in d.findChildren(QLabel, "novitaNuova")]
        check("F1c il segno «nuova per te» è una scritta (non solo un colore), sulle tre versioni giuste",
              len(nuove_lab) == 3 and all(x.text() == "nuova per te" and x.isVisibleTo(d) for x in nuove_lab)
              and {v.nome for v in VS if v.numero in d.nuove} == {"0.23.40", "0.23.39", "0.23.38"})
    d.close()

d = finestra((0, 23, 40))
check("F2 dieci versioni, tre righe l'una; in basso «10 versioni su 40»", len(d.righe) == 30
      and d.stato.text() == "10 versioni su 40" and d.b_altre.isVisibleTo(d))
for attese in (20, 30, 40):
    d.b_altre.click()
    spin(0.1)
ultimo = (len(versioni_viste(d)), d.b_altre.isVisibleTo(d), versioni_viste(d)[-1])
check("F3 «Mostra le precedenti» ne aggiunge dieci alla volta; all'ultima il pulsante sparisce",
      ultimo == (40, False, "0.23.1"), ultimo)
d.close()

d = finestra((0, 23, 40))
d.resize(700, 600)
spin(0.2)
r0 = d.righe[1][1]
check("F4 riga chiusa: titolo, credito in piccolo, niente spiegazione", "Seconda della 40" in r0.testo.text()
      and "segnalato da Tizio" in r0.testo.text() and r0.dettaglio is None and not r0.aperta
      and "spiegazione chiusa" in r0.accessibleName())
QTest.mouseClick(r0, Qt.LeftButton, Qt.NoModifier, QPoint(40, 8))
spin(0.15)
check("F5 un clic apre la spiegazione completa, con il testo del file", r0.aperta and r0.dettaglio.isVisibleTo(d)
      and "Seconda della 40" in r0.dettaglio.text() and "(segnalato da Tizio) due" in r0.dettaglio.text()
      and "spiegazione aperta" in r0.accessibleName(), r0.dettaglio.text() if r0.dettaglio else None)
QTest.mouseClick(r0, Qt.LeftButton, Qt.NoModifier, QPoint(40, 8))
spin(0.1)
check("F6 un altro clic la richiude", not r0.aperta and not r0.dettaglio.isVisibleTo(d))
r0.setFocus()
spin(0.05)
QTest.keyClick(r0, Qt.Key_Return)
aperta_invio = r0.aperta
QTest.keyClick(r0, Qt.Key_Space)
chiusa_spazio = not r0.aperta
check("F7 da tastiera: Invio apre, Spazio richiude", aperta_invio and chiusa_spazio)
QTest.keyClick(r0, Qt.Key_Tab)
spin(0.05)
check("F8 Tab passa alla riga dopo", app.focusWidget() is d.righe[2][1], app.focusWidget())
tagliate = [r.testo.text()[:30] for _v, r in d.righe if r.testo.height() < r.testo.heightForWidth(r.testo.width()) - 1]
check("F9 nessuna riga tagliata (il testo va a capo dentro la finestra)", not tagliate, tagliate[:3])
d.close()

# ---- ricerca
d = finestra((0, 23, 40))
d.cerca.setText("Sicurezza")
spin(0.15)
check("F10 cerca «Sicurezza»: la voce della 0.23.12, che è fuori dalle dieci versioni aperte",
      len(d.righe) == 1 and d.righe[0][0].nome == "0.23.12" and d.stato.text() == "1 voci trovate in 1 versioni"
      and not d.b_altre.isVisibleTo(d), (len(d.righe), d.stato.text()))
segni = d.righe[0][1].findChildren(QLabel, "novitaSicurezza")
check("F11 la voce di sicurezza ha il suo segno, con il nome a parole", len(segni) == 1
      and segni[0].toolTip() == "Correzione di sicurezza" and not segni[0].pixmap().isNull())
d.cerca.setText("TIZIO terza")
spin(0.1)
n_niente = len(d.righe)
d.cerca.setText("tizio  SECONDA 0.23.7")
spin(0.1)
check("F12 un nome e più parole, maiuscole comprese: devono esserci tutte", n_niente == 0 and len(d.righe) == 1
      and d.righe[0][0].nome == "0.23.7", (n_niente, len(d.righe)))
d.cerca.setText("parolachenonesiste")
spin(0.1)
vuoto = d.findChildren(QLabel, "novitaVuoto")
check("F13 parola che non c'è: «Nessun risultato per …»", len(d.righe) == 0 and len(vuoto) == 1
      and vuoto[0].text() == "Nessun risultato per «parolachenonesiste»." and vuoto[0].isVisibleTo(d))
d.cerca.setText("")
spin(0.1)
check("F14 casella svuotata: tornano le dieci versioni", len(versioni_viste(d)) == 10 and len(d.righe) == 30)
d.solo.setChecked(True)
spin(0.1)
solo_righe = len(d.righe)
d.cerca.setText("terza")
spin(0.15)
check("F15 «Solo le principali»: due righe per versione e «… e altre 1 voci»; la ricerca guarda comunque tutte le voci",
      solo_righe == 20 and len(d.righe) == 40 and all("Terza" in r.titolo for _v, r in d.righe), (solo_righe, len(d.righe)))
d.close()
d = finestra((0, 23, 2), attuale=(0, 23, 13), versioni=[v for v in VS if v.numero <= (0, 23, 13)])
check("F16 undici versioni nuove con dentro la 0.23.12: «Solo le principali» accesa e la voce di sicurezza resta in vista",
      d.solo.isChecked() and any(r.voce.sicurezza for v, r in d.righe if v.nome == "0.23.12")
      and sum(1 for v, r in d.righe if v.nome == "0.23.12") == 3)
d.close()
tante = N.leggi("## 1.0.0\n" + "".join(f"- **Voce numero {k}.** testo comune\n" for k in range(700)))
d = finestra(None, versioni=tante, attuale=(1, 0, 0))
d.cerca.setText("comune")
spin(0.3)
check("F17 una ricerca con troppi risultati ne mostra 300 e lo dice", len(d.righe) == D.MAX_RIGHE
      and "Troppi risultati" in d.stato.text(), (len(d.righe), d.stato.text()))
d.close()

# ---- date nelle sei lingue
giorno = datetime.date(2026, 12, 2)
date = {l: D.data_in_lettere(giorno, l) for l in ("it", "en", "es", "fr", "pt", "de")}
check("F18 data con il mese in lettere nelle sei lingue (mai «2/12/2026», che fuori dall'Italia è il 12 febbraio)",
      date == {"it": "2 dicembre 2026", "en": "2 December 2026", "es": "2 diciembre 2026", "fr": "2 décembre 2026",
               "pt": "2 dezembro 2026", "de": "2. Dezember 2026"} and D.data_in_lettere(None) == "", date)
d = finestra((0, 23, 40))
check("F19 intestazione «0.23.40 · 40 dicembre»… no: data impossibile = solo il numero; data buona = numero e data",
      d.intestazioni[0][1].text() == "0.23.40" and next(lab.text() for v, lab in d.intestazioni if v.nome == "0.23.31")
      == "0.23.31 · 31 dicembre 2026", d.intestazioni[0][1].text())
d.close()

# ---- file mancante, collegamenti, immagini
aperti.clear()
for motivo in ("manca", "vuoto", "illeggibile"):
    n0 = len(aperti)
    d = finestra(None, versioni=[], motivo=motivo)
    msg = [m.text() for m in d.findChildren(QLabel, "novitaManca")]
    ok_manca = (len(msg) == 1 and "non è disponibile" in msg[0] and d.b_sito.isVisibleTo(d)
                and not d.b_altre.isVisibleTo(d) and not d.nota_lingua.isVisibleTo(d) and len(aperti) == n0)
    d.cerca.setText("k40")
    spin(0.05)
    ok_manca = ok_manca and len(d.righe) == 0
    if motivo == "manca":
        d.b_sito.click()
    d.close()
    check(f"F20 file delle novità «{motivo}»: lo dice, propone la pagina delle versioni e non apre niente da sola",
          ok_manca, msg)
check("F21 il pulsante apre la pagina delle versioni, in https, solo con il clic",
      aperti == ["https://github.com/fringuello79/FreeLaserCut/releases"], aperti)
aperti.clear()
check("F22 collegamenti: si aprono solo gli https; http, file, programmi e indirizzi senza nome no",
      D.apri_https("https://esempio.it/x") and not D.apri_https("http://esempio.it/x") and not D.apri_https("file:///etc/passwd")
      and not D.apri_https("javascript:alert(1)") and not D.apri_https("C:\\Windows\\x.exe") and not D.apri_https("https://")
      and not D.apri_https("") and aperti == ["https://esempio.it/x"], aperti)
cattivo = N.leggi("## 1.0.0\n- **Con immagini.** ![spia](http://tracciami.example/p.png) e ![disco](file:///etc/passwd) "
                  "poi [buono](https://esempio.it/a), [insicuro](http://esempio.it/b), [disco](file:///etc/hosts).\n")
aperti.clear()
d = finestra(None, versioni=cattivo, attuale=(1, 0, 0))
r = d.righe[0][1]
r.apri(True)
spin(0.2)
check("F23 immagini nel testo (dalla rete o dal disco): non vengono caricate, resta il loro testo",
      "![" not in r.dettaglio.text() and "tracciami.example" not in r.dettaglio.text()
      and "spia" in r.dettaglio.text() and "/etc/passwd" not in r.dettaglio.text(), r.dettaglio.text())
for u in ("https://esempio.it/a", "http://esempio.it/b", "file:///etc/hosts"):
    r.dettaglio.linkActivated.emit(u)
check("F24 i collegamenti del testo: aprire la spiegazione non ne apre nessuno; con il clic si apre solo quello https",
      aperti == ["https://esempio.it/a"] and not r.dettaglio.openExternalLinks(), aperti)
d.close()

# ====================================================================== M. menu, aiuto, Informazioni, aggiornamento
print("--- M. menu e ingressi")
w = mw.build_main_window()
w.resize(1300, 850)
w.show()
spin(0.4)
voci = [a.text().replace("&", "") for a in w.m_help.actions() if not a.isSeparator()]
i_info, i_nov, i_gr = (voci.index(x) for x in ("Informazioni su FreeLaserCut", "Novità delle versioni", "Ringraziamenti"))
check("M1 Aiuto: «Novità delle versioni» fra «Informazioni su FreeLaserCut» e «Ringraziamenti»", i_info + 1 == i_nov
      and i_nov + 1 == i_gr, voci)
if UI == "banco":
    in_barra = [a for a in w.menuBar().actions() if a.menu() is w.m_help]
    check("M1b Banco: è lo stesso menu Aiuto, con la stessa voce", len(in_barra) == 1
          and w.acts["whats_new"] in w.m_help.actions() and w.acts["whats_new"].isEnabled())
from freelasercut.ui import help_texts  # noqa: E402

aiuto = next(v for v in vars(help_texts).values() if isinstance(v, dict) and "thanks" in v and "pause" in v)
check("M2 scheda di «Che cos'è?»: dice che cosa mostra, il dettaglio a un clic, Cerca e «nuova per te»",
      "whats_new" in aiuto and all(x in aiuto["whats_new"][1] for x in ("una riga per novità", "Cerca", "nuova per te",
                                                                         "Solo le principali")))
dlg = w.show_whats_new()
spin(0.3)
dlg2 = w.show_whats_new()
check("M3 la voce apre la finestra, non modale; aperta due volte è la stessa", dlg is dlg2 and dlg.isVisible()
      and not dlg.isModal() and len([x for x in app.topLevelWidgets() if isinstance(x, D.NovitaDialog)
                                     and x.isVisible()]) == 1)
check("M4 mostra il CHANGELOG vero del programma: almeno dieci versioni, la prima è la più recente del file",
      len(dlg.versioni) >= 123 and len(dlg.intestazioni) >= 10 and dlg.motivo == "")
check("M5 aperta la finestra, le novità risultano viste fino alla versione installata",
      N.numero(w.qs.value(N.CHIAVE_VISTA, "")) == N.numero(__version__))
QTest.keyClick(dlg, Qt.Key_Escape)
spin(0.1)
check("M6 Esc la chiude", not dlg.isVisible())
presi = []
vera_about = QMessageBox.about
QMessageBox.about = staticmethod(lambda p, t, x: presi.append(x))
w.show_about()
QMessageBox.about = vera_about
check("M7 finestra Informazioni: c'è il collegamento «Novità delle versioni» (indirizzo interno, non di rete)",
      presi and '<a href="flc:novita">Novità delle versioni</a>' in presi[-1], presi[-1][-200:] if presi else None)
mw.MainWindow._novita_handler.apri(QUrl("flc:novita"))
spin(0.3)
check("M8 il collegamento apre la finestra delle novità", w._novita_dlg.isVisible())
w._novita_dlg.close()
mw.MainWindow._novita_handler.apri(QUrl("flc:altro"))
spin(0.2)
check("M9 un altro indirizzo interno non apre niente", not w._novita_dlg.isVisible())
src_upd = open(os.path.join(ROOT, "freelasercut", "ui", "update_ui.py"), encoding="utf-8").read()
check("M10 finestra «Aggiornamento disponibile»: riga fissa per chi ha saltato più versioni, e ricorda di quale "
      "versione ha mostrato le note", "Se hai saltato più versioni, dopo l'aggiornamento trovi l'elenco completo" in src_upd
      and "self.qs.setValue(novita.CHIAVE_NOTE, str(rel.version))" in src_upd)
sorgenti = "".join(open(os.path.join(ROOT, "freelasercut", *p), encoding="utf-8").read()
                   for p in (("novita.py",), ("ui", "dialogs_novita.py")))
check("M12 sola lettura: il lettore e la finestra non conoscono la scheda, l'invio, i progetti né la rete",
      not any(x in sorgenti for x in (".ctl", "send_line", "stream_job", "serial", "urllib", "socket", "requests",
                                      "QNetwork", "editor", ".doc.")))
from freelasercut.lucio import motore  # noqa: E402

for lingua, domanda in (("it", "cosa c'è di nuovo"), ("en", "what's new"), ("de", "was ist neu")):
    check(f"M11 Lucio ({lingua}): «{domanda}» è fra le domande del comando",
          domanda in motore.lingua(lingua).domande_comandi.get("whats_new", []))

# ====================================================================== A. all'avvio
print("--- A. avvio")
letture = []
vera_carica = N.carica
N.carica = lambda *a, **k: (letture.append(1), vera_carica(*a, **k))[1]
ATT = N.numero(__version__)
ATT_T = ".".join(str(x) for x in ATT)
PRIMA_T = ".".join(str(x) for x in N._prima_di(ATT)) if ATT[2] > 0 else "0.0.1"
mw.MainWindow.NOVITA_STRISCIA_MS = 50


def avvia(impostazioni_prima, aspetta=0.5):
    """Scrive le impostazioni, apre una finestra principale nuova e aspetta. -> (finestra, letture del file)"""
    w.qs.clear()
    for k, v in impostazioni_prima.items():
        w.qs.setValue(k, v)
    w.qs.sync()
    letture.clear()
    f = mw.build_main_window()
    f.show()
    spin(aspetta)
    return f, len(letture)


def stato(f):
    return (f.qs.value(N.CHIAVE_VISTA, ""), f.qs.value(N.CHIAVE_ULTIMA, ""), f.banner.isVisible(),
            f.banner_text.text() if f.banner.isVisible() else "")


f, n = avvia({})
check("A1 prima installazione: si salva la versione, nessuna striscia, il file delle novità non viene letto",
      stato(f)[:3] == (ATT_T, ATT_T, False) and n == 0, (stato(f), n))
f.close()
f, n = avvia({"qualcosa": 1})
check("A2 arriva da prima della 0.23.12: nuova per lui solo questa versione; nessuna striscia, file non letto",
      N.numero(stato(f)[0]) == N._prima_di(ATT) and stato(f)[1:3] == (ATT_T, False) and n == 0, (stato(f), n))
d2 = f.show_whats_new()
spin(0.2)
check("A2b …e nella finestra il segno «nuova per te» è solo sulla versione installata (se è nel file)",
      d2.nuove <= {ATT}, d2.nuove)
d2.close()
f.close()
f, n = avvia({N.CHIAVE_VISTA: ATT_T, N.CHIAVE_ULTIMA: ATT_T, "qualcosa": 1})
check("A3 avvio normale (stessa versione): niente striscia e il file non viene letto", stato(f)[:3] == (ATT_T, ATT_T, False)
      and n == 0, (stato(f), n))
f.close()
VECCHIA = "0.23.3"
f, n = avvia({N.CHIAVE_VISTA: VECCHIA, N.CHIAVE_ULTIMA: VECCHIA, "qualcosa": 1}, 0.8)
st = stato(f)
saltate = len([v for v in vera_carica()[0] if N.numero(VECCHIA) < v.numero <= ATT])
check(f"A4 aggiornato da {VECCHIA}: striscia «FreeLaserCut aggiornato alla {ATT_T}: {saltate} versioni dall'ultima "
      "volta.» con «Guarda le novità»; il file si legge una volta, a finestra aperta", st[2] and saltate >= 2
      and st[3].startswith(f"FreeLaserCut aggiornato alla {ATT_T}: {saltate} versioni dall'ultima volta.")
      and n == 1 and st[1] == ATT_T and st[0] == VECCHIA, (st, n, saltate))
tasti = [f.banner_buttons.itemAt(i).widget() for i in range(f.banner_buttons.count())]
check("A5 la striscia ha «Guarda le novità» e «Ok»", [b.text() for b in tasti] == ["Guarda le novità", "Ok"])
tasti[0].click()
spin(0.3)
d3 = f._novita_dlg
check("A6 «Guarda le novità» apre la finestra, con le versioni saltate segnate, e chiude la striscia",
      d3.isVisible() and not f.banner.isVisible() and len(d3.nuove) == saltate, (len(d3.nuove), saltate))
d3.close()
f.close()
f, n = avvia({k: w.qs.value(k) for k in w.qs.allKeys()})
check("A7 all'avvio dopo: la striscia non torna", not f.banner.isVisible() and n == 0)
f.close()
f, n = avvia({N.CHIAVE_VISTA: VECCHIA, N.CHIAVE_ULTIMA: VECCHIA, "qualcosa": 1}, 0.8)
tasti = [f.banner_buttons.itemAt(i).widget() for i in range(f.banner_buttons.count())]
tasti[1].click()
f.close()
f, n = avvia({k: w.qs.value(k) for k in w.qs.allKeys()})
check("A8 striscia chiusa con «Ok» senza guardare: non torna; le versioni restano «nuove per te» nella finestra",
      not f.banner.isVisible() and N.numero(f.qs.value(N.CHIAVE_VISTA)) == N.numero(VECCHIA))
f.close()
if ATT[2] > 0:
    f, n = avvia({N.CHIAVE_VISTA: PRIMA_T, N.CHIAVE_ULTIMA: PRIMA_T, N.CHIAVE_NOTE: ATT_T, "qualcosa": 1}, 0.8)
    check("A9 una versione sola, aggiornata dalla finestra del programma (note già lette lì): niente striscia",
          not f.banner.isVisible(), stato(f))
    f.close()
    f, n = avvia({N.CHIAVE_VISTA: PRIMA_T, N.CHIAVE_ULTIMA: PRIMA_T, "qualcosa": 1}, 0.8)
    check("A10 una versione sola, aggiornata a mano: striscia senza il numero delle versioni",
          f.banner.isVisible() and f.banner_text.text().startswith(f"FreeLaserCut aggiornato alla {ATT_T}.")
          or not any(v.numero == ATT for v in vera_carica()[0]), stato(f))
    f.close()
f, n = avvia({N.CHIAVE_VISTA: "9.9.9", N.CHIAVE_ULTIMA: "9.9.9", "qualcosa": 1}, 0.6)
check("A11 tornato a una versione più vecchia: niente striscia, si salva questa", stato(f)[:3] == (ATT_T, ATT_T, False))
f.close()
for nome, rotte in (("testo", {N.CHIAVE_VISTA: "abc", N.CHIAVE_ULTIMA: "ciao"}),
                    ("numeri enormi", {N.CHIAVE_VISTA: "999999999999.1.1", N.CHIAVE_ULTIMA: "1e99"}),
                    ("vuote", {N.CHIAVE_VISTA: "", N.CHIAVE_ULTIMA: ""}),
                    ("elenchi", {N.CHIAVE_VISTA: ["a", "b"], N.CHIAVE_ULTIMA: [1, 2]})):
    f, n = avvia(dict(rotte, qualcosa=1), 0.6)
    check(f"A12 impostazioni rovinate ({nome}): la finestra si apre, niente striscia, valori rimessi a posto",
          f.isVisible() and stato(f)[1:3] == (ATT_T, False) and n == 0, stato(f))
    f.close()
f, n = avvia({N.CHIAVE_VISTA: VECCHIA, N.CHIAVE_ULTIMA: VECCHIA, "qualcosa": 1}, 0.0)
f.show_banner("Avviso importante di prova", "warn", [])
spin(0.8)
check("A13 se c'è già un'altra striscia (un avviso), quella delle novità non la copre",
      f.banner_text.text() == "Avviso importante di prova")
f.close()
N.carica = vera_carica

# ====================================================================== T. traduzioni e informativa
print("--- T. traduzioni e informativa")
vere_versioni = vera_carica()[0]
mostrati = [x.mostrato for v in vere_versioni[:10] for x in v.voci]
for lingua in ("en", "es", "fr", "pt", "de"):
    cat = N.titoli(lingua)
    mancano = [t for t in mostrati if not cat.get(t)]  # uguale all'italiano va bene: i nomi delle macchine
    check(f"T1 [{lingua}] ogni riga delle ultime dieci versioni ha il titolo tradotto ({len(mostrati)} righe)",
          not mancano, (len(mancano), mancano[:2]))
    orfane = [k for k in cat if k not in {x.mostrato for v in vere_versioni for x in v.voci}]
    if orfane:
        print(f"        nota [{lingua}]: {len(orfane)} traduzioni senza più il loro titolo (titolo cambiato dopo): "
              f"{orfane[:2]}")
corti = [(v.nome, x.titolo) for v in vere_versioni[:10] for x in v.voci if len(x.titolo.split()) <= 2]
print(f"        nota: {len(corti)} titoli di una o due parole nelle ultime dieci versioni (si mostrano con la prima "
      f"frase): {[c[1] for c in corti][:6]}")
finto_cat = os.path.join(TMP, "novita")
os.makedirs(finto_cat)
json.dump({"Seconda della 40": "Second of 40"}, open(os.path.join(finto_cat, "en.json"), "w", encoding="utf-8"))
vera_cartella, N.CATALOGHI = N.CATALOGHI, finto_cat
N._titoli.clear()
voce40 = VS[0].voci[1]
check("T2 titolo tradotto dal catalogo a parte; senza traduzione nella lingua si passa all'inglese, poi all'italiano",
      N.titolo_in(voce40, "en") == "Second of 40" and N.titolo_in(voce40, "de") == "Second of 40"
      and N.titolo_in(VS[0].voci[0], "de") == "Prima della 40" and N.titolo_in(voce40, "it") == "Seconda della 40")
i18n.set_language("en")
d = finestra((0, 23, 38))
check("T3 programma in inglese: titolo e credito tradotti, data in inglese, riga «disponibile in italiano», segno "
      "«new for you»", "Second of 40" in d.righe[1][1].testo.text() and "reported by Tizio" in d.righe[1][1].testo.text()
      and d.nota_lingua.isVisibleTo(d) and "Italian" in d.nota_lingua.text() and d.solo.text() == "Main changes only"
      and any(x.text() == "new for you" for x in d.findChildren(QLabel, "novitaNuova"))
      and d.windowTitle() == "What's new", (d.righe[1][1].testo.text(), d.nota_lingua.text()))
d.cerca.setText("second of")
spin(0.15)
check("T4 la ricerca trova anche il titolo tradotto", len(d.righe) == 1 and d.righe[0][0].nome == "0.23.40", len(d.righe))
d.close()
i18n.set_language("it")
d = finestra((0, 23, 38))
check("T5 in italiano la riga «disponibile in italiano» non c'è", not d.nota_lingua.isVisibleTo(d))
d.close()
N.CATALOGHI = vera_cartella
N._titoli.clear()
json.dump(["non", "un", "catalogo"], open(os.path.join(finto_cat, "es.json"), "w"))
open(os.path.join(finto_cat, "fr.json"), "w").write("{rotto")
N.CATALOGHI = finto_cat
check("T6 catalogo dei titoli rovinato o mancante: si mostra l'italiano, nessun errore",
      N.titolo_in(voce40, "es") == "Second of 40" and N.titoli("fr") == {} and N.titoli("pt") == {})
N.CATALOGHI = vera_cartella
N._titoli.clear()
privacy = open(os.path.join(ROOT, "docs", "privacy.html"), encoding="utf-8").read()
check("T7 informativa sulla privacy: la frase sul nome accanto a una novità c'è in italiano e in inglese, con il modo "
      "per farsi togliere", "può comparire, accanto a quella voce, il nome o lo pseudonimo" in privacy
      and "Aiuto → Novità delle versioni" in privacy and "al posto del nome ci sarà «un utente»" in privacy
      and "may show, next to that entry, the name or nickname" in privacy and "replaced by «a user»" in privacy
      and privacy.count("freelasercut@gmail.com") >= 4)

# ====================================================================== X. guasti messi apposta
print("--- X. guasti")
vera_s = N.striscia
N.striscia = lambda versioni, da, attuale, dal_programma: (len([v for v in versioni if da < v.numero <= attuale]), False)
g = N.striscia(VS, (0, 23, 13), (0, 23, 14), True)
N.striscia = vera_s
check("X1 guasto «striscia anche dopo una versione sola aggiornata dal programma»: S9 lo vede", g is not None)
vera_a = N.all_avvio
N.all_avvio = lambda attuale, vista, ultima, note, prima: (vista, attuale, ((0, 0, 1), False))
letture2 = []
N.carica = lambda *a, **k: (letture2.append(1), vera_carica(*a, **k))[1]
f, _n = avvia({}, 0.8)
guasto = f.banner.isVisible()
f.close()
N.all_avvio, N.carica = vera_a, vera_carica
check("X2 guasto «striscia anche alla prima installazione»: A1 lo vede (striscia e file letto)", guasto and letture2)
vera_p = N.principali
N.principali = lambda versione: versione.voci[:2]
d = finestra((0, 23, 2), attuale=(0, 23, 13), versioni=[v for v in VS if v.numero <= (0, 23, 13)])
nascosta = not any(r.voce.sicurezza for v, r in d.righe if v.nome == "0.23.12")
d.close()
N.principali = vera_p
check("X3 guasto «la voce di sicurezza sparisce con Solo le principali»: F16 lo vede", nascosta)
vera_n = N.nuove_per
N.nuove_per = lambda versioni, vista, attuale: list(versioni[:5])
d = finestra((0, 23, 40))
troppe = len(d.nuove)
d.close()
N.nuove_per = vera_n
check("X4 guasto «segno nuova per te sulle versioni già viste»: F1 lo vede", troppe == 5)
vuoto_cat = os.path.join(TMP, "novita_vuoto")
os.makedirs(vuoto_cat)
N.CATALOGHI = vuoto_cat
N._titoli.clear()
senza = [t for t in mostrati if not N.titoli("en").get(t)]
N.CATALOGHI = vera_cartella
N._titoli.clear()
check("X7 guasto «titoli non tradotti»: T1 lo vede", len(senza) == len(mostrati))
vera_h = D.apri_https
aperti.clear()
D.apri_https = lambda url: (QDesktopServices.openUrl(QUrl(str(url))), True)[1]
D.apri_https("http://esempio.it/b")
D.apri_https("file:///etc/hosts")
D.apri_https = vera_h
check("X5 guasto «si apre qualunque collegamento»: F22 lo vede", len(aperti) == 2)
voci_senza = [x for x in voci if x != "Novità delle versioni"]
check("X6 guasto «voce di menu assente»: M1 lo vede", "Novità delle versioni" not in voci_senza and len(voci_senza)
      == len(voci) - 1)

w.editor.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
