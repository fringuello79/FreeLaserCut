# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.8 (in prova): aprire e salvare i file sul Google Drive della persona (freelasercut/gdrive.py,
ui/dialogs_gdrive.py).

Google vero non si tocca: le prove parlano con un Google finto su 127.0.0.1 (tests/google_finto.py), che segue le
stesse regole essenziali (codice del consenso usabile una volta con la prova di chi l'ha chiesto, file visibili solo se
creati dal programma o scelti nel selettore, invio in due passi) e registra tutto quello che riceve.
Una prova per ogni riga della tabella dei casi (freeburn/google-drive.md): nomi dei file, client, collegamento,
vita delle chiavi, elenco, scaricare, salvare, risposte ostili, finestre (Classica e Banco), che cosa resta sul disco.

Uso: python tests/test_v238_gdrive.py [classica|banco]
"""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="flc_test_")
PROVVISORI = os.path.join(TMP, "provvisori")  # le cartelle provvisorie del programma finiscono qui: più suite insieme
os.mkdir(PROVVISORI)                          # non si disturbano, e si vede se ne resta qualcuna
tempfile.tempdir = PROVVISORI
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = TMP
os.environ["XDG_CONFIG_HOME"] = TMP
os.environ["FLC_SETTINGS_INI"] = os.path.join(TMP, "prova.ini")
os.environ["FLC_NO_DIALOGS"] = "1"
os.environ["FLC_NO_FIRST_RUN"] = "1"
os.environ["FLC_NO_MODULI"] = "1"
os.environ["FLC_LANG"] = "it"
os.environ["FLC_UI"] = "banco" if "banco" in sys.argv else "classica"
for k in ("FLC_GDRIVE_URL", "FLC_GDRIVE_CLIENT_ID", "FLC_GDRIVE_CLIENT_SECRET"):
    os.environ.pop(k, None)

from google_finto import SCOPE, Finto  # noqa: E402

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from freelasercut import admin, gdrive as G  # noqa: E402
from freelasercut.core import variables  # noqa: E402
from freelasercut.core.document import Document, EllipseShape, RectShape  # noqa: E402
from freelasercut.profile import config_dir  # noqa: E402

ID_VERO, SEGRETO_VERO = G.CLIENT_ID, G.CLIENT_SECRET  # quello scritto nel programma: lo guarda la prova H5
G.CLIENT_ID = G.CLIENT_SECRET = ""                    # le prove partono senza client e non toccano mai Google vero

results = []


def check(name, cond, info=""):
    results.append(bool(cond))
    print(("OK  " if cond else "KO  ") + name + (f"  [{info}]" if info else ""), flush=True)


def codice(fn, *a, **k):
    try:
        fn(*a, **k)
    except G.Errore as exc:
        return exc.codice
    return None


CHIAVE = os.path.join(config_dir(), G.FILE_CHIAVE)
CLIENT = os.path.join(config_dir(), G.FILE_CLIENT)


def salvato():
    try:
        return json.load(open(CHIAVE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def a(percorso):
    return [r for r in finto.richieste if urllib.parse.urlsplit(r[1]).path.startswith(percorso)]


def progetto(nome="prova", n=2):
    d = Document()
    d.name = nome
    for i in range(n):
        d.add(RectShape(20 + 5 * i, 15))
    return d


def flcut(nome="prova", n=2):
    p = os.path.join(TMP, f"sorgente-{len(results)}.flcut")
    progetto(nome, n).save(p)
    return open(p, "rb").read()


SVG = (b'<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="30mm" viewBox="0 0 40 30">'
       b'<rect x="5" y="5" width="20" height="10" fill="none" stroke="black"/></svg>')

# ====================================================================== A. nomi e indirizzi (senza rete)
print("--- A. nomi dei file e indirizzi")
check("A1 tipi: progetti, disegni, il resto no",
      [G.tipo_file(n) for n in ("a.flcut", "A.FBRN", "b.lbrn2", "c.svg", "d.JPG", "e.gcode", "f.exe", "senza", "x.svg.", None)]
      == ["progetto", "progetto", "progetto", "disegno", "disegno", None, None, None, None, None])
ostili = ["../../../etc/passwd.svg", "..\\..\\Windows\\win.svg", "C:\\Users\\x\\a.svg", "a<b>:c|d?e*.svg", "CON.svg", "com1.png",
          "nul.flcut", "  spazi  .svg", "x" * 400 + ".svg", "\u202egvs.exe.svg", "a\x00b\x1f.svg", "/assoluto.dxf", "a/b/c.png",
          "…è ok.SVG", ".svg", "a.svg/", "", None]
sicuri = [G.nome_sicuro(n) for n in ostili]
check("A2 un nome del Drive diventa un nome di file innocuo: niente cartelle, caratteri vietati, nomi riservati; al "
      "massimo 120 caratteri",
      all(s and s == os.path.basename(s) and "/" not in s and "\\" not in s and ".." not in s.split(".")[0:1]
          and not any(c in s for c in '<>:"|?*\x00\x1f\u202e') and len(s) <= G.MAX_NOME and s.strip(" .") == s
          and os.path.splitext(s)[0].lower() not in ("con", "com1", "nul") for s in sicuri), sicuri)
check("A3 …e resta dentro la cartella dove si scarica",
      all(os.path.dirname(os.path.abspath(os.path.join(TMP, s))) == os.path.abspath(TMP) for s in sicuri))
check("A4 l'estensione che decide il tipo resta quella",
      all(G.tipo_file(G.nome_sicuro(n)) == G.tipo_file(n) for n in ostili if n and G.tipo_file(n)))
check("A5 nome del progetto sul Drive: ripulito, con .flcut una volta sola, mai vuoto",
      [G.nome_progetto(n) for n in ("scatola", "scatola.flcut", "a/b\\c", "  x. ", "", "vecchio.FBRN", "x" * 300)]
      == ["scatola.flcut", "scatola.flcut", "a_b_c.flcut", "x.flcut", "progetto.flcut", "vecchio.flcut", "x" * 120 + ".flcut"])
check("A6 un nome con l'apice non rompe la ricerca", G._q("l'ape\\x") == "l\\'ape\\\\x")
ind = G.indirizzi()
check("A7 gli indirizzi veri sono tutti https di Google",
      not ind["locale"] and all(v.startswith("https://") and G._ammesso(v, False) for k, v in ind.items() if k != "locale"))
check("A8 indirizzi ammessi: solo https verso Google; http solo verso 127.0.0.1 nelle prove",
      [G._ammesso(u, False) for u in ("https://www.googleapis.com/x", "http://www.googleapis.com/x", "https://evil.com/x",
                                      "https://googleapis.com.evil.com/x", "https://xgoogleapis.com/", "http://127.0.0.1:9/x",
                                      "https://lh3.googleusercontent.com/a")]
      == [True, False, False, False, False, False, True]
      and [G._ammesso(u, True) for u in ("http://127.0.0.1:9/x", "http://localhost:9/x", "https://www.googleapis.com/x",
                                         "http://127.0.0.1.evil.com/x")] == [True, False, False, False])
os.environ["FLC_GDRIVE_URL"] = "http://example.com:8080"
check("A9 l'indirizzo di prova vale solo su 127.0.0.1", codice(G.indirizzi) == "indirizzo")
os.environ["FLC_GDRIVE_URL"] = "https://127.0.0.1:1"
check("A10 …e solo in http (https è quello vero)", codice(G.indirizzi) == "indirizzo")

finto = Finto()
os.environ["FLC_GDRIVE_URL"] = finto.url

# ====================================================================== B. il client
print("--- B. client")
check("B1 senza client il collegamento non è attivo e non parte niente",
      not G.configurato() and not G.collegato() and codice(G.Accesso) == "non_configurato"
      and codice(G.collega, finto.browser) == "non_configurato" and not finto.richieste)
buono = os.path.join(TMP, "client_secret_scaricato.json")
json.dump({"installed": {"client_id": finto.client_id, "project_id": "freelasercut", "client_secret": "GOCSPX-prova_123",
                         "redirect_uris": ["http://localhost"]}}, open(buono, "w"))
cattivi = []
for i, testo in enumerate(('{"web": {"client_id": 5}}', "non è json", '{"installed": {"client_id": "a b c<script>"}}', "[]",
                           '{"installed": {"client_id": ""}}')):
    p = os.path.join(TMP, f"cattivo{i}.json")
    open(p, "w").write(testo)
    cattivi.append(codice(G.importa_client, p))
check("B2 un file che non è quello di Google è rifiutato e non lascia niente",
      cattivi == ["file_client"] * 5 and codice(G.importa_client, os.path.join(TMP, "non-esiste.json")) == "file_client"
      and not os.path.exists(CLIENT) and not G.configurato(), cattivi)
check("B3 il file scaricato da Google attiva il collegamento",
      G.importa_client(buono) == finto.client_id and G.client() == (finto.client_id, "GOCSPX-prova_123") and G.configurato())
if os.name == "posix":
    check("B4 il file del client lo legge solo l'utente", stat.S_IMODE(os.stat(CLIENT).st_mode) == 0o600)
G.togli_client()
os.environ["FLC_GDRIVE_CLIENT_ID"] = finto.client_id
check("B5 tolto il file, vale l'ID dato per le prove (senza segreto)", G.client() == (finto.client_id, ""))

# ====================================================================== C. collegamento
print("--- C. collegamento")
finto.richieste.clear()
r = G.collega(finto.browser)
pagina = finto.auth[-1]
check("C1 collegamento riuscito: account, nessun file scelto",
      r == {"account": {"email": "mario@example.com", "nome": "Mario Prova", "id": "1111111111"}, "file_ids": [],
            "cambiato": False} and G.collegato() and G.account()["email"] == "mario@example.com", r)
check("C2 nel browser parte solo: client, ritorno su 127.0.0.1, un solo permesso (drive.file), prova S256, numero a caso",
      set(pagina) == {"client_id", "redirect_uri", "response_type", "scope", "code_challenge", "code_challenge_method",
                      "state", "access_type"} and pagina["scope"] == SCOPE and pagina["code_challenge_method"] == "S256"
      and pagina["redirect_uri"].startswith("http://127.0.0.1:") and len(pagina["state"]) >= 32
      and len(pagina["code_challenge"]) == 43, sorted(pagina))
scambio = dict(urllib.parse.parse_qsl(a("/token")[0][3].decode()))
check("C3 il codice si scambia con la prova, lo stesso ritorno e senza segreto (non c'è)",
      scambio["grant_type"] == "authorization_code" and 43 <= len(scambio["code_verifier"]) <= 128
      and scambio["redirect_uri"] == pagina["redirect_uri"] and "client_secret" not in scambio
      and scambio["code_verifier"] != pagina["code_challenge"])
s = salvato()
check("C4 sul disco resta solo il collegamento: chiave lunga, client, account; mai la chiave breve",
      set(s) == {"v", "client_id", "refresh_token", "scope", "account"} and s["refresh_token"].startswith("lunga-")
      and "breve-" not in json.dumps(s), sorted(s))
if os.name == "posix":
    check("C5 il file del collegamento lo legge solo l'utente", stat.S_IMODE(os.stat(CHIAVE).st_mode) == 0o600)
check("C6 la chiave non sta mai nell'indirizzo di una richiesta",
      not any("breve-" in rr[1] or "lunga-" in rr[1] for rr in finto.richieste))
p1, p2 = finto.auth[-1], None
G.collega(finto.browser)
p2 = finto.auth[-1]
check("C7 ogni richiesta ha numeri a caso nuovi e una porta sua",
      p1["state"] != p2["state"] and p1["code_challenge"] != p2["code_challenge"])

finto.segreto = "GOCSPX-prova_123"
check("C8 se Google vuole il segreto e il programma non ce l'ha (come Google vero): errore che dice che cosa manca, "
      "il collegamento di prima resta", codice(G.collega, finto.browser) == "segreto" and G.collegato()
      and "client" in G.testo_errore("segreto"))
os.environ["FLC_GDRIVE_CLIENT_SECRET"] = "GOCSPX-sbagliato"
check("C8b segreto sbagliato: Google non riconosce il client", codice(G.collega, finto.browser) == "client" and G.collegato())
os.environ["FLC_GDRIVE_CLIENT_SECRET"] = "GOCSPX-prova_123"
try:
    G._chiavi({"grant_type": "boh"})
    strano = None
except G.Errore as exc:
    strano = exc
check("C8c un errore di Google che il programma non sa spiegare porta con sé le parole di Google",
      strano is not None and strano.codice == "risposta" and strano.dettaglio == "unsupported_grant_type", strano and strano.dettaglio)
finto.richieste.clear()
G.collega(finto.browser)
check("C9 con il segreto configurato parte (solo verso l'indirizzo delle chiavi, mai nel browser)",
      dict(urllib.parse.parse_qsl(a("/token")[0][3].decode())).get("client_secret") == "GOCSPX-prova_123"
      and "client_secret" not in finto.auth[-1])
finto.segreto = ""
del os.environ["FLC_GDRIVE_CLIENT_SECRET"]
G.scollega()

for nome, modo, atteso in (("C10 la persona dice no", "nega", "rifiutato"),
                           ("C11 la persona toglie la spunta del permesso", "senza_permesso", "rifiutato"),
                           ("C12 risposta con un numero a caso sbagliato: ignorata, poi tempo scaduto", "stato", "tempo"),
                           ("C13 la persona non fa niente: tempo scaduto", "muto", "tempo")):
    finto.consenso = modo
    check(nome + ": niente collegamento", codice(G.collega, finto.browser, secondi=1.2) == atteso and not G.collegato()
          and not os.path.exists(CHIAVE))
finto.consenso = "ok"
check("C14 il browser non si apre: lo dice e non resta in ascolto", codice(G.collega, lambda u: False) == "browser")
fermo = threading.Event()
threading.Timer(0.4, fermo.set).start()
t0 = time.time()
check("C15 la persona annulla mentre si aspetta il browser", codice(G.collega, lambda u: True, annulla=fermo) == "annullato"
      and time.time() - t0 < 3)
acc = G.Accesso()
import socket  # noqa: E402
import urllib.request  # noqa: E402


def visita(url):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as rr:
            return rr.status, rr.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        return 0, str(exc)


def porta_chiusa(porta):
    """True se su 127.0.0.1:porta non ascolta più nessuno (la connessione viene rifiutata)."""
    c = socket.socket()
    c.settimeout(2)
    try:
        return c.connect_ex(("127.0.0.1", porta)) != 0
    finally:
        c.close()


esiti = {}
th = threading.Thread(target=lambda: esiti.update(e=codice(acc.attendi, 4)))
th.start()
v1 = visita(acc.redirect + "/favicon.ico")
v2 = visita(acc.redirect + "/?code=rubato&state=indovinato")
v3 = visita(acc.redirect + "/?code=senza-state")
v4 = visita(acc.redirect + "/?" + urllib.parse.urlencode({"state": acc.state, "code": "<script>alert(1)</script>"}))
th.join()
v5 = visita(acc.redirect + "/?" + urllib.parse.urlencode({"state": acc.state, "code": "dopo"}))
check("C16 l'ascolto locale: altre pagine 404, numero sbagliato 400 e si continua ad aspettare, quello giusto chiude",
      v1[0] == 404 and v2[0] == 400 and v3[0] == 400 and v4[0] == 200 and esiti.get("e") is None
      and acc.esito["code"] == "<script>alert(1)</script>" and "<script>" not in v4[1], (v1[0], v2[0], v3[0], v4[0], esiti))
check("C17 …e dopo la risposta la porta è chiusa davvero (connessione rifiutata)", v5[0] == 0 and porta_chiusa(acc.porta), v5)
libera = socket.socket()
libera.settimeout(1)
check("C18 l'ascolto è solo su 127.0.0.1", G.Accesso()._srv.server_address[0] == "127.0.0.1")
libera.close()

# ====================================================================== D. vita delle chiavi
print("--- D. chiavi")
G.collega(finto.browser)
finto.richieste.clear()
G.elenco(), G.elenco(), G.elenco()
check("D1 la chiave breve presa al collegamento si riusa: nessuna richiesta di rinnovo", len(a("/token")) == 0
      and len(a("/drive/v3/files")) == 3)
finto.brevi.clear()  # Google la fa scadere prima del previsto
G.elenco()
check("D2 chiave scaduta prima del tempo: si rinnova e si riprova da sé, una volta",
      len(a("/token")) == 1 and dict(urllib.parse.parse_qsl(a("/token")[0][3].decode()))["grant_type"] == "refresh_token"
      and len(a("/drive/v3/files")) == 5)
finto.guasto = "401_sempre"
check("D3 se Google continua a rifiutare: errore «collegamento scaduto», senza girare all'infinito",
      codice(G.elenco) == "scaduto" and len(a("/token")) == 2)
finto.guasto = None
with G._lock:
    G._mem["scade"] = time.time() + 30  # manca meno di un minuto
finto.richieste.clear()
G.elenco()
check("D4 a meno di un minuto dalla scadenza si rinnova prima di chiedere", len(a("/token")) == 1)
lunga = salvato()["refresh_token"]
finto.rinnovi[lunga] = False  # la persona ha tolto l'accesso dal suo account Google
with G._lock:
    G._mem["scade"] = 0
check("D5 accesso tolto da Google: «scaduto», e il collegamento sparisce da questo computer",
      codice(G.elenco) == "scaduto" and not G.collegato() and not os.path.exists(CHIAVE) and codice(G.elenco) == "non_collegato")
G.collega(finto.browser)
lunga = salvato()["refresh_token"]
finto.guasto = "chiavi_500"
with G._lock:
    G._mem["scade"] = 0
check("D6 Google in difficoltà durante il rinnovo: errore, ma il collegamento resta", codice(G.elenco) == "servizio" and G.collegato())
finto.guasto = None
finto.richieste.clear()
check("D7 «Scollega»: Google annulla la chiave e il file sparisce",
      G.scollega() is True and not os.path.exists(CHIAVE) and finto.rinnovi[lunga] is False
      and dict(urllib.parse.parse_qsl(a("/revoke")[0][3].decode())) == {"token": lunga})
G.collega(finto.browser)
finto.guasto = "rete"
check("D8 «Scollega» senza rete: il file sparisce lo stesso, e si sa che Google non ha confermato",
      G.scollega() is False and not G.collegato())
finto.guasto = None
G.collega(finto.browser)
json.dump(dict(salvato(), client_id="un-altro-client.apps.googleusercontent.com"), open(CHIAVE, "w"))
check("D9 un collegamento fatto con un altro client non vale", not G.collegato() and codice(G.elenco) == "non_collegato")
for i, testo in enumerate(("", "{", "[]", '{"refresh_token": 5}', '{"refresh_token": ""}')):
    open(CHIAVE, "w").write(testo)
    check(f"D10.{i} file del collegamento rovinato: come non collegato, nessun errore", not G.collegato())
os.remove(CHIAVE)

# ====================================================================== E. elenco e scaricare
print("--- E. elenco e scaricare")
G.collega(finto.browser)
f_altrui = finto.metti("privato-non-scelto.svg", SVG)
f_prog = finto.metti("scatola.flcut", flcut("scatola", 3), visibile=True)
f_svg = finto.metti("disegno.svg", SVG, visibile=True)
f_doc = finto.metti("Appunti", b"", visibile=True, tipo="application/vnd.google-apps.document")
f_zip = finto.metti("archivio.zip", b"PK", visibile=True)
f_cest = finto.metti("buttato.svg", SVG, visibile=True, cestino=True)
el = G.elenco()
check("E1 in elenco solo i file che il programma può vedere e sa aprire, dal più recente; niente cestino",
      [s["nome"] for s in el] == ["disegno.svg", "scatola.flcut"] and el[0]["grandezza"] == len(SVG) and el[0]["modificato"])
for i in range(7):
    finto.metti(f"foto{i}.png", b"x", visibile=True)
finto.pagina = 3
check("E2 elenco su più pagine: arrivano tutti, una volta sola",
      sorted(s["nome"] for s in G.elenco()) == sorted(["disegno.svg", "scatola.flcut"] + [f"foto{i}.png" for i in range(7)]))
finto.pagina = 100
finto.guasto = "elenco_strano"
strano = G.elenco()
check("E3 elenco con voci strane: restano solo le schede buone, con il nome ripulito",
      len(strano) == 1 and strano[0]["id"] == "buono_0001_AbCdEfGh" and strano[0]["nome"] == "gvs.buono.svg"
      and strano[0]["grandezza"] == 0, strano)
for g, atteso in (("grande", "risposta"), ("non_json", "risposta"), ("500", "servizio"), ("limite", "limite"), ("rete", "rete")):
    finto.guasto = g
    check(f"E4 risposta «{g}» → errore «{atteso}»", codice(G.elenco) == atteso)
finto.guasto = None
giu = tempfile.mkdtemp(prefix="giu", dir=TMP)
perc, sch = G.scarica(f_prog, giu)
check("E5 scaricare: stesso contenuto, nome suo, niente file a metà",
      open(perc, "rb").read() == finto.file[f_prog]["data"] and os.path.basename(perc) == "scatola.flcut"
      and sch["id"] == f_prog and os.listdir(giu) == ["scatola.flcut"])
check("E6 documento di Google, tipo non adatto, file nel cestino, file non scelto, id strano: ognuno il suo errore",
      [codice(G.scarica, i, giu) for i in (f_doc, f_zip, f_cest, f_altrui, "../../x", "")]
      == ["documento_google", "tipo", "non_trovato", "non_trovato", "non_trovato", "non_trovato"])
f_ost = finto.metti("..\\..\\fuori\\CON.svg", SVG, visibile=True)
perc, _ = G.scarica(f_ost, giu)
check("E7 nome ostile: il file resta nella cartella, con un nome innocuo",
      os.path.dirname(perc) == giu and os.path.basename(perc) == "_CON.svg" and not os.path.exists(os.path.join(TMP, "fuori")))
grande = finto.metti("grande.png", b"y" * 5000, visibile=True)
vero_max = G.MAX_SCARICO
G.MAX_SCARICO = 1000
check("E8 file troppo grande: fermato prima di scaricare", codice(G.scarica, grande, giu) == "troppo_grande")
finto.file[grande]["data"] = b"y" * 5000
bugia = finto._scheda
finto._scheda = lambda fid, campi=None: dict(bugia(fid), size="10")  # la scheda dice 10 byte, ne arrivano 5000
check("E9 …e se la scheda mente sulla grandezza: fermato mentre scarica, senza lasciare pezzi",
      codice(G.scarica, grande, giu) == "troppo_grande" and "grande.png" not in os.listdir(giu)
      and not [n for n in os.listdir(giu) if n.endswith(".part")])
finto._scheda = bugia
G.MAX_SCARICO = vero_max
finto.guasto = "rinvio_fuori"
check("E10 rinvio verso un indirizzo che non è di Google: non si segue", codice(G.scarica, f_svg, giu) == "risposta")
finto.guasto = "rinvio_locale"
finto.altrove.clear()
perc, _ = G.scarica(f_svg, tempfile.mkdtemp(dir=TMP))
check("E11 rinvio verso un altro indirizzo ammesso: si segue, ma la chiave non lo segue",
      len(finto.altrove) == 1 and "authorization" not in finto.altrove[0][1]
      and open(perc, "rb").read() == b"contenuto dal secondo indirizzo", finto.altrove)
finto.guasto = None
fermo = threading.Event()
fermo.set()
check("E12 annullare mentre scarica: niente file", codice(G.scarica, grande, giu, None, fermo) == "annullato"
      and "grande.png" not in os.listdir(giu))
passi = []
G.scarica(grande, giu, lambda f, t: passi.append((f, t)))
check("E13 l'avanzamento arriva fino in fondo", passi and passi[-1] == (5000, 5000))

# ====================================================================== F. salvare
print("--- F. salvare")
for i in list(finto.file):
    del finto.file[i]
locale_ = os.path.join(TMP, "da-salvare.flcut")
progetto("porta", 4).save(locale_)
byte = open(locale_, "rb").read()
finto.richieste.clear()
r1 = G.salva(locale_, "porta chiavi")
cart = finto.cartelle()
check("F1 primo salvataggio: nasce la cartella «FreeLaserCut» e dentro il file, uguale byte per byte",
      len(cart) == 1 and finto.file[cart[0]]["name"] == "FreeLaserCut" and r1["nuovo"] and r1["nome"] == "porta chiavi.flcut"
      and finto.file[r1["id"]]["data"] == byte and finto.file[r1["id"]]["parents"] == cart
      and finto.file[r1["id"]]["mimeType"] == G.MIME_PROGETTO, r1)
apertura = [rr for rr in finto.richieste if rr[1].startswith("/upload/")][0]
check("F2 l'invio dichiara grandezza e tipo prima di mandare i byte",
      apertura[2].get("x-upload-content-length") == str(len(byte)) and apertura[2].get("x-upload-content-type") == G.MIME_PROGETTO
      and json.loads(apertura[3])["name"] == "porta chiavi.flcut")
check("F3 la cartella si ricorda: al secondo salvataggio non si cerca più", salvato().get("cartella") == cart[0])
finto.richieste.clear()
r2 = G.salva(locale_, "altro")
check("F4 secondo file: stessa cartella, nessuna cartella nuova",
      finto.cartelle() == cart and finto.file[r2["id"]]["parents"] == cart
      and not [rr for rr in finto.richieste if "mimeType+%3D" in rr[1]])
trovato = G.trova_in_cartella("porta chiavi")
check("F5 un file con lo stesso nome nella cartella si trova (e uno che non c'è no)",
      trovato and trovato["id"] == r1["id"] and G.trova_in_cartella("non esiste") is None
      and G.trova_in_cartella("porta") is None)
finto.metti("l'ape.flcut", b"z", visibile=True, cartella=cart[0])
check("F6 …anche con l'apice nel nome", G.trova_in_cartella("l'ape")["nome"] == "l'ape.flcut")
progetto("porta", 7).save(locale_)
byte2 = open(locale_, "rb").read()
r3 = G.salva(locale_, "porta chiavi", r1["id"])
check("F7 aggiornare: stesso file, contenuto nuovo, nessun doppione",
      r3 == {"id": r1["id"], "nome": "porta chiavi.flcut", "nuovo": False, "cartella": None} and finto.file[r1["id"]]["data"] == byte2
      and sum(1 for f in finto.file.values() if f["name"] == "porta chiavi.flcut") == 1)
finto.file[r1["id"]]["trashed"] = True
r4 = G.salva(locale_, "porta chiavi", r1["id"])
check("F8 il file da aggiornare è nel cestino: se ne crea uno nuovo, quello nel cestino non si tocca",
      r4["nuovo"] and r4["id"] != r1["id"] and finto.file[r4["id"]]["data"] == byte2)
del finto.file[r4["id"]]
r5 = G.salva(locale_, "porta chiavi", r4["id"])
check("F9 il file da aggiornare non c'è più: se ne crea uno nuovo", r5["nuovo"] and r5["id"] not in (r1["id"], r4["id"]))
finto.file[cart[0]]["trashed"] = True  # la persona ha buttato la cartella
r6 = G.salva(locale_, "dopo")
cart2 = finto.cartelle()
check("F10 la cartella è stata buttata: se ne crea un'altra e il file va lì",
      len(cart2) == 1 and cart2 != cart and finto.file[r6["id"]]["parents"] == cart2 and salvato()["cartella"] == cart2[0])
prima = len(finto.file)
finto.guasto = "spazio"
check("F11 Drive pieno: lo dice, e non resta un file a metà", codice(G.salva, locale_, "pieno") == "spazio" and len(finto.file) == prima)
finto.guasto = None
vuoto = os.path.join(TMP, "vuoto.flcut")
open(vuoto, "wb").close()
check("F12 file vuoto o che non c'è: non parte niente",
      codice(G.salva, vuoto, "x") == "vuoto" and codice(G.salva, os.path.join(TMP, "boh.flcut"), "x") == "vuoto"
      and len(finto.file) == prima)
fermo = threading.Event()
fermo.set()
check("F13 annullare mentre manda: nessun file nuovo", codice(G.salva, locale_, "annullato", None, None, fermo) == "annullato"
      and len(finto.file) == prima)
passi = []
G.salva(locale_, "avanzamento", None, lambda f, t: passi.append((f, t)))
check("F14 l'avanzamento arriva fino in fondo", passi and passi[-1] == (len(byte2), len(byte2)))
finto.account = {"displayName": "Lucia Altra", "emailAddress": "lucia@example.com", "permissionId": "2222222222"}
r = G.collega(finto.browser)
check("F15 ci si collega con un altro account: lo si sa, e la cartella ricordata (dell'altro) si dimentica",
      r["cambiato"] and r["account"]["email"] == "lucia@example.com" and "cartella" not in salvato())
r = G.collega(finto.browser)
finto.consenso = "senza_rinnovo"
G.cartella()
prima_rt = salvato()["refresh_token"]
r = G.collega(finto.browser)
check("F16 stesso account, Google non manda una chiave lunga nuova: resta quella di prima, con la sua cartella",
      not r["cambiato"] and salvato()["refresh_token"] == prima_rt and salvato().get("cartella") == cart2[0])
finto.consenso = "ok"
G.scollega()

# ====================================================================== F2. cartelle
print("--- F2. cartelle")
from google_finto import CARTELLA  # noqa: E402

for i in list(finto.file):
    del finto.file[i]
finto.account = {"displayName": "Mario Prova", "emailAddress": "mario@example.com", "permissionId": "1111111111"}
G.collega(finto.browser)
rad = G.radici()
c_flc = rad[0]["id"]
check("FC1 all'inizio c'è una sola cartella di partenza: «FreeLaserCut», creata sul Drive",
      rad == [{"id": c_flc, "nome": "FreeLaserCut", "predefinita": True}] and finto.cartelle() == [c_flc])
c_ins = G.nuova_cartella("  Insegne/2026. ", c_flc)
check("FC2 nuova cartella dentro un'altra, con il nome ripulito",
      c_ins["nome"] == "Insegne_2026" and c_ins["cartella"] and finto.file[c_ins["id"]]["parents"] == [c_flc]
      and finto.file[c_ins["id"]]["mimeType"] == CARTELLA)
check("FC3 nome vuoto o cartella sopra che non c'è: errore, niente di nuovo",
      codice(G.nuova_cartella, " . ", c_flc) == "nome" and codice(G.nuova_cartella, "x", "non_esiste_12345") == "non_trovato"
      and codice(G.nuova_cartella, "x", "../..") == "non_trovato" and len(finto.cartelle()) == 2)
ra = G.salva(locale_, "targa", cartella_id=c_ins["id"])
check("FC4 salvare nella cartella scelta: il file va lì, e si sa in che cartella è",
      ra["nuovo"] and ra["cartella"] == c_ins["id"] and finto.file[ra["id"]]["parents"] == [c_ins["id"]])
finto.metti("vecchio-non-mio.flcut", b"z", visibile=False, cartella=c_ins["id"])
finto.metti("appunti.txt", b"z", visibile=True, cartella=c_ins["id"])
finto.metti("buttato.flcut", b"z", visibile=True, cartella=c_ins["id"], cestino=True)
sotto, file = G.contenuto(c_flc)
sotto2, file2 = G.contenuto(c_ins["id"])
check("FC5 contenuto di una cartella: sottocartelle e file che il programma vede e sa aprire; non quelli di altri, non "
      "il cestino", [s["nome"] for s in sotto] == ["Insegne_2026"] and file == [] and sotto2 == []
      and [s["nome"] for s in file2] == ["targa.flcut"])
check("FC6 cercare un nome in una cartella guarda solo lì",
      G.trova_in_cartella("targa", c_ins["id"])["id"] == ra["id"] and G.trova_in_cartella("targa") is None
      and G.trova_in_cartella("targa", c_flc) is None)
finto.pagina = 2
for i in range(5):
    G.nuova_cartella(f"Zeta {i}", c_ins["id"])
check("FC7 una cartella con tante voci: arrivano tutte, le cartelle in ordine di nome",
      [s["nome"] for s in G.contenuto(c_ins["id"])[0]] == [f"Zeta {i}" for i in range(5)]
      and len(G.contenuto(c_ins["id"])[1]) == 1)
finto.pagina = 100
check("FC8 una cartella che non c'è (o con un id strano): errore, mai un elenco inventato",
      codice(G.contenuto, "non_esiste_12345") is None and G.contenuto("non_esiste_12345") == ([], [])
      and codice(G.contenuto, "'; drop") == "non_trovato" and codice(G.contenuto, "") == "non_trovato")
n_cart = len(finto.cartelle())
check("FC9 salvare in una cartella scelta che non c'è più: errore, non se ne crea un'altra di nascosto",
      codice(G.salva, locale_, "x", None, None, None, "sparita_123456") == "non_trovato" and len(finto.cartelle()) == n_cart)
# ---- collegare una cartella del Drive
c_cli = finto.metti("Lavori clienti", b"", tipo=CARTELLA)
f_pre = finto.metti("c-era-gia.flcut", flcut("gia", 1), cartella=c_cli)
c_ro = finto.metti("Solo lettura", b"", tipo=CARTELLA, scrivibile=False)
f_file = finto.metti("non-una-cartella.svg", SVG)
acc = G.Accesso(cartelle=True)
par = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(acc.url).query))
acc.chiudi()
check("FC10 la richiesta per collegare una cartella: selettore di Google con le cartelle, stesso unico permesso, e "
      "l'account già noto per non richiederlo",
      par.get("allow_folder_selection") == "true" and par.get("trigger_onepick") == "true" and par.get("prompt") == "consent"
      and par["scope"] == SCOPE and par.get("login_hint") == "mario@example.com" and "allow_multiple" not in par, sorted(par))
finto.scelti = [c_cli]
r = G.collega(lambda u: finto.browser(u), scegli=True)
check("FC11 (il Google finto lascia scegliere anche una cartella)", r["file_ids"] == [c_cli])
agg, sca = G.collega_cartelle([c_cli])
check("FC12 cartella collegata: resta nell'elenco di partenza e nel file del collegamento",
      agg == [{"id": c_cli, "nome": "Lavori clienti"}] and sca == []
      and [x["nome"] for x in G.radici()] == ["FreeLaserCut", "Lavori clienti"] and salvato()["cartelle"] == agg)
check("FC13 nella cartella collegata i file che c'erano già non si vedono (Google non li mostra)",
      G.contenuto(c_cli) == ([], []))
rb = G.salva(locale_, "nuovo", cartella_id=c_cli)
c_sub = G.nuova_cartella("Dicembre", c_cli)
check("FC14 …ma ci si può salvare e creare sottocartelle, e quelle si vedono",
      finto.file[rb["id"]]["parents"] == [c_cli] and [s["nome"] for s in G.contenuto(c_cli)[0]] == ["Dicembre"]
      and [s["nome"] for s in G.contenuto(c_cli)[1]] == ["nuovo.flcut"])
finto.scelti = [c_ro, f_file]
G.collega(lambda u: finto.browser(u), scegli=True)
agg, sca = G.collega_cartelle([c_ro, f_file])
check("FC15 una cartella dove non si può salvare e un file al posto della cartella: non entrano in elenco, e si sa perché",
      agg == [] and sorted(sca) == [("Solo lettura", "sola_lettura"), ("non-una-cartella.svg", "file")]
      and len(G.radici()) == 2)
G.collega_cartelle([c_cli])
check("FC16 collegare due volte la stessa cartella non la raddoppia", len(G.radici()) == 2)
G.scollega_cartella(c_cli)
check("FC17 togliere una cartella dall'elenco: sparisce da qui, sul Drive resta tutto",
      len(G.radici()) == 1 and salvato()["cartelle"] == [] and not finto.file[c_cli]["trashed"] and rb["id"] in finto.file)
G.collega_cartelle([c_cli])
json.dump(dict(salvato(), cartelle=[{"id": "../x", "nome": "a"}, 5, {"id": c_cli, "nome": ""}, {"id": c_cli, "nome": "Buona"}]),
          open(CHIAVE, "w"))
check("FC18 elenco delle cartelle rovinato nel file: restano solo le voci buone", G.cartelle_collegate() == [{"id": c_cli, "nome": "Buona"}])
finto.account = {"displayName": "Lucia Altra", "emailAddress": "lucia@example.com", "permissionId": "2222222222"}
G.collega(finto.browser)
check("FC19 con un altro account le cartelle collegate (dell'altro) si dimenticano", "cartelle" not in salvato() and "cartella" not in salvato())
finto.account = {"displayName": "Mario Prova", "emailAddress": "mario@example.com", "permissionId": "1111111111"}
finto.scelti = []
G.scollega()

# ====================================================================== G. finestre
print("--- G. finestre e comandi")
app = QApplication([])
from PySide6.QtCore import Qt  # noqa: E402

from freelasercut.ui import dialogs_gdrive as DD, help_texts  # noqa: E402
from freelasercut.ui.main_window import MainWindow  # noqa: E402

DD.apri_browser = finto.browser


def spin(cond, secondi=15.0):
    fine = time.time() + secondi
    while time.time() < fine:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def libero(dlg):
    return spin(lambda: not dlg.occupata)


def voci(dlg):
    """I nomi nella parte destra della finestra, come si vedono."""
    return [dlg.lista.topLevelItem(i).text(0) for i in range(dlg.lista.topLevelItemCount())]


def scegli_voce(dlg, nome):
    for i in range(dlg.lista.topLevelItemCount()):
        if dlg.lista.topLevelItem(i).text(0) == nome:
            dlg.lista.setCurrentItem(dlg.lista.topLevelItem(i))
            return dlg.lista.topLevelItem(i)
    return None


def dove(dlg):
    return [n for _i, n in dlg.percorso]


def albero(dlg):
    """L'albero delle cartelle a sinistra, come testo rientrato."""
    out = []

    def giu(it, livello):
        out.append("  " * livello + it.text(0))
        for k in range(it.childCount()):
            giu(it.child(k), livello + 1)

    for k in range(dlg.albero.topLevelItemCount()):
        giu(dlg.albero.topLevelItem(k), 0)
    return out


def scarichi():
    return [rr for rr in finto.richieste if "alt=media" in rr[1]]


def invii():
    return [rr for rr in finto.richieste if rr[1].startswith("/sessione/")]


for i in list(finto.file):
    del finto.file[i]
finto.account = {"displayName": "Mario Prova", "emailAddress": "mario@example.com", "permissionId": "1111111111"}
w = MainWindow()
qs = w.qs
acts = w.m_file.actions()
a1, a2 = w.acts.get("drive_open"), w.acts.get("drive_save")
check("G1 i due comandi sono nel menu File dopo quelli della Galleria",
      a1 in acts and a2 in acts and acts.index(a1) == acts.index(w.acts["gallery_open"]) + 1 and acts.index(a2) == acts.index(a1) + 1)
check("G2 senza le funzioni in prova non si vedono", not a1.isVisible() and not a2.isVisible() and not admin.unlocked(qs))
admin.set_unlocked(qs, True)
w._apply_admin()
check("G3 con le funzioni in prova sbloccate sì", a1.isVisible() and a2.isVisible())
check("G4 schede d'aiuto dei due comandi", all(help_texts.lookup(k) for k in ("drive_open", "drive_save")))
finto.richieste.clear()
check("G5 progetto vuoto: «Salva su Google Drive» lo dice e non apre niente",
      w.drive_save() is None and "vuoto" in w.ultimo_avviso and not finto.richieste)

# ---- collegare dalla finestra
del os.environ["FLC_GDRIVE_CLIENT_ID"]
w.editor.set_document(progetto("insegna", 3))
w.editor.dirty = True
dlg = w.drive_save()
check("G6 senza client: si vede solo la parte «Collega», spenta, con la spiegazione e il pulsante per caricare il file",
      not dlg.p_dentro.isVisibleTo(dlg) and dlg.p_collega.isVisibleTo(dlg) and not dlg.b_collega.isEnabled()
      and dlg.l_nonattivo.isVisibleTo(dlg) and dlg.b_client.isVisibleTo(dlg))
check("G7 un file sbagliato come client: avviso, niente cambia",
      dlg.carica_client(os.path.join(TMP, "cattivo0.json")) is False and "client" in dlg.ultimo_avviso and not dlg.b_collega.isEnabled())
json.dump({"installed": {"client_id": finto.client_id, "client_secret": ""}}, open(buono, "w"))
check("G8 caricato il file di Google: «Collega» si accende", dlg.carica_client(buono) is True and dlg.b_collega.isEnabled()
      and not dlg.l_nonattivo.isVisibleTo(dlg))
admin.set_unlocked(qs, False)
dlg.aggiorna()
check("G9 il pulsante del file del client c'è solo con le funzioni in prova", not dlg.b_client.isVisibleTo(dlg))
admin.set_unlocked(qs, True)
finto.consenso = "muto"
dlg.collega()
check("G10 in attesa del browser: finestra occupata, «Annulla» e «Copia l'indirizzo» in vista",
      dlg.occupata and dlg.b_annulla.isVisibleTo(dlg) and dlg.b_copia.isVisibleTo(dlg) and not dlg.b_collega.isEnabled()
      and "browser" in dlg.stato.text())
dlg.copia_indirizzo()
check("G11 «Copia l'indirizzo» mette negli appunti l'indirizzo della richiesta",
      QApplication.clipboard().text() == dlg.indirizzo and "code_challenge=" in dlg.indirizzo)
dlg.annulla()
check("G12 «Annulla»: torna libera, senza avvisi e senza collegamento",
      libero(dlg) and not G.collegato() and dlg.b_collega.isEnabled() and not dlg.b_copia.isVisibleTo(dlg) and dlg.stato.text() == "")
finto.consenso = "nega"
dlg.collega()
check("G13 la persona dice no: avviso chiaro, si può riprovare", libero(dlg) and "permesso" in dlg.ultimo_avviso and dlg.b_collega.isEnabled())
finto.consenso = "ok"
dlg.collega()
libero(dlg)
c_flc = finto.cartelle()[0] if finto.cartelle() else None
check("G14 collegato: si vede la finestra con le cartelle, l'account, e si è nella cartella «FreeLaserCut» (creata)",
      dlg.p_dentro.isVisibleTo(dlg) and not dlg.p_collega.isVisibleTo(dlg) and "mario@example.com" in dlg.l_account.text()
      and dlg.b_salva.isEnabled() and dove(dlg) == ["FreeLaserCut"] and albero(dlg) == ["FreeLaserCut"]
      and dlg.l_percorso.text() == "FreeLaserCut" and "vuota" in dlg.stato.text(), (dove(dlg), albero(dlg), dlg.stato.text()))
check("G14b nella cartella di FreeLaserCut «Togli dall'elenco» e «↑» sono spenti; «Nuova cartella» e «Collega una "
      "cartella» accesi", not dlg.b_togli.isEnabled() and not dlg.b_su.isEnabled() and dlg.b_nuova.isEnabled()
      and dlg.b_collega_cartella.isEnabled())

# ---- salvare
check("G15 il nome proposto è quello del progetto", dlg.nome.text() == "insegna")
doc = w.editor.doc
dlg.salva()
ok = spin(lambda: dlg.salvato is not None)
fid = (dlg.salvato or {}).get("id")
giu = tempfile.mkdtemp(dir=TMP)
open(os.path.join(giu, "x.flcut"), "wb").write(finto.file[fid]["data"] if ok else b"")
riletto = Document.load(os.path.join(giu, "x.flcut")) if ok else None
check("G16 salvato: nella cartella c'è un progetto che si riapre con le stesse forme",
      ok and dlg.result() == QDialog.DialogCode.Accepted and finto.file[fid]["name"] == "insegna.flcut"
      and finto.file[fid]["parents"] == [c_flc] and len(riletto.all_shapes()) == 3)
check("G17 il progetto non era su disco: resta senza file, prende quel nome e risulta salvato; ricorda file e cartella del Drive",
      w.editor.doc is doc and doc.path is None and doc.name == "insegna" and w.editor.dirty is False
      and doc.drive == {"id": fid, "nome": "insegna.flcut", "cartella": c_flc} and "●" not in w.windowTitle()
      and "insegna" in w.windowTitle(), getattr(doc, "drive", None))
check("G18 non restano cartelle provvisorie", not [n for n in os.listdir(PROVVISORI) if n.startswith("flc-drive-")])

# ---- «Salva» (Ctrl+S) per un progetto che vive sul Drive
w.editor.add([EllipseShape(10, 10)], "prova")
prima_dati = finto.file[fid]["data"]
finto.richieste.clear()
con_nome = []
w.file_save_as = lambda *a, **k: con_nome.append(1) or False  # la finestra del disco fermerebbe la prova
esito = w.file_save()
check("G19 «Salva» su un progetto del Drive aggiorna il suo file lì, senza finestre e senza doppioni",
      esito is True and not con_nome and finto.file[fid]["data"] != prima_dati and w.editor.dirty is False and doc.path is None
      and sum(1 for f in finto.file.values() if f["name"] == "insegna.flcut") == 1 and len(invii()) == 1)
w.acts["save"].trigger()
check("G19b …anche dal comando del menu (Ctrl+S)", len(invii()) == 2 and w.editor.dirty is False)
w.editor.add([EllipseShape(12, 12)], "prova")
finto.guasto = "spazio"
w.ultimo_avviso = ""
esito = w.file_save()
check("G20 se il Drive non lo prende: lo dice, consiglia «Salva con nome», e il progetto resta «da salvare»",
      esito is False and "spazio" in w.ultimo_avviso and "Salva con nome" in w.ultimo_avviso and w.editor.dirty is True)
finto.guasto = None
lunga = salvato()["refresh_token"]
finto.rinnovi[lunga] = False
with G._lock:
    G._mem["scade"] = 0
w.ultimo_avviso = ""
esito = w.file_save()
check("G21 collegamento tolto da Google: «Salva» lo dice e non segna niente come salvato",
      esito is False and "non vale più" in w.ultimo_avviso and w.editor.dirty is True and not G.collegato())
w.ultimo_avviso = ""
check("G21b …e da scollegati dice che il Drive non è collegato", w.file_save() is False and "non è collegato" in w.ultimo_avviso)
G.collega(finto.browser)
del finto.file[fid]
esito = w.file_save()
fid_n = doc.drive["id"]
check("G22 il file sul Drive è stato cancellato: «Salva» ne crea uno nuovo nella stessa cartella, e il progetto punta a quello",
      esito is True and fid_n != fid and finto.file[fid_n]["parents"] == [c_flc] and finto.file[fid_n]["name"] == "insegna.flcut"
      and w.editor.dirty is False)
fid = fid_n
locale_p = os.path.join(TMP, "sul-disco.flcut")
d2 = progetto("locale", 1)
d2.save(locale_p)
d2.drive = {"id": fid, "nome": "insegna.flcut", "cartella": c_flc}
w.editor.set_document(d2)
w.editor.dirty = True
finto.richieste.clear()
esito = w.file_save()
check("G23 un progetto che ha un file sul disco: «Salva» scrive sul disco come sempre, il Drive non si tocca",
      esito is True and not finto.richieste and w.editor.dirty is False and os.path.getsize(locale_p) > 0)

# ---- cartelle nella finestra
w.editor.set_document(progetto("targa", 2))
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)
check("G24 la finestra si riapre nell'ultima cartella usata, con i file che ci sono", dove(dlg) == ["FreeLaserCut"]
      and voci(dlg) == ["insegna.flcut"] and dlg.nome.text() == "targa")
dlg.nuova_cartella("Insegne")
libero(dlg)
c_ins = next(i for i, f in finto.file.items() if f["name"] == "Insegne")
check("G25 «Nuova cartella»: nasce sul Drive dentro quella mostrata, ci si entra, compare nell'albero",
      finto.file[c_ins]["parents"] == [c_flc] and dove(dlg) == ["FreeLaserCut", "Insegne"] and voci(dlg) == []
      and albero(dlg) == ["FreeLaserCut", "  Insegne"] and dlg.l_percorso.text() == "FreeLaserCut  ›  Insegne"
      and dlg.b_su.isEnabled(), albero(dlg))
n = len(finto.file)
dlg.su()
libero(dlg)
r1 = dlg.nuova_cartella("insegne")
r2 = dlg.nuova_cartella("  .  ")
check("G26 una cartella con un nome che c'è già (anche con altre maiuscole) o senza nome: avviso, niente di nuovo",
      r1 is False and r2 is False and len(finto.file) == n and "nome" in dlg.ultimo_avviso.lower() and dove(dlg) == ["FreeLaserCut"])
check("G27 nella cartella si vedono prima le sottocartelle, poi i file", voci(dlg) == ["Insegne", "insegna.flcut"])
dlg.doppio_clic(scegli_voce(dlg, "Insegne"))
libero(dlg)
check("G28 doppio clic su una cartella: ci si entra", dove(dlg) == ["FreeLaserCut", "Insegne"])
doc = w.editor.doc
dlg.salva()
spin(lambda: dlg.salvato is not None)
f_targa = dlg.salvato["id"]
check("G29 salvato nella cartella scelta, e il progetto ricorda quella cartella",
      finto.file[f_targa]["parents"] == [c_ins] and doc.drive == {"id": f_targa, "nome": "targa.flcut", "cartella": c_ins}
      and dlg.salvato["nuovo"])
w.editor.add([EllipseShape(10, 10)], "prova")
dlg = w.drive_save()
libero(dlg)
check("G30 riaprendo «Salva su Google Drive»: stessa cartella e stesso nome", dove(dlg) == ["FreeLaserCut", "Insegne"]
      and dlg.nome.text() == "targa" and voci(dlg) == ["targa.flcut"] and albero(dlg) == ["FreeLaserCut", "  Insegne"])
dlg.ultima_domanda = ""
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G31 stessa cartella e stesso nome: aggiorna quel file senza domande e senza doppioni",
      dlg.salvato["id"] == f_targa and not dlg.salvato["nuovo"] and dlg.ultima_domanda == ""
      and sum(1 for f in finto.file.values() if f["name"] == "targa.flcut") == 1)
dlg = w.drive_save()
libero(dlg)
dlg.albero.itemClicked.emit(dlg.albero.topLevelItem(0), 0)
libero(dlg)
check("G32 un clic su una cartella dell'albero: si va lì", dove(dlg) == ["FreeLaserCut"] and voci(dlg) == ["Insegne", "insegna.flcut"])
dlg.salva()
spin(lambda: dlg.salvato is not None)
f_copia = dlg.salvato["id"]
check("G33 stesso nome ma in un'altra cartella: è un file nuovo lì, l'altro resta dov'era",
      dlg.salvato["nuovo"] and f_copia != f_targa and finto.file[f_copia]["parents"] == [c_flc]
      and finto.file[f_targa]["parents"] == [c_ins] and w.editor.doc.drive["id"] == f_copia)
w.editor.set_document(progetto("altro", 1))
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)
scegli_voce(dlg, "insegna.flcut")
check("G34 un clic su un progetto dell'elenco mette il suo nome nel campo", dlg.nome.text() == "insegna")
vecchio = finto.file[fid]["data"]
dlg.risposta_prova = False
dlg.salva()
check("G35 nome già usato in quella cartella: chiede; con «no» non cambia niente",
      libero(dlg) and "c'è già" in dlg.ultima_domanda and dlg.salvato is None and finto.file[fid]["data"] == vecchio
      and dlg.result() != QDialog.DialogCode.Accepted)
dlg.risposta_prova = True
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G36 …con «sì» sostituisce quel file", dlg.salvato["id"] == fid and not dlg.salvato["nuovo"] and finto.file[fid]["data"] != vecchio)
# ---- il nome si cerca nella cartella mostrata, non in quella di FreeLaserCut; le cartelle nuove nascono in quella mostrata
doc_prima, percorso_prima, file_prima = w.editor.doc, w.qs.value(DD.QS_PERCORSO), set(finto.file)
w.editor.set_document(progetto("senza-legami", 1))
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)
dlg.doppio_clic(scegli_voce(dlg, "Insegne"))
libero(dlg)
dlg.nome.setText("insegna")
dlg.ultima_domanda = ""
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G36b un nome che c'è nella cartella di FreeLaserCut ma non in quella mostrata: nessuna domanda, file nuovo lì",
      dlg.salvato is not None and dlg.salvato["nuovo"] and dlg.ultima_domanda == ""
      and finto.file[dlg.salvato["id"]]["parents"] == [c_ins] and finto.file[fid]["parents"] == [c_flc])
w.editor.set_document(progetto("senza-legami", 3))
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)
dlg.nome.setText("targa")
v_targa, v_copia = finto.file[f_targa]["data"], finto.file[f_copia]["data"]
dlg.risposta_prova = True
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G36c un nome già usato nella cartella mostrata e anche in un'altra: chiede e sostituisce quello di qui, non l'altro",
      "c'è già" in dlg.ultima_domanda and dlg.salvato["id"] == f_targa and finto.file[f_targa]["data"] != v_targa
      and finto.file[f_copia]["data"] == v_copia, dlg.salvato)
dlg = w.drive_save()
libero(dlg)
dlg.nuova_cartella("Legno")
libero(dlg)
c_legno = next(i for i, f in finto.file.items() if f["name"] == "Legno")
check("G36d «Nuova cartella» dentro una sottocartella: nasce lì, non nella prima dell'elenco",
      finto.file[c_legno]["parents"] == [c_ins] and dove(dlg) == ["FreeLaserCut", "Insegne", "Legno"]
      and albero(dlg) == ["FreeLaserCut", "  Insegne", "    Legno"], albero(dlg))
dlg.reject()
for i in set(finto.file) - file_prima:
    del finto.file[i]
finto.file[f_targa]["data"] = v_targa
w.qs.setValue(DD.QS_PERCORSO, percorso_prima)
w.editor.set_document(doc_prima)
w.editor.dirty = True
finto.guasto = "spazio"
dlg = w.drive_save()
libero(dlg)
dlg.nome.setText("pieno")
finto.guasto = "spazio"
dlg.salva()
check("G37 errore durante il salvataggio: avviso, finestra aperta, niente segnato come salvato",
      libero(dlg) and "spazio" in dlg.ultimo_avviso and dlg.salvato is None and dlg.result() != QDialog.DialogCode.Accepted
      and w.editor.dirty is True)
finto.guasto = None
dlg.reject()
d3 = progetto("con-file", 2)
d3.save(locale_p)
w.editor.set_document(d3)
w.editor.dirty = True
prima_disco = open(locale_p, "rb").read()
dlg = w.drive_save()
libero(dlg)
check("G37b un progetto che ha un file sul disco propone il nome di quel file", dlg.nome.text() == "sul-disco")
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G37c …e salvandolo sul Drive il file del disco non cambia e il progetto resta «da salvare» (sul disco)",
      dlg.salvato is not None and w.editor.doc.path == locale_p and w.editor.dirty is True
      and open(locale_p, "rb").read() == prima_disco and w.editor.doc.drive["id"] == dlg.salvato["id"])
w.editor.set_document(progetto("altro", 1))
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)

# ---- collegare una cartella del Drive
c_cli = finto.metti("Lavori clienti", b"", tipo=CARTELLA)
f_pre = finto.metti("c-era-gia.flcut", flcut("gia", 5), cartella=c_cli)
c_ro = finto.metti("Solo lettura", b"", tipo=CARTELLA, scrivibile=False)
finto.scelti = [c_cli]
dlg.collega_cartella()
check("G38 «Collega una cartella del Drive…»: la finestra resta occupata finché non si torna dal browser", dlg.occupata)
libero(dlg)
pagina = finto.auth[-1]
check("G39 cartella collegata: compare nell'elenco a sinistra e ci si entra; i file che c'erano già non si vedono",
      pagina.get("allow_folder_selection") == "true" and pagina.get("login_hint") == "mario@example.com"
      and albero(dlg) == ["FreeLaserCut", "  Insegne", "Lavori clienti"] and dove(dlg) == ["Lavori clienti"] and voci(dlg) == []
      and dlg.b_togli.isEnabled() and salvato()["cartelle"] == [{"id": c_cli, "nome": "Lavori clienti"}], (albero(dlg), dove(dlg)))
dlg.nome.setText("per il cliente")
dlg.salva()
spin(lambda: dlg.salvato is not None)
check("G40 si salva dentro la cartella collegata", finto.file[dlg.salvato["id"]]["parents"] == [c_cli])
f_cli = dlg.salvato["id"]
w.editor.dirty = True
dlg = w.drive_save()
libero(dlg)
finto.scelti = [c_ro]
dlg.collega_cartella()
libero(dlg)
check("G41 una cartella dove non si può salvare: avviso, non entra in elenco", "permesso di salvare" in dlg.ultimo_avviso
      and len(dlg.radici) == 2)
finto.scelti = [fid]
dlg.collega_cartella()
libero(dlg)
check("G42 scelto un file al posto di una cartella: avviso, non entra in elenco", "è un file" in dlg.ultimo_avviso and len(dlg.radici) == 2)
finto.scelti = []
dlg.collega_cartella()
check("G43 nessuna cartella scelta: lo dice e non cambia niente", libero(dlg) and "Nessuna cartella" in dlg.stato.text()
      and len(dlg.radici) == 2)
dlg.vai([(c_cli, "Lavori clienti")])
libero(dlg)
dlg.risposta_prova = False
check("G44 «Togli dall'elenco» chiede prima; con «no» resta", dlg.togli_cartella() is False and len(G.radici()) == 2)
dlg.risposta_prova = True
dlg.togli_cartella()
libero(dlg)
check("G45 …con «sì» la cartella sparisce dall'elenco e si torna a «FreeLaserCut»; sul Drive resta tutto",
      albero(dlg)[0] == "FreeLaserCut" and "Lavori clienti" not in albero(dlg) and dove(dlg) == ["FreeLaserCut"]
      and not finto.file[c_cli]["trashed"] and f_cli in finto.file and salvato()["cartelle"] == [])
finto.scelti = [c_cli]
dlg.collega_cartella()
libero(dlg)
finto.file[c_cli]["trashed"] = True
dlg.vai([(c_flc, "FreeLaserCut")])
libero(dlg)
dlg.vai([(c_cli, "Lavori clienti")])
libero(dlg)
check("G46 una cartella collegata che sul Drive non c'è più: si entra e risulta vuota (Google non dà errore), senza guasti",
      dove(dlg) in (["Lavori clienti"], ["FreeLaserCut"]) and not dlg.occupata)
dlg.nome.setText("nel vuoto")
dlg.vai([(c_cli, "Lavori clienti")])
libero(dlg)
dlg.salva()
check("G47 …e salvarci dentro dà un errore chiaro, senza creare file altrove", libero(dlg) and dlg.salvato is None
      and "non c'è più" in dlg.ultimo_avviso and not any(f["name"] == "nel vuoto.flcut" for f in finto.file.values()))
finto.file[c_cli]["trashed"] = False
dlg.vai([(c_flc, "FreeLaserCut")])
libero(dlg)
finto.file[c_ins]["trashed"] = True
dlg.b_aggiorna.click()
libero(dlg)
check("G47b una sottocartella buttata sul Drive: con «Aggiorna» sparisce dall'elenco e dall'albero",
      "Insegne" not in voci(dlg) and "  Insegne" not in albero(dlg), (voci(dlg), albero(dlg)))
finto.file[c_ins]["trashed"] = False
dlg.b_aggiorna.click()
libero(dlg)
check("G47c …e quando torna, ricompare", "Insegne" in voci(dlg) and "  Insegne" in albero(dlg))
dlg.reject()

# ---- aprire dalla finestra
w.editor.dirty = False
p_svg = finto.metti("fiore.svg", SVG, visibile=True, cartella=c_ins)
p_rotto = finto.metti("rotto.flcut", b"non sono uno zip", visibile=True, cartella=c_ins)
import io  # noqa: E402

_b = io.BytesIO()
with zipfile.ZipFile(_b, "w") as _z:  # le variabili si leggono, poi le forme fanno fallire il caricamento
    _z.writestr("project.json", json.dumps({"format": "freelasercut", "version": 1, "name": "x", "layers": {},
                                            "variables": {"serial": 777, "step": 9}, "shapes": [{"kind": "non-esiste"}, 5]}))
p_meta = finto.metti("a-metà.flcut", _b.getvalue(), visibile=True, cartella=c_ins)
p_altro = finto.metti("da-scegliere.svg", SVG, visibile=False)
p_fuori = finto.metti("mai-indicato.png", b"x", visibile=False)
qs.setValue(DD.QS_PERCORSO, json.dumps([[c_flc, "FreeLaserCut"], [c_ins, "Insegne"]]))
od = w.drive_open()
libero(od)
check("G48 «Apri da Google Drive»: stessa finestra, nell'ultima cartella, con i file che il programma vede lì",
      dove(od) == ["FreeLaserCut", "Insegne"] and set(voci(od)) == {"targa.flcut", "fiore.svg", "rotto.flcut", "a-metà.flcut"}
      and od.b_scegli.isVisibleTo(od) and not hasattr(od, "b_salva"), voci(od))
doc_prima = w.editor.doc
n_prima = len(doc_prima.all_shapes())
scegli_voce(od, "fiore.svg")
od.apri()
spin(lambda: od.aperti > 0)
check("G49 un disegno si importa nel progetto aperto (che resta quello)",
      w.editor.doc is doc_prima and len(doc_prima.all_shapes()) > n_prima and od.result() == QDialog.DialogCode.Accepted)
w.editor.dirty = False
od = w.drive_open()
libero(od)
od.doppio_clic(scegli_voce(od, "targa.flcut"))
spin(lambda: od.aperti > 0)
d = w.editor.doc
check("G50 doppio clic su un progetto: si apre; non è legato a un file del disco, risulta salvato e ricorda file e cartella",
      d is not doc_prima and len(d.all_shapes()) == 3 and d.path is None and d.name == "targa" and w.editor.dirty is False
      and d.drive == {"id": f_targa, "nome": "targa.flcut", "cartella": c_ins} and "targa" in w.windowTitle(), getattr(d, "drive", None))
check("G51 …e non finisce tra i file recenti", not any("flc-drive-" in str(p) for p in (qs.value("recent", []) or [])))
w.editor.add([EllipseShape(10, 10)], "prova")
prima_dati = finto.file[f_targa]["data"]
check("G52 aperto dal Drive, modificato, «Salva»: aggiorna quel file nella sua cartella",
      w.file_save() is True and finto.file[f_targa]["data"] != prima_dati and finto.file[f_targa]["parents"] == [c_ins]
      and w.editor.dirty is False)
variables.from_dict({"serial": 42})
var_prima = variables.to_dict()
od = w.drive_open()
libero(od)
scegli_voce(od, "rotto.flcut")
od.apri()
libero(od)
check("G53 un progetto rovinato: avviso, e progetto e variabili di prima restano",
      w.editor.doc is d and "non è un progetto" in getattr(w, "ultimo_avviso", "") and variables.to_dict() == var_prima
      and od.aperti == 0, getattr(w, "ultimo_avviso", ""))
w.ultimo_avviso = ""
scegli_voce(od, "a-metà.flcut")
od.apri()
libero(od)
check("G54 un progetto che si rompe a metà caricamento (le sue variabili erano già entrate): tornano quelle di prima",
      w.editor.doc is d and "non è un progetto" in w.ultimo_avviso and variables.to_dict() == var_prima
      and var_prima.get("serial") == 42, variables.to_dict())
no = []
w._confirm_discard = lambda: no.append(1) or False
finto.richieste.clear()
scegli_voce(od, "targa.flcut")
check("G55 se la persona non vuole lasciare il progetto aperto, non si scarica niente",
      od.apri() is False and no and not scarichi() and w.editor.doc is d)
del w._confirm_discard
od.su()
libero(od)
scegli_voce(od, "Insegne")
od.apri()
libero(od)
check("G56 «Apri» su una cartella: ci si entra", dove(od) == ["FreeLaserCut", "Insegne"])
# ---- il selettore di Google per i file
finto.scelti = [p_altro]
od.scegli()
spin(lambda: od.aperti > 0)
pagina = finto.auth[-1]
check("G57 «Scegli altri file»: nel browser si apre il selettore (stesso unico permesso, account già indicato), e il "
      "file scelto entra", pagina.get("trigger_onepick") == "true" and pagina.get("prompt") == "consent"
      and pagina["scope"] == SCOPE and pagina.get("login_hint") == "mario@example.com" and "allow_folder_selection" not in pagina
      and od.aperti == 1 and finto.file[p_altro]["visibile"] and not finto.file[p_fuori]["visibile"])
od = w.drive_open()
libero(od)
finto.scelti = []
od.scegli()
check("G58 nessun file scelto: lo dice e resta aperta", libero(od) and od.aperti == 0 and "Nessun file" in od.stato.text()
      and od.result() != QDialog.DialogCode.Accepted)
finto.scelti = [p_rotto, p_svg]
w.editor.dirty = False
w.ultimo_avviso = ""
finto.richieste.clear()
n_forme = len(w.editor.doc.all_shapes())
od.scegli()
libero(od)
check("G59 fra più file scelti c'è un progetto: si apre quello (qui è rovinato: avviso); gli altri non si scaricano e non "
      "entrano", od.aperti == 0 and "non è un progetto" in w.ultimo_avviso and len(scarichi()) == 1
      and len(w.editor.doc.all_shapes()) == n_forme)
finto.scelti = [f_pre]
od.scegli()
spin(lambda: od.aperti > 0)
d = w.editor.doc
check("G60 un progetto che stava già in una cartella collegata, scelto con il selettore: si apre e ricorda la sua cartella; "
      "«Salva» lo aggiorna lì", len(d.all_shapes()) == 5 and d.drive == {"id": f_pre, "nome": "c-era-gia.flcut", "cartella": c_cli}
      and w.file_save() is True and finto.file[f_pre]["parents"] == [c_cli], getattr(d, "drive", None))
finto.account = {"displayName": "Lucia Altra", "emailAddress": "lucia@example.com", "permissionId": "2222222222"}
finto.scelti = [p_svg]
od = w.drive_open()
libero(od)
od.scegli()
spin(lambda: od.aperti > 0)
check("G61 nel selettore si è entrati con un altro account: lo si dice, e le cartelle collegate (dell'altro) si dimenticano",
      "lucia@example.com" in od.ultimo_avviso and "cartelle" not in salvato())
finto.account = {"displayName": "Mario Prova", "emailAddress": "mario@example.com", "permissionId": "1111111111"}
G.collega(finto.browser)
# ---- scollegare, collegamento scaduto
od = w.drive_open()
libero(od)
lunga = salvato()["refresh_token"]
finto.rinnovi[lunga] = False
with G._lock:
    G._mem["scade"] = 0
od.vai(od.percorso)
check("G62 collegamento tolto da Google mentre la finestra è aperta: avviso e si torna a «Collega»",
      libero(od) and "non vale più" in od.ultimo_avviso and od.p_collega.isVisibleTo(od) and not od.p_dentro.isVisibleTo(od))
od.collega()
check("G63 ricollegato dalla stessa finestra: tornano le cartelle", libero(od) and od.p_dentro.isVisibleTo(od)
      and albero(od)[0] == "FreeLaserCut" and len(od.percorso) >= 1)
od.risposta_prova = False
check("G64 «Scollega» chiede prima; con «no» resta collegato", od.scollega() is False and G.collegato())
od.risposta_prova = True
od.scollega()
check("G65 «Scollega»: finestra vuota, parte «Collega», niente sul disco",
      libero(od) and voci(od) == [] and albero(od) == [] and od.p_collega.isVisibleTo(od) and not os.path.exists(CHIAVE))
od.collega()
libero(od)
od.vai(od.percorso)
od.reject()
app.processEvents()
check("G66 chiudere la finestra mentre lavora non rompe niente", spin(lambda: True) and od.result() == QDialog.DialogCode.Rejected)
w.editor.set_document(progetto("ultima", 1))
dlg = w.drive_save()
libero(dlg)
finto.consenso = "muto"
G.scollega()
dlg.aggiorna()
dlg.collega()
porta = dlg._acc.porta
dlg.reject()
time.sleep(0.5)
app.processEvents()
check("G67 chiudere la finestra mentre aspetta il browser chiude anche l'ascolto locale", spin(lambda: porta_chiusa(porta), 5))
finto.consenso = "ok"
# ---- il caso visto da Ale il 29/11: Google pretende il segreto e il programma non ce l'ha
finto.segreto = "GOCSPX-prova_123"
dlg = w.drive_save()
dlg.collega()
check("G68 Google pretende il segreto: l'avviso dice che manca una parte del client e indica «Carica il file del client…»",
      libero(dlg) and "Carica il file del client" in dlg.ultimo_avviso and not G.collegato() and dlg.b_client.isVisibleTo(dlg),
      dlg.ultimo_avviso)
json.dump({"installed": {"client_id": finto.client_id, "client_secret": "GOCSPX-prova_123"}}, open(buono, "w"))
dlg.carica_client(buono)
dlg.collega()
check("G69 caricato il file del client con il segreto, il collegamento riesce", libero(dlg) and G.collegato()
      and dlg.p_dentro.isVisibleTo(dlg))
dlg.reject()

# ====================================================================== H. che cosa resta sul disco
print("--- H. che cosa resta in giro")
G.collega(finto.browser)
lunga = salvato()["refresh_token"]
breve = G._token()
from freelasercut import diag  # noqa: E402

zp = os.path.join(TMP, "rapporto.zip")
diag.make_report(zp, win=w, user={"oggetto": "prova"})
dentro = b"".join(zipfile.ZipFile(zp).read(n) for n in zipfile.ZipFile(zp).namelist())
check("H1 nel rapporto per l'assistenza non c'è il collegamento (né chiave lunga, né breve, né email)",
      lunga.encode() not in dentro and breve.encode() not in dentro and b"mario@example.com" not in dentro
      and b"lucia@example.com" not in dentro and b"gdrive" not in dentro)
w.qs.sync()
trovati = []
for base, _d, fs in os.walk(TMP):
    for f in fs:
        p = os.path.join(base, f)
        if p in (CHIAVE, zp) or p.endswith(".py"):
            continue
        try:
            dati = open(p, "rb").read()
        except OSError:
            continue
        if lunga.encode() in dati or breve.encode() in dati:
            trovati.append(os.path.relpath(p, TMP))
check("H2 la chiave sta in un file solo (gdrive.json): non nelle impostazioni, nei registri o altrove", not trovati, trovati)
priv = open(os.path.join(ROOT, "docs", "privacy.html"), encoding="utf-8").read()
check("H3 informativa privacy: sezione Google Drive in inglese e italiano, con che cosa vede il programma e dove resta "
      "il collegamento",
      'id="google-drive"' in priv and 'id="google-drive-it"' in priv and "drive.file" in priv and "Limited Use" in priv
      and "only the files" in priv and "solo i file" in priv)
check("H4 nei testi nuovi nessun nome di altri programmi",
      not any(x in open(os.path.join(ROOT, "freelasercut", m), encoding="utf-8").read()
              for m in ("gdrive.py", os.path.join("ui", "dialogs_gdrive.py")) for x in ("Light" + "Burn", "xTool")))
import re  # noqa: E402

sorgenti = "".join(open(os.path.join(base, f), encoding="utf-8").read()
                   for base, _d, fs in os.walk(os.path.join(ROOT, "freelasercut")) for f in fs if f.endswith(".py"))
check("H5 nel programma c'è al più l'ID del client (pubblico), mai il segreto",
      (ID_VERO == "" or re.fullmatch(r"\d+-[a-z0-9]+\.apps\.googleusercontent\.com", ID_VERO)) and SEGRETO_VERO == ""
      and "GOCSPX" + "-" not in sorgenti, ID_VERO)
G.scollega()

finto.chiudi()
w.editor.dirty = False
ok = sum(results)
print(f"\n{ok}/{len(results)} superati")
sys.stdout.flush()
from _uscita import esci  # noqa: E402

esci(0 if ok == len(results) else 1)
