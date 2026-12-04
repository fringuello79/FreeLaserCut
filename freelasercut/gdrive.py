# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.8 (Ale, 29/11/2026; in prova): aprire e salvare i file sul Google Drive della persona.

Questo modulo parla con Google. Niente finestre: quelle sono in ui/dialogs_gdrive.py.

Come funziona il collegamento:
- la persona preme «Collega»: si apre il SUO browser sulla pagina di Google, dove accetta; la risposta torna al
  programma su un indirizzo di questo computer (127.0.0.1, porta a caso), che ascolta solo per quel momento.
  FreeLaserCut non vede mai la password di Google;
- il permesso chiesto è uno solo, il più stretto («drive.file»): il programma vede soltanto i file che ha creato lui
  o che la persona gli indica con il selettore di Google, mai il resto del Drive;
- il collegamento (una chiave che vale solo per questo permesso) resta in un file di questo computer, nella cartella
  delle impostazioni: non passa da nessun servizio di FreeLaserCut, non entra nei rapporti per l'assistenza e non
  viene mai scritto nei registri. «Scollega» lo toglie qui e lo fa annullare a Google.

Regole di sicurezza:
- solo https (http solo verso 127.0.0.1, per le prove);
- la risposta di Google al collegamento vale solo se riporta il numero a caso di questa richiesta (state) e si
  scambia con la prova di chi l'ha chiesta (PKCE);
- ogni risposta ha una grandezza massima; un rinvio a un altro indirizzo si segue solo verso Google, e la chiave non
  lo segue su un altro nome;
- i nomi dei file che arrivano dal Drive sono scritti da altri: si ripuliscono prima di usarli sul disco e si
  mostrano come testo semplice (lo fa l'interfaccia).
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from . import __version__
from .i18n import tr
from .profile import config_dir

# Il client di FreeLaserCut registrato su Google (progetto «freelasercut» dell'account del progetto, tipo «App
# desktop», creato il 29/11/2026). L'ID è pubblico: sta in ogni programma installato. Se è vuoto il collegamento
# non è attivo. Il segreto NON si scrive qui (il repository è pubblico): vuoto = non si manda. Chi prova può
# mettere il file scaricato da Google nella cartella delle impostazioni (gdrive_client.json, con il pulsante
# «Carica il file del client…»); per le prove automatiche c'è FLC_GDRIVE_CLIENT_ID.
CLIENT_ID = "517045935059-3ohmq4n23d897gstelivr4tbanri3ll2.apps.googleusercontent.com"
CLIENT_SECRET = ""

SCOPE = "https://www.googleapis.com/auth/drive.file"
CARTELLA = "FreeLaserCut"  # la cartella che il programma crea nel Drive per i progetti salvati
MIME_CARTELLA = "application/vnd.google-apps.folder"
MIME_GOOGLE = "application/vnd.google-apps."
MIME_PROGETTO = "application/x-freelasercut"

FILE_CHIAVE = "gdrive.json"
FILE_CLIENT = "gdrive_client.json"
# 0.23.11 (Ale, 1/12: «Google Drive per tutti»): il file del client messo dentro il programma dalla costruzione degli
# installatori (build/scrivi_gdrive.py, dal segreto GDRIVE_CLIENT_SECRET del repository su GitHub). Non è nel
# repository (.gitignore): chi avvia dal sorgente non lo ha.
FILE_BUILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gdrive_build.json")
# True quando l'app su Google è pubblicata («In produzione»): allora i comandi del Drive si vedono a tutti nei programmi
# che hanno il file del client. Con False restano fra le funzioni in prova. Pubblicata da Ale il 1/12/2026 (22:13): con
# il solo ambito drive.file Google non chiede verifica dell'accesso ai dati; il marchio (nome e logo nella schermata del
# consenso) non è verificato e quindi non si mostra.
APP_VERIFICATA = True

EST_PROGETTO = (".flcut", ".fbrn", ".lbrn2", ".lbrn")
EST_DISEGNO = (".svg", ".dxf", ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp")

ATTESA = 300  # secondi di attesa della risposta dal browser
MAX_JSON = 2 * 1024 * 1024
MAX_SCARICO = 300 * 1024 * 1024
MAX_ELENCO = 1000
MAX_SCELTI = 20
MAX_NOME = 120
BLOCCO = 256 * 1024

_ID = re.compile(r"^[A-Za-z0-9_-]{8,200}$")
_RISERVATI = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
_GOOGLE = (".googleapis.com", ".google.com", ".googleusercontent.com")

_lock = threading.Lock()
_mem = {"token": None, "scade": 0.0, "per": None}


# ====================================================================== errori
class Errore(Exception):
    """codice: una parola che l'interfaccia traduce con testo_errore()."""

    def __init__(self, codice, stato=0, dettaglio=""):
        super().__init__(codice)
        self.codice = codice
        self.stato = stato
        self.dettaglio = dettaglio  # le parole di Google per un errore che il programma non sa spiegare (mai chiavi)


def testo_errore(codice):
    testi = {
        "non_configurato": tr("Il collegamento con Google Drive non è ancora attivo in questa versione di FreeLaserCut."),
        "non_collegato": tr("Google Drive non è collegato."),
        "browser": tr("Non riesco ad aprire il browser. Copia l'indirizzo e aprilo tu."),
        "annullato": tr("Operazione annullata."),
        "tempo": tr("Da Google non è arrivata nessuna risposta. Riprova."),
        "rifiutato": tr("Il permesso non è stato concesso: senza quello FreeLaserCut non può aprire né salvare su "
                        "Google Drive."),
        "scaduto": tr("Il collegamento con Google Drive non vale più (è stato tolto o è scaduto). Collegalo di nuovo."),
        "rete": tr("Non riesco a raggiungere Google: controlla la connessione a Internet."),
        "spazio": tr("Sul tuo Google Drive non c'è più spazio."),
        "limite": tr("Google chiede di aspettare: troppe richieste in poco tempo. Riprova fra un minuto."),
        "permesso": tr("Google non permette questa operazione su questo file."),
        "non_trovato": tr("Il file non c'è più su Google Drive, o FreeLaserCut non lo può più vedere."),
        "servizio": tr("Google Drive ha un problema in questo momento. Riprova fra poco."),
        "risposta": tr("Da Google è arrivata una risposta che non capisco."),
        "troppo_grande": tr("Il file è troppo grande (al massimo {0} MB).", MAX_SCARICO // (1024 * 1024)),
        "tipo": tr("FreeLaserCut non apre questo tipo di file."),
        "documento_google": tr("È un documento di Google (Documenti, Fogli…): non è un file che FreeLaserCut può aprire."),
        "client": tr("Google non riconosce questa copia di FreeLaserCut: aggiorna il programma."),
        "segreto": tr("A questa copia di FreeLaserCut manca una parte del client di Google. Con le funzioni in prova "
                      "sbloccate: «Carica il file del client…», poi collega di nuovo."),
        "file_client": tr("Non è il file del client scaricato da Google."),
        "vuoto": tr("Il progetto è vuoto: non c'è niente da salvare."),
        "nome": tr("Scrivi un nome."),
    }
    return testi.get(codice) or tr("Errore imprevisto con Google Drive.")


# ====================================================================== client e indirizzi
def _file(nome):
    return os.path.join(config_dir(), nome)


def _client_da(d):
    """(id, segreto) da un JSON del client: quello scaricato da Google ({"installed": {...}}) o uno semplice."""
    if not isinstance(d, dict):
        return "", ""
    d = d.get("installed") if isinstance(d.get("installed"), dict) else d
    cid, sec = d.get("client_id"), d.get("client_secret")
    if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9._-]{10,200}", cid):
        return "", ""
    return cid, sec if isinstance(sec, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,200}", sec) else ""


def client():
    """(id, segreto) del client da usare: ambiente (prove), file nella cartella delle impostazioni, poi il codice."""
    cid = os.environ.get("FLC_GDRIVE_CLIENT_ID")
    if cid:
        return cid, os.environ.get("FLC_GDRIVE_CLIENT_SECRET", "")
    try:
        with open(_file(FILE_CLIENT), encoding="utf-8") as fh:
            cid, sec = _client_da(json.loads(fh.read(MAX_JSON)))
        if cid:
            return cid, sec
    except (OSError, ValueError):
        pass
    cid, sec = client_build()
    if cid:
        return cid, sec
    return CLIENT_ID, CLIENT_SECRET


def client_build():
    """(id, segreto) del file messo dalla costruzione degli installatori, o ("", "")."""
    try:
        if os.path.getsize(FILE_BUILD) > MAX_JSON:
            return "", ""
        with open(FILE_BUILD, encoding="utf-8") as fh:
            return _client_da(json.loads(fh.read()))
    except (OSError, ValueError):
        return "", ""


def per_tutti():
    """0.23.11: i comandi del Drive si vedono senza sbloccare le funzioni in prova? Solo con l'app verificata da
    Google e il client (con il segreto) dentro il programma."""
    return APP_VERIFICATA and bool(client_build()[1])


def configurato():
    return bool(client()[0])


def importa_client(percorso):
    """Copia nella cartella delle impostazioni il file del client scaricato da Google (serve finché l'ID non è nel
    programma). Solleva Errore("file_client") se non è quel file."""
    try:
        if os.path.getsize(percorso) > MAX_JSON:
            raise Errore("file_client")
        with open(percorso, encoding="utf-8") as fh:
            cid, sec = _client_da(json.loads(fh.read()))
    except (OSError, ValueError):
        raise Errore("file_client") from None
    if not cid:
        raise Errore("file_client")
    _scrivi_privato(_file(FILE_CLIENT), json.dumps({"client_id": cid, "client_secret": sec}))
    return cid


def togli_client():
    try:
        os.remove(_file(FILE_CLIENT))
    except OSError:
        pass


def indirizzi():
    """Gli indirizzi di Google. Per le prove FLC_GDRIVE_URL li sposta tutti su un servizio finto, solo su 127.0.0.1."""
    finto = os.environ.get("FLC_GDRIVE_URL")
    if finto:
        u = urllib.parse.urlsplit(finto)
        if u.scheme != "http" or u.hostname != "127.0.0.1":
            raise Errore("indirizzo")
        b = finto.rstrip("/")
        return {"auth": b + "/o/oauth2/v2/auth", "token": b + "/token", "revoke": b + "/revoke",
                "api": b + "/drive/v3", "upload": b + "/upload/drive/v3", "locale": True}
    return {"auth": "https://accounts.google.com/o/oauth2/v2/auth", "token": "https://oauth2.googleapis.com/token",
            "revoke": "https://oauth2.googleapis.com/revoke", "api": "https://www.googleapis.com/drive/v3",
            "upload": "https://www.googleapis.com/upload/drive/v3", "locale": False}


def _ammesso(url, locale):
    """Un indirizzo a cui si può mandare una richiesta: https verso Google; nelle prove http verso 127.0.0.1."""
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    if locale:
        return u.scheme == "http" and host == "127.0.0.1"
    return u.scheme == "https" and any(host.endswith(s) for s in _GOOGLE)


# ====================================================================== il file del collegamento
def _scrivi_privato(percorso, testo):
    """Scrive un file che può leggere solo l'utente (dove il sistema lo permette), senza lasciarlo mai a metà."""
    from . import safe_write

    tmp = safe_write.temp_path(percorso)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(testo)
        safe_write.swap_in(tmp, percorso)
    except BaseException:
        safe_write.discard(tmp)
        raise
    try:
        os.chmod(percorso, 0o600)
    except OSError:
        pass


def _leggi():
    """Il collegamento salvato, o {} se non c'è, è rovinato o è di un altro client."""
    try:
        with open(_file(FILE_CHIAVE), encoding="utf-8") as fh:
            d = json.loads(fh.read(MAX_JSON))
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict) or not isinstance(d.get("refresh_token"), str) or not d["refresh_token"]:
        return {}
    if d.get("client_id") != client()[0]:
        return {}
    return d


def _scrivi(d):
    _scrivi_privato(_file(FILE_CHIAVE), json.dumps(d))


def _cancella():
    with _lock:
        _mem.update(token=None, scade=0.0, per=None)
    try:
        os.remove(_file(FILE_CHIAVE))
    except OSError:
        pass


def collegato():
    return bool(_leggi())


def account():
    """{"email", "nome"} dell'account collegato (quello che Google ha detto al collegamento), o {}."""
    a = _leggi().get("account")
    return a if isinstance(a, dict) else {}


# ====================================================================== rete
class _Rinvii(urllib.request.HTTPRedirectHandler):
    """Un rinvio si segue solo verso un indirizzo ammesso; la chiave non passa a un altro nome."""

    def __init__(self, locale):
        self.locale = locale

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ammesso(newurl, self.locale):
            raise Errore("risposta")
        nuovo = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nuovo is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for k in list(nuovo.headers):
                if k.lower() == "authorization":
                    del nuovo.headers[k]
            nuovo.unredirected_hdrs.pop("Authorization", None)
        return nuovo


def _apri(req, timeout, locale):
    gestori = [_Rinvii(locale)]
    if locale:  # prove: mai attraverso un proxy
        gestori.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*gestori).open(req, timeout=timeout)  # noqa: S310 (indirizzo già controllato)


def _parole(corpo):
    """Le parole con cui Google spiega un errore («codice: descrizione»), ripulite e corte: per dirle alla persona
    quando il programma non sa spiegare l'errore. Sono testi di Google sull'errore, non contengono chiavi."""
    try:
        d = json.loads(corpo.decode("utf-8", "replace"))
    except ValueError:
        return ""
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, str):
        return ": ".join(x for x in (_testo(e, 60), _testo(d.get("error_description"), 160)) if x)
    if isinstance(e, dict):
        return ": ".join(x for x in (_testo(e.get("status"), 60), _testo(e.get("message"), 160)) if x)
    return ""


def _motivo(corpo):
    """(codice dell'errore, motivo) da una risposta d'errore di Google, nei due formati che usa."""
    try:
        d = json.loads(corpo.decode("utf-8", "replace"))
    except ValueError:
        return "", ""
    if not isinstance(d, dict):
        return "", ""
    e = d.get("error")
    if isinstance(e, str):  # indirizzo delle chiavi: {"error": "invalid_grant"}
        return e, ""
    if isinstance(e, dict):  # Drive: {"error": {"errors": [{"reason": …}], "status": …}}
        primo = e.get("errors")[0] if isinstance(e.get("errors"), list) and e.get("errors") else {}
        return str(e.get("status") or ""), str(primo.get("reason") if isinstance(primo, dict) else "")
    return "", ""


def _errore_http(stato, corpo):
    _codice, motivo = _motivo(corpo)
    if stato == 401:
        return Errore("accesso", stato)
    if stato == 403 and motivo in ("storageQuotaExceeded", "teamDriveFileLimitExceeded"):
        return Errore("spazio", stato)
    if stato == 429 or (stato == 403 and motivo in ("rateLimitExceeded", "userRateLimitExceeded",
                                                   "dailyLimitExceeded", "sharingRateLimitExceeded")):
        return Errore("limite", stato)
    if stato == 403:
        return Errore("permesso", stato, _parole(corpo))
    if stato == 404:
        return Errore("non_trovato", stato)
    if stato >= 500:
        return Errore("servizio", stato)
    return Errore("risposta", stato, _parole(corpo))


def _richiesta(metodo, url, intest=None, corpo=None, limite=MAX_JSON, timeout=30, su_file=None, avanzamento=None,
               annulla=None, grezzo=False):
    """Una richiesta. -> (stato, intestazioni, byte). Con su_file i byte vanno nel file (e il terzo valore è quanti).
    grezzo=True: un errore HTTP non diventa Errore, torna com'è (serve all'indirizzo delle chiavi)."""
    locale = indirizzi()["locale"]
    if not _ammesso(url, locale):
        raise Errore("risposta")
    h = {"User-Agent": f"FreeLaserCut/{__version__}", "Accept": "application/json"}
    h.update(intest or {})
    req = urllib.request.Request(url, data=corpo, method=metodo, headers=h)
    try:
        with _apri(req, timeout, locale) as r:
            if su_file is None:
                raw = r.read(limite + 1)
                if len(raw) > limite:
                    raise Errore("risposta")
                return r.status, r.headers, raw
            fatti = 0
            while True:
                if annulla is not None and annulla.is_set():
                    raise Errore("annullato")
                pezzo = r.read(BLOCCO)
                if not pezzo:
                    break
                fatti += len(pezzo)
                if fatti > limite:
                    raise Errore("troppo_grande")
                su_file.write(pezzo)
                if avanzamento is not None:
                    avanzamento(fatti)
            return r.status, r.headers, fatti
    except urllib.error.HTTPError as exc:
        raw = exc.read(MAX_JSON)
        if grezzo:
            return exc.code, exc.headers, raw
        raise _errore_http(exc.code, raw) from None
    except Errore:
        raise
    except Exception:  # noqa: BLE001  rete assente, tempo scaduto, certificato, nome non trovato
        raise Errore("rete") from None


def _json(raw):
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Errore("risposta") from None
    if not isinstance(d, dict):
        raise Errore("risposta")
    return d


# ====================================================================== chiavi
def _chiavi(campi):
    """Chiede una chiave all'indirizzo di Google. -> il JSON. Errori: scaduto, client, rifiutato, risposta, rete."""
    cid, sec = client()
    if not cid:
        raise Errore("non_configurato")
    dati = dict(campi, client_id=cid)
    if sec:
        dati["client_secret"] = sec
    stato, _h, raw = _richiesta("POST", indirizzi()["token"],
                                {"Content-Type": "application/x-www-form-urlencoded"},
                                urllib.parse.urlencode(dati).encode("ascii"), grezzo=True)
    if stato == 200:
        return _json(raw)
    codice, _m = _motivo(raw)
    if codice == "invalid_grant":
        raise Errore("scaduto", stato)
    if codice in ("invalid_client", "unauthorized_client", "deleted_client"):
        raise Errore("client", stato)
    if codice == "access_denied":
        raise Errore("rifiutato", stato)
    if codice == "invalid_request" and "client_secret" in _parole(raw):
        # visto con Google vero il 29/11/2026: per i client «App desktop» il segreto è obbligatorio nello scambio
        # («client_secret is missing.»), anche se la documentazione lo dà come facoltativo
        raise Errore("segreto", stato)
    if stato >= 500:
        raise Errore("servizio", stato)
    raise Errore("risposta", stato, _parole(raw))


def _ricorda(token, secondi, per):
    try:
        secondi = float(secondi)
    except (TypeError, ValueError):
        secondi = 0.0
    with _lock:
        _mem.update(token=token, scade=time.time() + max(0.0, min(secondi, 86400.0)), per=per)


def _token(forza=False):
    """La chiave di breve durata per le richieste, rinnovata quando serve."""
    rt = _leggi().get("refresh_token")
    if not rt:
        raise Errore("non_collegato")
    with _lock:
        if not forza and _mem["token"] and _mem["per"] == rt and time.time() < _mem["scade"] - 60:
            return _mem["token"]
    try:
        r = _chiavi({"grant_type": "refresh_token", "refresh_token": rt})
    except Errore as exc:
        if exc.codice == "scaduto":  # tolto dalla persona nel suo account Google, o scaduto: qui non serve più
            _cancella()
        raise
    at = r.get("access_token")
    if not isinstance(at, str) or not at:
        raise Errore("risposta")
    _ricorda(at, r.get("expires_in"), rt)
    return at


def _api(metodo, url, parametri=None, dati=None, intest=None, **k):
    """Una richiesta a Drive con la chiave; se Google dice che la chiave non vale più, la rinnova e riprova una volta."""
    if parametri:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(parametri)
    corpo = k.pop("corpo", None)
    h = dict(intest or {})
    if dati is not None:
        corpo = json.dumps(dati).encode("utf-8")
        h["Content-Type"] = "application/json; charset=UTF-8"
    for giro in (0, 1):
        h["Authorization"] = "Bearer " + _token(forza=bool(giro))
        try:
            return _richiesta(metodo, url, h, corpo, **k)
        except Errore as exc:
            if exc.codice != "accesso":
                raise
            if giro or hasattr(corpo, "read"):  # già riprovato, o un file già letto in parte: non si può rimandare
                raise Errore("scaduto", exc.stato) from None
    raise Errore("risposta")  # non ci si arriva


# ====================================================================== collegamento (browser + ascolto locale)
def _casuale(n):
    return secrets.token_urlsafe(n)


def _pagina(titolo, testo):
    return ("<!doctype html><html><head><meta charset='utf-8'><title>FreeLaserCut</title>"
            "<style>body{font-family:system-ui,sans-serif;margin:12vh auto;max-width:34em;padding:0 1em;"
            "color:#222}</style></head><body><h1>" + html.escape(titolo) + "</h1><p>"
            + html.escape(testo) + "</p></body></html>").encode("utf-8")


class _Ascolto(HTTPServer):
    allow_reuse_address = False  # su Windows «riusa l'indirizzo» lascerebbe prendere la stessa porta a un altro programma


class Accesso:
    """Una richiesta di permesso: l'indirizzo da aprire nel browser e l'ascolto della risposta su 127.0.0.1.
    scegli=True: nella stessa pagina la persona sceglie anche dei file con il selettore di Google."""

    def __init__(self, scegli=False, cartelle=False):
        cid, _ = client()
        if not cid:
            raise Errore("non_configurato")
        self.scegli = bool(scegli)
        self.cartelle = bool(cartelle)  # nel selettore si sceglie una cartella (da collegare)
        self.verifier = _casuale(64)
        self.state = _casuale(32)
        self.esito = None
        self._chiuso = False
        accesso = self

        class H(BaseHTTPRequestHandler):
            timeout = 5

            def log_message(self, *_a):  # niente nei registri: nell'indirizzo c'è il codice di Google
                pass

            def _manda(self, stato, corpo):
                self.send_response(stato)
                for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(corpo))),
                             ("Cache-Control", "no-store"), ("Referrer-Policy", "no-referrer"),
                             ("X-Content-Type-Options", "nosniff"),
                             ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'"),
                             ("Connection", "close")):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(corpo)

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                if u.path not in ("", "/"):
                    return self._manda(404, b"")
                q = urllib.parse.parse_qs(u.query, max_num_fields=30)
                uno = lambda k: (q.get(k) or [""])[0]  # noqa: E731
                if accesso.esito is not None or not hmac.compare_digest(uno("state").encode(), accesso.state.encode()):
                    return self._manda(400, _pagina("FreeLaserCut", tr("Questa pagina non viene da una richiesta di "
                                                                       "FreeLaserCut ancora aperta.")))
                if uno("error") or not uno("code"):
                    accesso.esito = Errore("rifiutato")
                    return self._manda(200, _pagina(tr("Google Drive non è stato collegato"),
                                                    tr("Puoi chiudere questa scheda e tornare a FreeLaserCut.")))
                ids = [i for i in uno("picked_file_ids").split(",") if _ID.match(i)][:MAX_SCELTI]
                accesso.esito = {"code": uno("code")[:2000], "file_ids": ids, "scope": uno("scope")[:500]}
                self._manda(200, _pagina(tr("Fatto"), tr("Puoi chiudere questa scheda e tornare a FreeLaserCut.")))

        self._srv = _Ascolto(("127.0.0.1", 0), H)
        self._srv.timeout = 0.2
        self.porta = self._srv.server_address[1]
        self.redirect = f"http://127.0.0.1:{self.porta}"
        sfida = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode("ascii")).digest()).rstrip(b"=").decode()
        p = {"client_id": cid, "redirect_uri": self.redirect, "response_type": "code", "scope": SCOPE,
             "code_challenge": sfida, "code_challenge_method": "S256", "state": self.state, "access_type": "offline"}
        if self.cartelle:  # selettore di Google: una cartella sola, da collegare
            p.update(prompt="consent", trigger_onepick="true", allow_folder_selection="true")
        elif self.scegli:  # selettore di Google per le app desktop: chiede sempre il consenso e fa scegliere i file
            p.update(prompt="consent", trigger_onepick="true", allow_multiple="true")
        if (self.scegli or self.cartelle) and account().get("email"):
            p["login_hint"] = account()["email"]  # l'account è già noto: Google può saltare la scelta dell'account
        self.url = indirizzi()["auth"] + "?" + urllib.parse.urlencode(p)

    def attendi(self, secondi=ATTESA, annulla=None):
        """Aspetta la risposta del browser. -> {"code", "file_ids", "scope"}. Errori: annullato, tempo, rifiutato."""
        fine = time.time() + secondi
        try:
            while self.esito is None:
                if annulla is not None and annulla.is_set():
                    raise Errore("annullato")
                if time.time() > fine:
                    raise Errore("tempo")
                self._srv.handle_request()
        finally:
            self.chiudi()
        if isinstance(self.esito, Errore):
            raise self.esito
        return self.esito

    def chiudi(self):
        if not self._chiuso:
            self._chiuso = True
            try:
                self._srv.server_close()
            except OSError:
                pass


def _chi():
    """Chi è l'account collegato (per mostrarlo): {"email", "nome", "id"}; {} se Google non lo dice."""
    try:
        _s, _h, raw = _api("GET", indirizzi()["api"] + "/about", {"fields": "user(displayName,emailAddress,permissionId)"})
        u = _json(raw).get("user")
    except Errore:
        return {}
    if not isinstance(u, dict):
        return {}
    return {"email": _testo(u.get("emailAddress"), 200), "nome": _testo(u.get("displayName"), 100),
            "id": _testo(u.get("permissionId"), 100)}


def completa(acc, annulla=None, secondi=ATTESA):
    """Seconda parte del collegamento, da fare in un filo a parte: aspetta la risposta del browser alla richiesta
    `acc`, scambia il codice con le chiavi e le salva.
    -> {"account": {...}, "file_ids": [...], "cambiato": bool}: cambiato = ora è collegato un account diverso."""
    try:
        esito = acc.attendi(secondi, annulla)
    finally:
        acc.chiudi()
    r = _chiavi({"grant_type": "authorization_code", "code": esito["code"], "redirect_uri": acc.redirect,
                 "code_verifier": acc.verifier})
    at = r.get("access_token")
    concessi = str(r.get("scope") or "").split()
    if not isinstance(at, str) or not at:
        raise Errore("risposta")
    if SCOPE not in concessi:  # la persona ha tolto la spunta del permesso nella pagina di Google
        raise Errore("rifiutato")
    prima = _leggi()
    rt = r.get("refresh_token") if isinstance(r.get("refresh_token"), str) and r.get("refresh_token") else None
    if rt is None:
        rt = prima.get("refresh_token")
    if not rt:
        raise Errore("risposta")
    vecchio = prima.get("account") if isinstance(prima.get("account"), dict) else {}
    nuovo = {"v": 1, "client_id": client()[0], "refresh_token": rt, "scope": SCOPE}
    _scrivi(nuovo)
    _ricorda(at, r.get("expires_in"), rt)
    chi = _chi()
    stesso = bool(chi.get("id")) and chi.get("id") == vecchio.get("id")
    if chi:
        nuovo["account"] = chi
    elif rt == prima.get("refresh_token"):
        nuovo["account"] = vecchio
    if stesso and isinstance(prima.get("cartella"), str):
        nuovo["cartella"] = prima["cartella"]  # stessa persona: la cartella dei progetti è quella di prima
    if stesso and isinstance(prima.get("cartelle"), list):
        nuovo["cartelle"] = prima["cartelle"]  # …e anche le cartelle che aveva collegato
    _scrivi(nuovo)
    return {"account": nuovo.get("account") or {}, "file_ids": esito["file_ids"],
            "cambiato": bool(vecchio.get("id")) and bool(chi.get("id")) and not stesso}


def collega(apri, scegli=False, annulla=None, secondi=ATTESA):
    """Tutto il collegamento in una chiamata (prove e usi senza finestra): prepara la richiesta, apre il browser con
    apri(url) (-> True se si è aperto), poi completa(). Le finestre fanno i due passi da sé: il browser si apre dal
    filo della finestra, l'attesa in un filo a parte."""
    acc = Accesso(scegli)
    try:
        if not apri(acc.url):
            raise Errore("browser")
    except Errore:
        acc.chiudi()
        raise
    except Exception:  # noqa: BLE001
        acc.chiudi()
        raise Errore("browser") from None
    return completa(acc, annulla, secondi)


def scollega():
    """Toglie il collegamento da questo computer e chiede a Google di annullarlo. -> True se Google ha confermato."""
    rt = _leggi().get("refresh_token")
    _cancella()
    if not rt:
        return True
    try:
        stato, _h, _raw = _richiesta("POST", indirizzi()["revoke"],
                                     {"Content-Type": "application/x-www-form-urlencoded"},
                                     urllib.parse.urlencode({"token": rt}).encode("ascii"), grezzo=True, timeout=15)
    except Errore:
        return False
    return stato == 200


# ====================================================================== nomi e schede dei file
def _testo(v, massimo):
    """Un testo arrivato da fuori: solo testo, senza caratteri di controllo, di lunghezza limitata."""
    if not isinstance(v, str):
        return ""
    v = "".join(c for c in v if unicodedata.category(c)[0] != "C")
    return v.strip()[:massimo]


def tipo_file(nome):
    """«progetto», «disegno» oppure None se FreeLaserCut non lo apre."""
    est = os.path.splitext(str(nome or ""))[1].lower()
    return "progetto" if est in EST_PROGETTO else "disegno" if est in EST_DISEGNO else None


def nome_sicuro(nome):
    """Il nome di un file del Drive ridotto a un nome che si può usare sul disco: niente cartelle, niente caratteri
    vietati o di controllo, niente nomi riservati di Windows, lunghezza limitata; l'estensione resta."""
    n = _testo(nome, 4000).replace("\\", "/").split("/")[-1]  # si accorcia dopo, tenendo l'estensione
    n = re.sub(r'[<>:"|?*\x00-\x1f]', "_", n).strip(" .")
    radice, est = os.path.splitext(n)
    est = est[:12]
    radice = radice.strip(" .")[:MAX_NOME - len(est)] or "file"
    if radice.lower() in _RISERVATI:
        radice = "_" + radice
    return radice + est


def nome_progetto(nome):
    """Il nome con cui un progetto si salva sul Drive: ripulito e con .flcut in fondo."""
    n = _testo(nome, 300).replace("/", "_").replace("\\", "_").strip(" .")
    if n.lower().endswith((".flcut", ".fbrn")):
        n = os.path.splitext(n)[0].strip(" .")
    return (n[:MAX_NOME] or tr("progetto")) + ".flcut"


def _q(s):
    """Un testo dentro una ricerca di Drive, fra apici."""
    return str(s).replace("\\", "\\\\").replace("'", "\\'")


def _scheda(d):
    """La scheda di un file ripulita, o None se non è una scheda che si capisce."""
    if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not _ID.match(d["id"]):
        return None
    nome = _testo(d.get("name"), 255)
    if not nome:
        return None
    try:
        grandezza = max(0, int(d.get("size") or 0))
    except (TypeError, ValueError):
        grandezza = 0
    genitori = d.get("parents") if isinstance(d.get("parents"), list) else []
    tipo = _testo(d.get("mimeType"), 120)
    puo = d.get("capabilities") if isinstance(d.get("capabilities"), dict) else {}
    return {"id": d["id"], "nome": nome, "tipo": tipo, "grandezza": grandezza,
            "modificato": _testo(d.get("modifiedTime"), 40), "cestino": d.get("trashed") is True,
            "cartelle": [g for g in genitori if isinstance(g, str) and _ID.match(g)][:10],
            "cartella": tipo == MIME_CARTELLA, "scrivibile": puo.get("canAddChildren") is not False}


_CAMPI = "id,name,mimeType,size,modifiedTime,trashed,parents,capabilities(canAddChildren)"


def elenco():
    """I file del Drive che FreeLaserCut può vedere (creati da lui o scelti dalla persona), dal più recente. Solo
    quelli che sa aprire."""
    out, pagina = [], None
    while len(out) < MAX_ELENCO:
        p = {"q": f"trashed = false and mimeType != '{MIME_CARTELLA}'", "fields": f"nextPageToken,files({_CAMPI})",
             "orderBy": "modifiedTime desc", "pageSize": "100", "spaces": "drive"}
        if pagina:
            p["pageToken"] = pagina
        _s, _h, raw = _api("GET", indirizzi()["api"] + "/files", p)
        d = _json(raw)
        for f in d.get("files") if isinstance(d.get("files"), list) else []:
            s = _scheda(f)
            if s is not None and not s["cestino"] and tipo_file(s["nome"]):
                out.append(s)
        pagina = d.get("nextPageToken")
        if not isinstance(pagina, str) or not pagina:
            break
    return out[:MAX_ELENCO]


def scheda_di(file_id):
    if not _ID.match(str(file_id or "")):
        raise Errore("non_trovato")
    _s, _h, raw = _api("GET", f"{indirizzi()['api']}/files/{file_id}", {"fields": _CAMPI, "supportsAllDrives": "true"})
    s = _scheda(_json(raw))
    if s is None:
        raise Errore("risposta")
    return s


def scarica(file_id, cartella_locale, avanzamento=None, annulla=None):
    """Scarica un file in cartella_locale. -> (percorso, scheda). Controlla prima tipo e grandezza."""
    s = scheda_di(file_id)
    if s["cestino"]:
        raise Errore("non_trovato")
    if s["tipo"].startswith(MIME_GOOGLE):
        raise Errore("documento_google")
    if tipo_file(s["nome"]) is None:
        raise Errore("tipo")
    if s["grandezza"] > MAX_SCARICO:
        raise Errore("troppo_grande")
    dest = os.path.join(cartella_locale, nome_sicuro(s["nome"]))
    parte = dest + ".part"
    try:
        with open(parte, "wb") as fh:
            _api("GET", f"{indirizzi()['api']}/files/{file_id}", {"alt": "media", "supportsAllDrives": "true"},
                 intest={"Accept": "*/*"}, limite=MAX_SCARICO, timeout=60, su_file=fh,
                 avanzamento=(lambda n: avanzamento(n, s["grandezza"])) if avanzamento else None, annulla=annulla)
        os.replace(parte, dest)
    except BaseException:
        try:
            os.remove(parte)
        except OSError:
            pass
        raise
    return dest, s


# ====================================================================== salvare
def _trova_cartella():
    p = {"q": f"mimeType = '{MIME_CARTELLA}' and name = '{_q(CARTELLA)}' and trashed = false",
         "fields": "files(id,name,trashed)", "orderBy": "createdTime", "pageSize": "10", "spaces": "drive"}
    _s, _h, raw = _api("GET", indirizzi()["api"] + "/files", p)
    d = _json(raw)
    for f in d.get("files") if isinstance(d.get("files"), list) else []:
        if isinstance(f, dict) and isinstance(f.get("id"), str) and _ID.match(f["id"]) and f.get("trashed") is not True:
            return f["id"]
    return None


def cartella(nuova=False):
    """L'id della cartella «FreeLaserCut» nel Drive: quella ricordata, quella che c'è già, o una creata adesso.
    nuova=True: non si fida di quella ricordata (è stata cancellata)."""
    d = _leggi()
    if not d:
        raise Errore("non_collegato")
    if not nuova and isinstance(d.get("cartella"), str) and _ID.match(d["cartella"]):
        return d["cartella"]
    cid = _trova_cartella()
    if cid is None:
        _s, _h, raw = _api("POST", indirizzi()["api"] + "/files", {"fields": "id"},
                           dati={"name": CARTELLA, "mimeType": MIME_CARTELLA})
        cid = _json(raw).get("id")
        if not isinstance(cid, str) or not _ID.match(cid):
            raise Errore("risposta")
    d = _leggi()  # riletto: nel frattempo un'altra finestra può aver scritto
    if d:
        d["cartella"] = cid
        _scrivi(d)
    return cid


def cartelle_collegate():
    """Le cartelle del Drive che la persona ha collegato (oltre a quella di FreeLaserCut): [{"id", "nome"}]."""
    out = []
    for c in _leggi().get("cartelle") or []:
        if isinstance(c, dict) and isinstance(c.get("id"), str) and _ID.match(c["id"]) and _testo(c.get("nome"), 255):
            out.append({"id": c["id"], "nome": _testo(c["nome"], 255)})
    return out[:50]


def radici():
    """Le cartelle da cui si parte nella finestra: quella di FreeLaserCut (creata se manca), poi le collegate."""
    prima = cartella()
    return ([{"id": prima, "nome": CARTELLA, "predefinita": True}]
            + [dict(c, predefinita=False) for c in cartelle_collegate() if c["id"] != prima])


def collega_cartelle(ids):
    """Aggiunge all'elenco le cartelle scelte nel selettore di Google. -> (aggiunte, scartate): scartate è
    [(nome, motivo)] con motivo «file» (non è una cartella) o «sola_lettura» (non ci si può salvare)."""
    aggiunte, scartate = [], []
    for i in ids:
        s = scheda_di(i)
        if s["cestino"] or not s["cartella"]:
            scartate.append((s["nome"], "file"))
        elif not s["scrivibile"]:
            scartate.append((s["nome"], "sola_lettura"))
        else:
            aggiunte.append({"id": s["id"], "nome": s["nome"]})
    d = _leggi()
    if d and aggiunte:
        nuove = {c["id"] for c in aggiunte}
        d["cartelle"] = [c for c in cartelle_collegate() if c["id"] not in nuove] + aggiunte
        _scrivi(d)
    return aggiunte, scartate


def scollega_cartella(cartella_id):
    """Toglie una cartella dall'elenco di questo computer. Sul Drive non cambia niente."""
    d = _leggi()
    if d:
        d["cartelle"] = [c for c in cartelle_collegate() if c["id"] != cartella_id]
        _scrivi(d)


def contenuto(cartella_id):
    """Che cosa FreeLaserCut vede dentro una cartella: (sottocartelle per nome, file dal più recente). Dei file solo
    quelli che sa aprire. In una cartella collegata i file messi lì da altri non si vedono: Google non li mostra."""
    if not _ID.match(str(cartella_id or "")):
        raise Errore("non_trovato")
    dentro, file, pagina = [], [], None
    while len(dentro) + len(file) < MAX_ELENCO:
        p = {"q": f"'{cartella_id}' in parents and trashed = false", "fields": f"nextPageToken,files({_CAMPI})",
             "orderBy": "folder,name", "pageSize": "200", "spaces": "drive"}
        if pagina:
            p["pageToken"] = pagina
        _s, _h, raw = _api("GET", indirizzi()["api"] + "/files", p)
        d = _json(raw)
        for f in d.get("files") if isinstance(d.get("files"), list) else []:
            s = _scheda(f)
            if s is None or s["cestino"]:
                continue
            if s["cartella"]:
                dentro.append(s)
            elif tipo_file(s["nome"]):
                file.append(s)
        pagina = d.get("nextPageToken")
        if not isinstance(pagina, str) or not pagina:
            break
    dentro.sort(key=lambda s: s["nome"].casefold())
    file.sort(key=lambda s: s["modificato"], reverse=True)
    return dentro, file


def nome_cartella(nome):
    """Il nome di una cartella nuova, ripulito; Errore("nome") se è vuoto."""
    n = _testo(nome, 100).replace("/", "_").replace("\\", "_").strip(" .")
    if not n:
        raise Errore("nome")
    return n


def nuova_cartella(nome, genitore):
    """Crea una sottocartella. -> la sua scheda."""
    if not _ID.match(str(genitore or "")):
        raise Errore("non_trovato")
    _s, _h, raw = _api("POST", indirizzi()["api"] + "/files", {"fields": _CAMPI, "supportsAllDrives": "true"},
                       dati={"name": nome_cartella(nome), "mimeType": MIME_CARTELLA, "parents": [genitore]})
    s = _scheda(_json(raw))
    if s is None:
        raise Errore("risposta")
    return s


def trova_in_cartella(nome, cartella_id=None):
    """La scheda del file con questo nome in una cartella (senza indicarla: quella di FreeLaserCut), o None."""
    nome = nome_progetto(nome)
    p = {"q": f"name = '{_q(nome)}' and '{cartella_id or cartella()}' in parents and trashed = false",
         "fields": f"files({_CAMPI})", "orderBy": "modifiedTime desc", "pageSize": "10", "spaces": "drive"}
    _s, _h, raw = _api("GET", indirizzi()["api"] + "/files", p)
    d = _json(raw)
    for f in d.get("files") if isinstance(d.get("files"), list) else []:
        s = _scheda(f)
        if s is not None and not s["cestino"] and s["nome"] == nome:
            return s
    return None


class _Lettore:
    """Il file da mandare, letto a pezzi: conta quanto è partito e si ferma se la persona annulla."""

    def __init__(self, fh, totale, avanzamento, annulla):
        self.fh, self.totale, self.avanzamento, self.annulla, self.fatti = fh, totale, avanzamento, annulla, 0

    def read(self, n=-1):
        if self.annulla is not None and self.annulla.is_set():
            raise Errore("annullato")
        b = self.fh.read(BLOCCO if n is None or n < 0 else min(n, BLOCCO))
        self.fatti += len(b)
        if b and self.avanzamento is not None:
            self.avanzamento(self.fatti, self.totale)
        return b


def _manda(percorso, nome, file_id, genitore, avanzamento, annulla):
    n = os.path.getsize(percorso)
    ind = indirizzi()
    meta = {"name": nome}
    if file_id:
        metodo, url = "PATCH", f"{ind['upload']}/files/{file_id}"
    else:
        metodo, url = "POST", f"{ind['upload']}/files"
        meta.update(parents=[genitore], mimeType=MIME_PROGETTO)
    _s, h, _raw = _api(metodo, url, {"uploadType": "resumable", "supportsAllDrives": "true",
                                     "fields": "id,name,modifiedTime"}, dati=meta,
                       intest={"X-Upload-Content-Type": MIME_PROGETTO, "X-Upload-Content-Length": str(n)})
    sessione = h.get("Location")
    if not sessione or not _ammesso(sessione, ind["locale"]):
        raise Errore("risposta")
    with open(percorso, "rb") as fh:
        _s, _h, raw = _api("PUT", sessione, corpo=_Lettore(fh, n, avanzamento, annulla), timeout=120,
                           intest={"Content-Type": MIME_PROGETTO, "Content-Length": str(n)})
    d = _json(raw)
    if not isinstance(d.get("id"), str) or not _ID.match(d["id"]):
        raise Errore("risposta")
    return {"id": d["id"], "nome": _testo(d.get("name"), 255) or nome}


def salva(percorso, nome, file_id=None, avanzamento=None, annulla=None, cartella_id=None):
    """Manda sul Drive il progetto salvato in `percorso`. file_id = il file da aggiornare; senza, ne crea uno nuovo
    in cartella_id (senza indicarla: nella cartella «FreeLaserCut»). -> {"id", "nome", "nuovo": bool, "cartella"}.
    Un file da aggiornare che non c'è più (o è nel cestino) diventa un file nuovo."""
    if not os.path.isfile(percorso) or os.path.getsize(percorso) <= 0:
        raise Errore("vuoto")
    nome = nome_progetto(nome)
    if file_id:
        try:
            if scheda_di(file_id)["cestino"]:
                file_id = None
        except Errore as exc:
            if exc.codice != "non_trovato":
                raise
            file_id = None
    if file_id:
        return dict(_manda(percorso, nome, file_id, None, avanzamento, annulla), nuovo=False, cartella=cartella_id)
    if cartella_id:  # una cartella scelta dalla persona: se non c'è più si dice, non se ne inventa un'altra
        if not _ID.match(str(cartella_id)):
            raise Errore("non_trovato")
        return dict(_manda(percorso, nome, None, cartella_id, avanzamento, annulla), nuovo=True, cartella=cartella_id)
    dove = cartella()
    try:
        r = _manda(percorso, nome, None, dove, avanzamento, annulla)
    except Errore as exc:
        if exc.codice != "non_trovato":
            raise
        dove = cartella(nuova=True)  # la cartella di FreeLaserCut era stata tolta: se ne fa un'altra
        r = _manda(percorso, nome, None, dove, avanzamento, annulla)
    return dict(r, nuovo=True, cartella=dove)
